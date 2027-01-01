#!/usr/bin/env python3
"""
Task B2.N: Track B Night 2 Unattended Batch Launcher (89 Runs Total).

Combines two strictly separated binaries:
  - Groups 1-3 (Seeds 1-2, 80 runs): origin/main binary (ramulator/ramulator) for bit-exact
    parity with Seed 0:
      * Group 1 (20 runs): 5 frozen mixes x {2M, 6M} Host-Standalone x {s1, s2}
      * Group 2 (48 runs): 4 S26 mixes x {1.50x @ 2M, 2.15x @ 6M} x {at090, at098, eblc} x {s1, s2}
      * Group 3 (12 runs): S06_8H_8L x {1.50x @ 2M, 2.15x @ 6M} x {at090, at098, eblc} x {s1, s2}
  - Group 4 (Seeds 0-2, 9 runs): origin/hetero-pim binary (ramulator/bin/ramulator_pim_hetero_v1)
    for dynamic cross-product PIM ({0.5x,1.0x,1.5x} x {1.50x,2.15x} GEMV) on S26_8H_8L @ 6M:
      * Group 4 ( 9 runs): S26_8H_8L x dyn_pim x {at090, at098, eblc} x {s0, s1, s2}

Resumable via done.json (rc == 0); stages every run in /tmp to bypass host VirtioFS overhead
and schedules heaviest 12H_4L & 6M runs first across 8 parallel workers.
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import trackB_run_night1_seed0 as n1

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAM_DIR = os.path.dirname(SCRIPT_DIR)
MAIN_BIN = os.path.join(RAM_DIR, "ramulator")
XPROD_BIN = os.path.join(RAM_DIR, "bin", "ramulator_pim_hetero_v1")
CFG_DIR = os.path.join(RAM_DIR, "configs", "hetero_host")
RES_ROOT = os.path.join(RAM_DIR, "results", "hetero_host")

XPROD_CFGS = {
    "at090": "xprod_dyn_pim_at090.cfg",
    "at098": "xprod_dyn_pim_at098.cfg",
    "eblc": "xprod_dyn_pim.cfg",
}


def build_night2_jobs(n1_seeds=(1, 2), g4_seeds=(0, 1, 2)):
    with open(os.path.join(CFG_DIR, "mixes.json"), encoding="utf-8") as f:
        mixes = json.load(f)

    jobs = []
    # Groups 1-3 (80 runs on main binary)
    for seed, rel, cfg_path, minfo, pol, tgt_lbl, insts in n1.build_jobs(seeds=n1_seeds):
        jobs.append({
            "kind": "main",
            "bin": MAIN_BIN,
            "seed": seed,
            "rel": rel,
            "cfg": cfg_path,
            "minfo": minfo,
            "pol": pol,
            "tgt": tgt_lbl,
            "insts": insts,
            "extra": [],
        })

    # Group 4 Cross-Product (9 runs on ramulator_pim_hetero_v1)
    s26_bal = mixes["S26_8H_8L"]
    for seed in g4_seeds:
        for pol, cfg_fn in XPROD_CFGS.items():
            jobs.append({
                "kind": "xprod",
                "bin": XPROD_BIN,
                "seed": seed,
                "rel": f"group4/S26_8H_8L_dyn_pim/{pol}",
                "cfg": os.path.join(CFG_DIR, cfg_fn),
                "minfo": s26_bal,
                "pol": pol,
                "tgt": "dyn_pim",
                "insts": 6000000,
                "extra": ["--pim-job-order-seed", str(seed)],
            })
    return jobs


def run_job(job, force=False, prov=None):
    seed = job["seed"]
    rel = job["rel"]
    rdir = os.path.join(RES_ROOT, f"seed{seed}", rel)
    res_sub = os.path.join(rdir, "results")
    os.makedirs(res_sub, exist_ok=True)
    if not force and n1.is_done(rdir):
        return seed, rel, 0, 0.0, True

    traces = [os.path.join(RAM_DIR, c["trace_rel"]) for c in job["minfo"]["cores"]]
    stats_path = os.path.join(rdir, "run.stats")
    log_path = os.path.join(rdir, "run.log")

    stage = tempfile.mkdtemp(prefix=f"n2_s{seed}_{job['minfo']['mix_id']}_{job['pol']}_", dir="/tmp")
    try:
        stage_res = os.path.join(stage, "results")
        os.makedirs(stage_res, exist_ok=True)
        stage_stats = os.path.join(stage, "run.stats")
        cmd = [job["bin"], job["cfg"], "--mode=cpu", "--stats", stage_stats]
        if job["kind"] == "xprod":
            cmd += ["--results-dir", stage_res]
        cmd += ["--random-seed", str(seed)] + job["extra"] + traces

        t0 = time.time()
        proc = subprocess.run(cmd, cwd=stage, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        dt = time.time() - t0
        with open(log_path, "w", encoding="utf-8") as lf:
            lf.write(proc.stdout)

        if proc.returncode == 0 and os.path.isfile(stage_stats):
            shutil.copy2(stage_stats, stats_path)
            for fn in os.listdir(stage_res):
                shutil.copy2(os.path.join(stage_res, fn), os.path.join(res_sub, fn))
            prov = prov or {}
            with open(os.path.join(rdir, "done.json"), "w", encoding="utf-8") as df:
                json.dump({
                    "seed": seed,
                    "run": rel,
                    "kind": job["kind"],
                    "mix_id": job["minfo"]["mix_id"],
                    "suite": job["minfo"]["suite"],
                    "policy": job["pol"],
                    "target": job["tgt"],
                    "insts_limit": job["insts"],
                    "rc": 0,
                    "elapsed_s": round(dt, 2),
                    "git_commit": prov.get("git_commit", n1.get_git_commit()),
                    "binary_path": os.path.relpath(job["bin"], RAM_DIR),
                    "binary_sha256": prov.get(job["bin"], n1.file_sha256(job["bin"])),
                    "cfg_sha256": n1.file_sha256(job["cfg"]),
                }, df, indent=2)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return seed, rel, proc.returncode, dt, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--n1-seeds", type=int, nargs="+", default=[1, 2])
    ap.add_argument("--g4-seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    jobs = build_night2_jobs(n1_seeds=args.n1_seeds, g4_seeds=args.g4_seeds)
    # Sort heaviest jobs (6M + 12H_4L + xprod) first to keep all workers busy cleanly
    jobs_sorted = sorted(
        jobs,
        key=lambda j: (
            -j["insts"],
            -(1 if "12H_4L" in j["minfo"]["mix_id"] else 0),
            -(1 if j["kind"] == "xprod" else 0),
            j["seed"],
            j["rel"],
        ),
    )

    print(f"Prepared {len(jobs_sorted)} Track B Night 2 jobs (main s{args.n1_seeds} + xprod s{args.g4_seeds}, workers={args.workers}).")
    for b in (MAIN_BIN, XPROD_BIN):
        assert os.path.isfile(b) and os.access(b, os.X_OK), f"Missing binary: {b}"
    for j in jobs_sorted:
        assert os.path.isfile(j["cfg"]), f"Missing cfg: {j['cfg']}"
        for c in j["minfo"]["cores"]:
            assert os.path.isfile(os.path.join(RAM_DIR, c["trace_rel"])), f"Missing trace: {c['trace_rel']}"

    if args.dry_run:
        for idx, j in enumerate(jobs_sorted, 1):
            print(f"  [{idx:2d}] s{j['seed']} {j['kind']:5s} {os.path.basename(j['bin']):25s} {j['rel']:36s} cfg={os.path.basename(j['cfg'])}")
        print(f"Dry-run checks PASS: {len(jobs_sorted)} jobs, all binaries/configs/traces verified.")
        return

    prov = {
        "git_commit": n1.get_git_commit(),
        MAIN_BIN: n1.file_sha256(MAIN_BIN),
        XPROD_BIN: n1.file_sha256(XPROD_BIN),
    }
    t0 = time.time()
    done = 0
    fails = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(run_job, j, args.force, prov) for j in jobs_sorted]
        for fut in as_completed(futs):
            seed, rel, rc, dt, skipped = fut.result()
            done += 1
            tag = "SKIP" if skipped else ("OK" if rc == 0 else f"FAIL({rc})")
            print(f"[{done:2d}/{len(jobs_sorted)}] s{seed} {tag:8s} {dt:6.1f}s  {rel}", flush=True)
            if rc != 0:
                fails.append((seed, rel, rc))
    print(f"Completed {done}/{len(jobs_sorted)} in {time.time()-t0:.1f}s | failures={len(fails)}")
    if fails:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
