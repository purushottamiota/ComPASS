#!/usr/bin/env python3
"""
Task A3.4 (Fix #6): Run 4 isolated Seed 0 dynamic attribution controls on the
frozen `ramulator/ramulator` binary (zero C++ edits, separate from `seed0/`):

  Scenarios (6M insts/core, Seed 0):
    1. s06_g1_l2t_215_125  (Bidirectional L->T 2.15x -> 1.25x switch at job 5)
    2. s06_g3_fixed_200    (Job-size scaling {0.5x, 1.0x, 1.5x} @ fixed 1,419,856 WCK)

  New variants (under `ramulator/results/hetero_pim/attribution_s0/`):
    - eblc_p64   : E-BLC (`base_eblc_6m.cfg`) + `--eblc-qos-max-p-mult 1` (clamped to `max_p_mult=2`, `P<=128` by frozen `Controller.h:1706`)
    - at090_p256 : AT-BLC 0.90T (`base_at090_6m.cfg`) + `--p-limit 256`

Compares all 4 attribution points per scenario:
  AT-0.90T P=64, AT-0.90T P=256, E-BLC P<=128 (clamped mult=2), Full E-BLC P<=256
and writes:
  - ramulator/results/hetero_pim/frozen_3seed/trackA_dynamic_attribution_s0.csv
  - ramulator/results/hetero_pim/frozen_3seed/dynamic_attribution_s0.md
"""
import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import a31_replay_divider_energy as a31  # noqa: E402

ROOT_WIN = r"c:\Users\purushottam\Desktop\memory_project"
ROOT_WSL = "/mnt/c/Users/purushottam/Desktop/memory_project"
RAM_BIN_WIN = os.path.join(ROOT_WIN, "ramulator", "ramulator")
RAM_BIN_WSL = f"{ROOT_WSL}/ramulator/ramulator"
CFG_DIR_WSL = f"{ROOT_WSL}/ramulator/configs/hetero_pim"
RES_HET_WIN = os.path.join(ROOT_WIN, "ramulator", "results", "hetero_pim")
ATTR_WIN = os.path.join(RES_HET_WIN, "attribution_s0")
ATTR_WSL = f"{ROOT_WSL}/ramulator/results/hetero_pim/attribution_s0"
OUT_DIR = os.path.join(RES_HET_WIN, "frozen_3seed")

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

SCENARIO_SPECS = [
    (
        "group1",
        "s06_g1_l2t_215_125",
        ["--pim-job-seq", "1.0x:2.15x:GEMV:5,1.0x:1.25x:GEMV:1",
         "--pim-job-repeat-mode", "hold_last", "--pim-job-order-seed", "-1", "--pim-hetero-log", "on"],
    ),
    (
        "group3",
        "s06_g3_fixed_200",
        ["--pim-job-seq", "0.5x:1419856:GEMV:2,1.0x:1419856:GEMV:2,1.5x:1419856:GEMV:2",
         "--pim-job-repeat-mode", "cycle", "--pim-job-order-seed", "0", "--pim-hetero-log", "on"],
    ),
]


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for ch in iter(lambda: f.read(1048576), b""):
            h.update(ch)
    return h.hexdigest()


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


def run_one(sc, variant, cfg_wsl, extra_variant, extra_sc, force=False):
    rdir_win = os.path.join(ATTR_WIN, sc, variant)
    rdir_wsl = f"{ATTR_WSL}/{sc}/{variant}"
    os.makedirs(rdir_win, exist_ok=True)
    if not force and is_done(rdir_win):
        return sc, variant, 0, 0.0, True

    cmd_parts = [
        RAM_BIN_WSL, cfg_wsl, "--mode=cpu",
        "--stats", f"{rdir_wsl}/run.stats",
        "--results-dir", rdir_wsl,
        "--random-seed", "0",
        *extra_variant,
        *extra_sc,
        *S06_MIX0,
    ]
    shell_cmd = " ".join(f'"{c}"' if (" " in c or "," in c or ":" in c) else c for c in cmd_parts)
    t0 = time.time()
    proc = subprocess.run(
        ["wsl", "bash", "-c", f"{shell_cmd} > \"{rdir_wsl}/run.log\" 2>&1"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    dt = time.time() - t0
    if proc.returncode == 0 and os.path.isfile(os.path.join(rdir_win, "run.stats")):
        with open(os.path.join(rdir_win, "done.json"), "w", encoding="utf-8") as f:
            json.dump({
                "scenario_id": sc,
                "variant": variant,
                "seed": 0,
                "rc": 0,
                "elapsed_s": round(dt, 2),
                "binary_sha256": file_sha256(RAM_BIN_WIN),
            }, f, indent=2)
    return sc, variant, proc.returncode, dt, False


def collect_metrics(rdir, variant_lbl, policy_kind, sc, grp):
    st = a31.parse_stats(os.path.join(rdir, "run.stats"))
    eng = a31.compute_energy_single(rdir, k_prea=4, trfc_ns=210.0, use_8rank_act=True)
    uact = sum(int(st.get(f"ramulator.useless_activates_{c}_core", 0)) for c in range(4))
    mode_prea = sum(int(st.get(f"ramulator.prea_count_{c}", 0)) for c in range(4))

    prefix = "eblc" if policy_kind == "eblc" else "atblc"
    max_hu = 0.0
    max_turn_p = 0
    for ch in range(4):
        with open(os.path.join(rdir, f"{prefix}_N_timeline_ch{ch}.csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                max_hu = max(max_hu, float(r["host_util"]))
                max_turn_p = max(max_turn_p, int(r["turn_P"]))

    tot_j = 0
    tot_miss = 0
    wrst_ct = 0.0
    comp_per_ch = []
    max_p_job = 0
    for ch in range(4):
        with open(os.path.join(rdir, f"pim_jobs_ch{ch}.csv"), encoding="utf-8") as f:
            jrows = list(csv.DictReader(f))
        comp = 0
        for jr in jrows:
            tot_j += 1
            c = int(jr["completed"])
            sd = int(jr["sched_dur"])
            tt = int(jr["target_T"])
            max_p_job = max(max_p_job, int(jr["max_P_used"]))
            if c == 1:
                comp += 1
            if c == 0 or sd > tt:
                tot_miss += 1
            if tt > 0:
                wrst_ct = max(wrst_ct, sd / tt)
        comp_per_ch.append(comp)

    job_qos = 100.0 * (tot_j - tot_miss) / tot_j if tot_j else 0.0
    return {
        "group": grp,
        "scenario_id": sc,
        "variant": variant_lbl,
        "agg_ipc": f"{eng['ipc_capped']:.4f}",
        "uncap_ipc": f"{eng['uncap_ipc']:.4f}",
        "job_qos_pct": f"{job_qos:.2f}",
        "wrst_over_T": f"{wrst_ct:.4f}",
        "jobs_per_ch_min": min(comp_per_ch),
        "useless_acts": uact,
        "mode_prea": mode_prea,
        "e_per_burst_nj": f"{eng['e_per_burst_nj']:.6f}",
        "edp_host_idx": f"{eng['edp_host_idx']:.6f}",
        "max_host_util": f"{max_hu:.6f}",
        "max_P_used": max(max_p_job, max_turn_p),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    assert os.path.isfile(RAM_BIN_WIN), f"Missing frozen binary: {RAM_BIN_WIN}"
    bin_hash = file_sha256(RAM_BIN_WIN)
    print(f"Using ramulator binary SHA256={bin_hash}")

    tasks = []
    for _, sc, extra_sc in SCENARIO_SPECS:
        tasks.append((sc, "eblc_p64", f"{CFG_DIR_WSL}/base_eblc_6m.cfg", ["--eblc-qos-max-p-mult", "1"], extra_sc))
        tasks.append((sc, "at090_p256", f"{CFG_DIR_WSL}/base_at090_6m.cfg", ["--p-limit", "256"], extra_sc))

    os.makedirs(ATTR_WIN, exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(run_one, *t, args.force) for t in tasks]
        for fut in as_completed(futs):
            sc, var, rc, dt, skipped = fut.result()
            tag = "SKIP" if skipped else ("OK" if rc == 0 else f"FAIL({rc})")
            print(f"  {sc:18s} {var:11s} -> {tag} ({dt:.1f}s)", flush=True)
            assert rc == 0, f"Run failed: {sc}/{var}"

    rows = []
    for grp, sc, _ in SCENARIO_SPECS:
        s0_base = os.path.join(RES_HET_WIN, "seed0", grp, sc)
        at_base = os.path.join(ATTR_WIN, sc)
        points = [
            ("AT-0.90T P=64", "at090", os.path.join(s0_base, "at090")),
            ("AT-0.90T P=256", "at090", os.path.join(at_base, "at090_p256")),
            ("E-BLC P<=128 (clamped mult=2)", "eblc", os.path.join(at_base, "eblc_p64")),
            ("Full E-BLC P<=256", "eblc", os.path.join(s0_base, "eblc")),
        ]
        for v_lbl, p_kind, rdir in points:
            rows.append(collect_metrics(rdir, v_lbl, p_kind, sc, grp))

    cols = [
        "group", "scenario_id", "variant", "agg_ipc", "uncap_ipc", "job_qos_pct",
        "wrst_over_T", "jobs_per_ch_min", "useless_acts", "mode_prea",
        "e_per_burst_nj", "edp_host_idx", "max_host_util", "max_P_used",
    ]
    csv_out = os.path.join(OUT_DIR, "trackA_dynamic_attribution_s0.csv")
    with open(csv_out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    md = [
        "# Seed 0 Dynamic Mechanism Attribution Controls (`attribution_s0`)",
        "",
        f"- **Binary SHA256:** `{bin_hash}` (frozen `pim-hetero-v1`, zero C++ edits)",
        "- **Isolates two mechanisms on Seed 0 (`6M` insts/core):**",
        "  1. `AT-0.90T P=256` (`--p-limit 256` on `AT-BLC 0.90T`): static wide PIM burst without BLP, PREA-Look, or closed-loop slack pacing.",
        "  2. `E-BLC P<=128 (clamped mult=2)` (`--eblc-qos-max-p-mult 1` on `E-BLC`): in the untouched `pim-hetero-v1` binary (`Controller.h:1706`), `eblc_qos_max_p_mult` is clamped to `[2, 4]`, so passing `1` caps escalation at `max_p_mult=2` (`P in {64, 128}` with `-0.02` trigger threshold) rather than disabling `P` escalation completely (`max_P=64` would require a C++ change).",
        "",
    ]
    for _, sc, _ in SCENARIO_SPECS:
        sc_rows = [r for r in rows if r["scenario_id"] == sc]
        base = sc_rows[0]
        b_ipc = float(base["agg_ipc"])
        b_edp = float(base["edp_host_idx"])
        md.append(f"## `{sc}`")
        md.append("| Configuration | `agg_ipc` (Δ vs AT-64) | `Job QoS%` | `Wrst C/T` | `Useless_ACTs` | `Mode_PREA` | `E/burst (nJ)` | `EDP_host` (Δ vs AT-64) | `max_P` |")
        md.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for r in sc_rows:
            dipc = (float(r["agg_ipc"]) / b_ipc - 1.0) * 100.0
            dedp = (float(r["edp_host_idx"]) / b_edp - 1.0) * 100.0
            md.append(
                f"| `{r['variant']}` | {r['agg_ipc']} ({dipc:+.2f}%) | {r['job_qos_pct']}% | {r['wrst_over_T']} | "
                f"{int(r['useless_acts']):,} | {int(r['mode_prea']):,} | {float(r['e_per_burst_nj']):.4f} | "
                f"{float(r['edp_host_idx']):.5f} ({dedp:+.2f}%) | {r['max_P_used']} |"
            )
        md.append("")

    md_out = os.path.join(OUT_DIR, "dynamic_attribution_s0.md")
    with open(md_out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")
    print(f"Wrote {csv_out}\nWrote {md_out}")


if __name__ == "__main__":
    main()
