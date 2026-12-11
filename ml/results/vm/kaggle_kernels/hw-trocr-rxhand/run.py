"""AASTHA - TrOCR fine-tune on RxHandBD (handwritten prescription words, Zenodo 18478741, MIT).

Kaggle kernel with internet: downloads the dataset from Zenodo and microsoft/trocr-base-handwritten from HF.
MODE "probe" (tiny) or "full". Writes /kaggle/working/results/hw_trocr_rxhand.json and the fine-tuned model.
Metrics on Test_Set: exact match (case-insensitive), CER, lexicon-snapped exact (lexicon = train labels).
"""
MODE = "probe"  # replaced by kaggle_push.sh
CODE_VERSION = "dev"

import os
os.environ.setdefault("USE_HUB_KERNELS", "NO")  # transformers 5 fetches hub kernels on .train(); keep runs offline/deterministic
import io
import json
import os
import random
import time
import urllib.request
import zipfile

import numpy as np
import pandas as pd
import torch
from PIL import Image
from torch.utils.data import DataLoader, Dataset

MODE = os.environ.get("AASTHA_MODE", MODE)
WORK = os.environ.get("AASTHA_WORK", "/kaggle/working")
NW = int(os.environ.get("AASTHA_WORKERS", 4))
BS = int(os.environ.get("AASTHA_BS", 16))
ACC = 16 // BS  # effective batch 16
T0 = time.time()
OUT = f"{WORK}/results"
os.makedirs(OUT, exist_ok=True)
DEV = "cuda" if torch.cuda.is_available() else "cpu"
SEED = 0
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)

if os.path.exists("/kaggle"):
    os.system("pip install -q rapidfuzz 2>&1 | tail -1")
from rapidfuzz import fuzz, process
from rapidfuzz.distance import Levenshtein
from transformers import TrOCRProcessor, VisionEncoderDecoderModel

DATA = os.environ.get("AASTHA_DATA", "/kaggle/temp/rxhand")
if not os.path.exists(f"{DATA}/Train_Label.csv"):
    os.makedirs(DATA, exist_ok=True)
    url = "https://zenodo.org/api/records/18478741/files/RxHandBD.zip/content"
    zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(url, timeout=300).read())).extractall(DATA)
csvs = {f: os.path.join(r, f) for r, _, fs in os.walk(DATA) for f in fs if f.endswith(".csv")}
root = os.path.dirname(csvs["Train_Label.csv"])
tr = pd.read_csv(csvs["Train_Label.csv"]).dropna()
te = pd.read_csv(csvs["Test_Labels.csv"]).dropna()
tr["path"] = tr.Images.map(lambda f: os.path.join(root, "Train_Set", f))
te["path"] = te.Images.map(lambda f: os.path.join(root, "Test_Set", f))
tr, te = tr[tr.path.map(os.path.exists)], te[te.path.map(os.path.exists)]
tr["Text"], te["Text"] = tr.Text.astype(str).str.strip(), te.Text.astype(str).str.strip()
print(f"[data] train {len(tr)} test {len(te)} device {DEV}", flush=True)

lex = sorted(set(tr.Text))
test_in_lex = float(te.Text.str.lower().isin({w.lower() for w in lex}).mean())
print(f"[data] lexicon {len(lex)}; test words seen in train {test_in_lex:.3f}", flush=True)

# validation split from train (by row, seeded); used only for checkpoint selection
va = tr.sample(frac=0.1, random_state=SEED)
tr = tr.drop(va.index)
if MODE == "probe":
    tr, va, te = tr.sample(512, random_state=SEED), va.head(64), te.sample(128, random_state=SEED)

NAME = os.environ.get("AASTHA_TROCR", "microsoft/trocr-base-handwritten")
proc = TrOCRProcessor.from_pretrained(NAME)
model = VisionEncoderDecoderModel.from_pretrained(NAME).to(DEV)
# keep the checkpoint's own special-token ids (base and small use different tokenizers)
gc_ = model.generation_config
_c = lambda k: getattr(model.config, k, None) if getattr(model.config, k, None) is not None else getattr(gc_, k, None)
START = _c("decoder_start_token_id") if _c("decoder_start_token_id") is not None else proc.tokenizer.cls_token_id
PAD = _c("pad_token_id") if _c("pad_token_id") is not None else proc.tokenizer.pad_token_id
EOS = _c("eos_token_id") if _c("eos_token_id") is not None else proc.tokenizer.sep_token_id
for obj in (model.config, gc_):
    obj.decoder_start_token_id, obj.pad_token_id, obj.eos_token_id = START, PAD, EOS
print(f"[model] {NAME} params {sum(p.numel() for p in model.parameters()) / 1e6:.0f}M start/pad/eos "
      f"{START}/{PAD}/{EOS}", flush=True)
GEN = dict(max_new_tokens=24, num_beams=4)


class DS(Dataset):
    def __init__(self, df, train):
        self.p, self.t, self.train = df.path.tolist(), df.Text.tolist(), train

    def __len__(self):
        return len(self.p)

    def __getitem__(self, i):
        img = Image.open(self.p[i]).convert("RGB")
        if self.train and random.random() < 0.7:
            w, h = img.size
            img = img.rotate(random.uniform(-4, 4), expand=True, fillcolor=(255, 255, 255))
            img = img.resize((max(8, int(w * random.uniform(0.85, 1.15))), h))
        px = proc(images=img, return_tensors="pt").pixel_values[0]
        lab = proc.tokenizer(self.t[i], max_length=24, truncation=True, padding="max_length").input_ids
        lab = [x if x != proc.tokenizer.pad_token_id else -100 for x in lab]
        return px, torch.tensor(lab)


def predict(df, bs=None):
    bs = bs or 3 * BS
    model.eval()
    out = []
    dl = DataLoader(DS(df, False), batch_size=bs, num_workers=NW)
    with torch.no_grad(), torch.autocast(DEV, dtype=torch.float16, enabled=DEV == "cuda"):
        for px, _ in dl:
            ids = model.generate(px.to(DEV), **GEN)
            out += [s.strip() for s in proc.batch_decode(ids, skip_special_tokens=True)]
    return out


lex_low = [w.lower() for w in lex]


def score(df, preds):
    gold = df.Text.tolist()
    em = np.mean([p.lower() == g.lower() for p, g in zip(preds, gold)])
    cer = sum(Levenshtein.distance(p.lower(), g.lower()) for p, g in zip(preds, gold)) / max(1, sum(len(g) for g in gold))
    snap = [lex[process.extractOne(p.lower(), lex_low, scorer=fuzz.ratio)[2]] if p else "" for p in preds]
    sem = np.mean([s.lower() == g.lower() for s, g in zip(snap, gold)])
    return {"exact": float(em), "cer": float(cer), "lexicon_snapped_exact": float(sem), "n": len(gold)}


zero = score(te, predict(te))
print(f"[zero-shot] {zero}", flush=True)

epochs = 2 if MODE == "probe" else int(os.environ.get("AASTHA_EPOCHS", 12))
dl = DataLoader(DS(tr, True), batch_size=BS, shuffle=True, num_workers=NW, drop_last=True)
opt = torch.optim.AdamW(model.parameters(), lr=3e-5, weight_decay=0.01)
total = epochs * len(dl) // ACC
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, s / max(1, int(0.06 * total))) * max(0.0, (total - s) / total))
scaler = torch.amp.GradScaler(enabled=DEV == "cuda")
best_cer, hist, SAVE = float("inf"), [], f"{WORK}/trocr_rxhand"
for ep in range(epochs):
    model.train()
    tot = 0.0
    opt.zero_grad(set_to_none=True)
    for it, (px, lab) in enumerate(dl):
        with torch.autocast(DEV, dtype=torch.float16, enabled=DEV == "cuda"):
            loss = model(pixel_values=px.to(DEV), labels=lab.to(DEV)).loss
        scaler.scale(loss / ACC).backward()
        tot += loss.item()
        if (it + 1) % ACC == 0:
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt); scaler.update(); sched.step()
            opt.zero_grad(set_to_none=True)
    v = score(va, predict(va))
    hist.append({"epoch": ep, "train_loss": tot / len(dl), **{f"val_{k}": x for k, x in v.items()}})
    print(f"[ep {ep}] loss {tot / len(dl):.3f} val {v}  {(time.time() - T0) / 60:.1f}m", flush=True)
    if v["cer"] < best_cer:
        best_cer = v["cer"]
        if MODE == "full":
            model.save_pretrained(SAVE); proc.save_pretrained(SAVE)

if MODE == "full":
    model = VisionEncoderDecoderModel.from_pretrained(SAVE).to(DEV)
preds = predict(te)
test = score(te, preds)
print(f"[test] {test}", flush=True)
pd.DataFrame({"image": te.Images, "gold": te.Text, "pred": preds}).to_csv(f"{OUT}/hw_trocr_rxhand_test_preds.csv", index=False)
res = {"exp": "hw_trocr_rxhand", "mode": MODE, "code_version": CODE_VERSION, "seed": SEED,
       "dataset": "RxHandBD Zenodo 18478741 (RxHandBD.zip)", "model": os.path.basename(NAME.rstrip("/")), "gen": GEN, "epochs": epochs,
       "split_sizes": {"train": len(tr), "val": len(va), "test": len(te)}, "lexicon_size": len(lex),
       "test_words_seen_in_train": test_in_lex, "zero_shot_test": zero, "test": test, "history": hist,
       "runtime_min": round((time.time() - T0) / 60, 1)}
json.dump(res, open(f"{OUT}/hw_trocr_rxhand.json", "w"), indent=2)
print(f"[done] {res['runtime_min']} min", flush=True)
