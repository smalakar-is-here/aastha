"""Example figure of the paper: a stolen page next to its original, and what the service answers.

The campaign is not picked by its result: it is the first one of a separate random seed (77, neither tuning nor test
data) that has an English appeal and stolen documents with a replaced name line; its first page is shown. Models and cut-offs are the frozen
ones. The hospital name and the payment number are hidden, because hospitals are real and a number could belong to someone.
  python build_block.py --seed 77 --n 300 --out DIR/example
  python example_figure.py --dir DIR --block DIR/example/block_77.pkl --out DIR/figs
"""
import argparse
import base64
import io
import json
import os
import pickle
import re
import textwrap

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import __main__
import risk_eval2 as risk_eval
from aastha_ml.common.schemas import CampaignIn, CaseMatch
from aastha_ml.document_ai.gazetteer import HOSPITALS
from aastha_ml.pipeline import Analyzer
from aastha_ml.risk.scorer import linking_signals
import service_fixes  # noqa: F401
from risk_eval2 import FEATS, REL, decide, link_probs, table
from synth_v7b import BenchGenerator

ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True)
ap.add_argument("--block", required=True)
ap.add_argument("--seed", type=int, default=77)
ap.add_argument("--n", type=int, default=300)
ap.add_argument("--out", required=True)
ap.add_argument("--fonts", default="/work/fonts/extra")
a = ap.parse_args()
for name, v in vars(risk_eval).items():
    if isinstance(v, type):
        setattr(__main__, name, v)  # the models were pickled by the protocol script
prot, pk = json.load(open(f"{a.dir}/risk_protocol.json")), pickle.load(open(f"{a.dir}/risk_models.pkl", "rb"))
b, camps = pickle.load(open(a.block, "rb")), BenchGenerator(a.seed).dataset(a.n)
cut = prot["matcher"]["min_probability"]
P = link_probs(pk["matcher"], b)
t, k = table(b, P, cut), decide(P, cut)
score = pk["models"][prot["chosen"]].score(t)

own = lambda c: any(ln == f"Patient Name: {c.truth['name_en']}" for ln in c.documents[0].lines)  # noqa: E731
i = next(j for j, c in enumerate(camps) if c.faults == ["doc_reuse"] and c.language == "en" and own(c))
c, src = camps[i], next(x for x in camps if x.campaign_id == camps[i].linked_to[0])
pairs = [(int(b["cj"][p]), REL[k[p]], float(P[p, k[p]]), int(p)) for p in np.nonzero(b["ci"] == i)[0] if k[p]]
low, high = prot["three_way_cutoffs"]["0.05"]["latin"]
route = "priority" if score[i] >= high else "low concern" if score[i] < low else "review"
rec, docs, sig = Analyzer(use_matcher=False).build_record(CampaignIn(**c.to_api()))
sig += linking_signals([CaseMatch(campaign_id=camps[j].campaign_id, score=p, relation=r) for j, r, p, _ in pairs])
hd = {f: float(v) for f, v in zip(b["features"], b["X"][pairs[0][3]])} if pairs else {}
info = {"campaign": c.campaign_id, "source": src.campaign_id, "campaigns_before": i, "candidates": int((b["ci"] == i).sum()), "links": [(camps[j].campaign_id, r, round(p, 4)) for j, r, p, _ in pairs],
        "pair_features": hd, "score": float(score[i]), "route": route, "cutoffs": [low, high], "signals": [(s.code, s.severity, s.message_en, s.message_bn) for s in sig],
        "inputs": {f: float(v) for f, v in zip(FEATS, t["F"][i])}, "claim": rec.fields.model_dump(mode="json"), "lines_copy": c.documents[0].lines, "lines_source": [d.lines for d in src.documents]}
info["claim"].pop("phone_hmac", None)
hide = sorted({x for h in HOSPITALS for x in ([h] if isinstance(h, str) else [str(y) for y in (h.values() if isinstance(h, dict) else h)])} | {c.truth["hospital"]}, key=len, reverse=True)
info["text"] = re.sub(r"01[3-9][0-9]{8}", "01XXXXXXXXX", c.text)
json.dump(info, open(f"{a.out}/example.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(info, ensure_ascii=False, indent=1))
for n, d in (("copy", c.documents[0]), ("source", next(d for d in src.documents if d.origin == c.documents[0].origin))):
    Image.open(io.BytesIO(base64.b64decode(d.image_b64))).save(f"{a.out}/example_{n}.png")
