#!/usr/bin/env python3
"""
Fig A (Track B): Host Heterogeneity — Class-Split WS, Worst-Core Slowdown & Fairness.

Matches EBLC_TrackB_Teammate_Plan-v2 (Invariants & Tests / Day 3 B3.3):
  - Double-column publication PDF/PNG using TrueType fonts (pdf.fonttype = 42).
  - (a) Stacked WS_H + WS_L grouped bars across all 5 frozen mixes (S26_4H_12L, S26_8H_8L,
        S26_12H_4L, S26_8H_hi_8L_lo, S06_8H_8L) at 1.50x (2M) and 2.15x (6M), with 3-seed
        std error bars when multiple seeds are present.
  - (b) Worst-Core Slowdown vs 16c (WstCore %) bars with Jain's Fairness Index (J)
        annotated cleanly inside each bar.
  - Fig A2: 3-panel diagnostic (PIM Job QoS% at 1.50x, H-core RBHR% with per-seed std,
        Mode_PREA overhead ratio with per-seed std) with shared top legend (zero overlap).

Usage:
  python3 scripts/fig_host_hetero.py --csv-dir results/hetero_host/seed0 --tag seed0
  python3 scripts/fig_host_hetero.py --csv-dir results/hetero_host/frozen_3seed --tag 3seed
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
RES_ROOT = os.path.join(RAM_DIR, "results", "hetero_host")

MIX_ORDER = [
    ("S26_4H_12L", "S26 4H+12L"),
    ("S26_8H_8L", "S26 8H+8L"),
    ("S26_12H_4L", "S26 12H+4L"),
    ("S26_8H_hi_8L_lo", "S26 8H_hi+8L_lo"),
    ("S06_8H_8L", "S06 8H+8L"),
]
POLICIES = [
    ("at090", "AT-BLC (0.90T)", "#3B7DD8", "#8AB4F8"),
    ("at098", "AT-BLC (0.98T)", "#E67E22", "#F5B7B1"),
    ("eblc", "E-BLC (gb02)", "#1E8449", "#7DCEA0"),
]


def load_data(csv_dir):
    runs = defaultdict(list)
    with open(os.path.join(csv_dir, "trackB_run_summary.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            runs[(r["mix_id"], r["target"], r["policy"])].append(r)

    cores = defaultdict(list)
    with open(os.path.join(csv_dir, "trackB_per_core_metrics.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cores[(r["mix_id"], r["target"], r["policy"])].append(r)
    return runs, cores


def mean_std_vals(vals):
    if not vals:
        return 0.0, 0.0
    m = statistics.mean(vals)
    sd = statistics.stdev(vals) if len(vals) >= 2 else 0.0
    return m, sd


def mean_std(rows, key):
    return mean_std_vals([float(r[key]) for r in rows])


def apply_paper_rc():
    plt.rcParams.update({
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "font.family": "DejaVu Sans",
        "font.size": 8.8,
        "axes.titlesize": 9.8,
        "axes.labelsize": 8.8,
        "legend.fontsize": 7.5,
        "axes.edgecolor": "#333333",
        "axes.linewidth": 0.8,
    })


def subtitle_tag(tag):
    return "3-Seed Mean ± Std" if tag == "3seed" else "Seed 0"


def plot_fig_a(runs, out_dir, tag="3seed"):
    apply_paper_rc()
    targets = [("1.50x", "1.50x (Tight QoS, 2M)"), ("2.15x", "2.15x (Nominal QoS, 6M)")]
    fig, axes = plt.subplots(2, 2, figsize=(13.6, 7.6), gridspec_kw={"hspace": 0.40, "wspace": 0.20})

    x = np.arange(len(MIX_ORDER))
    width = 0.25
    offsets = [-width, 0.0, width]

    for col_idx, (tgt, tgt_title) in enumerate(targets):
        ax_ws = axes[0, col_idx]
        ax_fair = axes[1, col_idx]

        for p_idx, (pol, plabel, col_h, col_l) in enumerate(POLICIES):
            ws_h = [mean_std(runs[(m, tgt, pol)], "ws_H")[0] for m, _ in MIX_ORDER]
            ws_l = [mean_std(runs[(m, tgt, pol)], "ws_L")[0] for m, _ in MIX_ORDER]
            tot_m = [mean_std(runs[(m, tgt, pol)], "ws_total")[0] for m, _ in MIX_ORDER]
            tot_sd = [mean_std(runs[(m, tgt, pol)], "ws_total")[1] for m, _ in MIX_ORDER]
            xp = x + offsets[p_idx]

            ax_ws.bar(
                xp, ws_h, width * 0.92, color=col_h, edgecolor="#222222", linewidth=0.5,
                label=f"{plabel} ($WS_H$)" if col_idx == 0 else None,
            )
            ax_ws.bar(
                xp, ws_l, width * 0.92, bottom=ws_h, yerr=tot_sd if any(tot_sd) else None,
                capsize=2.2, error_kw={"elinewidth": 0.8, "ecolor": "#222222"},
                color=col_l, edgecolor="#222222", linewidth=0.5,
                hatch="//" if pol == "eblc" else None, alpha=0.92,
                label=f"{plabel} ($WS_L$)" if col_idx == 0 else None,
            )
            for xi, tm, ts in zip(xp, tot_m, tot_sd):
                ax_ws.text(
                    xi, tm + ts + 0.20, f"{tm:.2f}", ha="center", va="bottom",
                    fontsize=7.0, fontweight="bold" if pol == "eblc" else "normal", rotation=90,
                )

        ax_ws.set_xticks(x)
        ax_ws.set_xticklabels([lbl for _, lbl in MIX_ORDER], fontsize=8.0, rotation=12, ha="right")
        ax_ws.set_ylabel("Weighted Speedup ($WS_H + WS_L$)", fontweight="semibold")
        ax_ws.set_title(f"(a{col_idx+1}) Class-Split Weighted Speedup — {tgt_title}", fontweight="bold")
        ax_ws.set_ylim(0, 21.0 if col_idx == 0 else 17.8)
        ax_ws.grid(axis="y", linestyle="--", linewidth=0.5, alpha=0.45)
        if col_idx == 0:
            ax_ws.legend(ncol=3, fontsize=6.8, loc="upper left", frameon=True, framealpha=0.95)

        max_wst = 10.0
        for p_idx, (pol, plabel, col_h, _) in enumerate(POLICIES):
            wst_m = [mean_std(runs[(m, tgt, pol)], "wst_core_sd_pct")[0] for m, _ in MIX_ORDER]
            wst_sd = [mean_std(runs[(m, tgt, pol)], "wst_core_sd_pct")[1] for m, _ in MIX_ORDER]
            j_m = [mean_std(runs[(m, tgt, pol)], "jains_idx")[0] for m, _ in MIX_ORDER]
            max_wst = max(max_wst, max((m + s for m, s in zip(wst_m, wst_sd)), default=10.0))
            xp = x + offsets[p_idx]

            ax_fair.bar(
                xp, wst_m, width * 0.92, yerr=wst_sd if any(wst_sd) else None,
                capsize=2.2, error_kw={"elinewidth": 0.8, "ecolor": "#222222"},
                color=col_h, edgecolor="#222222", linewidth=0.55,
                label=plabel if col_idx == 0 else None,
            )
            for xi, wv, ws, jv in zip(xp, wst_m, wst_sd, j_m):
                ax_fair.text(
                    xi, wv + ws + 1.0, f"{wv:.1f}%", ha="center", va="bottom",
                    fontsize=6.8, rotation=90, fontweight="bold" if pol == "eblc" else "normal",
                )
                if wv >= 22.0:
                    ax_fair.text(
                        xi, wv * 0.44, f"J={jv:.3f}", ha="center", va="center",
                        fontsize=6.5, rotation=90, color="white", fontweight="bold",
                    )

        ax_fair.set_xticks(x)
        ax_fair.set_xticklabels([lbl for _, lbl in MIX_ORDER], fontsize=8.0, rotation=12, ha="right")
        ax_fair.set_ylabel("Worst-Core Slowdown vs 16c (%)", fontweight="semibold")
        ax_fair.set_title(f"(b{col_idx+1}) Tail Slowdown ($WstCore$) & Jain's $J$ — {tgt_title}", fontweight="bold")
        ax_fair.set_ylim(0, max_wst * 1.32)
        ax_fair.grid(axis="y", linestyle="--", linewidth=0.5, alpha=0.45)
        if col_idx == 0:
            ax_fair.legend(ncol=3, fontsize=7.4, loc="upper left", frameon=True, framealpha=0.95)

    fig.suptitle(
        f"Host Heterogeneity Evaluation ({subtitle_tag(tag)}) — Throughput, Tail Slowdown & Fairness",
        fontsize=11.2, fontweight="bold", y=0.985,
    )
    os.makedirs(out_dir, exist_ok=True)
    for ext in ("pdf", "png"):
        p = os.path.join(out_dir, f"figA_host_hetero_{tag}.{ext}")
        fig.savefig(p, dpi=300, bbox_inches="tight")
        print(f"Saved {p}")
    plt.close(fig)


def plot_locality_qos(runs, cores, out_dir, tag="3seed"):
    apply_paper_rc()
    fig, axes = plt.subplots(1, 3, figsize=(14.0, 4.35), gridspec_kw={"wspace": 0.24, "top": 0.80})
    x = np.arange(len(MIX_ORDER))
    width = 0.25
    offsets = [-width, 0.0, width]

    # (a) Job QoS% @ 1.50x
    ax = axes[0]
    sla_line = ax.axhline(99.0, color="#666666", linestyle="--", linewidth=1.0, label="99% SLA Target")
    pol_handles = []
    for p_idx, (pol, plabel, col_h, _) in enumerate(POLICIES):
        qm = [mean_std(runs[(m, "1.50x", pol)], "job_qos_pct")[0] for m, _ in MIX_ORDER]
        qsd = [mean_std(runs[(m, "1.50x", pol)], "job_qos_pct")[1] for m, _ in MIX_ORDER]
        xp = x + offsets[p_idx]
        cont = ax.bar(
            xp, qm, width * 0.9, yerr=qsd if any(qsd) else None,
            capsize=2.0, error_kw={"elinewidth": 0.75, "ecolor": "#222222"},
            color=col_h, edgecolor="#222", linewidth=0.5, label=plabel,
        )
        pol_handles.append(cont)
        for xi, mv, sd in zip(xp, qm, qsd):
            if mv < 99.8 or pol == "eblc":
                lbl = f"{mv:.1f}%" if mv < 99.95 else "100%"
                ax.text(
                    xi, mv + sd + 1.2, lbl, ha="center", va="bottom",
                    fontsize=6.3, rotation=90, fontweight="bold" if pol == "eblc" else "normal",
                )
    ax.set_xticks(x)
    ax.set_xticklabels([lbl for _, lbl in MIX_ORDER], fontsize=7.6, rotation=16, ha="right")
    ax.set_ylabel("PIM Job QoS Compliance (%)", fontweight="semibold")
    ax.set_title("(a) PIM Job QoS% at Tight Target (1.50x)", fontweight="bold")
    ax.set_ylim(0, 118)
    ax.grid(axis="y", linestyle="--", linewidth=0.5, alpha=0.45)

    # (b) H-core RBHR% preservation (per-seed mean -> mean +/- std)
    ax = axes[1]
    loc_specs = [
        ("S26_8H_8L", "1.50x", "8H+8L\n(1.50x)"),
        ("S26_8H_8L", "2.15x", "8H+8L\n(2.15x)"),
        ("S26_8H_hi_8L_lo", "1.50x", "8H_hi+8L_lo\n(1.50x)"),
        ("S26_8H_hi_8L_lo", "2.15x", "8H_hi+8L_lo\n(2.15x)"),
    ]
    lx = np.arange(len(loc_specs))
    for p_idx, (pol, plabel, col_h, _) in enumerate(POLICIES):
        means, sds = [], []
        for m, tgt, _ in loc_specs:
            by_seed = defaultdict(list)
            for r in cores[(m, tgt, pol)]:
                if r["core_class"].strip().upper().startswith("H"):
                    by_seed[int(r["seed"])].append(float(r["rbhr_pct"]))
            seed_means = [statistics.mean(v) for v in by_seed.values() if v]
            mv, sv = mean_std_vals(seed_means)
            means.append(mv)
            sds.append(sv)
        xp = lx + offsets[p_idx]
        ax.bar(
            xp, means, width * 0.9, yerr=sds if any(sds) else None,
            capsize=2.0, error_kw={"elinewidth": 0.75, "ecolor": "#222222"},
            color=col_h, edgecolor="#222", linewidth=0.5, label=plabel,
        )
        for xi, v, sv in zip(xp, means, sds):
            ax.text(
                xi, v + sv + 0.8, f"{v:.1f}%", ha="center", va="bottom",
                fontsize=6.4, rotation=90, fontweight="bold" if pol == "eblc" else "normal",
            )
    ax.set_xticks(lx)
    ax.set_xticklabels([s[2] for s in loc_specs], fontsize=7.8)
    ax.set_ylabel("Mean H-Core RBHR (%)", fontweight="semibold")
    ax.set_title("(b) H-Core Row-Buffer Locality Preservation", fontweight="bold")
    ax.set_ylim(0, 106)
    ax.grid(axis="y", linestyle="--", linewidth=0.5, alpha=0.45)

    # (c) Mode_PREA normalized to AT-0.90T (2.15x, per-seed ratio mean +/- std)
    ax = axes[2]
    for p_idx, (pol, plabel, col_h, _) in enumerate(POLICIES):
        means, sds = [], []
        for m, _ in MIX_ORDER:
            ref_by_seed = {int(r["seed"]): float(r["mode_prea"]) for r in runs[(m, "2.15x", "at090")]}
            ratios = []
            for r in runs[(m, "2.15x", pol)]:
                ref_v = max(1.0, ref_by_seed.get(int(r["seed"]), 1.0))
                ratios.append(float(r["mode_prea"]) / ref_v)
            mv, sv = mean_std_vals(ratios)
            means.append(mv)
            sds.append(sv)
        xp = x + offsets[p_idx]
        ax.bar(
            xp, means, width * 0.9, yerr=sds if any(sds) else None,
            capsize=2.0, error_kw={"elinewidth": 0.75, "ecolor": "#222222"},
            color=col_h, edgecolor="#222", linewidth=0.5, label=plabel,
        )
        for xi, v, sv in zip(xp, means, sds):
            ax.text(
                xi, v + sv + 0.025, f"{v:.2f}x", ha="center", va="bottom",
                fontsize=6.4, rotation=90, fontweight="bold" if pol == "eblc" else "normal",
            )
    ax.axhline(1.0, color="#666666", linestyle="--", linewidth=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels([lbl for _, lbl in MIX_ORDER], fontsize=7.6, rotation=16, ha="right")
    ax.set_ylabel("Mode_PREA Count (Norm. to AT-0.90T)", fontweight="semibold")
    ax.set_title("(c) Mode-Switch PREA Overhead (2.15x)", fontweight="bold")
    ax.set_ylim(0, 1.38)
    ax.grid(axis="y", linestyle="--", linewidth=0.5, alpha=0.45)

    handles = pol_handles + [sla_line]
    labels = [p[1] for p in POLICIES] + ["99% SLA Target (a)"]
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.935), ncol=4, frameon=True, fontsize=7.8)
    fig.suptitle(
        f"QoS Compliance, Row-Buffer Locality & Mode-Switch PREA Reduction ({subtitle_tag(tag)})",
        fontsize=11.0, fontweight="bold", y=0.99,
    )

    os.makedirs(out_dir, exist_ok=True)
    for ext in ("pdf", "png"):
        p = os.path.join(out_dir, f"figA2_locality_qos_{tag}.{ext}")
        fig.savefig(p, dpi=300, bbox_inches="tight")
        print(f"Saved {p}")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv-dir", default=os.path.join(RES_ROOT, "frozen_3seed"))
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--tag", default="3seed")
    args = ap.parse_args()

    out_dir = args.out_dir or os.path.join(args.csv_dir, "figures")
    runs, cores = load_data(args.csv_dir)
    plot_fig_a(runs, out_dir, tag=args.tag)
    plot_locality_qos(runs, cores, out_dir, tag=args.tag)


if __name__ == "__main__":
    main()
