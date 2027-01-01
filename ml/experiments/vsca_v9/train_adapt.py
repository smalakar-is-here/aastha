"""Fine-tune TrOCR (small, base, or large) on the same data and store the same records as train_vlm.py.

Usage: python train_trocr.py --model microsoft/trocr-large-handwritten --tag trocrL --job fold0 --epochs 12 --out OUT
"""
import argparse
import gc
import json
import math
import os
import random
import time

os.environ.setdefault("USE_HUB_KERNELS", "NO")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import numpy as np
import pandas as pd
import torch
import transformers
from transformers import AutoTokenizer, VisionEncoderDecoderModel
from transformers.modeling_outputs import BaseModelOutput

import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../sota_v8"))
import common as C
import gpu_data as G

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="microsoft/trocr-large-handwritten")
ap.add_argument("--tag", required=True)
ap.add_argument("--job", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--epochs", type=float, default=12)
ap.add_argument("--lr", type=float, default=2e-5)
ap.add_argument("--bs", type=int, default=16)
ap.add_argument("--micro", type=int, default=0)  # images per backward pass; 0: found by trial
ap.add_argument("--synth", type=float, default=0.5)
ap.add_argument("--smooth", type=float, default=0.1)
ap.add_argument("--ema", type=float, default=0.999)
ap.add_argument("--square", type=int, default=1)  # 1: squash to a square as in the original model
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--beams", type=int, default=8)
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--read", default="rx,dhp")  # datasets to read after training
ap.add_argument("--save", type=int, default=0)
ap.add_argument("--init", default="")  # weights to start from instead of the public model
ap.add_argument("--pseudo", default="")  # [[image, accepted reading]] of the unlabeled images that will be read
ap.add_argument("--repeat", type=int, default=2)
a = ap.parse_args()
T0, DEV, HW, gpu, DT = time.time(), G.DEV, (384, 384), G.GPU, G.DT
random.seed(a.seed), np.random.seed(a.seed), torch.manual_seed(a.seed)
os.makedirs(a.out, exist_ok=True)
NAME = f"{a.tag}_{a.job}" + (f"_s{a.seed}" if a.seed else "")
MODEL = os.path.join(os.environ["HF_LOCAL"], a.model.split("/")[-1]) if os.environ.get("HF_LOCAL") else a.model


if a.init:
    MODEL = a.init


def say(*x):
    print(f"[{NAME} {(time.time() - T0) / 60:.1f}m]", *x, flush=True)


df = C.load(os.environ["RX_DIR"], os.environ["DHP_DIR"], os.environ.get("COPIES", "copies.json"))
train, read = C.split(df, a.job)
read = read[read.set.isin(a.read.split(","))]
brand, generic = C.medicines(os.environ["MED_CSV"])
own = sorted(set(train[train.set == "rx"].text))
if a.pseudo:  # the true labels of these images are not used: their text is replaced by the accepted reading
    z = dict(json.load(open(a.pseudo)))
    p = read[(read.set == "rx") & read.image.isin(z)].copy()
    assert len(p) == len(z), "accepted words do not belong to the images of this job"
    p["text"] = p.image.map(z)
    train = pd.concat([train] + [p] * a.repeat)
names78 = sorted(set(df[(df.set == "dhp") & (df.split == "train")].text))
if a.limit:
    train, read = train.sample(a.limit, random_state=0), read.sample(max(8, a.limit // 4), random_state=0)
train, read = train.reset_index(drop=True), read.reset_index(drop=True)
real = G.Bank(list(zip(train.path, train.set, train.text)))
syn = G.synthetic(a.limit or 24000, brand, generic, [], os.environ["FONT_DIR"], os.environ.get("CACHE_DIR", "/tmp/cache")) if a.synth else None
say(f"{gpu} | train {train.groupby('set').size().to_dict()} read {read.groupby(['set', 'split']).size().to_dict()} synthetic {len(syn) if syn else 0}")

tok = AutoTokenizer.from_pretrained(MODEL)
model = VisionEncoderDecoderModel.from_pretrained(MODEL, dtype=torch.float32).to(DEV)
g = model.generation_config
for key, default in (("decoder_start_token_id", tok.cls_token_id), ("pad_token_id", tok.pad_token_id), ("eos_token_id", tok.sep_token_id)):
    v = next(x for x in (getattr(model.config, key, None), getattr(g, key, None), default) if x is not None)
    setattr(model.config, key, v), setattr(g, key, v)
START, PAD, EOS = g.decoder_start_token_id, g.pad_token_id, g.eos_token_id
model.encoder.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
_ids = {}


def ids_of(t):
    """Tokens of a word and the end mark. The tokenizer also adds a start mark, but the published models were trained without
    one (its loss is 20 to 35 before training, and it spoils the prediction of the first letters), so it is removed."""
    if t not in _ids:
        i = tok(t, add_special_tokens=True).input_ids
        assert i[0] == tok.cls_token_id and i[-1] == EOS
        _ids[t] = i[1:]
    return _ids[t]


def pixels(gray):
    """Scaled to [-1, 1] as in the original processor."""
    return (gray / 127.5 - 1).expand(-1, 3, -1, -1)


def pad(texts):
    y = [ids_of(t) for t in texts]
    out, m = torch.full((len(y), max(map(len, y))), PAD), torch.zeros((len(y), max(map(len, y))), dtype=torch.bool)
    for i, t in enumerate(y):
        out[i, :len(t)], m[i, :len(t)] = torch.tensor(t), True
    return out.to(DEV), m.to(DEV)


def shift(y):
    return torch.cat([torch.full((len(y), 1), START, device=y.device), y[:, :-1]], 1)


with torch.no_grad():  # what the untouched model reads (training images)
    b = real.batch(range(0, len(real), max(1, len(real) // 8)))
    with G.autocast():
        g_ = model.eval().generate(pixel_values=pixels(G.render(b, HW, square=bool(a.square))), max_new_tokens=16, num_beams=1)
    say("before training:", list(zip(b[4], tok.batch_decode(g_, skip_special_tokens=True))))
params = list(model.parameters())
opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.01)
n_syn = int(a.synth * len(real)) if syn else 0
total = int(a.epochs * ((len(real) + n_syn) // a.bs))
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / max(1, 0.06 * total)) * (0.02 + 0.98 * 0.5 * (1 + math.cos(math.pi * min(1, s / max(1, total))))))
scaler = torch.amp.GradScaler(enabled=DT == torch.float16)
ema = {n: p.detach().clone() for n, p in model.named_parameters()} if a.ema else None
gen, rng = torch.Generator(DEV).manual_seed(a.seed), np.random.default_rng(a.seed)


def loss_of(gray, texts):
    y, m = pad(texts)
    with G.autocast():
        lo = model(pixel_values=pixels(gray), decoder_input_ids=shift(y), use_cache=False).logits
    return torch.nn.functional.cross_entropy(lo.float().flatten(0, 1), y.masked_fill(~m, -100).flatten(), ignore_index=-100, label_smoothing=a.smooth)


def fits(step_of):
    """Largest part of a batch that fits into memory: a trial step with the longest answers, halved until it works."""
    m = a.micro or a.bs
    while True:
        try:
            for _ in range(2):
                step_of(m)
            model.zero_grad(set_to_none=True)
            if DEV != "cuda" or a.micro or m == 1 or torch.cuda.max_memory_reserved() < 0.93 * torch.cuda.get_device_properties(0).total_memory:
                break
        except torch.OutOfMemoryError:
            if m == 1:
                raise
        model.zero_grad(set_to_none=True)
        gc.collect(), torch.cuda.empty_cache(), torch.cuda.reset_peak_memory_stats()
        m //= 2
    say(f"batch {a.bs} in parts of {m}, peak {G.peak():.1f}G")
    return m


model.train()
longest = sorted(range(len(real)), key=lambda i: -len(ids_of(real.text[i])))


def trial(m):
    b = real.batch(longest[:m])
    scaler.scale(loss_of(G.render(b, HW, train=True, square=bool(a.square), gen=gen), b[4])).backward()


# the optimizer will need two more numbers per weight: reserve them during the trial
reserve = [torch.empty_like(p) for p in params for _ in range(2)]
micro = fits(trial)
del reserve
step, seen, run, t_train = 0, 0, [], time.time()
while step < total:
    order = np.concatenate([np.arange(len(real)), -1 - rng.integers(0, len(syn), n_syn)]) if n_syn else np.arange(len(real))
    rng.shuffle(order)
    for j in range(0, len(order) - a.bs + 1, a.bs):
        q = order[j:j + a.bs]
        q = np.concatenate([q[q >= 0], q[q < 0]])
        for k in range(0, len(q), micro):
            z, g_, texts = q[k:k + micro], [], []
            for bank, idx in ((real, z[z >= 0]), (syn, -1 - z[z < 0])):
                if len(idx):
                    b = bank.batch(idx)
                    g_.append(G.render(b, HW, train=True, square=bool(a.square), gen=gen))
                    texts += b[4]
            loss = loss_of(torch.cat(g_), texts)
            scaler.scale(loss * len(z) / len(q)).backward()
            run.append(loss.detach())
        seen += len(q)
        scaler.unscale_(opt)
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        scaler.step(opt), scaler.update(), sched.step(), opt.zero_grad(set_to_none=True)
        step += 1
        if ema:
            d = min(a.ema, (step + 1) / (step + 10))
            with torch.no_grad():
                torch._foreach_lerp_(list(ema.values()), [p.detach() for p in params], 1 - d)
        if step % 250 == 0 or step in (5, 50):
            say(f"step {step}/{total} loss {torch.stack(run[-100:]).mean().item():.3f} {seen / (time.time() - t_train):.1f} img/s peak {G.peak():.1f}G")
        if step == 60:  # stop early if the time limit of the machine would be reached; finished jobs are then saved
            left = float(os.environ.get("T_END", "inf")) - time.time() - 2700
            need = (total - step) * (time.time() - t_train) / step
            say(f"about {need / 3600:.1f} h of training left")
            if need > left:
                raise SystemExit(f"not enough time: {need / 3600:.1f} h needed, {left / 3600:.1f} h left")
        if step >= total:
            break
loss_end = torch.stack(run[-200:]).mean().item()
if ema:
    with torch.no_grad():
        torch._foreach_copy_(params, list(ema.values()))
del opt, scaler, ema
if DEV == "cuda":
    gc.collect(), torch.cuda.empty_cache()
model.eval().to(torch.float16 if DEV == "cuda" else torch.float32)
model.encoder.gradient_checkpointing_disable()
bank = G.Bank(list(zip(read.path, read.set, read.text)))


@torch.no_grad()
def encode(idx, view):
    e = model.encoder(pixels(G.render(bank.batch(idx), HW, view=view, square=bool(a.square))).to(model.dtype)).last_hidden_state
    p = getattr(model, "enc_to_dec_proj", None)
    use = p is not None and model.encoder.config.hidden_size != model.decoder.config.hidden_size and model.decoder.config.cross_attention_hidden_size is None
    return e, p(e) if use else e


@torch.no_grad()
def loglik(enc, cand):
    y, m = pad(cand)
    lo = model.decoder(input_ids=shift(y), encoder_hidden_states=enc.expand(len(cand), -1, -1), use_cache=False).logits.float().log_softmax(-1)
    return (lo.gather(-1, y[..., None])[..., 0] * m).sum(1)


rows, recs, B = list(read.itertuples(index=False)), [], 8
with torch.no_grad():
    for i in range(0, len(rows), B):
        idx = list(range(i, min(i + B, len(rows))))
        views = [encode(idx, v) for v in range(3)]
        g_ = model.generate(encoder_outputs=BaseModelOutput(last_hidden_state=views[0][0]), max_new_tokens=24, num_beams=a.beams, num_return_sequences=a.beams,
                            length_penalty=0.0, return_dict_in_generate=True, output_scores=True)
        s, sc = tok.batch_decode(g_.sequences, skip_special_tokens=True), g_.sequences_scores.tolist()
        for j, k in enumerate(idx):
            r = rows[k]
            hyp = [(C.norm(s[j * a.beams + b]), round(sc[j * a.beams + b], 3)) for b in range(a.beams)]
            h = [t for t, _ in hyp if t]
            near = {} if r.set == "dhp" else C.candidates(h, {"own": own, "brand": brand})
            c = list(dict.fromkeys(names78 + h)) if r.set == "dhp" else list(dict.fromkeys(h + near["own"] + near["brand"]))
            ll = torch.stack([loglik(v[1][j:j + 1], c) for v in views]).cpu().numpy()
            recs.append({"set": r.set, "split": r.split, "image": r.image, "gold": r.text, "hyps": hyp, "near": near,
                         "ll": {t: [round(float(z), 3) for z in ll[:, q]] for q, t in enumerate(c)}})
        if i % 400 == 0:
            say(f"read {i}/{len(rows)}")
with open(f"{a.out}/{NAME}.jsonl", "w", encoding="utf-8") as f:
    for d in recs:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")
res = {"name": NAME, "args": vars(a), "loss_end": loss_end, "minutes": (time.time() - T0) / 60, "gpu": gpu, "transformers": transformers.__version__, "torch": torch.__version__,
       "train_images": len(train), "synthetic_per_epoch": n_syn}
if a.job.startswith("fold"):  # selection data only
    res.update(C.summary(recs, own, names78))
    say("RESULT", json.dumps({s: {k: round(v, 4) for k, v in res[s].items()} for s in ("rx", "dhp") if s in res}))
json.dump(res, open(f"{a.out}/{NAME}.json", "w"), indent=1)
if a.save:
    model.save_pretrained(f"{a.out}/{NAME}_weights"), tok.save_pretrained(f"{a.out}/{NAME}_weights")
say("done")
