"""Clean rerun, step 1: read RxHandBD validation and test words with the shipped TrOCR-small checkpoint.

Nothing is tuned here. For every word image we store the 4-best beam outputs with scores and the
recogniser's own log-likelihood of nearby lexicon entries, so that step 2 (gate_eval.py) can compare
gates without touching the images again.

Splits are the ones used in training (ml/experiments/kaggle/hw-trocr-rxhand/run.py):
  validation = Train_Label.csv sampled with frac=0.1, random_state=0 (446 words)
  test       = Test_Labels.csv (1,115 words)
Lexicons (never built from the labels of the split being read):
  validation -> labels of the remaining 4,017 training words
  test       -> labels of all 4,463 official training words
  both       -> brand names from the public-domain "Assorted Medicine Dataset of Bangladesh" (Kaggle, CC0)

Usage: python trocr_infer.py --split val --shard 0 --shards 3 --out DIR [--limit N]
"""
import argparse
import csv
import json
import os
import random
import time

os.environ.setdefault("USE_HUB_KERNELS", "NO")
if __name__ == "__main__":
    os.environ["CUDA_VISIBLE_DEVICES"] = ""  # the GPU slice belongs to other projects right now
import pandas as pd
import torch
from PIL import Image
from rapidfuzz import fuzz, process
from transformers import TrOCRProcessor, VisionEncoderDecoderModel
from transformers.modeling_outputs import BaseModelOutput

DATA = os.environ.get("AASTHA_DATA", os.path.expanduser("~/AASTHA/data/external"))
ROOT = f"{DATA}/rxhandbd/extracted"
CKPT = os.path.join(os.environ.get("AASTHA_MODELS_DIR", os.path.expanduser("~/AASTHA/models")), "trocr_rxhand")
MEDS = f"{DATA}/bd_medicines/extracted/medicine.csv"


def load_split():
    tr = pd.read_csv(f"{ROOT}/Train_Label.csv").dropna()
    te = pd.read_csv(f"{ROOT}/Test_Labels.csv").dropna()
    tr["path"] = tr.Images.map(lambda f: os.path.join(ROOT, "Train_Set", f))
    te["path"] = te.Images.map(lambda f: os.path.join(ROOT, "Test_Set", f))
    assert len(tr) == 4463 and len(te) == 1115, "label sheets changed"  # every listed image exists in the full dataset (checked on the H200 VM)
    tr["Text"], te["Text"] = tr.Text.astype(str).str.strip(), te.Text.astype(str).str.strip()
    va = tr.sample(frac=0.1, random_state=0)
    return tr.drop(va.index), va, te


def held_types(tr, k, folds=4):
    """Word types that the fold-k reader never sees (kaggle_reader/job.py)."""
    types = sorted({w.lower() for w in tr.Text})
    random.Random(0).shuffle(types)
    return set(types[k::folds])


def brands():
    with open(MEDS, encoding="utf-8") as f:
        return sorted({r["brand name"].strip() for r in csv.DictReader(f) if r["brand name"].strip()})


def share_image(attn):
    """Cross-attention looks at the same image for every candidate spelling. Fold (candidates, tokens) into one
    row so that the image keys and values are computed once instead of once per candidate (same result, ~10x faster)."""
    orig = attn.forward

    def forward(hidden_states, key_value_states=None, **kw):
        n, k, d = hidden_states.shape
        if key_value_states is not None and key_value_states.shape[0] == 1 and n > 1:
            out = orig(hidden_states.reshape(1, n * k, d), key_value_states=key_value_states, **kw)
            return (out[0].reshape(n, k, d), *out[1:])
        return orig(hidden_states, key_value_states=key_value_states, **kw)

    attn.forward = forward


def write_records(model, proc, df, own, med, path, dev="cpu"):
    """One JSON line per word image: beam outputs, nearby lexicon entries and the reader's log-likelihood of each."""
    tok = proc.tokenizer
    start, pad = model.generation_config.decoder_start_token_id, model.generation_config.pad_token_id
    own_low, med_low = [w.lower() for w in own], [w.lower() for w in med]

    def loglik(enc, texts):
        """Total log-probability (with end token) of each text given the encoded image."""
        ids = tok(texts, padding=True, truncation=True, max_length=24, return_tensors="pt").input_ids.to(dev)
        dec = torch.cat([torch.full((len(texts), 1), start, device=dev), ids[:, :-1]], 1)
        enc = enc if dev == "cpu" else enc.expand(len(texts), -1, -1)  # on the CPU share_image() keeps a single copy
        out = model.decoder(input_ids=dec, encoder_hidden_states=enc, use_cache=False).logits
        lp = out.log_softmax(-1).gather(-1, ids[..., None])[..., 0]
        mask = ids != pad
        return (lp * mask).sum(1).tolist(), mask.sum(1).tolist()

    t0 = time.time()
    with open(path, "w", encoding="utf-8") as f, torch.no_grad():
        for n, (img, gold, p) in enumerate(zip(df.Images, df.Text, df.path), 1):
            px = proc(images=Image.open(p).convert("RGB"), return_tensors="pt").pixel_values.to(dev)
            enc = model.encoder(px)
            g = model.generate(encoder_outputs=BaseModelOutput(last_hidden_state=enc.last_hidden_state), max_new_tokens=24,
                               num_beams=4, num_return_sequences=4, return_dict_in_generate=True, output_scores=True)
            hyps = [s.strip() for s in tok.batch_decode(g.sequences, skip_special_tokens=True)]
            nb = list(zip(hyps, [round(x, 5) for x in g.sequences_scores.tolist()]))
            cand = {}
            for name, words, low in (("own", own, own_low), ("med", med, med_low)):
                hit = {}
                for h in dict.fromkeys(hyps):
                    for _, s, i in process.extract(h.lower(), low, scorer=fuzz.ratio, limit=12) if h else []:
                        hit[words[i].lower()] = max(s, hit.get(words[i].lower(), 0))
                cand[name] = [w for w, _ in sorted(hit.items(), key=lambda t: -t[1])[:20]]
            words = list(dict.fromkeys([h.lower() for h in hyps if h] + cand["own"] + cand["med"]))
            forms = [(w, v) for w in words for v in dict.fromkeys([w, w.capitalize(), w.upper()])]
            forms += [(h.lower(), h) for h in dict.fromkeys(hyps) if h]
            enc_h = enc.last_hidden_state
            if getattr(model, "enc_to_dec_proj", None) is not None and model.encoder.config.hidden_size != model.decoder.config.hidden_size \
                    and model.decoder.config.cross_attention_hidden_size is None:
                enc_h = model.enc_to_dec_proj(enc_h)
            ll, nt = loglik(enc_h, [v for _, v in forms])
            best = {}
            for (w, v), s, k in zip(forms, ll, nt):
                if w not in best or s > best[w][0]:
                    best[w] = (round(s, 4), k)
            f.write(json.dumps({"image": img, "gold": gold, "nbest": nb, "own": cand["own"], "med": cand["med"],
                                "ll": best}, ensure_ascii=False) + "\n")
            if n % 25 == 0:
                f.flush()
                print(f"{n}/{len(df)} {(time.time() - t0) / n:.2f}s/img", flush=True)
    print(f"done {len(df)} in {(time.time() - t0) / 60:.1f} min -> {path}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["val", "test"], required=True)
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=1)
    ap.add_argument("--threads", type=int, default=1)  # this VM slows down sharply with more
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    torch.set_num_threads(a.threads)
    os.makedirs(a.out, exist_ok=True)

    tr, va, te = load_split()
    df = va if a.split == "val" else te
    own = sorted(set(tr.Text)) if a.split == "val" else sorted(set(tr.Text) | set(va.Text))
    med = brands()
    print(f"train {len(tr)} val {len(va)} test {len(te)} | lexicon {len(own)} | brands {len(med)}", flush=True)
    if a.split == "test" and a.shard == 0:  # vocabulary for scoring test words: training labels and the public list only
        json.dump({"own": own, "med": med}, open(f"{a.out}/lexicon_test.json", "w", encoding="utf-8"), ensure_ascii=False)
    df = df.iloc[a.shard :: a.shards]
    if a.limit:
        df = df.head(a.limit)

    proc = TrOCRProcessor.from_pretrained(CKPT)
    model = VisionEncoderDecoderModel.from_pretrained(CKPT).eval()
    for layer in model.decoder.model.decoder.layers:
        share_image(layer.encoder_attn)
    write_records(model, proc, df, own, med, f"{a.out}/{a.split}_{a.shard}.jsonl")


if __name__ == "__main__":
    main()
