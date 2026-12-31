#!/usr/bin/env python3
"""
Standalone Verification Test Harness for Heterogeneous PIM (`hetero-pim`).

Modes:
  --mode unit    Runs T1-T9 lightweight verification runs (250K-600K insts)
                 under ramulator/results/hetero_pim/verify_suite/ without touching
                 seed0/1/2 or configs/hetero_pim/.
  --mode dataset Runs T10 post-hoc invariant audit across results/hetero_pim/seed{0,1,2}/
                 (use --allow-partial while Night 2 is in progress) and saves
                 results/hetero_pim/verify_suite/dataset_audit_report.md.
"""
import argparse
import csv
import glob
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT_WIN = r"c:\Users\purushottam\Desktop\memory_project"
ROOT_WSL = "/mnt/c/Users/purushottam/Desktop/memory_project"
RAM_BIN_WSL = f"{ROOT_WSL}/ramulator/ramulator"
CFG_DIR_WIN = os.path.join(ROOT_WIN, "ramulator", "configs", "hetero_pim")
SUITE_WIN = os.path.join(ROOT_WIN, "ramulator", "results", "hetero_pim", "verify_suite")
SUITE_WSL = f"{ROOT_WSL}/ramulator/results/hetero_pim/verify_suite"
RES_HET_WIN = os.path.join(ROOT_WIN, "ramulator", "results", "hetero_pim")

TDIR_S06_WSL = f"{ROOT_WSL}/ramulator/cputraces/16core_traces"
S06_MIX0 = [
    f"{TDIR_S06_WSL}/core0_mcf.trace", f"{TDIR_S06_WSL}/core1_lbm.trace",
    f"{TDIR_S06_WSL}/core2_milc.trace", f"{TDIR_S06_WSL}/core3_leslie3d.trace",
    f"{TDIR_S06_WSL}/core4_soplex.trace", f"{TDIR_S06_WSL}/core5_gemsfdtd.trace",
    f"{TDIR_S06_WSL}/core6_libquantum.trace", f"{TDIR_S06_WSL}/core7_omnetpp.trace",
    f"{TDIR_S06_WSL}/core8_bzip2.trace", f"{TDIR_S06_WSL}/core9_zeusmp.trace",
    f"{TDIR_S06_WSL}/core10_gromacs.trace", f"{TDIR_S06_WSL}/core11_cactusadm.trace",
    f"{TDIR_S06_WSL}/core12_hmmer.trace", f"{TDIR_S06_WSL}/core13_sjeng.trace",
    f"{TDIR_S06_WSL}/core14_h264ref.trace", f"{TDIR_S06_WSL}/core15_xalancbmk.trace",
]
LOW_POOL = [
    f"{TDIR_S06_WSL}/core12_hmmer.trace", f"{TDIR_S06_WSL}/core8_bzip2.trace",
    f"{TDIR_S06_WSL}/core10_gromacs.trace", f"{TDIR_S06_WSL}/core14_h264ref.trace",
    f"{TDIR_S06_WSL}/core13_sjeng.trace",
]
HIGH_POOL = [
    f"{TDIR_S06_WSL}/core2_milc.trace", f"{TDIR_S06_WSL}/core1_lbm.trace",
    f"{TDIR_S06_WSL}/core9_zeusmp.trace", f"{TDIR_S06_WSL}/core0_mcf.trace",
    f"{TDIR_S06_WSL}/core7_omnetpp.trace", f"{TDIR_S06_WSL}/core6_libquantum.trace",
]
S06_LOW16 = [LOW_POOL[i % len(LOW_POOL)] for i in range(16)]
S06_HIGH16 = [HIGH_POOL[i % len(HIGH_POOL)] for i in range(16)]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for ch in iter(lambda: f.read(1048576), b""):
            h.update(ch)
    return h.hexdigest()


def parse_stats(path):
    d = {}
    bad = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for ln in f:
            s = ln.split("#")[0].strip()
            if not s:
                continue
            parts = s.split()
            if len(parts) < 2:
                continue
            k, vs = parts[0], parts[1]
            try:
                val = float(vs) if ("." in vs or "e" in vs.lower() or "nan" in vs.lower() or "inf" in vs.lower()) else int(vs)
                if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
                    bad.append((k, vs))
                d[k] = val
            except ValueError:
                pass
    return d, bad


def read_jobs(run_dir):
    per_ch = {}
    for ch in range(4):
        p = os.path.join(run_dir, f"pim_jobs_ch{ch}.csv")
        with open(p, encoding="utf-8") as f:
            per_ch[ch] = [{
                "job": int(r["job"]),
                "completed": int(r["completed"]),
                "start_clk": int(r["start_clk"]),
                "dur": int(r["dur"]),
                "sched_start": int(r["sched_start"]),
                "end_clk": int(r["end_clk"]),
                "sched_dur": int(r["sched_dur"]),
                "job_size": int(r["job_size"]),
                "target_T": int(r["target_T"]),
                "kernel": r["kernel"].strip(),
                "entry_base_N": int(r["entry_base_N"]),
                "prev_p_boosted": int(r["prev_p_boosted"]),
                "min_epochs": int(r["min_epochs"]),
                "p_boost_onset_ep": int(r["p_boost_onset_ep"]),
                "max_P_used": int(r["max_P_used"]),
            } for r in csv.DictReader(f)]
    return per_ch


def read_timelines(run_dir, prefix="eblc"):
    per_ch = {}
    for ch in range(4):
        p = os.path.join(run_dir, f"{prefix}_N_timeline_ch{ch}.csv")
        with open(p, encoding="utf-8") as f:
            per_ch[ch] = list(csv.DictReader(f))
    return per_ch


def write_temp_cfg(name, insts=250000, warmup=50000, pim_only=False, pim_streaming=True):
    cfg_dir_win = os.path.join(SUITE_WIN, "_cfgs")
    os.makedirs(cfg_dir_win, exist_ok=True)
    src = os.path.join(CFG_DIR_WIN, "base_eblc_2m.cfg")
    with open(src, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    out = []
    for ln in lines:
        s = ln.strip()
        if s.startswith("expected_limit_insts"):
            out.append(f"expected_limit_insts = {insts}")
        elif s.startswith("warmup_insts"):
            out.append(f"warmup_insts = {warmup}")
        elif s.startswith("pim_only"):
            out.append(f" pim_only = {'on' if pim_only else 'off'}")
        elif s.startswith("pim_streaming"):
            out.append(f"pim_streaming = {'on' if pim_streaming else 'off'}")
        else:
            out.append(ln)
    dst_win = os.path.join(cfg_dir_win, name)
    with open(dst_win, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    return f"{SUITE_WSL}/_cfgs/{name}"


def run_sim(run_name, cfg_wsl, extra_args, traces, seed=1, mode="cpu"):
    rdir_win = os.path.join(SUITE_WIN, run_name)
    rdir_wsl = f"{SUITE_WSL}/{run_name}"
    os.makedirs(rdir_win, exist_ok=True)
    parts = [RAM_BIN_WSL, cfg_wsl, f"--mode={mode}", "--stats", f"{rdir_wsl}/run.stats", "--results-dir", rdir_wsl]
    if mode == "cpu":
        parts += ["--random-seed", str(seed)]
    parts += [*extra_args, *traces]
    cmd = " ".join(f'"{c}"' if (" " in c or "," in c or ":" in c) else c for c in parts)
    t0 = time.time()
    proc = subprocess.run(
        ["wsl", "bash", "-c", f"{cmd} > \"{rdir_wsl}/run.log\" 2>&1"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    dt = time.time() - t0
    assert proc.returncode == 0, f"{run_name} failed rc={proc.returncode} (see {rdir_win}/run.log)"
    return rdir_win, dt


def check_cas_conservation(rdir_win, pim_only=False):
    st, bad = parse_stats(os.path.join(rdir_win, "run.stats"))
    assert not bad, f"{rdir_win}: NaN/Inf stats {bad}"
    rd_tot = sum(st.get(f"ramulator.rd_count_{c}", 0) for c in range(4))
    wr_tot = sum(st.get(f"ramulator.wr_count_{c}", 0) for c in range(4))
    host_reqs = sum(st.get(f"ramulator.host_requests_served_{c}", 0) for c in range(4))
    pim_reqs = sum(st.get(f"ramulator.pim_requests_served_{c}", 0) for c in range(4))
    if pim_only:
        diff = (rd_tot + wr_tot) - pim_reqs
        assert diff == 0, f"{rdir_win}: pim_only CAS mismatch diff={diff}"
    else:
        diff = (rd_tot + wr_tot) - (host_reqs + pim_reqs)
        assert abs(diff) <= 256, f"{rdir_win}: CAS delta {diff} exceeds +-256 bound"
    return diff, rd_tot, wr_tot, host_reqs, pim_reqs


def check_release_exact(per_ch):
    max_err = 0
    for ch in range(4):
        rows = per_ch[ch]
        for i in range(len(rows) - 1):
            exp = rows[i]["sched_start"] + int(math.floor(rows[i]["target_T"] / 0.83 + 0.5))
            err = abs(rows[i + 1]["sched_start"] - exp)
            if err > max_err:
                max_err = err
    return max_err


def run_unit_suite(workers=1):
    os.makedirs(SUITE_WIN, exist_ok=True)
    coexec_cas_records = []
    results = []

    def record(tid, passed, msg):
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] {tid}: {msg}", flush=True)
        results.append((tid, passed, msg))
        if not passed:
            raise AssertionError(f"{tid} FAILED: {msg}")

    # T1: Determinism
    cfg_250 = write_temp_cfg("eblc_250k.cfg", insts=250000, warmup=50000)
    t1_args = [
        "--pim-job-seq", "0.5x:1.75x:GEMV:1,0.5x:1.75x:ADD:1,0.5x:1.75x:RELU:1",
        "--pim-job-repeat-mode", "cycle", "--pim-job-order-seed", "7",
    ]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        da_fut = ex.submit(run_sim, "t1_a", cfg_250, t1_args, S06_MIX0, 1)
        db_fut = ex.submit(run_sim, "t1_b", cfg_250, t1_args, S06_MIX0, 1)
        da, _ = da_fut.result()
        db, _ = db_fut.result()
    coexec_cas_records.append(("t1_a", check_cas_conservation(da)))
    coexec_cas_records.append(("t1_b", check_cas_conservation(db)))
    files = ["run.stats"] + [f"pim_jobs_ch{c}.csv" for c in range(4)] + [f"eblc_N_timeline_ch{c}.csv" for c in range(4)]
    mism = [fn for fn in files if sha256_file(os.path.join(da, fn)) != sha256_file(os.path.join(db, fn))]
    assert not mism, f"T1 hash mismatch on {mism}"
    record("T1 (Determinism)", True, f"9/9 artifacts bit-identical SHA256 (run.stats={sha256_file(os.path.join(da, 'run.stats'))[:12]}...)")

    # T2: Seed Independence
    seq_t2 = "0.5x:1.50x:GEMV:2,1.0x:1.75x:GEMV:2,1.5x:2.15x:GEMV:2"
    rhashes = {}
    for rs in (0, 1, 2):
        dw, _ = run_sim(f"t2_rseed{rs}", cfg_250, ["--pim-job-seq", seq_t2, "--pim-job-repeat-mode", "cycle", "--pim-job-order-seed", "-1"], S06_MIX0, seed=rs)
        coexec_cas_records.append((f"t2_rseed{rs}", check_cas_conservation(dw)))
        rhashes[rs] = sha256_file(os.path.join(dw, "run.stats"))
    assert len(set(rhashes.values())) == 3, f"T2 random-seed hashes collided: {rhashes}"

    seqs_parsed = {}
    expected_unshuffled = "(32768,531980,GEMV) (32768,531980,GEMV) (65536,1242374,GEMV) (65536,1242374,GEMV) (98304,2288740,GEMV) (98304,2288740,GEMV)"
    for osd in (-1, 0, 1, 2):
        dw, _ = run_sim(f"t2_oseed{osd}", cfg_250, ["--pim-job-seq", seq_t2, "--pim-job-repeat-mode", "cycle", "--pim-job-order-seed", str(osd)], S06_MIX0, seed=0)
        coexec_cas_records.append((f"t2_oseed{osd}", check_cas_conservation(dw)))
        with open(os.path.join(dw, "run.log"), errors="replace") as f:
            lines = [ln.strip() for ln in f if "[PIM-SEQ]" in ln]
        assert len(lines) == 1
        seqs_parsed[osd] = lines[0].split(": ", 1)[1]
    assert seqs_parsed[-1] == expected_unshuffled, f"Expected {expected_unshuffled}, got {seqs_parsed[-1]}"
    assert len({seqs_parsed[0], seqs_parsed[1], seqs_parsed[2]}) == 3, f"Order seeds collided: {seqs_parsed}"
    record("T2 (Seed Independence)", True, "random-seed {0,1,2} 3/3 distinct stats; order-seed -1 unshuffled, {0,1,2} 3/3 distinct permutations")

    # T3: hold_last vs cycle
    cfg_500 = write_temp_cfg("eblc_500k.cfg", insts=500000, warmup=50000)
    seq_t3 = "0.5x:1.50x:GEMV:1,0.5x:2.15x:GEMV:1"
    dh, _ = run_sim("t3_hold", cfg_500, ["--pim-job-seq", seq_t3, "--pim-job-repeat-mode", "hold_last", "--pim-job-order-seed", "-1"], S06_MIX0, seed=0)
    dc, _ = run_sim("t3_cycle", cfg_500, ["--pim-job-seq", seq_t3, "--pim-job-repeat-mode", "cycle", "--pim-job-order-seed", "-1"], S06_MIX0, seed=0)
    coexec_cas_records.append(("t3_hold", check_cas_conservation(dh)))
    coexec_cas_records.append(("t3_cycle", check_cas_conservation(dc)))
    j_h, j_c = read_jobs(dh), read_jobs(dc)
    t_h = [r["target_T"] for r in j_h[0][:4]]
    t_c = [r["target_T"] for r in j_c[0][:4]]
    assert t_h == [531980, 762504, 762504, 762504], f"hold_last seq mismatch: {t_h}"
    assert t_c == [531980, 762504, 531980, 762504], f"cycle seq mismatch: {t_c}"
    err_h, err_c = check_release_exact(j_h), check_release_exact(j_c)
    assert err_h == 0 and err_c == 0, f"Release err: hold={err_h}, cycle={err_c}"
    record("T3 (hold_last vs cycle)", True, f"hold={t_h}, cycle={t_c}, max_release_err=0 on ch0..3")

    # T4: Kernel Switch & Macro-Buffer Flush
    cfg_750 = write_temp_cfg("eblc_750k.cfg", insts=750000, warmup=50000)
    seq_t4 = "0.5x:1.75x:GEMV:1,0.5x:1.75x:ADD:1,0.5x:1.75x:RELU:1,0.5x:1.75x:GEMV:1"
    d4, _ = run_sim("t4_kernels", cfg_750, ["--pim-job-seq", seq_t4, "--pim-job-repeat-mode", "hold_last", "--pim-job-order-seed", "-1"], S06_MIX0, seed=0)
    coexec_cas_records.append(("t4_kernels", check_cas_conservation(d4)))
    j4 = read_jobs(d4)
    expected_k = ["GEMV", "ADD", "ReLU", "GEMV"]
    for ch in range(4):
        comp4_ch = [r for r in j4[ch] if r["completed"] == 1]
        assert len(comp4_ch) >= 4, f"T4 completed only {len(comp4_ch)} jobs on ch{ch}"
        for idx, r in enumerate(comp4_ch):
            exp_nm = expected_k[idx] if idx < 4 else "GEMV"
            assert r["kernel"] == exp_nm, f"ch{ch} Job {idx} kernel={r['kernel']} != {exp_nm}"
    assert check_release_exact(j4) == 0, "T4 release error != 0"
    st4, _ = parse_stats(os.path.join(d4, "run.stats"))
    u4 = sum(st4.get(f"ramulator.useless_activates_{c}_core", 0) for c in range(4))
    assert u4 == 0, f"T4 Useless_ACTs={u4}"
    ph = sum(st4.get(f"ramulator.pim_row_hits_{c}", 0) for c in range(4))
    pm = sum(st4.get(f"ramulator.pim_row_misses_{c}", 0) for c in range(4))
    pc = sum(st4.get(f"ramulator.pim_row_conflicts_{c}", 0) for c in range(4))
    rbhr = 100.0 * ph / (ph + pm + pc)
    assert 87.5 < rbhr < 98.4, f"T4 PIM RBHR={rbhr:.2f}% outside (87.5%, 98.4%)"
    wr_tot = sum(st4.get(f"ramulator.wr_count_{c}", 0) for c in range(4))
    host_wr_served = sum(
        st4.get(f"ramulator.write_row_hits_channel_{c}_core", 0)
        + st4.get(f"ramulator.write_row_misses_channel_{c}_core", 0)
        + st4.get(f"ramulator.write_row_conflicts_channel_{c}_core", 0)
        for c in range(4)
    )
    assert wr_tot > host_wr_served, f"T4 wr_count ({wr_tot}) <= host_writes ({host_wr_served})"
    record("T4 (Kernel Switch)", True, f"ch0..3 kernels={expected_k}, relErr=0, uact=0, pim_rbhr={rbhr:.2f}%, wr_tot={wr_tot} > host_wr={host_wr_served}")

    # T5: Overdue Back-to-Back Resume & Unfinished Misses
    cfg_400 = write_temp_cfg("eblc_400k.cfg", insts=400000, warmup=50000)
    d5, _ = run_sim("t5_overdue", cfg_400, ["--pim-job-seq", "0.5x:0.75x:GEMV:2,0.5x:0.90x:GEMV:2", "--pim-job-repeat-mode", "cycle", "--pim-job-order-seed", "-1"], S06_HIGH16, seed=0)
    coexec_cas_records.append(("t5_overdue", check_cas_conservation(d5)))
    st5, _ = parse_stats(os.path.join(d5, "run.stats"))
    j5 = read_jobs(d5)
    tl5 = read_timelines(d5, "eblc")
    tot_miss5 = 0
    for ch in range(4):
        m_stat = st5.get(f"ramulator.pim_missed_jobs_{ch}", -1)
        m_csv = sum(1 for r in j5[ch] if r["completed"] == 0 or r["sched_dur"] > r["target_T"])
        assert m_stat > 0 and m_stat == m_csv, f"T5 ch{ch} miss mismatch: stat={m_stat}, csv={m_csv}"
        tot_miss5 += m_stat
        for r in j5[ch]:
            assert r["sched_dur"] == r["end_clk"] - r["sched_start"] and r["sched_dur"] >= 0
    overdue_resumes = sum(1 for ch in range(4) for r in j5[ch] if r["start_clk"] > r["sched_start"])
    assert overdue_resumes > 0, "T5 expected overdue back-to-back resume (start_clk > sched_start)"
    u5 = sum(st5.get(f"ramulator.useless_activates_{c}_core", 0) for c in range(4))
    ovf5 = st5.get("ramulator.addr_overflow_requests", 0)
    max_hu5 = max(float(r["host_util"]) for ch in range(4) for r in tl5[ch])
    assert u5 == 0 and ovf5 == 0 and max_hu5 <= 1.000001
    record("T5 (Overdue Misses)", True, f"4ch missed_jobs={tot_miss5} (stat==csv), overdue_resumes={overdue_resumes}, uact=0, ovf=0, max_hu={max_hu5:.6f}")

    # T6: Mid-Job Host Splice Job 0 & Job 1
    cfg_300 = write_temp_cfg("eblc_300k.cfg", insts=300000, warmup=50000)
    cfg_900 = write_temp_cfg("eblc_900k.cfg", insts=900000, warmup=50000)
    cfg_1100 = write_temp_cfg("eblc_1100k.cfg", insts=1100000, warmup=50000)
    splice_traces = ",".join(S06_HIGH16)
    d6a, _ = run_sim("t6a_splice_j0_ep5", cfg_300, ["--target-time", "1064892", "--pim-hetero-log", "on", "--host-splice-job", "0", "--host-splice-epoch", "5", "--host-splice-traces", splice_traces], S06_LOW16, seed=0)
    d6b, _ = run_sim("t6b_splice_j1_ep10", cfg_1100, ["--target-time", "1064892", "--pim-hetero-log", "on", "--host-splice-job", "1", "--host-splice-epoch", "10", "--host-splice-traces", splice_traces], S06_LOW16, seed=0)
    coexec_cas_records.append(("t6a", check_cas_conservation(d6a)))
    coexec_cas_records.append(("t6b", check_cas_conservation(d6b)))
    for tag, d6, exp_j, exp_ep, exp_inst in [("T6a", d6a, 0, 5, 300000), ("T6b", d6b, 1, 10, 1100000)]:
        with open(os.path.join(d6, "run.log"), errors="replace") as lf:
            sp_lines = [ln.strip() for ln in lf if "[HOST-SPLICE]" in ln]
        assert len(sp_lines) == 1, f"{tag} expected 1 [HOST-SPLICE], got {sp_lines}"
        m = re.search(r"job=(\d+)\s+epoch=(\d+)\s+traces=(\d+)", sp_lines[0])
        assert m and int(m.group(1)) == exp_j and int(m.group(2)) == exp_ep and int(m.group(3)) == 16, f"{tag} bad line: {sp_lines[0]}"
        tl6 = read_timelines(d6, "eblc")
        jr0 = [r for r in tl6[0] if int(r["job_id"]) == exp_j]
        assert jr0, f"{tag} job_id={exp_j} missing from timeline"
        p_issued = [int(r["pim_issued"]) for r in jr0]
        assert all(p_issued[i] <= p_issued[i + 1] for i in range(len(p_issued) - 1)), f"{tag} pim_issued reset mid-job"
        pre_hu = [float(r["host_util"]) for r in jr0 if int(r["epoch_idx"]) < exp_ep]
        post_hu = [float(r["host_util"]) for r in jr0 if int(r["epoch_idx"]) > exp_ep]
        assert pre_hu and post_hu and (sum(post_hu) / len(post_hu)) > (sum(pre_hu) / len(pre_hu)), f"{tag} host_util did not increase post-splice"
        j6 = read_jobs(d6)
        assert sum(1 for r in j6[0] if r["job"] == exp_j) == 1, f"{tag} duplicated job {exp_j}"
        st6, _ = parse_stats(os.path.join(d6, "run.stats"))
        for cid in range(16):
            assert st6.get(f"ramulator.record_insts_core_{cid}", 0) == exp_inst, f"{tag} core {cid} != {exp_inst}"
    record("T6 (Mid-Job Splice J0 & J1)", True, "Job 0 ep 5 & Job 1 ep 10 verified: exact 1 [HOST-SPLICE], monotonic pim_issued, post_hu > pre_hu, 16/16 exact insts")

    # T7: warm_off State Machine & Lending Isolation
    seq_t7 = "0.5x:2.15x:GEMV:2,0.5x:1.25x:GEMV:3,0.5x:2.15x:GEMV:2"
    d7, _ = run_sim("t7_warm_off", cfg_900, ["--pim-job-seq", seq_t7, "--pim-job-repeat-mode", "hold_last", "--pim-job-order-seed", "-1"], S06_MIX0, seed=0)
    coexec_cas_records.append(("t7_warm_off", check_cas_conservation(d7)))
    j7 = read_jobs(d7)
    tl7 = read_timelines(d7, "eblc")
    st7, _ = parse_stats(os.path.join(d7, "run.stats"))
    for ch in range(4):
        jm = {r["job"]: r for r in j7[ch]}
        assert jm[2]["prev_p_boosted"] == 0 and jm[2]["min_epochs"] == 3, f"ch{ch} j2: {jm[2]}"
        if jm[2]["p_boost_onset_ep"] >= 0:
            assert jm[2]["p_boost_onset_ep"] >= 3
        assert jm[3]["prev_p_boosted"] == 1 and jm[3]["min_epochs"] == 2, f"ch{ch} j3: {jm[3]}"
        assert jm[5]["max_P_used"] == 64 and jm[5]["p_boost_onset_ep"] == -1, f"ch{ch} j5: {jm[5]}"
        assert jm[6]["prev_p_boosted"] == 0 and jm[6]["min_epochs"] == 3, f"ch{ch} j6: {jm[6]}"
        assert all(int(r["lent_quota"]) == 0 for r in tl7[ch]), f"ch{ch} non-zero lent_quota"
        assert st7.get(f"ramulator.eblc_quota_lends_{ch}", -1) == 0
    record("T7 (warm_off & No-Lending)", True, "ch0..3 verified: j2(prevB=0,minEp=3)->j3(prevB=1,minEp=2)->j5(maxP=64,onset=-1)->j6(prevB=0,minEp=3), 0 lends")

    # T8: CAS Conservation summary + 0.5x pim_only=on RELU exact check
    cfg_pim_only = write_temp_cfg("eblc_05x_pimonly_relu.cfg", insts=250000, warmup=50000, pim_only=True, pim_streaming=False)
    idle_win = os.path.join(SUITE_WIN, "_cfgs", "idle_host.trace")
    with open(idle_win, "w", encoding="utf-8", newline="\n") as f:
        f.write("1000000000 0\n")
    idle_tr = f"{SUITE_WSL}/_cfgs/idle_host.trace"
    d8, _ = run_sim("t8_pimonly_relu", cfg_pim_only, ["--pim-kernel", "RELU", "--pim-work", "32768"], [idle_tr], seed=0, mode="cpu")
    diff8, rd8, wr8, _, pr8 = check_cas_conservation(d8, pim_only=True)
    assert wr8 > 0 and diff8 == 0
    max_coexec_diff = max(abs(x[1][0]) for x in coexec_cas_records)
    record("T8 (CAS Conservation)", True, f"{len(coexec_cas_records)} co-exec runs max|diff|={max_coexec_diff}<=256; pim_only RELU diff=0 (RD={rd8}, WR={wr8}, P={pr8})")

    # T9: Non-Streaming Single-Job Path
    cfg_ns = write_temp_cfg("eblc_nonstream_300k.cfg", insts=300000, warmup=50000, pim_only=False, pim_streaming=False)
    d9, _ = run_sim("t9_nonstream_relu", cfg_ns, ["--pim-kernel", "RELU", "--pim-work", "32768"], S06_MIX0, seed=0)
    st9, bad9 = parse_stats(os.path.join(d9, "run.stats"))
    assert not bad9
    for ch in range(4):
        assert st9.get(f"ramulator.pim_jobs_done_{ch}", 0) == 1
        assert st9.get(f"ramulator.pim_requests_served_{ch}", 0) == 32768
        assert st9.get(f"ramulator.useless_activates_{ch}_core", 0) == 0
    assert st9.get("ramulator.addr_overflow_requests", 0) == 0
    for cid in range(16):
        assert st9.get(f"ramulator.record_insts_core_{cid}", 0) == 300000
    record("T9 (Non-Streaming Single-Job)", True, "ch0..3 done=1 & pim_reqs=32768, uact=0, ovf=0, 16/16 exact 300000 insts")

    print(f"\nUNIT SUITE SUMMARY: {len(results)}/9 TESTS PASSED")


def audit_dataset(allow_partial=False):
    os.makedirs(SUITE_WIN, exist_ok=True)
    seeds_to_check = [0, 1, 2]
    total_checked = 0
    failures = []
    seed_rows = []

    for seed in seeds_to_check:
        sdir = os.path.join(RES_HET_WIN, f"seed{seed}")
        if not os.path.isdir(sdir):
            if allow_partial:
                seed_rows.append((seed, 0, "SKIPPED (seed dir not created yet)"))
                continue
            failures.append(f"seed{seed}: missing directory {sdir}")
            continue

        # Discover scenarios by group directories
        done_files = glob.glob(os.path.join(sdir, "group*", "*", "*", "done.json"))
        if not allow_partial and len(done_files) != 57:
            failures.append(f"seed{seed}: expected 57 done.json, found {len(done_files)}")

        seed_checked = 0
        seed_fails = 0
        min_j_seed = 10**9
        max_sz_seed = 0
        max_hu_eblc_seed = 0.0
        max_rel_err_seed = 0
        max_cas_diff_seed = 0

        for df in sorted(done_files):
            rdir = os.path.dirname(df)
            rel = os.path.relpath(rdir, sdir).replace(os.sep, "/")
            parts = rel.split("/")
            grp, sc, pol = parts[0], parts[1], parts[2]
            exp_insts = 2000000 if grp == "group2" else 6000000

            dj = None
            for _attempt in range(2):
                try:
                    with open(df, encoding="utf-8") as f:
                        raw = f.read()
                    if raw.strip():
                        dj = json.loads(raw)
                        break
                except (json.JSONDecodeError, OSError):
                    pass
                time.sleep(0.15)
            if dj is None:
                if allow_partial:
                    continue
                failures.append(f"seed{seed}/{rel}: unreadable/empty done.json")
                seed_fails += 1
                continue
            if dj.get("rc") != 0:
                failures.append(f"seed{seed}/{rel}: done.json rc={dj.get('rc')}")
                seed_fails += 1
                continue

            st, bad = parse_stats(os.path.join(rdir, "run.stats"))
            if bad:
                failures.append(f"seed{seed}/{rel}: NaN/Inf stats {bad[:5]}")
                seed_fails += 1

            try:
                cdiff, _, _, _, _ = check_cas_conservation(rdir, pim_only=False)
                max_cas_diff_seed = max(max_cas_diff_seed, abs(cdiff))
            except AssertionError as e:
                failures.append(f"seed{seed}/{rel}: {e}")
                seed_fails += 1

            for cid in range(16):
                ri = st.get(f"ramulator.record_insts_core_{cid}", -1)
                if ri != exp_insts:
                    failures.append(f"seed{seed}/{rel}: core{cid} record_insts={ri} != {exp_insts}")
                    seed_fails += 1
                    break

            jper = read_jobs(rdir)
            rerr = check_release_exact(jper)
            max_rel_err_seed = max(max_rel_err_seed, rerr)
            if rerr != 0:
                failures.append(f"seed{seed}/{rel}: max_release_err={rerr}")
                seed_fails += 1

            # Cross-channel sched_start alignment across shared job IDs
            shared_n = min(len(jper[c]) for c in range(4))
            xch_mismatch = 0
            for idx in range(shared_n):
                s_vals = {jper[c][idx]["sched_start"] for c in range(4)}
                if len(s_vals) != 1:
                    xch_mismatch += 1
            if xch_mismatch != 0:
                failures.append(f"seed{seed}/{rel}: {xch_mismatch} cross-channel sched_start mismatches")
                seed_fails += 1

            for ch in range(4):
                rows = jper[ch]
                if [r["job"] for r in rows] != list(range(len(rows))):
                    failures.append(f"seed{seed}/{rel} ch{ch}: non-contiguous job IDs")
                    seed_fails += 1
                if any(r["sched_dur"] != r["end_clk"] - r["sched_start"] or r["sched_dur"] < 0 for r in rows):
                    failures.append(f"seed{seed}/{rel} ch{ch}: sched_dur != end_clk - sched_start")
                    seed_fails += 1
                comp_csv = sum(1 for r in rows if r["completed"] == 1)
                miss_csv = sum(1 for r in rows if r["completed"] == 0 or r["sched_dur"] > r["target_T"])
                if comp_csv != st.get(f"ramulator.pim_jobs_done_{ch}", -1):
                    failures.append(f"seed{seed}/{rel} ch{ch}: comp_csv={comp_csv} != stat={st.get(f'ramulator.pim_jobs_done_{ch}')}")
                    seed_fails += 1
                if miss_csv != st.get(f"ramulator.pim_missed_jobs_{ch}", -1):
                    failures.append(f"seed{seed}/{rel} ch{ch}: miss_csv={miss_csv} != stat={st.get(f'ramulator.pim_missed_jobs_{ch}')}")
                    seed_fails += 1
                min_j_seed = min(min_j_seed, comp_csv)
                if comp_csv < 11:
                    failures.append(f"seed{seed}/{rel} ch{ch}: comp_csv={comp_csv} < 11")
                    seed_fails += 1
                if rows:
                    max_sz_seed = max(max_sz_seed, max(r["job_size"] for r in rows))
                    if max(r["job_size"] for r in rows) > 98304:
                        failures.append(f"seed{seed}/{rel} ch{ch}: job_size > 98304")
                        seed_fails += 1

            if grp == "group2":
                with open(os.path.join(rdir, "run.log"), errors="replace") as lf:
                    sp = [ln for ln in lf if "[HOST-SPLICE]" in ln]
                if len(sp) != 1:
                    failures.append(f"seed{seed}/{rel}: expected 1 [HOST-SPLICE], found {len(sp)}")
                    seed_fails += 1

            if st.get("ramulator.addr_overflow_requests", -1) != 0:
                failures.append(f"seed{seed}/{rel}: addr_overflow != 0")
                seed_fails += 1

            prefix = "eblc" if pol == "eblc" else "atblc"
            tls = read_timelines(rdir, prefix)
            for ch in range(4):
                prev_cyc = -1
                for tr in tls[ch]:
                    cyc = int(tr["cycle"])
                    if cyc <= prev_cyc:
                        failures.append(f"seed{seed}/{rel} ch{ch}: non-monotonic timeline cycle {cyc} <= {prev_cyc}")
                        seed_fails += 1
                        break
                    prev_cyc = cyc
                    bn = int(tr["base_N"])
                    if not (16 <= bn <= 128):
                        failures.append(f"seed{seed}/{rel} ch{ch}: base_N={bn} outside [16, 128]")
                        seed_fails += 1
                        break
                    for col_k, col_v in tr.items():
                        if col_k == "kernel":
                            continue
                        try:
                            fv = float(col_v)
                            if not math.isfinite(fv):
                                raise ValueError("non-finite")
                        except ValueError:
                            failures.append(f"seed{seed}/{rel} ch{ch}: non-finite timeline value {col_k}={col_v}")
                            seed_fails += 1
                            break

            if pol == "eblc":
                uact = sum(st.get(f"ramulator.useless_activates_{c}_core", 0) for c in range(4))
                if uact != 0:
                    failures.append(f"seed{seed}/{rel}: E-BLC Useless_ACTs={uact}")
                    seed_fails += 1
                for ch in range(4):
                    if st.get(f"ramulator.eblc_quota_lends_{ch}", -1) != 0:
                        failures.append(f"seed{seed}/{rel} ch{ch}: eblc_quota_lends != 0")
                        seed_fails += 1
                    for tr in tls[ch]:
                        hu = float(tr["host_util"])
                        max_hu_eblc_seed = max(max_hu_eblc_seed, hu)
                        if hu > 1.000001:
                            failures.append(f"seed{seed}/{rel} ch{ch}: host_util={hu} > 1.0")
                            seed_fails += 1
                            break
                        if int(tr["lent_quota"]) != 0:
                            failures.append(f"seed{seed}/{rel} ch{ch}: lent_quota={tr['lent_quota']} != 0")
                            seed_fails += 1
                            break
                        if int(tr["turn_P"]) not in (64, 128, 256):
                            failures.append(f"seed{seed}/{rel} ch{ch}: turn_P={tr['turn_P']}")
                            seed_fails += 1
                            break
            else:
                for ch in range(4):
                    if any(int(tr["turn_P"]) != 64 for tr in tls[ch]):
                        failures.append(f"seed{seed}/{rel} ch{ch}: AT-BLC turn_P != 64")
                        seed_fails += 1
                        break

            seed_checked += 1
            total_checked += 1

        st_label = "PASS" if seed_fails == 0 and (seed_checked == 57 or allow_partial) else "FAIL"
        min_j_disp = min_j_seed if seed_checked > 0 else "n/a"
        seed_rows.append((seed, seed_checked, f"{st_label} (minJ={min_j_disp}, maxSz={max_sz_seed}, maxHuE={max_hu_eblc_seed:.6f}, maxCasDiff={max_cas_diff_seed}, relErr={max_rel_err_seed}, fails={seed_fails})"))

    report_p = os.path.join(SUITE_WIN, "dataset_audit_report.md")
    lines = [
        "# T10 Dataset Invariant Audit Report",
        "",
        f"**Mode:** `dataset` (`allow_partial={allow_partial}`) | **Runs Checked:** `{total_checked}` | **Failures:** `{len(failures)}`",
        "",
        "| Seed | Completed Runs Audited | Status / Key Observed Extremes |",
        "|---:|---:|---|",
    ]
    for s, cnt, desc in seed_rows:
        lines.append(f"| {s} | {cnt} / 57 | {desc} |")
    if failures:
        lines.append("\n## Failures\n")
        for fl in failures[:50]:
            lines.append(f"- {fl}")
    with open(report_p, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

    print("\n".join(lines))
    print(f"\nWrote {report_p}")
    assert not failures, f"T10 failed with {len(failures)} errors!"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["unit", "dataset"], required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--allow-partial", action="store_true")
    args = ap.parse_args()

    if args.mode == "unit":
        run_unit_suite(workers=args.workers)
    else:
        audit_dataset(allow_partial=args.allow_partial)


if __name__ == "__main__":
    main()
