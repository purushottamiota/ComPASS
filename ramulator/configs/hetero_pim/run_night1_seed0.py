#!/usr/bin/env python3
"""
Night 1 Unattended Batch Launcher (Seed 0, 57 Runs Total):
  - Group 1 (24 runs): Bidirectional L<->T (S26 mix0 + S06 mix0, 4 switches x 3 policies, 6M)
  - Group 2 ( 9 runs): Mid-job Low->High splices at m in {5, 20, 40} (S06 1.50x, 2M, 16 distinct High traces)
  - Group 3 (12 runs): Job-size scaling {0.5x, 1.0x, 1.5x} prop 1.75x + fixed 1,419,856 (S26 + S06, 6M)
  - Group 4 (12 runs): Kernel hetero at 0.5x @ 6M (INV-A6 >= 11 jobs/ch guaranteed):
                       S26 ReLU (Alt-A), S26 ADD (Alt-B), S26 Rand Mixed, S06 Rand Mixed

Supports parallel execution (default 8 workers on 16-thread/7.4GiB host) and skip-on-complete resume.
"""
import argparse
import glob
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT_WIN = r"c:\Users\purushottam\Desktop\memory_project"
ROOT_WSL = "/mnt/c/Users/purushottam/Desktop/memory_project"
RAM_BIN = f"{ROOT_WSL}/ramulator/ramulator"
CFG_DIR_WIN = os.path.join(ROOT_WIN, "ramulator", "configs", "hetero_pim")
CFG_DIR_WSL = f"{ROOT_WSL}/ramulator/configs/hetero_pim"
RES_ROOT_WIN = os.path.join(ROOT_WIN, "ramulator", "results", "hetero_pim", "seed0")
RES_ROOT_WSL = f"{ROOT_WSL}/ramulator/results/hetero_pim/seed0"

TDIR_S06 = f"{ROOT_WSL}/ramulator/cputraces/16core_traces"
TDIR_S26_WIN = os.path.join(ROOT_WIN, "ramulator", "cputraces", "spec2026_traces")
TDIR_S26_WSL = f"{ROOT_WSL}/ramulator/cputraces/spec2026_traces"

S06_MIX0 = [
    f"{TDIR_S06}/core0_mcf.trace", f"{TDIR_S06}/core1_lbm.trace",
    f"{TDIR_S06}/core2_milc.trace", f"{TDIR_S06}/core3_leslie3d.trace",
    f"{TDIR_S06}/core4_soplex.trace", f"{TDIR_S06}/core5_gemsfdtd.trace",
    f"{TDIR_S06}/core6_libquantum.trace", f"{TDIR_S06}/core7_omnetpp.trace",
    f"{TDIR_S06}/core8_bzip2.trace", f"{TDIR_S06}/core9_zeusmp.trace",
    f"{TDIR_S06}/core10_gromacs.trace", f"{TDIR_S06}/core11_cactusadm.trace",
    f"{TDIR_S06}/core12_hmmer.trace", f"{TDIR_S06}/core13_sjeng.trace",
    f"{TDIR_S06}/core14_h264ref.trace", f"{TDIR_S06}/core15_xalancbmk.trace",
]
S26_ALL = sorted(glob.glob(os.path.join(TDIR_S26_WIN, "*.trace")))
S26_MIX0 = [f"{TDIR_S26_WSL}/{os.path.basename(p)}" for p in S26_ALL[:16]]

LOW_POOL = [
    f"{TDIR_S06}/core12_hmmer.trace", f"{TDIR_S06}/core8_bzip2.trace",
    f"{TDIR_S06}/core10_gromacs.trace", f"{TDIR_S06}/core14_h264ref.trace",
    f"{TDIR_S06}/core13_sjeng.trace",
]
HIGH_POOL = [
    f"{TDIR_S06}/core2_milc.trace", f"{TDIR_S06}/core1_lbm.trace",
    f"{TDIR_S06}/core9_zeusmp.trace", f"{TDIR_S06}/core0_mcf.trace",
    f"{TDIR_S06}/core7_omnetpp.trace", f"{TDIR_S06}/core6_libquantum.trace",
]
S06_LOW16 = [LOW_POOL[i % len(LOW_POOL)] for i in range(16)]
S06_HIGH16 = [HIGH_POOL[i % len(HIGH_POOL)] for i in range(16)]


def write_policy_cfgs():
    os.makedirs(CFG_DIR_WIN, exist_ok=True)
    eblc_ref = os.path.join(
        ROOT_WIN, "ramulator", "results", "seed0", "eblc",
        "warm_off_gb02_nolend", "spec2006", "target2.15", "_cfgs", "exp_eblc.cfg"
    )
    at090_ref = os.path.join(
        ROOT_WIN, "ramulator", "results", "seed0", "spec2006", "target2.15", "_cfgs", "exp_atblc.cfg"
    )
    at098_ref = os.path.join(
        ROOT_WIN, "ramulator", "results", "seed0", "eblc", "atblc_098t", "spec2006", "target2.15", "_cfgs", "exp_atblc.cfg"
    )
    specs = [
        ("eblc", eblc_ref),
        ("at090", at090_ref),
        ("at098", at098_ref),
    ]
    for pol, ref in specs:
        with open(ref, "r") as f:
            lines = f.read().splitlines()
        for insts in (2000000, 6000000):
            tag = "2m" if insts == 2000000 else "6m"
            out_p = os.path.join(CFG_DIR_WIN, f"base_{pol}_{tag}.cfg")
            out_lines = []
            for ln in lines:
                s = ln.strip()
                if s.startswith("expected_limit_insts"):
                    out_lines.append(f"expected_limit_insts = {insts}")
                else:
                    out_lines.append(ln)
            with open(out_p, "w", newline="\n") as wf:
                wf.write("\n".join(out_lines) + "\n")


def build_jobs(seed=0):
    assert len(S26_MIX0) == 16 and len(S06_MIX0) == 16
    policies = ["at090", "at098", "eblc"]
    jobs = []

    # Group 1 (24 runs): Bidirectional L<->T (switch at job 5 on seed0, pim_job_order_seed=-1!)
    switch_ep = {0: 5, 1: 3, 2: 7}.get(seed, 5)
    g1_scenarios = [
        ("g1_l2t_215_150", f"1.0x:2.15x:GEMV:{switch_ep},1.0x:1.50x:GEMV:1"),
        ("g1_t2l_150_215", f"1.0x:1.50x:GEMV:{switch_ep},1.0x:2.15x:GEMV:1"),
        ("g1_l2t_215_125", f"1.0x:2.15x:GEMV:{switch_ep},1.0x:1.25x:GEMV:1"),
        ("g1_t2l_125_215", f"1.0x:1.25x:GEMV:{switch_ep},1.0x:2.15x:GEMV:1"),
    ]
    for suite, traces in [("s26", S26_MIX0), ("s06", S06_MIX0)]:
        for sc, seq in g1_scenarios:
            for pol in policies:
                jobs.append((
                    f"group1/{suite}_{sc}/{pol}",
                    f"{CFG_DIR_WSL}/base_{pol}_6m.cfg",
                    ["--pim-job-seq", seq, "--pim-job-repeat-mode", "hold_last", "--pim-job-order-seed", "-1", "--pim-hetero-log", "on"],
                    traces,
                ))

    # Group 2 (9 runs): Mid-job splices m in {5, 20, 40} (S06 Low->High, 1.50x, 2M, 16 distinct High traces)
    for m in (5, 20, 40):
        for pol in policies:
            jobs.append((
                f"group2/s06_splice_m{m}/{pol}",
                f"{CFG_DIR_WSL}/base_{pol}_2m.cfg",
                [
                    "--target-time", "1064892",
                    "--pim-hetero-log", "on",
                    "--host-splice-epoch", str(m),
                    "--host-splice-job", "0",
                    "--host-splice-traces", ",".join(S06_HIGH16),
                ],
                S06_LOW16,
            ))

    # Group 3 (12 runs): Job-size scaling {0.5x, 1.0x, 1.5x}, 6M
    g3_scenarios = [
        ("g3_prop_175", "0.5x:1.75x:GEMV:2,1.0x:1.75x:GEMV:2,1.5x:1.75x:GEMV:2"),
        ("g3_fixed_200", "0.5x:1419856:GEMV:2,1.0x:1419856:GEMV:2,1.5x:1419856:GEMV:2"),
    ]
    for suite, traces in [("s26", S26_MIX0), ("s06", S06_MIX0)]:
        for sc, seq in g3_scenarios:
            for pol in policies:
                jobs.append((
                    f"group3/{suite}_{sc}/{pol}",
                    f"{CFG_DIR_WSL}/base_{pol}_6m.cfg",
                    ["--pim-job-seq", seq, "--pim-job-repeat-mode", "cycle", "--pim-job-order-seed", str(seed), "--pim-hetero-log", "on"],
                    traces,
                ))

    # Group 4 (12 runs): Kernel hetero at 0.5x @ 6M (ensures >= 11 completed PIM jobs/ch for INV-A6)
    g4_runs = [
        ("s26", "g4_relu_altA", "0.5x:1.75x:RELU:1", "hold_last", -1, S26_MIX0),
        ("s26", "g4_add_altB",  "0.5x:1.75x:ADD:1",  "hold_last", -1, S26_MIX0),
        ("s26", "g4_mixed_rand", "0.5x:1.75x:GEMV:2,0.5x:1.75x:ADD:2,0.5x:1.75x:MUL:2,0.5x:1.75x:RELU:2", "cycle", seed, S26_MIX0),
        ("s06", "g4_mixed_rand", "0.5x:1.75x:GEMV:2,0.5x:1.75x:ADD:2,0.5x:1.75x:MUL:2,0.5x:1.75x:RELU:2", "cycle", seed, S06_MIX0),
    ]
    for suite, sc, seq, rep_mode, oseed, traces in g4_runs:
        for pol in policies:
            jobs.append((
                f"group4/{suite}_{sc}/{pol}",
                f"{CFG_DIR_WSL}/base_{pol}_6m.cfg",
                ["--pim-job-seq", seq, "--pim-job-repeat-mode", rep_mode, "--pim-job-order-seed", str(oseed), "--pim-hetero-log", "on"],
                traces,
            ))

    assert len(jobs) == 57, f"Expected 57 runs, got {len(jobs)}"
    return jobs


def is_done(rdir_win):
    m = os.path.join(rdir_win, "done.json")
    s = os.path.join(rdir_win, "run.stats")
    if not (os.path.exists(m) and os.path.exists(s)):
        return False
    try:
        with open(m) as f:
            return json.load(f).get("rc") == 0
    except Exception:
        return False


def run_one(job, seed=0, force=False):
    rel, cfg_wsl, extra, traces = job
    rdir_win = os.path.join(RES_ROOT_WIN, rel.replace("/", os.sep))
    rdir_wsl = f"{RES_ROOT_WSL}/{rel}"
    os.makedirs(rdir_win, exist_ok=True)
    if not force and is_done(rdir_win):
        return rel, 0, 0.0, True

    cmd_parts = [
        RAM_BIN, cfg_wsl, "--mode=cpu",
        "--stats", f"{rdir_wsl}/run.stats",
        "--results-dir", rdir_wsl,
        "--random-seed", str(seed),
        *extra,
        *traces,
    ]
    shell_cmd = " ".join(f'"{c}"' if (" " in c or "," in c or ":" in c) else c for c in cmd_parts)
    t0 = time.time()
    proc = subprocess.run(
        ["wsl", "bash", "-c", f"{shell_cmd} > \"{rdir_wsl}/run.log\" 2>&1"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    dt = time.time() - t0
    if proc.returncode == 0:
        with open(os.path.join(rdir_win, "done.json"), "w") as f:
            json.dump({"run": rel, "seed": seed, "rc": 0, "elapsed_s": round(dt, 2)}, f)
    return rel, proc.returncode, dt, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    write_policy_cfgs()
    jobs = build_jobs(seed=0)
    print(f"Prepared {len(jobs)} Night 1 Seed 0 jobs (workers={args.workers}).")
    if args.dry_run:
        for rel, cfg, extra, _ in jobs:
            print(" ", rel, " ".join(extra))
        return

    t_start = time.time()
    done_cnt = 0
    fails = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(run_one, j, 0, args.force) for j in jobs]
        for fut in as_completed(futs):
            rel, rc, dt, skipped = fut.result()
            done_cnt += 1
            tag = "SKIP" if skipped else ("OK" if rc == 0 else f"FAIL({rc})")
            print(f"[{done_cnt:2d}/{len(jobs)}] {tag:8s} {dt:6.1f}s  {rel}", flush=True)
            if rc != 0:
                fails.append((rel, rc))
    print(f"Finished {done_cnt}/{len(jobs)} in {time.time() - t_start:.1f}s | failures={len(fails)}")
    if fails:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
