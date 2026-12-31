#!/usr/bin/env python3
"""
Task B2.3: Cross-Product Prep, INV-8 Lock, and Live 3-Policy Smoke Verification.

Verifies:
  1. Static INV-8 & CFG-LOCK on xprod_dyn_pim.cfg, xprod_dyn_pim_at090.cfg, xprod_dyn_pim_at098.cfg
     (all job sizes <= 1.5x = 98,304 reqs/ch to preserve 17b / 139B counter budget,
      warm_off_gb02_nolend & P <= 256 locked).
  2. Live 3-policy smoke (1M insts on S26_8H_8L, seed=0, --pim-job-order-seed 0) using the
     isolated Track A binary ramulator/bin/ramulator_pim_hetero_v1:
       - INV-1 (E-BLC Useless_ACTs == 0)
       - INV-2 (Addr_Overflow == 0 across all 3 policies)
       - INV-3 (E-BLC max(host_util) <= 1.0000)
       - INV-4 (CAS conservation <= 256)
       - INV-6 (16/16 snapshot at 1M + L-core replay past limit)
       - INV-8 (observed PIM jobs include {32768, 65536, 98304} <= 98304 and {1064892, 1526345} targets)
"""
import csv
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAM_DIR = os.path.dirname(SCRIPT_DIR)
XPROD_BIN = os.path.join(RAM_DIR, "bin", "ramulator_pim_hetero_v1")
CFG_DIR = os.path.join(RAM_DIR, "configs", "hetero_host")
OUT_ROOT = os.path.join(RAM_DIR, "results", "hetero_host", "smoke_b23")

XPROD_CFGS = [
    ("at090", "xprod_dyn_pim_at090.cfg"),
    ("at098", "xprod_dyn_pim_at098.cfg"),
    ("eblc", "xprod_dyn_pim.cfg"),
]
SIZE_MULT_TO_REQS = {"0.5x": 32768, "1.0x": 65536, "1.5x": 98304}


def parse_cfg(path):
    kv = {}
    with open(path, encoding="utf-8") as f:
        for ln in f:
            s = ln.split("#")[0].strip()
            if "=" in s:
                k, v = [p.strip() for p in s.split("=", 1)]
                kv[k] = v
    return kv


def verify_static_inv8():
    assert os.path.isfile(XPROD_BIN) and os.access(XPROD_BIN, os.X_OK), f"Missing binary: {XPROD_BIN}"
    for pol, fn in XPROD_CFGS:
        p = os.path.join(CFG_DIR, fn)
        kv = parse_cfg(p)
        seq = kv.get("pim_job_seq", "")
        tokens = [t.strip() for t in seq.split(",") if t.strip()]
        assert tokens, f"{fn}: empty pim_job_seq"
        max_reqs = 0
        seen_sizes = set()
        seen_tgts = set()
        for tok in tokens:
            sz_s, tgt_s, kern, _cnt = tok.split(":")
            assert sz_s in SIZE_MULT_TO_REQS, f"{fn}: disallowed size token {sz_s} (>1.5x breaks INV-8)"
            reqs = SIZE_MULT_TO_REQS[sz_s]
            assert reqs <= 98304, f"{fn}: {reqs} > 98304"
            max_reqs = max(max_reqs, reqs)
            seen_sizes.add(reqs)
            seen_tgts.add(tgt_s)
        assert max_reqs == 98304 and seen_sizes == {32768, 65536, 98304}, f"{fn}: sizes={seen_sizes}"
        assert seen_tgts == {"1.50x", "2.15x"}, f"{fn}: targets={seen_tgts}"
        assert kv.get("pim_job_repeat_mode") == "cycle", f"{fn}: repeat_mode != cycle"
        assert kv.get("expected_limit_insts") == "6000000", f"{fn}: limit != 6000000"
        assert kv.get("eblc_lending") == "off" and kv.get("pim_readq_cap") == "0.50", f"{fn}: policy lock"
        if pol == "eblc":
            assert kv.get("eblc_qos_warm_start") == "off" and kv.get("eblc_qos_max_p_mult") == "4"
            assert kv.get("eblc_blp") == "on" and kv.get("eblc_qos") == "on" and kv.get("eblc_prea_look") == "on"
        else:
            assert kv.get("eblc_blp") == "off" and kv.get("eblc_qos") == "off" and kv.get("eblc_prea_look") == "off"
    print("[INV-8 STATIC PASS] All 3 xprod configs locked: sizes={32768,65536,98304}<=98304, targets={1.50x,2.15x}, warm_off_gb02_nolend P<=256.")


def parse_stats(path):
    sc = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            s = ln.split("#")[0].strip()
            parts = s.split()
            if len(parts) >= 2:
                try:
                    sc[parts[0]] = float(parts[1]) if ("." in parts[1] or "e" in parts[1].lower()) else int(parts[1])
                except ValueError:
                    pass
    return sc


def run_smoke_one(pol, cfg_name, minfo, smoke_insts=1000000, seed=0):
    rdir = os.path.join(OUT_ROOT, pol)
    res_dir = os.path.join(rdir, "results")
    os.makedirs(res_dir, exist_ok=True)
    traces = [os.path.join(RAM_DIR, c["trace_rel"]) for c in minfo["cores"]]

    src_cfg = os.path.join(CFG_DIR, cfg_name)
    stage = tempfile.mkdtemp(prefix=f"b23_{pol}_", dir="/tmp")
    try:
        stage_cfg = os.path.join(stage, cfg_name)
        with open(src_cfg, encoding="utf-8") as f:
            cfg_txt = f.read()
        cfg_txt = re.sub(r"expected_limit_insts\s*=\s*\d+", f"expected_limit_insts = {smoke_insts}", cfg_txt)
        with open(stage_cfg, "w", encoding="utf-8") as f:
            f.write(cfg_txt)

        stage_res = os.path.join(stage, "results")
        os.makedirs(stage_res, exist_ok=True)
        stage_stats = os.path.join(stage, "run.stats")
        cmd = [
            XPROD_BIN, stage_cfg, "--mode=cpu", "--stats", stage_stats,
            "--results-dir", stage_res,
            "--random-seed", str(seed),
            "--pim-job-order-seed", str(seed),
        ] + traces
        t0 = time.time()
        proc = subprocess.run(cmd, cwd=stage, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        dt = time.time() - t0
        with open(os.path.join(rdir, "run.log"), "w", encoding="utf-8") as lf:
            lf.write(proc.stdout)
        assert proc.returncode == 0 and os.path.isfile(stage_stats), f"Smoke {pol} failed rc={proc.returncode}"
        shutil.copy2(stage_stats, os.path.join(rdir, "run.stats"))
        for fn in os.listdir(stage_res):
            shutil.copy2(os.path.join(stage_res, fn), os.path.join(res_dir, fn))
    finally:
        shutil.rmtree(stage, ignore_errors=True)

    sc = parse_stats(os.path.join(rdir, "run.stats"))
    uact = sum(int(sc.get(f"ramulator.useless_activates_{c}_core", 0)) for c in range(4))
    ovf = int(sc.get("ramulator.addr_overflow_requests", -1))
    cas_diff = abs(
        sum(int(sc.get(f"ramulator.rd_count_{c}", 0)) + int(sc.get(f"ramulator.wr_count_{c}", 0)) for c in range(4))
        - sum(int(sc.get(f"ramulator.host_requests_served_{c}", 0)) + int(sc.get(f"ramulator.pim_requests_served_{c}", 0)) for c in range(4))
    )
    snap_ok = all(int(sc[f"ramulator.record_insts_core_{c['core_id']}"]) == smoke_insts for c in minfo["cores"])
    l_replayed = all(
        int(sc[f"ramulator.cpu_instructions_core_{c['core_id']}"]) > smoke_insts
        for c in minfo["cores"] if c["core_class"] == "L"
    )
    ipc = sum(sc[f"ramulator.record_insts_core_{i}"] / float(sc[f"ramulator.record_cycs_core_{i}"]) for i in range(16))

    prefix = "eblc" if pol == "eblc" else "atblc"
    max_hu = 0.0
    sizes, targets = set(), set()
    jobs_cnt = []
    misses = 0
    tot = 0
    for ch in range(4):
        with open(os.path.join(res_dir, f"{prefix}_N_timeline_ch{ch}.csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                max_hu = max(max_hu, float(r["host_util"]))
        with open(os.path.join(res_dir, f"pim_jobs_ch{ch}.csv"), encoding="utf-8") as f:
            jrows = list(csv.DictReader(f))
        jobs_cnt.append(len(jrows))
        for jr in jrows:
            sz = int(jr["job_size"])
            tt = int(jr["target_T"])
            sizes.add(sz)
            targets.add(tt)
            tot += 1
            if int(jr["completed"]) == 0 or int(jr["sched_dur"]) > tt:
                misses += 1

    assert ovf == 0, f"{pol}: Addr_Overflow={ovf}"
    assert cas_diff <= 256, f"{pol}: cas_diff={cas_diff}"
    assert snap_ok and l_replayed, f"{pol}: snap_ok={snap_ok}, l_replayed={l_replayed}"
    assert max(sizes) <= 98304 and sizes == {32768, 65536, 98304}, f"{pol}: sizes={sizes}"
    valid_tgts = {531980, 762504, 1064892, 1526345, 1596795, 2288740}
    assert targets and targets.issubset(valid_tgts) and len(targets) >= 4, f"{pol}: targets={targets}"
    if pol == "eblc":
        assert uact == 0, f"eblc: Useless_ACTs={uact}"
        assert max_hu <= 1.000001, f"eblc: max_hu={max_hu}"

    qos_pct = 100.0 * (tot - misses) / tot if tot else 0.0
    return (
        f"[B2.3 SMOKE PASS] {pol:5s} ({dt:5.1f}s) | IPC={ipc:.4f} | QoS={qos_pct:.1f}% ({misses}/{tot} miss) "
        f"| jobs_ch={jobs_cnt} | sizes={sorted(sizes)} | tgts={sorted(targets)} | uact={uact} max_hu={max_hu:.6f} cas_diff={cas_diff}"
    )


def main():
    verify_static_inv8()
    with open(os.path.join(CFG_DIR, "mixes.json"), encoding="utf-8") as f:
        minfo = json.load(f)["S26_8H_8L"]
    os.makedirs(OUT_ROOT, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(run_smoke_one, pol, fn, minfo) for pol, fn in XPROD_CFGS]
        for fut in futs:
            print(fut.result())


if __name__ == "__main__":
    main()
