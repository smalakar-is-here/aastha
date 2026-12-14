import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT_DIR = "/working_dir/c_3f3111af2b6d0239/artifacts/file_generation/ttl=63d/output"
INT_DIR = "/working_dir/c_3f3111af2b6d0239/artifacts/file_generation/ttl=63d/intermediate"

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
    "font.size": 7.6,
    "axes.titlesize": 8.3,
    "axes.labelsize": 7.6,
    "xtick.labelsize": 6.8,
    "ytick.labelsize": 6.8,
    "legend.fontsize": 6.2,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

fig, axes = plt.subplots(1, 3, figsize=(7.16, 2.55), dpi=300)
plt.subplots_adjust(left=0.065, right=0.985, bottom=0.20, top=0.84, wspace=0.40)

# Panel (a): 3-Way Selective Clinical OCR Triage
ax = axes[0]
cov = [100, 95, 90, 85, 80, 75, 70, 60, 50]
cwalg_ex = [65.85, 68.95, 71.78, 74.68, 77.48, 79.99, 82.36, 86.22, 88.39]
raw_cov, raw_ex = [100, 90, 80], [53.63, 57.47, 60.09]
unif_cov, unif_ex = [100, 90, 80], [59.96, 63.37, 66.57]

ax.plot(cov, cwalg_ex, "-o", ms=3.2, color=C_BLUE, lw=1.5, label="CW-ALG Selective")
ax.plot(unif_cov, unif_ex, "-.^", ms=3.0, color=C_YELLOW, lw=1.1, label="Uniform Gate")
ax.plot(raw_cov, raw_ex, "--s", ms=2.8, color=C_GREY, lw=1.0, label="Raw TrOCR")

ax.axvline(80, color=C_PURPLE, linestyle=":", lw=0.9)
ax.annotate("80% cov.: 77.5% Exact\n(CER 11.8%, +17.4 pp)",
            xy=(80, 77.48), xytext=(78.5, 51.0),
            fontsize=5.7, fontweight="bold", color=C_BLUE,
            bbox=dict(boxstyle="round,pad=0.18", fc="#EEF6FC", ec=C_BLUE, lw=0.55),
            arrowprops=dict(arrowstyle="->", color=C_BLUE, lw=0.7))

ax.set_xlabel("Automated Coverage (%)")
ax.set_ylabel("Automated Exact Match (%)", labelpad=2)
ax.set_xlim(103, 47)
ax.set_ylim(47, 93)
ax.grid(True, linestyle=":", alpha=0.4)
ax.legend(loc="upper left", frameon=True, framealpha=0.92, handlelength=1.4, borderpad=0.25, labelspacing=0.18)
ax.set_title("(a) 3-Way Clinical OCR Triage", fontweight="bold", pad=6)

# Panel (b): Red-Team Attack Matrix & 100k Monotonicity Proof
ax = axes[1]
scenarios = ["pHash\nCrop", "Dual\nChan.", "Oracle\nk=1", "Drop All\nEdges", "Sybil\nLink*"]
noisyor_r = [93.76, 80.34, 83.69, 98.08, 98.08]
monce_r = [98.08, 84.65, 98.08, 98.08, 0.72]
x = np.arange(len(scenarios))
w = 0.35

ax.bar(x - w/2, noisyor_r, width=w, color=C_GREY, edgecolor="black", lw=0.45, label="Noisy-OR")
ax.bar(x + w/2, monce_r, width=w, color=[C_BLUE, C_BLUE, C_BLUE, C_BLUE, C_ORANGE],
       edgecolor="black", lw=0.45, label="MoNCE-Tri")

ax.annotate("0/100k mono. violations\n(vs. 20,405 Uncon.)",
            xy=(2 + w/2, 98.08), xytext=(0.1, 108.0),
            fontsize=5.7, fontweight="bold", color=C_BLUE,
            bbox=dict(boxstyle="round,pad=0.18", fc="#EEF6FC", ec=C_BLUE, lw=0.55),
            arrowprops=dict(arrowstyle="->", color=C_BLUE, lw=0.65))
ax.annotate("Unauth. link\ncollapse*\n(0.7%)", xy=(4 + w/2, 2.5), xytext=(2.85, 34.0),
            fontsize=5.6, fontweight="bold", color=C_ORANGE,
            bbox=dict(boxstyle="round,pad=0.16", fc="#FFF4EE", ec=C_ORANGE, lw=0.55),
            arrowprops=dict(arrowstyle="->", color=C_ORANGE, lw=0.65))

ax.set_ylabel("Fraud Detection Recall (%)", labelpad=2)
ax.set_xticks(x)
ax.set_xticklabels(scenarios, fontsize=6.0)
ax.set_ylim(0, 126)
ax.grid(axis="y", linestyle=":", alpha=0.4)
ax.legend(loc="lower left", frameon=True, framealpha=0.92, handlelength=1.3, borderpad=0.22, labelspacing=0.16)
ax.set_title("(b) Red-Team & 100k Mono. Proof", fontweight="bold", pad=6)

# Panel (c): 96k-Trial AI+Blockchain Surge (1,000/day, 10 Analysts)
ax = axes[2]
policies = ["No AI\nManual", "v2\nα=1%", "v2\nα=2%", "v2\nα=3%", "Noisy-\nOR"]
wait_h = [113.55, 54.04, 33.99, 0.05, 0.00]
x = np.arange(len(policies))

bars = ax.bar(x, wait_h, width=0.52, color=[C_GREY, C_SKY, C_SKY, C_GREEN, C_ORANGE],
              edgecolor="black", lw=0.45)
for rect, val in zip(bars, wait_h):
    lbl = f"{val:.1f}h" if val >= 1.0 else (f"{val:.2f}h" if val > 0 else "0h")
    ax.text(rect.get_x() + rect.get_width()/2, val + 2.5, lbl,
            ha="center", va="bottom", fontsize=5.8, fontweight="bold", color=C_DARK)

ax.annotate("α=3% Sweet Spot:\n97.3% loss prevented\n(BDT 515.6M / 72h)\nBn FPR 1.26% vs 4.35%",
            xy=(3, 4.5), xytext=(1.40, 76.0),
            fontsize=5.6, fontweight="bold", color=C_GREEN,
            bbox=dict(boxstyle="round,pad=0.18", fc="#EEFBF5", ec=C_GREEN, lw=0.55),
            arrowprops=dict(arrowstyle="->", color=C_GREEN, lw=0.7))

ax.set_ylabel("10-Analyst Queue Wait (h)", labelpad=2)
ax.set_xticks(x)
ax.set_xticklabels(policies, fontsize=6.1)
ax.set_ylim(0, 132)
ax.grid(axis="y", linestyle=":", alpha=0.4)
ax.set_title("(c) 1,000/day Surge (96k Trials)", fontweight="bold", pad=6)

pdf_path = os.path.join(OUT_DIR, "fig8_1000round_redteam_triage_surge.pdf")
png_path = os.path.join(INT_DIR, "fig8_1000round_redteam_triage_surge.png")
fig.savefig(pdf_path, format="pdf", bbox_inches="tight", pad_inches=0.04)
fig.savefig(png_path, format="png", dpi=300, bbox_inches="tight", pad_inches=0.04)
print("Regenerated spotless Fig 8:", pdf_path)
