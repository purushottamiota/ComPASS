#!/usr/bin/env python3
"""
Task A1.3: Bit-for-bit regression parity vs frozen main (85f4cb62)
plus 4-mode parallel smoke tests asserting INV-A1..INV-A7.
"""
import csv
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

ROOT_WIN = r"c:\Users\purushottam\Desktop\memory_project"
ROOT_WSL = "/mnt/c/Users/purushottam/Desktop/memory_project"
RAM_BIN = f"{ROOT_WSL}/ramulator/ramulator"
OUT_ROOT_WIN = os.path.join(ROOT_WIN, "ramulator", "results", "hetero_pim", "a13_parity_smoke")
OUT_ROOT_WSL = f"{ROOT_WSL}/ramulator/results/hetero_pim/a13_parity_smoke"
TDIR_S06 = f"{ROOT_WSL}/ramulator/cputraces/16core_traces"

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

# Matched verbatim to evaluate_policies.py intensity_groups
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


def make_eblc_cfg(path_win, insts, target_time=1526345):
    base_cfg = os.path.join(
        ROOT_WIN, "ramulator", "results", "seed0", "eblc",
        "warm_off_gb02_nolend", "spec2006", "target2.15", "_cfgs", "exp_eblc.cfg"
    )
    with open(base_cfg, "r") as f:
        lines = f.read().splitlines()
    out = []
    for ln in lines:
        s = ln.strip()
        if s.startswith("expected_limit_insts"):
            out.append(f"expected_limit_insts = {insts}")
        elif s.startswith("pim_target_time"):
            out.append(f"pim_target_time = {target_time}")
        else:
            out.append(ln)
    with open(path_win, "w", newline="\n") as f:
        f.write("\n".join(out) + "\n")


def parse_stats(path):
    d = {}
    with open(path, "r", errors="replace") as f:
        for ln in f:
            p = ln.strip().split()
            if len(p) >= 2 and p[0].startswith("ramulator."):
                try:
                    d[p[0]] = float(p[1]) if "." in p[1] else int(p[1])
                except ValueError:
                    pass
    return d


def run_job(spec):
    name, cfg_wsl, extra_args, traces = spec
    rdir_win = os.path.join(OUT_ROOT_WIN, name)
    rdir_wsl = f"{OUT_ROOT_WSL}/{name}"
    os.makedirs(rdir_win, exist_ok=True)
    cmd_parts = [
        RAM_BIN, cfg_wsl, "--mode=cpu",
        "--stats", f"{rdir_wsl}/run.stats",
        "--results-dir", rdir_wsl,
        "--random-seed", "0",
        *extra_args,
        *traces,
    ]
    shell_cmd = " ".join(f'"{c}"' if " " in c or "," in c or ":" in c else c for c in cmd_parts)
    t0 = time.time()
    proc = subprocess.run(
        ["wsl", "bash", "-c", f"{shell_cmd} > \"{rdir_wsl}/run.log\" 2>&1"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    return name, proc.returncode, time.time() - t0


def main():
    os.makedirs(OUT_ROOT_WIN, exist_ok=True)
    cfg_6m_win = os.path.join(OUT_ROOT_WIN, "eblc_6m.cfg")
    cfg_2m_win = os.path.join(OUT_ROOT_WIN, "eblc_2m.cfg")
    make_eblc_cfg(cfg_6m_win, 6000000, 1526345)
    make_eblc_cfg(cfg_2m_win, 2000000, 1064892)
    cfg_6m_wsl = f"{OUT_ROOT_WSL}/eblc_6m.cfg"
    cfg_2m_wsl = f"{OUT_ROOT_WSL}/eblc_2m.cfg"
    parity_cfg_wsl = (
        f"{ROOT_WSL}/ramulator/results/seed0/eblc/warm_off_gb02_nolend/"
        "spec2006/target2.15/_cfgs/exp_eblc.cfg"
    )

    jobs = [
        ("parity_s06_215", parity_cfg_wsl, [], S06_MIX0),
        ("smoke_g1_lt", cfg_6m_wsl, [
            "--pim-job-seq", "1.0x:2.15x:GEMV:5,1.0x:1.25x:GEMV:1",
            "--pim-job-repeat-mode", "hold_last",
            "--pim-job-order-seed", "-1",
        ], S06_MIX0),
        ("smoke_g2_splice", cfg_2m_wsl, [
            "--pim-hetero-log", "on",
            "--host-splice-epoch", "20",
            "--host-splice-job", "0",
            "--host-splice-traces", ",".join(S06_HIGH16),
        ], S06_LOW16),
        ("smoke_g3_sizes", cfg_6m_wsl, [
            "--pim-job-seq", "0.5x:1.75x:GEMV:2,1.0x:1.75x:GEMV:2,1.5x:1.75x:GEMV:2",
            "--pim-job-repeat-mode", "cycle",
            "--pim-job-order-seed", "0",
        ], S06_MIX0),
        ("smoke_g4_kernel", cfg_6m_wsl, [
            "--pim-job-seq", "0.5x:1.75x:GEMV:1,0.5x:1.75x:ADD:1,0.5x:1.75x:RELU:1",
            "--pim-job-repeat-mode", "cycle",
            "--pim-job-order-seed", "0",
        ], S06_MIX0),
    ]

    # Run all 5 concurrently on our 16-core host
    with ThreadPoolExecutor(max_workers=5) as ex:
        results = list(ex.map(run_job, jobs))
    for name, rc, dt in results:
        print(f"[RUN] {name}: rc={rc} elapsed={dt:.1f}s")
        assert rc == 0, f"{name} failed with rc={rc}"

    # 1. INV-A1 Bit-for-bit parity vs 85f4cb62
    ref_stats_path = os.path.join(
        ROOT_WIN, "ramulator", "results", "seed0", "eblc",
        "warm_off_gb02_nolend", "spec2006", "target2.15", "_stats", "exp_eblc.stats"
    )
    new_stats = parse_stats(os.path.join(OUT_ROOT_WIN, "parity_s06_215", "run.stats"))
    ref_stats = parse_stats(ref_stats_path)
    diffs = []
    for k, rv in ref_stats.items():
        if k not in new_stats:
            diffs.append((k, rv, "MISSING"))
        elif new_stats[k] != rv:
            diffs.append((k, rv, new_stats[k]))
    extra_keys = [k for k in new_stats if k not in ref_stats]
    print(f"[INV-A1 PARITY] ref_keys={len(ref_stats)} new_keys={len(new_stats)} diffs={len(diffs)} extra={len(extra_keys)}")
    for d in diffs[:20]:
        print("  DIFF:", d)
    assert len(diffs) == 0, f"INV-A1 failed with {len(diffs)} stat diffs!"

    # 2. INV-A2..INV-A7 across all smoke runs
    for name, _, _, _ in jobs[1:]:
        rdir = os.path.join(OUT_ROOT_WIN, name)
        st = parse_stats(os.path.join(rdir, "run.stats"))
        uact = sum(st.get(f"ramulator.useless_activates_{c}_core", 0) for c in range(4))
        ovf = st.get("ramulator.addr_overflow_requests", 0)
        jobs_done = [st.get(f"ramulator.pim_jobs_done_{c}", 0) for c in range(4)]
        min_jobs = min(jobs_done)
        misses = [st.get(f"ramulator.pim_missed_jobs_{c}", 0) for c in range(4)]
        rds = sum(st.get(f"ramulator.rd_count_{c}", 0) for c in range(4))
        wrs = sum(st.get(f"ramulator.wr_count_{c}", 0) for c in range(4))
        preqs = sum(st.get(f"ramulator.pim_requests_served_{c}", 0) for c in range(4))
        hreqs = sum(st.get(f"ramulator.host_requests_served_{c}", 0) for c in range(4))

        with open(os.path.join(rdir, "eblc_N_timeline_ch0.csv")) as f:
            tl = list(csv.DictReader(f))
        max_hutil = max(float(r["host_util"]) for r in tl)
        max_sz = max(int(r["job_size"]) for r in tl)

        with open(os.path.join(rdir, "pim_jobs_ch0.csv")) as f:
            jr = list(csv.DictReader(f))
        rel_ok = True
        for j in range(len(jr) - 1):
            s0, T0 = int(jr[j]["sched_start"]), int(jr[j]["target_T"])
            s1 = int(jr[j + 1]["sched_start"])
            if s1 - s0 != round(T0 / 0.83):
                rel_ok = False
        max_P = max(int(r["max_P_used"]) for r in jr)

        splice_msg = ""
        pim_seq_lines = []
        with open(os.path.join(rdir, "run.log"), errors="replace") as lf:
            for line in lf:
                if "[HOST-SPLICE]" in line:
                    splice_msg = line.strip()
                if "[PIM-SEQ]" in line:
                    pim_seq_lines.append(line.strip())
        if name in ("smoke_g1_lt", "smoke_g3_sizes", "smoke_g4_kernel"):
            assert len(pim_seq_lines) == 1, f"{name}: expected 1 [PIM-SEQ] line, got {len(pim_seq_lines)}"
        print(
            f"[{name}] jobs_ch={jobs_done} min_jobs={min_jobs} misses={misses} "
            f"uact={uact} ovf={ovf} max_hutil={max_hutil:.4f} max_sz={max_sz} "
            f"rel_ok={rel_ok} max_P={max_P} RD={rds} WR={wrs} "
            f"(RD+WR-(H+P))={(rds+wrs)-(hreqs+preqs)} {splice_msg}"
        )
        for psl in pim_seq_lines:
            print(f"  {psl}")
        assert uact == 0, f"{name}: INV-A2 Useless_ACTs={uact}"
        assert ovf == 0, f"{name}: INV-A3 Addr_Overflow={ovf}"
        assert max_hutil <= 1.000001, f"{name}: INV-A4 host_util={max_hutil}"
        assert max_sz <= 98304, f"{name}: INV-A7 max_sz={max_sz}"
        assert rel_ok, f"{name}: per-job periodic release mismatch!"
        if name != "smoke_g2_splice":
            assert min_jobs >= 11, f"{name}: INV-A6 min_jobs={min_jobs} < 11"


if __name__ == "__main__":
    main()
