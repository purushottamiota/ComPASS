#!/usr/bin/env python3
"""
Task A3.2: Aggregate & Freeze Track A 3-Seed CSV Bundle under
ramulator/results/hetero_pim/frozen_3seed/:
  - pim_calibration_profile.csv
  - trackA_per_job_metrics.csv
  - trackA_run_summary.csv
  - trackA_dynamic_epochs.csv.gz   (compressed for git <50MB hygiene)
  - trackA_figB_dynamic_slice.csv  (ch=0 Group 1 stress + Group 2 splice trajectories for Fig B)

Matches column schema from EBLC_TrackA_3Day_Plan.xlsx (Dynamics & CSV Schema).
"""
import csv
import glob
import gzip
import math
import os
import shutil

ROOT_WIN = r"c:\Users\purushottam\Desktop\memory_project"
RES_HET = os.path.join(ROOT_WIN, "ramulator", "results", "hetero_pim")
OUT_DIR = os.path.join(RES_HET, "frozen_3seed")

SEEDS = [0, 1, 2]
POLICIES = ["at090", "at098", "eblc"]

CAL_TICKS = {
    ("GEMV", 32768): 354653,
    ("GEMV", 65536): 709928,
    ("GEMV", 98304): 1064530,
    ("ADD", 32768): 983950,
    ("ADD", 65536): 1966391,
    ("MUL", 32768): 983950,
    ("MUL", 65536): 1966391,
    ("ReLU", 32768): 1076922,
    ("ReLU", 65536): 2151963,
    ("RELU", 32768): 1076922,
    ("RELU", 65536): 2151963,
}


def parse_stats(path):
    d = {}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for ln in f:
            s = ln.split("#")[0].strip()
            if not s:
                continue
            p = s.split()
            if len(p) >= 2:
                try:
                    d[p[0]] = float(p[1]) if ("." in p[1] or "e" in p[1].lower()) else int(p[1])
                except ValueError:
                    pass
    return d


def suite_from_sc(sc):
    return "spec2026" if sc.startswith("s26_") else "spec2006"


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    # 1. Copy verified pim_calibration_profile.csv into frozen_3seed/
    cal_src = os.path.join(RES_HET, "pim_calibration_profile.csv")
    cal_dst = os.path.join(OUT_DIR, "pim_calibration_profile.csv")
    shutil.copy2(cal_src, cal_dst)

    # Load precomputed A3.1 energy & EDP table
    e_csv = os.path.join(OUT_DIR, "trackA_energy_edp_runs.csv")
    assert os.path.isfile(e_csv), "Run a31_replay_divider_energy.py before a32_freeze_trackA_csvs.py"
    energy_by_run = {}
    with open(e_csv, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            energy_by_run[(int(r["seed"]), r["group"], r["scenario_id"], r["policy"])] = r

    scenarios = sorted(
        (os.path.basename(g), os.path.basename(s))
        for g in glob.glob(os.path.join(RES_HET, "seed0", "group*"))
        for s in glob.glob(os.path.join(g, "*"))
        if os.path.isdir(s)
    )
    assert len(scenarios) == 19

    figb_targets = {
        "s06_g1_l2t_215_125", "s06_g1_t2l_125_215",
        "s26_g1_l2t_215_125", "s26_g1_t2l_125_215",
        "s06_splice_m5", "s06_splice_m20", "s06_splice_m40",
    }

    per_job_p = os.path.join(OUT_DIR, "trackA_per_job_metrics.csv")
    run_sum_p = os.path.join(OUT_DIR, "trackA_run_summary.csv")
    dyn_gz_p = os.path.join(OUT_DIR, "trackA_dynamic_epochs.csv.gz")
    figb_p = os.path.join(OUT_DIR, "trackA_figB_dynamic_slice.csv")

    job_cols = [
        "suite", "scenario_id", "seed", "policy", "ch_id", "job_id",
        "phase_tag", "kernel_name", "job_size", "release_s", "deadline_T",
        "complete_C", "C_over_T", "qos_pass", "p_boost_onset_ep", "n_settle_ep", "max_P_used",
    ]
    run_cols = [
        "suite", "group", "scenario_id", "seed", "policy",
        "agg_ipc", "uncap_ipc", "aca_ipc", "phase1_ipc", "phase2_ipc",
        "job_qos_pct", "ch_qos_pct", "wrst_over_T", "transient_misses", "jobs_per_ch_min",
        "mode_prea", "useless_acts", "addr_overflow", "max_host_util", "cas_conserved",
        "avg_8rank_active_pct", "e_tot_nj", "e_per_burst_nj", "edp_host_idx",
        "total_refi_updates", "total_div_ck",
        "post_sw_cpu_cycles", "unfin_cores_at_sw",
    ]
    ep_cols = [
        "suite", "scenario_id", "seed", "policy", "ch_id", "job_id", "epoch_idx",
        "target_mult", "job_size", "recent_rate", "ema_rate", "cum_rate", "blended_rate",
        "slack_ratio", "at_risk", "base_N", "effective_N", "host_util", "turn_P",
        "prev_p_boosted", "min_epochs", "divider_ck",
    ]

    with (
        open(per_job_p, "w", newline="", encoding="utf-8") as fj,
        open(run_sum_p, "w", newline="", encoding="utf-8") as fr,
        gzip.open(dyn_gz_p, "wt", newline="", encoding="utf-8") as fe,
        open(figb_p, "w", newline="", encoding="utf-8") as fb,
    ):
        wj = csv.DictWriter(fj, fieldnames=job_cols)
        wr = csv.DictWriter(fr, fieldnames=run_cols)
        we = csv.DictWriter(fe, fieldnames=ep_cols)
        wb = csv.DictWriter(fb, fieldnames=ep_cols)
        wj.writeheader()
        wr.writeheader()
        we.writeheader()
        wb.writeheader()

        job_cnt = 0
        run_cnt = 0
        ep_cnt = 0
        figb_cnt = 0

        for seed in SEEDS:
            switch_ep = {0: 5, 1: 3, 2: 7}[seed]
            for grp, sc in scenarios:
                suite = suite_from_sc(sc)
                for pol in POLICIES:
                    rdir = os.path.join(RES_HET, f"seed{seed}", grp, sc, pol)
                    st = parse_stats(os.path.join(rdir, "run.stats"))
                    erow = energy_by_run[(seed, grp, sc, pol)]

                    prefix = "eblc" if pol == "eblc" else "atblc"
                    div_ck_ep = 140 if pol == "eblc" else 0
                    tot_refi_updates = 0
                    max_hutil = 0.0

                    # Track per-(ch, job_id) settling epochs for base_N
                    n_settle_map = {}

                    for ch in range(4):
                        tl_path = os.path.join(rdir, f"{prefix}_N_timeline_ch{ch}.csv")
                        with open(tl_path, encoding="utf-8") as tf:
                            trows = list(csv.DictReader(tf))
                        tot_refi_updates += len(trows)
                        by_job = {}
                        for tr in trows:
                            jid = int(tr["job_id"])
                            by_job.setdefault(jid, []).append(tr)
                            hu = float(tr["host_util"])
                            if hu > max_hutil:
                                max_hutil = hu

                            jsz = int(tr["job_size"])
                            ttgt = int(tr["target_T"])
                            kt = tr["kernel"].strip()
                            base_t = CAL_TICKS.get((kt, jsz), 709928)
                            tmult = ttgt / base_t if base_t else 0.0
                            ep_row = {
                                "suite": suite,
                                "scenario_id": sc,
                                "seed": seed,
                                "policy": pol,
                                "ch_id": ch,
                                "job_id": jid,
                                "epoch_idx": int(tr["epoch_idx"]),
                                "target_mult": f"{tmult:.2f}",
                                "job_size": jsz,
                                "recent_rate": tr["recent_rate"],
                                "ema_rate": tr["ema_rate"],
                                "cum_rate": tr["cum_rate"],
                                "blended_rate": tr.get("qos_rate", ""),
                                "slack_ratio": tr.get("qos_slack_ratio", ""),
                                "at_risk": int(tr["qos_at_risk"]) if "qos_at_risk" in tr else 0,
                                "base_N": int(tr["base_N"]),
                                "effective_N": int(tr["effective_N"]),
                                "host_util": tr["host_util"],
                                "turn_P": int(tr["turn_P"]),
                                "prev_p_boosted": int(tr["prev_p_boosted"]),
                                "min_epochs": int(tr["min_epochs"]),
                                "divider_ck": div_ck_ep,
                            }
                            we.writerow(ep_row)
                            ep_cnt += 1
                            if sc in figb_targets and ch == 0:
                                wb.writerow(ep_row)
                                figb_cnt += 1

                        for jid, jrows in by_job.items():
                            if "l2t" in sc and grp == "group1" and jid >= switch_ep:
                                hit = [i + 1 for i, x in enumerate(jrows) if int(x["base_N"]) <= 16]
                                n_settle_map[(ch, jid)] = hit[0] if hit else -1
                            elif "t2l" in sc and grp == "group1" and jid >= switch_ep:
                                hit = [i + 1 for i, x in enumerate(jrows) if int(x["base_N"]) >= 128]
                                n_settle_map[(ch, jid)] = hit[0] if hit else -1
                            else:
                                n_settle_map[(ch, jid)] = -1

                    # Read per-job metrics across ch0..3
                    all_jobs = []
                    ch_pass_list = []
                    ch_comp_cnts = []
                    ch0_sched_starts = {}
                    for ch in range(4):
                        jp = os.path.join(rdir, f"pim_jobs_ch{ch}.csv")
                        with open(jp, encoding="utf-8") as jf:
                            jrows = list(csv.DictReader(jf))
                        comp_cnt = 0
                        ch_miss = 0
                        for jr in jrows:
                            jid = int(jr["job"])
                            comp = int(jr["completed"])
                            s_rel = int(jr["sched_start"])
                            if ch == 0:
                                ch0_sched_starts[jid] = s_rel
                            ttgt = int(jr["target_T"])
                            sdur = int(jr["sched_dur"])
                            jsz = int(jr["job_size"])
                            kt = jr["kernel"].strip()
                            qpass = 1 if (comp == 1 and sdur <= ttgt) else 0
                            if comp == 1:
                                comp_cnt += 1
                            if qpass == 0:
                                ch_miss += 1
                            if grp == "group1":
                                ptag = "P1" if jid < switch_ep else "P2"
                            elif grp == "group2":
                                ptag = "G2_splice"
                            elif grp == "group3":
                                ptag = "G3_size"
                            else:
                                ptag = "G4_kernel"

                            wj.writerow({
                                "suite": suite,
                                "scenario_id": sc,
                                "seed": seed,
                                "policy": pol,
                                "ch_id": ch,
                                "job_id": jid,
                                "phase_tag": ptag,
                                "kernel_name": kt,
                                "job_size": jsz,
                                "release_s": s_rel,
                                "deadline_T": ttgt,
                                "complete_C": int(jr["end_clk"]),
                                "C_over_T": f"{sdur / ttgt:.6f}" if ttgt else "0.0",
                                "qos_pass": qpass,
                                "p_boost_onset_ep": int(jr["p_boost_onset_ep"]),
                                "n_settle_ep": n_settle_map.get((ch, jid), -1),
                                "max_P_used": int(jr["max_P_used"]),
                            })
                            job_cnt += 1
                            all_jobs.append((comp, sdur, ttgt, jid))
                        ch_pass_list.append(100.0 if ch_miss == 0 else 0.0)
                        ch_comp_cnts.append(comp_cnt)

                    tot_j = len(all_jobs)
                    tot_miss = sum(1 for c, sd, tt, _ in all_jobs if c == 0 or sd > tt)
                    job_qos_pct = 100.0 * (tot_j - tot_miss) / tot_j if tot_j else 0.0
                    ch_qos_pct = sum(ch_pass_list) / 4.0
                    wrst_ct = max((sd / tt for c, sd, tt, _ in all_jobs if tt > 0), default=0.0)
                    trans_miss = sum(
                        1 for c, sd, tt, jid in all_jobs
                        if (grp == "group1" and jid >= switch_ep and (c == 0 or sd > tt))
                    )

                    # Host & phase IPCs
                    agg_ipc = float(erow["ipc_capped"])
                    uncap_ipc = float(erow["uncap_ipc"])
                    aca_dcyc = st.get("ramulator.all_cores_active_dram_cycles", 0)
                    chks = sorted(int(k.split("_")[-1]) for k in st if k.startswith("ramulator.win_chk_insts_"))
                    mx_chk = max((t for t in chks if t <= aca_dcyc), default=0)
                    aca_ipc = (
                        st[f"ramulator.win_chk_insts_{mx_chk}"] / st[f"ramulator.win_chk_cpu_cycles_{mx_chk}"]
                        if mx_chk and st.get(f"ramulator.win_chk_cpu_cycles_{mx_chk}", 0)
                        else 0.0
                    )
                    jids = sorted(int(k.split("_")[-1]) for k in st if k.startswith("ramulator.win_job_insts_"))
                    p1_i = sum(st[f"ramulator.win_job_insts_{j}"] for j in jids if j < switch_ep)
                    p1_c = sum(st[f"ramulator.win_job_cpu_cycles_{j}"] for j in jids if j < switch_ep)
                    p2_i = sum(st[f"ramulator.win_job_insts_{j}"] for j in jids if j >= switch_ep)
                    p2_c = sum(st[f"ramulator.win_job_cpu_cycles_{j}"] for j in jids if j >= switch_ep)
                    p1_ipc = p1_i / p1_c if p1_c else 0.0
                    p2_ipc = p2_i / p2_c if p2_c else 0.0

                    mode_prea = sum(st.get(f"ramulator.prea_count_{c}", 0) for c in range(4))
                    uact = sum(st.get(f"ramulator.useless_activates_{c}_core", 0) for c in range(4))
                    ovf = st.get("ramulator.addr_overflow_requests", 0)
                    rd_t = sum(st.get(f"ramulator.rd_count_{c}", 0) for c in range(4))
                    wr_t = sum(st.get(f"ramulator.wr_count_{c}", 0) for c in range(4))
                    h_r = sum(st.get(f"ramulator.host_requests_served_{c}", 0) for c in range(4))
                    p_r = sum(st.get(f"ramulator.pim_requests_served_{c}", 0) for c in range(4))
                    cas_diff = abs((rd_t + wr_t) - (h_r + p_r))

                    if grp == "group1":
                        switch_cpu_cycles = round(ch0_sched_starts[switch_ep] * 0.75)
                        post_sw_cpu_cycles = int(st["ramulator.cpu_cycles"]) - switch_cpu_cycles
                        unfin_cores_at_sw = sum(
                            1 for c in range(16) if st[f"ramulator.record_cycs_core_{c}"] > switch_cpu_cycles
                        )
                    else:
                        post_sw_cpu_cycles = 0
                        unfin_cores_at_sw = 0

                    wr.writerow({
                        "suite": suite,
                        "group": grp,
                        "scenario_id": sc,
                        "seed": seed,
                        "policy": pol,
                        "agg_ipc": f"{agg_ipc:.4f}",
                        "uncap_ipc": f"{uncap_ipc:.4f}",
                        "aca_ipc": f"{aca_ipc:.4f}",
                        "phase1_ipc": f"{p1_ipc:.4f}",
                        "phase2_ipc": f"{p2_ipc:.4f}",
                        "job_qos_pct": f"{job_qos_pct:.2f}",
                        "ch_qos_pct": f"{ch_qos_pct:.2f}",
                        "wrst_over_T": f"{wrst_ct:.4f}",
                        "transient_misses": trans_miss,
                        "jobs_per_ch_min": min(ch_comp_cnts),
                        "mode_prea": mode_prea,
                        "useless_acts": uact,
                        "addr_overflow": ovf,
                        "max_host_util": f"{max_hutil:.6f}",
                        "cas_conserved": 1 if cas_diff <= 256 else 0,
                        "avg_8rank_active_pct": erow["avg_8rank_active_pct"],
                        "e_tot_nj": erow["e_tot_nj"],
                        "e_per_burst_nj": erow["e_per_burst_nj"],
                        "edp_host_idx": erow["edp_host_idx"],
                        "total_refi_updates": tot_refi_updates,
                        "total_div_ck": tot_refi_updates * div_ck_ep,
                        "post_sw_cpu_cycles": post_sw_cpu_cycles,
                        "unfin_cores_at_sw": unfin_cores_at_sw,
                    })
                    run_cnt += 1

    print(f"Frozen Track A CSV bundle written under {OUT_DIR}:")
    for fn in sorted(os.listdir(OUT_DIR)):
        p = os.path.join(OUT_DIR, fn)
        sz_mb = os.path.getsize(p) / (1024.0 * 1024.0)
        print(f"  {fn:34s} {sz_mb:6.2f} MB")
    print(f"Row counts: run_summary={run_cnt}, per_job={job_cnt}, dynamic_epochs={ep_cnt}, figB_slice={figb_cnt}")


if __name__ == "__main__":
    main()
