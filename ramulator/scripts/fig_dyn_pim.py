#!/usr/bin/env python3
"""
Fig B (Track B + Track A Sync): Bidirectional Dynamic PIM Adaptation Timeline.

Matches EBLC_TrackB_Teammate_Plan-v2 (Day 3 B3.3 / Fig B spec):
  - Double-column 2-scenario x 3-tier synchronized timeline PDF/PNG (TrueType fonts):
      (a) Loose -> Tight (L->T: 2.15x -> 1.25x, s26_g1_l2t_215_125)
      (b) Tight -> Loose (T->L: 1.25x -> 2.15x, s26_g1_t2l_125_215)
    Showing:
      Top tier:    Per-job completion C_j / T_j vs 1.00x SLA line (AT-0.90T, AT-0.98T, E-BLC)
                   plus 3-seed summary badge computed directly from trackA_run_summary.csv
      Middle tier: E-BLC adaptive quota turn_P ({64, 128, 256}) & effective N_limit (16..128)
      Bottom tier: E-BLC EMA rate (bursts / 100 WCK) & slack_ratio (%) vs 2% risk & 8% high thresholds

Reads Track A CSVs from --tracka-dir (defaulting to local results/hetero_pim/frozen_3seed if present,
with automatic fallback to `git show origin/hetero-pim:ramulator/results/hetero_pim/frozen_3seed/...`).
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

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAM_DIR = os.path.dirname(SCRIPT_DIR)
REPO_DIR = os.path.dirname(RAM_DIR)
DEFAULT_TRACKA = os.path.join(RAM_DIR, "results", "hetero_pim", "frozen_3seed")
DEFAULT_OUT = os.path.join(RAM_DIR, "results", "hetero_host", "frozen_3seed", "figures")

POLICIES = [
    ("at090", "AT-BLC (0.90T)", "#3B7DD8", "o", "--"),
    ("at098", "AT-BLC (0.98T)", "#E67E22", "s", "-."),
    ("eblc", "E-BLC (gb02)", "#1E8449", "D", "-"),
]


def read_tracka_csv(filename, tracka_dir):
    local_p = os.path.join(tracka_dir, filename)
    if os.path.isfile(local_p):
        with open(local_p, encoding="utf-8") as f:
            return list(csv.DictReader(f))
    rel_git = f"ramulator/results/hetero_pim/frozen_3seed/{filename}"
    raw = subprocess.check_output(["git", "-C", REPO_DIR, "show", f"origin/hetero-pim:{rel_git}"], text=True)
    return list(csv.DictReader(io.StringIO(raw)))


def apply_paper_rc():
    plt.rcParams.update({
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "font.family": "DejaVu Sans",
        "font.size": 8.8,
        "axes.titlesize": 9.8,
        "axes.labelsize": 8.6,
        "legend.fontsize": 7.3,
        "axes.edgecolor": "#333333",
        "axes.linewidth": 0.8,
    })


def build_epoch_axis(rows):
    """Map (job_id, epoch_idx) linearly within each job [j, j+1) so epoch traces align cleanly with per-job x=j."""
    by_j = {}
    for r in rows:
        by_j.setdefault(int(r["job_id"]), []).append(r)
    xs, turn_p, eff_n, ema_r, slack_r = [], [], [], [], []
    for j in sorted(by_j):
        jrows = sorted(by_j[j], key=lambda x: int(x["epoch_idx"]))
        n_ep = max(1, len(jrows))
        for k, r in enumerate(jrows):
            xs.append(j + (k + 0.5) / n_ep)
            turn_p.append(int(r["turn_P"]))
            eff_n.append(int(r["effective_N"]))
            ema_s = r.get("ema_rate", "")
            sr_s = r.get("slack_ratio", "")
            ema_r.append(float(ema_s) if ema_s not in ("", None) else 0.0)
            slack_r.append(float(sr_s) * 100.0 if sr_s not in ("", None) else float("nan"))
    return xs, turn_p, eff_n, ema_r, slack_r


def summarize_3seed_scenario(aruns, sc):
    out = {}
    by_seed = {}
    for pol in ("at090", "at098", "eblc"):
        sub = sorted([r for r in aruns if r["scenario_id"] == sc and r["policy"] == pol], key=lambda r: int(r["seed"]))
        out[pol] = {
            "qos": statistics.mean(float(r["job_qos_pct"]) for r in sub),
            "p2_ipc": statistics.mean(float(r["phase2_ipc"]) for r in sub),
            "wrst": max(float(r["wrst_over_T"]) for r in sub),
        }
        by_seed[pol] = {int(r["seed"]): float(r["post_sw_cpu_cycles"]) for r in sub}
    post_deltas = [
        (by_seed["eblc"][s] / by_seed["at090"][s] - 1.0) * 100.0
        for s in sorted(by_seed["eblc"])
        if s in by_seed["at090"] and by_seed["at090"][s] > 0
    ]
    out["post_sw_pct_vs_at090"] = statistics.mean(post_deltas) if post_deltas else 0.0
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tracka-dir", default=DEFAULT_TRACKA)
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--suite", choices=["spec2026", "spec2006"], default="spec2026")
    ap.add_argument("--tag", default="3seed")
    args = ap.parse_args()

    out_dir = args.out_dir or (
        os.path.join(RAM_DIR, "results", "hetero_host", f"seed{args.seed}", "figures")
        if args.tag == f"seed{args.seed}"
        else DEFAULT_OUT
    )
    os.makedirs(out_dir, exist_ok=True)

    pref = "s26" if args.suite == "spec2026" else "s06"
    scenarios = [
        (f"{pref}_g1_l2t_215_125", f"(a) Loose -> Tight (2.15x -> 1.25x, {args.suite.upper()})"),
        (f"{pref}_g1_t2l_125_215", f"(b) Tight -> Loose (1.25x -> 2.15x, {args.suite.upper()})"),
    ]
    switch_j = {0: 5, 1: 3, 2: 7}.get(args.seed, 5)

    aruns = read_tracka_csv("trackA_run_summary.csv", args.tracka_dir)
    pjobs = read_tracka_csv("trackA_per_job_metrics.csv", args.tracka_dir)
    figb_ep = read_tracka_csv("trackA_figB_dynamic_slice.csv", args.tracka_dir)

    apply_paper_rc()
    fig, axes = plt.subplots(3, 2, figsize=(13.6, 8.3), sharex="col", gridspec_kw={"hspace": 0.22, "wspace": 0.25})

    for col_idx, (sc, title) in enumerate(scenarios):
        ax_ct = axes[0, col_idx]
        ax_np = axes[1, col_idx]
        ax_sl = axes[2, col_idx]

        # 1. Per-job C_j / T_j (ch0)
        max_j = 0
        for pol, plabel, color, marker, ls in POLICIES:
            sub = [
                r for r in pjobs
                if r["scenario_id"] == sc and int(r["seed"]) == args.seed and r["policy"] == pol and int(r["ch_id"]) == 0
            ]
            sub.sort(key=lambda r: int(r["job_id"]))
            js = [int(r["job_id"]) for r in sub]
            cts = [float(r["C_over_T"]) for r in sub]
            if js:
                max_j = max(max_j, max(js))
            ax_ct.plot(js, cts, marker=marker, markersize=3.5, linestyle=ls, linewidth=1.55, color=color, label=plabel)

        ax_ct.axhline(1.00, color="#C0392B", linestyle="--", linewidth=1.1, label="1.00x SLA Deadline")
        ax_ct.axvline(switch_j - 0.5, color="#555555", linestyle=":", linewidth=1.2)
        ax_ct.axvspan(switch_j - 0.5, max_j + 0.8, color="#F2F4F4", alpha=0.65, zorder=0)
        ax_ct.text(switch_j + 0.4, 1.255, f"Phase 2 (j >= {switch_j})",
                   fontsize=7.5, color="#333333", fontweight="semibold", va="top")

        # 3-seed summary badge
        s3 = summarize_3seed_scenario(aruns, sc)
        if "l2t" in sc:
            badge = (
                f"3-Seed QoS: E-BLC {s3['eblc']['qos']:.1f}% | "
                f"AT90 {s3['at090']['qos']:.1f}% | AT98 {s3['at098']['qos']:.1f}%"
            )
            badge_y = 0.805 if col_idx == 0 else 0.77
            badge_x = 0.98
            ha = "right"
            loc_y = 0.03
        else:
            badge = (
                f"3-Seed QoS: E-BLC {s3['eblc']['qos']:.1f}% (AT90 {s3['at090']['qos']:.1f}%)\n"
                f"Post-Switch Time: {s3['post_sw_pct_vs_at090']:+.1f}% vs AT90"
            )
            loc_y = 0.04
        if "l2t" in sc:
            ax_ct.text(0.98, 0.25, badge, transform=ax_ct.transAxes, ha="right", va="bottom",
                       fontsize=6.9, bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#BBBBBB", alpha=0.92))
        else:
            ax_ct.text(0.98, 0.95, badge, transform=ax_ct.transAxes, ha="right", va="top",
                       fontsize=6.9, bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#BBBBBB", alpha=0.92))

        ax_ct.set_title(title, fontweight="bold")
        ax_ct.set_ylabel("Job Completion $C_j / T_j$", fontweight="semibold")
        ax_ct.set_ylim(0.75, 1.28)
        ax_ct.grid(True, linestyle="--", linewidth=0.5, alpha=0.45)
        if col_idx == 0:
            ax_ct.legend(ncol=2, loc="lower right", fontsize=6.9, frameon=True, framealpha=0.95)

        # 2. E-BLC turn_P & effective_N along aligned epoch axis
        esub = [
            r for r in figb_ep
            if r["scenario_id"] == sc and int(r["seed"]) == args.seed and r["policy"] == "eblc" and int(r["ch_id"]) == 0
        ]
        xs, turn_p, eff_n, ema_r, slack_r = build_epoch_axis(esub)

        ax_p = ax_np.twinx()
        l1 = ax_np.step(xs, eff_n, where="mid", color="#6C3483", linewidth=1.45, label="$N_{limit}$ (Host Quota)")
        l2 = ax_p.step(xs, turn_p, where="mid", color="#1E8449", linewidth=1.25, alpha=0.84, linestyle="--", label="$P$ (PIM Bursts/Turn)")
        ax_np.axvline(switch_j - 0.5, color="#555555", linestyle=":", linewidth=1.2)
        ax_np.axvspan(switch_j - 0.5, max_j + 0.8, color="#F2F4F4", alpha=0.65, zorder=0)
        ax_np.set_ylabel("Effective $N_{limit}$", color="#6C3483", fontweight="semibold")
        ax_p.set_ylabel("E-BLC $P$", color="#1E8449", fontweight="semibold")
        ax_np.set_ylim(0, 148)
        ax_p.set_ylim(0, 296)
        ax_np.set_yticks([16, 32, 64, 96, 128])
        ax_p.set_yticks([64, 128, 256])
        ax_np.grid(True, linestyle="--", linewidth=0.5, alpha=0.45)
        if col_idx == 0:
            lines = l1 + l2
            ax_np.legend(lines, [l.get_label() for l in lines], loc="upper right", fontsize=7.1, frameon=True, framealpha=0.95)

        # 3. E-BLC Slack Ratio & EMA rate (display window [-12, 40] to capture Phase 2 transition jumps)
        ax_e = ax_sl.twinx()
        s_clean = [(x, max(-11.5, min(39.5, sv))) for x, sv in zip(xs, slack_r) if sv == sv]
        l3 = ax_sl.plot([p[0] for p in s_clean], [p[1] for p in s_clean], color="#2874A6", linewidth=1.25, label="Slack Ratio (%)")
        l4 = ax_sl.axhline(2.0, color="#C0392B", linestyle="--", linewidth=1.0, label="2% Risk Threshold")
        l4b = ax_sl.axhline(8.0, color="#1E8449", linestyle=":", linewidth=0.95, label="8% High-Slack Threshold")
        l5 = ax_e.plot(xs, [r * 100.0 for r in ema_r], color="#B7950B", linewidth=1.15, alpha=0.85, label="EMA Rate (×100)")
        ax_sl.axvline(switch_j - 0.5, color="#555555", linestyle=":", linewidth=1.2)
        ax_sl.axvspan(switch_j - 0.5, max_j + 0.8, color="#F2F4F4", alpha=0.65, zorder=0)
        ax_sl.set_xlabel("PIM Job Index ($j$, Ch 0)", fontweight="semibold")
        ax_sl.set_ylabel("Slack Ratio (%)", color="#2874A6", fontweight="semibold")
        ax_e.set_ylabel("EMA Rate (bursts / 100 WCK)", color="#B7950B", fontweight="semibold")
        ax_sl.set_ylim(-12, 40)
        ax_e.set_ylim(2.5, 9.0)
        ax_sl.set_xlim(-0.5, max_j + 0.6)
        ax_sl.grid(True, linestyle="--", linewidth=0.5, alpha=0.45)
        if col_idx == 0:
            lines = l3 + [l4, l4b] + l5
            ax_sl.legend(lines, [l.get_label() for l in lines], loc="upper right", ncol=2, fontsize=6.6, frameon=True, framealpha=0.95)

    scope_lbl = f"Rep. Seed {args.seed} Trajectory + 3-Seed QoS" if args.tag == "3seed" else f"Seed {args.seed}"
    fig.suptitle(
        f"Bidirectional Dynamic PIM Target Adaptation ({args.suite.upper()}, {scope_lbl})",
        fontsize=11.2, fontweight="bold", y=0.985,
    )
    for ext in ("pdf", "png"):
        p = os.path.join(out_dir, f"figB_dyn_pim_{args.tag}.{ext}")
        fig.savefig(p, dpi=300, bbox_inches="tight")
        print(f"Saved {p}")
    plt.close(fig)


if __name__ == "__main__":
    main()
