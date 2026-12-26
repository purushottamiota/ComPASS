#!/usr/bin/env python3
"""
R2 & R4 Sensitivity Analysis for ComPASS Ramulator Evaluation:
  1. R2 (P-Quota Turn Sweep): P in [64, 128, 256, 512] at N=64 across ST-BLC, AT-BLC
     (tests whether higher PIM macro turn quotas change PREA count and FR-FCFS comparisons).
  2. R4 (QoS Target Sensitivity): Target Multiplier in [1.5x, 2.15x, 3.0x] of PIM-Only completion
     across ST-BLC, AT-BLC (with N=64, P=64).

Outputs:
  - results/p_turn_sensitivity.csv (or results/spec2026/p_turn_sensitivity.csv)
  - results/qos_target_sensitivity.csv (or results/spec2026/qos_target_sensitivity.csv)
"""

import argparse
import csv
import glob
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed

from evaluate_policies import (
    _interp_checkpoint_val,
    analyze_run,
    create_config,
    parse_stats,
    read_cfg_clock,
    read_cfg_value,
)


def resolve_traces(base_dir, suite):
    if suite == "spec2026":
        trace_dir = os.path.join(base_dir, "cputraces", "spec2026_traces")
        traces = sorted(glob.glob(os.path.join(trace_dir, "*.trace")))[:16]
    else:
        trace_dir = os.path.join(base_dir, "cputraces", "16core_traces")
        names = [
            "mcf", "lbm", "milc", "leslie3d", "soplex", "gemsfdtd",
            "libquantum", "omnetpp", "bzip2", "zeusmp", "gromacs",
            "cactusadm", "hmmer", "sjeng", "h264ref", "xalancbmk",
        ]
        traces = [os.path.join(trace_dir, f"core{i}_{n}.trace") for i, n in enumerate(names)]
    if len(traces) != 16:
        raise RuntimeError(f"Expected 16 traces in {trace_dir}, found {len(traces)}")
    return traces


def run_point(task):
    (
        kind,
        sweep_val,
        pol,
        n_val,
        p_val,
        pim_work,
        target_time,
        pim_only_completion,
        base_cfg,
        exec_bin,
        traces,
        stage_dir,
        base_metrics,
        base_clk,
    ) = task
    tag = f"{kind}_{sweep_val}_{pol}_N{n_val}_P{p_val}"
    cfg_path = os.path.join(stage_dir, f"{tag}.cfg")
    stats_path = os.path.join(stage_dir, f"{tag}.stats")
    create_config(
        base_cfg,
        cfg_path,
        pim=True,
        policy=pol,
        pim_work=pim_work,
        target_time=target_time,
        blc_lambda=0.01,
        n_limit=n_val,
        p_limit=p_val,
        blc_step=8,
    )
    cmd = [exec_bin, cfg_path, "--mode=cpu", "--stats", stats_path] + traces
    ret = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=stage_dir)
    if ret.returncode != 0 or not os.path.exists(stats_path):
        return (kind, sweep_val, pol, None, ret.stdout)

    m = analyze_run(
        parse_stats(stats_path),
        target_time=target_time,
        num_cores=len(traces),
        num_channels=base_clk["channels"],
        tck_ns=base_clk["tck_ns"],
        pim_only_completion=pim_only_completion,
    )
    base_ipc = base_metrics["agg_ipc"]
    slowdown = (1.0 - (m["agg_ipc"] / base_ipc)) * 100.0 if base_ipc > 0 else 0.0
    win_dcyc = m["pim_win_dram_cycles"]
    b_inst = _interp_checkpoint_val(base_metrics["win_chk_insts"], win_dcyc)
    b_ccyc = _interp_checkpoint_val(base_metrics["win_chk_cpu_cycles"], win_dcyc)
    base_win_ipc = (b_inst / b_ccyc) if (b_inst is not None and b_ccyc is not None and b_ccyc > 0) else 0.0
    win_slow = (1.0 - (m["win_host_ipc"] / base_win_ipc)) * 100.0 if (base_win_ipc > 0 and m["win_host_ipc"] > 0) else 0.0
    b_iso_inst = _interp_checkpoint_val(base_metrics["win_chk_insts"], m["iso_tgt_dram_cycles"] or target_time)
    b_iso_ccyc = _interp_checkpoint_val(base_metrics["win_chk_cpu_cycles"], m["iso_tgt_dram_cycles"] or target_time)
    base_iso_ipc = (
        base_metrics["iso_tgt_ipc"]
        if abs(target_time - base_metrics["pim_target_time"]) <= 1
        else ((b_iso_inst / b_iso_ccyc) if (b_iso_inst and b_iso_ccyc and b_iso_ccyc > 0) else 0.0)
    )
    iso_slow = (
        (1.0 - (m["iso_tgt_ipc"] / base_iso_ipc)) * 100.0
        if (base_iso_ipc > 0 and m["iso_tgt_ipc"] > 0)
        else 0.0
    )

    row = {
        "Suite_Param": sweep_val,
        "Policy": pol,
        "N": n_val,
        "P": p_val,
        "Target_Ticks": target_time,
        "Host_IPC": f"{m['agg_ipc']:.4f}",
        "Host_Slowdown_Pct": f"{slowdown:.2f}",
        "Win_Host_IPC": f"{m['win_host_ipc']:.4f}",
        "Win_Slowdown_Pct": f"{win_slow:.2f}",
        "IsoTgt_Host_IPC": f"{m['iso_tgt_ipc']:.4f}",
        "IsoTgt_Slowdown_Pct": f"{iso_slow:.2f}",
        "PREA_Commands": m["total_preas"],
        "Refresh_PREAs": m["total_refresh_preas"],
        "PIM_Completion": m["pim_completion"],
        "Completion_Over_Target": f"{m['completion_over_target']:.4f}",
        "Deadline_Miss": m["deadline_miss"],
        "PIM_Slowdown": f"{m['pim_slowdown']:.4f}" if m["pim_slowdown"] is not None else "N/A",
        "Active_PIM_BW_GBps": f"{m['active_pim_bw_gbps']:.3f}",
        "Win_Host_BW_GBps": f"{m['win_host_bw_gbps']:.3f}",
    }
    return (kind, sweep_val, pol, row, "")


def main():
    parser = argparse.ArgumentParser(description="Run R2 (P-sweep) and R4 (QoS target multiplier sensitivity)")
    parser.add_argument("--suite", choices=["spec2006", "spec2026"], default="spec2006")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    base_dir = os.path.dirname(os.path.abspath(__file__))
    results_dir = os.path.join(base_dir, "results", "seed0", "spec2026") if args.suite == "spec2026" else os.path.join(base_dir, "results", "seed0")
    os.makedirs(results_dir, exist_ok=True)
    base_cfg = os.path.join(base_dir, "configs", "LPDDR5-PIM.cfg")
    base_clk = read_cfg_clock(base_cfg)
    pim_work = int(read_cfg_value(base_cfg, "pim_work", 65536))
    traces = resolve_traces(base_dir, args.suite)

    base_stats_name = "exp_baseline_mix0.stats" if args.suite == "spec2026" else "exp_baseline.stats"
    base_stats_path = os.path.join(results_dir, "_stats", base_stats_name)
    if not os.path.exists(base_stats_path):
        base_stats_path = os.path.join(results_dir, base_stats_name)
    if not os.path.exists(base_stats_path):
        print(f"Error: Missing baseline stats at {base_stats_path}. Run evaluate_policies.py first.", file=sys.stderr)
        sys.exit(1)

    pim_only_stats_path = os.path.join(results_dir, "_stats", "exp_pim_only.stats")
    if not os.path.exists(pim_only_stats_path):
        pim_only_stats_path = os.path.join(results_dir, "exp_pim_only.stats")
    if not os.path.exists(pim_only_stats_path):
        print(f"Error: Missing pim_only stats at {pim_only_stats_path}. Run evaluate_policies.py first.", file=sys.stderr)
        sys.exit(1)

    pim_only_m = analyze_run(parse_stats(pim_only_stats_path), target_time=1150000, num_cores=1, num_channels=base_clk["channels"], tck_ns=base_clk["tck_ns"], pim_work=pim_work)
    pim_only_comp = pim_only_m["pim_completion"]
    default_target = int(round(2.15 * pim_only_comp))
    base_metrics = analyze_run(parse_stats(base_stats_path), target_time=default_target, num_cores=16, num_channels=base_clk["channels"], tck_ns=base_clk["tck_ns"], pim_work=pim_work)

    stage_dir = tempfile.mkdtemp(prefix="compass_r2r4_")
    try:
        os.makedirs(os.path.join(stage_dir, "results"), exist_ok=True)
        exec_bin = os.path.join(stage_dir, "ramulator_sens_bin")
        shutil.copy2(os.path.join(base_dir, "ramulator"), exec_bin)
        os.chmod(exec_bin, 0o755)

        policies = ["ST_BLC", "AT_BLC"]
        tasks = []
        # R2: P in [64, 128, 256, 512] at N=64 and T = 2.15x
        for p_val in [64, 128, 256, 512]:
            for pol in policies:
                tasks.append(("P_SWEEP", p_val, pol, 64, p_val, pim_work, default_target, pim_only_comp, base_cfg, exec_bin, traces, stage_dir, base_metrics, base_clk))

        # R4: Target multiplier in [1.5, 2.15, 3.0] at N=64, P=64
        for mult in [1.5, 2.15, 3.0]:
            tgt = int(round(mult * pim_only_comp))
            for pol in policies:
                tasks.append(("QOS_MULT", mult, pol, 64, 64, pim_work, tgt, pim_only_comp, base_cfg, exec_bin, traces, stage_dir, base_metrics, base_clk))

        p_rows, qos_rows = [], []
        with ThreadPoolExecutor(max_workers=min(args.workers, os.cpu_count() or 4)) as pool:
            futs = [pool.submit(run_point, t) for t in tasks]
            for fut in as_completed(futs):
                kind, sval, pol, row, err = fut.result()
                if row is None:
                    print(f"[FAIL] {kind} {sval} {pol}\n{err}", file=sys.stderr)
                    sys.exit(1)
                print(f"[{kind:8s}] val={str(sval):<5s} {pol:<6s} | Slow={row['Host_Slowdown_Pct']}% WinSlow={row['Win_Slowdown_Pct']}% PREA={row['PREA_Commands']:<5} PIMComp={row['PIM_Completion']} Comp/T={row['Completion_Over_Target']} Miss={row['Deadline_Miss']}")
                if kind == "P_SWEEP":
                    p_rows.append(row)
                else:
                    qos_rows.append(row)
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)

    pol_ord = {p: i for i, p in enumerate(policies)}
    p_rows.sort(key=lambda r: (int(r["P"]), pol_ord[r["Policy"]]))
    qos_rows.sort(key=lambda r: (float(r["Suite_Param"]), pol_ord[r["Policy"]]))

    fields = [
        "Suite_Param", "Policy", "N", "P", "Target_Ticks",
        "Host_IPC", "Host_Slowdown_Pct", "Win_Host_IPC", "Win_Slowdown_Pct",
        "IsoTgt_Host_IPC", "IsoTgt_Slowdown_Pct", "PREA_Commands", "Refresh_PREAs",
        "PIM_Completion", "Completion_Over_Target", "Deadline_Miss", "PIM_Slowdown",
        "Active_PIM_BW_GBps", "Win_Host_BW_GBps",
    ]
    p_csv = os.path.join(results_dir, "p_turn_sensitivity.csv")
    with open(p_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(p_rows)
    print(f"[OUTPUT] Saved R2 P-sweep CSV: {p_csv}")

    q_csv = os.path.join(results_dir, "qos_target_sensitivity.csv")
    with open(q_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(qos_rows)
    print(f"[OUTPUT] Saved R4 QoS sensitivity CSV: {q_csv}")


if __name__ == "__main__":
    main()
