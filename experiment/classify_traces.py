#!/usr/bin/env python3
"""
ComPASS Alone-Run Trace Classifier

Runs each CPU trace alone (1 core, host-only BASELINE, pim=false) in Ramulator
and classifies memory intensity into Low / Medium / High using three metrics:
  1. Alone-run memory bandwidth (GB/s and % of theoretical peak)
  2. Memory-controller queue utilization (% of total readq+writeq capacity)
  3. Last-level cache miss rate (MPKI at 64B cache-line granularity)

Outputs a CSV and Markdown summary table.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import glob
import os
import shutil
import subprocess
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import run_experiment as rexp

DEFAULT_QUEUE_ENTRIES_PER_CH = 128  # Controller.h: readq.max (64) + writeq.max (64)

CSV_FIELDS = [
    "trace_name",
    "suite",
    "intensity_class",
    "intensity_score",
    "bw_tier",
    "queue_tier",
    "mpki_tier",
    "alone_bw_gbps",
    "bw_util_pct",
    "avg_queue_len",
    "queue_util_pct",
    "total_mpki",
    "read_mpki",
    "write_mpki",
    "ipc",
    "dram_active_pct",
    "row_hit_rate_pct",
    "cpu_cycles",
    "dram_cycles",
    "instructions",
    "avg_read_q_len",
    "avg_write_q_len",
    "queue_capacity",
    "peak_bw_gbps",
    "read_reqs_bursts",
    "write_reqs_bursts",
    "addr_overflows",
    "stats_path",
]


def score_metric(value, low_upper, high_lower):
    """Map a scalar metric to tier index (0=Low, 1=Medium, 2=High) and label."""
    if value < low_upper:
        return 0, "Low"
    if value < high_lower:
        return 1, "Medium"
    return 2, "High"


def classify_metrics(bw_gbps, queue_util_pct, total_mpki):
    """Combine BW, queue utilization, and MPKI tiers into Low/Medium/High."""
    bw_idx, bw_tier = score_metric(bw_gbps, low_upper=2.0, high_lower=7.5)
    q_idx, q_tier = score_metric(queue_util_pct, low_upper=0.50, high_lower=2.00)
    m_idx, m_tier = score_metric(total_mpki, low_upper=5.0, high_lower=20.0)
    total_score = bw_idx + q_idx + m_idx
    if total_score <= 1:
        overall = "Low"
    elif total_score <= 4:
        overall = "Medium"
    else:
        overall = "High"
    return {
        "bw_tier": bw_tier,
        "queue_tier": q_tier,
        "mpki_tier": m_tier,
        "intensity_score": total_score,
        "intensity_class": overall,
    }


def run_and_extract_trace(
    trace_path,
    suite_name,
    cfg_path,
    binary_path,
    out_dir,
    num_channels,
    host_line_bursts,
    use_cache,
    reuse_existing=False,
):
    """Run one trace alone in an isolated staging dir and extract classification metrics."""
    trace_name = os.path.basename(trace_path).replace(".trace", "")
    stats_path = os.path.join(out_dir, f"{trace_name}.stats")
    stdout_path = os.path.join(out_dir, f"{trace_name}.log")

    if not (reuse_existing and os.path.exists(stats_path)):
        stage_dir = tempfile.mkdtemp(prefix=f"cls_{trace_name}_")
        try:
            os.makedirs(os.path.join(stage_dir, "results"), exist_ok=True)
            cmd = [
                binary_path,
                cfg_path,
                "--mode=cpu",
                "--stats",
                stats_path,
                os.path.abspath(trace_path),
            ]
            proc = subprocess.run(
                cmd, cwd=stage_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
            )
            with open(stdout_path, "w") as f:
                f.write(proc.stdout)
            if proc.returncode != 0 or not os.path.exists(stats_path):
                raise RuntimeError(
                    f"Ramulator failed for {trace_name} (rc={proc.returncode}); see {stdout_path}"
                )
        finally:
            shutil.rmtree(stage_dir, ignore_errors=True)

    stats = rexp.parse_stats(stats_path)
    insts = int(stats.get("ramulator.cpu_instructions_core_0", 0))
    cpu_cycles = int(stats.get("ramulator.cpu_cycles", 0))
    dram_cycles = int(stats.get("ramulator.dram_cycles", 0))
    ipc = insts / float(cpu_cycles) if cpu_cycles > 0 else 0.0

    total_bytes = 0
    for ch in range(num_channels):
        total_bytes += int(stats.get(f"ramulator.read_transaction_bytes_{ch}", 0))
        total_bytes += int(stats.get(f"ramulator.write_transaction_bytes_{ch}", 0))

    max_bw_bps = float(stats.get("ramulator.maximum_bandwidth", 51200000000))
    peak_bw_gbps = max_bw_bps / 1e9
    # In LPDDR5-6400 (3200 MHz, tCK=0.3125 ns), 1 byte / dram_cycle * 3.2 GHz = GB/s.
    # For general configs, peak_bw_gbps / (channels * channel_width_bytes * 2) scales linearly,
    # and for LPDDR5-6400 (4 ch * 2 B * 2 DDR * 3.2 GHz = 51.2 GB/s), freq_ghz = 3.2.
    freq_ghz = peak_bw_gbps / (num_channels * 4.0) if num_channels > 0 else 3.2
    alone_bw_gbps = (total_bytes / float(dram_cycles)) * freq_ghz if dram_cycles > 0 else 0.0
    bw_util_pct = (alone_bw_gbps / peak_bw_gbps) * 100.0 if peak_bw_gbps > 0 else 0.0

    avg_q_len = float(stats.get("ramulator.in_queue_req_num_avg", 0.0))
    avg_read_q_len = float(stats.get("ramulator.in_queue_read_req_num_avg", 0.0))
    avg_write_q_len = float(stats.get("ramulator.in_queue_write_req_num_avg", 0.0))
    queue_capacity = DEFAULT_QUEUE_ENTRIES_PER_CH * num_channels
    queue_util_pct = (avg_q_len / float(queue_capacity)) * 100.0 if queue_capacity > 0 else 0.0

    active_cycles = int(stats.get("ramulator.ramulator_active_cycles", 0))
    dram_active_pct = (active_cycles / float(dram_cycles)) * 100.0 if dram_cycles > 0 else 0.0

    read_bursts = int(float(stats.get("ramulator.read_requests", 0)))
    write_bursts = int(float(stats.get("ramulator.write_requests", 0)))
    k_insts = insts / 1000.0 if insts > 0 else 1.0
    if use_cache:
        read_misses = float(stats.get("ramulator.L3_cache_read_miss", 0))
        write_misses = float(stats.get("ramulator.L3_cache_write_miss", 0))
        read_mpki = read_misses / k_insts
        write_mpki = write_misses / k_insts
        total_mpki = float(stats.get("ramulator.L3_cache_total_miss", read_misses + write_misses)) / k_insts
    else:
        burst_div = float(max(1, host_line_bursts))
        read_mpki = (read_bursts / burst_div) / k_insts
        write_mpki = (write_bursts / burst_div) / k_insts
        total_mpki = ((read_bursts + write_bursts) / burst_div) / k_insts

    row_hits = sum(int(stats.get(f"ramulator.row_hits_channel_{ch}_core", 0)) for ch in range(num_channels))
    row_misses = sum(int(stats.get(f"ramulator.row_misses_channel_{ch}_core", 0)) for ch in range(num_channels))
    row_conflicts = sum(int(stats.get(f"ramulator.row_conflicts_channel_{ch}_core", 0)) for ch in range(num_channels))
    tot_row_acc = row_hits + row_misses + row_conflicts
    row_hit_rate_pct = (row_hits / float(tot_row_acc)) * 100.0 if tot_row_acc > 0 else 0.0

    cls = classify_metrics(alone_bw_gbps, queue_util_pct, total_mpki)

    return {
        "trace_name": trace_name,
        "suite": suite_name,
        "intensity_class": cls["intensity_class"],
        "intensity_score": cls["intensity_score"],
        "bw_tier": cls["bw_tier"],
        "queue_tier": cls["queue_tier"],
        "mpki_tier": cls["mpki_tier"],
        "alone_bw_gbps": round(alone_bw_gbps, 4),
        "bw_util_pct": round(bw_util_pct, 2),
        "avg_queue_len": round(avg_q_len, 2),
        "queue_util_pct": round(queue_util_pct, 2),
        "total_mpki": round(total_mpki, 2),
        "read_mpki": round(read_mpki, 2),
        "write_mpki": round(write_mpki, 2),
        "ipc": round(ipc, 4),
        "dram_active_pct": round(dram_active_pct, 1),
        "row_hit_rate_pct": round(row_hit_rate_pct, 2),
        "cpu_cycles": cpu_cycles,
        "dram_cycles": dram_cycles,
        "instructions": insts,
        "avg_read_q_len": round(avg_read_q_len, 2),
        "avg_write_q_len": round(avg_write_q_len, 2),
        "queue_capacity": queue_capacity,
        "peak_bw_gbps": round(peak_bw_gbps, 2),
        "read_reqs_bursts": read_bursts,
        "write_reqs_bursts": write_bursts,
        "addr_overflows": int(stats.get("ramulator.addr_overflow_requests", 0)),
        "stats_path": os.path.relpath(stats_path, SCRIPT_DIR),
    }


def write_markdown_report(rows, md_path, suite_label, base_cfg_name, warmup_insts, limit_insts):
    """Write a clean Markdown table and classification summary."""
    tiers = {"High": [], "Medium": [], "Low": []}
    for r in rows:
        tiers[r["intensity_class"]].append(r["trace_name"])

    lines = [
        f"# Trace Memory-Intensity Classification (`{suite_label}`)",
        "",
        "## Methodology (Alone-Run Host-Only Profiling)",
        f"- **Simulator & Config:** Ramulator (`{base_cfg_name}`, `pim = false`, `scheduling_policy = FR-FCFS`, 1 core per run, `warmup_insts = {warmup_insts}`, `expected_limit_insts = {limit_insts}`).",
        f"- **Alone-Run Bandwidth (`GB/s`):** `(sum_ch(read_transaction_bytes + write_transaction_bytes) / dram_cycles) * f_mem_GHz` (peak = `{rows[0]['peak_bw_gbps']:.1f} GB/s` across 4 LPDDR5-6400 channels).",
        f"- **Queue Utilization (`%`):** `in_queue_req_num_avg / {rows[0]['queue_capacity']} * 100` (`readq.max=64 + writeq.max=64 = 128` entries/channel across 4 channels = `{rows[0]['queue_capacity']}` slots).",
        "- **MPKI (64B LLC Misses / 1K Insts):** `((read_requests + write_requests) / host_line_bursts) / (instructions / 1000)` for L3-filtered traces (`cache = no`, `host_line_bursts = 2`).",
        "",
        "## Classification Rules",
        "Each dimension is scored as **Low (0)**, **Medium (1)**, or **High (2)**, summed into `intensity_score` (`0..6`):",
        "",
        "| Metric | Low (`0`) | Medium (`1`) | High (`2`) |",
        "| :--- | :---: | :---: | :---: |",
        "| **Alone-Run Bandwidth (GB/s)** | `< 2.00` | `2.00 – 7.49` | `>= 7.50` |",
        "| **Queue Utilization (%)** | `< 0.50%` | `0.50% – 1.99%` | `>= 2.00%` |",
        "| **Total MPKI (64B R+W)** | `< 5.00` | `5.00 – 19.99` | `>= 20.00` |",
        "",
        "- **Overall Class:** `Low` (`score <= 1`), `Medium` (`2 <= score <= 4`), `High` (`score >= 5`).",
        "",
        "## Per-Trace Results",
        "",
        "| Trace | Class | Score | Alone BW (GB/s) | BW Util | Avg Q Len | Queue Util | Total MPKI | Read MPKI | IPC | Row Hit Rate |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    for r in rows:
        lines.append(
            f"| `{r['trace_name']}` | **{r['intensity_class']}** | {r['intensity_score']}/6 "
            f"| {r['alone_bw_gbps']:.3f} | {r['bw_util_pct']:.2f}% "
            f"| {r['avg_queue_len']:.2f} | {r['queue_util_pct']:.2f}% "
            f"| {r['total_mpki']:.2f} | {r['read_mpki']:.2f} "
            f"| {r['ipc']:.3f} | {r['row_hit_rate_pct']:.1f}% |"
        )

    lines.extend(
        [
            "",
            "## Tier Breakdown",
            f"- **High ({len(tiers['High'])}):** " + (", ".join(f"`{t}`" for t in tiers["High"]) if tiers["High"] else "None"),
            f"- **Medium ({len(tiers['Medium'])}):** " + (", ".join(f"`{t}`" for t in tiers["Medium"]) if tiers["Medium"] else "None"),
            f"- **Low ({len(tiers['Low'])}):** " + (", ".join(f"`{t}`" for t in tiers["Low"]) if tiers["Low"] else "None"),
            "",
        ]
    )

    os.makedirs(os.path.dirname(os.path.abspath(md_path)), exist_ok=True)
    with open(md_path, "w") as f:
        f.write("\n".join(lines))


def resolve_traces(args):
    catalog = rexp.discover_all_traces()
    if args.traces:
        return [("custom", os.path.abspath(p)) for p in args.traces]
    if args.trace_names:
        return [("custom", rexp.resolve_trace_by_name(q, catalog)) for q in args.trace_names]
    if args.trace_dir:
        tdir = os.path.abspath(args.trace_dir)
        paths = sorted(glob.glob(os.path.join(tdir, "*.trace")))
        if not paths:
            raise FileNotFoundError(f"No .trace files found in {tdir}")
        return [(os.path.basename(tdir), p) for p in paths]

    items = []
    if args.suite in ("spec2006", "all"):
        items.extend(("spec2006", p) for p in catalog["spec2006"])
    if args.suite in ("spec2026", "all"):
        items.extend(("spec2026", p) for p in catalog["spec2026"])
    if not items:
        raise FileNotFoundError(f"No traces found for suite '{args.suite}'")
    return items


def main():
    parser = argparse.ArgumentParser(
        description="Classify Ramulator CPU traces into Low/Medium/High memory intensity via alone runs."
    )
    parser.add_argument(
        "--suite",
        choices=["spec2006", "spec2026", "all"],
        default="spec2006",
        help="Benchmark suite to classify (default: spec2006)",
    )
    parser.add_argument("--trace-dir", default=None, help="Classify all *.trace files in a directory")
    parser.add_argument("--trace-names", nargs="+", default=None, help="Specific trace names/substrings")
    parser.add_argument("--traces", nargs="+", default=None, help="Explicit trace file paths")
    parser.add_argument("--base-cfg", default=rexp.DEFAULT_BASE_CFG, help="Base Ramulator .cfg path")
    parser.add_argument("--binary", default=rexp.DEFAULT_BIN, help="Path to compiled ramulator binary")
    parser.add_argument("--out-dir", default=None, help="Directory for alone-run .stats files")
    parser.add_argument("--csv-out", default=None, help="Output CSV path")
    parser.add_argument("--md-out", default=None, help="Output Markdown report path")
    parser.add_argument("--warmup-insts", type=int, default=None, help="Override warmup_insts")
    parser.add_argument("--limit-insts", type=int, default=None, help="Override expected_limit_insts")
    parser.add_argument("--jobs", type=int, default=4, help="Parallel Ramulator runs (default: 4)")
    parser.add_argument("--reuse", action="store_true", help="Reuse existing .stats in --out-dir if present")
    args = parser.parse_args()

    if not os.path.exists(args.binary):
        print(f"Error: Ramulator binary not found at {args.binary}. Build it first.", file=sys.stderr)
        sys.exit(1)

    trace_items = resolve_traces(args)
    suite_label = "custom" if (args.traces or args.trace_names or args.trace_dir) else args.suite

    out_dir = os.path.abspath(
        args.out_dir or os.path.join(rexp.DEFAULT_RUNS_ROOT, f"trace_classifier_{suite_label}")
    )
    os.makedirs(out_dir, exist_ok=True)

    csv_out = os.path.abspath(
        args.csv_out or os.path.join(SCRIPT_DIR, f"trace_classification_{suite_label}.csv")
    )
    md_out = os.path.abspath(
        args.md_out or os.path.join(SCRIPT_DIR, f"trace_classification_{suite_label}.md")
    )

    overrides = {
        "pim": "false",
        "scheduling_policy": "FR-FCFS",
        "pim_work": "0",
    }
    if args.warmup_insts is not None:
        overrides["warmup_insts"] = str(args.warmup_insts)
    if args.limit_insts is not None:
        overrides["expected_limit_insts"] = str(args.limit_insts)

    cfg_path = os.path.join(out_dir, "alone_run.cfg")
    rexp.build_config(args.base_cfg, cfg_path, overrides)

    num_channels = int(rexp.read_cfg_value(cfg_path, "channels", "4"))
    host_line_bursts = int(rexp.read_cfg_value(cfg_path, "host_line_bursts", "2"))
    use_cache = rexp.read_cfg_value(cfg_path, "cache", "no").lower() in ("yes", "true", "1", "all", "l3")
    warmup_insts = int(rexp.read_cfg_value(cfg_path, "warmup_insts", "200000"))
    limit_insts = int(rexp.read_cfg_value(cfg_path, "expected_limit_insts", "2000000"))

    rows = []
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futs = {
            pool.submit(
                run_and_extract_trace,
                trace_path,
                suite_name,
                cfg_path,
                os.path.abspath(args.binary),
                out_dir,
                num_channels,
                host_line_bursts,
                use_cache,
                args.reuse,
            ): trace_path
            for suite_name, trace_path in trace_items
        }
        for fut in as_completed(futs):
            rows.append(fut.result())

    rows.sort(
        key=lambda r: (
            -r["intensity_score"],
            -r["alone_bw_gbps"],
            -r["total_mpki"],
            r["trace_name"],
        )
    )

    os.makedirs(os.path.dirname(csv_out), exist_ok=True)
    with open(csv_out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    write_markdown_report(
        rows,
        md_out,
        suite_label=suite_label,
        base_cfg_name=os.path.basename(args.base_cfg),
        warmup_insts=warmup_insts,
        limit_insts=limit_insts,
    )

    print(
        f"{'Trace':<20} {'Class':<7} {'Score':>5} {'BW(GB/s)':>9} {'QUtil%':>7} {'MPKI':>7} {'IPC':>6}"
    )
    print("-" * 68)
    for r in rows:
        print(
            f"{r['trace_name']:<20} {r['intensity_class']:<7} {r['intensity_score']:>3}/6 "
            f"{r['alone_bw_gbps']:9.3f} {r['queue_util_pct']:6.2f}% {r['total_mpki']:7.2f} {r['ipc']:6.3f}"
        )
    print(f"\nWrote CSV: {csv_out}")
    print(f"Wrote MD:  {md_out}")


if __name__ == "__main__":
    main()
