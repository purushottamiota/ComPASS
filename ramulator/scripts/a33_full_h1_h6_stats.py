#!/usr/bin/env python3
"""
Task A3.3b: Full Joint Statistical Pipeline (H1-H6, Holm-Bonferroni alpha=0.05) + LaTeX Table Emitter.

Designed for Day 3 midday `hetero` branch merge once Track B pushes `hetero-host` frozen 3-seed CSVs.
Supports `--dry-run` to validate Track A ingestion + synthetic schema-compliant Track B ingestion end-to-end.

Respects experimental units explicitly:
  - Primary paired exact Wilcoxon signed-rank tests strictly at `run (seed x scenario/mix)` level.
  - Pooled job-level exact McNemar outcomes reported separately (and formatted in log10 space if float64 underflows).
"""
import argparse
import csv
import math
import os
import statistics
import tempfile
from collections import defaultdict
from scipy import stats as scipy_stats

ROOT_WIN = r"c:\Users\purushottam\Desktop\memory_project"
DEFAULT_TRACKA = os.path.join(ROOT_WIN, "ramulator", "results", "hetero_pim", "frozen_3seed")
DEFAULT_TRACKB = os.path.join(ROOT_WIN, "ramulator", "results", "hetero_host", "frozen_3seed")
DEFAULT_OUT = os.path.join(ROOT_WIN, "ramulator", "results", "hetero_merged")

TRACKB_RUN_COLS = [
    "suite", "mix_id", "target", "insts_limit", "seed", "policy",
    "agg_ipc", "ws_total", "ws_H", "ws_L", "sd_H_pct", "sd_L_pct",
    "wst_core_sd_pct", "jains_idx", "job_qos_pct", "ch_qos_pct",
    "wrst_over_T", "jobs_per_ch_min", "mode_prea", "useless_acts",
    "addr_overflow", "max_host_util", "cas_conserved", "avg_8rank_active_pct",
]
TRACKB_CORE_COLS = [
    "suite", "mix_id", "target", "insts_limit", "seed", "policy",
    "core_id", "trace_name", "core_class", "ipc_shared", "ipc_1core_alone",
    "ipc_16c_alone", "norm_speedup", "slowdown_pct", "rbhr_pct", "replayed_after_limit",
]
TRACKB_ENERGY_COLS = [
    "suite", "mix_id", "target", "seed", "policy",
    "e_bg_nj", "e_ref_nj", "e_ras_nj", "e_cas_nj", "e_tot_nj",
    "total_bursts", "e_per_burst_nj", "edp_host_idx",
    "d_eb_vs_90_pct", "d_edp_vs_90_pct", "d_edp_vs_98_pct",
    "gmean_ipc_share_pct", "gmean_eb_share_pct",
]


def _binom_two_sided_log10_p(k, n):
    k_hi = max(k, n - k)
    ln10 = math.log(10.0)
    lg_n1 = math.lgamma(n + 1)
    log_half_n = -n * math.log(2.0)
    terms = [lg_n1 - math.lgamma(j + 1) - math.lgamma(n - j + 1) + log_half_n for j in range(k_hi, n + 1)]
    m_max = max(terms)
    ln_two = math.log(2.0) + m_max + math.log(sum(math.exp(x - m_max) for x in terms))
    return min(0.0, ln_two / ln10)


def fmt_p_exact(p, k=None, n=None):
    if p > 0.0:
        return f"{p:.4g}"
    if k is None or n is None or n == 0:
        return "0"
    log10_p = _binom_two_sided_log10_p(k, n)
    exp = math.floor(log10_p)
    mant = 10.0 ** (log10_p - exp)
    if mant >= 9.995:
        mant /= 10.0
        exp += 1
    return f"{mant:.2f}e{exp:+d}".replace("+", "")


def exact_wilcoxon(x_vals, y_vals):
    diffs = [x - y for x, y in zip(x_vals, y_vals)]
    n = len(diffs)
    mean_d = statistics.mean(diffs) if n else 0.0
    sd_d = statistics.stdev(diffs) if n >= 2 else 0.0
    dz = mean_d / sd_d if sd_d > 0 else float("inf") if mean_d != 0 else 0.0
    nz = [d for d in diffs if abs(d) > 1e-12]
    if not nz:
        return n, 0, mean_d, sd_d, dz, 1.0
    res = scipy_stats.wilcoxon(x_vals, y_vals, zero_method="wilcox", alternative="two-sided", method="exact")
    return n, len(nz), mean_d, sd_d, dz, float(res.pvalue)


def exact_mcnemar(eb_pass, ref_pass):
    n10 = sum(1 for e, r in zip(eb_pass, ref_pass) if e == 1 and r == 0)
    n01 = sum(1 for e, r in zip(eb_pass, ref_pass) if e == 0 and r == 1)
    n_disc = n10 + n01
    if n_disc == 0:
        return len(eb_pass), n10, n01, 1.0, "1"
    p = float(scipy_stats.binomtest(n10, n_disc, 0.5, alternative="two-sided").pvalue)
    return len(eb_pass), n10, n01, p, fmt_p_exact(p, k=n10, n=n_disc)


def apply_holm(rows, p_col="raw_p", out_col="holm_p"):
    indexed = sorted(enumerate(rows), key=lambda t: t[1][p_col])
    m = len(rows)
    prev_adj = 0.0
    for rank, (orig_idx, r) in enumerate(indexed):
        adj = max(prev_adj, min(1.0, r[p_col] * (m - rank)))
        prev_adj = adj
        rows[orig_idx][out_col] = adj
        rows[orig_idx]["sig_005"] = "YES" if adj < 0.05 else "NO"


def norm_policy(p):
    pl = p.strip().lower()
    if "eblc" in pl or "e-blc" in pl or pl == "eb":
        return "eblc"
    if "98" in pl or "0.98" in pl:
        return "at098"
    if "90" in pl or "0.90" in pl or "at-blc" in pl or pl == "at":
        return "at090"
    return pl


def read_csv_checked(path, required_cols):
    assert os.path.isfile(path), f"Missing required CSV: {path}"
    with open(path, encoding="utf-8") as f:
        rdr = csv.DictReader(f)
        missing = [c for c in required_cols if c not in (rdr.fieldnames or [])]
        assert not missing, f"{path} missing columns: {missing}"
        return list(rdr)


def load_tracka(tracka_dir):
    runs = {}
    for r in read_csv_checked(os.path.join(tracka_dir, "trackA_run_summary.csv"), ["suite", "group", "scenario_id", "seed", "policy", "agg_ipc", "uncap_ipc", "phase2_ipc", "job_qos_pct", "e_per_burst_nj", "edp_host_idx"]):
        runs[(int(r["seed"]), r["group"], r["scenario_id"], r["policy"])] = r
    jobs = {}
    jobs_by_run = defaultdict(list)
    for r in read_csv_checked(os.path.join(tracka_dir, "trackA_per_job_metrics.csv"), ["suite", "scenario_id", "seed", "ch_id", "job_id", "policy", "phase_tag", "qos_pass"]):
        key = (r["suite"], r["scenario_id"], int(r["seed"]), int(r["ch_id"]), int(r["job_id"]))
        jobs[(key, r["policy"])] = r
        jobs_by_run[(int(r["seed"]), r["scenario_id"], r["policy"])].append(r)
    return runs, jobs, jobs_by_run


def load_trackb(trackb_dir):
    b_runs = {}
    for r in read_csv_checked(os.path.join(trackb_dir, "trackB_run_summary.csv"), TRACKB_RUN_COLS):
        b_runs[(r["suite"], r["mix_id"], r["target"], int(r["seed"]), norm_policy(r["policy"]))] = r
    b_cores = defaultdict(list)
    for r in read_csv_checked(os.path.join(trackb_dir, "trackB_per_core_metrics.csv"), TRACKB_CORE_COLS):
        b_cores[(r["suite"], r["mix_id"], r["target"], int(r["seed"]), norm_policy(r["policy"]))].append(r)
    b_eng = {}
    for r in read_csv_checked(os.path.join(trackb_dir, "trackB_energy_edp.csv"), TRACKB_ENERGY_COLS):
        b_eng[(r["suite"], r["mix_id"], r["target"], int(r["seed"]), norm_policy(r["policy"]))] = r
    return b_runs, b_cores, b_eng


def make_synthetic_trackb(tmp_dir):
    mixes = ["8H_8L", "4H_12L", "12H_4L", "4H_hi_4H_lo_8L", "8H_hi_8L_lo"]
    run_rows, core_rows, eng_rows = [], [], []
    for suite in ("spec2006", "spec2026"):
        for mix in mixes + ["xprod_8H_8L_dyn"]:
            tgts = ("dyn_pim",) if "xprod" in mix else ("1.50x", "2.15x")
            for tgt in tgts:
                for seed in (0, 1, 2):
                    for pol in ("eblc", "at090", "at098"):
                        bonus = 0.08 if pol == "eblc" else 0.0
                        jit = 0.005 * seed
                        qos = 100.0 if pol == "eblc" else (78.0 if tgt != "2.15x" else 99.0)
                        epb = 1.32 - (0.04 if pol == "eblc" else 0.0) + jit
                        ipc = 14.0 + (1.2 if pol == "eblc" else 0.0) + jit
                        run_rows.append({
                            "suite": suite, "mix_id": mix, "target": tgt, "insts_limit": 2000000,
                            "seed": seed, "policy": pol, "agg_ipc": f"{ipc:.4f}",
                            "ws_total": f"{12.5 + bonus * 8 + jit:.4f}", "ws_H": f"{6.0 + jit:.4f}",
                            "ws_L": f"{6.5 + bonus * 6 + jit:.4f}", "sd_H_pct": "18.0", "sd_L_pct": f"{12.0 - bonus*25:.2f}",
                            "wst_core_sd_pct": f"{22.0 - bonus*40 + jit*10:.2f}", "jains_idx": f"{0.86 + bonus*0.5:.4f}",
                            "job_qos_pct": f"{qos:.2f}", "ch_qos_pct": f"{qos:.2f}", "wrst_over_T": "0.95",
                            "jobs_per_ch_min": 14, "mode_prea": 1000, "useless_acts": 0 if pol == "eblc" else 500,
                            "addr_overflow": 0, "max_host_util": 0.99, "cas_conserved": 1, "avg_8rank_active_pct": 62.0,
                        })
                        eng_rows.append({
                            "suite": suite, "mix_id": mix, "target": tgt, "seed": seed, "policy": pol,
                            "e_bg_nj": "1000.0", "e_ref_nj": "200.0", "e_ras_nj": "300.0", "e_cas_nj": "500.0",
                            "e_tot_nj": "2000.0", "total_bursts": 1500, "e_per_burst_nj": f"{epb:.4f}",
                            "edp_host_idx": f"{epb / ipc:.6f}", "d_eb_vs_90_pct": "-3.0",
                            "d_edp_vs_90_pct": "-10.0", "d_edp_vs_98_pct": "-9.5",
                            "gmean_ipc_share_pct": "72.0", "gmean_eb_share_pct": "28.0",
                        })
                        for cid in range(16):
                            is_h = cid < 8
                            ccls = "H_hi" if (mix == "8H_hi_8L_lo" and is_h) else ("H" if is_h else "L")
                            core_rows.append({
                                "suite": suite, "mix_id": mix, "target": tgt, "seed": seed, "policy": pol,
                                "core_id": cid, "trace_name": f"trace_{cid}", "core_class": ccls,
                                "ipc_shared": f"{1.2 + bonus:.4f}", "ipc_1core_alone": "1.6", "ipc_16c_alone": "1.5",
                                "norm_speedup": f"{0.80 + bonus:.4f}", "slowdown_pct": f"{20.0 - bonus*30:.2f}",
                                "rbhr_pct": f"{65.0 + (4.0 if pol == 'eblc' else 0.0):.2f}", "replayed_after_limit": 0,
                            })
    for fname, cols, rows in [
        ("trackB_run_summary.csv", TRACKB_RUN_COLS, run_rows),
        ("trackB_per_core_metrics.csv", TRACKB_CORE_COLS, core_rows),
        ("trackB_energy_edp.csv", TRACKB_ENERGY_COLS, eng_rows),
    ]:
        with open(os.path.join(tmp_dir, fname), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)


def run_pipeline(tracka_dir, trackb_dir, out_dir, dry_run=False):
    os.makedirs(out_dir, exist_ok=True)
    a_runs, a_jobs, a_jobs_by_run = load_tracka(tracka_dir)
    b_runs, b_cores, b_eng = load_trackb(trackb_dir)

    primary_tests = []
    mcnemar_tests = []

    def add_w(hid, desc, metric, eb_rf_pairs, n_ch=0, n_jobs=0):
        eb = [a for a, _ in eb_rf_pairs]
        rf = [b for _, b in eb_rf_pairs]
        n, nz, md, sd, dz, pv = exact_wilcoxon(eb, rf)
        primary_tests.append({
            "hyp_id": hid, "description": desc, "n_runs": n, "n_nz": nz,
            "n_channels": n_ch, "n_jobs": n_jobs, "metric": metric,
            "eblc_mean": statistics.mean(eb), "ref_mean": statistics.mean(rf),
            "mean_diff": md, "cohen_dz": dz, "raw_p": pv,
        })

    # === H1 & H2: Host Heterogeneity (Track B) ===
    h1_keys = sorted({(k[0], k[1], k[2], k[3]) for k in b_runs if "xprod" not in k[1].lower()})
    h2_keys = [k for k in h1_keys if k[1] == "8H_hi_8L_lo"]
    for ref_pol, lbl in [("at090", "AT-0.90T"), ("at098", "AT-0.98T")]:
        p_ws = [(float(b_runs[k + ("eblc",)]["ws_total"]), float(b_runs[k + (ref_pol,)]["ws_total"]))
                for k in h1_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        p_ipc = [(float(b_runs[k + ("eblc",)]["agg_ipc"]), float(b_runs[k + (ref_pol,)]["agg_ipc"]))
                 for k in h1_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        p_qos = [(float(b_runs[k + ("eblc",)]["job_qos_pct"]), float(b_runs[k + (ref_pol,)]["job_qos_pct"]))
                 for k in h1_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        if p_ws:
            add_w("H1", f"Host-Hetero Weighted Speedup vs {lbl}", "ws_total", p_ws, n_ch=len(p_ws)*4)
            add_w("H1", f"Host-Hetero Agg IPC vs {lbl}", "agg_ipc", p_ipc, n_ch=len(p_ipc)*4)
            add_w("H1", f"Host-Hetero QoS% vs {lbl}", "job_qos_pct", p_qos, n_ch=len(p_qos)*4)

        p_wsl = [(float(b_runs[k + ("eblc",)]["ws_L"]), float(b_runs[k + (ref_pol,)]["ws_L"]))
                 for k in h1_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        p_wst = [(float(b_runs[k + ("eblc",)]["wst_core_sd_pct"]), float(b_runs[k + (ref_pol,)]["wst_core_sd_pct"]))
                 for k in h1_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        p_jain = [(float(b_runs[k + ("eblc",)]["jains_idx"]), float(b_runs[k + (ref_pol,)]["jains_idx"]))
                  for k in h1_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        if p_wsl:
            add_w("H2", f"Host-Hetero Low-Core WS_L vs {lbl}", "ws_L", p_wsl, n_ch=len(p_wsl)*4)
            add_w("H2", f"Host-Hetero Worst-Core Slowdown% vs {lbl}", "wst_core_sd_pct", p_wst, n_ch=len(p_wst)*4)
            add_w("H2", f"Host-Hetero Jain's Index vs {lbl}", "jains_idx", p_jain, n_ch=len(p_jain)*4)

        if h2_keys:
            p_rb = []
            for k in h2_keys:
                if k + ("eblc",) in b_cores and k + (ref_pol,) in b_cores:
                    rb_e = statistics.mean(float(c["rbhr_pct"]) for c in b_cores[k + ("eblc",)] if "H" in c["core_class"])
                    rb_r = statistics.mean(float(c["rbhr_pct"]) for c in b_cores[k + (ref_pol,)] if "H" in c["core_class"])
                    p_rb.append((rb_e, rb_r))
            if p_rb:
                add_w("H2", f"8H_hi+8L_lo H-Core RBHR% vs {lbl}", "rbhr_pct", p_rb, n_ch=len(p_rb)*4)

    # === H3, H4, H5: Track A ===
    g1_scs = sorted({sc for _, g, sc, _ in a_runs if g == "group1"})
    g1_l2t = [sc for sc in g1_scs if "l2t" in sc]
    g1_t2l = [sc for sc in g1_scs if "t2l" in sc]
    g2_scs = sorted({sc for _, g, sc, _ in a_runs if g == "group2"})
    g3_scs = sorted({sc for _, g, sc, _ in a_runs if g == "group3"})
    g4_scs = sorted({sc for _, g, sc, _ in a_runs if g == "group4"})

    for ref_pol, lbl in [("at090", "AT-0.90T"), ("at098", "AT-0.98T")]:
        nj1 = sum(len(a_jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g1_scs)
        add_w("H3", f"G1 L<->T QoS% vs {lbl}", "job_qos_pct",
              [(float(a_runs[(s, "group1", sc, "eblc")]["job_qos_pct"]), float(a_runs[(s, "group1", sc, ref_pol)]["job_qos_pct"])) for s in (0, 1, 2) for sc in g1_scs],
              n_ch=96, n_jobs=nj1)
        p2_eb, p2_rf, nj_p2 = [], [], 0
        for s in (0, 1, 2):
            for sc in g1_l2t:
                je = [j for j in a_jobs_by_run[(s, sc, "eblc")] if j["phase_tag"] == "P2"]
                jr = [j for j in a_jobs_by_run[(s, sc, ref_pol)] if j["phase_tag"] == "P2"]
                nj_p2 += len(je)
                p2_eb.append(100.0 * sum(int(x["qos_pass"]) for x in je) / len(je))
                p2_rf.append(100.0 * sum(int(x["qos_pass"]) for x in jr) / len(jr))
        add_w("H3", f"G1 L->T Phase-2 QoS% vs {lbl}", "p2_qos_pct", list(zip(p2_eb, p2_rf)), n_ch=48, n_jobs=nj_p2)

        nj_p2_t2l = sum(sum(1 for j in a_jobs_by_run[(s, sc, "eblc")] if j["phase_tag"] == "P2") for s in (0, 1, 2) for sc in g1_t2l)
        nj_t2l_all = sum(len(a_jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g1_t2l)
        add_w("H3", f"G1 T->L Phase-2 IPC vs {lbl}", "phase2_ipc",
              [(float(a_runs[(s, "group1", sc, "eblc")]["phase2_ipc"]), float(a_runs[(s, "group1", sc, ref_pol)]["phase2_ipc"])) for s in (0, 1, 2) for sc in g1_t2l],
              n_ch=48, n_jobs=nj_p2_t2l)
        add_w("H3", f"G1 T->L agg_ipc vs {lbl}", "agg_ipc",
              [(float(a_runs[(s, "group1", sc, "eblc")]["agg_ipc"]), float(a_runs[(s, "group1", sc, ref_pol)]["agg_ipc"])) for s in (0, 1, 2) for sc in g1_t2l],
              n_ch=48, n_jobs=nj_t2l_all)
        add_w("H3", f"G1 T->L uncap_ipc vs {lbl}", "uncap_ipc",
              [(float(a_runs[(s, "group1", sc, "eblc")]["uncap_ipc"]), float(a_runs[(s, "group1", sc, ref_pol)]["uncap_ipc"])) for s in (0, 1, 2) for sc in g1_t2l],
              n_ch=48, n_jobs=nj_t2l_all)

        nj_g2 = sum(len(a_jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g2_scs)
        add_w("H3", f"G2 Mid-Job Splices IPC vs {lbl}", "agg_ipc",
              [(float(a_runs[(s, "group2", sc, "eblc")]["agg_ipc"]), float(a_runs[(s, "group2", sc, ref_pol)]["agg_ipc"])) for s in (0, 1, 2) for sc in g2_scs],
              n_ch=36, n_jobs=nj_g2)

        nj3 = sum(len(a_jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g3_scs)
        add_w("H4", f"G3 Job-Size QoS% vs {lbl}", "job_qos_pct",
              [(float(a_runs[(s, "group3", sc, "eblc")]["job_qos_pct"]), float(a_runs[(s, "group3", sc, ref_pol)]["job_qos_pct"])) for s in (0, 1, 2) for sc in g3_scs],
              n_ch=48, n_jobs=nj3)
        add_w("H4", f"G3 Job-Size IPC vs {lbl}", "agg_ipc",
              [(float(a_runs[(s, "group3", sc, "eblc")]["agg_ipc"]), float(a_runs[(s, "group3", sc, ref_pol)]["agg_ipc"])) for s in (0, 1, 2) for sc in g3_scs],
              n_ch=48, n_jobs=nj3)

        nj4 = sum(len(a_jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g4_scs)
        add_w("H5", f"G4 Kernels Agg IPC vs {lbl}", "agg_ipc",
              [(float(a_runs[(s, "group4", sc, "eblc")]["agg_ipc"]), float(a_runs[(s, "group4", sc, ref_pol)]["agg_ipc"])) for s in (0, 1, 2) for sc in g4_scs],
              n_ch=48, n_jobs=nj4)
        add_w("H5", f"G4 Kernels E/burst vs {lbl}", "e_per_burst_nj",
              [(float(a_runs[(s, "group4", sc, "eblc")]["e_per_burst_nj"]), float(a_runs[(s, "group4", sc, ref_pol)]["e_per_burst_nj"])) for s in (0, 1, 2) for sc in g4_scs],
              n_ch=48, n_jobs=nj4)
        add_w("H5", f"G4 Kernels EDP_host vs {lbl}", "edp_host_idx",
              [(float(a_runs[(s, "group4", sc, "eblc")]["edp_host_idx"]), float(a_runs[(s, "group4", sc, ref_pol)]["edp_host_idx"])) for s in (0, 1, 2) for sc in g4_scs],
              n_ch=48, n_jobs=nj4)

        # McNemar slices
        ep_l2t, rp_l2t = [], []
        for s in (0, 1, 2):
            for sc in g1_l2t:
                su = "spec2026" if sc.startswith("s26_") else "spec2006"
                for ch in range(4):
                    m_ids = sorted(
                        {k[4] for (k, p) in a_jobs if k[1] == sc and k[2] == s and k[3] == ch and p == "eblc" and a_jobs[(k, p)]["phase_tag"] == "P2"}
                        & {k[4] for (k, p) in a_jobs if k[1] == sc and k[2] == s and k[3] == ch and p == ref_pol and a_jobs[(k, p)]["phase_tag"] == "P2"}
                    )
                    for jid in m_ids:
                        k = (su, sc, s, ch, jid)
                        ep_l2t.append(int(a_jobs[(k, "eblc")]["qos_pass"]))
                        rp_l2t.append(int(a_jobs[(k, ref_pol)]["qos_pass"]))
        tot_j, n10, n01, mp, mp_str = exact_mcnemar(ep_l2t, rp_l2t)
        mcnemar_tests.append(("H3 (L->T Phase-2)", ref_pol, 12, 48, tot_j, n10, n01, mp_str))

        ep3, rp3 = [], []
        for s in (0, 1, 2):
            for sc in g3_scs:
                su = "spec2026" if sc.startswith("s26_") else "spec2006"
                for ch in range(4):
                    m_ids = sorted(
                        {k[4] for (k, p) in a_jobs if k[1] == sc and k[2] == s and k[3] == ch and p == "eblc"}
                        & {k[4] for (k, p) in a_jobs if k[1] == sc and k[2] == s and k[3] == ch and p == ref_pol}
                    )
                    for jid in m_ids:
                        k = (su, sc, s, ch, jid)
                        ep3.append(int(a_jobs[(k, "eblc")]["qos_pass"]))
                        rp3.append(int(a_jobs[(k, ref_pol)]["qos_pass"]))
        tot_j3, n10_3, n01_3, mp3, mp3_str = exact_mcnemar(ep3, rp3)
        mcnemar_tests.append(("H4 (All G3 sizes)", ref_pol, 12, 48, tot_j3, n10_3, n01_3, mp3_str))

    # === H6: Cross-Product Joint Stress (Track B xprod_dyn_pim runs) ===
    h6_keys = sorted({(k[0], k[1], k[2], k[3]) for k in b_runs if "xprod" in k[1].lower()})
    for ref_pol, lbl in [("at090", "AT-0.90T"), ("at098", "AT-0.98T")]:
        p_ws6 = [(float(b_runs[k + ("eblc",)]["ws_total"]), float(b_runs[k + (ref_pol,)]["ws_total"]))
                 for k in h6_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        p_q6 = [(float(b_runs[k + ("eblc",)]["job_qos_pct"]), float(b_runs[k + (ref_pol,)]["job_qos_pct"]))
                for k in h6_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        p_ep6 = [(float(b_eng[k + ("eblc",)]["e_per_burst_nj"]), float(b_eng[k + (ref_pol,)]["e_per_burst_nj"]))
                 for k in h6_keys if k + ("eblc",) in b_eng and k + (ref_pol,) in b_eng]
        p_edp6 = [(float(b_eng[k + ("eblc",)]["edp_host_idx"]), float(b_eng[k + (ref_pol,)]["edp_host_idx"]))
                  for k in h6_keys if k + ("eblc",) in b_eng and k + (ref_pol,) in b_eng]
        if p_ws6:
            add_w("H6", f"Cross-Product Weighted Speedup vs {lbl}", "ws_total", p_ws6, n_ch=len(p_ws6)*4)
            add_w("H6", f"Cross-Product QoS% vs {lbl}", "job_qos_pct", p_q6, n_ch=len(p_q6)*4)
        if p_ep6:
            add_w("H6", f"Cross-Product E/burst vs {lbl}", "e_per_burst_nj", p_ep6, n_ch=len(p_ep6)*4)
            add_w("H6", f"Cross-Product EDP_host vs {lbl}", "edp_host_idx", p_edp6, n_ch=len(p_edp6)*4)

    apply_holm(primary_tests, p_col="raw_p", out_col="holm_p")

    if dry_run:
        print(f"DRY-RUN OK: ingested Track A ({len(a_runs)} runs) + synthetic Track B ({len(b_runs)} runs); "
              f"computed {len(primary_tests)} H1-H6 Wilcoxon tests + {len(mcnemar_tests)} McNemar rows.")
        return

    csv_out = os.path.join(out_dir, "h1_h6_full_stats.csv")
    with open(csv_out, "w", newline="", encoding="utf-8") as f:
        fn = ["hyp_id", "description", "n_runs", "n_nz", "n_channels", "n_jobs", "metric",
              "eblc_mean", "ref_mean", "mean_diff", "cohen_dz", "raw_p", "holm_p", "sig_005"]
        w = csv.DictWriter(f, fieldnames=fn)
        w.writeheader()
        for r in primary_tests:
            w.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})

    tex_out = os.path.join(out_dir, "h1_h6_latex_tables.tex")
    tex_lines = [
        "% Auto-generated by ramulator/scripts/a33_full_h1_h6_stats.py",
        "\\begin{table*}[t]",
        "\\centering",
        "\\caption{Full Heterogeneity Statistical Summary ($\\text{H1}$--$\\text{H6}$, Holm--Bonferroni $\\alpha = 0.05$, Run-Level Exact Wilcoxon).}",
        "\\label{tab:hetero_h1_h6}",
        "\\small",
        "\\begin{tabular}{llrrrrrrl}",
        "\\toprule",
        "Hyp & Comparison & $(n_{\\text{runs}}, n_{\\text{nz}})$ & E-BLC & Ref & $\\Delta$ & $d_z$ & Holm $p$ & Sig? \\\\",
        "\\midrule",
    ]
    for r in primary_tests:
        desc_tex = r["description"].replace("_", "\\_").replace("<->", "$\\leftrightarrow$").replace("->", "$\\to$").replace("%", "\\%")
        tex_lines.append(
            f"{r['hyp_id']} & {desc_tex} & $({r['n_runs']}, {r['n_nz']})$ & "
            f"{r['eblc_mean']:.3f} & {r['ref_mean']:.3f} & {r['mean_diff']:+.3f} & "
            f"{r['cohen_dz']:+.2f} & {r['holm_p']:.3g} & {r['sig_005']} \\\\"
        )
    tex_lines += ["\\bottomrule", "\\end{tabular}", "\\end{table*}"]
    with open(tex_out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(tex_lines) + "\n")

    rep_out = os.path.join(out_dir, "h1_h6_full_report.md")
    md = [
        "# Full Joint Heterogeneity Statistical Report (`H1–H6`, Holm–Bonferroni `alpha = 0.05`)",
        "",
        "| Hyp | Test Description | `(n_runs, n_ch, n_jobs)` | `n_nz` | E-BLC | Ref | Mean Δ | `d_z` | Raw `p` | Holm `p` | Sig? |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in primary_tests:
        md.append(
            f"| **{r['hyp_id']}** | {r['description']} | `({r['n_runs']}, {r['n_channels']}, {r['n_jobs']})` | {r['n_nz']} | "
            f"{r['eblc_mean']:.4f} | {r['ref_mean']:.4f} | {r['mean_diff']:+.4f} | {r['cohen_dz']:+.2f} | "
            f"{r['raw_p']:.4g} | **{r['holm_p']:.4g}** | **{r['sig_005']}** |"
        )
    md += [
        "",
        "## Pooled Job-Level Exact McNemar Outcomes",
        "| Slice | Baseline | `(n_runs, n_ch, n_jobs)` | `n10` | `n01` | Exact `p` |",
        "|---|---|---|---:|---:|---:|",
    ]
    for gl, rp, nr, nc, nj, n10, n01, pstr in mcnemar_tests:
        md.append(f"| {gl} | `{rp}` | `({nr}, {nc}, {nj})` | **{n10:,}** | {n01:,} | **{pstr}** |")
    with open(rep_out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")
    print(f"Wrote {csv_out}\nWrote {tex_out}\nWrote {rep_out}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tracka-dir", default=DEFAULT_TRACKA)
    ap.add_argument("--trackb-dir", default=DEFAULT_TRACKB)
    ap.add_argument("--out-dir", default=DEFAULT_OUT)
    ap.add_argument("--dry-run", action="store_true", help="Validate Track A + synthetic Track B CSV ingestion without writing results.")
    args = ap.parse_args()

    if args.dry_run:
        with tempfile.TemporaryDirectory() as td:
            tb = os.path.join(td, "trackb")
            to = os.path.join(td, "out")
            os.makedirs(tb, exist_ok=True)
            make_synthetic_trackb(tb)
            run_pipeline(args.tracka_dir, tb, to, dry_run=True)
    else:
        run_pipeline(args.tracka_dir, args.trackb_dir, args.out_dir, dry_run=False)


if __name__ == "__main__":
    main()
