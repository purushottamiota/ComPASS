#!/usr/bin/env python3
"""
3-Seed Aggregator, Manifest Integrity Audit, Statistical Tests & Plot Generator
for ComPASS E-BLC Evaluation (LPDDR5-6400, JESD209-5C).

Reads nested seed directories under ramulator/results/seed{0,1,2}/ and outputs:
  1. manifest_audit.csv / manifest_audit_report.md  (provenance, P-cap, 2M/6M, invariants)
  2. coverage_matrix.md                             (seed x suite x target completion grid)
  3. headline_3seed_summary.csv / .md / .tex        (mean +/- std across completed seeds)
  4. wilcoxon_3seed_tests.csv                       (exact paired Wilcoxon + Holm + CI + d_z)
  5. fig8_qos_compliance.{pdf,png}                  (Job & Channel QoS across 1.25x-3.00x)
  6. fig9_host_slowdown_and_worstcore.{pdf,png}     (Host & Worst-Core Slowdown%)
  7. fig11_prea_and_stalls.{pdf,png}                (Mode PREAs, Useless ACTs, 7-cat stalls)

By default, NEVER mixes P<=128 legacy seed0 runs with P<=256 unified headline runs.
Use --allow-seed0-fallback only for exploratory previews (clearly tagged in outputs).
"""

from __future__ import annotations

import argparse
import csv
import glob
import json
import math
import os
import random
import statistics
import sys
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

try:
    import numpy as np
    from scipy import stats as scipy_stats
    HAS_SCIPY = True
except Exception:
    HAS_SCIPY = False

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAS_MPL = True
except Exception:
    HAS_MPL = False


SEEDS = [0, 1, 2]
SUITES = ["spec2006", "spec2026"]
MULTS = ["1.25", "1.5", "1.75", "2.15", "3.0"]
EXPECTED_PIM_ONLY = 709928
EXPECTED_INSTS = {"1.25": 2000000, "1.5": 2000000, "1.75": 2000000, "2.15": 6000000, "3.0": 6000000}

STALL_COLS = [
    "Stall_Refresh",
    "Stall_PREA_RPab",
    "Stall_tRAS_Drain",
    "Stall_QoS_BLP_Gated",
    "Stall_Turn_Drain",
    "Stall_Bank_Timing",
    "Stall_Idle",
]

AGG_METRICS = [
    "Host_IPC",
    "Host_Slowdown_Pct",
    "Weighted_Speedup",
    "Harmonic_Speedup",
    "Worst_Core_Slowdown_Pct",
    "Jobs_Meeting_QoS_Pct",
    "Ch_Jobs_Meeting_QoS_Pct",
    "Worst_Job_Over_Target",
    "P95_Job_Over_Target",
    "PREA_Commands",
    "Mode_PREAs_Per_Job",
    "Useless_ACTs",
    "PREA_Stall_Cycles",
    "Mean_Host_Turn_Bursts",
    "Mean_PIM_Turn_Reqs",
    "EBLC_Lent_Consumed_Bursts",
    "EBLC_BLP_Bypasses",
    "EBLC_PREA_Vetoes",
    "EBLC_PREA_Overlap_Reqs",
    "Sched_Total_Jobs",
    "Total_DRAM_Cycles",
    *STALL_COLS,
]


def safe_float(val: Any, default: float = float("nan")) -> float:
    if val is None or val == "" or str(val).strip().upper() == "N/A":
        return default
    try:
        return float(val)
    except Exception:
        return default


def load_json(path: str) -> Optional[Dict[str, Any]]:
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def load_csv_rows(path: str) -> List[Dict[str, str]]:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
        return list(csv.DictReader(f))


def row_by_key(csv_path: str, key: str) -> Optional[Dict[str, str]]:
    for r in load_csv_rows(csv_path):
        if r.get("Key", "").strip() == key:
            return r
    return None


def mean_std(vals: List[float]) -> Tuple[float, float, int]:
    clean = [v for v in vals if not math.isnan(v)]
    n = len(clean)
    if n == 0:
        return float("nan"), float("nan"), 0
    if n == 1:
        return clean[0], 0.0, 1
    return statistics.mean(clean), statistics.stdev(clean), n


def fmt_ms(mean_v: float, std_v: float, n: int, digits: int = 2, suffix: str = "") -> str:
    if n == 0 or math.isnan(mean_v):
        return "—"
    if n == 1:
        return f"{mean_v:.{digits}f}{suffix}"
    return f"{mean_v:.{digits}f} ± {std_v:.{digits}f}{suffix}"


def fmt_ms_tex(mean_v: float, std_v: float, n: int, digits: int = 2, suffix: str = "") -> str:
    if n == 0 or math.isnan(mean_v):
        return "--"
    if n == 1:
        return f"{mean_v:.{digits}f}{suffix}"
    return f"{mean_v:.{digits}f} $\\pm$ {std_v:.{digits}f}{suffix}"


def eblc_variant_slug(warm: str, gb: str) -> str:
    warm_tok = "_warm" if warm == "on" else ""
    return f"eblc_scope_eblc_rank_blp_qos_p256{warm_tok}_{gb}_prea_adapt_dec"


def audit_folder(
    folder: str,
    label: str,
    expected_seed: int,
    expected_suite: str,
    expected_mult: str,
    policy_key: str,
    require_eblc_p256: bool = False,
    expected_warm: Optional[str] = None,
    expected_insts_override: Optional[int] = None,
) -> Dict[str, Any]:
    mpath = os.path.join(folder, "run_manifest.json")
    cpath = os.path.join(folder, "_csvs", "compass_evaluation_metrics.csv")
    issues: List[str] = []
    rec: Dict[str, Any] = {
        "Label": label,
        "Seed": expected_seed,
        "Suite": expected_suite,
        "Target": expected_mult,
        "PolicyKey": policy_key,
        "Folder": folder,
        "Exists": os.path.isdir(folder),
        "Status": "missing",
        "GitCommit": "",
        "InstLim": "",
        "MaxPMult": "",
        "WarmStart": "",
        "PIMOnly": "",
        "SchedJobs": "",
        "AddrOverflow": "",
        "UselessACTs": "",
        "Pass": False,
        "Issues": "",
    }
    if not os.path.isdir(folder):
        rec["Issues"] = "folder_missing"
        return rec

    manifest = load_json(mpath)
    if manifest is None:
        issues.append("missing_or_bad_manifest")
    else:
        rec["Status"] = str(manifest.get("status", "unknown"))
        rec["GitCommit"] = str(manifest.get("git_commit", ""))
        if rec["Status"] != "complete":
            issues.append(f"status={rec['Status']}")
        sig = manifest.get("signature") or {}
        if sig.get("random_seed") != expected_seed:
            issues.append(f"seed={sig.get('random_seed')}!=exp({expected_seed})")
        if sig.get("suite") != expected_suite:
            issues.append(f"suite={sig.get('suite')}!=exp({expected_suite})")
        if sig.get("cpu_tick") != 3 or sig.get("mem_tick") != 4:
            issues.append(f"clk={sig.get('cpu_tick')}:{sig.get('mem_tick')}!=3:4")
        exp_insts = expected_insts_override or EXPECTED_INSTS.get(expected_mult, 2000000)
        act_insts = sig.get("expected_limit_insts")
        rec["InstLim"] = str(act_insts) if act_insts is not None else ""
        if act_insts != exp_insts:
            issues.append(f"insts={act_insts}!=exp({exp_insts})")
        eblc_sig = sig.get("eblc") or {}
        if eblc_sig:
            rec["MaxPMult"] = str(eblc_sig.get("eblc_qos_max_p_mult", ""))
            rec["WarmStart"] = str(eblc_sig.get("eblc_qos_warm_start", ""))
            if require_eblc_p256 and eblc_sig.get("eblc_qos_max_p_mult") != 4:
                issues.append(f"max_p_mult={eblc_sig.get('eblc_qos_max_p_mult')}!=4")
            if expected_warm is not None and eblc_sig.get("eblc_qos_warm_start") != expected_warm:
                issues.append(f"warm={eblc_sig.get('eblc_qos_warm_start')}!=exp({expected_warm})")
        elif require_eblc_p256:
            issues.append("missing_eblc_signature")

    row = row_by_key(cpath, policy_key)
    if row is None:
        issues.append(f"missing_csv_row({policy_key})")
    else:
        po = safe_float(row.get("PIM_Only_Ticks"))
        ov = safe_float(row.get("Addr_Overflow_Reqs"))
        ua = safe_float(row.get("Useless_ACTs"))
        sj = safe_float(row.get("Sched_Total_Jobs"))
        rec["PIMOnly"] = f"{int(po)}" if not math.isnan(po) else ""
        rec["AddrOverflow"] = f"{int(ov)}" if not math.isnan(ov) else ""
        rec["UselessACTs"] = f"{int(ua)}" if not math.isnan(ua) else ""
        rec["SchedJobs"] = f"{int(sj)}" if not math.isnan(sj) else ""
        if not math.isnan(po) and int(po) != EXPECTED_PIM_ONLY:
            issues.append(f"pim_only={int(po)}!=exp({EXPECTED_PIM_ONLY})")
        if not math.isnan(ov) and int(ov) != 0:
            issues.append(f"addr_overflow={int(ov)}")
        if policy_key == "eblc" and not math.isnan(ua) and int(ua) != 0:
            issues.append(f"eblc_useless_acts={int(ua)}")
        if expected_mult in ("2.15", "3.0") and not math.isnan(sj) and int(sj) < 10:
            issues.append(f"sched_jobs={int(sj)}<10")

    rec["Pass"] = len(issues) == 0
    rec["Issues"] = "; ".join(issues) if issues else "OK"
    return rec


def locate_eblc_run(results_dir: str, seed: int, suite: str, mult: str, warm: str, gb: str, allow_fallback: bool, nolend: bool = False) -> Tuple[Optional[str], bool]:
    if nolend and warm == "off" and gb == "gb02":
        p = os.path.join(results_dir, f"seed{seed}", "eblc", "warm_off_gb02_nolend", suite, f"target{mult}")
        return (p if os.path.isdir(p) else None), False
    warm_dir = "warm_on" if warm == "on" else "warm_off"
    slug = eblc_variant_slug(warm, gb)
    primary = os.path.join(results_dir, f"seed{seed}", "eblc", suite, f"target{mult}", warm_dir, slug)
    if os.path.isdir(primary):
        return primary, False
    if allow_fallback and seed == 0 and warm == "off" and gb == "gb00":
        fb = os.path.join(
            results_dir, "seed0", "eblc", "decoupled_and_tight_qos",
            "decoupled_lending", suite, mult, "full_adapt"
        )
        if os.path.isdir(fb):
            return fb, True
        if mult == "1.25":
            fb125 = os.path.join(
                results_dir, "seed0", "eblc", "decoupled_and_tight_qos",
                "tight_qos_1.25x", suite, "full_cold_p256"
            )
            if os.path.isdir(fb125):
                return fb125, True
    return None, False


def locate_atblc_rank(results_dir: str, seed: int, suite: str, mult: str, allow_fallback: bool) -> Tuple[Optional[str], bool]:
    primary = os.path.join(results_dir, f"seed{seed}", "eblc", suite, f"target{mult}", "rerun_atblc_scope_rank")
    if os.path.isdir(primary):
        return primary, False
    if allow_fallback and seed == 0:
        tag = f"s{'06' if suite == 'spec2006' else '26'}_{mult}_atblc_rank"
        fb = os.path.join(results_dir, "seed0", "eblc", "canonical_709928_5b85ec80", tag)
        if os.path.isdir(fb):
            return fb, True
    return None, False


def read_paired_vectors(suite: str, base_folder: str, eblc_folder: str, ref_key: str = "atblc") -> Dict[str, Tuple[float, float]]:
    """
    Returns {unit_id: (ref_ipc, eblc_ipc)} where unit_id is core index (spec2006)
    or benchmark name (spec2026). Falls back to per_core_time_to_limit.csv if needed.
    """
    if suite == "spec2026":
        eb_path = os.path.join(eblc_folder, "_csvs", "per_benchmark_ipc.csv")
        ref_path = os.path.join(base_folder, "_csvs", "per_benchmark_ipc.csv")
        eb_rows = {r["Benchmark"]: r for r in load_csv_rows(eb_path) if r.get("Benchmark")}
        ref_rows = {r["Benchmark"]: r for r in load_csv_rows(ref_path) if r.get("Benchmark")}
        out: Dict[str, Tuple[float, float]] = {}
        for bm, er in eb_rows.items():
            rr = ref_rows.get(bm)
            if rr is None:
                continue
            ref_ipc = safe_float(rr.get(f"{ref_key}_IPC"))
            eb_ipc = safe_float(er.get("eblc_IPC"))
            if not math.isnan(ref_ipc) and not math.isnan(eb_ipc) and ref_ipc > 0:
                out[bm] = (ref_ipc, eb_ipc)
        return out

    # spec2006: per_core_time_to_limit.csv
    eb_rows_all = [r for r in load_csv_rows(os.path.join(eblc_folder, "_csvs", "per_core_time_to_limit.csv")) if r.get("Key") == "eblc"]
    ref_rows_all = [r for r in load_csv_rows(os.path.join(base_folder, "_csvs", "per_core_time_to_limit.csv")) if r.get("Key") == ref_key]
    eb_map = {f"m{r.get('Mix', '0')}_c{r.get('Core', '')}": r for r in eb_rows_all}
    ref_map = {f"m{r.get('Mix', '0')}_c{r.get('Core', '')}": r for r in ref_rows_all}
    out = {}
    for uid, er in eb_map.items():
        rr = ref_map.get(uid)
        if rr is None:
            continue
        ref_ipc = safe_float(rr.get("Core_IPC"))
        eb_ipc = safe_float(er.get("Core_IPC"))
        if not math.isnan(ref_ipc) and not math.isnan(eb_ipc) and ref_ipc > 0:
            out[uid] = (ref_ipc, eb_ipc)
    return out


def compute_paired_stats(pairs: Dict[str, Tuple[float, float]]) -> Optional[Dict[str, Any]]:
    if not HAS_SCIPY or len(pairs) < 3:
        return None
    keys = sorted(pairs.keys())
    ref_ipcs = np.array([pairs[k][0] for k in keys], dtype=float)
    eb_ipcs = np.array([pairs[k][1] for k in keys], dtype=float)
    pct_gains = (eb_ipcs - ref_ipcs) / ref_ipcs * 100.0
    n = len(keys)
    mean_gain = float(np.mean(pct_gains))
    std_gain = float(np.std(pct_gains, ddof=1)) if n > 1 else 0.0
    dz = (mean_gain / std_gain) if std_gain > 0 else 0.0
    improved = int(np.sum(eb_ipcs > ref_ipcs))
    diffs = eb_ipcs - ref_ipcs
    if np.allclose(diffs, 0.0):
        w_p = 1.0
        t_p = 1.0
    else:
        try:
            _, w_p = scipy_stats.wilcoxon(eb_ipcs, ref_ipcs, zero_method="wilcox", alternative="two-sided", method="exact")
            w_p = float(w_p)
        except Exception:
            _, w_p = scipy_stats.wilcoxon(eb_ipcs, ref_ipcs, zero_method="wilcox", alternative="two-sided")
            w_p = float(w_p)
        try:
            _, t_p = scipy_stats.ttest_rel(eb_ipcs, ref_ipcs)
            t_p = float(t_p)
        except Exception:
            t_p = float("nan")
    rng = random.Random(42)
    boots = []
    plist = pct_gains.tolist()
    for _ in range(2000):
        samp = [plist[rng.randrange(n)] for _ in range(n)]
        boots.append(sum(samp) / n)
    boots.sort()
    ci_lo = boots[int(0.025 * len(boots))]
    ci_hi = boots[int(0.975 * len(boots))]
    return {
        "N": n,
        "Mean_Paired_IPC_Pct": mean_gain,
        "Boot_95CI_lo": ci_lo,
        "Boot_95CI_hi": ci_hi,
        "Cohen_dz": dz,
        "Paired_t_p": t_p,
        "Wilcoxon_exact_p": w_p,
        "Improved": f"{improved}/{n}",
    }


def apply_holm(rows: List[Dict[str, Any]], p_col: str = "Wilcoxon_exact_p", out_col: str = "Holm_p") -> None:
    by_group: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_group[r["Scope"]].append(r)
    for grp_rows in by_group.values():
        valid = [r for r in grp_rows if r.get(p_col) is not None and not math.isnan(float(r[p_col]))]
        valid.sort(key=lambda r: float(r[p_col]))
        m = len(valid)
        running_max = 0.0
        for idx, r in enumerate(valid):
            adj = min(1.0, float(r[p_col]) * (m - idx))
            running_max = max(running_max, adj)
            r[out_col] = running_max


def make_plots(out_dir: str, agg_rows: List[Dict[str, Any]], warm: str, gb: str) -> List[str]:
    if not HAS_MPL or not agg_rows:
        return []
    saved: List[str] = []
    plt.rcParams.update({
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.labelsize": 9,
        "legend.fontsize": 8,
        "figure.dpi": 150,
    })

    def _get(suite: str, mult: str, metric: str) -> Tuple[float, float, int]:
        for r in agg_rows:
            if r["Suite"] == suite and r["Target"] == mult:
                return (
                    safe_float(r.get(f"{metric}_mean"), 0.0),
                    safe_float(r.get(f"{metric}_std"), 0.0),
                    int(r.get(f"{metric}_n", 0) or 0),
                )
        return float("nan"), 0.0, 0

    x_labels_short = [f"{m}x\n({'6M' if m in ('2.15', '3.0') else '2M'})" for m in MULTS]

    # Fig 8: Job & Channel QoS%
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.6), sharey=True)
    x = list(range(len(MULTS)))
    w = 0.25
    for ax, suite, title in zip(axes, SUITES, ["SPEC CPU2006", "SPEC CPU2026"]):
        for idx, (pref, label, color) in enumerate([
            ("atblc_Jobs_Meeting_QoS_Pct", "AT-BLC (ch) Job", "#9e9e9e"),
            ("eblc_Jobs_Meeting_QoS_Pct", "E-BLC Job", "#1f77b4"),
            ("eblc_Ch_Jobs_Meeting_QoS_Pct", "E-BLC Channel", "#2ca02c"),
        ]):
            ys, es, ns = [], [], []
            for m in MULTS:
                mv, sv, nv = _get(suite, m, pref)
                ys.append(0.0 if math.isnan(mv) else mv)
                es.append(sv if nv >= 2 else 0.0)
                ns.append(nv)
            lbl = label if suite == "spec2006" else None
            bars = ax.bar([xi + (idx - 1) * w for xi in x], ys, width=w, yerr=es, capsize=2, label=lbl, color=color, edgecolor="black", linewidth=0.4)
            for bar, yv, nv in zip(bars, ys, ns):
                if nv > 0 and yv == 0.0:
                    ax.text(bar.get_x() + bar.get_width() / 2.0, 2.0, "0%", ha="center", va="bottom", fontsize=6.5, color="#444444")
        ax.axhline(100.0, color="#333333", linestyle="--", linewidth=0.7)
        ax.set_xticks(x)
        ax.set_xticklabels(x_labels_short)
        ax.set_ylim(0, 112)
        ax.set_title(title)
        ax.set_xlabel("PIM Target Multiplier")
        ax.grid(axis="y", alpha=0.25)
    axes[0].set_ylabel("Fixed-Schedule QoS (%)")
    h8, l8 = axes[0].get_legend_handles_labels()
    fig.legend(h8, l8, loc="upper center", bbox_to_anchor=(0.5, 0.91), ncol=3, frameon=True, fontsize=8)
    fig.suptitle(f"E-BLC vs AT-BLC Fixed-Schedule QoS (warm={warm}, {gb}, P<=256)", fontsize=10.5)
    fig.tight_layout(rect=[0, 0, 1, 0.84])
    for ext in ("pdf", "png"):
        p = os.path.join(out_dir, f"fig8_qos_compliance.{ext}")
        fig.savefig(p, bbox_inches="tight")
        saved.append(p)
    plt.close(fig)

    # Fig 9: Host Slowdown & Worst-Core Slowdown
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.7))
    w = 0.2
    for ax, suite, title in zip(axes, SUITES, ["SPEC CPU2006", "SPEC CPU2026"]):
        for idx, (pref, label, color) in enumerate([
            ("atblc_Host_Slowdown_Pct", "AT-BLC Host SD", "#9e9e9e"),
            ("eblc_Host_Slowdown_Pct", "E-BLC Host SD", "#1f77b4"),
            ("atblc_Worst_Core_Slowdown_Pct", "AT-BLC WstCore", "#d62728"),
            ("eblc_Worst_Core_Slowdown_Pct", "E-BLC WstCore", "#ff9896"),
        ]):
            ys, es = [], []
            for m in MULTS:
                mv, sv, nv = _get(suite, m, pref)
                ys.append(0.0 if math.isnan(mv) else mv)
                es.append(sv if nv >= 2 else 0.0)
            lbl = label if suite == "spec2006" else None
            ax.bar([xi + (idx - 1.5) * w for xi in x], ys, width=w, yerr=es, capsize=2, label=lbl, color=color, edgecolor="black", linewidth=0.4)
        ax.set_xticks(x)
        ax.set_xticklabels(x_labels_short)
        ax.set_title(title)
        ax.set_xlabel("PIM Target Multiplier")
        ax.grid(axis="y", alpha=0.25)
    axes[0].set_ylabel("Slowdown (%) — lower is better")
    h9, l9 = axes[0].get_legend_handles_labels()
    fig.legend(h9, l9, loc="upper center", bbox_to_anchor=(0.5, 0.91), ncol=4, frameon=True, fontsize=8)
    fig.suptitle(f"Host & Worst-Core Slowdown Across Seeds (warm={warm}, {gb}, P<=256)", fontsize=10.5)
    fig.tight_layout(rect=[0, 0, 1, 0.84])
    for ext in ("pdf", "png"):
        p = os.path.join(out_dir, f"fig9_host_slowdown_and_worstcore.{ext}")
        fig.savefig(p, bbox_inches="tight")
        saved.append(p)
    plt.close(fig)

    # Fig 11: Mode PREA count & 7-category stalls for E-BLC vs AT-BLC
    stall_colors = {
        "Stall_Refresh": "#8c564b",
        "Stall_PREA_RPab": "#d62728",
        "Stall_tRAS_Drain": "#ff7f0e",
        "Stall_QoS_BLP_Gated": "#9467bd",
        "Stall_Turn_Drain": "#bcbd22",
        "Stall_Bank_Timing": "#1f77b4",
        "Stall_Idle": "#c7c7c7",
    }
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.85))
    w = 0.34
    for ax, suite, title in zip(axes, SUITES, ["SPEC CPU2006", "SPEC CPU2026"]):
        for pol_idx, (pol_pref, pol_lbl) in enumerate([("atblc", "AT"), ("eblc", "EB")]):
            xs = [xi + (pol_idx - 0.5) * w for xi in x]
            bottoms = [0.0] * len(MULTS)
            for sc in STALL_COLS:
                vals = []
                for m in MULTS:
                    mv, _, _ = _get(suite, m, f"{pol_pref}_{sc}")
                    vals.append(0.0 if math.isnan(mv) else mv / 1e6)
                lbl = sc.replace("Stall_", "") if (suite == "spec2006" and pol_idx == 1) else None
                ax.bar(xs, vals, width=w * 0.92, bottom=bottoms, color=stall_colors[sc], edgecolor="white", linewidth=0.2, label=lbl)
                bottoms = [b + v for b, v in zip(bottoms, vals)]
        ax.set_xticks(x)
        ax.set_xticklabels([f"{m}x ({'6M' if m in ('2.15', '3.0') else '2M'})\nAT | EB" for m in MULTS], fontsize=8)
        ax.set_title(title)
        ax.set_xlabel("PIM Target Multiplier")
        ax.grid(axis="y", alpha=0.25)
    axes[0].set_ylabel("Summed DRAM Stall Cycles (Millions, 4 ch)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.91), ncol=4, frameon=True, fontsize=7.5)
    fig.suptitle(f"7-Category DRAM Stall Breakdown: AT-BLC vs E-BLC (warm={warm}, {gb})", fontsize=10.5)
    fig.tight_layout(rect=[0, 0, 1, 0.84])
    for ext in ("pdf", "png"):
        p = os.path.join(out_dir, f"fig11_prea_and_stalls.{ext}")
        fig.savefig(p, bbox_inches="tight")
        saved.append(p)
    plt.close(fig)

    return saved


def main() -> int:
    ap = argparse.ArgumentParser(description="Aggregate seed{0,1,2} ComPASS E-BLC results, audit manifests, run Wilcoxon tests, and generate plots.")
    ap.add_argument("--results-dir", default=None, help="Path to ramulator/results (auto-detected from script location)")
    ap.add_argument("--out-dir", default=None, help="Output folder (default: <results-dir>/aggregated_3seed)")
    ap.add_argument("--warm", choices=["off", "on"], default="off", help="Headline warm_start setting (default: off)")
    ap.add_argument("--gb", choices=["gb00", "gb02", "gb04"], default="gb00", help="Headline guard-band (default: gb00)")
    ap.add_argument("--nolend", action="store_true", help="Aggregate warm_off_gb02_nolend (3-mechanism E-BLC without lending)")
    ap.add_argument("--allow-seed0-fallback", action="store_true", help="Allow exploratory fallback to seed0 P<=128 decoupled_lending if seed0 p256 folder is missing (clearly flagged)")
    ap.add_argument("--audit-only", action="store_true", help="Only run manifest audit and coverage matrix")
    ap.add_argument("--no-plots", action="store_true", help="Skip generating PDF/PNG plots")
    args = ap.parse_args()

    script_dir = os.path.dirname(os.path.abspath(__file__))
    results_dir = os.path.abspath(args.results_dir or os.path.join(script_dir, "results"))
    out_dir = os.path.abspath(args.out_dir or os.path.join(results_dir, "aggregated_3seed"))
    os.makedirs(out_dir, exist_ok=True)

    audit_records: List[Dict[str, Any]] = []
    coverage_lines: List[str] = [
        f"# 3-Seed Coverage Matrix (`warm={args.warm}`, `gb={args.gb}`, `P<=256`)",
        "",
        "| Suite | Target | Seed 0 (Base / Rank / E-BLC) | Seed 1 (Base / Rank / E-BLC) | Seed 2 (Base / Rank / E-BLC) |",
        "|---|---:|:---:|:---:|:---:|",
    ]

    # Data store: (suite, mult) -> list of per-seed dicts
    collected: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)

    for suite in SUITES:
        for mult in MULTS:
            cells_md: List[str] = []
            for seed in SEEDS:
                base_dir = os.path.join(results_dir, f"seed{seed}", suite, f"target{mult}")
                rank_dir, rank_fb = locate_atblc_rank(results_dir, seed, suite, mult, args.allow_seed0_fallback)
                eblc_dir, eblc_fb = locate_eblc_run(results_dir, seed, suite, mult, args.warm, args.gb, args.allow_seed0_fallback, args.nolend)

                b_rec = audit_folder(base_dir, f"baseline_s{seed}", seed, suite, mult, "atblc")
                audit_records.append(b_rec)

                if rank_dir is not None:
                    r_rec = audit_folder(rank_dir, f"atblc_rank_s{seed}" + ("_fb" if rank_fb else ""), seed, suite, mult, "atblc")
                else:
                    r_rec = audit_folder(os.path.join(results_dir, f"seed{seed}", "eblc", suite, f"target{mult}", "rerun_atblc_scope_rank"), f"atblc_rank_s{seed}", seed, suite, mult, "atblc")
                audit_records.append(r_rec)

                if eblc_dir is not None:
                    e_rec = audit_folder(
                        eblc_dir,
                        f"eblc_s{seed}" + ("_fb_p128" if eblc_fb else ""),
                        seed, suite, mult, "eblc",
                        require_eblc_p256=not eblc_fb,
                        expected_warm=args.warm,
                    )
                else:
                    e_rec = audit_folder(
                        os.path.join(results_dir, f"seed{seed}", "eblc", suite, f"target{mult}", "warm_on" if args.warm == "on" else "warm_off", eblc_variant_slug(args.warm, args.gb)),
                        f"eblc_s{seed}", seed, suite, mult, "eblc",
                        require_eblc_p256=True, expected_warm=args.warm,
                    )
                audit_records.append(e_rec)

                b_sym = "✅" if b_rec["Pass"] else ("⚠️" if b_rec["Exists"] else "❌")
                r_sym = ("🟡" if rank_fb else "✅") if r_rec["Pass"] else ("⚠️" if r_rec["Exists"] else "❌")
                e_sym = ("🟡" if eblc_fb else "✅") if e_rec["Pass"] else ("⚠️" if e_rec["Exists"] else "❌")
                cells_md.append(f"{b_sym} / {r_sym} / {e_sym}")

                if eblc_dir is not None and b_rec["Pass"] and (e_rec["Pass"] or eblc_fb):
                    b_csv = os.path.join(base_dir, "_csvs", "compass_evaluation_metrics.csv")
                    e_csv = os.path.join(eblc_dir, "_csvs", "compass_evaluation_metrics.csv")
                    at_row = row_by_key(b_csv, "atblc")
                    eb_row = row_by_key(e_csv, "eblc")
                    rk_row = row_by_key(os.path.join(rank_dir, "_csvs", "compass_evaluation_metrics.csv"), "atblc") if rank_dir else None
                    if at_row and eb_row:
                        collected[(suite, mult)].append({
                            "seed": seed,
                            "fallback": eblc_fb,
                            "base_dir": base_dir,
                            "rank_dir": rank_dir,
                            "eblc_dir": eblc_dir,
                            "atblc": at_row,
                            "atblc_rank": rk_row,
                            "eblc": eb_row,
                        })

            coverage_lines.append(f"| `{suite}` | `{mult}x` | {cells_md[0]} | {cells_md[1]} | {cells_md[2]} |")

    coverage_lines.extend([
        "",
        "Legend: ✅ complete & passed audit | ⚠️ exists with audit warning/mismatch | 🟡 exploratory `seed0` fallback (`P<=128`) | ❌ missing",
        "",
        "## Checklist #2: 6M `AT-BLC P=128` / `P=256` Ceiling Baselines (`seed0`)",
        "",
    ])
    c2_checks = [
        ("spec2006", "2.15", "atblc_p128"),
        ("spec2006", "2.15", "atblc_p256"),
        ("spec2006", "3.0", "atblc_p128"),
        ("spec2006", "3.0", "atblc_p256"),
        ("spec2026", "2.15", "atblc_p128"),
        ("spec2026", "2.15", "atblc_p256"),
        ("spec2026", "3.0", "atblc_p128"),
        ("spec2026", "3.0", "atblc_p256"),
    ]
    for suite, mult, slug in c2_checks:
        p = os.path.join(results_dir, "seed0", "eblc", suite, f"target{mult}", f"rerun_atblc_n64_p{slug.split('p')[1]}")
        p_alt = os.path.join(results_dir, "seed0", "eblc", "ceiling_6m_baselines", suite, f"target{mult}", slug)
        chosen = p if os.path.isdir(p) else (p_alt if os.path.isdir(p_alt) else p)
        rec = audit_folder(chosen, f"checklist2_{suite}_{mult}_{slug}", 0, suite, mult, "atblc", expected_insts_override=6000000)
        audit_records.append(rec)
        sym = "✅" if rec["Pass"] else ("⚠️" if rec["Exists"] else "❌")
        coverage_lines.append(f"- {sym} `{suite}` `{mult}x` `{slug}` (`6M`): {rec['Issues']} (`{os.path.relpath(chosen, results_dir)}`)")

    # Audit intensity_and_clock_sensitivity P-cap flag
    sens_root = os.path.join(results_dir, "seed0", "eblc", "intensity_and_clock_sensitivity")
    if os.path.isdir(sens_root):
        coverage_lines.extend(["", "## Sensitivity Audit (`intensity_and_clock_sensitivity`, `seed0`)", ""])
        for name in sorted(os.listdir(sens_root)):
            sub = os.path.join(sens_root, name)
            if not os.path.isdir(sub):
                continue
            m = load_json(os.path.join(sub, "run_manifest.json")) or {}
            sig = m.get("signature") or {}
            eblc_sig = sig.get("eblc") or {}
            insts = sig.get("expected_limit_insts")
            pmult = eblc_sig.get("eblc_qos_max_p_mult", "N/A") if eblc_sig else "N/A"
            note = "P<=128 (differs from P<=256 headline!)" if pmult == 2 else ("P<=256" if pmult == 4 else "control")
            coverage_lines.append(f"- `{name}`: `status={m.get('status')}`, `insts={insts}`, `max_p_mult={pmult}` ({note})")

    # Write manifest_audit.csv
    audit_csv_path = os.path.join(out_dir, "manifest_audit.csv")
    if audit_records:
        with open(audit_csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(audit_records[0].keys()))
            writer.writeheader()
            writer.writerows(audit_records)

    with open(os.path.join(out_dir, "coverage_matrix.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(coverage_lines) + "\n")

    passed = sum(1 for r in audit_records if r["Pass"])
    warned = sum(1 for r in audit_records if r["Exists"] and not r["Pass"])
    missing = sum(1 for r in audit_records if not r["Exists"])
    audit_md = [
        "# Manifest Integrity Audit Report",
        "",
        f"- **Checked folders:** `{len(audit_records)}` (`{passed}` PASS | `{warned}` WARN/MISMATCH | `{missing}` MISSING)",
        f"- **Headline filter:** `warm={args.warm}`, `gb={args.gb}`, `eblc_qos_max_p_mult=4` (`P<=256`), `allow_seed0_fallback={args.allow_seed0_fallback}`",
        "",
        "## Warnings / Mismatches (Existing Folders Only)",
        "",
    ]
    warn_rows = [r for r in audit_records if r["Exists"] and not r["Pass"]]
    if not warn_rows:
        audit_md.append("_None — every existing folder passed all manifest and safety checks._")
    else:
        for r in warn_rows:
            audit_md.append(f"- `{r['Label']}` (`{r['Suite']}` `{r['Target']}x` seed `{r['Seed']}`): **{r['Issues']}**")
    with open(os.path.join(out_dir, "manifest_audit_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(audit_md) + "\n")

    print(f"[AUDIT] Checked {len(audit_records)} folders: {passed} PASS, {warned} WARN, {missing} MISSING -> {out_dir}")
    if args.audit_only:
        return 0

    # Aggregate metrics
    agg_rows: List[Dict[str, Any]] = []
    md_lines = [
        f"# 3-Seed Aggregated Headline Summary (`warm={args.warm}`, `{gb_label}`)" if (gb_label := args.gb) else "",
        "",
        "| Suite | Target | Seeds (`n`) | AT-BLC IPC | E-BLC IPC | ΔIPC% | ΔSD (pp) | WstCore (AT → EB) | Job QoS% (AT → EB) | Ch QoS% (EB) | Mode PREA Cut |",
        "|---|---:|:---:|---:|---:|---:|---:|:---:|:---:|:---:|---:|",
    ]
    tex_lines = [
        f"% Auto-generated by ramulator/aggregate_3seed.py (warm={args.warm}, gb={args.gb}, fallback={args.allow_seed0_fallback})",
        r"\begin{table*}[t]",
        r"\centering",
        rf"\caption{{Cross-Seed Headline Evaluation (\texttt{{warm={args.warm}}}, \texttt{{{args.gb}}}, $P \le 256$; $2\text{{M}}$ on $1.25\times$--$1.75\times$, $6\text{{M}}$ on $2.15\times$--$3.00\times$).}}",
        r"\label{tab:headline_3seed}",
        r"\scriptsize",
        r"\setlength{\tabcolsep}{3.5pt}",
        r"\resizebox{\textwidth}{!}{%",
        r"\begin{tabular}{@{}llcccccccc@{}}",
        r"\toprule",
        r"\textbf{Suite} & \textbf{Target} & \textbf{$n$} & \textbf{AT-BLC IPC} & \textbf{E-BLC IPC} & \textbf{$\Delta$IPC\%} & \textbf{$\Delta$SD (pp)} & \textbf{WstCore (AT$\to$EB)} & \textbf{Job QoS\% (AT$\to$EB)} & \textbf{PREA Cut} \\",
        r"\midrule",
    ]

    wilcoxon_rows: List[Dict[str, Any]] = []

    for suite in SUITES:
        for mult in MULTS:
            entries = collected.get((suite, mult), [])
            if not entries:
                continue
            seeds_used = [e["seed"] for e in entries]
            has_fb = any(e["fallback"] for e in entries)
            rec: Dict[str, Any] = {
                "Suite": suite,
                "Target": mult,
                "Seeds": ",".join(str(s) for s in seeds_used),
                "N_Seeds": len(entries),
                "Used_Fallback_P128": has_fb,
            }
            for pref, row_key in [("atblc", "atblc"), ("atblc_rank", "atblc_rank"), ("eblc", "eblc")]:
                for m in AGG_METRICS:
                    vals = [safe_float(e[row_key].get(m)) for e in entries if e[row_key] is not None]
                    mv, sv, nv = mean_std(vals)
                    rec[f"{pref}_{m}_mean"] = f"{mv:.4f}" if not math.isnan(mv) else ""
                    rec[f"{pref}_{m}_std"] = f"{sv:.4f}" if not math.isnan(sv) else ""
                    rec[f"{pref}_{m}_n"] = nv

            # Paired deltas per seed
            d_ipc_pct, d_sd_pp, d_prea_pct = [], [], []
            for e in entries:
                ai = safe_float(e["atblc"].get("Host_IPC"))
                ei = safe_float(e["eblc"].get("Host_IPC"))
                asd = safe_float(e["atblc"].get("Host_Slowdown_Pct"))
                esd = safe_float(e["eblc"].get("Host_Slowdown_Pct"))
                ap = safe_float(e["atblc"].get("PREA_Commands"))
                ep = safe_float(e["eblc"].get("PREA_Commands"))
                if ai > 0 and not math.isnan(ei):
                    d_ipc_pct.append((ei - ai) / ai * 100.0)
                if not math.isnan(asd) and not math.isnan(esd):
                    d_sd_pp.append(esd - asd)
                if ap > 0 and not math.isnan(ep):
                    d_prea_pct.append((ep - ap) / ap * 100.0)
            di_m, di_s, di_n = mean_std(d_ipc_pct)
            ds_m, ds_s, ds_n = mean_std(d_sd_pp)
            dp_m, dp_s, dp_n = mean_std(d_prea_pct)
            rec["Delta_IPC_Pct_mean"] = f"{di_m:.2f}" if di_n else ""
            rec["Delta_IPC_Pct_std"] = f"{di_s:.2f}" if di_n else ""
            rec["Delta_SD_pp_mean"] = f"{ds_m:.2f}" if ds_n else ""
            rec["Delta_SD_pp_std"] = f"{ds_s:.2f}" if ds_n else ""
            rec["Mode_PREA_Cut_Pct_mean"] = f"{dp_m:.1f}" if dp_n else ""
            rec["Mode_PREA_Cut_Pct_std"] = f"{dp_s:.1f}" if dp_n else ""
            agg_rows.append(rec)

            at_ipc = fmt_ms(safe_float(rec["atblc_Host_IPC_mean"]), safe_float(rec["atblc_Host_IPC_std"]), int(rec["atblc_Host_IPC_n"]), 4)
            eb_ipc = fmt_ms(safe_float(rec["eblc_Host_IPC_mean"]), safe_float(rec["eblc_Host_IPC_std"]), int(rec["eblc_Host_IPC_n"]), 4)
            at_wc = fmt_ms(safe_float(rec["atblc_Worst_Core_Slowdown_Pct_mean"]), safe_float(rec["atblc_Worst_Core_Slowdown_Pct_std"]), int(rec["atblc_Worst_Core_Slowdown_Pct_n"]), 2, "%")
            eb_wc = fmt_ms(safe_float(rec["eblc_Worst_Core_Slowdown_Pct_mean"]), safe_float(rec["eblc_Worst_Core_Slowdown_Pct_std"]), int(rec["eblc_Worst_Core_Slowdown_Pct_n"]), 2, "%")
            at_q = fmt_ms(safe_float(rec["atblc_Jobs_Meeting_QoS_Pct_mean"]), safe_float(rec["atblc_Jobs_Meeting_QoS_Pct_std"]), int(rec["atblc_Jobs_Meeting_QoS_Pct_n"]), 1, "%")
            eb_q = fmt_ms(safe_float(rec["eblc_Jobs_Meeting_QoS_Pct_mean"]), safe_float(rec["eblc_Jobs_Meeting_QoS_Pct_std"]), int(rec["eblc_Jobs_Meeting_QoS_Pct_n"]), 1, "%")
            eb_cq = fmt_ms(safe_float(rec["eblc_Ch_Jobs_Meeting_QoS_Pct_mean"]), safe_float(rec["eblc_Ch_Jobs_Meeting_QoS_Pct_std"]), int(rec["eblc_Ch_Jobs_Meeting_QoS_Pct_n"]), 1, "%")
            fb_mark = "*" if has_fb else ""
            md_lines.append(
                f"| `{suite}` | `{mult}x`{fb_mark} | `{rec['Seeds']}` ({len(entries)}) | {at_ipc} | {eb_ipc} | "
                f"{fmt_ms(di_m, di_s, di_n, 2, '%')} | {fmt_ms(ds_m, ds_s, ds_n, 2, ' pp')} | "
                f"{at_wc} → {eb_wc} | {at_q} → {eb_q} | {eb_cq} | {fmt_ms(dp_m, dp_s, dp_n, 1, '%')} |"
            )
            tex_lines.append(
                f"{suite.upper()} & {mult}$\\times${fb_mark} & {len(entries)} & "
                f"{fmt_ms_tex(safe_float(rec['atblc_Host_IPC_mean']), safe_float(rec['atblc_Host_IPC_std']), int(rec['atblc_Host_IPC_n']), 4)} & "
                f"{fmt_ms_tex(safe_float(rec['eblc_Host_IPC_mean']), safe_float(rec['eblc_Host_IPC_std']), int(rec['eblc_Host_IPC_n']), 4)} & "
                f"{fmt_ms_tex(di_m, di_s, di_n, 2, '\\%')} & "
                f"{fmt_ms_tex(ds_m, ds_s, ds_n, 2)} & "
                f"{fmt_ms_tex(safe_float(rec['atblc_Worst_Core_Slowdown_Pct_mean']), safe_float(rec['atblc_Worst_Core_Slowdown_Pct_std']), int(rec['atblc_Worst_Core_Slowdown_Pct_n']), 1, '\\%')} $\\to$ "
                f"{fmt_ms_tex(safe_float(rec['eblc_Worst_Core_Slowdown_Pct_mean']), safe_float(rec['eblc_Worst_Core_Slowdown_Pct_std']), int(rec['eblc_Worst_Core_Slowdown_Pct_n']), 1, '\\%')} & "
                f"{fmt_ms_tex(safe_float(rec['atblc_Jobs_Meeting_QoS_Pct_mean']), safe_float(rec['atblc_Jobs_Meeting_QoS_Pct_std']), int(rec['atblc_Jobs_Meeting_QoS_Pct_n']), 1, '\\%')} $\\to$ "
                f"{fmt_ms_tex(safe_float(rec['eblc_Jobs_Meeting_QoS_Pct_mean']), safe_float(rec['eblc_Jobs_Meeting_QoS_Pct_std']), int(rec['eblc_Jobs_Meeting_QoS_Pct_n']), 1, '\\%')} & "
                f"{fmt_ms_tex(dp_m, dp_s, dp_n, 1, '\\%')} \\\\"
            )

            # Wilcoxon paired tests: per seed + seed-averaged per unit (no pseudo-replication!)
            for ref_name, folder_field in [("ATBLC_ch", "base_dir"), ("ATBLC_rank", "rank_dir")]:
                per_unit_ref: Dict[str, List[float]] = defaultdict(list)
                per_unit_eb: Dict[str, List[float]] = defaultdict(list)
                ref_seeds_used: List[int] = []
                for e in entries:
                    rf = e[folder_field]
                    if not rf:
                        continue
                    pairs = read_paired_vectors(suite, rf, e["eblc_dir"], ref_key="atblc")
                    if not pairs:
                        continue
                    ref_seeds_used.append(e["seed"])
                    for uid, (r_ipc, e_ipc) in pairs.items():
                        per_unit_ref[uid].append(r_ipc)
                        per_unit_eb[uid].append(e_ipc)
                    st = compute_paired_stats(pairs)
                    if st:
                        wilcoxon_rows.append({
                            "Scope": f"seed{e['seed']}_{ref_name}",
                            "Comparison": f"EBLC_vs_{ref_name}",
                            "Suite": suite,
                            "Target": f"{mult}x",
                            "Seed": str(e["seed"]),
                            **st,
                        })
                if len(per_unit_ref) >= 3:
                    avg_pairs = {
                        uid: (statistics.mean(per_unit_ref[uid]), statistics.mean(per_unit_eb[uid]))
                        for uid in per_unit_ref
                        if len(per_unit_eb[uid]) == len(per_unit_ref[uid])
                    }
                    st_avg = compute_paired_stats(avg_pairs)
                    if st_avg:
                        wilcoxon_rows.append({
                            "Scope": f"seed_avg_{ref_name}",
                            "Comparison": f"EBLC_vs_{ref_name}",
                            "Suite": suite,
                            "Target": f"{mult}x",
                            "Seed": f"mean({','.join(str(s) for s in ref_seeds_used)})",
                            **st_avg,
                        })

    tex_lines.extend([r"\bottomrule", r"\end{tabular}%", r"}", r"\end{table*}"])

    if agg_rows:
        with open(os.path.join(out_dir, "headline_3seed_summary.csv"), "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(agg_rows[0].keys()))
            writer.writeheader()
            writer.writerows(agg_rows)
    with open(os.path.join(out_dir, "headline_3seed_summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")
    with open(os.path.join(out_dir, "headline_3seed_table.tex"), "w", encoding="utf-8") as f:
        f.write("\n".join(tex_lines) + "\n")

    if wilcoxon_rows:
        apply_holm(wilcoxon_rows)
        fields = [
            "Scope", "Comparison", "Suite", "Target", "Seed", "N",
            "Mean_Paired_IPC_Pct", "Boot_95CI_lo", "Boot_95CI_hi", "Cohen_dz",
            "Paired_t_p", "Wilcoxon_exact_p", "Holm_p", "Improved",
        ]
        with open(os.path.join(out_dir, "wilcoxon_3seed_tests.csv"), "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            for r in wilcoxon_rows:
                out_r = dict(r)
                for k in ("Mean_Paired_IPC_Pct", "Boot_95CI_lo", "Boot_95CI_hi", "Cohen_dz"):
                    out_r[k] = f"{float(out_r[k]):.4f}"
                for k in ("Paired_t_p", "Wilcoxon_exact_p", "Holm_p"):
                    v = out_r.get(k)
                    out_r[k] = f"{float(v):.6g}" if (v is not None and not math.isnan(float(v))) else ""
                writer.writerow(out_r)
        print(f"[STATS] Wrote {len(wilcoxon_rows)} paired Wilcoxon test row(s) (Holm-adjusted).")
    elif not HAS_SCIPY:
        print("[WARN] scipy not installed; skipping Wilcoxon tests.")

    saved_plots = [] if args.no_plots else make_plots(out_dir, agg_rows, args.warm, args.gb)
    if saved_plots:
        print(f"[PLOTS] Generated {len(saved_plots)} figure file(s) in {out_dir}")
    print(f"[DONE] Aggregated {len(agg_rows)} (suite, target) regime(s) -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
