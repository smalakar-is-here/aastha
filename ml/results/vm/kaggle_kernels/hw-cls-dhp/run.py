"""AASTHA - handwritten medicine-name classifier (Doctor's Handwritten Prescription BD, 78 classes).

Kaggle kernel. MODE is set at push time: "probe" (tiny, 1 epoch) or "full" (3 seeds).
Writes /kaggle/working/results/hw_cls_dhp.json (+ best checkpoint of the first seed).
"""
MODE = "probe"  # replaced by kaggle_push.sh
CODE_VERSION = "dev"  # replaced by kaggle_push.sh (sha1 of this file)

import glob
import json
import os
import random
import time

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from PIL import Image, ImageOps
from torch.utils.data import DataLoader, Dataset
from torchvision import models, transforms

MODE = os.environ.get("AASTHA_MODE", MODE)
WORK = os.environ.get("AASTHA_WORK", "/kaggle/working")
T0 = time.time()
OUT = f"{WORK}/results"
os.makedirs(OUT, exist_ok=True)
NW = int(os.environ.get("AASTHA_WORKERS", 4))
BS = int(os.environ.get("AASTHA_BS", 64))
DEV = "cuda" if torch.cuda.is_available() else "cpu"

labels_csv = glob.glob(os.environ.get("AASTHA_DATA", "/kaggle/input") + "/**/training_labels.csv", recursive=True)
assert labels_csv, "dataset not mounted"
ROOT = os.path.dirname(os.path.dirname(labels_csv[0]))  # .../Doctor’s Handwritten Prescription BD dataset
SPLITS = {"train": ("Training", "training"), "val": ("Validation", "validation"), "test": ("Testing", "testing")}


def load_split(name):
    d, p = SPLITS[name]
    df = pd.read_csv(os.path.join(ROOT, d, f"{p}_labels.csv"))
    df["path"] = df["IMAGE"].map(lambda f: os.path.join(ROOT, d, f"{p}_words", f))
    return df


tr, va, te = load_split("train"), load_split("val"), load_split("test")
classes = sorted(tr.MEDICINE_NAME.unique())
cidx = {c: i for i, c in enumerate(classes)}
print(f"[data] train {len(tr)} val {len(va)} test {len(te)} classes {len(classes)} device {DEV}", flush=True)

# leakage check: identical image files across splits
import hashlib


def md5(p):
    with open(p, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


h_tr = set(tr.path.map(md5))
te["dup"] = te.path.map(lambda p: md5(p) in h_tr)
dup_test = int(te.dup.sum())
print(f"[leakage] test images byte-identical to a train image: {dup_test}", flush=True)

if MODE == "probe":
    tr = tr.groupby("MEDICINE_NAME").head(16)  # stratified: CSVs are sorted by class
    va, te = va.groupby("MEDICINE_NAME").head(2), te.groupby("MEDICINE_NAME").head(2)


def letterbox(img, size=224):
    img = ImageOps.grayscale(img)
    img.thumbnail((size, size))
    canvas = Image.new("L", (size, size), 255)
    canvas.paste(img, ((size - img.width) // 2, (size - img.height) // 2))
    return canvas.convert("RGB")


norm = transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
tf_train = transforms.Compose([
    transforms.RandomAffine(6, translate=(0.06, 0.06), scale=(0.9, 1.1), shear=8, fill=255),
    transforms.ColorJitter(0.3, 0.3),
    transforms.RandomApply([transforms.GaussianBlur(3, (0.1, 1.2))], p=0.3),
    transforms.ToTensor(), norm])
tf_eval = transforms.Compose([transforms.ToTensor(), norm])


class DS(Dataset):
    def __init__(self, df, tf):
        self.p, self.y, self.tf = df.path.tolist(), [cidx[c] for c in df.MEDICINE_NAME], tf

    def __len__(self):
        return len(self.p)

    def __getitem__(self, i):
        return self.tf(letterbox(Image.open(self.p[i]))), self.y[i]


def evaluate(model, loader):
    model.eval()
    ys, top1, top5 = [], [], []
    with torch.no_grad(), torch.autocast(DEV, enabled=DEV == "cuda"):
        for x, y in loader:
            lo = model(x.to(DEV)).float()
            t5 = lo.topk(5, 1).indices.cpu()
            ys += y.tolist()
            top1 += t5[:, 0].tolist()
            top5 += [int(a in b) for a, b in zip(y.tolist(), t5.tolist())]
    ys, top1 = np.array(ys), np.array(top1)
    from sklearn.metrics import f1_score
    return {"top1": float((ys == top1).mean()), "top5": float(np.mean(top5)),
            "macro_f1": float(f1_score(ys, top1, average="macro")), "n": int(len(ys))}


def run(seed):
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed); torch.cuda.manual_seed_all(seed)
    m = models.convnext_tiny(weights=models.ConvNeXt_Tiny_Weights.IMAGENET1K_V1)
    m.classifier[2] = nn.Linear(m.classifier[2].in_features, len(classes))
    m = m.to(DEV)
    epochs = 5 if MODE == "probe" else 30
    dl_tr = DataLoader(DS(tr, tf_train), batch_size=BS, shuffle=True, num_workers=NW, drop_last=False)
    dl_va = DataLoader(DS(va, tf_eval), batch_size=2 * BS, num_workers=NW)
    dl_te = DataLoader(DS(te, tf_eval), batch_size=2 * BS, num_workers=NW)
    dl_tc = DataLoader(DS(te[~te.dup], tf_eval), batch_size=2 * BS, num_workers=NW)
    opt = torch.optim.AdamW(m.parameters(), lr=3e-4, weight_decay=0.05)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=3e-4, total_steps=epochs * len(dl_tr), pct_start=max(0.1, 2.0 / (epochs * len(dl_tr))))
    scaler = torch.amp.GradScaler(enabled=DEV == "cuda")
    lossf = nn.CrossEntropyLoss(label_smoothing=0.1)
    best, best_state, hist = -1, None, []
    for ep in range(epochs):
        m.train()
        tot = 0.0
        for x, y in dl_tr:
            opt.zero_grad(set_to_none=True)
            with torch.autocast(DEV, enabled=DEV == "cuda"):
                loss = lossf(m(x.to(DEV)), y.to(DEV))
            scaler.scale(loss).backward(); scaler.step(opt); scaler.update(); sched.step()
            tot += loss.item() * len(y)
        v = evaluate(m, dl_va)
        hist.append({"epoch": ep, "train_loss": tot / len(dl_tr.dataset), "val_top1": v["top1"]})
        print(f"[seed {seed}] ep {ep} loss {tot / len(dl_tr.dataset):.3f} val_top1 {v['top1']:.3f}", flush=True)
        if v["top1"] > best:
            best, best_state = v["top1"], {k: t.detach().cpu().clone() for k, t in m.state_dict().items()}
    m.load_state_dict(best_state)
    return {"seed": seed, "best_val_top1": best, "test": evaluate(m, dl_te), "test_no_train_dupes": evaluate(m, dl_tc), "history": hist}, best_state


seeds = [0] if MODE == "probe" else [0, 1, 2]
runs = []
for i, s in enumerate(seeds):
    r, state = run(s)
    runs.append(r)
    if i == 0 and MODE == "full":
        torch.save({"state_dict": state, "classes": classes, "arch": "convnext_tiny", "input": "letterbox224_gray3"},
                   f"{WORK}/hw_cls_dhp_convnext_tiny.pt")
t1 = [r["test"]["top1"] for r in runs]
t1c = [r["test_no_train_dupes"]["top1"] for r in runs]
res = {"exp": "hw_cls_dhp", "mode": MODE, "code_version": CODE_VERSION, "dataset": "mamun1113/doctors-handwritten-prescription-bd-dataset",
       "model": "convnext_tiny (ImageNet-1k) fine-tuned", "classes": len(classes),
       "split_sizes": {"train": len(tr), "val": len(va), "test": len(te)}, "leakage_test_dupes_in_train": dup_test,
       "runs": runs, "test_top1_mean": float(np.mean(t1)), "test_top1_std": float(np.std(t1)), "test_nodup_top1_mean": float(np.mean(t1c)), "test_nodup_top1_std": float(np.std(t1c)),
       "runtime_min": round((time.time() - T0) / 60, 1)}
json.dump(res, open(f"{OUT}/hw_cls_dhp.json", "w"), indent=2)
print(f"[done] test top1 {np.mean(t1):.4f} ± {np.std(t1):.4f} in {res['runtime_min']} min", flush=True)
