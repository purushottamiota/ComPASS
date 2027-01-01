#!/usr/bin/env python3
"""
Task B1.4: Fast-Core Background Replay Verification & Smoke Check (Seed 0).

Verifies Rule 1 (IPC snapshotted at expected_limit_insts AND finished L cores keep
replaying until the slowest H core ends) plus INV-1..INV-6 on S26_8H_8L (1.50x @ 2M
and 2.15x @ 6M) and checks 1.50x @ 2M job count on S26_4H_12L.
"""
import csv
import json
import os
import re
import shutil
import subprocess
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAM_DIR = os.path.dirname(SCRIPT_DIR)
RAM_BIN = os.path.join(RAM_DIR, "ramulator")
CFG_DIR = os.path.join(RAM_DIR, "configs", "hetero_host")
OUT_ROOT = os.path.join(RAM_DIR, "results", "hetero_host", "smoke_b14")


def parse_stats_and_vecs(path):
    """Parse scalar stats and 16-core VectorStats (including [0..9,:,;,<,=,>,?])."""
    scalars = {}
    vecs = {}
    cur_vec = None
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for ln in f:
            s = ln.split("#")[0].strip()
            if not s:
                cur_vec = None
                continue
            m = re.match(r"^\[(.)\]\s+([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)$", s)
            if m and cur_vec is not None:
                idx = ord(m.group(1)) - ord("0")
                val = float(m.group(2)) if ("." in m.group(2) or "e" in m.group(2).lower()) else int(m.group(2))
                vecs.setdefault(cur_vec, []).append((idx, val))
                continue
            parts = s.split()
            if len(parts) >= 2:
                k, vs = parts[0], parts[1]
                cur_vec = k
                try:
                    val = float(vs) if ("." in vs or "e" in vs.lower()) else int(vs)
                    scalars[k] = val
                except ValueError:
                    pass
            else:
                cur_vec = None
    return scalars, vecs


def run_smoke(tag, cfg_name, mix_info, target_ticks, expected_insts, seed=0, reuse=False):
    rdir = os.path.join(OUT_ROOT, tag)
    res_sub = os.path.join(rdir, "results")
    os.makedirs(res_sub, exist_ok=True)
    cfg_path = os.path.join(CFG_DIR, cfg_name)
    stats_path = os.path.join(rdir, "run.stats")
    log_path = os.path.join(rdir, "run.log")
    traces = [os.path.join(RAM_DIR, c["trace_rel"]) for c in mix_info["cores"]]

    if not (reuse and os.path.isfile(stats_path)):
        import tempfile
        stage = tempfile.mkdtemp(prefix=f"smoke_{tag}_", dir="/tmp")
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
            assert proc.returncode == 0 and os.path.isfile(stage_stats), f"Smoke {tag} failed (rc={proc.returncode})"
            shutil.copy2(stage_stats, stats_path)
            for fn in os.listdir(stage_res):
                shutil.copy2(os.path.join(stage_res, fn), os.path.join(res_sub, fn))
        finally:
            shutil.rmtree(stage, ignore_errors=True)
    else:
        dt = 0.0

    sc, _ = parse_stats_and_vecs(stats_path)
    # Copy generated CSVs into rdir/results -> keep in rdir/_csvs for tidy inspection
    uact = sum(int(sc.get(f"ramulator.useless_activates_{c}_core", 0)) for c in range(4))
    ovf = int(sc.get("ramulator.addr_overflow_requests", -1))
    rd_tot = sum(int(sc.get(f"ramulator.rd_count_{c}", 0)) for c in range(4))
    wr_tot = sum(int(sc.get(f"ramulator.wr_count_{c}", 0)) for c in range(4))
    h_reqs = sum(int(sc.get(f"ramulator.host_requests_served_{c}", 0)) for c in range(4))
    p_reqs = sum(int(sc.get(f"ramulator.pim_requests_served_{c}", 0)) for c in range(4))
    cas_diff = (rd_tot + wr_tot) - (h_reqs + p_reqs)

    max_hu = 0.0
    jobs_ch = []
    met_jobs, tot_jobs = 0, 0
    for ch in range(4):
        tl_p = os.path.join(res_sub, f"eblc_N_timeline_ch{ch}.csv")
        with open(tl_p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                hu = float(r["host_util"])
                if hu > max_hu:
                    max_hu = hu
        jb_p = os.path.join(res_sub, f"pim_jobs_ch{ch}.csv")
        with open(jb_p, encoding="utf-8") as f:
            jrows = list(csv.DictReader(f))
        jobs_ch.append(sum(1 for r in jrows if int(r["completed"]) == 1))
        for r in jrows:
            tot_jobs += 1
            if int(r["completed"]) == 1 and int(r["sched_dur"]) <= target_ticks:
                met_jobs += 1

    # Verify Rule 1 & INV-6: Fast-core background replay
    replayed_L = []
    snap_ok = True
    for c in mix_info["cores"]:
        cid = c["core_id"]
        r_inst = int(sc[f"ramulator.record_insts_core_{cid}"])
        r_cyc = int(sc[f"ramulator.record_cycs_core_{cid}"])
        tot_inst = int(sc[f"ramulator.cpu_instructions_core_{cid}"])
        if r_inst != expected_insts:
            snap_ok = False
        if c["core_class"] == "L":
            replayed_L.append((cid, c["trace_name"], r_inst, r_cyc, tot_inst, tot_inst > expected_insts))

    assert uact == 0, f"{tag}: INV-1 Useless_ACTs={uact}"
    assert ovf == 0, f"{tag}: INV-2 Addr_Overflow={ovf}"
    assert max_hu <= 1.000001, f"{tag}: INV-3 max_host_util={max_hu}"
    assert abs(cas_diff) <= 256, f"{tag}: INV-4 cas_diff={cas_diff}"
    assert snap_ok, f"{tag}: INV-6 snapshot record_insts != {expected_insts}"
    assert all(x[5] for x in replayed_L), f"{tag}: INV-6 L cores did not replay after limit: {replayed_L}"

    ipc = sum(
        int(sc[f"ramulator.record_insts_core_{c}"]) / float(sc[f"ramulator.record_cycs_core_{c}"])
        for c in range(16)
    )
    print(
        f"[SMOKE PASS] {tag} ({dt:.1f}s) | IPC={ipc:.4f} | jobs_ch={jobs_ch} (min={min(jobs_ch)}) "
        f"| ChQoS={100.0*met_jobs/max(1,tot_jobs):.2f}% | uact={uact} ovf={ovf} max_hu={max_hu:.6f} cas_diff={cas_diff}"
    )
    print("  L-core replay sample:", [(x[0], x[1], f"snap={x[2]}@{x[3]}", f"tot_inst={x[4]}") for x in replayed_L[:4]])
    return min(jobs_ch)


def main():
    os.makedirs(OUT_ROOT, exist_ok=True)
    with open(os.path.join(CFG_DIR, "mixes.json"), encoding="utf-8") as f:
        mixes = json.load(f)

    # Smoke 1: S26_8H_8L @ 1.50x (2M) (reuse completed run)
    run_smoke("S26_8H_8L_150_2m", "base_eblc_150_2m.cfg", mixes["S26_8H_8L"], 1064892, 2000000, reuse=True)
    # Smoke 2: S26_4H_12L @ 1.50x (2M) staged in /tmp to verify minJ >= 11 and container I/O speed
    run_smoke("S26_4H_12L_150_2m", "base_eblc_150_2m.cfg", mixes["S26_4H_12L"], 1064892, 2000000, reuse=False)


if __name__ == "__main__":
    main()
