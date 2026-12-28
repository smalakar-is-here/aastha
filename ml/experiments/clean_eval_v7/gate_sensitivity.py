"""Does the choice of the correction rule depend on the weight given to the held-out words? Tuning data only.

gate_eval.py gives the 446 validation words a weight of 70% and the words of the held-out readers 30%. Its header says
that the reader has seen nearly all validation words. That is wrong: 365 of 446 (81.8%) occur in the labels of the 4,017
training images, so the tuning mix holds about 0.3 + 0.7 x 0.182 = 43% words that are new to the reader. The script is
kept as it was run (its checksum is in gate_protocol.json); this file repeats the selection with other weights.
Usage: python gate_sensitivity.py --dir RESULTS --out FILE   (needs val_*.jsonl and new_*.jsonl, never reads test_*)
"""
import argparse
import contextlib
import glob
import io
import json
import os
import shutil
import tempfile

import gate_eval as G

ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()
res = {}
with tempfile.TemporaryDirectory() as d:
    for p in glob.glob(f"{a.dir}/val_[0-9].jsonl") + glob.glob(f"{a.dir}/new_[0-3].jsonl"):
        shutil.copy(p, d)
    for share in (0.05, 0.1, 0.2, 0.3, 0.4, 0.5):
        G.NEW_SHARE = share
        with contextlib.redirect_stdout(io.StringIO()):
            G.select(argparse.Namespace(dir=d, dry=False))
        P = json.load(open(f"{d}/gate_protocol.json"))
        res[str(share)] = {"best": P["best"], "chosen": P["chosen"], "setting": P["tuning"][P["chosen"]]["setting"], "scores": {k: v["score"] for k, v in P["tuning"].items()}}
        print(share, P["best"], P["chosen"], res[str(share)]["setting"], {k: round(v, 4) for k, v in res[str(share)]["scores"].items()}, flush=True)
        os.remove(f"{d}/gate_protocol.json")
json.dump(res, open(a.out, "w"), indent=2)
