import json
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT_DIR = "/working_dir/c_3f3111af2b6d0239/artifacts/file_generation/ttl=63d/output"
INT_DIR = "/working_dir/c_3f3111af2b6d0239/artifacts/file_generation/ttl=63d/intermediate"

# Okabe-Ito colorblind-safe palette
C_BLUE = "#0072B2"
C_ORANGE = "#D55E00"
C_GREEN = "#009E73"
C_PURPLE = "#CC79A7"
C_SKY = "#56B4E9"
C_YELLOW = "#E69F00"
C_GREY = "#666666"
C_DARK = "#222222"

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["DejaVu Serif", "Times New Roman"],
    "font.size": 7.8,
    "axes.titlesize": 8.5,
    "axes.labelsize": 7.8,
    "xtick.labelsize": 7.0,
    "ytick.labelsize": 7.0,
    "legend.fontsize": 6.4,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

fig, axes = plt.subplots(1, 3, figsize=(7.16, 2.55), dpi=300)
plt.subplots_adjust(left=0.065, right=0.985, bottom=0.19, top=0.84, wspace=0.46)

# ------------------------------------------------------------------
# Panel (a): MoNCE-Tri v2 Calibration, R@1%FPR & Monotonicity Proof
# ------------------------------------------------------------------
ax = axes[0]
models = ["Noisy-OR\nBase", "Uncon.\nLGBM", "MoNCE\nv1 (Ind.)", "MoNCE\nv2 (R100)"]
r1_vals = [55.6, 74.8, 75.1, 78.4]
ece_vals = [11.61, 0.90, 0.69, 0.43]
x = np.arange(len(models))
w = 0.36

b1 = ax.bar(x - w/2, r1_vals, width=w, color=[C_GREY, C_ORANGE, C_SKY, C_BLUE],
            edgecolor="black", linewidth=0.5)
ax2 = ax.twinx()
ax2.spines["top"].set_visible(False)
b2 = ax2.bar(x + w/2, ece_vals, width=w, color=["#BBBBBB", "#F2B680", "#A6D9F7", C_GREEN],
             edgecolor="black", linewidth=0.5, hatch="//")

ax.set_ylabel("Recall @ 1% FPR (%)", color=C_BLUE, labelpad=2)
ax2.set_ylabel("ECE (%)", color=C_GREEN, labelpad=2)
ax.set_ylim(45, 96)
ax2.set_ylim(0, 15.0)
ax.set_xticks(x)
ax.set_xticklabels(models, fontsize=6.4)
ax.tick_params(axis="y", colors=C_BLUE)
ax2.tick_params(axis="y", colors=C_GREEN)
ax.grid(axis="y", linestyle=":", alpha=0.4)

for rect, val in zip(b1, r1_vals):
    ax.text(rect.get_x() + rect.get_width()/2, val + 1.0, f"{val:.1f}",
            ha="center", va="bottom", fontsize=6.1, color=C_DARK, fontweight="bold")
for rect, val in zip(b2, ece_vals):
    ax2.text(rect.get_x() + rect.get_width()/2, val + 0.3, f"{val:.2f}",
             ha="center", va="bottom", fontsize=5.8, color=C_GREEN)

ax.annotate("0/10k mono. violations\n(vs. 1,468 Uncon.)",
            xy=(3 - w/2, 81.5), xytext=(0.65, 88.2),
            fontsize=5.9, fontweight="bold", color=C_BLUE,
            bbox=dict(boxstyle="round,pad=0.2", fc="#EEF6FC", ec=C_BLUE, lw=0.6),
            arrowprops=dict(arrowstyle="->", color=C_BLUE, lw=0.7))

ax.set_title("(a) MoNCE-Tri v2 (Inductive)", fontweight="bold", pad=6)

# ------------------------------------------------------------------
# Panel (b): CW-ALG v2 Full 0%–80% OOV Dominance Sweep
# ------------------------------------------------------------------
ax = axes[1]
oov_pts = [0.0, 10.0, 20.0, 30.0, 38.65, 50.0, 65.0, 80.0]
raw_y = [53.63] * len(oov_pts)
uncon_y = [74.98, 68.22, 61.75, 54.49, 47.67, 39.83, 29.08, 16.93]
unif_y = [69.33, 66.52, 63.84, 62.18, 60.81, 58.53, 56.80, 53.73]
v1_y = [70.67, 68.32, 65.90, 63.89, 62.05, 59.48, 57.26, 53.40]
v2_y = [75.43, 72.55, 69.93, 67.59, 66.19, 63.86, 60.19, 57.26]

ax.plot(oov_pts, raw_y, linestyle="--", color=C_GREY, lw=1.0, label="Raw TrOCR")
ax.plot(oov_pts, uncon_y, linestyle=":", marker="x", ms=3.2, color=C_ORANGE, lw=1.0, label="Uncon. Snap")
ax.plot(oov_pts, unif_y, linestyle="-.", marker="^", ms=3.0, color=C_YELLOW, lw=1.0, label="Uniform Gate")
ax.plot(oov_pts, v1_y, linestyle="-", marker="s", ms=2.8, color=C_SKY, lw=1.1, label="CW-ALG v1")
ax.plot(oov_pts, v2_y, linestyle="-", marker="o", ms=3.5, color=C_BLUE, lw=1.6, label="CW-ALG v2 (Proposed)")

ax.axvline(38.65, color=C_PURPLE, linestyle=":", lw=0.9, alpha=0.85)
ax.text(41.0, 44.5, "RxHandBD\n38.65% OOV", fontsize=5.9, color=C_PURPLE, fontweight="bold")
ax.annotate("66.2% (+4.1 pp\nvs. v1)", xy=(38.65, 66.19), xytext=(44.0, 73.5),
            fontsize=5.9, fontweight="bold", color=C_BLUE,
            arrowprops=dict(arrowstyle="->", color=C_BLUE, lw=0.7))

ax.set_xlabel("Lexicon OOV Rate (%)")
ax.set_ylabel("Exact Match (%)", labelpad=2)
ax.set_xlim(-2, 83)
ax.set_ylim(14, 83)
ax.grid(True, linestyle=":", alpha=0.4)
ax.legend(loc="lower left", frameon=True, framealpha=0.92, handlelength=1.4, borderpad=0.25, labelspacing=0.18)
ax.set_title("(b) CW-ALG v2 OOV Dominance", fontweight="bold", pad=6)

# ------------------------------------------------------------------
# Panel (c): Mondrian Conformal 3-Way HITL Triage (MoNCE-Tri v2)
# ------------------------------------------------------------------
ax = axes[2]
alphas = [1.0, 2.0, 3.0, 5.0]
v1_rec = [60.4, 85.2, 86.9, 96.5]
v2_rec = [82.7, 83.7, 85.7, 96.4]
v2_auto = [39.8, 53.2, 83.2, 99.4]

ax.plot(alphas, v1_rec, linestyle="--", marker="s", ms=3.0, color=C_SKY, lw=1.0, label="v1 Auto-Flag Rec.")
ax.plot(alphas, v2_rec, linestyle="-", marker="o", ms=3.5, color=C_BLUE, lw=1.5, label="v2 Auto-Flag Rec.")
ax.plot(alphas, v2_auto, linestyle="-.", marker="^", ms=3.2, color=C_GREEN, lw=1.3, label="v2 Auto-Triage (%)")

ax.annotate("+22.3 pp recall\nat α=1%", xy=(1.0, 82.7), xytext=(1.35, 69.0),
            fontsize=5.9, fontweight="bold", color=C_BLUE,
            bbox=dict(boxstyle="round,pad=0.18", fc="#EEF6FC", ec=C_BLUE, lw=0.6),
            arrowprops=dict(arrowstyle="->", color=C_BLUE, lw=0.7))
ax.annotate("α=3%: Bn 1.06%\nLat 1.43% FPR", xy=(3.0, 83.2), xytext=(2.45, 57.0),
            fontsize=5.8, color=C_GREEN, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.18", fc="#EEFBF5", ec=C_GREEN, lw=0.6),
            arrowprops=dict(arrowstyle="->", color=C_GREEN, lw=0.7))

ax.set_xlabel("Conformal Risk Level α (%)")
ax.set_ylabel("Rate (%)", labelpad=2)
ax.set_xticks(alphas)
ax.set_xticklabels(["1%", "2%", "3%", "5%"])
ax.set_xlim(0.7, 5.3)
ax.set_ylim(28, 105)
ax.grid(True, linestyle=":", alpha=0.4)
ax.legend(loc="lower right", frameon=True, framealpha=0.92, handlelength=1.4, borderpad=0.25, labelspacing=0.18)
ax.set_title("(c) Mondrian 3-Way HITL Triage", fontweight="bold", pad=6)

pdf_path = os.path.join(OUT_DIR, "fig7_sota_v2_100round_monce_cwalg.pdf")
png_path = os.path.join(INT_DIR, "fig7_sota_v2_100round_monce_cwalg.png")
fig.savefig(pdf_path, format="pdf", bbox_inches="tight", pad_inches=0.04)
fig.savefig(png_path, format="png", dpi=300, bbox_inches="tight", pad_inches=0.04)
print("Regenerated clean:", pdf_path)
