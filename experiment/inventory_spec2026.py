#!/usr/bin/env python3
"""
SPEC CPU2026 Trace Inventory Generator (Task W2-07)

Inspects all SPEC CPU2026 L3-filtered traces alongside trace_generator/src/spec2026_tracegen.sh
and Cache.cfg to produce a complete inventory CSV and Markdown summary:
  - File path and byte/MB size
  - Line count, read vs. write breakdown, and anomalous/corrupted-bubble detection
  - First-line bubble, median/max normal bubble, and estimated instruction window
  - Trace-generator parameters (skip_insts, max_lines, SimPoint weights, Cache.cfg)
"""

import argparse
import csv
import glob
import os
import re
import statistics

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
COMPASS_DIR = os.path.dirname(SCRIPT_DIR)
WORKSPACE_ROOT = os.path.dirname(COMPASS_DIR)
RAMULATOR_DIR = os.path.join(COMPASS_DIR, "ramulator")
TRACEGEN_SH = os.path.join(RAMULATOR_DIR, "trace_generator", "src", "spec2026_tracegen.sh")
CACHE_CFG_REF = os.path.join(RAMULATOR_DIR, "trace_generator", "src", "Cache.cfg")

ANOMALY_BUBBLE_THRESHOLD = 1_000_000_000  # >1B instructions on a single line indicates Pin race/overflow

CSV_FIELDS = [
    "benchmark",
    "file_name",
    "rel_path",
    "size_bytes",
    "size_mb",
    "total_lines",
    "read_lines",
    "write_lines",
    "hit_max_lines_cap",
    "first_bubble_insts",
    "median_bubble_insts",
    "max_normal_bubble_insts",
    "normal_bubble_sum",
    "est_normal_inst_span",
    "anomalous_lines",
    "skip_insts",
    "max_lines_cap",
    "simpoint_weights",
    "cache_cfg_used",
]


def find_spec2026_dir():
    primary = os.path.join(RAMULATOR_DIR, "cputraces", "spec2026_traces")
    fallback = os.path.join(WORKSPACE_ROOT, "spec2026_traces")
    if os.path.isdir(primary) and glob.glob(os.path.join(primary, "*.trace")):
        return primary
    if os.path.isdir(fallback) and glob.glob(os.path.join(fallback, "*.trace")):
        return fallback
    return primary


def parse_tracegen_defaults():
    skip_insts = 5_000_000
    max_lines = 300_000
    cache_cfg_name = "Cache_L3.cfg"
    if os.path.exists(TRACEGEN_SH):
        with open(TRACEGEN_SH, "r") as f:
            txt = f.read()
        m_max = re.search(r'MAX_LINES="\$\{1:-(\d+)\}"', txt)
        m_skip = re.search(r'SKIP_INSTS="\$\{2:-(\d+)\}"', txt)
        m_cfg = re.search(r'CACHE_CFG="\$\{CACHE_CFG:-\$TG_DIR/([^"}]+)"\}|CACHE_CFG="\$TG_DIR/([^"]+)"', txt)
        if m_max:
            max_lines = int(m_max.group(1))
        if m_skip:
            skip_insts = int(m_skip.group(1))
        if m_cfg:
            cache_cfg_name = m_cfg.group(1) or m_cfg.group(2)

    cache_note = (
        f"{cache_cfg_name} (3-level L3 filter per spec2026_tracegen.sh; "
        f"{cache_cfg_name} untracked in repo, reference Cache.cfg exists)"
    )
    if os.path.exists(CACHE_CFG_REF):
        with open(CACHE_CFG_REF, "r") as f:
            lines = [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith("#")]
        if lines:
            cache_note += " [ref Cache.cfg: " + ", ".join(lines[:4]) + "]"
    return skip_insts, max_lines, cache_note


def inspect_trace(path, skip_insts, max_lines_cap, cache_cfg_used):
    size_bytes = os.path.getsize(path)
    total_lines = 0
    read_lines = 0
    write_lines = 0
    first_bubble = 0
    anomalous_lines = 0
    normal_bubbles = []

    with open(path, "r", errors="replace") as f:
        for raw in f:
            parts = raw.split()
            if not parts:
                continue
            total_lines += 1
            try:
                bubble = int(parts[0])
            except ValueError:
                anomalous_lines += 1
                continue

            if total_lines == 1:
                first_bubble = bubble

            if len(parts) == 2:
                read_lines += 1
            elif len(parts) == 3:
                write_lines += 1
            else:
                anomalous_lines += 1

            if bubble < 0 or bubble > ANOMALY_BUBBLE_THRESHOLD:
                anomalous_lines += 1
            else:
                normal_bubbles.append(bubble)

    normal_bubble_sum = sum(normal_bubbles)
    med_bubble = int(statistics.median(normal_bubbles)) if normal_bubbles else 0
    max_norm_bubble = max(normal_bubbles) if normal_bubbles else 0
    est_inst_span = normal_bubble_sum + total_lines
    hit_cap = total_lines >= (max_lines_cap - 100)

    fname = os.path.basename(path)
    bench = fname[:-6] if fname.endswith(".trace") else fname
    return {
        "benchmark": bench,
        "file_name": fname,
        "rel_path": os.path.relpath(path, COMPASS_DIR),
        "size_bytes": size_bytes,
        "size_mb": round(size_bytes / (1024.0 * 1024.0), 3),
        "total_lines": total_lines,
        "read_lines": read_lines,
        "write_lines": write_lines,
        "hit_max_lines_cap": hit_cap,
        "first_bubble_insts": first_bubble,
        "median_bubble_insts": med_bubble,
        "max_normal_bubble_insts": max_norm_bubble,
        "normal_bubble_sum": normal_bubble_sum,
        "est_normal_inst_span": est_inst_span,
        "anomalous_lines": anomalous_lines,
        "skip_insts": skip_insts,
        "max_lines_cap": max_lines_cap,
        "simpoint_weights": "None (fixed skip_insts=5M, max_lines=300K)",
        "cache_cfg_used": cache_cfg_used,
    }


def write_markdown(rows, md_path, trace_dir):
    total_bytes = sum(r["size_bytes"] for r in rows)
    total_lines = sum(r["total_lines"] for r in rows)
    capped = sum(1 for r in rows if r["hit_max_lines_cap"])
    early = len(rows) - capped
    ro_traces = [r["benchmark"] for r in rows if r["write_lines"] == 0]
    anom = [(r["benchmark"], r["anomalous_lines"]) for r in rows if r["anomalous_lines"] > 0]

    lines = [
        "# SPEC CPU2026 Trace Inventory (`Task W2-07`)",
        "",
        "## Trace Generation Provenance",
        f"- **Trace Directory:** `{os.path.relpath(trace_dir, COMPASS_DIR)}` (`{len(rows)}` rate benchmarks, `{total_bytes / (1024*1024):.2f} MiB` total, `{total_lines:,}` filtered trace lines)",
        f"- **Generator Script:** `ramulator/trace_generator/src/spec2026_tracegen.sh` (Intel Pin 3.30 `gettrace.so`, `-ifetch 0 -paddr 0`)",
        f"- **Instruction Window:** `skip_insts = {rows[0]['skip_insts']:,}`, `max_lines = {rows[0]['max_lines_cap']:,}`",
        "- **SimPoint Weights:** None — fixed warmup skip (`5M` instructions) + `300K`-line cap (SimPoint3.2 was not invoked by `spec2026_tracegen.sh`).",
        f"- **Cache Filter Config:** `{rows[0]['cache_cfg_used']}`",
        f"- **Cap Summary:** `{capped}` benchmarks reached the `~300K` line cap; `{early}` benchmarks terminated naturally before `300K` lines; `{len(ro_traces)}` traces have `0` write lines (`{', '.join(ro_traces)}`).",
    ]
    if anom:
        anom_str = ", ".join(f"`{b}` ({c} lines > {ANOMALY_BUBBLE_THRESHOLD:,} bubble)" for b, c in anom)
        lines.append(f"- **Anomalous Lines Detected:** {anom_str} (likely multithreaded Pin trace-buffer interleaving).")

    lines.extend(
        [
            "",
            "## Per-Benchmark Inventory",
            "",
            "| Benchmark | Size (MiB) | Lines | Reads | Writes | Capped (300K) | First Bubble | Median Bubble | Normal Inst Span | Anomalies |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for r in rows:
        lines.append(
            f"| `{r['benchmark']}` | {r['size_mb']:.2f} | {r['total_lines']:,} | {r['read_lines']:,} "
            f"| {r['write_lines']:,} | {'Yes' if r['hit_max_lines_cap'] else 'No'} "
            f"| {r['first_bubble_insts']:,} | {r['median_bubble_insts']:,} "
            f"| {r['est_normal_inst_span']:,} | {r['anomalous_lines']} |"
        )
    lines.append("")

    with open(md_path, "w") as f:
        f.write("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description="Generate SPEC CPU2026 trace inventory CSV and Markdown report.")
    parser.add_argument("--trace-dir", default=None, help="Directory with SPEC2026 *.trace files")
    parser.add_argument(
        "--csv-out",
        default=os.path.join(SCRIPT_DIR, "spec2026_trace_inventory.csv"),
        help="Output CSV path",
    )
    parser.add_argument(
        "--md-out",
        default=os.path.join(SCRIPT_DIR, "spec2026_trace_inventory.md"),
        help="Output Markdown summary path",
    )
    args = parser.parse_args()

    trace_dir = os.path.abspath(args.trace_dir) if args.trace_dir else find_spec2026_dir()
    traces = sorted(glob.glob(os.path.join(trace_dir, "*.trace")))
    if not traces:
        raise FileNotFoundError(f"No .trace files found in {trace_dir}")

    skip_insts, max_lines_cap, cache_cfg_used = parse_tracegen_defaults()
    rows = [inspect_trace(p, skip_insts, max_lines_cap, cache_cfg_used) for p in traces]

    os.makedirs(os.path.dirname(os.path.abspath(args.csv_out)), exist_ok=True)
    with open(args.csv_out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    write_markdown(rows, args.md_out, trace_dir)
    print(f"Inventoried {len(rows)} SPEC CPU2026 traces from {trace_dir}")
    print(f"Wrote CSV: {args.csv_out}")
    print(f"Wrote MD:  {args.md_out}")


if __name__ == "__main__":
    main()
