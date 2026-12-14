#!/usr/bin/env python3
"""
ComPASS One-Command Experiment Runner

Lives in ComPASS/experiment/ and supports all benchmark traces in the repo:
  - SPEC CPU2006 (16 traces in ramulator/cputraces/16core_traces/)
  - SPEC CPU2026 (26 traces in ramulator/cputraces/spec2026_traces/, fallback ../spec2026_traces/)
  - Custom trace subsets, single-trace runs, or custom trace directories

Executes Ramulator in an isolated temporary staging directory so relative outputs
(e.g., results/atblc_N_timeline_ch*.csv) never pollute ramulator/results/.
Writes run.cfg, run.stats, run_stdout.log, run_metrics.csv, channel_metrics.csv,
and optionally appends to results_log.csv.
"""

import argparse
import csv
import datetime
import glob
import math
import os
import shutil
import subprocess
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
COMPASS_DIR = os.path.dirname(SCRIPT_DIR)
WORKSPACE_ROOT = os.path.dirname(COMPASS_DIR)
RAMULATOR_DIR = os.path.join(COMPASS_DIR, "ramulator")
DEFAULT_BASE_CFG = os.path.join(RAMULATOR_DIR, "configs", "LPDDR5-PIM.cfg")
DEFAULT_BIN = os.path.join(RAMULATOR_DIR, "ramulator")
DEFAULT_LOG_CSV = os.path.join(SCRIPT_DIR, "results_log.csv")
DEFAULT_RUNS_ROOT = os.path.join(SCRIPT_DIR, "runs")
DEFAULT_MIXES_DIR = os.path.join(SCRIPT_DIR, "mixes")

SPEC2006_TRACES = [
    "core0_mcf.trace",
    "core1_lbm.trace",
    "core2_milc.trace",
    "core3_leslie3d.trace",
    "core4_soplex.trace",
    "core5_gemsfdtd.trace",
    "core6_libquantum.trace",
    "core7_omnetpp.trace",
    "core8_bzip2.trace",
    "core9_zeusmp.trace",
    "core10_gromacs.trace",
    "core11_cactusadm.trace",
    "core12_hmmer.trace",
    "core13_sjeng.trace",
    "core14_h264ref.trace",
    "core15_xalancbmk.trace",
]

ALL_POLICIES = ["BASELINE", "FR-FCFS", "BATCH", "ST_BLC", "AT_BLC", "E_BLC"]

POLICY_ALIASES = {
    "BASELINE": "BASELINE",
    "HOST": "BASELINE",
    "FR-FCFS": "FR-FCFS",
    "FR_FCFS": "FR-FCFS",
    "FRFCFS": "FR-FCFS",
    "BATCH": "BATCH",
    "PAR-BS": "BATCH",
    "ST-BLC": "ST_BLC",
    "ST_BLC": "ST_BLC",
    "STBLC": "ST_BLC",
    "AT-BLC": "AT_BLC",
    "AT_BLC": "AT_BLC",
    "ATBLC": "AT_BLC",
    "E-BLC": "E_BLC",
    "E_BLC": "E_BLC",
    "EBLC": "E_BLC",
}

RESULTS_LOG_FIELDS = [
    "timestamp_ist",
    "git_commit",
    "git_tag",
    "suite",
    "policy",
    "config_summary",
    "N",
    "P",
    "pim_work",
    "pim_target_time",
    "host_ipc",
    "slowdown_pct",
    "weighted_speedup",
    "host_bw_gbps",
    "pim_bw_gbps",
    "active_pim_bw_gbps",
    "host_lat_ns",
    "pim_lat_ns",
    "pim_exec_lat_ns",
    "pim_speedup",
    "prea_commands",
    "refresh_preas",
    "pim_start_ticks",
    "pim_completion",
    "completion_over_target",
    "deadline_miss",
    "pim_slowdown",
    "ch_bw_stddev",
    "total_cycles",
    "status",
    "stats_path",
    "surprises_notes",
]


def ist_now_str():
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    return datetime.datetime.now(ist).strftime("%Y-%m-%d %H:%M:%S IST")


def normalize_policy(policy_str):
    up = policy_str.strip().upper()
    if up == "ALL":
        return "ALL"
    return POLICY_ALIASES.get(up, policy_str.strip())


def get_git_info(repo_dir):
    commit = "unknown"
    tag = ""
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=repo_dir, text=True
        ).strip()
        dirty = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=repo_dir, text=True
        ).strip()
        if dirty:
            commit += "-dirty"
    except Exception:
        pass
    try:
        tag = subprocess.check_output(
            ["git", "describe", "--tags", "--exact-match", "HEAD"],
            cwd=repo_dir,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
    except Exception:
        tag = ""
    return commit, tag


def find_spec2006_dir():
    return os.path.join(RAMULATOR_DIR, "cputraces", "16core_traces")


def find_spec2026_dir():
    primary = os.path.join(RAMULATOR_DIR, "cputraces", "spec2026_traces")
    fallback = os.path.join(WORKSPACE_ROOT, "spec2026_traces")
    if os.path.isdir(primary) and glob.glob(os.path.join(primary, "*.trace")):
        return primary
    if os.path.isdir(fallback) and glob.glob(os.path.join(fallback, "*.trace")):
        return fallback
    return primary


def discover_all_traces():
    s2006_dir = find_spec2006_dir()
    s2026_dir = find_spec2026_dir()

    s2006 = [
        os.path.join(s2006_dir, name)
        for name in SPEC2006_TRACES
        if os.path.exists(os.path.join(s2006_dir, name))
    ]
    if len(s2006) < len(SPEC2006_TRACES) and os.path.isdir(s2006_dir):
        extra = sorted(glob.glob(os.path.join(s2006_dir, "*.trace")))
        for p in extra:
            if p not in s2006:
                s2006.append(p)

    s2026 = sorted(glob.glob(os.path.join(s2026_dir, "*.trace"))) if os.path.isdir(s2026_dir) else []
    samples = [
        p
        for p in [
            os.path.join(RAMULATOR_DIR, "cpu.trace"),
            os.path.join(RAMULATOR_DIR, "dram.trace"),
        ]
        if os.path.exists(p)
    ]
    return {"spec2006": s2006, "spec2026": s2026, "samples": samples}


def build_16core_mixes(traces, cores=16):
    """Split >=16 traces into balanced 16-core mixes (matching evaluate_policies.py)."""
    n = len(traces)
    if n == 0:
        return []
    if n <= cores:
        return [list(traces)]
    num_mixes = math.ceil(n / cores)
    mixes = []
    for m in range(num_mixes):
        start = m * cores
        chunk = list(traces[start : start + cores])
        if len(chunk) < cores:
            need = cores - len(chunk)
            pool = traces[:start]
            step = len(pool) / float(need)
            chunk.extend(pool[int(i * step)] for i in range(need))
        mixes.append(chunk)
    return mixes


def resolve_trace_by_name(query, catalog):
    all_paths = catalog["spec2006"] + catalog["spec2026"]
    if os.path.exists(query):
        return os.path.abspath(query)
    q_low = query.lower()
    exact = [p for p in all_paths if os.path.basename(p).lower() in (q_low, q_low + ".trace")]
    if len(exact) == 1:
        return exact[0]
    partial = [p for p in all_paths if q_low in os.path.basename(p).lower()]
    if len(partial) == 1:
        return partial[0]
    if len(partial) > 1:
        names = [os.path.basename(p) for p in partial]
        raise ValueError(f"Ambiguous trace name '{query}', matches: {names}")
    raise FileNotFoundError(f"Trace '{query}' not found in spec2006 or spec2026 catalogs.")


def discover_mixes():
    if not os.path.isdir(DEFAULT_MIXES_DIR):
        return {}
    mixes = {}
    for p in sorted(glob.glob(os.path.join(DEFAULT_MIXES_DIR, "*.cfg"))):
        mix_id = read_cfg_value(p, "mix_id", os.path.splitext(os.path.basename(p))[0])
        mixes[mix_id.upper()] = (mix_id, p)
    return mixes


def load_mix_cfg(mix_spec, catalog):
    mix_catalog = discover_mixes()
    if os.path.exists(mix_spec):
        cfg_path = os.path.abspath(mix_spec)
        mix_id = read_cfg_value(cfg_path, "mix_id", os.path.splitext(os.path.basename(cfg_path))[0])
    elif mix_spec.upper() in mix_catalog:
        mix_id, cfg_path = mix_catalog[mix_spec.upper()]
    else:
        raise FileNotFoundError(
            f"Host mix '{mix_spec}' not found. Available: {[v[0] for v in mix_catalog.values()]}"
        )

    traces = []
    for c in range(16):
        val = read_cfg_value(cfg_path, f"core_{c}")
        if val is not None:
            traces.append(resolve_trace_by_name(val, catalog))
    if not traces:
        raise ValueError(f"Mix config '{cfg_path}' defines no core_0..core_15 entries.")
    return mix_id, traces


def resolve_suite_jobs(args):
    """Return list of (suite_label, trace_list) jobs to run."""
    catalog = discover_all_traces()

    if args.mix:
        mix_catalog = discover_mixes()
        specs = [v[0] for v in mix_catalog.values()] if (len(args.mix) == 1 and args.mix[0].upper() == "ALL") else args.mix
        if not specs:
            raise FileNotFoundError(f"No mix .cfg files found in {DEFAULT_MIXES_DIR}")
        return [load_mix_cfg(sp, catalog) for sp in specs]

    if args.traces:
        return [("custom", [os.path.abspath(t) for t in args.traces])]

    if args.trace_names:
        resolved = [resolve_trace_by_name(q, catalog) for q in args.trace_names]
        label = "single_" + os.path.basename(resolved[0]).replace(".trace", "") if len(resolved) == 1 else f"custom_{len(resolved)}t"
        return [(label, resolved)]

    if args.trace_dir:
        tdir = os.path.abspath(args.trace_dir)
        traces = sorted(glob.glob(os.path.join(tdir, "*.trace")))
        if not traces:
            raise FileNotFoundError(f"No .trace files found in {tdir}")
        mixes = build_16core_mixes(traces, cores=16)
        if len(mixes) == 1:
            return [("custom_dir", mixes[0])]
        return [(f"custom_dir_mix{i}", mx) for i, mx in enumerate(mixes)]

    jobs = []
    suites = ["spec2006", "spec2026"] if args.suite == "all" else [args.suite]

    for s in suites:
        if s == "spec2006":
            traces = catalog["spec2006"]
            if len(traces) < 16:
                raise FileNotFoundError(f"Expected 16 SPEC2006 traces, found {len(traces)}")
            jobs.append(("spec2006", traces[:16]))
        elif s == "spec2026":
            traces = catalog["spec2026"]
            if len(traces) < 16:
                raise FileNotFoundError(
                    f"Expected >=16 SPEC2026 traces in {find_spec2026_dir()}, found {len(traces)}"
                )
            mixes = build_16core_mixes(traces, cores=16)
            if args.mix_idx.lower() == "all":
                for i, mx in enumerate(mixes):
                    jobs.append((f"spec2026_mix{i}", mx))
            else:
                idx = int(args.mix_idx)
                if idx < 0 or idx >= len(mixes):
                    raise ValueError(f"--mix-idx={idx} out of range [0, {len(mixes) - 1}]")
                jobs.append((f"spec2026_mix{idx}", mixes[idx]))
        else:
            raise ValueError(f"Unknown suite '{s}'; pass --traces, --trace-names, or --trace-dir.")
    return jobs


def read_cfg_value(cfg_path, key, default=None):
    with open(cfg_path, "r") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            if k.strip() == key:
                return v.strip().split("#")[0].strip()
    return default


def build_config(base_cfg_path, out_cfg_path, overrides):
    with open(base_cfg_path, "r") as f:
        lines = f.read().splitlines()

    new_lines = []
    seen = set()
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            new_lines.append(line)
            continue
        key = stripped.split("=", 1)[0].strip()
        if key in overrides:
            new_lines.append(f"{key} = {overrides[key]}")
            seen.add(key)
        else:
            new_lines.append(line)

    for key, val in overrides.items():
        if key not in seen:
            new_lines.append(f"{key} = {val}")

    with open(out_cfg_path, "w") as f:
        f.write("\n".join(new_lines) + "\n")


SPEED_TCK_NS = {
    "LPDDR5_6400": 0.3125,
}


def read_cfg_clock(cfg_path):
    cpu_tick = int(read_cfg_value(cfg_path, "cpu_tick", "1"))
    mem_tick = int(read_cfg_value(cfg_path, "mem_tick", "1"))
    speed = read_cfg_value(cfg_path, "speed", "LPDDR5_6400")
    channels = int(read_cfg_value(cfg_path, "channels", "4"))
    tck_ns = SPEED_TCK_NS.get(speed, 0.3125)
    dram_freq_ghz = 1.0 / tck_ns
    cpu_freq_ghz = dram_freq_ghz * (cpu_tick / float(mem_tick)) if mem_tick > 0 else dram_freq_ghz
    return {
        "cpu_tick": cpu_tick,
        "mem_tick": mem_tick,
        "speed": speed,
        "channels": channels,
        "tck_ns": tck_ns,
        "dram_freq_ghz": dram_freq_ghz,
        "cpu_freq_ghz": cpu_freq_ghz,
    }


def print_clock_banner(clock_info, target_time=None, label=""):
    cpu_tick = clock_info["cpu_tick"]
    mem_tick = clock_info["mem_tick"]
    tck_ns = clock_info["tck_ns"]
    target_str = (
        f" target={target_time} ticks ({target_time * tck_ns / 1e6:.4f} ms)"
        if target_time is not None
        else ""
    )
    print(
        f"[CLOCK]{label} speed={clock_info['speed']} tCK={tck_ns}ns "
        f"dram={clock_info['dram_freq_ghz']:.2f}GHz cpu={clock_info['cpu_freq_ghz']:.2f}GHz "
        f"ratio={cpu_tick}:{mem_tick}{target_str}"
    )
    if cpu_tick != mem_tick:
        print(
            f"[WARNING] Non-1:1 clock ratio (cpu_tick={cpu_tick}, mem_tick={mem_tick}): "
            f"Host IPC uses cpu_cycles while BW and QoS use dram_cycles * tCK."
        )


def parse_stats(stats_file):
    stats = {}
    with open(stats_file, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            parts = s.split("#")[0].split()
            if len(parts) < 2:
                continue
            key, val_str = parts[0], parts[1]
            try:
                if "." in val_str or "e" in val_str.lower():
                    stats[key] = float(val_str)
                else:
                    stats[key] = int(val_str)
            except ValueError:
                stats[key] = val_str
    return stats


def analyze_stats(stats, target_time, num_cores=16, num_channels=4, tck_ns=None, pim_only_completion=None):
    cpu_cycles = stats.get("ramulator.cpu_cycles", 0)
    dram_cycles = stats.get("ramulator.dram_cycles", 0)
    core_ipcs = []
    total_insts = 0
    for c in range(num_cores):
        insts = stats.get(f"ramulator.cpu_instructions_core_{c}", 0)
        total_insts += insts
        core_ipcs.append(insts / float(cpu_cycles) if cpu_cycles > 0 else 0.0)
    agg_ipc = total_insts / float(cpu_cycles) if cpu_cycles > 0 else 0.0

    channels = []
    pim_reqs = 0
    pim_bytes = 0
    host_bytes = 0
    host_reqs = 0
    total_preas = 0
    total_refresh_preas = 0
    ch_bws = []
    ch_hlat_sums, ch_hlat_cnts, ch_hlat_avgs = [], [], []
    ch_plat_sums, ch_plat_cnts, ch_plat_avgs = [], [], []
    ch_pexec_sums, ch_pexec_avgs = [], []

    if tck_ns is not None and tck_ns > 0:
        eff_tck_ns = float(tck_ns)
        freq_ghz = 1.0 / eff_tck_ns
    else:
        peak_bw_gbps = float(stats.get("ramulator.maximum_bandwidth", 51200000000)) / 1e9
        freq_ghz = peak_bw_gbps / (num_channels * 4.0) if num_channels > 0 else 3.2
        eff_tck_ns = 1.0 / freq_ghz if freq_ghz > 0 else 0.3125

    for ch in range(num_channels):
        c_req = stats.get(f"ramulator.pim_requests_served_{ch}", 0)
        c_bytes = stats.get(f"ramulator.pim_transaction_bytes_{ch}", 0)
        c_rbytes = stats.get(f"ramulator.read_transaction_bytes_{ch}", 0)
        c_wbytes = stats.get(f"ramulator.write_transaction_bytes_{ch}", 0)
        c_hbytes = c_rbytes + c_wbytes
        c_hits = stats.get(f"ramulator.pim_row_hits_{ch}", 0)
        c_misses = stats.get(f"ramulator.pim_row_misses_{ch}", 0)
        c_conflicts = stats.get(f"ramulator.pim_row_conflicts_{ch}", 0)
        c_host = stats.get(f"ramulator.host_requests_served_{ch}", 0)
        c_prea = stats.get(f"ramulator.prea_count_{ch}", 0)
        c_ref_prea = stats.get(f"ramulator.refresh_prea_count_{ch}", 0)

        h_sum = stats.get(f"ramulator.read_latency_sum_{ch}", 0)
        h_cnt = stats.get(f"ramulator.host_read_lat_count_{ch}", 0)
        h_avg = (h_sum / float(h_cnt)) if h_cnt > 0 else float(stats.get(f"ramulator.read_latency_avg_{ch}", 0.0))
        p_sum = stats.get(f"ramulator.pim_latency_sum_{ch}", 0)
        p_cnt = stats.get(f"ramulator.pim_read_lat_count_{ch}", 0)
        p_avg = (p_sum / float(p_cnt)) if p_cnt > 0 else float(stats.get(f"ramulator.pim_latency_avg_{ch}", 0.0))
        pexec_sum = stats.get(f"ramulator.pim_exec_latency_sum_{ch}", 0)
        pexec_avg = (pexec_sum / float(p_cnt)) if p_cnt > 0 else float(stats.get(f"ramulator.pim_exec_latency_avg_{ch}", 0.0))

        ch_bw = (c_bytes / float(dram_cycles)) * freq_ghz if dram_cycles > 0 else 0.0
        ch_hbw = (c_hbytes / float(dram_cycles)) * freq_ghz if dram_cycles > 0 else 0.0
        tot_acc = c_hits + c_misses + c_conflicts
        hit_rate = (c_hits / float(tot_acc) * 100.0) if tot_acc > 0 else 0.0

        pim_reqs += c_req
        pim_bytes += c_bytes
        host_bytes += c_hbytes
        host_reqs += c_host
        total_preas += c_prea
        total_refresh_preas += c_ref_prea
        ch_bws.append(ch_bw)
        ch_hlat_sums.append(h_sum); ch_hlat_cnts.append(h_cnt); ch_hlat_avgs.append(h_avg)
        ch_plat_sums.append(p_sum); ch_plat_cnts.append(p_cnt); ch_plat_avgs.append(p_avg)
        ch_pexec_sums.append(pexec_sum); ch_pexec_avgs.append(pexec_avg)
        channels.append(
            {
                "channel": ch,
                "pim_requests": c_req,
                "host_requests": c_host,
                "prea_count": c_prea,
                "refresh_prea_count": c_ref_prea,
                "host_bw_gbps": round(ch_hbw, 4),
                "pim_bw_gbps": round(ch_bw, 4),
                "host_lat_ns": round(h_avg * eff_tck_ns, 2),
                "pim_lat_ns": round(p_avg * eff_tck_ns, 2),
                "pim_exec_lat_ns": round(pexec_avg * eff_tck_ns, 2),
                "pim_row_hits": c_hits,
                "pim_row_misses": c_misses,
                "pim_row_conflicts": c_conflicts,
                "pim_hit_rate_pct": round(hit_rate, 2),
            }
        )

    pim_rpc = pim_reqs / float(dram_cycles) if dram_cycles > 0 else 0.0
    pim_bw_gbps = (pim_bytes / float(dram_cycles)) * freq_ghz if dram_cycles > 0 else 0.0
    host_bw_gbps = (host_bytes / float(dram_cycles)) * freq_ghz if dram_cycles > 0 else 0.0
    tot_hcnt = sum(ch_hlat_cnts)
    host_lat_cyc = (sum(ch_hlat_sums) / float(tot_hcnt)) if tot_hcnt > 0 else (sum(v for v in ch_hlat_avgs if v > 0) / max(1, sum(1 for v in ch_hlat_avgs if v > 0)))
    tot_pcnt = sum(ch_plat_cnts)
    pim_lat_cyc = (sum(ch_plat_sums) / float(tot_pcnt)) if tot_pcnt > 0 else (sum(v for v in ch_plat_avgs if v > 0) / max(1, sum(1 for v in ch_plat_avgs if v > 0)))
    pim_exec_lat_cyc = (sum(ch_pexec_sums) / float(tot_pcnt)) if tot_pcnt > 0 else (sum(v for v in ch_pexec_avgs if v > 0) / max(1, sum(1 for v in ch_pexec_avgs if v > 0)))
    host_lat_ns = host_lat_cyc * eff_tck_ns
    pim_lat_ns = pim_lat_cyc * eff_tck_ns
    pim_exec_lat_ns = pim_exec_lat_cyc * eff_tck_ns
    if num_channels > 1 and pim_reqs > 0:
        mean_bw = pim_bw_gbps / num_channels
        ch_bw_stddev = math.sqrt(sum((b - mean_bw) ** 2 for b in ch_bws) / num_channels)
    else:
        ch_bw_stddev = 0.0

    ch_start_ticks = [stats.get(f"ramulator.pim_start_ticks_{ch}", 0) for ch in range(num_channels)]
    pos_starts = [t for t in ch_start_ticks if t > 0]
    pim_start = min(pos_starts) if pos_starts else 0
    ch_done_ticks = [stats.get(f"ramulator.pim_done_ticks_{ch}", 0) for ch in range(num_channels)]
    ch_completed = [stats.get(f"ramulator.pim_completed_{ch}", 0) for ch in range(num_channels)]
    pim_completion = max(ch_done_ticks) if ch_done_ticks else 0
    active_pim_bw_gbps = (pim_bytes / float(pim_completion)) * freq_ghz if pim_completion > 0 else 0.0
    all_pim_completed = bool(ch_completed) and all(c == 1 for c in ch_completed)
    completion_over_target = (pim_completion / float(target_time)) if target_time > 0 else 0.0
    deadline_miss = (not all_pim_completed) or (pim_completion > target_time)
    pim_slowdown = (
        (pim_completion / float(pim_only_completion))
        if (pim_only_completion is not None and pim_only_completion > 0)
        else None
    )
    addr_overflows = stats.get("ramulator.addr_overflow_requests", 0)
    avg_q_len = float(stats.get("ramulator.in_queue_req_num_avg", 0.0))
    queue_capacity = 128 * max(1, num_channels)
    queue_util_pct = (avg_q_len / float(queue_capacity)) * 100.0

    return {
        "cpu_cycles": cpu_cycles,
        "dram_cycles": dram_cycles,
        "total_insts": total_insts,
        "agg_ipc": agg_ipc,
        "core_ipcs": core_ipcs,
        "pim_reqs": pim_reqs,
        "pim_bytes": pim_bytes,
        "pim_rpc": pim_rpc,
        "host_bw_gbps": host_bw_gbps,
        "pim_bw_gbps": pim_bw_gbps,
        "active_pim_bw_gbps": active_pim_bw_gbps,
        "host_lat_ns": host_lat_ns,
        "pim_lat_ns": pim_lat_ns,
        "pim_exec_lat_ns": pim_exec_lat_ns,
        "host_reqs": host_reqs,
        "total_preas": total_preas,
        "total_refresh_preas": total_refresh_preas,
        "ch_bw_stddev": ch_bw_stddev,
        "pim_start": pim_start,
        "pim_completion": pim_completion,
        "all_pim_completed": all_pim_completed,
        "completion_over_target": completion_over_target,
        "deadline_miss": deadline_miss,
        "pim_slowdown": pim_slowdown,
        "addr_overflows": addr_overflows,
        "avg_queue_len": avg_q_len,
        "queue_util_pct": queue_util_pct,
        "channels": channels,
    }


def append_results_log(log_csv_path, row):
    os.makedirs(os.path.dirname(os.path.abspath(log_csv_path)), exist_ok=True)
    exists = os.path.exists(log_csv_path) and os.path.getsize(log_csv_path) > 0
    if exists:
        with open(log_csv_path, "r", newline="") as f:
            reader = csv.DictReader(f)
            existing_fields = reader.fieldnames or []
            existing_rows = list(reader) if existing_fields != RESULTS_LOG_FIELDS else None
        if existing_rows is not None:
            with open(log_csv_path, "w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=RESULTS_LOG_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for prev in existing_rows:
                    migrated = {field: prev.get(field, "") for field in RESULTS_LOG_FIELDS}
                    writer.writerow(migrated)
                writer.writerow(row)
            return
    with open(log_csv_path, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=RESULTS_LOG_FIELDS)
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def run_pim_only_reference(args, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    cfg_path = os.path.join(out_dir, "run.cfg")
    stats_path = os.path.join(out_dir, "run.stats")
    stdout_path = os.path.join(out_dir, "run_stdout.log")
    idle_trace = os.path.join(out_dir, "idle_host.trace")
    with open(idle_trace, "w") as f:
        f.write("1000000000 0\n")

    overrides = {
        "pim_work": str(args.pim_work),
        "pim_target_time": str(args.target_time),
        "blc_lambda": str(args.blc_lambda),
        "n_limit": str(args.N),
        "p_limit": str(args.P),
    }
    if args.addr_map_fix is not None:
        overrides["addr_map_fix"] = args.addr_map_fix
    for kv in args.extra_sets:
        if "=" not in kv:
            raise ValueError(f"--set expects KEY=VAL, got: {kv}")
        k, v = kv.split("=", 1)
        overrides[k.strip()] = v.strip()
    overrides["pim"] = "true"
    overrides["pim_only"] = "on"
    overrides["scheduling_policy"] = "FR-FCFS"

    eff_target_time = int(overrides["pim_target_time"])
    num_channels = int(overrides.get("channels", read_cfg_value(args.base_cfg, "channels", "4")))
    build_config(args.base_cfg, cfg_path, overrides)
    run_clk = read_cfg_clock(cfg_path)
    print_clock_banner(run_clk, target_time=eff_target_time, label=" suite=pim_only policy=FR-FCFS")

    stage_dir = tempfile.mkdtemp(prefix="compass_pim_only_")
    try:
        os.makedirs(os.path.join(stage_dir, "results"), exist_ok=True)
        staged_bin = os.path.join(stage_dir, "ramulator_bin")
        shutil.copy2(args.binary, staged_bin)
        os.chmod(staged_bin, 0o755)
        cmd = [staged_bin, cfg_path, "--mode=cpu", "--stats", stats_path, idle_trace]
        proc = subprocess.run(
            cmd, cwd=stage_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        )
        with open(stdout_path, "w") as f:
            f.write(proc.stdout)
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)

    if proc.returncode != 0 or not os.path.exists(stats_path):
        print(f"[FAIL] pim_only reference rc={proc.returncode} log={stdout_path}", file=sys.stderr)
        sys.exit(1)

    m = analyze_stats(
        parse_stats(stats_path),
        target_time=eff_target_time,
        num_cores=1,
        num_channels=num_channels,
        tck_ns=run_clk["tck_ns"],
    )
    print(f"[PIM-ONLY] pim_completion={m['pim_completion']} ticks, all_completed={m['all_pim_completed']}")
    return stats_path


def run_single(
    policy,
    suite_label,
    traces,
    args,
    out_dir,
    log_file,
    baseline_stats_path=None,
    frfcfs_stats_path=None,
    pim_only_stats_path=None,
):
    is_baseline = policy == "BASELINE"
    pim_flag = args.pim if args.pim is not None else ("false" if is_baseline else "true")
    eff_policy = "FR-FCFS" if is_baseline else policy
    eff_work = 0 if pim_flag == "false" else args.pim_work

    overrides = {
        "pim": pim_flag,
        "scheduling_policy": eff_policy,
        "pim_work": str(eff_work),
        "pim_target_time": str(args.target_time),
        "blc_lambda": str(args.blc_lambda),
        "n_limit": str(args.N),
        "p_limit": str(args.P),
    }
    if args.n_min is not None:
        overrides["n_min"] = str(args.n_min)
    if args.n_max is not None:
        overrides["n_max"] = str(args.n_max)
    if args.blc_step is not None:
        overrides["blc_step"] = str(args.blc_step)
    if args.addr_map_fix is not None:
        overrides["addr_map_fix"] = args.addr_map_fix

    for kv in args.extra_sets:
        if "=" not in kv:
            raise ValueError(f"--set expects KEY=VAL, got: {kv}")
        k, v = kv.split("=", 1)
        overrides[k.strip()] = v.strip()

    eff_target_time = int(overrides["pim_target_time"])
    num_channels = int(overrides.get("channels", read_cfg_value(args.base_cfg, "channels", "4")))
    num_cores = len(traces)

    os.makedirs(out_dir, exist_ok=True)
    cfg_path = os.path.join(out_dir, "run.cfg")
    stats_path = os.path.join(out_dir, "run.stats")
    stdout_path = os.path.join(out_dir, "run_stdout.log")
    traces_manifest = os.path.join(out_dir, "traces_used.txt")

    build_config(args.base_cfg, cfg_path, overrides)
    run_clk = read_cfg_clock(cfg_path)
    with open(traces_manifest, "w") as f:
        for idx, t in enumerate(traces):
            f.write(f"core{idx}: {t}\n")

    if args.dry_run:
        print_clock_banner(run_clk, target_time=eff_target_time, label=f" suite={suite_label} policy={policy}")
        print(f"[DRY-RUN] suite={suite_label} policy={policy} traces={num_cores} cfg={cfg_path}")
        print(f"[DRY-RUN] cmd: {args.binary} {cfg_path} --mode=cpu --stats {stats_path} <{num_cores} traces>")
        return None, stats_path

    print_clock_banner(run_clk, target_time=eff_target_time, label=f" suite={suite_label} policy={policy}")

    stage_dir = tempfile.mkdtemp(prefix="compass_run_")
    try:
        os.makedirs(os.path.join(stage_dir, "results"), exist_ok=True)
        staged_bin = os.path.join(stage_dir, "ramulator_bin")
        shutil.copy2(args.binary, staged_bin)
        os.chmod(staged_bin, 0o755)

        cmd = [staged_bin, cfg_path, "--mode=cpu", "--stats", stats_path] + traces
        proc = subprocess.run(
            cmd, cwd=stage_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        )
        with open(stdout_path, "w") as f:
            f.write(proc.stdout)

        for tl in glob.glob(os.path.join(stage_dir, "results", "*.csv")):
            shutil.copy2(tl, os.path.join(out_dir, os.path.basename(tl)))
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)

    git_commit, git_tag = get_git_info(COMPASS_DIR)
    ts_ist = ist_now_str()

    if proc.returncode != 0 or not os.path.exists(stats_path):
        print(f"[FAIL] suite={suite_label} policy={policy} rc={proc.returncode} log={stdout_path}", file=sys.stderr)
        fail_row = {
            "timestamp_ist": ts_ist,
            "git_commit": git_commit,
            "git_tag": git_tag,
            "suite": suite_label,
            "policy": policy,
            "config_summary": os.path.basename(args.base_cfg),
            "N": args.N,
            "P": args.P,
            "pim_work": eff_work,
            "pim_target_time": eff_target_time,
            "host_ipc": "",
            "slowdown_pct": "",
            "weighted_speedup": "",
            "host_bw_gbps": "",
            "pim_bw_gbps": "",
            "active_pim_bw_gbps": "",
            "host_lat_ns": "",
            "pim_lat_ns": "",
            "pim_speedup": "",
            "prea_commands": "",
            "pim_start_ticks": "",
            "pim_completion": "",
            "completion_over_target": "",
            "deadline_miss": "",
            "pim_slowdown": "",
            "ch_bw_stddev": "",
            "total_cycles": "",
            "status": f"FAILED(rc={proc.returncode})",
            "stats_path": os.path.relpath(stats_path, SCRIPT_DIR),
            "surprises_notes": args.surprises,
        }
        if args.log:
            append_results_log(log_file, fail_row)
        return fail_row, stats_path

    pim_only_completion = None
    if pim_only_stats_path and os.path.exists(pim_only_stats_path) and pim_flag != "false":
        pm = analyze_stats(
            parse_stats(pim_only_stats_path),
            target_time=eff_target_time,
            num_cores=1,
            num_channels=num_channels,
            tck_ns=run_clk["tck_ns"],
        )
        pim_only_completion = pm["pim_completion"]

    stats = parse_stats(stats_path)
    m = analyze_stats(
        stats,
        target_time=eff_target_time,
        num_cores=num_cores,
        num_channels=num_channels,
        tck_ns=run_clk["tck_ns"],
        pim_only_completion=pim_only_completion,
    )

    slowdown_pct = 0.0 if pim_flag == "false" else None
    wspeedup = 1.0 if pim_flag == "false" else None
    pim_speedup = None

    if baseline_stats_path and os.path.exists(baseline_stats_path) and pim_flag != "false":
        bm = analyze_stats(
            parse_stats(baseline_stats_path),
            target_time=eff_target_time,
            num_cores=num_cores,
            num_channels=num_channels,
            tck_ns=run_clk["tck_ns"],
        )
        if bm["agg_ipc"] > 0:
            slowdown_pct = (1.0 - (m["agg_ipc"] / bm["agg_ipc"])) * 100.0
        valid = [
            m["core_ipcs"][c] / bm["core_ipcs"][c]
            for c in range(num_cores)
            if c < len(bm["core_ipcs"]) and bm["core_ipcs"][c] > 0
        ]
        if valid:
            wspeedup = sum(valid) / float(len(valid))

    if frfcfs_stats_path and os.path.exists(frfcfs_stats_path) and pim_flag != "false":
        fm = analyze_stats(
            parse_stats(frfcfs_stats_path),
            target_time=eff_target_time,
            num_cores=num_cores,
            num_channels=num_channels,
            tck_ns=run_clk["tck_ns"],
        )
        if fm["pim_rpc"] > 0:
            pim_speedup = m["pim_rpc"] / fm["pim_rpc"]

    row = {
        "timestamp_ist": ts_ist,
        "git_commit": git_commit,
        "git_tag": git_tag,
        "suite": suite_label,
        "policy": policy,
        "config_summary": (
            f"{os.path.basename(args.base_cfg)} cores={num_cores} pim={pim_flag} "
            f"lambda={args.blc_lambda} clk={run_clk['cpu_tick']}:{run_clk['mem_tick']}"
        ),
        "N": args.N,
        "P": args.P,
        "pim_work": eff_work,
        "pim_target_time": eff_target_time,
        "host_ipc": f"{m['agg_ipc']:.4f}",
        "slowdown_pct": f"{slowdown_pct:.2f}" if slowdown_pct is not None else "N/A",
        "weighted_speedup": f"{wspeedup:.4f}" if wspeedup is not None else "N/A",
        "host_bw_gbps": f"{m['host_bw_gbps']:.3f}",
        "pim_bw_gbps": f"{m['pim_bw_gbps']:.3f}" if pim_flag != "false" else "N/A",
        "active_pim_bw_gbps": f"{m['active_pim_bw_gbps']:.3f}" if pim_flag != "false" else "N/A",
        "host_lat_ns": f"{m['host_lat_ns']:.2f}",
        "pim_lat_ns": f"{m['pim_lat_ns']:.2f}" if pim_flag != "false" else "N/A",
        "pim_exec_lat_ns": f"{m['pim_exec_lat_ns']:.2f}" if pim_flag != "false" else "N/A",
        "pim_speedup": (
            f"{pim_speedup:.2f}"
            if pim_speedup is not None
            else ("N/A" if pim_flag == "false" else "1.00" if eff_policy == "FR-FCFS" else "N/A")
        ),
        "prea_commands": m["total_preas"],
        "refresh_preas": m["total_refresh_preas"],
        "pim_start_ticks": m["pim_start"] if pim_flag != "false" else "N/A",
        "pim_completion": m["pim_completion"] if pim_flag != "false" else "N/A",
        "completion_over_target": f"{m['completion_over_target']:.4f}" if pim_flag != "false" else "N/A",
        "deadline_miss": str(m["deadline_miss"]) if pim_flag != "false" else "N/A",
        "pim_slowdown": (
            f"{m['pim_slowdown']:.4f}"
            if (pim_flag != "false" and m["pim_slowdown"] is not None)
            else "N/A"
        ),
        "ch_bw_stddev": f"{m['ch_bw_stddev']:.4f}",
        "total_cycles": m["cpu_cycles"],
        "status": "OK",
        "stats_path": os.path.relpath(stats_path, SCRIPT_DIR),
        "surprises_notes": args.surprises,
    }

    run_csv = os.path.join(out_dir, "run_metrics.csv")
    with open(run_csv, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=RESULTS_LOG_FIELDS)
        writer.writeheader()
        writer.writerow(row)

    ch_csv = os.path.join(out_dir, "channel_metrics.csv")
    with open(ch_csv, "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "channel",
                "pim_requests",
                "host_requests",
                "prea_count",
                "refresh_prea_count",
                "host_bw_gbps",
                "pim_bw_gbps",
                "host_lat_ns",
                "pim_lat_ns",
                "pim_exec_lat_ns",
                "pim_row_hits",
                "pim_row_misses",
                "pim_row_conflicts",
                "pim_hit_rate_pct",
            ],
        )
        writer.writeheader()
        writer.writerows(m["channels"])

    if args.log:
        append_results_log(log_file, row)

    print(
        f"[OK] suite={suite_label} policy={policy} cores={num_cores} IPC={row['host_ipc']} "
        f"slowdown={row['slowdown_pct']} WS={row['weighted_speedup']} "
        f"Host_BW={row['host_bw_gbps']} Q_util={m['queue_util_pct']:.2f}% "
        f"PIM_BW={row['pim_bw_gbps']} PREA={row['prea_commands']} "
        f"PIM_comp={row['pim_completion']} Comp/T={row['completion_over_target']} "
        f"Miss={row['deadline_miss']} PIM_slow={row['pim_slowdown']} "
        f"cycles={row['total_cycles']} overflow={m['addr_overflows']}"
    )
    return row, stats_path


def print_trace_inventory():
    cat = discover_all_traces()
    print(f"SPEC CPU2006 traces ({len(cat['spec2006'])}):")
    for idx, p in enumerate(cat["spec2006"]):
        print(f"  [{idx:02d}] {os.path.basename(p)} -> {p}")
    print(f"\nSPEC CPU2026 traces ({len(cat['spec2026'])}):")
    for idx, p in enumerate(cat["spec2026"]):
        print(f"  [{idx:02d}] {os.path.basename(p)} -> {p}")
    mixes = build_16core_mixes(cat["spec2026"], cores=16)
    print(f"\nSPEC CPU2026 16-core mixes ({len(mixes)}):")
    for m_idx, mx in enumerate(mixes):
        print(f"  Mix {m_idx}: {[os.path.basename(p).replace('.trace', '') for p in mx]}")
    print(f"\nSample traces ({len(cat['samples'])}):")
    for p in cat["samples"]:
        print(f"  {os.path.basename(p)} -> {p}")


def print_mix_inventory():
    mix_cat = discover_mixes()
    print(f"Defined host mixes ({len(mix_cat)} in {DEFAULT_MIXES_DIR}):")
    for _, (mix_id, cfg_path) in mix_cat.items():
        intensity = read_cfg_value(cfg_path, "intensity", "?")
        scope = read_cfg_value(cfg_path, "suite_scope", "?")
        cores = [read_cfg_value(cfg_path, f"core_{c}", "") for c in range(16)]
        cores = [x for x in cores if x]
        print(f"  {mix_id:<8} [{intensity:<6}, {scope:<8}, {len(cores)} cores] -> {os.path.relpath(cfg_path, COMPASS_DIR)}")


def main():
    parser = argparse.ArgumentParser(
        description="ComPASS one-command experiment runner across SPEC2006, SPEC2026, host mixes, and custom traces."
    )
    parser.add_argument("--list-traces", action="store_true", help="List all available traces and mixes, then exit")
    parser.add_argument("--list-mixes", action="store_true", help="List defined mixes/*.cfg host mixes, then exit")
    parser.add_argument(
        "--policy",
        default="AT_BLC",
        help="BASELINE, FR-FCFS, BATCH, ST_BLC, AT_BLC, E_BLC, or ALL (default: AT_BLC)",
    )
    parser.add_argument(
        "--suite",
        choices=["spec2006", "spec2026", "all", "custom"],
        default="spec2006",
        help="Benchmark suite: spec2006 (16), spec2026 (26 across 2 mixes), all (both), or custom",
    )
    parser.add_argument(
        "--mix-idx",
        default="all",
        help="For spec2026: 0, 1, or 'all' (default: all, covering all 26 traces)",
    )
    parser.add_argument(
        "--mix",
        nargs="+",
        default=None,
        help="Host mix ID(s) in experiment/mixes/ (e.g. LOW-1, MED-1, HI-1, ALL) or .cfg path",
    )
    parser.add_argument("--trace-dir", default=None, help="Custom directory of *.trace files")
    parser.add_argument("--trace-names", nargs="+", default=None, help="Trace name/substring lookup across all suites")
    parser.add_argument("--traces", nargs="+", default=None, help="Explicit trace file paths")
    parser.add_argument("--base-cfg", default=DEFAULT_BASE_CFG, help="Base .cfg file")
    parser.add_argument("--binary", default=DEFAULT_BIN, help="Path to ramulator binary")
    parser.add_argument("--out-dir", default=None, help="Output directory (default: ComPASS/experiment/runs/<ts>_...)")
    parser.add_argument("--pim", choices=["true", "false"], default=None)
    parser.add_argument("--pim-work", type=int, default=65536)
    parser.add_argument("--target-time", type=int, default=None, help="Override pim_target_time from base .cfg")
    parser.add_argument("--blc-lambda", type=float, default=0.01)
    parser.add_argument("--N", type=int, default=64, help="n_limit / N_limit")
    parser.add_argument("--P", type=int, default=64, help="p_limit / P_limit")
    parser.add_argument("--n-min", type=int, default=None, help="Override n_min")
    parser.add_argument("--n-max", type=int, default=None, help="Override n_max")
    parser.add_argument("--blc-step", type=int, default=None, help="Override blc_step")
    parser.add_argument("--addr-map-fix", choices=["on", "off"], default=None)
    parser.add_argument("--set", dest="extra_sets", action="append", default=[], metavar="K=V")
    parser.add_argument("--baseline-stats", default=None, help="Host-only .stats for slowdown/WS")
    parser.add_argument("--frfcfs-stats", default=None, help="FR-FCFS .stats for PIM speedup")
    parser.add_argument("--pim-only-stats", default=None, help="PIM-only .stats for pim_slowdown")
    parser.add_argument("--log", action="store_true", help="Append run rows to results_log.csv")
    parser.add_argument("--log-file", default=DEFAULT_LOG_CSV, help="Shared results log CSV path")
    parser.add_argument("--surprises", default="", help="Notes/surprises for results_log.csv")
    parser.add_argument("--dry-run", action="store_true", help="Write configs and print commands without running")
    args = parser.parse_args()

    if args.list_traces:
        print_trace_inventory()
        return
    if args.list_mixes:
        print_mix_inventory()
        return

    if not os.path.exists(args.binary) and not args.dry_run:
        print(f"Error: Ramulator binary not found at {args.binary}. Build it first.", file=sys.stderr)
        sys.exit(1)

    if args.target_time is None:
        args.target_time = int(read_cfg_value(args.base_cfg, "pim_target_time", "1150000"))

    norm_pol = normalize_policy(args.policy)
    policies = ALL_POLICIES if norm_pol == "ALL" else [norm_pol]
    jobs = resolve_suite_jobs(args)

    run_scope = (
        "mixes"
        if args.mix
        else args.suite
    )
    ts_tag = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    batch_dir = os.path.abspath(
        args.out_dir
        or os.path.join(DEFAULT_RUNS_ROOT, f"{ts_tag}_{run_scope}_{norm_pol.lower()}")
    )
    log_file = os.path.abspath(args.log_file)
    all_rows = []
    single_run = len(jobs) == 1 and len(policies) == 1

    explicit_pim_only = any(
        kv.replace(" ", "").lower() in ("pim_only=on", "pim_only=true", "pim_only=1")
        for kv in args.extra_sets
    )
    pim_only_stats = args.pim_only_stats
    needs_pim_only = (
        pim_only_stats is None
        and args.pim != "false"
        and not explicit_pim_only
        and any(p != "BASELINE" for p in policies)
        and not args.dry_run
    )
    if needs_pim_only:
        pim_only_stats = run_pim_only_reference(args, os.path.join(batch_dir, "pim_only_ref"))

    for suite_label, traces in jobs:
        base_stats = args.baseline_stats
        fr_stats = args.frfcfs_stats
        for pol in policies:
            run_out = batch_dir if single_run else os.path.join(batch_dir, suite_label, pol.lower())
            row, stats_path = run_single(
                policy=pol,
                suite_label=suite_label,
                traces=traces,
                args=args,
                out_dir=run_out,
                log_file=log_file,
                baseline_stats_path=base_stats,
                frfcfs_stats_path=fr_stats,
                pim_only_stats_path=pim_only_stats,
            )
            if row is not None:
                all_rows.append(row)
                if row["status"] != "OK":
                    sys.exit(1)
                if pol == "BASELINE" and base_stats is None:
                    base_stats = stats_path
                elif pol == "FR-FCFS" and fr_stats is None:
                    fr_stats = stats_path

    if not single_run and all_rows:
        summary_csv = os.path.join(batch_dir, "batch_summary.csv")
        with open(summary_csv, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=RESULTS_LOG_FIELDS)
            writer.writeheader()
            writer.writerows(all_rows)
        print(f"[SUMMARY] Wrote {len(all_rows)} runs to {summary_csv}")


if __name__ == "__main__":
    main()
