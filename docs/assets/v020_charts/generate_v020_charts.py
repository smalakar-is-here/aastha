#!/usr/bin/env python3
"""Generate 4 crisp 300-DPI engineering showcase charts for Project AASTHA v0.2.0."""

from __future__ import annotations

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT_DIR = Path(__file__).resolve().parent


def style_ax(ax) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", linestyle="--", alpha=0.35)


def main() -> None:
    plt.rcParams.update({"font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold"})

    # Fig 1: Monotonicity & SOTA Performance
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0), dpi=300)
    bars1 = ax1.bar(["Uncon. LGBM", "MoNCE-Tri v3"], [20405, 0], color=["#dc2626", "#16a34a"], width=0.52)
    ax1.set_title("Positive Monotonicity Violations (per 100k)")
    ax1.set_ylabel("Violations (Lower is Better)")
    ax1.set_ylim(0, 24000)
    style_ax(ax1)
    for b, val in zip(bars1, ["20,405", "0 (Guaranteed)"]):
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 600, val, ha="center", va="bottom", fontweight="bold")

    metrics = ["F1 Score", "AUROC", "R@1%FPR\n(10-seed)", "Automation\n(alpha=3%)"]
    vals = [98.20, 98.39, 88.06, 86.60]
    bars2 = ax2.bar(metrics, vals, color=["#2563eb", "#0ea5e9", "#7c3aed", "#059669"], width=0.55)
    ax2.set_title("MoNCE-Tri v3 Verified SOTA Metrics (%)")
    ax2.set_ylim(0, 112)
    style_ax(ax2)
    for b, v in zip(bars2, vals):
        ax2.text(b.get_x() + b.get_width() / 2, v + 2.0, f"{v:.2f}%", ha="center", va="bottom", fontweight="bold", fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig1_monce_tri_monotonicity.png")
    plt.close(fig)

    # Fig 2: Bilingual Conformal Parity
    fig, ax = plt.subplots(figsize=(7.2, 4.0), dpi=300)
    labels = ["Bangla FPR\n(Mondrian)", "Overall Clean\nFPR", "Latin FPR\n(Mondrian)", "Target Budget\n(alpha=3%)"]
    vals = [1.06, 1.20, 1.43, 3.00]
    colors = ["#0ea5e9", "#2563eb", "#7c3aed", "#64748b"]
    bars = ax.bar(labels, vals, color=colors, width=0.52)
    ax.set_title("Mondrian Script-Stratified Conformal Parity (Gap = -0.26 pp)")
    ax.set_ylabel("False Positive Rate (%)")
    ax.set_ylim(0, 3.6)
    style_ax(ax)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.08, f"{v:.2f}%", ha="center", va="bottom", fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig2_bilingual_conformal_parity.png")
    plt.close(fig)

    # Fig 3: Matcher Speedup & CW-ALG v3
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0), dpi=300)
    bars1 = ax1.bar(["v0.1.0 Baseline", "v0.2.0 Single_T20\n+ MonoLogReg"], [30.38, 0.0644], color=["#64748b", "#2563eb"], width=0.5)
    ax1.set_yscale("log")
    ax1.set_title("Matcher CPU Latency p50 (471.72x Speedup)")
    ax1.set_ylabel("Latency (ms, log scale)")
    ax1.set_ylim(0.01, 150)
    style_ax(ax1)
    for b, txt in zip(bars1, ["30.38 ms", "0.0644 ms"]):
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() * 1.35, txt, ha="center", va="bottom", fontweight="bold")

    cw_labels = ["Recurring\nExact", "Cold-Start\nExact", "3-Way Selective\n(@80% Cov.)"]
    cw_vals = [65.96, 63.88, 77.48]
    bars2 = ax2.bar(cw_labels, cw_vals, color=["#0ea5e9", "#7c3aed", "#16a34a"], width=0.52)
    ax2.set_title("CW-ALG v3 Clinical Prescription OCR Accuracy (%)")
    ax2.set_ylim(0, 92)
    style_ax(ax2)
    for b, v in zip(bars2, cw_vals):
        ax2.text(b.get_x() + b.get_width() / 2, v + 1.8, f"{v:.2f}%", ha="center", va="bottom", fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig3_matcher_speedup_and_cwalg.png")
    plt.close(fig)

    # Fig 4: Surge Queue & Blockchain Cost
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0), dpi=300)
    bars1 = ax1.bar(["Manual Review", "MoNCE-Tri\n(alpha=3%)"], [113.55, 0.05], color=["#dc2626", "#16a34a"], width=0.5)
    ax1.set_title("72h 1,000/day Flood Surge: 10-Analyst Wait (hrs)")
    ax1.set_ylabel("Queue Wait Time (Hours)")
    ax1.set_ylim(0, 132)
    style_ax(ax1)
    for b, txt in zip(bars1, ["113.55 h", "0.05 h (~3 min)"]):
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 3.0, txt, ha="center", va="bottom", fontweight="bold")

    ch_labels = ["Hyperledger\nFabric", "Polygon PoS\n(Mid)", "Arbitrum One\n(Mid)"]
    ch_vals = [0.00, 0.61, 5.91]
    bars2 = ax2.bar(ch_labels, ch_vals, color=["#059669", "#7c3aed", "#f59e0b"], width=0.52)
    ax2.set_title("On-Chain Escrow Cost per Campaign (BDT)")
    ax2.set_ylabel("Cost (BDT)")
    ax2.set_ylim(0, 7.2)
    style_ax(ax2)
    for b, txt in zip(bars2, ["BDT 0.00", "BDT 0.54-0.67", "BDT 5.51-6.30"]):
        ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.18, txt, ha="center", va="bottom", fontweight="bold", fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig4_surge_and_blockchain_cost.png")
    plt.close(fig)
    print("CHARTS_GENERATED_OK 4/4")


if __name__ == "__main__":
    main()
