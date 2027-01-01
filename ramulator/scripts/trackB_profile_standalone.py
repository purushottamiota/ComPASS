#!/usr/bin/env python3
"""
Task B1.2: Standalone 1-Core Trace Profiling (42 runs = 26 SPEC2026 + 16 SPEC2006).

Runs inside Linux/Docker (glibc) on frozen main binary (zero C++ edits) with
LPDDR5-6400 8Gb_x16, 3:4 (2.40 GHz), translation=Random, seed=0, 2M insts.
Outputs:
  ramulator/results/hetero_host/standalone_trace_profile.csv
  ramulator/results/hetero_host/standalone_runs/<suite>/<trace>.stats
"""
import argparse
import csv
import glob
import os
import re
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAM_DIR = os.path.dirname(SCRIPT_DIR)
CFG_PATH = os.path.join(RAM_DIR, "configs", "hetero_host", "standalone_1c_2m.cfg")
RAM_BIN = os.path.join(RAM_DIR, "ramulator")
OUT_ROOT = os.path.join(RAM_DIR, "results", "hetero_host")
RUNS_DIR = os.path.join(OUT_ROOT, "standalone_runs")
OUT_CSV = os.path.join(OUT_ROOT, "standalone_trace_profile.csv")

TCK_NS = 0.3125
FREQ_GHZ = 1.0 / TCK_NS

COLS = [
    "suite", "trace_name", "insts_limit", "ipc_1core_alone",
    "llc_mpki", "rbhr_pct", "rw_ratio", "bw_gbps",
    "mlp_optional", "intensity_class", "locality_class",
]


def parse_stats(path):
    """Parse scalar/first-line stats from a Ramulator .stats file."""
    d = {}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for ln in f:
            s = ln.split("#")[0].strip()
            if not s:
                continue
            parts = s.split()
            if len(parts) < 2:
                continue
            k, vs = parts[0], parts[1]
            if k.startswith("["):
                continue
            try:
                val = float(vs) if ("." in vs or "e" in vs.lower()) else int(vs)
                d[k] = val
            except ValueError:
                pass
    return d


def discover_traces():
    s06_dir = os.path.join(RAM_DIR, "cputraces", "16core_traces")
    s26_dir = os.path.join(RAM_DIR, "cputraces", "spec2026_traces")
    s06 = sorted(glob.glob(os.path.join(s06_dir, "*.trace")))
    s26 = sorted(glob.glob(os.path.join(s26_dir, "*.trace")))
    assert len(s06) == 16, f"Expected 16 SPEC2006 traces, got {len(s06)}"
    assert len(s26) == 26, f"Expected 26 SPEC2026 traces, got {len(s26)}"
    return [("spec2026", p) for p in s26] + [("spec2006", p) for p in s06]


def run_one(suite, trace_path, seed=0, force=False):
    tname = os.path.basename(trace_path).replace(".trace", "")
    rdir = os.path.join(RUNS_DIR, suite)
    os.makedirs(rdir, exist_ok=True)
    stats_path = os.path.join(rdir, f"{tname}.stats")
    log_path = os.path.join(rdir, f"{tname}.log")

    if force or not os.path.isfile(stats_path):
        stage = tempfile.mkdtemp(prefix=f"b12_{tname}_")
        try:
            os.makedirs(os.path.join(stage, "results"), exist_ok=True)
            cmd = [
                RAM_BIN, CFG_PATH, "--mode=cpu",
                "--stats", stats_path,
                "--random-seed", str(seed),
                trace_path,
            ]
            proc = subprocess.run(cmd, cwd=stage, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            with open(log_path, "w", encoding="utf-8") as lf:
                lf.write(proc.stdout)
            if proc.returncode != 0 or not os.path.isfile(stats_path):
                raise RuntimeError(f"Failed on {suite}/{tname} (rc={proc.returncode})")
        finally:
            shutil.rmtree(stage, ignore_errors=True)

    st = parse_stats(stats_path)
    ovf = int(st.get("ramulator.addr_overflow_requests", -1))
    assert ovf == 0, f"Addr overflow {ovf} on {suite}/{tname}"

    rec_insts = int(st.get("ramulator.record_insts_core_0", st.get("ramulator.cpu_instructions_core_0", 0)))
    rec_cycs = int(st.get("ramulator.record_cycs_core_0", st.get("ramulator.cpu_cycles", 0)))
    insts = int(st.get("ramulator.cpu_instructions_core_0", rec_insts))
    dram_cycles = int(st.get("ramulator.dram_cycles", 0))
    ipc_1core = rec_insts / float(rec_cycs) if rec_cycs > 0 else 0.0

    tot_bytes = sum(
        int(st.get(f"ramulator.read_transaction_bytes_{ch}", 0))
        + int(st.get(f"ramulator.write_transaction_bytes_{ch}", 0))
        for ch in range(4)
    )
    bw_gbps = (tot_bytes / float(dram_cycles)) * FREQ_GHZ if dram_cycles > 0 else 0.0

    rd_reqs = int(float(st.get("ramulator.read_requests", 0)))
    wr_reqs = int(float(st.get("ramulator.write_requests", 0)))
    # 64B cache lines (host_line_bursts = 2)
    llc_misses = (rd_reqs + wr_reqs) / 2.0
    llc_mpki = (llc_misses * 1000.0) / float(insts) if insts > 0 else 0.0
    rw_ratio = rd_reqs / float(max(1, wr_reqs))

    row_hits = sum(int(st.get(f"ramulator.row_hits_channel_{ch}_core", 0)) for ch in range(4))
    row_misses = sum(int(st.get(f"ramulator.row_misses_channel_{ch}_core", 0)) for ch in range(4))
    row_conflicts = sum(int(st.get(f"ramulator.row_conflicts_channel_{ch}_core", 0)) for ch in range(4))
    tot_acc = row_hits + row_misses + row_conflicts
    rbhr_pct = (row_hits / float(tot_acc)) * 100.0 if tot_acc > 0 else 0.0

    in_q_avg = st.get("ramulator.in_queue_req_num_avg", None)
    mlp_opt = f"{float(in_q_avg):.4f}" if in_q_avg is not None else "N/A"

    return {
        "suite": suite,
        "trace_name": tname,
        "insts_limit": 2000000,
        "ipc_1core_alone": ipc_1core,
        "llc_mpki": llc_mpki,
        "rbhr_pct": rbhr_pct,
        "rw_ratio": rw_ratio,
        "bw_gbps": bw_gbps,
        "mlp_optional": mlp_opt,
        "rd_reqs": rd_reqs,
        "wr_reqs": wr_reqs,
    }


def assign_classes(rows):
    """Assign reproducible quartile-based intensity_class and locality_class per suite."""
    by_suite = {}
    for r in rows:
        by_suite.setdefault(r["suite"], []).append(r)

    for suite, items in by_suite.items():
        # Rank by (llc_mpki + bw_gbps) rank sum to avoid ties and stay aligned with Page 6/7
        n = len(items)
        by_mpki = sorted(items, key=lambda x: (x["llc_mpki"], x["bw_gbps"]))
        by_bw = sorted(items, key=lambda x: (x["bw_gbps"], x["llc_mpki"]))
        mpki_rank = {x["trace_name"]: i for i, x in enumerate(by_mpki)}
        bw_rank = {x["trace_name"]: i for i, x in enumerate(by_bw)}
        for x in items:
            x["_rank_sum"] = mpki_rank[x["trace_name"]] + bw_rank[x["trace_name"]]

        ordered = sorted(items, key=lambda x: (-x["_rank_sum"], -x["llc_mpki"], -x["bw_gbps"], x["trace_name"]))
        # Top quartile & bottom quartile count: round(n / 4) -> 7 for 26, 4 for 16 (or >=6)
        q_cnt = max(4, round(n / 4.0))
        for idx, x in enumerate(ordered):
            if idx < q_cnt:
                x["intensity_class"] = "High_Q1"
            elif idx >= n - q_cnt:
                x["intensity_class"] = "Low_Q4"
            elif idx < n // 2:
                x["intensity_class"] = "Mid_Upper"
            else:
                x["intensity_class"] = "Mid_Lower"

        # Locality class by median RBHR within suite
        rbhrs = sorted(x["rbhr_pct"] for x in items)
        med_rbhr = rbhrs[n // 2]
        for x in items:
            x["locality_class"] = "High_RBHR" if x["rbhr_pct"] >= med_rbhr else "Low_RBHR"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    os.makedirs(OUT_ROOT, exist_ok=True)
    traces = discover_traces()
    t0 = time.time()
    rows = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(run_one, s, p, args.seed, args.force): (s, p) for s, p in traces}
        for fut in as_completed(futs):
            rows.append(fut.result())

    assign_classes(rows)
    rows.sort(key=lambda x: (0 if x["suite"] == "spec2026" else 1, -x["_rank_sum"], -x["llc_mpki"], x["trace_name"]))

    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        for r in rows:
            w.writerow({
                "suite": r["suite"],
                "trace_name": r["trace_name"],
                "insts_limit": r["insts_limit"],
                "ipc_1core_alone": f"{r['ipc_1core_alone']:.6f}",
                "llc_mpki": f"{r['llc_mpki']:.4f}",
                "rbhr_pct": f"{r['rbhr_pct']:.2f}",
                "rw_ratio": f"{r['rw_ratio']:.4f}",
                "bw_gbps": f"{r['bw_gbps']:.4f}",
                "mlp_optional": r["mlp_optional"],
                "intensity_class": r["intensity_class"],
                "locality_class": r["locality_class"],
            })

    print(f"Profiled {len(rows)} traces in {time.time()-t0:.1f}s -> {OUT_CSV}")
    for s in ("spec2026", "spec2006"):
        print(f"\n=== {s.upper()} (sorted by MPKI+BW intensity) ===")
        print(f"{'Trace':20s} {'IPC':>8s} {'MPKI':>8s} {'BW_GBs':>8s} {'RBHR%':>7s} {'R/W':>8s} {'IntClass':>10s} {'LocClass':>10s}")
        for r in [x for x in rows if x["suite"] == s]:
            print(
                f"{r['trace_name']:20s} {r['ipc_1core_alone']:8.4f} {r['llc_mpki']:8.2f} "
                f"{r['bw_gbps']:8.3f} {r['rbhr_pct']:7.2f} {r['rw_ratio']:8.2f} "
                f"{r['intensity_class']:>10s} {r['locality_class']:>10s}"
            )


if __name__ == "__main__":
    main()
