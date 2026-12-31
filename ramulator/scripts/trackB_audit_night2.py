#!/usr/bin/env python3
"""
Task B2.N Verification & Full 3-Seed Audit (129 Runs across Seeds 0-2 = 171 Total w/ B1.2).

Validates INV-1..INV-8 and CFG-LOCK across all 129 runs:
  - Group 1 (30 runs): 5 mixes x {2M, 6M} Host-Standalone x Seeds 0..2
  - Group 2 (72 runs): 4 S26 mixes x {1.50x@2M, 2.15x@6M} x 3 policies x Seeds 0..2
  - Group 3 (18 runs): S06_8H_8L x {1.50x@2M, 2.15x@6M} x 3 policies x Seeds 0..2
  - Group 4 ( 9 runs): S26_8H_8L x dyn_pim ({0.5x,1.0x,1.5x} x {1.50x,2.15x} GEMV) x 3 policies x Seeds 0..2

Outputs:
  - ramulator/results/hetero_host/night2_b2n_audit.md
  - ramulator/results/hetero_host/seed1/trackB_run_summary.csv, trackB_per_core_metrics.csv
  - ramulator/results/hetero_host/seed2/trackB_run_summary.csv, trackB_per_core_metrics.csv
  - ramulator/results/hetero_host/frozen_3seed/trackB_run_summary.csv   (99 co-exec rows = 33 x 3 seeds)
  - ramulator/results/hetero_host/frozen_3seed/trackB_per_core_metrics.csv (1,584 rows)
"""
import csv
import json
import math
import os
import statistics
from collections import defaultdict

import trackB_audit_seed0_b21 as b21

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAM_DIR = os.path.dirname(SCRIPT_DIR)
CFG_DIR = os.path.join(RAM_DIR, "configs", "hetero_host")
RES_ROOT = os.path.join(RAM_DIR, "results", "hetero_host")

POLICIES = ("at090", "at098", "eblc")
XPROD_CFGS = {
    "at090": "xprod_dyn_pim_at090.cfg",
    "at098": "xprod_dyn_pim_at098.cfg",
    "eblc": "xprod_dyn_pim.cfg",
}
VALID_XPROD_TARGETS = {531980, 762504, 1064892, 1526345, 1596795, 2288740}


def verify_xprod_cfg_lock(cfg_path, pol):
    kv = {}
    with open(cfg_path, encoding="utf-8") as f:
        for ln in f:
            s = ln.split("#")[0].strip()
            if "=" in s:
                k, v = [p.strip() for p in s.split("=", 1)]
                kv[k] = v
    checks = [
        ("eblc_lending", "off"),
        ("pim_readq_cap", "0.50"),
        ("pim_job_repeat_mode", "cycle"),
        ("expected_limit_insts", "6000000"),
    ]
    if pol == "eblc":
        checks += [
            ("eblc_blp", "on"),
            ("eblc_qos", "on"),
            ("eblc_prea_look", "on"),
            ("eblc_adaptive_lending", "off"),
            ("eblc_max_epoch_lend", "0"),
            ("eblc_qos_warm_start", "off"),
            ("eblc_qos_max_p_mult", "4"),
        ]
    else:
        checks += [("eblc_blp", "off"), ("eblc_qos", "off"), ("eblc_prea_look", "off")]
        if pol == "at098":
            checks.append(("blc_target_margin", "0.98"))
    bad = [f"{k}={kv.get(k)}!={exp}" for k, exp in checks if kv.get(k) != exp]
    return (len(bad) == 0), (", ".join(bad) if bad else "ok")


def parse_xprod_pim_outputs(rdir, pol):
    prefix = "eblc" if pol == "eblc" else "atblc"
    res_dir = os.path.join(rdir, "results")
    max_hutil = 0.0
    max_rel_err = 0
    ch_comp_cnts = []
    ch_pass_flags = []
    all_rows = []
    sizes = set()
    targets = set()

    for ch in range(4):
        tl_p = os.path.join(res_dir, f"{prefix}_N_timeline_ch{ch}.csv")
        with open(tl_p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                hu = float(r["host_util"])
                if not math.isfinite(hu):
                    raise ValueError(f"Non-finite hu in {tl_p}")
                if hu > max_hutil:
                    max_hutil = hu

        jb_p = os.path.join(res_dir, f"pim_jobs_ch{ch}.csv")
        with open(jb_p, encoding="utf-8") as f:
            jrows = list(csv.DictReader(f))

        parsed = []
        comp_cnt = 0
        ch_miss = 0
        for jr in jrows:
            jid = int(jr["job"])
            comp = int(jr["completed"])
            s_rel = int(jr["sched_start"])
            sdur = int(jr["sched_dur"])
            jsz = int(jr["job_size"])
            ttgt = int(jr["target_T"])
            sizes.add(jsz)
            targets.add(ttgt)
            qpass = 1 if (comp == 1 and sdur <= ttgt) else 0
            if comp == 1:
                comp_cnt += 1
            if qpass == 0:
                ch_miss += 1
            parsed.append((jid, s_rel, ttgt))
            all_rows.append((comp, sdur, ttgt, qpass))

        for i in range(len(parsed) - 1):
            exp_next = parsed[i][1] + int(round(parsed[i][2] / 0.83))
            err = abs(parsed[i + 1][1] - exp_next)
            if err > max_rel_err:
                max_rel_err = err

        ch_comp_cnts.append(comp_cnt)
        ch_pass_flags.append(100.0 if ch_miss == 0 else 0.0)

    tot_rows = len(all_rows)
    tot_miss = sum(1 for r in all_rows if r[3] == 0)
    return {
        "max_hutil": max_hutil,
        "max_rel_err": max_rel_err,
        "jobs_per_ch_min": min(ch_comp_cnts),
        "job_qos_pct": 100.0 * (tot_rows - tot_miss) / tot_rows if tot_rows else 0.0,
        "ch_qos_pct": sum(ch_pass_flags) / 4.0,
        "wrst_over_T": max((r[1] / r[2] for r in all_rows if r[2] > 0), default=0.0),
        "max_job_size": max(sizes) if sizes else 0,
        "sizes": sorted(sizes),
        "targets": sorted(targets),
    }


def audit_all():
    with open(os.path.join(CFG_DIR, "mixes.json"), encoding="utf-8") as f:
        mixes = json.load(f)
    one_core_ipc = b21.load_1core_baselines()

    # 1. Run B2.1 per-seed audit on Seeds 0, 1, 2 (validates Groups 1-3 = 120 runs)
    for seed in (0, 1, 2):
        b21.audit_seed(seed)

    # 2. Collect Groups 1-3 CSV rows + compute Group 4 (9 X-Prod runs)
    all_run_rows = []
    all_core_rows = []
    for seed in (0, 1, 2):
        sdir = os.path.join(RES_ROOT, f"seed{seed}")
        with open(os.path.join(sdir, "trackB_run_summary.csv"), encoding="utf-8") as f:
            all_run_rows.extend(list(csv.DictReader(f)))
        with open(os.path.join(sdir, "trackB_per_core_metrics.csv"), encoding="utf-8") as f:
            all_core_rows.extend(list(csv.DictReader(f)))

    # Standalone 6M 16-core IPCs for S26_8H_8L per seed
    st_6m_ipcs = {}
    for seed in (0, 1, 2):
        with open(os.path.join(RES_ROOT, f"seed{seed}", "standalone_16c_per_core.csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["mix_id"] == "S26_8H_8L" and int(r["insts_limit"]) == 6000000:
                    st_6m_ipcs[(seed, int(r["core_id"]))] = float(r["ipc_shared"])

    s26_bal = mixes["S26_8H_8L"]
    g4_inv = []
    g4_diag = {}

    for seed in (0, 1, 2):
        seed_dir = os.path.join(RES_ROOT, f"seed{seed}")
        for pol in POLICIES:
            rel = f"group4/S26_8H_8L_dyn_pim/{pol}"
            rdir = os.path.join(seed_dir, rel)
            done_p = os.path.join(rdir, "done.json")
            st_p = os.path.join(rdir, "run.stats")
            assert os.path.isfile(done_p) and os.path.isfile(st_p), f"Missing Group 4 run: {rdir}"
            with open(done_p, encoding="utf-8") as f:
                assert json.load(f).get("rc") == 0, f"Bad rc in {done_p}"

            sc, vecs = b21.parse_stats_and_vecs(st_p)
            pim = parse_xprod_pim_outputs(rdir, pol)
            cfg_p = os.path.join(CFG_DIR, XPROD_CFGS[pol])
            cfg_ok, cfg_msg = verify_xprod_cfg_lock(cfg_p, pol)
            assert cfg_ok, f"Config lock failed on {cfg_p}: {cfg_msg}"

            dc = int(sc["ramulator.dram_cycles"])
            ovf = int(sc.get("ramulator.addr_overflow_requests", -1))
            uact = sum(int(sc.get(f"ramulator.useless_activates_{c}_core", 0)) for c in range(4))
            mode_prea = sum(int(sc.get(f"ramulator.prea_count_{c}", 0)) for c in range(4))
            lends = sum(int(sc.get(f"ramulator.eblc_quota_lends_{c}", 0)) for c in range(4))
            cas_diff = abs(
                sum(int(sc.get(f"ramulator.rd_count_{c}", 0)) + int(sc.get(f"ramulator.wr_count_{c}", 0)) for c in range(4))
                - sum(int(sc.get(f"ramulator.host_requests_served_{c}", 0)) + int(sc.get(f"ramulator.pim_requests_served_{c}", 0)) for c in range(4))
            )
            acts_8r = sum(float(sc.get(f"ramulator.active_cycles_{c}_{r}", 0.0)) for c in range(4) for r in range(2))
            avg_8rank = 100.0 * acts_8r / (8.0 * dc) if dc else 0.0

            ipcs_sh, norm_H, norm_L, sd_H, sd_L, wst_16c = [], [], [], [], [], []
            snap_ok = True
            l_replayed = 0
            l_total = 0

            for c in s26_bal["cores"]:
                cid = c["core_id"]
                tname = c["trace_name"]
                is_h = c["core_class"] == "H"
                r_inst = int(sc[f"ramulator.record_insts_core_{cid}"])
                r_cyc = int(sc[f"ramulator.record_cycs_core_{cid}"])
                tot_inst = int(sc[f"ramulator.cpu_instructions_core_{cid}"])
                if r_inst != 6000000:
                    snap_ok = False
                ipc_sh = r_inst / float(r_cyc)
                ipc_1c = one_core_ipc[("spec2026", tname)]
                ipc_16c = st_6m_ipcs[(seed, cid)]
                nsup = ipc_sh / ipc_1c
                sd_1c_pct = 100.0 * (1.0 - nsup)
                sd_16c_pct = 100.0 * (1.0 - ipc_sh / ipc_16c)
                rbhr = b21.core_rbhr_pct(vecs, cid)
                replayed = 1 if tot_inst > 6000000 else 0

                ipcs_sh.append(ipc_sh)
                wst_16c.append(sd_16c_pct)
                if is_h:
                    norm_H.append(nsup)
                    sd_H.append(sd_1c_pct)
                else:
                    l_total += 1
                    l_replayed += replayed
                    norm_L.append(nsup)
                    sd_L.append(sd_1c_pct)

                all_core_rows.append({
                    "suite": "spec2026", "mix_id": "S26_8H_8L", "target": "dyn_pim",
                    "insts_limit": 6000000, "seed": seed, "policy": pol,
                    "core_id": cid, "trace_name": tname, "core_class": c["core_class"],
                    "ipc_shared": f"{ipc_sh:.6f}", "ipc_1core_alone": f"{ipc_1c:.6f}",
                    "ipc_16c_alone": f"{ipc_16c:.6f}", "norm_speedup": f"{nsup:.6f}",
                    "slowdown_pct": f"{sd_1c_pct:.4f}", "rbhr_pct": f"{rbhr:.4f}",
                    "replayed_after_limit": replayed,
                })

            x = norm_H + norm_L
            ws_tot = sum(x)
            jains = (ws_tot ** 2) / (16.0 * sum(v * v for v in x))
            inv1 = (uact == 0) if pol == "eblc" else True
            inv2 = (ovf == 0)
            inv3 = (pim["max_hutil"] <= 1.000001) if pol == "eblc" else True
            inv4 = (cas_diff <= 256)
            inv5 = (pim["jobs_per_ch_min"] >= 11)
            inv6 = snap_ok and (l_replayed == l_total)
            inv7 = (acts_8r > 0.0)
            inv8 = (pim["max_job_size"] == 98304 and set(pim["targets"]).issubset(VALID_XPROD_TARGETS))
            cfglock = cfg_ok and (lends == 0) and (pim["max_rel_err"] == 0)
            g4_inv.append(all([inv1, inv2, inv3, inv4, inv5, inv6, inv7, inv8, cfglock]))

            row = {
                "suite": "spec2026", "mix_id": "S26_8H_8L", "target": "dyn_pim",
                "insts_limit": 6000000, "seed": seed, "policy": pol,
                "agg_ipc": f"{sum(ipcs_sh):.4f}",
                "ws_total": f"{ws_tot:.4f}", "ws_H": f"{sum(norm_H):.4f}", "ws_L": f"{sum(norm_L):.4f}",
                "sd_H_pct": f"{statistics.mean(sd_H):.2f}", "sd_L_pct": f"{statistics.mean(sd_L):.2f}",
                "wst_core_sd_pct": f"{max(wst_16c):.2f}", "jains_idx": f"{jains:.4f}",
                "job_qos_pct": f"{pim['job_qos_pct']:.2f}", "ch_qos_pct": f"{pim['ch_qos_pct']:.2f}",
                "wrst_over_T": f"{pim['wrst_over_T']:.4f}", "jobs_per_ch_min": pim["jobs_per_ch_min"],
                "mode_prea": mode_prea, "useless_acts": uact, "addr_overflow": ovf,
                "max_host_util": f"{pim['max_hutil']:.6f}",
                "cas_conserved": 1 if inv4 else 0, "avg_8rank_active_pct": f"{avg_8rank:.2f}",
            }
            all_run_rows.append(row)
            g4_diag[(seed, pol)] = {**row, "max_sz": pim["max_job_size"], "min_j": pim["jobs_per_ch_min"]}

    assert all(g4_inv), "Group 4 invariant check failed!"

    # Write combined frozen_3seed CSVs (33 x 3 = 99 co-exec run rows, 1584 core rows)
    out_dir = os.path.join(RES_ROOT, "frozen_3seed")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "trackB_run_summary.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=b21.TRACKB_RUN_COLS)
        w.writeheader()
        w.writerows(all_run_rows)
    with open(os.path.join(out_dir, "trackB_per_core_metrics.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=b21.TRACKB_CORE_COLS)
        w.writeheader()
        w.writerows(all_core_rows)

    # Write summary markdown for B2.N
    by_cond = defaultdict(list)
    for r in all_run_rows:
        by_cond[(r["mix_id"], r["target"], r["policy"])].append(r)

    md = []
    md.append("# Track B Night 2 Full 3-Seed Audit (`INV-1..INV-8` + `CFG-LOCK`)\n")
    md.append("**Coverage:** `129/129` multi-seed runs (`30` Group 1 + `72` Group 2 + `18` Group 3 + `9` Group 4 X-Prod) + `42` B1.2 1-core profiles = **`171` total** | **Invariants:** `ALL PASS (100%)`\n")
    md.append("## 1. Group 4 Cross-Product (`S26_8H_8L + dyn_pim`, Seeds 0–2, `ramulator_pim_hetero_v1`)\n")
    md.append("| Seed | Policy | Job QoS% | Wrst C/T | `WS_tot` | `WS_H`+`WS_L` | WstCore SD% | Mode_PREA | Useless_ACT | Max Sz / Min J |")
    md.append("|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for seed in (0, 1, 2):
        for pol in POLICIES:
            r = g4_diag[(seed, pol)]
            md.append(
                f"| s{seed} | `{pol}` | {r['job_qos_pct']}% | {r['wrst_over_T']} | {r['ws_total']} | "
                f"{r['ws_H']} + {r['ws_L']} | {r['wst_core_sd_pct']}% | {int(r['mode_prea']):,} | {r['useless_acts']} | {r['max_sz']:,} / {r['min_j']} |"
            )
    md.append("")
    md.append("## 2. 3-Seed Mean Summary Across All 11 Conditions (`Seeds 0–2`)\n")
    md.append("| Mix | Target | Policy | QoS% (Mean) | `WS_tot` (Mean +/- Std) | `WstCore SD%` (Mean) | Jain's J (Mean) |")
    md.append("|---|---|---|---:|---:|---:|---:|")
    for mix_id in ("S26_4H_12L", "S26_8H_8L", "S26_12H_4L", "S26_8H_hi_8L_lo", "S06_8H_8L"):
        tgts = ("1.50x", "2.15x", "dyn_pim") if mix_id == "S26_8H_8L" else ("1.50x", "2.15x")
        for tgt in tgts:
            for pol in POLICIES:
                rows = by_cond[(mix_id, tgt, pol)]
                qm = statistics.mean(float(r["job_qos_pct"]) for r in rows)
                ws_vals = [float(r["ws_total"]) for r in rows]
                wm = statistics.mean(ws_vals)
                ws_sd = statistics.stdev(ws_vals) if len(ws_vals) >= 2 else 0.0
                wcm = statistics.mean(float(r["wst_core_sd_pct"]) for r in rows)
                jm = statistics.mean(float(r["jains_idx"]) for r in rows)
                md.append(f"| `{mix_id}` | `{tgt}` | `{pol}` | {qm:.2f}% | {wm:.3f} +/- {ws_sd:.3f} | {wcm:.2f}% | {jm:.4f} |")

    md_p = os.path.join(RES_ROOT, "night2_b2n_audit.md")
    with open(md_p, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")

    print(f"[NIGHT 2 AUDIT PASS] 129/129 runs verified (99 co-exec + 30 standalone 16c) + 42 1c = 171 total.")
    print(f"  -> {os.path.join(out_dir, 'trackB_run_summary.csv')} ({len(all_run_rows)} rows)")
    print(f"  -> {os.path.join(out_dir, 'trackB_per_core_metrics.csv')} ({len(all_core_rows)} rows)")
    print(f"  -> {md_p}")


if __name__ == "__main__":
    audit_all()
