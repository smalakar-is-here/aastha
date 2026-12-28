import json,pickle,sys
import __main__, risk_eval4 as E
for n,v in vars(E).items():
    if isinstance(v,type): setattr(__main__,n,v)
pk=pickle.load(open("../res/risk_models.pkl","rb")); pr=json.load(open("../res/risk_protocol.json")); T=json.load(open("../res/risk_test.json"))
b=pickle.load(open("../blocks/block_20001.pkl","rb")); P=E.link_probs(pk["matcher"],b); t=E.table(b,P,pr["matcher"]["min_probability"]); bad=0
for k in ("xgb_mono","noisy_or","logit_mono","stack_mono","shipped_formula","hgb_mono","lgbm_mono"):
    r=E.recall_at(t["y"],pk["models"][k].score(t)); w=T["per_block"][k][0]["recall_at_5fpr"]; bad+=abs(r-w)>1e-9; print(k,r,w)
print("REPRODUCED" if not bad else "DIFFERENT")
