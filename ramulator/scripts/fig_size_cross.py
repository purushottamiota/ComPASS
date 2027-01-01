#!/usr/bin/env python3
"""
Fig C (Track B + Track A Sync): Job-Size Scaling & Cross-Product Summary.

Matches EBLC_TrackB_Teammate_Plan-v2 (Day 3 B3.3 / Fig C spec):
  - Double-column 3-panel PDF/PNG (TrueType fonts, pdf.fonttype = 42):
      (a) Job QoS% across job sizes {0.5x=32K, 1.0x=64K, 1.5x=96K reqs/ch} comparing
          Proportional (1.75x) vs Fixed-Deadline (T_fixed = 2.00*T_only(1x)) on SPEC2026.
      (b) Aggregate Host IPC across Proportional (1.75x) & Fixed-Deadline (2.00x) on S26 & S06.
      (c) Track B Cross-Product Summary (S26_8H_8L + dyn_pim {0.5x,1.0x,1.5x} x {1.50x,2.15x} GEMV):
          Job QoS%, WstCore slowdown (%), and WS_total with 3-seed mean +/- std.

Usage:
  python3 scripts/fig_size_cross.py --trackb-dir results/hetero_host/frozen_3seed --tag 3seed
"""
import argparse
import csv
import io
import os
import statistics
import subprocess

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAM_DIR = os.path.dirname(SCRIPT_DIR)
REPO_DIR = os.path.dirname(RAM_DIR)
DEFAULT_TRACKA = os.path.join(RAM_DIR, "results", "hetero_pim", "frozen_3seed")
DEFAULT_TRACKB = os.path.join(RAM_DIR, "results", "hetero_host", "frozen_3seed")

POLICIES = [
    ("at090", "AT-BLC (0.90T)", "#3B7DD8"),
    ("at098", "AT-BLC (0.98T)", "#E67E22"),
    ("eblc", "E-BLC (gb02)", "#1E8449"),
]


def read_tracka_csv(filename, tracka_dir):
    local_p = os.path.join(tracka_dir, filename)
    if os.path.isfile(local_p):
        with open(local_p, encoding="utf-8") as f:
            return list(csv.DictReader(f))
    rel_git = f"ramulator/results/hetero_pim/frozen_3seed/{filename}"
    raw = subprocess.check_output(["git", "-C", REPO_DIR, "show", f"origin/hetero-pim:{rel_git}"], text=True)
    return list(csv.DictReader(io.StringIO(raw)))


def mean_std(vals):
    if not vals:
        return 0.0, 0.0
    m = statistics.mean(vals)
    sd = statistics.stdev(vals) if len(vals) >= 2 else 0.0
    return m, sd


def apply_paper_rc():
    plt.rcParams.update({
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "font.family": "DejaVu Sans",
        "font.size": 8.8,
        "axes.titlesize": 9.8,
        "axes.labelsize": 8.6,
        "legend.fontsize": 7.5,
        "axes.edgecolor": "#333333",
        "axes.linewidth": 0.8,
    })


def subtitle_tag(tag):
    return "3-Seed Mean ± Std" if tag == "3seed" else "Seed 0"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tracka-dir", default=DEFAULT_TRACKA)
    ap.add_argument("--trackb-dir", default=DEFAULT_TRACKB)
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--tag", default="3seed")
    args = ap.parse_args()

    out_dir = args.out_dir or os.path.join(args.trackb_dir, "figures")
    os.makedirs(out_dir, exist_ok=True)
    seed_set = set(args.seeds)

    a_runs = [r for r in read_tracka_csv("trackA_run_summary.csv", args.tracka_dir) if int(r["seed"]) in seed_set]
    a_jobs = [r for r in read_tracka_csv("trackA_per_job_metrics.csv", args.tracka_dir) if int(r["seed"]) in seed_set]
    with open(os.path.join(args.trackb_dir, "trackB_run_summary.csv"), encoding="utf-8") as f:
        b_runs = [r for r in csv.DictReader(f) if int(r["seed"]) in seed_set]

    apply_paper_rc()
    fig, axes = plt.subplots(1, 3, figsize=(15.0, 4.55), gridspec_kw={"wspace": 0.25, "top": 0.80})
    width = 0.25
    offsets = [-width, 0.0, width]

    # === Panel (a): Per-Size QoS% under Proportional (1.75x) vs Fixed-Deadline (2.00x) on S26 ===
    ax = axes[0]
    size_cats = [
        ("s26_g3_prop_175", "32768", "Prop\n0.5x"),
        ("s26_g3_prop_175", "65536", "Prop\n1.0x"),
        ("s26_g3_prop_175", "98304", "Prop\n1.5x"),
        ("s26_g3_fixed_200", "32768", "Fixed\n0.5x"),
        ("s26_g3_fixed_200", "65536", "Fixed\n1.0x"),
        ("s26_g3_fixed_200", "98304", "Fixed\n1.5x"),
    ]
    x = np.arange(len(size_cats))
    sla_line = ax.axhline(99.0, color="#666666", linestyle="--", linewidth=1.0, label="99% SLA Target (a)")
    ax.axvline(2.5, color="#555555", linestyle=":", linewidth=1.0)
    pol_handles = []
    for p_idx, (pol, plabel, col) in enumerate(POLICIES):
        qm, qsd = [], []
        for sc, sz, _ in size_cats:
            per_seed = []
            for s in sorted(seed_set):
                sub = [r for r in a_jobs if r["scenario_id"] == sc and int(r["seed"]) == s and r["policy"] == pol and r["job_size"] == sz]
                if sub:
                    per_seed.append(100.0 * sum(int(r["qos_pass"]) for r in sub) / len(sub))
            m, sd = mean_std(per_seed)
            qm.append(m)
            qsd.append(sd)
        xp = x + offsets[p_idx]
        cont = ax.bar(
            xp, qm, width * 0.9, yerr=qsd if any(qsd) else None, capsize=2.0,
            error_kw={"elinewidth": 0.75, "ecolor": "#222222"},
            color=col, edgecolor="#222", linewidth=0.5, label=plabel,
        )
        pol_handles.append(cont)
        for bx, m, sd in zip(xp, qm, qsd):
            if m < 10.0:
                ax.text(bx, m + sd + 1.5, f"{m:.0f}%", ha="center", va="bottom",
                        fontsize=6.5, fontweight="bold", rotation=90)
            elif m < 99.5:
                ax.text(bx, m + sd + 1.8, f"{m:.1f}%", ha="center", va="bottom",
                        fontsize=6.5, fontweight="bold" if pol == "eblc" else "normal", rotation=90)

    ax.set_xticks(x)
    ax.set_xticklabels([c[2] for c in size_cats], fontsize=7.6)
    ax.set_ylabel("Job QoS Compliance (%) [S26 Size Stress]", fontweight="semibold")
    ax.set_title("(a) Per-Size QoS%: Prop (1.75x) vs Fixed (2.00x)", fontweight="bold")
    ax.set_ylim(0, 118)
    ax.grid(axis="y", linestyle="--", linewidth=0.5, alpha=0.45)

    # === Panel (b): Aggregate Host IPC across Group 3 Prop vs Fixed (S06 & S26) ===
    ax = axes[1]
    ipc_cats = [
        ("s26_g3_prop_175", "S26 Prop\n(1.75x)"),
        ("s26_g3_fixed_200", "S26 Fixed\n(2.00x)"),
        ("s06_g3_prop_175", "S06 Prop\n(1.75x)"),
        ("s06_g3_fixed_200", "S06 Fixed\n(2.00x)"),
    ]
    x2 = np.arange(len(ipc_cats))
    max_ipc = 10.0
    for p_idx, (pol, plabel, col) in enumerate(POLICIES):
        im, isd = [], []
        for sc, _ in ipc_cats:
            vals = [float(r["agg_ipc"]) for r in a_runs if r["scenario_id"] == sc and r["policy"] == pol]
            m, sd = mean_std(vals)
            im.append(m)
            isd.append(sd)
            max_ipc = max(max_ipc, m + sd)
        xp = x2 + offsets[p_idx]
        ax.bar(
            xp, im, width * 0.9, yerr=isd if any(isd) else None, capsize=2.0,
            error_kw={"elinewidth": 0.75, "ecolor": "#222222"},
            color=col, edgecolor="#222", linewidth=0.5, label=plabel,
        )
        for xi, m, sd in zip(xp, im, isd):
            ax.text(xi, m + sd + 0.6, f"{m:.1f}", ha="center", va="bottom",
                    fontsize=6.7, rotation=90, fontweight="bold" if pol == "eblc" else "normal")
    ax.set_xticks(x2)
    ax.set_xticklabels([c[1] for c in ipc_cats], fontsize=7.8)
    ax.set_ylabel("Aggregate Host IPC [Higher = Better]", fontweight="semibold")
    ax.set_title("(b) Host Throughput under Size Heterogeneity", fontweight="bold")
    ax.set_ylim(0, max_ipc * 1.18)
    ax.grid(axis="y", linestyle="--", linewidth=0.5, alpha=0.45)

    # === Panel (c): Track B S26_8H_8L Cross-Product (dyn_pim: {0.5x,1.0x,1.5x} x {1.50x,2.15x}) ===
    ax = axes[2]
    xprod_rows = [r for r in b_runs if r["mix_id"] == "S26_8H_8L" and r["target"] == "dyn_pim"]
    assert xprod_rows, f"No dyn_pim cross-product rows found in {args.trackb_dir}"

    ax_ws = ax.twinx()

    for p_idx, (pol, plabel, col) in enumerate(POLICIES):
        sub = [r for r in xprod_rows if r["policy"] == pol]
        qm, qsd = mean_std([float(r["job_qos_pct"]) for r in sub])
        wcm, wcsd = mean_std([float(r["wst_core_sd_pct"]) for r in sub])
        wsm, wssd = mean_std([float(r["ws_total"]) for r in sub])

        px = np.array([0.0, 1.0]) + offsets[p_idx]
        ym = [qm, wcm]
        ysd = [qsd, wcsd]
        ax.bar(
            px, ym, width * 0.88, yerr=ysd if any(ysd) else None, capsize=2.0,
            error_kw={"elinewidth": 0.75, "ecolor": "#222222"},
            color=col, edgecolor="#222", linewidth=0.5, label=plabel,
        )
        for xi, m, sd in zip(px, ym, ysd):
            ax.text(xi, m + sd + 1.4, f"{m:.1f}%", ha="center", va="bottom",
                    fontsize=6.6, rotation=90, fontweight="bold" if pol == "eblc" else "normal")

        ws_x = 2.0 + offsets[p_idx]
        ax_ws.bar(
            [ws_x], [wsm], width * 0.88, yerr=[wssd] if wssd else None, capsize=2.0,
            error_kw={"elinewidth": 0.75, "ecolor": "#222222"},
            color=col, edgecolor="#222", linewidth=0.5,
        )
        ax_ws.text(ws_x, wsm + wssd + 0.25, f"{wsm:.2f}", ha="center", va="bottom",
                   fontsize=6.6, rotation=90, fontweight="bold" if pol == "eblc" else "normal")

    ax.axvline(1.5, color="#555555", linestyle=":", linewidth=1.0)
    ax.set_xticks([0.0, 1.0, 2.0])
    ax.set_xticklabels(["Job QoS\n(%)", "WstCore SD\n(%)", "Weighted\nSpeedup ($WS_{tot}$)"], fontsize=7.8)
    ax.set_ylabel("QoS / WstCore Slowdown (%)", fontweight="semibold")
    ax_ws.set_ylabel("Weighted Speedup ($WS_{tot}$)", fontweight="semibold")
    ax.set_ylim(0, 120)
    ax_ws.set_ylim(0, 12.2)
    ax.set_title("(c) Track B Cross-Product (S26 8H+8L + Dyn PIM)", fontweight="bold")
    ax.grid(axis="y", linestyle="--", linewidth=0.5, alpha=0.45)

    handles = pol_handles + [sla_line]
    labels = [p[1] for p in POLICIES] + ["99% SLA Target (a)"]
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.935), ncol=4, frameon=True, fontsize=7.8)
    fig.suptitle(
        f"Job-Size Scaling & Host-×-PIM Cross-Product Summary ({subtitle_tag(args.tag)})",
        fontsize=11.2, fontweight="bold", y=0.99,
    )
    for ext in ("pdf", "png"):
        p = os.path.join(out_dir, f"figC_size_cross_{args.tag}.{ext}")
        fig.savefig(p, dpi=300, bbox_inches="tight")
        print(f"Saved {p}")
    plt.close(fig)


if __name__ == "__main__":
    main()
