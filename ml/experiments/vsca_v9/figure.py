"""Figure of the acceptance rule.   python figure.py <results folder> <Test_Labels.csv> <out folder>"""
import json, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np, pandas as pd
import vsca as V
BLUE, ORANGE, GREY, INK, SOFT, GRID = "#257de0", "#f47230", "#8c8c8c", "#191919", "#666666", "#e4e4e4"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7, "axes.edgecolor": SOFT, "axes.linewidth": .6, "xtick.color": SOFT, "ytick.color": SOFT, "axes.labelcolor": INK, "text.color": INK, "pdf.fonttype": 42, "axes.spines.top": False, "axes.spines.right": False})
D = json.load(open(f"{sys.argv[1]}/vsca_dev.json")); R = json.load(open(f"{sys.argv[1]}/vsca_read.json"))["sets"]
fig, (a, b) = plt.subplots(1, 2, figsize=(181 / 25.4, 62 / 25.4))
mix = [z for x in D if "mix" in x for z in x["mix"]]; Q = sorted({z[0] for z in mix})
for rule, name, c, ls, mk, dy in (("confidence", "confidence of the readers", GREY, "-", "s", -1), ("score", "score, not corrected", ORANGE, ":", "^", 0), ("score, covariate shift", "score, changed inputs", ORANGE, "-", "D", 1.2), ("VSCA, safe", "VSCA, safe form", BLUE, "-", "o", 1.6)):
    y = [100 * sum(z[2][rule][0] for z in mix if z[0] == q) / sum(z[2][rule][1] for z in mix if z[0] == q) for q in Q]
    a.plot([100 * q for q in Q], y, color=c, ls=ls, marker=mk, ms=3.5, lw=1.4); a.text(82, y[-1] + (dy if rule == "VSCA, safe" else 0), name, va="center", fontsize=6.8)
a.axhline(90, color=INK, lw=.7, ls="--"); a.set(xlim=(0, 116), ylim=(60, 101), xlabel="Share of new words in the batch (%)", ylabel="Right among the accepted (%)"); a.set_xticks([5, 20, 35, 50, 65, 80])
t = pd.read_csv(sys.argv[2]).dropna(); gold = {"test/" + i: V.C.norm(j) for i, j in t.itertuples(index=False)}; q = R["three/readings"]
ok = np.array([V.canon(q[k]) == V.canon(gold[k]) for k in q]); s, c0 = np.array(R["three/forms"]["score"]), np.array(R["three/forms"]["confidence"]); n = np.arange(1, len(ok) + 1)
for v, col, name, at in ((c0, GREY, "confidence of the readers", (8, 76.5)), (s, BLUE, "score of VSCA", (64, 83))):
    y = 100 * np.cumsum(ok[np.argsort(-v, kind="stable")]) / n; b.plot(100 * n[24:] / len(ok), y[24:], color=col, lw=1.4); b.text(*at, name, fontsize=6.8)
for tg in ("0.9", "0.95"):
    m = np.array(R["three/forms"]["rules"][tg]["VSCA, safe"], bool); x, y = 100 * m.mean(), 100 * ok[m].mean(); b.plot(x, y, "o", ms=5.5, mfc="white", mec=BLUE, mew=1.4); b.annotate(f"target {float(tg)*100:.0f}%", (x, y), xytext=(5, 4), textcoords="offset points", fontsize=6.8)
b.set(xlim=(0, 101), ylim=(60, 101), xlabel="Accepted test words (%)", ylabel="Right among the accepted (%)")
for x, l in ((a, "(a)"), (b, "(b)")): x.grid(axis="y", color=GRID, lw=.6); x.set_axisbelow(True); x.set_title(l, loc="left", fontsize=7.5)
fig.tight_layout(w_pad=2); fig.savefig(f"{sys.argv[3]}/fig_vsca.pdf"); fig.savefig(f"{sys.argv[3]}/fig_vsca.png", dpi=200)
