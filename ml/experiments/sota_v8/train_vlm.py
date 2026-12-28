"""Fine-tune an open vision-language or OCR model (LoRA) to read one handwritten word, then store what it reads.

One JSON line per image: beam search readings, and for each candidate spelling the log-probability under three views of
the image. Candidates are the readings and their nearest neighbors in the word lists (labels of the training images, public
medicine list); for DHP-BD all 78 names. Accuracy is printed for selection runs only, never for test images.

Usage: python train_vlm.py --model Qwen/Qwen3-VL-4B-Instruct --tag q3vl4b --job fold0 --epochs 6 --out OUT [options]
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
import torch
import transformers
from transformers import AutoModelForImageTextToText, AutoProcessor

import common as C
import gpu_data as G

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True)
ap.add_argument("--tag", required=True)
ap.add_argument("--job", required=True)  # fold0..fold4, full
ap.add_argument("--out", required=True)
ap.add_argument("--epochs", type=float, default=6)
ap.add_argument("--lr", type=float, default=2e-4)
ap.add_argument("--bs", type=int, default=32)
ap.add_argument("--micro", type=int, default=0)  # images per backward pass; 0: found by trial
ap.add_argument("--rank", type=int, default=32)
ap.add_argument("--synth", type=float, default=0.5)  # synthetic words per real word
ap.add_argument("--canvas", default="192x448")
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--prompt", default="Read the handwritten word.")
ap.add_argument("--dtype", default="auto")  # fp16 | bf16 | auto
ap.add_argument("--bits", type=int, default=16)  # 4: NF4 base weights
ap.add_argument("--full_ft", type=int, default=0)  # train all weights instead of LoRA
ap.add_argument("--dropout", type=float, default=0.05)
ap.add_argument("--smooth", type=float, default=0.0)
ap.add_argument("--beams", type=int, default=8)
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--read", default="rx,dhp")  # datasets to read after training
ap.add_argument("--save", type=int, default=0)
ap.add_argument("--parts", default="rx,dhp")  # training data
a = ap.parse_args()

T0, DEV, gpu = time.time(), G.DEV, G.GPU
MODEL = os.path.join(os.environ["HF_LOCAL"], a.model.split("/")[-1]) if os.environ.get("HF_LOCAL") else a.model
DT = {"fp16": torch.float16, "bf16": torch.bfloat16, "fp32": torch.float32}.get(a.dtype, G.DT)
a.dtype = str(DT).split(".")[1]
random.seed(a.seed), np.random.seed(a.seed), torch.manual_seed(a.seed)
os.makedirs(a.out, exist_ok=True)
NAME = f"{a.tag}_{a.job}" + (f"_s{a.seed}" if a.seed else "")
HW = tuple(map(int, a.canvas.split("x")))


def say(*x):
    print(f"[{NAME} {(time.time() - T0) / 60:.1f}m]", *x, flush=True)


# ---------- data ----------
df = C.load(os.environ["RX_DIR"], os.environ["DHP_DIR"], os.environ.get("COPIES", "copies.json"))
train, read = C.split(df, a.job)
read = read[read.set.isin(a.read.split(","))]
train = train[train.set.isin(a.parts.split(","))]
brand, generic = C.medicines(os.environ["MED_CSV"])
own = sorted(set(train[train.set == "rx"].text))
names78 = sorted(set(df[(df.set == "dhp") & (df.split == "train")].text))
assert len(names78) == 78
if a.limit:
    train, read = train.sample(a.limit, random_state=0), read.sample(max(16, a.limit // 4), random_state=0)
train, read = train.reset_index(drop=True), read.reset_index(drop=True)
real = G.Bank(list(zip(train.path, train.set, train.text)))
syn = G.synthetic(a.limit or 24000, brand, generic, [], os.environ["FONT_DIR"], os.environ.get("CACHE_DIR", "/tmp/cache")) if a.synth else None
say(f"{gpu} {a.dtype} | train {train.groupby('set').size().to_dict()} read {read.groupby(['set', 'split']).size().to_dict()} | lists {len(own)} {len(brand)} | synthetic {len(syn) if syn else 0}")

proc = AutoProcessor.from_pretrained(MODEL)
tok = proc.tokenizer
kw = {}
if a.bits == 4:
    from transformers import BitsAndBytesConfig
    kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=DT, bnb_4bit_use_double_quant=True)
model = AutoModelForImageTextToText.from_pretrained(MODEL, dtype=DT, attn_implementation="sdpa", device_map={"": 0 if DEV == "cuda" else "cpu"}, **kw)

MSG = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": a.prompt}]}]
try:
    HEAD = proc.apply_chat_template(MSG, add_generation_prompt=True, tokenize=False, enable_thinking=False)
except Exception:
    HEAD = tok.apply_chat_template(MSG, add_generation_prompt=True, tokenize=False)
eos = model.generation_config.eos_token_id
eos = eos[0] if isinstance(eos, (list, tuple)) else eos if eos is not None else tok.eos_token_id
if "<|im_end|>" in HEAD:
    eos = tok.convert_tokens_to_ids("<|im_end|>")
EOS = tok.convert_ids_to_tokens(eos)
PAD = tok.pad_token_id if tok.pad_token_id is not None else eos
n_head = len(tok(HEAD, add_special_tokens=False).input_ids)
_ids = {}


def target_ids(t):
    """Token ids of the answer (with the end token) as they appear after the prompt."""
    if t not in _ids:
        _ids[t] = tok(HEAD + t + EOS, add_special_tokens=False).input_ids[n_head:]
    return _ids[t]


def pixels(gray):
    """Gray images (B, 1, H, W) in 0..255 -> what the model's own image processor makes of them."""
    x = gray.round().to(torch.uint8).expand(-1, 3, -1, -1)
    return {k: v.to(DEV) if torch.is_tensor(v) else v for k, v in proc.image_processor(images=list(x), return_tensors="pt", device=DEV).items()}


# The prompt is the same for every image because all images have one size: build it once.
one = proc(text=[HEAD], images=[torch.full((3, *HW), 255, dtype=torch.uint8)], return_tensors="pt")
TEXT = {k: v.to(DEV) for k, v in one.items() if torch.is_tensor(v) and v.dim() == 2 and v.shape == one["input_ids"].shape}
IMG_KEYS = [k for k in one if k not in TEXT]
P0 = TEXT["input_ids"].shape[1]
say("prompt", repr(HEAD[-90:]), "end", repr(EOS), eos, "example", [tok.decode([i]) for i in target_ids("m-lucas 10")], "prompt tokens", P0, {k: tuple(one[k].shape) for k in IMG_KEYS if torch.is_tensor(one[k])})


def with_answers(n, answers=None):
    """Text inputs for n images; answers = list of token id lists appended to the prompt (right padding)."""
    x = {k: v.expand(n, -1) for k, v in TEXT.items()}
    if answers is None:
        return x, None
    L = max(map(len, answers))
    y = torch.full((n, L), -100)
    for i, t in enumerate(answers):
        y[i, :len(t)] = torch.tensor(t)
    y = y.to(DEV)
    out = {}
    for k, v in x.items():
        add = y.masked_fill(y < 0, PAD) if k == "input_ids" else (y >= 0).to(v.dtype) if k == "attention_mask" else torch.zeros_like(y, dtype=v.dtype)
        out[k] = torch.cat([v, add], 1)
    return out, y


# ---------- training ----------
if a.full_ft:
    model.requires_grad_(True)
else:
    from peft import LoraConfig, get_peft_model
    model.requires_grad_(False)
    model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=a.rank, lora_dropout=a.dropout, target_modules="all-linear", exclude_modules=r".*lm_head.*"))
params = [p for p in model.parameters() if p.requires_grad]
say(f"trainable {sum(p.numel() for p in params) / 1e6:.1f}M of {sum(p.numel() for p in model.parameters()) / 1e6:.0f}M, loaded with {torch.cuda.memory_allocated() / 2**30 if DEV == "cuda" else 0:.1f}G")
n_syn = int(a.synth * len(real)) if syn else 0
steps = (len(real) + n_syn) // a.bs
total = int(a.epochs * steps)
opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.01, betas=(0.9, 0.99))
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / max(1, 0.05 * total)) * (0.03 + 0.97 * 0.5 * (1 + math.cos(math.pi * min(1, s / max(1, total))))))
scaler = torch.amp.GradScaler(enabled=DT == torch.float16)
gen = torch.Generator(DEV).manual_seed(a.seed)
rng = np.random.default_rng(a.seed)


def loss_of(gray, texts):
    x, y = with_answers(len(texts), [target_ids(t) for t in texts])
    with torch.autocast(DEV, dtype=DT, enabled=DT != torch.float32):
        lo = model(**x, **pixels(gray), logits_to_keep=y.shape[1] + 1, use_cache=False).logits
    return torch.nn.functional.cross_entropy(lo[:, :-1].float().flatten(0, 1), y.flatten(), ignore_index=-100, label_smoothing=a.smooth)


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
longest = sorted(range(len(real)), key=lambda i: -len(target_ids(real.text[i])))


def trial(m):
    b = real.batch(longest[:m])
    scaler.scale(loss_of(G.render(b, HW, train=True, gen=gen), b[4])).backward()


micro = fits(trial)
step, seen, run, bad, t_train = 0, 0, [], 0, time.time()
while step < total:
    order = np.concatenate([np.arange(len(real)), -1 - rng.integers(0, len(syn), n_syn)]) if n_syn else np.arange(len(real))
    rng.shuffle(order)
    for j in range(0, len(order) - a.bs + 1, a.bs):
        q, ok = order[j:j + a.bs], True
        q = np.concatenate([q[q >= 0], q[q < 0]])
        for k in range(0, len(q), micro):
            z, g, texts = q[k:k + micro], [], []
            for bank, idx in ((real, z[z >= 0]), (syn, -1 - z[z < 0])):
                if len(idx):
                    b = bank.batch(idx)
                    g.append(G.render(b, HW, train=True, gen=gen))
                    texts += b[4]
            loss = loss_of(torch.cat(g), texts)
            if not torch.isfinite(loss):
                ok = False
                break
            scaler.scale(loss * len(z) / len(q)).backward()
            run.append(loss.detach())
        if not ok:
            bad += 1
            if bad > 30:
                raise SystemExit(f"loss is not finite at step {step}")
            opt.zero_grad(set_to_none=True)
            continue
        seen += len(q)
        scaler.unscale_(opt)
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        scaler.step(opt), scaler.update(), sched.step(), opt.zero_grad(set_to_none=True)
        step += 1
        if step in (5, 50) or step % 250 == 0:
            say(f"step {step}/{total} loss {torch.stack(run[-50:]).mean().item():.3f} skipped {bad} {seen / (time.time() - t_train):.1f} img/s peak {G.peak():.1f}G")
        if step == 60:  # stop early if the time limit of the machine would be reached; finished jobs are then saved
            left = float(os.environ.get("T_END", "inf")) - time.time() - 2700
            need = (total - step) * (time.time() - t_train) / step
            say(f"about {need / 3600:.1f} h of training left")
            if need > left:
                raise SystemExit(f"not enough time: {need / 3600:.1f} h needed, {left / 3600:.1f} h left")
        if step >= total:
            break
loss_end = torch.stack(run[-200:]).mean().item()
say(f"trained, loss {loss_end:.3f}")
del opt, scaler
if DEV == "cuda":
    gc.collect(), torch.cuda.empty_cache()
model.eval()
if a.save or not (a.full_ft or a.limit):  # the adapter is small and saves the training if reading fails
    model.save_pretrained(f"{a.out}/{NAME}_weights")
if not a.full_ft and a.bits == 16:
    model = model.merge_and_unload()  # reading is faster without separate LoRA layers
    model.eval()


# ---------- reading ----------
bank = G.Bank(list(zip(read.path, read.set, read.text)))


@torch.no_grad()
def beams(idx):
    x, _ = with_answers(len(idx))
    with torch.autocast(DEV, dtype=DT, enabled=DT != torch.float32):
        g = model.generate(**x, **pixels(G.render(bank.batch(idx), HW)), max_new_tokens=24, num_beams=a.beams, num_return_sequences=a.beams, do_sample=False,
                           length_penalty=0.0, eos_token_id=eos, pad_token_id=PAD, return_dict_in_generate=True, output_scores=True)
    s = tok.batch_decode(g.sequences[:, P0:], skip_special_tokens=True)
    sc = g.sequences_scores.tolist()
    return [[(C.norm(s[i * a.beams + j]), round(sc[i * a.beams + j], 3)) for j in range(a.beams)] for i in range(len(idx))]


AT_ONCE = 16  # images per beam search, halved when the memory is full


def beams_in_parts(idx):
    global AT_ONCE
    out = []
    while len(out) < len(idx):
        try:
            out += beams(idx[len(out):len(out) + AT_ONCE])
            continue
        except torch.OutOfMemoryError:
            if AT_ONCE == 1:
                raise
        AT_ONCE //= 2
        gc.collect(), torch.cuda.empty_cache()
        say("images per beam search:", AT_ONCE)
    return out


def answers(cands):
    ids = [target_ids(c) for c in cands]
    y = torch.full((len(ids), max(map(len, ids))), -100)
    for i, t in enumerate(ids):
        y[i, :len(t)] = torch.tensor(t)
    return y.to(DEV)


def first_position():
    """Position number of the first answer token. All prompts have the same length and image size, so one number fits all rows."""
    d = [m.rope_deltas for m in model.modules() if getattr(m, "rope_deltas", None) is not None]
    return P0 + (int(d[0].flatten()[0]) if d else 0)


@torch.no_grad()
def loglik(gray, owner, cands, block=True):
    """log p(candidate | image). owner[i] = row of the image that candidate i belongs to. Every image is encoded once."""
    y, own_ = answers(cands), torch.tensor(owner, device=DEV)
    x, _ = with_answers(len(gray))
    with torch.autocast(DEV, dtype=DT, enabled=DT != torch.float32):
        o = model(**x, **pixels(gray), use_cache=True, logits_to_keep=1)
        past, logits, n = o.past_key_values, [o.logits[:, -1:].float()[own_]], y.shape[1] - 1
        if n:
            past.reorder_cache(own_)
            p = first_position()
            mask = torch.cat([x["attention_mask"][own_], (y[:, :-1] >= 0).to(x["attention_mask"].dtype)], 1)
            for i, j in [(0, n)] if block else [(k, k + 1) for k in range(n)]:
                # the positions are given because the models derive wrong ones for a text that continues a cache
                pos = torch.arange(p + i, p + j, device=DEV).view(1, 1, -1).expand(3, len(y), -1)
                logits.append(model(input_ids=y[:, i:j].clamp(min=0), attention_mask=mask[:, :P0 + j], position_ids=pos, past_key_values=past, use_cache=True).logits.float())
    lp = torch.cat(logits, 1).log_softmax(-1).gather(-1, y.clamp(min=0)[..., None])[..., 0]
    return (lp * (y >= 0)).sum(1)


def loglik_steps(gray, owner, cands):
    """The same token by token, for models with recurrent layers."""
    return loglik(gray, owner, cands, block=False)


@torch.no_grad()
def loglik_slow(gray, owner, cands):
    """The same without a cache; used to check loglik()."""
    out = []
    for i in range(0, len(cands), 24):
        x, y = with_answers(len(cands[i:i + 24]), [target_ids(c) for c in cands[i:i + 24]])
        with torch.autocast(DEV, dtype=DT, enabled=DT != torch.float32):
            lo = model(**x, **pixels(gray[torch.tensor(owner[i:i + 24], device=DEV)]), logits_to_keep=y.shape[1] + 1, use_cache=False).logits[:, :-1].float().log_softmax(-1)
        out.append((lo.gather(-1, y.clamp(min=0)[..., None])[..., 0] * (y >= 0)).sum(1))
    return torch.cat(out)


def in_parts(views, owner, cands):
    """Log-probabilities of all candidates under all views, as many rows at a time as fit into memory."""
    global score, ROWS
    out, k = [], 0
    while k < len(cands):
        o, c = owner[k:k + ROWS], cands[k:k + ROWS]
        used = sorted(set(o))
        try:
            z = [v[used] for v in views]
            pos = [used.index(i) for i in o]
            if score is None:
                slow = loglik_slow(z[0], pos, c)
                near = slow > slow.max() - 12
                for f in (loglik, loglik_steps, loglik_slow):
                    try:
                        gap = float((f(z[0], pos, c)[near] - slow[near]).abs().max())
                        say(f"cache check: {f.__name__}: largest difference among likely candidates {gap:.3f}")
                        if gap < 0.6:
                            score = f
                            break
                    except torch.OutOfMemoryError:
                        raise
                    except Exception as e:
                        say(f"cache check: {f.__name__} not usable:", repr(e)[:300])
                score = score or loglik_slow
            one_view = score is loglik_slow and not a.limit  # too slow for three views
            out.append(torch.stack([score(v, pos, c) for v in (z[:1] if one_view else z)], 1).expand(-1, len(z)).cpu())
            k += len(c)
        except torch.OutOfMemoryError:
            if ROWS < 8:
                raise
            ROWS //= 2
            gc.collect(), torch.cuda.empty_cache()
            say("rows at a time:", ROWS)
    return torch.cat(out).numpy()


rows, recs, B, score, ROWS = list(read.itertuples(index=False)), [], 16, None, 256
for i in range(0, len(rows), B):
    idx = list(range(i, min(i + B, len(rows))))
    for j, h in zip(idx, beams_in_parts(idx)):
        r, t = rows[j], [t for t, _ in h if t]
        near = {} if r.set == "dhp" else C.candidates(t, {"own": own, "brand": brand})
        c = list(dict.fromkeys(names78 + t)) if r.set == "dhp" else list(dict.fromkeys(t + near["own"] + near["brand"]))
        recs.append({"set": r.set, "split": r.split, "image": r.image, "gold": r.text, "hyps": h, "near": near, "cands": c})
    if i % 480 == 0:
        say(f"beams {i}/{len(rows)}")
B = 4
for i in range(0, len(rows), B):
    idx = list(range(i, min(i + B, len(rows))))
    owner = [k for k, j in enumerate(idx) for _ in recs[j]["cands"]]
    cands = [c for j in idx for c in recs[j]["cands"]]
    ll, p = in_parts([G.render(bank.batch(idx), HW, view=v) for v in range(3)], owner, cands), 0
    for j in idx:
        n = len(recs[j]["cands"])
        recs[j]["ll"] = {c: [round(float(z), 3) for z in ll[p + k]] for k, c in enumerate(recs[j].pop("cands"))}
        p += n
    if i % 400 == 0:
        say(f"candidates {i}/{len(rows)}")
with open(f"{a.out}/{NAME}.jsonl", "w", encoding="utf-8") as f:
    for d in recs:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")

res = {"name": NAME, "args": vars(a), "loss_end": loss_end, "skipped_steps": bad, "minutes": (time.time() - T0) / 60, "gpu": gpu, "transformers": transformers.__version__, "torch": torch.__version__,
       "train_images": len(train), "synthetic_per_epoch": n_syn}
if a.job.startswith("fold"):  # selection data only
    res.update(C.summary(recs, own, names78))
    say("RESULT", json.dumps({s: {k: round(v, 4) for k, v in res[s].items()} for s in ("rx", "dhp") if s in res}))
json.dump(res, open(f"{a.out}/{NAME}.json", "w"), indent=1)
say("done")
