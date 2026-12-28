"""Classifiers for the 78 names of DHP-BD (timm backbones, rectangular input).

Stores the class probabilities of three views of every image to read, and the pooled image features. Accuracy is printed for
validation images only. The recipe (128 x 384, AdamW 1e-4, 40 epochs, moving average of the weights, mixup/cutmix, no mirror
images) follows the public repository Shams-Sajid-Rahman/bangla-prescription-analyzer, whose best models are the strongest
published results on this dataset; the code and the image changes are our own.
Usage: python train_cls.py --arch convnext_small.fb_in22k_ft_in1k_384 --tag cnxS --job fold0 --epochs 40 --out OUT
"""
import argparse
import json
import math
import os
import time

import numpy as np
import timm
import timm.optim
import timm.utils
import torch
from timm.data.mixup import Mixup
from timm.loss import SoftTargetCrossEntropy

import common as C
import gpu_data as G

ap = argparse.ArgumentParser()
ap.add_argument("--arch", required=True)
ap.add_argument("--tag", required=True)
ap.add_argument("--job", required=True)  # fold<k>: train part, read validation; full: train + validation, read test
ap.add_argument("--out", required=True)
ap.add_argument("--epochs", type=int, default=40)
ap.add_argument("--lr", type=float, default=1e-4)
ap.add_argument("--bs", type=int, default=32)
ap.add_argument("--h", type=int, default=128)
ap.add_argument("--w", type=int, default=384)
ap.add_argument("--synth", type=float, default=0.0)  # synthetic images of the 78 names per real image
ap.add_argument("--rx", type=int, default=0)  # 1: add RxHandBD training images that show one of the 78 names
ap.add_argument("--drop", type=float, default=0.2)
ap.add_argument("--decay", type=float, default=0.0)  # layer-wise learning rate decay (0: off)
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--save", type=int, default=0)
a = ap.parse_args()
T0, HW = time.time(), (a.h, a.w)
torch.manual_seed(a.seed), np.random.seed(a.seed)
os.makedirs(a.out, exist_ok=True)
NAME = f"{a.tag}_{a.job}" + (f"_s{a.seed}" if a.seed else "")
gpu, DT, DEV = G.GPU, G.DT, G.DEV


def say(*x):
    print(f"[{NAME} {(time.time() - T0) / 60:.1f}m]", *x, flush=True)


df = C.load(os.environ["RX_DIR"], os.environ["DHP_DIR"], os.environ.get("COPIES", "copies.json"))
train, read = C.split(df, a.job)
names = sorted(set(df[(df.set == "dhp") & (df.split == "train")].text))
idx = {n: i for i, n in enumerate(names)}
train = train[(train.set == "dhp") | ((train.set == "rx") & train.text.isin(names) & bool(a.rx))].reset_index(drop=True)
read = read[read.set == "dhp"].reset_index(drop=True)
if a.limit:
    train, read = train.sample(a.limit, random_state=0).reset_index(drop=True), read.head(64)
real = G.Bank(list(zip(train.path, train.set, train.text)))
bank = G.Bank(list(zip(read.path, read.set, read.text)))
syn = G.synthetic(a.limit or 6000, names, names, names, os.environ["FONT_DIR"], os.environ.get("CACHE_DIR", "/tmp/cache")) if a.synth else None
if syn:  # words with an added "tab." or strength are not one of the 78 classes
    ok = [i for i, t in enumerate(syn.text) if t in idx]
    syn_ids = np.array(ok)
say(f"{gpu} train {train.groupby('set').size().to_dict()} read {len(read)} synthetic {len(syn_ids) if syn else 0}")

kw = {"img_size": HW} if any(x in a.arch for x in ("vit", "eva", "swin", "beit", "deit", "maxvit")) else {}
local = os.environ.get("TIMM_LOCAL")
model = timm.create_model(a.arch, pretrained=True, num_classes=len(names), drop_path_rate=a.drop, **kw, **({"pretrained_cfg_overlay": {"file": f"{local}/{a.arch}/model.safetensors"}} if local else {})).to(DEV)
cfg = model.pretrained_cfg
MEAN, STD = (torch.tensor(cfg[k], device=DEV).view(1, 3, 1, 1) for k in ("mean", "std"))


def pixels(gray):
    return (gray.expand(-1, 3, -1, -1) / 255 - MEAN) / STD


groups = timm.optim.param_groups_layer_decay(model, 0.05, layer_decay=a.decay) if a.decay else timm.optim.param_groups_weight_decay(model, 0.05)
opt = torch.optim.AdamW(groups, lr=a.lr)
n_syn = int(a.synth * len(real)) if syn else 0
per = (len(real) + n_syn) // a.bs
total = a.epochs * per
for g_ in opt.param_groups:
    g_["base"] = a.lr * g_.get("lr_scale", 1.0)
mix = Mixup(mixup_alpha=0.2, cutmix_alpha=0.5, prob=0.6, switch_prob=0.4, label_smoothing=0.1, num_classes=len(names))
ema = timm.utils.ModelEmaV3(model, decay=0.9995, use_warmup=True)
scaler, lossf, step = torch.amp.GradScaler(enabled=DT == torch.float16), SoftTargetCrossEntropy(), 0
gen, rng = torch.Generator(DEV).manual_seed(a.seed), np.random.default_rng(a.seed)


@torch.no_grad()
def predict(m):
    m.eval()
    out = []
    for i in range(0, len(bank), 32):
        b = bank.batch(range(i, min(i + 32, len(bank))))
        with G.autocast():
            out.append(torch.stack([m(pixels(G.render(b, HW, view=v))).float().softmax(-1) for v in range(3)], 1).cpu())
    return torch.cat(out).numpy()


gold = np.array([idx[t] for t in read.text])
for ep in range(a.epochs):
    model.train()
    order = np.concatenate([np.arange(len(real)), -1 - rng.choice(syn_ids, n_syn)]) if n_syn else np.arange(len(real))
    rng.shuffle(order)
    run = []
    for j in range(0, len(order) - a.bs + 1, a.bs):
        q = order[j:j + a.bs]
        g_, t_ = [], []
        for bk, k in ((real, q[q >= 0]), (syn, -1 - q[q < 0])):
            if len(k):
                b = bk.batch(k)
                g_.append(G.render(b, HW, train=True, gen=gen))
                t_ += b[4]
        x = torch.cat(g_)
        for i in np.where(rng.random(len(x)) < 0.25)[0]:  # hide a narrow vertical strip
            w = int(rng.uniform(0.04, 0.14) * a.w)
            s = int(rng.integers(0, a.w - w))
            x[i, :, :, s:s + w] = x[i].amax()
        f = min(1, (step + 1) / (2 * per)) * (0.01 + 0.99 * 0.5 * (1 + math.cos(math.pi * step / total)))
        for p_ in opt.param_groups:
            p_["lr"] = p_["base"] * f
        x, y = mix(pixels(x), torch.tensor([idx[t] for t in t_], device=DEV))
        with G.autocast():
            loss = lossf(model(x).float(), y)
        scaler.scale(loss).backward()
        scaler.unscale_(opt)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
        scaler.step(opt), scaler.update(), opt.zero_grad(set_to_none=True)
        ema.update(model, step=step)
        step += 1
        run.append(loss.detach())
    if ep % 10 == 9 or ep in (0, a.epochs - 1):
        msg = f"epoch {ep + 1} loss {torch.stack(run).mean().item():.3f} peak {G.peak():.1f}G"
        if a.job.startswith("fold"):
            p = predict(ema.module)
            msg += f" validation {(p[:, 0].argmax(1) == gold).mean():.4f} with three views {(p.mean(1).argmax(1) == gold).mean():.4f}"
        say(msg)
p = predict(ema.module)
with open(f"{a.out}/{NAME}.jsonl", "w", encoding="utf-8") as f:
    for r, q in zip(read.itertuples(index=False), p):
        f.write(json.dumps({"set": r.set, "split": r.split, "image": r.image, "gold": r.text, "p": [[round(float(z), 6) for z in v] for v in q]}) + "\n")
res = {"name": NAME, "args": vars(a), "names": names, "minutes": (time.time() - T0) / 60, "gpu": gpu, "timm": timm.__version__, "torch": torch.__version__, "train_images": len(train)}
if a.job.startswith("fold"):
    res["validation"] = {"one_view": float((p[:, 0].argmax(1) == gold).mean()), "views": float((p.mean(1).argmax(1) == gold).mean()), "logloss": float(-np.log(p.mean(1)[np.arange(len(gold)), gold] + 1e-9).mean())}
    say("RESULT", json.dumps(res["validation"]))
json.dump(res, open(f"{a.out}/{NAME}.json", "w"), indent=1)
if a.save:
    torch.save(ema.module.state_dict(), f"{a.out}/{NAME}.pt")
say("done")
