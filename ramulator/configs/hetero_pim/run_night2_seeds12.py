#!/usr/bin/env python3
"""
Night 2 Unattended Batch Launcher (Seeds 1 & 2, 114 Runs Total = 57 x 2):
  - Group 1 (48 runs): Bidirectional L<->T (switch_ep = 3 on Seed 1, 7 on Seed 2; pim_job_order_seed = -1)
  - Group 2 (18 runs): Mid-job Low->High splices m in {5, 20, 40} (S06 1.50x, 2M, 16-core High-intensity mix (6 unique SPEC2006 High traces replicated across 16 cores, matching evaluate_policies.py))
  - Group 3 (24 runs): Job-size scaling {0.5x, 1.0x, 1.5x} prop 1.75x + fixed 1,419,856 (order_seed = seed)
  - Group 4 (24 runs): Kernel hetero at 0.5x @ 6M (order_seed = -1 single-kernel, seed mixed-kernel)

Reuses build_jobs() & helpers from run_night1_seed0.py.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import run_night1_seed0 as n1


def run_one_seed(seed, job, force=False, provenance=None):
    rel, cfg_wsl, extra, traces = job
    rdir_win = os.path.join(n1.ROOT_WIN, "ramulator", "results", "hetero_pim", f"seed{seed}", rel.replace("/", os.sep))
    rdir_wsl = f"{n1.ROOT_WSL}/ramulator/results/hetero_pim/seed{seed}/{rel}"
    os.makedirs(rdir_win, exist_ok=True)
    if not force and n1.is_done(rdir_win):
        return seed, rel, 0, 0.0, True

    cmd_parts = [
        n1.RAM_BIN, cfg_wsl, "--mode=cpu",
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
        cfg_win = os.path.join(n1.CFG_DIR_WIN, os.path.basename(cfg_wsl))
        prov = provenance or {}
        with open(os.path.join(rdir_win, "done.json"), "w") as f:
            json.dump({
                "run": rel,
                "seed": seed,
                "rc": 0,
                "elapsed_s": round(dt, 2),
                "git_commit": prov.get("git_commit", n1.get_git_commit()),
                "binary_sha256": prov.get("binary_sha256", n1.file_sha256(n1.RAM_BIN_WIN)),
                "cfg_sha256": n1.file_sha256(cfg_win),
                "cmd": shell_cmd,
            }, f, indent=2)
    return seed, rel, proc.returncode, dt, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2])
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--regen-cfgs", action="store_true")
    args = ap.parse_args()

    n1.write_policy_cfgs(regen=args.regen_cfgs)
    all_jobs = []
    for seed in args.seeds:
        for j in n1.build_jobs(seed=seed):
            all_jobs.append((seed, j))

    print(f"Prepared {len(all_jobs)} Night 2 jobs across seeds {args.seeds} (workers={args.workers}).")
    if args.dry_run:
        for seed in args.seeds:
            sj = n1.build_jobs(seed=seed)
            print(f"\n--- Seed {seed} ({len(sj)} runs) ---")
            for rel, cfg, extra, _ in sj:
                if rel.endswith("/eblc"):
                    print(f"  [seed={seed}] {rel:28s} cfg={os.path.basename(cfg)} {' '.join(extra)}")
        return

    prov = {"git_commit": n1.get_git_commit(), "binary_sha256": n1.file_sha256(n1.RAM_BIN_WIN)}
    t_start = time.time()
    done_cnt = 0
    fails = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(run_one_seed, s, j, args.force, prov) for s, j in all_jobs]
        for fut in as_completed(futs):
            seed, rel, rc, dt, skipped = fut.result()
            done_cnt += 1
            tag = "SKIP" if skipped else ("OK" if rc == 0 else f"FAIL({rc})")
            print(f"[{done_cnt:3d}/{len(all_jobs)}] s{seed} {tag:8s} {dt:6.1f}s  {rel}", flush=True)
            if rc != 0:
                fails.append((seed, rel, rc))
    print(f"Finished {done_cnt}/{len(all_jobs)} in {time.time() - t_start:.1f}s | failures={len(fails)}")
    if fails:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
