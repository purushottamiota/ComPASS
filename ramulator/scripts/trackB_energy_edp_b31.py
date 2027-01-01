#!/usr/bin/env python3
"""
Task B3.1 (Part 2): Micron Y4BM LPDDR5 Analytical Energy & Host-Normalized EDP Calculator.

Implements the exact Micron Y4BM (x16, 7500 Mb/s, WT) differential energy model from:
  - docs/lpddr5_energy_and_edp_model.md
  - ramulator/scripts/a31_replay_divider_energy.py (Track A parity)

Nominal parameters:
  - t_BL = 16 / 7.5 = 2.1333... ns (native Y4BM burst window)
  - k_PREA = 4 (conservative nominal mode-switch/refresh PREA multiplier)
  - tRFCab = 210.0 ns (simulated 8Gb JEDEC timing; 280.0 ns checked in sensitivity)
  - Standby power weighted by all-8-rank active_cycles_{c}_{r} dwell (INV-7)
  - Host_RD/Host_WR vs PIM_RD/PIM_WR split via read/write_transaction_bytes // 32

Outputs:
  - ramulator/results/hetero_host/seed{0,1,2}/trackB_energy_edp.csv (33 co-exec rows each)
  - ramulator/results/hetero_host/frozen_3seed/trackB_energy_edp.csv (99 rows, exact schema)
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


def run_dir_for(seed, grp, mix_id, tgt_tag, itag, pol):
    if grp == "group4":
        return os.path.join(RES_ROOT, f"seed{seed}", "group4", "S26_8H_8L_dyn_pim", pol)
    return os.path.join(RES_ROOT, f"seed{seed}", grp, f"{mix_id}_{tgt_tag}_{itag}", pol)


def compute_run_energy(rdir, k_prea=4, trfc_ns=210.0, use_8rank_act=True):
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
    pact_cnt = sum(int(sc.get(f"ramulator.pim_act_count_{c}", 0)) for c in range(4))

    e_ras_nj = (
        act_cnt * E_ACT_1B_NJ
        + pre_cnt * E_PRE_1B_NJ
        + (prea_cnt + rprea_cnt) * k_prea * E_PRE_1B_NJ
        + pact_cnt * E_PIM_ACT_NJ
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
    }


def main():
    per_run = {}
    for grp, suite, mix_id, tgt_tag, itag, tgt_lbl in COEXEC_SPECS:
        for seed in SEEDS:
            for pol in POLICIES:
                rdir = run_dir_for(seed, grp, mix_id, tgt_tag, itag, pol)
                per_run[(suite, mix_id, tgt_lbl, seed, pol)] = compute_run_energy(rdir)

    # Condition-level 3-seed log-additive EDP split (E-BLC vs AT-0.90T)
    cond_split = {}
    for _, suite, mix_id, _, _, tgt_lbl in COEXEC_SPECS:
        ln_edp, ln_eb, ln_ipc = [], [], []
        for seed in SEEDS:
            eb = per_run[(suite, mix_id, tgt_lbl, seed, "eblc")]
            r90 = per_run[(suite, mix_id, tgt_lbl, seed, "at090")]
            ln_edp.append(math.log(eb["edp_host_idx"] / r90["edp_host_idx"]))
            ln_eb.append(math.log(eb["e_per_burst_nj"] / r90["e_per_burst_nj"]))
            ln_ipc.append(math.log(r90["agg_ipc"] / eb["agg_ipc"]))
        m_edp = statistics.mean(ln_edp)
        m_eb = statistics.mean(ln_eb)
        m_ipc = statistics.mean(ln_ipc)
        if abs(m_edp) > 1e-12:
            cond_split[(suite, mix_id, tgt_lbl)] = (100.0 * m_ipc / m_edp, 100.0 * m_eb / m_edp)
        else:
            cond_split[(suite, mix_id, tgt_lbl)] = (0.0, 0.0)

    all_rows = []
    by_seed_rows = {0: [], 1: [], 2: []}
    for seed in SEEDS:
        for grp, suite, mix_id, tgt_tag, itag, tgt_lbl in COEXEC_SPECS:
            r90 = per_run[(suite, mix_id, tgt_lbl, seed, "at090")]
            r98 = per_run[(suite, mix_id, tgt_lbl, seed, "at098")]
            ipc_sh, eb_sh = cond_split[(suite, mix_id, tgt_lbl)]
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

    out_dir = os.path.join(RES_ROOT, "frozen_3seed")
    os.makedirs(out_dir, exist_ok=True)
    frozen_p = os.path.join(out_dir, "trackB_energy_edp.csv")
    with open(frozen_p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=TRACKB_ENERGY_COLS)
        w.writeheader()
        w.writerows(all_rows)

    print(f"[B3.1 ENERGY] Wrote {len(all_rows)} rows -> {frozen_p}")


if __name__ == "__main__":
    main()
