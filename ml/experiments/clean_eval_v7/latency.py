"""Clean rerun, step 6: how long each step takes on one CPU thread, through the production code.

  campaign  the registry is filled with --warm campaigns, the next --n are timed one by one (reading of images excluded)
  model     the matcher and the risk scorer selected in risk_protocol.json, one campaign at a time
  word      one handwritten word at a time: medicine classifier and word reader (validation images)
  page      one printed page at a time: the first rendered bills and hospital documents of pages.py

Usage: python latency.py --dir RESULTS --out FILE [--parts campaign,model,word,page]
"""
import argparse
import json
import os
import platform
import time

os.environ.setdefault("AASTHA_OCR_BACKEND", "none")
os.environ["CUDA_VISIBLE_DEVICES"] = ""
import numpy as np


def stats(ms):
    return {"n": len(ms), "p50": float(np.percentile(ms, 50)), "p95": float(np.percentile(ms, 95)), "mean": float(np.mean(ms))}


def timed(f, items):
    out = []
    for x in items:
        t = time.perf_counter()
        f(x)
        out.append(1000 * (time.perf_counter() - t))
    return stats(out)


def campaign(a):
    from aastha_ml.common.schemas import CampaignIn
    from aastha_ml.pipeline import Analyzer
    from aastha_ml.risk.scorer import linking_signals, score
    import service_fixes  # noqa: F401
    from synth_v7b import BenchGenerator

    camps = [CampaignIn(**c.to_api()) for c in BenchGenerator(9100).dataset(a.warm + a.n)]
    an, rows = Analyzer(), []
    for i, c in enumerate(camps):
        t0 = time.perf_counter()
        rec, _, sig = an.build_record(c)
        t1 = time.perf_counter()
        m = an.registry.find_matches(rec) if i >= a.warm else []
        t2 = time.perf_counter()
        score(sig + linking_signals(m))
        t3 = time.perf_counter()
        an.registry.add(rec, m)
        if i >= a.warm:
            rows.append([t1 - t0, t2 - t1, t3 - t2, t3 - t0])
    R = 1000 * np.array(rows)
    return {k: stats(R[:, j]) for j, k in enumerate(["read_claim_and_hash_documents", "link_to_earlier_campaigns", "score", "total"])}


def model(a):
    import pickle

    import __main__
    import risk_eval2 as risk_eval
    import xgboost as xgb

    for n, v in vars(risk_eval).items():
        if isinstance(v, type):
            setattr(__main__, n, v)  # the models were pickled by the protocol script
    pk, prot = pickle.load(open(f"{a.dir}/risk_models.pkl", "rb")), json.load(open(f"{a.dir}/risk_protocol.json"))
    b = risk_eval.load(a.dir, risk_eval.RISK_VA[0])
    T = risk_eval.table(b, risk_eval.link_probs(pk["matcher"], b), prot["matcher"]["min_probability"])
    ids = [i for i in range(a.warm, a.warm + a.n) if (b["ci"] == i).any()]
    out = {"matcher": timed(lambda i: pk["matcher"].predict(xgb.DMatrix(b["X"][b["ci"] == i], feature_names=b["features"])), ids),
           "candidate_pairs_per_campaign": float(np.mean([(b["ci"] == i).sum() for i in range(a.warm, a.warm + a.n)]))}
    for k in dict.fromkeys([prot["chosen"], "stack_mono", "logit_mono"]):
        out[k] = timed(lambda i, k=k: pk["models"][k].score({"F": T["F"][i : i + 1], "same": T["same"][i : i + 1]}), ids)
    return out


def word(a):
    from PIL import Image

    from aastha_ml.document_ai.handwriting import classify_medicines, read_words
    from trocr_infer import load_split

    im = [Image.open(p).convert("RGB") for p in load_split()[1].path[:41]]
    classify_medicines(im[:1]), read_words(im[:1])  # loading time is not counted
    return {"medicine_classifier": timed(lambda x: classify_medicines([x]), im[1:]), "word_reader": timed(lambda x: read_words([x]), im[1:])}


def page(a):
    import glob

    from PIL import Image

    from aastha_ml.document_ai.ocr import ocr_image

    ps = sorted(glob.glob(f"{a.pages}/bill_*_photo_1.png") + glob.glob(f"{a.pages}/bill_*_clean_1.png")) + sorted(glob.glob(f"{a.pages}/doc_*"))[:5]
    im = [Image.open(p).convert("RGB") for p in ps]
    ocr_image(im[0], backend="easyocr")
    return {"printed_page": timed(lambda x: ocr_image(x, backend="easyocr"), im)}


ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True)
ap.add_argument("--pages", default="/work/pages")
ap.add_argument("--warm", type=int, default=700)
ap.add_argument("--n", type=int, default=300)
ap.add_argument("--parts", default="campaign,model,word,page")
ap.add_argument("--out", required=True)
if __name__ == "__main__":
    a = ap.parse_args()
    cpu = next((ln.split(":")[1].strip() for ln in open("/proc/cpuinfo") if ln.startswith("model name")), platform.machine())
    out = {"unit": "ms", "threads": 1, "cpu": cpu, "registry_size": [a.warm, a.warm + a.n], "load_average_before": os.getloadavg()}
    for p in a.parts.split(","):
        out[p] = globals()[p](a)
        out["load_average_after"] = os.getloadavg()
        json.dump(out, open(a.out, "w"), indent=2)
        print(p, json.dumps(out[p]), flush=True)
