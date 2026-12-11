"""AASTHA - BanglaBERT token-classification NER (PER / ORG / LOC) on B-NER + BLUGE.

Portable: runs on Kaggle or the VM. Paths and knobs from env (AASTHA_*), defaults are Kaggle paths.
MODE "probe" (2k sentences, 1 epoch) or "full". Writes {WORK}/results/ner_banglabert.json and the model.
Metric: strict entity-level span F1 (IOB2, type + exact span), per test set and per type.
"""
MODE = "probe"  # replaced at push time
CODE_VERSION = "dev"

import ast
import glob
import hashlib
import json
import os
import random
import time

os.environ.setdefault("USE_HUB_KERNELS", "NO")
import numpy as np
import pandas as pd
import torch
from torch.utils.data import DataLoader
from transformers import AutoModelForTokenClassification, AutoTokenizer

MODE = os.environ.get("AASTHA_MODE", MODE)
WORK = os.environ.get("AASTHA_WORK", "/kaggle/working")
DATA = os.environ.get("AASTHA_DATA", "/kaggle/input")
NAME = os.environ.get("AASTHA_BERT", "csebuetnlp/banglabert")
BS = int(os.environ.get("AASTHA_BS", 16))
EPOCHS = 1 if MODE == "probe" else int(os.environ.get("AASTHA_EPOCHS", 5))
SEED = 0
MAXLEN = 192
T0 = time.time()
OUT = f"{WORK}/results"
os.makedirs(OUT, exist_ok=True)
DEV = "cuda" if torch.cuda.is_available() else "cpu"
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)

TYPES = ["PER", "ORG", "LOC"]
LABELS = ["O"] + [f"{p}-{t}" for t in TYPES for p in "BI"]
L2I = {l: i for i, l in enumerate(LABELS)}


def norm_tag(t):
    t = str(t).upper()
    if t == "O" or "-" not in t:
        return "O"
    p, typ = t.split("-", 1)
    typ = {"GEO": "LOC", "GPE": "LOC", "LOCATION": "LOC", "PERSON": "PER", "ORGANIZATION": "ORG"}.get(typ, typ)
    return f"{p}-{typ}" if typ in TYPES and p in ("B", "I") else "O"


def find(pattern):
    hits = glob.glob(f"{DATA}/**/{pattern}", recursive=True)
    assert hits, f"missing {pattern} under {DATA}"
    return hits[0]


# ---- B-NER (no official split -> seeded 80/10/10 after de-duplicating identical sentences)
bn = pd.read_csv(find("ner_sentences.csv"))
bner = []
seen = set()
for w, t in zip(bn.only_words, bn.only_tags):
    w, t = ast.literal_eval(w), ast.literal_eval(t)
    key = " ".join(w)
    if len(w) != len(t) or not w or key in seen:
        continue
    seen.add(key)
    bner.append((w, [norm_tag(x) for x in t]))
random.Random(SEED).shuffle(bner)
n = len(bner)
splits = {"bner": {"train": bner[: int(.8 * n)], "val": bner[int(.8 * n): int(.9 * n)], "test": bner[int(.9 * n):]}}


# ---- BLUGE (official train/validation/test parquet)
def load_bluge(split):
    df = pd.read_parquet(find(f"{split}.parquet"))
    tok_col = next(c for c in df.columns if c.lower() in ("tokens", "words", "token"))
    tag_col = next(c for c in df.columns if c.lower() in ("ner_tags", "tags", "labels", "ner"))
    names = json.loads(os.environ.get("AASTHA_BLUGE_NAMES", "null"))  # int tags -> names, if needed
    out = []
    for w, t in zip(df[tok_col], df[tag_col]):
        w, t = list(w), list(t)
        if names and t and not isinstance(t[0], str):
            t = [names[int(x)] for x in t]
        if len(w) == len(t) and w:
            out.append(([str(x) for x in w], [norm_tag(x) for x in t]))
    return out


splits["bluge"] = {"train": load_bluge("train"), "val": load_bluge("validation"), "test": load_bluge("test")}

# cross-dataset leakage check: test sentences that appear verbatim in any train set
train_keys = {" ".join(w) for d in splits.values() for w, _ in d["train"]}
leak = {k: int(sum(" ".join(w) in train_keys for w, _ in d["test"])) for k, d in splits.items()}
for k, d in splits.items():
    print(f"[data] {k}: " + " ".join(f"{s} {len(v)}" for s, v in d.items()) + f" | test-in-train {leak[k]}", flush=True)

train = [x for d in splits.values() for x in d["train"]]
val = [x for d in splits.values() for x in d["val"]]
if MODE == "probe":
    random.Random(SEED).shuffle(train)
    train, val = train[:2000], val[:400]
    for d in splits.values():
        d["test"] = d["test"][:300]

tok = AutoTokenizer.from_pretrained(NAME)
assert tok.is_fast, "need a fast tokenizer for word_ids()"


def encode(batch):
    enc = tok([w for w, _ in batch], is_split_into_words=True, truncation=True, max_length=MAXLEN,
              padding=True, return_tensors="pt")
    labels = []
    for i, (_, tags) in enumerate(batch):
        prev, lab = None, []
        for wid in enc.word_ids(i):
            lab.append(-100 if wid is None or wid == prev else L2I[tags[wid]])
            prev = wid
        labels.append(lab)
    enc["labels"] = torch.tensor(labels)
    return enc


def spans(tags):
    """strict IOB2 entity spans (type, start, end)"""
    out, cur = set(), None
    for i, t in enumerate(list(tags) + ["O"]):
        if cur and not (t.startswith("I-") and t[2:] == cur[0]):
            out.add((cur[0], cur[1], i)); cur = None
        if t.startswith("B-") or (t.startswith("I-") and cur is None):
            cur = (t[2:], i)
    return out


def predict(data):
    model.eval()
    preds = []
    with torch.no_grad(), torch.autocast(DEV, dtype=torch.float16, enabled=DEV == "cuda"):
        for i in range(0, len(data), 64):
            batch = data[i:i + 64]
            enc = encode(batch)
            logits = model(**{k: v.to(DEV) for k, v in enc.items() if k != "labels"}).logits.argmax(-1).cpu()
            for j, (w, _) in enumerate(batch):
                p, prev = ["O"] * len(w), None
                for k, wid in enumerate(enc.word_ids(j)):
                    if wid is not None and wid != prev:
                        p[wid] = LABELS[logits[j, k]]
                    prev = wid
                preds.append(p)
    return preds


def score(data, preds):
    tp = {t: 0 for t in TYPES}; fp = dict(tp); fn = dict(tp)
    for (_, gold), p in zip(data, preds):
        g, q = spans(gold), spans(p)
        for t in TYPES:
            gt, qt = {s for s in g if s[0] == t}, {s for s in q if s[0] == t}
            tp[t] += len(gt & qt); fp[t] += len(qt - gt); fn[t] += len(gt - qt)

    def f(a, b, c):
        pr = a / (a + b) if a + b else 0.0
        rc = a / (a + c) if a + c else 0.0
        return {"p": round(pr, 4), "r": round(rc, 4), "f1": round(2 * pr * rc / (pr + rc), 4) if pr + rc else 0.0, "support": a + c}

    per = {t: f(tp[t], fp[t], fn[t]) for t in TYPES}
    micro = f(sum(tp.values()), sum(fp.values()), sum(fn.values()))
    return {"micro": micro, "per_type": per, "n_sent": len(data)}


model = AutoModelForTokenClassification.from_pretrained(
    NAME, num_labels=len(LABELS), id2label=dict(enumerate(LABELS)), label2id=L2I).to(DEV)
dl = DataLoader(train, batch_size=BS, shuffle=True, collate_fn=encode, num_workers=0)
opt = torch.optim.AdamW(model.parameters(), lr=3e-5, weight_decay=0.01)
total = EPOCHS * len(dl)
warm = max(1, int(0.1 * total))
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / warm) * max(0.0, (total - s) / total))
scaler = torch.amp.GradScaler(enabled=DEV == "cuda")
SAVE = f"{WORK}/ner_banglabert"
best, hist = -1.0, []
for ep in range(EPOCHS):
    model.train()
    tot = 0.0
    for enc in dl:
        opt.zero_grad(set_to_none=True)
        with torch.autocast(DEV, dtype=torch.float16, enabled=DEV == "cuda"):
            loss = model(**{k: v.to(DEV) for k, v in enc.items()}).loss
        scaler.scale(loss).backward(); scaler.unscale_(opt)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        scaler.step(opt); scaler.update(); sched.step()
        tot += loss.item()
    v = score(val, predict(val))
    hist.append({"epoch": ep, "train_loss": tot / len(dl), "val_micro_f1": v["micro"]["f1"]})
    print(f"[ep {ep}] loss {tot / len(dl):.4f} val micro-F1 {v['micro']['f1']}  {(time.time() - T0) / 60:.1f}m", flush=True)
    if v["micro"]["f1"] > best:
        best = v["micro"]["f1"]
        if MODE == "full":
            model.save_pretrained(SAVE); tok.save_pretrained(SAVE)

if MODE == "full":
    model = AutoModelForTokenClassification.from_pretrained(SAVE).to(DEV)
test = {k: score(d["test"], predict(d["test"])) for k, d in splits.items()}
for k, r in test.items():
    print(f"[test] {k} micro-F1 {r['micro']['f1']} " + " ".join(f"{t} {r['per_type'][t]['f1']}" for t in TYPES), flush=True)
res = {"exp": "ner_banglabert", "mode": MODE, "code_version": CODE_VERSION, "seed": SEED,
       "model": os.path.basename(NAME.rstrip("/")), "labels": LABELS, "epochs": EPOCHS, "batch": BS, "lr": 3e-5,
       "max_len": MAXLEN, "datasets": {"bner": "mdzahidulhaquealvi/b-ner (ner_sentences.csv), seeded 80/10/10 split",
                                        "bluge": "nahidhub/bluge-bengali-named-entity-recognition-ner (official splits)"},
       "split_sizes": {k: {s: len(v) for s, v in d.items()} for k, d in splits.items()},
       "test_sentences_seen_in_train": leak, "best_val_micro_f1": best, "test": test, "history": hist,
       "metric": "strict entity span F1 (IOB2), same function for all sets",
       "runtime_min": round((time.time() - T0) / 60, 1)}
json.dump(res, open(f"{OUT}/ner_banglabert.json", "w"), indent=2)
print(f"[done] {res['runtime_min']} min", flush=True)
