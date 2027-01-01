#!/usr/bin/env python3
"""
Task B1.N: Night 1 Seed 0 Batch Launcher (40 Runs Total).

  - Group 1 (10 runs): All 5 frozen mixes x {2M, 6M} Host-Standalone (Seed 0)
  - Group 2 (24 runs): 4 S26 mixes x {1.50x @ 2M, 2.15x @ 6M} x {at090, at098, eblc} (Seed 0)
  - Group 3 ( 6 runs): S06_8H_8L x {1.50x @ 2M, 2.15x @ 6M} x {at090, at098, eblc} (Seed 0)

Total = 40 runs. Resumable via done.json; runs inside isolated staging/results dirs
and preserves .stats + _csvs cleanly without touching main branch code.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAM_DIR = os.path.dirname(SCRIPT_DIR)
RAM_BIN = os.path.join(RAM_DIR, "ramulator")
CFG_DIR = os.path.join(RAM_DIR, "configs", "hetero_host")
RES_ROOT = os.path.join(RAM_DIR, "results", "hetero_host")


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for ch in iter(lambda: f.read(1048576), b""):
            h.update(ch)
    return h.hexdigest()


def get_git_commit():
    p = subprocess.run(["git", "-C", RAM_DIR, "rev-parse", "--short", "HEAD"], stdout=subprocess.PIPE, text=True)
    return p.stdout.strip() if p.returncode == 0 else "unknown"


def build_jobs(seeds=(0,)):
    with open(os.path.join(CFG_DIR, "mixes.json"), encoding="utf-8") as f:
        mixes = json.load(f)

    jobs = []
    for seed in seeds:
        # Group 1: 16-Core Standalone (5 mixes x 2 limits = 10 runs/seed)
        for mix_id, minfo in mixes.items():
            for tag in ("2m", "6m"):
                jobs.append((
                    seed,
                    f"group1/{mix_id}_{tag}/standalone",
                    os.path.join(CFG_DIR, f"base_standalone_{tag}.cfg"),
                    minfo,
                    "standalone",
                    "none",
                    2000000 if tag == "2m" else 6000000,
                ))

        # Group 2: Host Hetero (S26) (4 mixes x 2 targets x 3 policies = 24 runs/seed)
        for mix_id in ("S26_4H_12L", "S26_8H_8L", "S26_12H_4L", "S26_8H_hi_8L_lo"):
            minfo = mixes[mix_id]
            for tgt_tag, itag, insts in (("150", "2m", 2000000), ("215", "6m", 6000000)):
                for pol in ("at090", "at098", "eblc"):
                    jobs.append((
                        seed,
                        f"group2/{mix_id}_{tgt_tag}_{itag}/{pol}",
                        os.path.join(CFG_DIR, f"base_{pol}_{tgt_tag}_{itag}.cfg"),
                        minfo,
                        pol,
                        "1.50x" if tgt_tag == "150" else "2.15x",
                        insts,
                    ))

        # Group 3: Host Hetero (S06) (1 mix x 2 targets x 3 policies = 6 runs/seed)
        minfo = mixes["S06_8H_8L"]
        for tgt_tag, itag, insts in (("150", "2m", 2000000), ("215", "6m", 6000000)):
            for pol in ("at090", "at098", "eblc"):
                jobs.append((
                    seed,
                    f"group3/S06_8H_8L_{tgt_tag}_{itag}/{pol}",
                    os.path.join(CFG_DIR, f"base_{pol}_{tgt_tag}_{itag}.cfg"),
                    minfo,
                    pol,
                    "1.50x" if tgt_tag == "150" else "2.15x",
                    insts,
                ))

    return jobs


def is_done(rdir):
    d = os.path.join(rdir, "done.json")
    s = os.path.join(rdir, "run.stats")
    if not (os.path.isfile(d) and os.path.isfile(s)):
        return False
    try:
        with open(d, encoding="utf-8") as f:
            return json.load(f).get("rc") == 0
    except Exception:
        return False


def run_one(job, force=False, prov=None):
    seed, rel, cfg_path, minfo, pol, tgt_lbl, insts = job
    rdir = os.path.join(RES_ROOT, f"seed{seed}", rel)
    res_sub = os.path.join(rdir, "results")
    os.makedirs(res_sub, exist_ok=True)
    if not force and is_done(rdir):
        return seed, rel, 0, 0.0, True

    traces = [os.path.join(RAM_DIR, c["trace_rel"]) for c in minfo["cores"]]
    stats_path = os.path.join(rdir, "run.stats")
    log_path = os.path.join(rdir, "run.log")

    stage = tempfile.mkdtemp(prefix=f"n1_{minfo['mix_id']}_{pol}_", dir="/tmp")
    try:
        stage_res = os.path.join(stage, "results")
        os.makedirs(stage_res, exist_ok=True)
        stage_stats = os.path.join(stage, "run.stats")
        cmd = [RAM_BIN, cfg_path, "--mode=cpu", "--stats", stage_stats, "--random-seed", str(seed)] + traces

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
                    "mix_id": minfo["mix_id"],
                    "suite": minfo["suite"],
                    "policy": pol,
                    "target": tgt_lbl,
                    "insts_limit": insts,
                    "rc": 0,
                    "elapsed_s": round(dt, 2),
                    "git_commit": prov.get("git_commit", get_git_commit()),
                    "binary_sha256": prov.get("binary_sha256", file_sha256(RAM_BIN)),
                    "cfg_sha256": file_sha256(cfg_path),
                }, df, indent=2)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return seed, rel, proc.returncode, dt, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--seeds", type=int, nargs="+", default=[0])
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    jobs = build_jobs(seeds=args.seeds)
    print(f"Prepared {len(jobs)} Track B jobs (seeds={args.seeds}, workers={args.workers}).")
    if args.dry_run:
        for s, rel, cfg, minfo, pol, tgt, insts in jobs:
            print(f"  [s{s}] {rel:40s} cfg={os.path.basename(cfg)}")
        return

    prov = {"git_commit": get_git_commit(), "binary_sha256": file_sha256(RAM_BIN)}
    t0 = time.time()
    done = 0
    fails = []
    # Run heaviest 6M jobs first to minimize tail stragglers across 8 workers
    jobs_sorted = sorted(jobs, key=lambda j: (-j[6], j[1]))
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(run_one, j, args.force, prov) for j in jobs_sorted]
        for fut in as_completed(futs):
            seed, rel, rc, dt, skipped = fut.result()
            done += 1
            tag = "SKIP" if skipped else ("OK" if rc == 0 else f"FAIL({rc})")
            print(f"[{done:2d}/{len(jobs)}] s{seed} {tag:8s} {dt:6.1f}s  {rel}", flush=True)
            if rc != 0:
                fails.append((seed, rel, rc))
    print(f"Completed {done}/{len(jobs)} in {time.time()-t0:.1f}s | failures={len(fails)}")
    if fails:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
