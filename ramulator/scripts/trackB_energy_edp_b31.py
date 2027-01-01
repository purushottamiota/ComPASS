#!/usr/bin/env python3
"""
Task B3.1 (Part 2 & 3): Micron Y4BM LPDDR5 Analytical Energy, Sensitivity & EDP Calculator.

Implements the exact Micron Y4BM (x16, 7500 Mb/s, WT) differential energy model from:
  - docs/lpddr5_energy_and_edp_model.md
  - ramulator/scripts/a31_replay_divider_energy.py (Track A parity)

Nominal parameters:
  - t_BL = 16 / 7.5 = 2.1333... ns (native Y4BM burst window)
  - k_PREA = 4 (conservative nominal mode-switch/refresh PREA multiplier)
  - tRFCab = 210.0 ns (simulated 8Gb JEDEC timing; 280.0 ns checked in sensitivity)
  - Standby power weighted by all-8-rank active_cycles_{c}_{r} dwell (INV-7)
  - Host_RD/Host_WR vs PIM_RD/PIM_WR split via read/write_transaction_bytes // 32

Sensitivity configurations verified across all 99 co-exec runs:
  - tRFCab = 280.0 ns (native Y4BM 12Gb refresh window)
  - k_PREA = 1 (1-bank PRE lower bound) and k_PREA = 16 (full-rank 16-bank PREA)
  - Constant P_IDD3N standby (vs exact 8-rank active_cycles dwell)
  - sym_all_prea (k=4 and k=16 including pim_row_prea_count) and asym +16x Row_PREA

Outputs:
  - ramulator/results/hetero_host/seed{0,1,2}/trackB_energy_edp.csv (33 co-exec rows each)
  - ramulator/results/hetero_host/seed{0,1,2}/standalone_16c_energy_edp.csv (10 standalone rows each)
  - ramulator/results/hetero_host/frozen_3seed/trackB_energy_edp.csv (99 rows, exact schema)
  - ramulator/results/hetero_host/frozen_3seed/trackB_energy_edp_3seed.csv (11-condition 3-seed summary)
  - ramulator/results/hetero_host/b31_energy_edp_report.md
"""
import csv
import math
import os
import statistics

import trackB_audit_seed0_b21 as b21

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAM_DIR = os.path.dirname(SCRIPT_DIR)
RES_ROOT = os.path.join(RAM_DIR, "results", "hetero_host")

SEEDS = (0, 1, 2)
POLICIES = ("at090", "at098", "eblc")

# Micron Y4BM (x16, 7500 Mb/s, WT) nominal power parameters (mW/die)
P_IDD2N_MW = 19.980
P_IDD3N_MW = 25.590
P_IDD0_MW = 37.980
P_IDD4R_CORE_MW = 466.230
P_IDD4R_IO_DELTA_MW = 57.700
P_IDD4W_CORE_MW = 312.180
P_IDD5_MW = 151.830

T_WCK_S = 0.3125e-9
T_RAS_NS = 42.50
T_RP_PB_NS = 18.75
T_BL_7500_NS = 16.0 / 7.5  # 2.133333... ns
N_REFI_WCK = 12480.0

E_ACT_1B_NJ = (P_IDD0_MW - P_IDD3N_MW) * T_RAS_NS * 1e-3
E_PRE_1B_NJ = (P_IDD0_MW - P_IDD2N_MW) * T_RP_PB_NS * 1e-3
E_PIM_ACT_NJ = (16.0 * 1.05 * (28.0 - 21.0) + 1.80 * (4.5 - 1.7)) * T_RAS_NS * 1e-3
E_RD_CORE_NJ = (P_IDD4R_CORE_MW - (P_IDD3N_MW - 0.300)) * T_BL_7500_NS * 1e-3
E_RD_IO_NJ = P_IDD4R_IO_DELTA_MW * T_BL_7500_NS * 1e-3
E_WR_CORE_NJ = (P_IDD4W_CORE_MW - (P_IDD3N_MW - 0.300)) * T_BL_7500_NS * 1e-3

TRACKB_ENERGY_COLS = [
    "suite", "mix_id", "target", "seed", "policy",
    "e_bg_nj", "e_ref_nj", "e_ras_nj", "e_cas_nj", "e_tot_nj",
    "total_bursts", "e_per_burst_nj", "edp_host_idx",
    "d_eb_vs_90_pct", "d_edp_vs_90_pct", "d_edp_vs_98_pct",
    "gmean_ipc_share_pct", "gmean_eb_share_pct",
]

STANDALONE_ENERGY_COLS = [
    "suite", "mix_id", "insts_limit", "seed",
    "agg_ipc", "avg_8rank_active_pct",
    "e_bg_nj", "e_ref_nj", "e_ras_nj", "e_cas_nj", "e_tot_nj",
    "total_bursts", "e_per_burst_nj", "edp_host_idx",
]

SUMMARY_3SEED_COLS = [
    "group", "suite", "mix_id", "target",
    "at90_epb_mean", "at98_epb_mean", "eblc_epb_mean", "eblc_epb_std",
    "d_eb_vs_90_mean_pct", "d_eb_vs_98_mean_pct",
    "d_edp_vs_90_mean_pct", "d_edp_vs_98_mean_pct",
    "ipc_share_vs90_pct", "eb_share_vs90_pct",
    "ipc_share_vs98_pct", "eb_share_vs98_pct",
    "eb_avg_8rank_act_pct", "at90_avg_8rank_act_pct",
    "d_eb_280ns_pct", "d_eb_k1_pct", "d_eb_k16_pct", "d_eb_const3n_pct",
    "d_eb_sym_k4_pct", "d_eb_sym_k16_pct", "d_eb_rprea16_pct",
]

COEXEC_SPECS = [
    ("group2", "spec2026", "S26_4H_12L", "150", "2m", "1.50x"),
    ("group2", "spec2026", "S26_4H_12L", "215", "6m", "2.15x"),
    ("group2", "spec2026", "S26_8H_8L", "150", "2m", "1.50x"),
    ("group2", "spec2026", "S26_8H_8L", "215", "6m", "2.15x"),
    ("group2", "spec2026", "S26_12H_4L", "150", "2m", "1.50x"),
    ("group2", "spec2026", "S26_12H_4L", "215", "6m", "2.15x"),
    ("group2", "spec2026", "S26_8H_hi_8L_lo", "150", "2m", "1.50x"),
    ("group2", "spec2026", "S26_8H_hi_8L_lo", "215", "6m", "2.15x"),
    ("group3", "spec2006", "S06_8H_8L", "150", "2m", "1.50x"),
    ("group3", "spec2006", "S06_8H_8L", "215", "6m", "2.15x"),
    ("group4", "spec2026", "S26_8H_8L", "dyn_pim", "6m", "dyn_pim"),
]

STANDALONE_MIXES = [
    ("spec2026", "S26_4H_12L"),
    ("spec2026", "S26_8H_8L"),
    ("spec2026", "S26_12H_4L"),
    ("spec2026", "S26_8H_hi_8L_lo"),
    ("spec2006", "S06_8H_8L"),
]


def run_dir_for(seed, grp, mix_id, tgt_tag, itag, pol):
    if grp == "group4":
        return os.path.join(RES_ROOT, f"seed{seed}", "group4", "S26_8H_8L_dyn_pim", pol)
    return os.path.join(RES_ROOT, f"seed{seed}", grp, f"{mix_id}_{tgt_tag}_{itag}", pol)


def compute_run_energy(
    rdir,
    k_prea=4,
    trfc_ns=210.0,
    use_8rank_act=True,
    include_pim_row_prea=False,
    sym_all_prea=False,
):
    st_path = os.path.join(rdir, "run.stats")
    assert os.path.isfile(st_path), f"Missing run.stats: {st_path}"
    sc, _ = b21.parse_stats_and_vecs(st_path)

    dc = int(sc["ramulator.dram_cycles"])
    agg_ipc = sum(
        int(sc[f"ramulator.record_insts_core_{c}"]) / float(sc[f"ramulator.record_cycs_core_{c}"])
        for c in range(16)
    )

    acts_8r = [float(sc[f"ramulator.active_cycles_{c}_{r}"]) for c in range(4) for r in range(2)]
    f_act = sum(acts_8r) / (8.0 * dc) if dc > 0 else 0.0
    p_stby = (P_IDD2N_MW + f_act * (P_IDD3N_MW - P_IDD2N_MW)) if use_8rank_act else P_IDD3N_MW

    e_bg_nj = 8.0 * (p_stby * 1e6) * (dc * T_WCK_S)
    e_ref_rank = (P_IDD5_MW - P_IDD2N_MW) * trfc_ns * 1e-3
    e_ref_nj = 8.0 * (dc / N_REFI_WCK) * e_ref_rank

    act_cnt = sum(int(sc.get(f"ramulator.act_count_{c}", 0)) for c in range(4))
    pre_cnt = sum(int(sc.get(f"ramulator.pre_count_{c}", 0)) for c in range(4))
    prea_cnt = sum(int(sc.get(f"ramulator.prea_count_{c}", 0)) for c in range(4))
    rprea_cnt = sum(int(sc.get(f"ramulator.refresh_prea_count_{c}", 0)) for c in range(4))
    pim_rprea_cnt = sum(int(sc.get(f"ramulator.pim_row_prea_count_{c}", 0)) for c in range(4))
    pact_cnt = sum(int(sc.get(f"ramulator.pim_act_count_{c}", 0)) for c in range(4))

    if sym_all_prea:
        prea_energy = (prea_cnt + rprea_cnt + pim_rprea_cnt) * k_prea * E_PRE_1B_NJ
        extra_rprea = 0.0
    else:
        prea_energy = (prea_cnt + rprea_cnt) * k_prea * E_PRE_1B_NJ
        extra_rprea = (pim_rprea_cnt * 16.0 * E_PRE_1B_NJ) if include_pim_row_prea else 0.0

    e_ras_nj = (
        act_cnt * E_ACT_1B_NJ
        + pre_cnt * E_PRE_1B_NJ
        + prea_energy
        + pact_cnt * E_PIM_ACT_NJ
        + extra_rprea
    )

    host_rd = sum(int(sc.get(f"ramulator.read_transaction_bytes_{c}", 0)) // 32 for c in range(4))
    host_wr = sum(int(sc.get(f"ramulator.write_transaction_bytes_{c}", 0)) // 32 for c in range(4))
    rd_tot = sum(int(sc.get(f"ramulator.rd_count_{c}", 0)) for c in range(4))
    wr_tot = sum(int(sc.get(f"ramulator.wr_count_{c}", 0)) for c in range(4))
    pim_rd = max(0, rd_tot - host_rd)
    pim_wr = max(0, wr_tot - host_wr)

    e_cas_nj = (
        host_rd * (E_RD_CORE_NJ + E_RD_IO_NJ)
        + host_wr * E_WR_CORE_NJ
        + pim_rd * E_RD_CORE_NJ
        + pim_wr * E_WR_CORE_NJ
    )
    e_tot_nj = e_bg_nj + e_ref_nj + e_ras_nj + e_cas_nj
    total_bursts = sum(
        int(sc.get(f"ramulator.host_requests_served_{c}", 0))
        + int(sc.get(f"ramulator.pim_requests_served_{c}", 0))
        for c in range(4)
    )
    epb_nj = e_tot_nj / float(total_bursts)
    edp_host = epb_nj / agg_ipc

    for v in (e_bg_nj, e_ref_nj, e_ras_nj, e_cas_nj, e_tot_nj, epb_nj, edp_host):
        assert math.isfinite(v) and v > 0.0, f"Invalid energy metric in {rdir}: {v}"

    return {
        "agg_ipc": agg_ipc,
        "avg_8rank_active_pct": 100.0 * f_act,
        "e_bg_nj": e_bg_nj,
        "e_ref_nj": e_ref_nj,
        "e_ras_nj": e_ras_nj,
        "e_cas_nj": e_cas_nj,
        "e_tot_nj": e_tot_nj,
        "total_bursts": total_bursts,
        "e_per_burst_nj": epb_nj,
        "edp_host_idx": edp_host,
        "host_rd": host_rd,
        "host_wr": host_wr,
        "pim_rd": pim_rd,
        "pim_wr": pim_wr,
        "pim_row_prea_cnt": pim_rprea_cnt,
    }


def geom_log_split(eb_list, ref_list):
    """Exact log-additive geometric-mean attribution: ln(EDP_eb/EDP_ref) = ln(EB_eb/EB_ref) + ln(IPC_ref/IPC_eb)."""
    ln_edp, ln_eb, ln_ipc = [], [], []
    for eb, rf in zip(eb_list, ref_list):
        d_edp = math.log(eb["edp_host_idx"] / rf["edp_host_idx"])
        d_eb = math.log(eb["e_per_burst_nj"] / rf["e_per_burst_nj"])
        d_ipc = math.log(rf["agg_ipc"] / eb["agg_ipc"])
        assert abs(d_edp - (d_eb + d_ipc)) < 1e-12, "Log-additive identity mismatch!"
        ln_edp.append(d_edp)
        ln_eb.append(d_eb)
        ln_ipc.append(d_ipc)
    m_edp = statistics.mean(ln_edp)
    m_eb = statistics.mean(ln_eb)
    m_ipc = statistics.mean(ln_ipc)
    g_edp = (math.exp(m_edp) - 1.0) * 100.0
    g_eb = (math.exp(m_eb) - 1.0) * 100.0
    g_ipc = (math.exp(m_ipc) - 1.0) * 100.0
    sh_ipc = (100.0 * m_ipc / m_edp) if abs(m_edp) > 1e-12 else 0.0
    sh_eb = (100.0 * m_eb / m_edp) if abs(m_edp) > 1e-12 else 0.0
    return g_edp, g_eb, g_ipc, sh_ipc, sh_eb


def main():
    per_run = {}
    for grp, suite, mix_id, tgt_tag, itag, tgt_lbl in COEXEC_SPECS:
        for seed in SEEDS:
            for pol in POLICIES:
                rdir = run_dir_for(seed, grp, mix_id, tgt_tag, itag, pol)
                nom = compute_run_energy(rdir, k_prea=4, trfc_ns=210.0, use_8rank_act=True)
                nom["epb_280"] = compute_run_energy(rdir, k_prea=4, trfc_ns=280.0, use_8rank_act=True)["e_per_burst_nj"]
                nom["epb_k1"] = compute_run_energy(rdir, k_prea=1, trfc_ns=210.0, use_8rank_act=True)["e_per_burst_nj"]
                nom["epb_k16"] = compute_run_energy(rdir, k_prea=16, trfc_ns=210.0, use_8rank_act=True)["e_per_burst_nj"]
                nom["epb_const3n"] = compute_run_energy(rdir, k_prea=4, trfc_ns=210.0, use_8rank_act=False)["e_per_burst_nj"]
                nom["epb_sym_k4"] = compute_run_energy(rdir, k_prea=4, trfc_ns=210.0, use_8rank_act=True, sym_all_prea=True)["e_per_burst_nj"]
                nom["epb_sym_k16"] = compute_run_energy(rdir, k_prea=16, trfc_ns=210.0, use_8rank_act=True, sym_all_prea=True)["e_per_burst_nj"]
                nom["epb_rprea16"] = compute_run_energy(rdir, k_prea=4, trfc_ns=210.0, use_8rank_act=True, include_pim_row_prea=True)["e_per_burst_nj"]
                per_run[(suite, mix_id, tgt_lbl, seed, pol)] = nom

    # Condition-level 3-seed splits and summary
    cond_split_90 = {}
    summary_3seed_rows = []
    for grp, suite, mix_id, _, _, tgt_lbl in COEXEC_SPECS:
        e90 = [per_run[(suite, mix_id, tgt_lbl, s, "at090")] for s in SEEDS]
        e98 = [per_run[(suite, mix_id, tgt_lbl, s, "at098")] for s in SEEDS]
        eeb = [per_run[(suite, mix_id, tgt_lbl, s, "eblc")] for s in SEEDS]

        _, _, _, sh_ipc90, sh_eb90 = geom_log_split(eeb, e90)
        _, _, _, sh_ipc98, sh_eb98 = geom_log_split(eeb, e98)
        cond_split_90[(suite, mix_id, tgt_lbl)] = (sh_ipc90, sh_eb90)

        deb90 = [(eeb[i]["e_per_burst_nj"] / e90[i]["e_per_burst_nj"] - 1.0) * 100.0 for i in range(3)]
        deb98 = [(eeb[i]["e_per_burst_nj"] / e98[i]["e_per_burst_nj"] - 1.0) * 100.0 for i in range(3)]
        dedp90 = [(eeb[i]["edp_host_idx"] / e90[i]["edp_host_idx"] - 1.0) * 100.0 for i in range(3)]
        dedp98 = [(eeb[i]["edp_host_idx"] / e98[i]["edp_host_idx"] - 1.0) * 100.0 for i in range(3)]

        s_280 = [(eeb[i]["epb_280"] / e90[i]["epb_280"] - 1.0) * 100.0 for i in range(3)]
        s_k1 = [(eeb[i]["epb_k1"] / e90[i]["epb_k1"] - 1.0) * 100.0 for i in range(3)]
        s_k16 = [(eeb[i]["epb_k16"] / e90[i]["epb_k16"] - 1.0) * 100.0 for i in range(3)]
        s_c3n = [(eeb[i]["epb_const3n"] / e90[i]["epb_const3n"] - 1.0) * 100.0 for i in range(3)]
        s_sym4 = [(eeb[i]["epb_sym_k4"] / e90[i]["epb_sym_k4"] - 1.0) * 100.0 for i in range(3)]
        s_sym16 = [(eeb[i]["epb_sym_k16"] / e90[i]["epb_sym_k16"] - 1.0) * 100.0 for i in range(3)]
        s_rp16 = [(eeb[i]["epb_rprea16"] / e90[i]["epb_rprea16"] - 1.0) * 100.0 for i in range(3)]

        summary_3seed_rows.append({
            "group": grp,
            "suite": suite,
            "mix_id": mix_id,
            "target": tgt_lbl,
            "at90_epb_mean": f"{statistics.mean(x['e_per_burst_nj'] for x in e90):.4f}",
            "at98_epb_mean": f"{statistics.mean(x['e_per_burst_nj'] for x in e98):.4f}",
            "eblc_epb_mean": f"{statistics.mean(x['e_per_burst_nj'] for x in eeb):.4f}",
            "eblc_epb_std": f"{statistics.stdev(x['e_per_burst_nj'] for x in eeb):.4f}",
            "d_eb_vs_90_mean_pct": f"{statistics.mean(deb90):+.2f}",
            "d_eb_vs_98_mean_pct": f"{statistics.mean(deb98):+.2f}",
            "d_edp_vs_90_mean_pct": f"{statistics.mean(dedp90):+.2f}",
            "d_edp_vs_98_mean_pct": f"{statistics.mean(dedp98):+.2f}",
            "ipc_share_vs90_pct": f"{sh_ipc90:.1f}",
            "eb_share_vs90_pct": f"{sh_eb90:.1f}",
            "ipc_share_vs98_pct": f"{sh_ipc98:.1f}",
            "eb_share_vs98_pct": f"{sh_eb98:.1f}",
            "eb_avg_8rank_act_pct": f"{statistics.mean(x['avg_8rank_active_pct'] for x in eeb):.2f}",
            "at90_avg_8rank_act_pct": f"{statistics.mean(x['avg_8rank_active_pct'] for x in e90):.2f}",
            "d_eb_280ns_pct": f"{statistics.mean(s_280):+.2f}",
            "d_eb_k1_pct": f"{statistics.mean(s_k1):+.2f}",
            "d_eb_k16_pct": f"{statistics.mean(s_k16):+.2f}",
            "d_eb_const3n_pct": f"{statistics.mean(s_c3n):+.2f}",
            "d_eb_sym_k4_pct": f"{statistics.mean(s_sym4):+.2f}",
            "d_eb_sym_k16_pct": f"{statistics.mean(s_sym16):+.2f}",
            "d_eb_rprea16_pct": f"{statistics.mean(s_rp16):+.2f}",
        })

    # Write standardized 99-row trackB_energy_edp.csv + per-seed CSVs
    all_rows = []
    by_seed_rows = {0: [], 1: [], 2: []}
    for seed in SEEDS:
        for grp, suite, mix_id, tgt_tag, itag, tgt_lbl in COEXEC_SPECS:
            r90 = per_run[(suite, mix_id, tgt_lbl, seed, "at090")]
            r98 = per_run[(suite, mix_id, tgt_lbl, seed, "at098")]
            ipc_sh, eb_sh = cond_split_90[(suite, mix_id, tgt_lbl)]
            for pol in POLICIES:
                r = per_run[(suite, mix_id, tgt_lbl, seed, pol)]
                row = {
                    "suite": suite,
                    "mix_id": mix_id,
                    "target": tgt_lbl,
                    "seed": seed,
                    "policy": pol,
                    "e_bg_nj": f"{r['e_bg_nj']:.2f}",
                    "e_ref_nj": f"{r['e_ref_nj']:.2f}",
                    "e_ras_nj": f"{r['e_ras_nj']:.2f}",
                    "e_cas_nj": f"{r['e_cas_nj']:.2f}",
                    "e_tot_nj": f"{r['e_tot_nj']:.2f}",
                    "total_bursts": r["total_bursts"],
                    "e_per_burst_nj": f"{r['e_per_burst_nj']:.6f}",
                    "edp_host_idx": f"{r['edp_host_idx']:.6f}",
                    "d_eb_vs_90_pct": f"{(r['e_per_burst_nj'] / r90['e_per_burst_nj'] - 1.0) * 100.0:+.4f}",
                    "d_edp_vs_90_pct": f"{(r['edp_host_idx'] / r90['edp_host_idx'] - 1.0) * 100.0:+.4f}",
                    "d_edp_vs_98_pct": f"{(r['edp_host_idx'] / r98['edp_host_idx'] - 1.0) * 100.0:+.4f}",
                    "gmean_ipc_share_pct": f"{ipc_sh:.2f}" if pol == "eblc" else "0.00",
                    "gmean_eb_share_pct": f"{eb_sh:.2f}" if pol == "eblc" else "0.00",
                }
                all_rows.append(row)
                by_seed_rows[seed].append(row)

    for seed in SEEDS:
        sp = os.path.join(RES_ROOT, f"seed{seed}", "trackB_energy_edp.csv")
        with open(sp, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=TRACKB_ENERGY_COLS)
            w.writeheader()
            w.writerows(by_seed_rows[seed])

        # Group 1 standalone 16c energy baselines
        st_rows = []
        for suite, mix_id in STANDALONE_MIXES:
            for tag, insts in (("2m", 2000000), ("6m", 6000000)):
                rdir = os.path.join(RES_ROOT, f"seed{seed}", "group1", f"{mix_id}_{tag}", "standalone")
                re_ = compute_run_energy(rdir, k_prea=4, trfc_ns=210.0, use_8rank_act=True)
                st_rows.append({
                    "suite": suite, "mix_id": mix_id, "insts_limit": insts, "seed": seed,
                    "agg_ipc": f"{re_['agg_ipc']:.4f}",
                    "avg_8rank_active_pct": f"{re_['avg_8rank_active_pct']:.2f}",
                    "e_bg_nj": f"{re_['e_bg_nj']:.2f}", "e_ref_nj": f"{re_['e_ref_nj']:.2f}",
                    "e_ras_nj": f"{re_['e_ras_nj']:.2f}", "e_cas_nj": f"{re_['e_cas_nj']:.2f}",
                    "e_tot_nj": f"{re_['e_tot_nj']:.2f}", "total_bursts": re_["total_bursts"],
                    "e_per_burst_nj": f"{re_['e_per_burst_nj']:.6f}",
                    "edp_host_idx": f"{re_['edp_host_idx']:.6f}",
                })
        stp = os.path.join(RES_ROOT, f"seed{seed}", "standalone_16c_energy_edp.csv")
        with open(stp, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=STANDALONE_ENERGY_COLS)
            w.writeheader()
            w.writerows(st_rows)

    out_dir = os.path.join(RES_ROOT, "frozen_3seed")
    os.makedirs(out_dir, exist_ok=True)
    frozen_p = os.path.join(out_dir, "trackB_energy_edp.csv")
    with open(frozen_p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=TRACKB_ENERGY_COLS)
        w.writeheader()
        w.writerows(all_rows)

    sum_p = os.path.join(out_dir, "trackB_energy_edp_3seed.csv")
    with open(sum_p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SUMMARY_3SEED_COLS)
        w.writeheader()
        w.writerows(summary_3seed_rows)

    # Global & subset geometric-mean EDP splits
    def subset_geom(specs, ref_pol):
        eb_l = [per_run[(su, mx, tg, s, "eblc")] for _, su, mx, _, _, tg in specs for s in SEEDS]
        rf_l = [per_run[(su, mx, tg, s, ref_pol)] for _, su, mx, _, _, tg in specs for s in SEEDS]
        return geom_log_split(eb_l, rf_l)

    all_90 = subset_geom(COEXEC_SPECS, "at090")
    all_98 = subset_geom(COEXEC_SPECS, "at098")
    g23_specs = [sp for sp in COEXEC_SPECS if sp[0] in ("group2", "group3")]
    g4_specs = [sp for sp in COEXEC_SPECS if sp[0] == "group4"]
    g23_90 = subset_geom(g23_specs, "at090")
    g23_98 = subset_geom(g23_specs, "at098")
    g4_90 = subset_geom(g4_specs, "at090")
    g4_98 = subset_geom(g4_specs, "at098")

    md = [
        "# Task B3.1 — Track B Micron Y4BM Energy, Sensitivity & EDP Report",
        "",
        "**Model Parity:** `Micron Y4BM (x16, 7500 Mb/s, WT)`, `t_BL = 2.1333 ns`, `k_PREA = 4` nominal, `tRFCab = 210 ns` (`8Gb`), all-8-rank `active_cycles_{c}_{r}` dwell weighting (`INV-7`), exact `Host_RD/Host_WR/PIM_RD/PIM_WR` split.",
        "",
        "## 1. Geometric-Mean Log-Additive `EDP_host` Split (`E-BLC` vs. Baselines)",
        "",
        "| Slice (`n_runs` per policy) | Baseline | `d(EDP_host)` | `d(E/burst)` | Standalone IPC Effect | Attribution (`% IPC / % E/B`) |",
        "|---|---|---:|---:|---:|---|",
        f"| All Track B (`33` runs, `11` conds) | `AT-0.90T` | **`{all_90[0]:+.2f}%`** | `{all_90[1]:+.2f}%` | `{all_90[2]:+.2f}%` | **`{all_90[3]:.1f}%` IPC / `{all_90[4]:.1f}%` E/B** |",
        f"| All Track B (`33` runs, `11` conds) | `AT-0.98T` | **`{all_98[0]:+.2f}%`** | `{all_98[1]:+.2f}%` | `{all_98[2]:+.2f}%` | **`{all_98[3]:.1f}%` IPC / `{all_98[4]:.1f}%` E/B** |",
        f"| Groups 2–3 (`30` runs, `10` mixes) | `AT-0.90T` | **`{g23_90[0]:+.2f}%`** | `{g23_90[1]:+.2f}%` | `{g23_90[2]:+.2f}%` | **`{g23_90[3]:.1f}%` IPC / `{g23_90[4]:.1f}%` E/B** |",
        f"| Groups 2–3 (`30` runs, `10` mixes) | `AT-0.98T` | **`{g23_98[0]:+.2f}%`** | `{g23_98[1]:+.2f}%` | `{g23_98[2]:+.2f}%` | **`{g23_98[3]:.1f}%` IPC / `{g23_98[4]:.1f}%` E/B** |",
        f"| Group 4 `H6` Cross-Prod (`3` runs) | `AT-0.90T` | **`{g4_90[0]:+.2f}%`** | `{g4_90[1]:+.2f}%` | `{g4_90[2]:+.2f}%` | **`{g4_90[3]:.1f}%` IPC / `{g4_90[4]:.1f}%` E/B** |",
        f"| Group 4 `H6` Cross-Prod (`3` runs) | `AT-0.98T` | **`{g4_98[0]:+.2f}%`** | `{g4_98[1]:+.2f}%` | `{g4_98[2]:+.2f}%` | **`{g4_98[3]:.1f}%` IPC / `{g4_98[4]:.1f}%` E/B** |",
        "",
        "## 2. Per-Condition 3-Seed Energy, EDP & Sensitivity Bounds (`E-BLC` vs. `AT-0.90T` / `AT-0.98T`)",
        "",
        "| Mix / Target | `E/B` `AT90 / AT98 / EBLC` (nJ) | `d(E/B)` vs90 / vs98 | `d(EDP_h)` vs90 / vs98 | `IPC / EB` Split (vs90) | 8R Act% (90 / EB) | Sensitivity `d(E/B)` (`280ns` / `k=1` / `k=16` / `const3N` / `sym4,sym16` / `rp16`) |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for r in summary_3seed_rows:
        md.append(
            f"| `{r['mix_id']}` `{r['target']}` | {r['at90_epb_mean']} / {r['at98_epb_mean']} / **{r['eblc_epb_mean']}** | "
            f"{r['d_eb_vs_90_mean_pct']}% / {r['d_eb_vs_98_mean_pct']}% | "
            f"**{r['d_edp_vs_90_mean_pct']}%** / {r['d_edp_vs_98_mean_pct']}% | "
            f"{r['ipc_share_vs90_pct']}% / {r['eb_share_vs90_pct']}% | "
            f"{r['at90_avg_8rank_act_pct']}% / {r['eb_avg_8rank_act_pct']}% | "
            f"{r['d_eb_280ns_pct']}% / {r['d_eb_k1_pct']}% / {r['d_eb_k16_pct']}% / {r['d_eb_const3n_pct']}% / "
            f"{r['d_eb_sym_k4_pct']}%, {r['d_eb_sym_k16_pct']}% / {r['d_eb_rprea16_pct']}% |"
        )

    rep_p = os.path.join(RES_ROOT, "b31_energy_edp_report.md")
    with open(rep_p, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")

    print(f"[B3.1 COMPLETE] 99 co-exec + 30 standalone rows | Global vs 0.90T: dEDP={all_90[0]:+.2f}% ({all_90[3]:.1f}% IPC / {all_90[4]:.1f}% E/B)")
    print(f"  -> {frozen_p}")
    print(f"  -> {sum_p}")
    print(f"  -> {rep_p}")


if __name__ == "__main__":
    main()
