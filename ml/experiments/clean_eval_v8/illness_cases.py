"""Honest appeals of the tuning and development blocks in which an illness warning is raised although the wording was not changed.

  python illness_cases.py <seeds ...>     prints appeal text, what was read, and the illness on each page
"""
import sys

import synth_v8 as G
from aastha_ml.case_linking.registry import CaseRegistry  # noqa: F401
from aastha_ml.common.schemas import CampaignIn
from aastha_ml.pipeline import Analyzer

an, n = Analyzer(use_matcher=False), {"bn": [0, 0], "en": [0, 0], "banglish": [0, 0]}
for seed in map(int, sys.argv[1:]):
    for c in G.BenchGenerator(seed, prevalence=0.4, noise=1.0).dataset(1000):
        if c.faults:
            continue
        rec, docs, sig = an.build_record(CampaignIn(**c.to_api()))
        n[c.language][0] += 1
        codes = {s.code for s in sig}
        if "illness_wording" in c.honest:
            continue
        if "DIAGNOSIS_MISMATCH" in codes or rec.fields.diagnosis != c.truth["illness"]:
            n[c.language][1] += "DIAGNOSIS_MISMATCH" in codes
            t = c.to_api()
            print(f"\n[{seed} {c.campaign_id} {c.language}] warning {'DIAGNOSIS_MISMATCH' in codes} | truth {c.truth['illness']} | read in appeal {rec.fields.diagnosis} | pages {[d.fields.diagnosis for d in docs]} | honest {c.honest}")
            print("   title:", str(t.get("title"))[:200])
            print("   text:", str(t.get("description") or t.get("story") or t.get("text") or t)[:700])
print("\nwarnings without changed wording:", n)
