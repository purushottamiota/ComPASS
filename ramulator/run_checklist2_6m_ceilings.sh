#!/usr/bin/env bash
set -euo pipefail

# Checklist #2: 6M-matched AT-BLC P=128 and P=256 ceiling baselines on seed0
# for loose targets (2.15x and 3.0x) across both SPEC CPU2006 and SPEC CPU2026.
#
# Runs ./ramulator directly from the committed exp_atblc.cfg (with p_limit set
# to 128 or 256, n_limit=64, pim_scope=channel) so it does NOT depend on
# .gitignore'd _stats/exp_pim_only.stats files. Computes slowdown/fairness
# against the committed Baseline rows in per_core_time_to_limit.csv.

SEED="${SEED:-0}"
SUITES="${SUITES:-spec2006 spec2026}"
MULTS="${MULTS:-2.15 3.0}"
PS="${PS:-128 256}"
N_LIMIT="${N_LIMIT:-64}"
MAX_SLOTS="${MAX_SLOTS:-2}"
SKIP_BUILD="${SKIP_BUILD:-1}"
export PYTHONDONTWRITEBYTECODE=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ "$SKIP_BUILD" != "1" ]; then
  NPROC="$(nproc 2>/dev/null || getconf _NPROCESSORS_ONLN 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)"
  make -j"$NPROC"
fi

python3 - "$SEED" "$SUITES" "$MULTS" "$PS" "$N_LIMIT" "$MAX_SLOTS" "$SCRIPT_DIR" <<'PYEOF'
import csv
import glob
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime

sys.path.insert(0, sys.argv[7])
import evaluate_policies as ep

seed = int(sys.argv[1])
suites = sys.argv[2].split()
mults = sys.argv[3].split()
ps = [int(x) for x in sys.argv[4].split()]
n_limit = int(sys.argv[5])
max_slots = max(1, int(sys.argv[6]))
ram_dir = sys.argv[7]

SPEC2006_NAMES = [
    "core0_mcf.trace", "core1_lbm.trace", "core2_milc.trace", "core3_leslie3d.trace",
    "core4_soplex.trace", "core5_gemsfdtd.trace", "core6_libquantum.trace", "core7_omnetpp.trace",
    "core8_bzip2.trace", "core9_zeusmp.trace", "core10_gromacs.trace", "core11_cactusadm.trace",
    "core12_hmmer.trace", "core13_sjeng.trace", "core14_h264ref.trace", "core15_xalancbmk.trace",
]


def load_traces_and_mixes(suite):
    if suite == "spec2026":
        tdir = os.path.join(ram_dir, "cputraces", "spec2026_traces")
        traces = sorted(glob.glob(os.path.join(tdir, "*.trace")))
        return ep.build_trace_mixes(traces, cores=16)
    tdir = os.path.join(ram_dir, "cputraces", "16core_traces")
    return [[os.path.join(tdir, n) for n in SPEC2006_NAMES]]


def patch_cfg(src_cfg, dst_cfg, n_lim, p_lim, expected_seed):
    with open(src_cfg, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    out = []
    seen = set()
    for line in lines:
        s = line.strip()
        if s.startswith("n_limit =") or s.startswith("n_limit="):
            out.append(f"n_limit = {n_lim}")
            seen.add("n_limit")
        elif s.startswith("p_limit =") or s.startswith("p_limit="):
            out.append(f"p_limit = {p_lim}")
            seen.add("p_limit")
        elif s.startswith("pim_scope =") or s.startswith("pim_scope="):
            out.append("pim_scope = channel")
            seen.add("pim_scope")
        elif s.startswith("random_seed =") or s.startswith("random_seed="):
            out.append(f"random_seed = {expected_seed}")
            seen.add("random_seed")
        else:
            out.append(line)
    if "n_limit" not in seen:
        out.append(f"n_limit = {n_lim}")
    if "p_limit" not in seen:
        out.append(f"p_limit = {p_lim}")
    if "pim_scope" not in seen:
        out.append("pim_scope = channel")
    if "random_seed" not in seen:
        out.append(f"random_seed = {expected_seed}")
    with open(dst_cfg, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def read_baseline_cores(bdir):
    out = {}
    p = os.path.join(bdir, "_csvs", "per_core_time_to_limit.csv")
    with open(p, "r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("Key") == "baseline":
                mix = int(r["Mix"])
                core = int(r["Core"])
                out.setdefault(mix, {})[core] = {
                    "ipc": float(r["Core_IPC"]),
                    "cyc": int(float(r["Baseline_CPU_Cycles"])),
                }
    return out


def read_baseline_summary(bdir):
    p = os.path.join(bdir, "_csvs", "compass_evaluation_metrics.csv")
    with open(p, "r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("Key") == "baseline":
                return r
    return {}


def read_atblc_pim_only_and_target(bdir):
    p = os.path.join(bdir, "_csvs", "compass_evaluation_metrics.csv")
    with open(p, "r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("Key") == "atblc":
                return int(float(r["PIM_Only_Ticks"])), int(float(r["PIM_Target_Ticks"]))
    return 709928, 0


def is_complete(folder):
    mpath = os.path.join(folder, "run_manifest.json")
    cpath = os.path.join(folder, "_csvs", "compass_evaluation_metrics.csv")
    if not (os.path.exists(mpath) and os.path.exists(cpath)):
        return False
    try:
        with open(mpath, "r") as f:
            return json.load(f).get("status") == "complete"
    except Exception:
        return False


def get_git_short():
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ram_dir, text=True).strip()
    except Exception:
        return "unknown"


git_commit = get_git_short()
ram_bin = os.path.join(ram_dir, "ramulator")
log_dir = os.path.join(ram_dir, "results", f"seed{seed}", "_logs")
os.makedirs(log_dir, exist_ok=True)


def run_one_cell(suite, mult, p_lim):
    t0 = time.time()
    bdir = os.path.join(ram_dir, "results", f"seed{seed}", suite, f"target{mult}")
    out_dir = os.path.join(ram_dir, "results", f"seed{seed}", "eblc", suite, f"target{mult}", f"rerun_atblc_n{n_limit}_p{p_lim}")
    if is_complete(out_dir):
        print(f"[SKIP] {os.path.relpath(out_dir, ram_dir)} already complete", flush=True)
        return 0

    src_cfg = os.path.join(bdir, "_cfgs", "exp_atblc.cfg")
    if not os.path.exists(src_cfg):
        src_cfg = os.path.join(bdir, "_cfgs", "spec2026_exp_atblc.cfg")
    if not os.path.exists(src_cfg):
        print(f"[ERROR] Missing AT-BLC cfg in {bdir}", flush=True)
        return 1

    os.makedirs(os.path.join(out_dir, "_cfgs"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "_csvs"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "_stats"), exist_ok=True)

    dst_cfg = os.path.join(out_dir, "_cfgs", "exp_atblc.cfg")
    patch_cfg(src_cfg, dst_cfg, n_limit, p_lim, seed)

    pim_only, tgt_ticks = read_atblc_pim_only_and_target(bdir)
    if tgt_ticks <= 0:
        tgt_ticks = int(ep.read_cfg_value(dst_cfg, "pim_target_time", 0))
    base_cores = read_baseline_cores(bdir)
    base_row = read_baseline_summary(bdir)
    mixes = load_traces_and_mixes(suite)
    expected_insts = int(ep.read_cfg_value(dst_cfg, "expected_limit_insts", 6000000))

    mix_metrics = []
    per_core_rows = []
    bench_acc = {}
    all_sched_entries = []
    all_ch_durs = []

    for m_idx, traces in enumerate(mixes):
        sfx = f"_mix{m_idx}" if len(mixes) > 1 else ""
        stats_path = os.path.join(out_dir, "_stats", f"exp_atblc{sfx}.stats")
        job_logs = []
        if os.path.exists(stats_path) and os.path.getsize(stats_path) > 1000:
            for ch in range(4):
                jl_dst = os.path.join(out_dir, "_csvs", f"atblc_pim_jobs{sfx}_ch{ch}.csv")
                if os.path.exists(jl_dst):
                    job_logs.append(jl_dst)
            print(f"[REUSE-STATS] {suite}/t{mult}/P{p_lim}{sfx}", flush=True)
        else:
            stage = tempfile.mkdtemp(prefix=f"c2_{suite}_{mult}_p{p_lim}_m{m_idx}_")
            try:
                os.makedirs(os.path.join(stage, "results"), exist_ok=True)
                bin_copy = os.path.join(stage, "ram_bin")
                shutil.copy2(ram_bin, bin_copy)
                os.chmod(bin_copy, 0o755)
                cmd = [bin_copy, dst_cfg, "--mode=cpu", "--stats", stats_path] + traces
                lp = os.path.join(log_dir, f"checklist2_{suite}_t{mult}_p{p_lim}{sfx}.log")
                with open(lp, "w") as lf:
                    proc = subprocess.run(cmd, cwd=stage, stdout=lf, stderr=subprocess.STDOUT, text=True)
                if proc.returncode != 0:
                    print(f"[ERROR] Failed {suite} t={mult} P={p_lim} mix={m_idx} rc={proc.returncode} -> {lp}", flush=True)
                    return proc.returncode

                for ch in range(4):
                    for src_name in (f"pim_jobs_ch{ch}.csv", f"atblc_pim_jobs_ch{ch}.csv"):
                        jl_src = os.path.join(stage, "results", src_name)
                        if os.path.exists(jl_src):
                            jl_dst = os.path.join(out_dir, "_csvs", f"atblc_pim_jobs{sfx}_ch{ch}.csv")
                            shutil.copy2(jl_src, jl_dst)
                            job_logs.append(jl_dst)
                            break
                    tl_src = os.path.join(stage, "results", f"atblc_N_timeline_ch{ch}.csv")
                    if os.path.exists(tl_src):
                        shutil.copy2(tl_src, os.path.join(out_dir, "_csvs", f"atblc_N_timeline{sfx}_ch{ch}.csv"))
            finally:
                shutil.rmtree(stage, ignore_errors=True)

        st = ep.parse_stats(stats_path)
        res = ep.analyze_run(
            st, target_time=tgt_ticks, num_cores=16, num_channels=4,
            tck_ns=0.3125, pim_only_completion=pim_only
        )
        # Preserve exact hardware per-channel counters from .stats (avoid empty job-log fallback distortion)
        res["_stat_ch_max_job"] = [int(st.get(f"ramulator.pim_max_job_ticks_{ch}", 0)) for ch in range(4)]
        res["_stat_ch_jobs_done"] = [int(st.get(f"ramulator.pim_jobs_done_{ch}", 0)) for ch in range(4)]
        res["_stat_ch_missed"] = [int(st.get(f"ramulator.pim_missed_jobs_{ch}", 0)) for ch in range(4)]
        bc = base_cores.get(m_idx, {})
        ws_sum, hs_sum, worst_sd = 0.0, 0.0, 0.0
        base_ipc_sum = 0.0
        valid_c = 0
        for c in range(16):
            c_ipc = res["core_ipcs"][c]
            b_ipc = bc[c]["ipc"] if c in bc else 0.0
            b_cyc = bc[c]["cyc"] if c in bc else 0
            c_cyc = int(st.get(f"ramulator.cpu_instructions_core_{c}", 0) / c_ipc) if c_ipc > 0 else 0
            sd = (1.0 - c_ipc / b_ipc) * 100.0 if b_ipc > 0 else 0.0
            if b_ipc > 0:
                ratio = c_ipc / b_ipc
                ws_sum += ratio
                hs_sum += (1.0 / ratio) if ratio > 0 else 0.0
                worst_sd = max(worst_sd, sd)
                base_ipc_sum += b_ipc
                valid_c += 1
            per_core_rows.append({
                "Mix": m_idx, "Core": c, "Policy": f"Throughput Balancer (AT-BLC) [N={n_limit}, P={p_lim}]",
                "Key": "atblc", "Time_To_Limit_CPU_Cycles": c_cyc, "Baseline_CPU_Cycles": b_cyc,
                "Core_IPC": f"{c_ipc:.4f}", "Core_Slowdown_Pct": f"{sd:.2f}",
            })
            if suite == "spec2026":
                bm = os.path.basename(traces[c]).replace(".trace", "")
                b_ent = bench_acc.setdefault(bm, {"b": [], "a": []})
                b_ent["b"].append(b_ipc)
                b_ent["a"].append(c_ipc)

        agg_ipc = res["agg_ipc"]
        agg_sd = (1.0 - agg_ipc / base_ipc_sum) * 100.0 if base_ipc_sum > 0 else 0.0
        ws = ws_sum
        hs = (valid_c / hs_sum) if hs_sum > 0 else 0.0
        res["host_slowdown_pct"] = agg_sd
        res["weighted_speedup"] = ws / valid_c if valid_c > 0 else 0.0
        res["harmonic_speedup"] = hs
        res["worst_core_slowdown_pct"] = worst_sd
        mix_metrics.append(res)

        # Parse job logs for combined QoS counts
        if job_logs:
            parsed = ep._read_pim_job_logs(job_logs, 4, target_time=tgt_ticks, pim_duty_cycle=0.83, dram_cycles=res["dram_cycles"], pim_streaming=True)
            if parsed is not None:
                se, _, chd = parsed
                all_sched_entries.extend(se)
                all_ch_durs.extend(chd)

    def mean_f(k):
        vals = [float(m[k]) for m in mix_metrics if m.get(k) is not None]
        return (sum(vals) / len(vals)) if vals else 0.0

    def sum_f(k):
        return sum(float(m[k]) for m in mix_metrics if m.get(k) is not None)

    if all_sched_entries:
        sched_total = len(all_sched_entries)
        jobs_done = sum(1 for _, _, _, comp in all_sched_entries if comp)
        unfin = sched_total - jobs_done
        jobs_met = sum(1 for _, _, sd, comp in all_sched_entries if comp and sd <= tgt_ticks)
        job_qos = (100.0 * jobs_met / sched_total) if sched_total > 0 else 0.0
        ch_qos = (100.0 * sum(1 for d in all_ch_durs if d <= tgt_ticks) / len(all_ch_durs)) if all_ch_durs else job_qos
        wrst_ratio = (max((sd for _, _, sd, _ in all_sched_entries), default=0) / float(tgt_ticks)) if tgt_ticks > 0 else 0.0
        sd_sorted = sorted(sd for _, _, sd, _ in all_sched_entries)
        p95_ratio = (sd_sorted[min(len(sd_sorted) - 1, int(math.ceil(0.95 * len(sd_sorted))) - 1)] / float(tgt_ticks)) if (sd_sorted and tgt_ticks > 0) else wrst_ratio
    else:
        # Derive exact per-job & per-channel completion directly from .stats scalars
        ch_jobs_all = [j for m in mix_metrics for j in m.get("_stat_ch_jobs_done", [])]
        ch_miss_all = [x for m in mix_metrics for x in m.get("_stat_ch_missed", [])]
        ch_max_all = [x for m in mix_metrics for x in m.get("_stat_ch_max_job", [])]
        jobs_done = int(round(sum(m.get("pim_jobs_done", 0.0) for m in mix_metrics)))
        sched_total = jobs_done
        unfin = 0
        total_ch_jobs = sum(ch_jobs_all)
        total_ch_missed = sum(ch_miss_all)
        max_ch_missed = sum(max(m.get("_stat_ch_missed", [0])) for m in mix_metrics)
        jobs_met = max(0, sched_total - max_ch_missed)
        job_qos = (100.0 * jobs_met / sched_total) if sched_total > 0 else 0.0
        ch_qos = (100.0 * max(0, total_ch_jobs - total_ch_missed) / total_ch_jobs) if total_ch_jobs > 0 else job_qos
        true_max_ticks = max(ch_max_all) if ch_max_all else 0
        wrst_ratio = (true_max_ticks / float(tgt_ticks)) if tgt_ticks > 0 else 0.0
        p95_ratio = wrst_ratio
        # Also overwrite PIM_Max_Job_Ticks in mix_metrics summary below
        for m in mix_metrics:
            m["pim_max_job_ticks"] = max(m.get("_stat_ch_max_job", [0]))

    # Write compass_evaluation_metrics.csv (Baseline + AT-BLC ceiling row)
    header = list(base_row.keys())
    for req_col in ("Jobs_Completed", "Sched_Total_Jobs"):
        if req_col not in header:
            header.append(req_col)
    at_row = {k: "0" for k in header}
    at_row.update({
        "Policy": f"Throughput Balancer (AT-BLC) [N={n_limit}, P={p_lim}]",
        "Key": "atblc",
        "Host_IPC": f"{mean_f('agg_ipc'):.4f}",
        "Host_Slowdown_Pct": f"{mean_f('host_slowdown_pct'):.2f}",
        "Weighted_Speedup": f"{mean_f('weighted_speedup'):.4f}",
        "Harmonic_Speedup": f"{mean_f('harmonic_speedup'):.4f}",
        "Worst_Core_Slowdown_Pct": f"{mean_f('worst_core_slowdown_pct'):.2f}",
        "Host_BW_GBps": f"{mean_f('host_bandwidth_gbps'):.3f}",
        "Win_Host_BW_GBps": f"{mean_f('win_host_bandwidth_gbps'):.3f}",
        "PIM_Requests": f"{int(round(mean_f('pim_reqs')))}",
        "PIM_Max_Job_Ticks": f"{int(round(max(m.get('pim_max_job_ticks', 0) for m in mix_metrics)))}",
        "PIM_BW_GBps": f"{mean_f('pim_bandwidth_gbps'):.3f}",
        "Active_PIM_BW_GBps": f"{mean_f('active_pim_bw_gbps'):.3f}",
        "Host_Lat_ns": f"{mean_f('host_lat_ns'):.2f}",
        "PIM_Lat_ns": f"{mean_f('pim_lat_ns'):.2f}",
        "PIM_Exec_Lat_ns": f"{mean_f('pim_exec_lat_ns'):.2f}",
        "ACTs_Per_Host_Line": f"{mean_f('acts_per_host_line'):.3f}",
        "Host_Burst_Hit_Rate_Pct": f"{mean_f('host_burst_hit_rate'):.2f}",
        "PIM_Hit_Rate_Pct": f"{mean_f('pim_hit_rate'):.2f}",
        "ACT_Commands": f"{int(round(mean_f('total_acts')))}",
        "Useless_ACTs": f"{int(round(mean_f('total_useless_acts')))}",
        "PIM_ACT_Commands": f"{int(round(mean_f('total_pim_acts')))}",
        "PRE_Commands": f"{int(round(mean_f('total_pres')))}",
        "PREA_Commands": f"{int(round(mean_f('total_preas')))}",
        "PIM_Row_PREAs": f"{int(round(mean_f('total_pim_row_preas')))}",
        "Refresh_PREAs": f"{int(round(mean_f('total_refresh_preas')))}",
        "Mode_PREAs_Per_Job": f"{mean_f('mode_preas_per_job'):.1f}",
        "Total_PREAs_Per_Job": f"{mean_f('total_preas_per_job'):.1f}",
        "RD_Commands": f"{int(round(mean_f('total_rds')))}",
        "WR_Commands": f"{int(round(mean_f('total_wrs')))}",
        "PREA_Stall_Cycles": f"{int(round(mean_f('total_prea_stalls')))}",
        "Mean_Host_Turn_Bursts": f"{mean_f('mean_host_turn_bursts'):.2f}",
        "Mean_Host_Turn_Lines": f"{mean_f('mean_host_turn_lines'):.2f}",
        "Mean_PIM_Turn_Reqs": f"{mean_f('mean_pim_turn_reqs'):.2f}",
        "PIM_Target_Ticks": f"{tgt_ticks}",
        "PIM_Only_Ticks": f"{pim_only}",
        "Jobs_Meeting_QoS_Pct": f"{job_qos:.2f}",
        "Ch_Jobs_Meeting_QoS_Pct": f"{ch_qos:.2f}",
        "Worst_Job_Over_Target": f"{wrst_ratio:.4f}",
        "P95_Job_Over_Target": f"{p95_ratio:.4f}",
        "Jobs_Completed": f"{jobs_done}",
        "Sched_Total_Jobs": f"{sched_total}",
        "Unfinished_Expired_Jobs": f"{unfin}",
        "Missing_Job_Indices": "none" if jobs_met == sched_total else "see_job_logs",
        "Addr_Overflow_Reqs": f"{int(sum_f('addr_overflow_requests'))}",
        "Stall_Refresh": f"{int(round(mean_f('total_stall_refresh')))}",
        "Stall_PREA_RPab": f"{int(round(mean_f('total_stall_prea_rpab')))}",
        "Stall_tRAS_Drain": f"{int(round(mean_f('total_stall_tras_drain')))}",
        "Stall_QoS_BLP_Gated": f"{int(round(mean_f('total_stall_qos_blp_gated')))}",
        "Stall_Turn_Drain": f"{int(round(mean_f('total_stall_turn_drain')))}",
        "Stall_Bank_Timing": f"{int(round(mean_f('total_stall_bank_timing')))}",
        "Stall_Idle": f"{int(round(mean_f('total_stall_idle')))}",
        "Total_Cycles": f"{int(round(mean_f('cpu_cycles')))}",
        "Total_DRAM_Cycles": f"{int(round(mean_f('dram_cycles')))}",
        "Deadline_Miss": "False" if jobs_met == sched_total else "True",
        "Deadline_Miss_Count": f"{sched_total - jobs_met}",
    })

    with open(os.path.join(out_dir, "_csvs", "compass_evaluation_metrics.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header)
        w.writeheader()
        if base_row:
            w.writerow(base_row)
        w.writerow(at_row)

    with open(os.path.join(out_dir, "_csvs", "per_core_time_to_limit.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["Mix", "Core", "Policy", "Key", "Time_To_Limit_CPU_Cycles", "Baseline_CPU_Cycles", "Core_IPC", "Core_Slowdown_Pct"])
        w.writeheader()
        w.writerows(per_core_rows)

    if suite == "spec2026" and bench_acc:
        with open(os.path.join(out_dir, "_csvs", "per_benchmark_ipc.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["Benchmark", "Appearances", "Baseline_IPC", "atblc_IPC", "atblc_Slowdown_Pct"])
            w.writeheader()
            for bm in sorted(bench_acc):
                bi = sum(bench_acc[bm]["b"]) / len(bench_acc[bm]["b"])
                ai = sum(bench_acc[bm]["a"]) / len(bench_acc[bm]["a"])
                sd = (1.0 - ai / bi) * 100.0 if bi > 0 else 0.0
                w.writerow({"Benchmark": bm, "Appearances": len(bench_acc[bm]["a"]), "Baseline_IPC": f"{bi:.4f}", "atblc_IPC": f"{ai:.4f}", "atblc_Slowdown_Pct": f"{sd:.2f}"})

    with open(os.path.join(out_dir, "summary_table.txt"), "w", encoding="utf-8") as f:
        f.write(f"Checklist #2 AT-BLC 6M Ceiling Baseline | suite={suite} target={mult}x seed={seed} N={n_limit} P={p_lim}\n")
        f.write(f"Host_IPC={at_row['Host_IPC']} SD={at_row['Host_Slowdown_Pct']}% WstCore={at_row['Worst_Core_Slowdown_Pct']}% ")
        f.write(f"JobQoS={at_row['Jobs_Meeting_QoS_Pct']}% ChQoS={at_row['Ch_Jobs_Meeting_QoS_Pct']}% Wrst/Tgt={at_row['Worst_Job_Over_Target']}x ")
        f.write(f"SchedJobs={at_row['Sched_Total_Jobs']} ModePREA={at_row['PREA_Commands']} UselessACT={at_row['Useless_ACTs']} AddrOverflow={at_row['Addr_Overflow_Reqs']}\n")

    manifest = {
        "status": "complete",
        "timestamp": datetime.now().isoformat(),
        "kind": "checklist2_6m_ceiling",
        "git_commit": git_commit,
        "out_dir": out_dir,
        "baseline_dir": bdir,
        "signature": {
            "suite": suite,
            "mix": "all",
            "target_multiplier": float(mult),
            "target_time": None,
            "pim_work": None,
            "cpu_tick": 3,
            "mem_tick": 4,
            "random_seed": seed,
            "expected_limit_insts": expected_insts,
            "pim_scope": "channel",
            "n_limit": n_limit,
            "p_limit": p_lim,
            "pim_readq_cap": None,
            "include_sharedq_100": False,
            "protect_actq_banks": None,
            "include_eblc": False,
            "rerun_keys": ["atblc"],
            "eblc": None,
        },
    }
    with open(os.path.join(out_dir, "run_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"[DONE] {suite}/t{mult}/AT-BLC-P{p_lim} ({time.time() - t0:.1f}s): IPC={at_row['Host_IPC']} SD={at_row['Host_Slowdown_Pct']}% QoS={at_row['Jobs_Meeting_QoS_Pct']}% Jobs={sched_total}", flush=True)
    return 0


jobs = [(s, m, p) for s in suites for m in mults for p in ps]
print(f"=== Checklist #2: {len(jobs)} cell(s), seed={seed}, MAX_SLOTS={max_slots} ===", flush=True)
sem = threading.Semaphore(max_slots)
rcs = []
lock = threading.Lock()


def worker(s, m, p):
    try:
        with sem:
            rc = run_one_cell(s, m, p)
    except Exception as exc:
        print(f"[EXC] {s}/t{m}/P{p}: {exc}", flush=True)
        rc = 1
    with lock:
        rcs.append((f"{s}/t{m}/P{p}", rc))


ths = [threading.Thread(target=worker, args=j) for j in jobs]
for th in ths:
    th.start()
for th in ths:
    th.join()

if len(rcs) != len(jobs):
    print(f"[ERROR] Incomplete worker count: {len(rcs)}/{len(jobs)}", flush=True)
    sys.exit(1)
bad = [x for x in rcs if x[1] != 0]
if bad:
    print(f"[ERROR] Failed: {bad}", flush=True)
    sys.exit(1)
print("=== Checklist #2 complete! ===", flush=True)
PYEOF
