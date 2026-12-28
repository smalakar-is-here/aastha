"""One block of synthetic campaigns -> evidence signals and candidate pairs (paper version 8, second round).

A block is an independent registry of --n campaigns processed in order, exactly as the service would see them. The code of
the service (ml/src) does the extraction, the consistency checks, the blocking and the pair features. No model is trained or
applied here. Same as clean_eval_v8/build_block.py except for --service.

--service current   the service as it is now
          round1    as in the first round of version 8: illness words inside the name of a hospital are read as the illness
          before    as it was tested in version 7: also with the earlier comparison of names (names_old.py) and the
                    earlier rule for names in Bangla appeals

Usage: python build_block_b.py --seed 15001 --n 1000 [--service round1] [--prev 0.4] [--noise 1.0] [--rephoto] [--ocr FILE] --out DIR
"""
import argparse
import glob
import importlib
import json
import os
import pickle
import time

for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(k, "1")  # multi-threading is slower on this VM
os.environ.setdefault("AASTHA_OCR_BACKEND", "none")
os.environ["CUDA_VISIBLE_DEVICES"] = ""
import sys

import numpy as np

SERVICE = sys.argv[sys.argv.index("--service") + 1] if "--service" in sys.argv else "current"
if SERVICE == "before":
    import re

    import aastha_ml.common.names as current
    import names_old

    current.name_similarity, current.skeleton = names_old.name_similarity, names_old.skeleton  # before any other module copies them
    from aastha_ml.document_ai import extract

    assert "মোছাঃ" in extract._NAME_PATTERNS[3].pattern  # the corrected rule, which is replaced by the earlier one
    extract._NAME_PATTERNS[3] = re.compile(r"(?:আমার (?:ভাই|বোন|বাবা|মা|ছেলে|মেয়ে|স্বামী|স্ত্রী))\s+([ঀ-৿]+(?:\s+[ঀ-৿]+){0,2}?)(?=\s*(?:এর|কে|এখন|গুরুতর|,|।))")
if SERVICE != "current":
    from aastha_ml.document_ai import extract

    def match_diagnosis(text):  # the longest illness word anywhere in the text
        low = extract.normalize(text).lower()
        return next((extract._DIAG_ALIASES[w] for w in sorted(extract._DIAG_ALIASES, key=len, reverse=True) if w in low), None)

    extract.match_diagnosis = match_diagnosis

from aastha_ml.case_linking.registry import FEATURES, RELATIONS, CaseRegistry, pair_features
from aastha_ml.common.names import name_similarity
from aastha_ml.common.schemas import CampaignIn, DocType
from aastha_ml.pipeline import Analyzer


def evidence(claim, docs) -> dict:
    """Continuous evidence behind the consistency checks (None when a side is missing)."""
    cost = [d.fields.amount_bdt for d in docs if d.doc_type in (DocType.cost_estimate, DocType.invoice) and d.fields.amount_bdt]
    names = [d.fields.patient_name for d in docs if d.fields.patient_name]
    return {"amount_ratio": claim.amount_bdt / max(cost) if claim.amount_bdt and cost else None,
            "name_sim": max(name_similarity(claim.patient_name, n) for n in names) if claim.patient_name and names else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--prev", type=float, default=0.4)
    ap.add_argument("--noise", type=float, default=1.0)
    ap.add_argument("--ocr", default="", help="glob of ocr_block.py outputs; replaces the perfect document text")
    ap.add_argument("--tag", default="")
    ap.add_argument("--gen", default="synth_v8")
    ap.add_argument("--rephoto", action="store_true", help="copies are new photographs of the page")
    ap.add_argument("--service", default="current", choices=["current", "round1", "before"])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()
    G = importlib.import_module(a.gen)
    camps = G.BenchGenerator(a.seed, prevalence=a.prev, noise=a.noise, **({"rephoto": True} if a.rephoto else {})).dataset(a.n)
    t_gen = time.time() - t0
    if a.ocr:
        read = {}
        for p in sorted(glob.glob(a.ocr)):
            j = json.load(open(p, encoding="utf-8"))
            read.update(j["text"] if "text" in j else {k[4:]: v[0] for k, v in j.items() if k.startswith("doc_")})
        for c in camps:
            for d in c.documents:
                d.text = read[d.doc_id] or " "

    an, reg = Analyzer(use_matcher=False), CaseRegistry()
    X, y, ci, cj, rows, index = [], [], [], [], [], {}
    t1 = time.time()
    for i, c in enumerate(camps):
        rec, docs, sig = an.build_record(CampaignIn(**c.to_api()))
        for cid in sorted(reg.candidates(rec)):
            f = pair_features(rec, reg.cases[cid])
            X.append([f[k] for k in FEATURES])
            y.append(RELATIONS.index(G.relation(c, camps[index[cid]])))
            ci.append(i)
            cj.append(index[cid])
        reg.add(rec, [])
        index[c.campaign_id] = i
        f, t = rec.fields, c.truth
        rows.append({"id": c.campaign_id, "faulty": bool(c.faults), "faults": c.faults, "honest": c.honest, "lang": c.language,
                     "link_type": c.link_type, "n_docs": len(c.documents),
                     "names": {"papers": sorted({d.true_patient for d in c.documents}), "appeal": c.written, "read_appeal": f.patient_name,
                               "read_papers": sorted({d.fields.patient_name for d in docs if d.fields.patient_name})}, "signals": {s.code: s.severity for s in sig}, **evidence(f, docs),
                     "ok": {"hospital": f.hospital == t["hospital"], "amount": bool(f.amount_bdt) and abs(f.amount_bdt - t["amount"]) < 1,
                            "illness": f.diagnosis == t["illness"], "phone": bool(f.phone_hmac),
                            "name": f.patient_name == t["name_en"] or name_similarity(f.patient_name, t["name_en"]) >= 0.9}})
    out = {"seed": a.seed, "n": a.n, "prev": a.prev, "noise": a.noise, "ocr": bool(a.ocr), "generator": a.gen, "rephoto": a.rephoto, "service": a.service, "features": FEATURES, "relations": RELATIONS,
           "X": np.array(X, dtype=np.float32), "y": np.array(y, dtype=np.int8), "ci": np.array(ci, dtype=np.int32),
           "cj": np.array(cj, dtype=np.int32), "campaigns": rows}
    path = f"{a.out}/block_{a.seed}{a.tag}.pkl"
    pickle.dump(out, open(path, "wb"))
    print(f"{path}: {a.n} campaigns, {sum(r['faulty'] for r in rows)} faulty, {len(y)} pairs, generate {t_gen:.0f}s analyse {time.time() - t1:.0f}s", flush=True)


if __name__ == "__main__":
    main()
