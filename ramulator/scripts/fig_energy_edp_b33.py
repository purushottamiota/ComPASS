#!/usr/bin/env python3
"""
Fig D (Track B B3.3): Micron Y4BM LPDDR5 Energy per Burst & Host-Normalized EDP Breakdown.

Reads frozen_3seed/trackB_energy_edp.csv and trackB_energy_edp_3seed.csv and plots:
  - (a) Energy per 32B Burst (nJ) across all 11 Track B conditions (5 mixes x 2 targets +
        S26_8H_8L dyn_pim H6 cross-product) for AT-BLC (0.90T), AT-BLC (0.98T), and E-BLC (gb02).
  - (b) Host-Normalized EDP Change (%) vs AT-BLC (0.90T) & AT-BLC (0.98T) with exact
        log-additive geometric-mean attribution (% from IPC vs % from E/burst).
"""
import argparse
import csv
import os
import statistics
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAM_DIR = os.path.dirname(SCRIPT_DIR)
DEFAULT_FROZEN = os.path.join(RAM_DIR, "results", "hetero_host", "frozen_3seed")

COND_ORDER = [
    ("S26_4H_12L", "1.50x", "4H+12L\n1.50x"),
    ("S26_4H_12L", "2.15x", "4H+12L\n2.15x"),
    ("S26_8H_8L", "1.50x", "8H+8L\n1.50x"),
    ("S26_8H_8L", "2.15x", "8H+8L\n2.15x"),
    ("S26_12H_4L", "1.50x", "12H+4L\n1.50x"),
    ("S26_12H_4L", "2.15x", "12H+4L\n2.15x"),
    ("S26_8H_hi_8L_lo", "1.50x", "8Hhi+8Llo\n1.50x"),
    ("S26_8H_hi_8L_lo", "2.15x", "8Hhi+8Llo\n2.15x"),
    ("S06_8H_8L", "1.50x", "S06 8H+8L\n1.50x"),
    ("S06_8H_8L", "2.15x", "S06 8H+8L\n2.15x"),
    ("S26_8H_8L", "dyn_pim", "8H+8L\ndyn_pim"),
]

POLICIES = [
    ("at090", "AT-BLC (0.90T)", "#3B7DD8"),
    ("at098", "AT-BLC (0.98T)", "#E67E22"),
    ("eblc", "E-BLC (gb02)", "#1E8449"),
]


def apply_paper_rc():
    plt.rcParams.update({
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "font.family": "DejaVu Sans",
        "font.size": 8.6,
        "axes.titlesize": 9.8,
        "axes.labelsize": 8.6,
        "legend.fontsize": 7.4,
        "axes.edgecolor": "#333333",
        "axes.linewidth": 0.8,
    })


def mean_std(vals):
    m = statistics.mean(vals)
    sd = statistics.stdev(vals) if len(vals) >= 2 else 0.0
    return m, sd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frozen-dir", default=DEFAULT_FROZEN)
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--tag", default="3seed")
    args = ap.parse_args()

    out_dir = args.out_dir or os.path.join(args.frozen_dir, "figures")
    os.makedirs(out_dir, exist_ok=True)

    by_cond_pol = defaultdict(list)
    with open(os.path.join(args.frozen_dir, "trackB_energy_edp.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            by_cond_pol[(r["mix_id"], r["target"], r["policy"])].append(r)

    sum3 = {}
    with open(os.path.join(args.frozen_dir, "trackB_energy_edp_3seed.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            sum3[(r["mix_id"], r["target"])] = r

    apply_paper_rc()
    fig, axes = plt.subplots(2, 1, figsize=(13.6, 7.2), sharex=True, gridspec_kw={"hspace": 0.18})

    x = np.arange(len(COND_ORDER))
    w = 0.26
    offsets = [-w, 0.0, w]

    # === Panel (a): Energy per 32B Burst (nJ) ===
    ax = axes[0]
    for p_idx, (pol, plabel, col) in enumerate(POLICIES):
        ms, sds = [], []
        for mx, tg, _ in COND_ORDER:
            m, sd = mean_std([float(r["e_per_burst_nj"]) for r in by_cond_pol[(mx, tg, pol)]])
            ms.append(m)
            sds.append(sd)
        xp = x + offsets[p_idx]
        ax.bar(
            xp, ms, w * 0.92, yerr=sds if any(sds) else None, capsize=2.0,
            error_kw={"elinewidth": 0.75, "ecolor": "#222222"},
            color=col, edgecolor="#222222", linewidth=0.5, label=plabel,
        )
        if pol == "eblc":
            for xi, (mx, tg, _), m, sd in zip(xp, COND_ORDER, ms, sds):
                deb = sum3[(mx, tg)]["d_eb_vs_90_mean_pct"]
                ax.text(xi, m + sd + 0.005, f"{deb}%", ha="center", va="bottom",
                        fontsize=6.7, fontweight="bold", color="#145A32", rotation=90)

    ax.axvline(7.5, color="#555555", linestyle=":", linewidth=1.0)
    ax.axvline(9.5, color="#555555", linestyle=":", linewidth=1.0)
    ax.set_ylabel("DRAM Energy / 32B Burst (nJ)", fontweight="semibold")
    ax.set_title("(a) Micron Y4BM Energy per 32B Burst (Labels Show E-BLC ΔE/Burst vs AT-0.90T)", fontweight="bold")
    ax.set_ylim(1.15, 1.52)
    ax.grid(axis="y", linestyle="--", linewidth=0.5, alpha=0.45)
    ax.legend(ncol=3, loc="upper left", frameon=True, framealpha=0.95)

    # === Panel (b): Host-Normalized EDP Change (%) ===
    ax2 = axes[1]
    w2 = 0.34
    ax2.axhline(0.0, color="#222222", linewidth=0.9)
    vals90 = [mean_std([float(r["d_edp_vs_90_pct"]) for r in by_cond_pol[(mx, tg, "eblc")]]) for mx, tg, _ in COND_ORDER]
    vals98 = [mean_std([float(r["d_edp_vs_98_pct"]) for r in by_cond_pol[(mx, tg, "eblc")]]) for mx, tg, _ in COND_ORDER]

    m90 = [v[0] for v in vals90]
    s90 = [v[1] for v in vals90]
    m98 = [v[0] for v in vals98]
    s98 = [v[1] for v in vals98]

    ax2.bar(x - w2 / 2, m90, w2 * 0.92, yerr=s90, capsize=2.0,
            error_kw={"elinewidth": 0.75, "ecolor": "#222222"},
            color="#1E8449", edgecolor="#222222", linewidth=0.5, label="E-BLC vs AT-BLC (0.90T)")
    ax2.bar(x + w2 / 2, m98, w2 * 0.92, yerr=s98, capsize=2.0,
            error_kw={"elinewidth": 0.75, "ecolor": "#222222"},
            color="#2E86C1", edgecolor="#222222", linewidth=0.5, label="E-BLC vs AT-BLC (0.98T)")

    for i, ((mx, tg, _), mv90, sv90, mv98, sv98) in enumerate(zip(COND_ORDER, m90, s90, m98, s98)):
        sr = sum3[(mx, tg)]
        ipc_s = float(sr["ipc_share_vs90_pct"])
        eb_s = float(sr["eb_share_vs90_pct"])
        ax2.text(i - w2 / 2, mv90 - sv90 - 0.8, f"{mv90:+.1f}%", ha="center", va="top",
                 fontsize=6.6, fontweight="bold", color="#145A32", rotation=90)
        ax2.text(i + w2 / 2, mv98 - sv98 - 0.8, f"{mv98:+.1f}%", ha="center", va="top",
                 fontsize=6.6, color="#1B4F72", rotation=90)
        ax2.text(i, 1.0, f"{ipc_s:.0f}%/{eb_s:.0f}%", ha="center", va="bottom",
                 fontsize=6.4, color="#333333")

    ax2.axvline(7.5, color="#555555", linestyle=":", linewidth=1.0)
    ax2.axvline(9.5, color="#555555", linestyle=":", linewidth=1.0)
    ax2.set_xticks(x)
    ax2.set_xticklabels([c[2] for c in COND_ORDER], fontsize=7.8)
    ax2.set_ylabel("Host-Normalized ΔEDP (%) [Lower = Better]", fontweight="semibold")
    ax2.set_title("(b) Host-Normalized ΔEDP & Log-Additive Attribution (% IPC / % E/B vs AT-0.90T Above Axis)", fontweight="bold")
    ax2.set_ylim(-57.0, 5.5)
    ax2.grid(axis="y", linestyle="--", linewidth=0.5, alpha=0.45)
    ax2.legend(ncol=2, loc="lower right", frameon=True, framealpha=0.95)

    fig.suptitle(
        "LPDDR5 DRAM Energy per Burst & Host-Normalized EDP Across Track B Mixes (3-Seed Mean ± Std)",
        fontsize=11.0, fontweight="bold", y=0.975,
    )
    for ext in ("pdf", "png"):
        p = os.path.join(out_dir, f"figD_energy_edp_{args.tag}.{ext}")
        fig.savefig(p, dpi=300, bbox_inches="tight")
        print(f"Saved {p}")
    plt.close(fig)


if __name__ == "__main__":
    main()
