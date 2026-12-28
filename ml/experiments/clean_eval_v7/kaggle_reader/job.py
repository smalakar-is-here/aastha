"""One training run of the handwriting reader (TrOCR-small on RxHandBD). Called by run.py, one process per GPU.

  fold<k>  trained without one quarter of the word types, then reads every training image of those types. The gates
           are tuned on these readings, because they show how the reader behaves on words it has never seen.
  seed<s>  the full training again with another random seed, to show the spread between runs. Reads the validation
           words and the test words; nothing is chosen from them.

Same recipe as the shipped reader (ml/experiments/kaggle/hw-trocr-rxhand/run.py). Every run keeps its last epoch, so
no run picks a checkpoint; for the shipped reader the best epoch by validation error was also the last one.
"""
import json
import os
import random
import sys
import time

import numpy as np
import torch
import transformers
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from transformers import TrOCRProcessor, VisionEncoderDecoderModel

import trocr_infer as R

NAME = "microsoft/trocr-small-handwritten"


class Words(Dataset):
    def __init__(self, df, proc):
        self.p, self.t, self.proc = df.path.tolist(), df.Text.tolist(), proc

    def __len__(self):
        return len(self.p)

    def __getitem__(self, i):
        img = Image.open(self.p[i]).convert("RGB")
        if random.random() < 0.7:
            w, h = img.size
            img = img.rotate(random.uniform(-4, 4), expand=True, fillcolor=(255, 255, 255))
            img = img.resize((max(8, int(w * random.uniform(0.85, 1.15))), h))
        lab = self.proc.tokenizer(self.t[i], max_length=24, truncation=True, padding="max_length").input_ids
        lab = [x if x != self.proc.tokenizer.pad_token_id else -100 for x in lab]
        return self.proc(images=img, return_tensors="pt").pixel_values[0], torch.tensor(lab)


def main(job, epochs, limit, out):
    t0, dev = time.time(), "cuda" if torch.cuda.is_available() else "cpu"
    kind, k = job[:4], int(job[4:])
    seed = k if kind == "seed" else 0
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    tr, va, te = R.load_split()
    med = R.brands()
    if kind == "fold":
        held = R.held_types(tr, k)
        new = tr.Text.str.lower().isin(held)
        train, reads = tr[~new], [(f"new_{k}", tr[new], sorted(set(tr[~new].Text)))]
        assert not {w.lower() for w in train.Text} & held
    else:
        train, reads = tr, [(f"val_s{k}", va, sorted(set(tr.Text))), (f"test_s{k}", te, sorted(set(tr.Text) | set(va.Text)))]
    if limit:
        train, reads = train.head(limit), [(n, d.head(12), w) for n, d, w in reads]
    print(f"[{job}] train {len(train)} images, {train.Text.str.lower().nunique()} word types; reads {[(n, len(d), len(w)) for n, d, w in reads]}", flush=True)

    proc = TrOCRProcessor.from_pretrained(NAME)
    model = VisionEncoderDecoderModel.from_pretrained(NAME).to(dev)
    g = model.generation_config
    for key, default in (("decoder_start_token_id", proc.tokenizer.cls_token_id), ("pad_token_id", proc.tokenizer.pad_token_id), ("eos_token_id", proc.tokenizer.sep_token_id)):
        v = next((x for x in (getattr(model.config, key, None), getattr(g, key, None), default) if x is not None))
        setattr(model.config, key, v)
        setattr(g, key, v)
    dl = DataLoader(Words(train, proc), batch_size=16, shuffle=True, num_workers=3, drop_last=True, persistent_workers=True)
    opt = torch.optim.AdamW(model.parameters(), lr=3e-5, weight_decay=0.01)
    total = epochs * len(dl)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, s / max(1, int(0.06 * total))) * max(0.0, (total - s) / total))
    scaler, hist = torch.amp.GradScaler(enabled=dev == "cuda"), []
    for ep in range(epochs):
        model.train()
        tot = 0.0
        for px, lab in dl:
            with torch.autocast(dev, dtype=torch.float16, enabled=dev == "cuda"):
                loss = model(pixel_values=px.to(dev), labels=lab.to(dev)).loss
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            sched.step()
            opt.zero_grad(set_to_none=True)
            tot += loss.item()
        hist.append(tot / len(dl))
        print(f"[{job}] epoch {ep} loss {hist[-1]:.3f} {(time.time() - t0) / 60:.1f} min", flush=True)
    model.eval()
    exact = {}
    for name, df, own in reads:
        R.write_records(model, proc, df, own, med, f"{out}/{name}.jsonl", dev)
        rows = [json.loads(x) for x in open(f"{out}/{name}.jsonl", encoding="utf-8")]
        if name[:4] != "test":  # test readings are only stored here; they are scored by gate_eval.py final
            exact[name] = float(np.mean([r["nbest"][0][0].lower() == r["gold"].lower() for r in rows]))
    json.dump({"job": job, "epochs": epochs, "loss": hist, "train_images": len(train), "exact_raw": exact, "minutes": (time.time() - t0) / 60,
               "torch": torch.__version__, "transformers": transformers.__version__, "device": torch.cuda.get_device_name(0) if dev == "cuda" else dev},
              open(f"{out}/{job}.json", "w"), indent=2)
    print(f"[{job}] done {exact} {(time.time() - t0) / 60:.1f} min", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
