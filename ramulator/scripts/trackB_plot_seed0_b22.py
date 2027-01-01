#!/usr/bin/env python3
"""
Task B2.2: Publication Plot Script (Seed 0 Prototype for Fig A + Diagnostic Summary).

Reads trackB_run_summary.csv and trackB_per_core_metrics.csv and generates:
  - figA_host_hetero_seed0.pdf / .png
      2-panel figure matching EBLC_TrackB_Teammate_Plan-v2 (Page 16):
        (a) Stacked WS_H + WS_L grouped bars across all 5 frozen mixes x 2 targets (1.50x, 2.15x)
            for AT-0.90T, AT-0.98T, and E-BLC.
        (b) Worst-Core Slowdown WstCore (%) grouped bars with Jain's Fairness Index (J)
            annotated directly above each policy bar.
  - figA2_locality_qos_seed0.pdf / .png
      Supplementary 3-panel diagnostic (Job QoS%, H-core RBHR% on opposing locality /
      S26_8H_8L, and Mode_PREA reductions vs AT-0.90T).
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
    ("at090", "AT-0.90T", "#3B7DD8", "#8AB4F8"),
    ("at098", "AT-0.98T", "#E67E22", "#F5B7B1"),
    ("eblc", "E-BLC", "#1E8449", "#7DCEA0"),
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


def mean_metric(rows, key):
    vals = [float(r[key]) for r in rows]
    return statistics.mean(vals) if vals else 0.0


def std_metric(rows, key):
    vals = [float(r[key]) for r in rows]
    return statistics.stdev(vals) if len(vals) >= 2 else 0.0


def plot_fig_a(runs, out_dir, tag="seed0"):
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.edgecolor": "#444444",
        "axes.linewidth": 0.8,
    })

    targets = [("1.50x", "1.50x (Tight QoS, 2M)"), ("2.15x", "2.15x (Nominal QoS, 6M)")]
    fig, axes = plt.subplots(2, 2, figsize=(14.5, 8.2), gridspec_kw={"hspace": 0.36, "wspace": 0.22})

    x = np.arange(len(MIX_ORDER))
    width = 0.25
    offsets = [-width, 0.0, width]

    for col_idx, (tgt, tgt_title) in enumerate(targets):
        ax_ws = axes[0, col_idx]
        ax_fair = axes[1, col_idx]

        # Panel (a): Stacked WS_H + WS_L
        for p_idx, (pol, plabel, col_h, col_l) in enumerate(POLICIES):
            ws_h_vals = [mean_metric(runs[(m, tgt, pol)], "ws_H") for m, _ in MIX_ORDER]
            ws_l_vals = [mean_metric(runs[(m, tgt, pol)], "ws_L") for m, _ in MIX_ORDER]
            ws_tot = [h + l for h, l in zip(ws_h_vals, ws_l_vals)]
            xp = x + offsets[p_idx]

            ax_ws.bar(xp, ws_h_vals, width * 0.92, color=col_h, edgecolor="#222222", linewidth=0.5,
                      label=f"{plabel} ($WS_H$)" if col_idx == 0 else None)
            ax_ws.bar(xp, ws_l_vals, width * 0.92, bottom=ws_h_vals, color=col_l, edgecolor="#222222",
                      linewidth=0.5, hatch="//" if pol == "eblc" else None, alpha=0.92,
                      label=f"{plabel} ($WS_L$)" if col_idx == 0 else None)
            for xi, tot in zip(xp, ws_tot):
                ax_ws.text(xi, tot + 0.16, f"{tot:.2f}", ha="center", va="bottom",
                           fontsize=7.0, fontweight="bold" if pol == "eblc" else "normal", rotation=90)

        ax_ws.set_xticks(x)
        ax_ws.set_xticklabels([lbl for _, lbl in MIX_ORDER], fontsize=8.2, rotation=12, ha="right")
        ax_ws.set_ylabel("Weighted Speedup ($WS_H + WS_L$)", fontsize=9.5, fontweight="semibold")
        ax_ws.set_title(f"(a{col_idx+1}) Class-Split Weighted Speedup — {tgt_title}", fontsize=10.5, fontweight="bold")
        ax_ws.set_ylim(0, 20.5 if col_idx == 0 else 18.2)
        ax_ws.grid(axis="y", linestyle=":", alpha=0.55)
        if col_idx == 0:
            ax_ws.legend(ncol=3, fontsize=7.2, loc="upper left", frameon=True)

        # Panel (b): Worst-Core Slowdown (%) + Jain's Index cleanly placed inside bar
        max_wst = 10.0
        for p_idx, (pol, plabel, col_h, _) in enumerate(POLICIES):
            wst_vals = [mean_metric(runs[(m, tgt, pol)], "wst_core_sd_pct") for m, _ in MIX_ORDER]
            j_vals = [mean_metric(runs[(m, tgt, pol)], "jains_idx") for m, _ in MIX_ORDER]
            max_wst = max(max_wst, max(wst_vals) if wst_vals else 10.0)
            xp = x + offsets[p_idx]

            ax_fair.bar(xp, wst_vals, width * 0.92, color=col_h, edgecolor="#222222", linewidth=0.6,
                        label=plabel if col_idx == 0 else None)
            for xi, wv, jv in zip(xp, wst_vals, j_vals):
                ax_fair.text(xi, wv + 0.9, f"{wv:.1f}%",
                             ha="center", va="bottom", fontsize=6.8, rotation=90,
                             fontweight="bold" if pol == "eblc" else "normal")
                if wv >= 22.0:
                    ax_fair.text(xi, wv * 0.50, f"J={jv:.3f}",
                                 ha="center", va="center", fontsize=6.5, rotation=90,
                                 color="white", fontweight="bold")

        ax_fair.axhline(0.0, color="#666666", linewidth=0.7)
        ax_fair.set_xticks(x)
        ax_fair.set_xticklabels([lbl for _, lbl in MIX_ORDER], fontsize=8.2, rotation=12, ha="right")
        ax_fair.set_ylabel("Worst-Core Slowdown vs 16c (%) [lower=better]", fontsize=9.2, fontweight="semibold")
        ax_fair.set_title(f"(b{col_idx+1}) Tail Slowdown ($WstCore$) & Jain's $J$ — {tgt_title}", fontsize=10.5, fontweight="bold")
        ax_fair.set_ylim(0, max_wst * 1.30)
        ax_fair.grid(axis="y", linestyle=":", alpha=0.55)
        if col_idx == 0:
            ax_fair.legend(ncol=3, fontsize=7.8, loc="upper left", frameon=True)

    fig.suptitle(f"Track B Host Heterogeneity Evaluation ({tag}): Throughput, Slowdown & Fairness",
                 fontsize=12, fontweight="bold", y=0.99)
    os.makedirs(out_dir, exist_ok=True)
    for ext in ("pdf", "png"):
        p = os.path.join(out_dir, f"figA_host_hetero_{tag}.{ext}")
        fig.savefig(p, dpi=300, bbox_inches="tight")
        print(f"Saved {p}")
    plt.close(fig)


def plot_locality_qos(runs, cores, out_dir, tag="seed0"):
    fig, axes = plt.subplots(1, 3, figsize=(15.0, 4.4), gridspec_kw={"wspace": 0.25})
    x = np.arange(len(MIX_ORDER))
    width = 0.25
    offsets = [-width, 0.0, width]

    # Panel 1: Job QoS% @ 1.50x (tight target where AT-0.90T/AT-0.98T can struggle)
    ax = axes[0]
    ax.axhline(99.0, color="#7F8C8D", linestyle="--", linewidth=1.1, label="99% SLA")
    for p_idx, (pol, plabel, col_h, _) in enumerate(POLICIES):
        qvals = [mean_metric(runs[(m, "1.50x", pol)], "job_qos_pct") for m, _ in MIX_ORDER]
        ax.bar(x + offsets[p_idx], qvals, width * 0.9, color=col_h, edgecolor="#222", linewidth=0.5, label=plabel)
    ax.set_xticks(x)
    ax.set_xticklabels([lbl for _, lbl in MIX_ORDER], fontsize=7.8, rotation=18, ha="right")
    ax.set_ylabel("PIM Job QoS Compliance (%)", fontsize=9, fontweight="semibold")
    ax.set_title("(a) PIM Job QoS% at Tight Target (1.50x)", fontsize=10, fontweight="bold")
    ax.set_ylim(0, 112)
    ax.grid(axis="y", linestyle=":", alpha=0.55)
    ax.legend(fontsize=7.3, loc="lower right", frameon=True)

    # Panel 2: H-core RBHR% across S26_8H_8L & S26_8H_hi_8L_lo
    ax = axes[1]
    loc_specs = [
        ("S26_8H_8L", "1.50x", "8H+8L\n(1.50x)"),
        ("S26_8H_8L", "2.15x", "8H+8L\n(2.15x)"),
        ("S26_8H_hi_8L_lo", "1.50x", "8H_hi+8L_lo\n(1.50x)"),
        ("S26_8H_hi_8L_lo", "2.15x", "8H_hi+8L_lo\n(2.15x)"),
    ]
    lx = np.arange(len(loc_specs))
    for p_idx, (pol, plabel, col_h, _) in enumerate(POLICIES):
        vals = []
        for m, tgt, _ in loc_specs:
            hrows = [float(r["rbhr_pct"]) for r in cores[(m, tgt, pol)] if r["core_class"].strip().upper().startswith("H")]
            vals.append(statistics.mean(hrows) if hrows else 0.0)
        xp = lx + offsets[p_idx]
        ax.bar(xp, vals, width * 0.9, color=col_h, edgecolor="#222", linewidth=0.5, label=plabel)
        for xi, v in zip(xp, vals):
            ax.text(xi, v + 0.6, f"{v:.1f}", ha="center", va="bottom", fontsize=6.6, rotation=90)
    ax.set_xticks(lx)
    ax.set_xticklabels([s[2] for s in loc_specs], fontsize=8)
    ax.set_ylabel("Mean H-Core RBHR (%)", fontsize=9, fontweight="semibold")
    ax.set_title("(b) H-Core Row-Buffer Locality Preservation", fontsize=10, fontweight="bold")
    ax.set_ylim(0, 108)
    ax.grid(axis="y", linestyle=":", alpha=0.55)

    # Panel 3: Mode_PREA normalized to AT-0.90T (2.15x)
    ax = axes[2]
    for p_idx, (pol, plabel, col_h, _) in enumerate(POLICIES):
        vals = []
        for m, _ in MIX_ORDER:
            ref = max(1.0, mean_metric(runs[(m, "2.15x", "at090")], "mode_prea"))
            vals.append(mean_metric(runs[(m, "2.15x", pol)], "mode_prea") / ref)
        xp = x + offsets[p_idx]
        ax.bar(xp, vals, width * 0.9, color=col_h, edgecolor="#222", linewidth=0.5, label=plabel)
        for xi, v in zip(xp, vals):
            ax.text(xi, v + 0.02, f"{v:.2f}x", ha="center", va="bottom", fontsize=6.5, rotation=90)
    ax.axhline(1.0, color="#666", linestyle="--", linewidth=0.9)
    ax.set_xticks(x)
    ax.set_xticklabels([lbl for _, lbl in MIX_ORDER], fontsize=7.8, rotation=18, ha="right")
    ax.set_ylabel("Mode_PREA Count (Norm. to AT-0.90T)", fontsize=9, fontweight="semibold")
    ax.set_title("(c) Mode-Switch PREA Overhead (2.15x)", fontsize=10, fontweight="bold")
    ax.set_ylim(0, 1.35)
    ax.grid(axis="y", linestyle=":", alpha=0.55)

    os.makedirs(out_dir, exist_ok=True)
    for ext in ("pdf", "png"):
        p = os.path.join(out_dir, f"figA2_locality_qos_{tag}.{ext}")
        fig.savefig(p, dpi=300, bbox_inches="tight")
        print(f"Saved {p}")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv-dir", default=os.path.join(RES_ROOT, "seed0"))
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--tag", default="seed0")
    args = ap.parse_args()

    out_dir = args.out_dir or os.path.join(args.csv_dir, "figures")
    runs, cores = load_data(args.csv_dir)
    plot_fig_a(runs, out_dir, tag=args.tag)
    plot_locality_qos(runs, cores, out_dir, tag=args.tag)


if __name__ == "__main__":
    main()
