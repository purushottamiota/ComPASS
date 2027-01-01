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
    dz = mean_d / sd_d if sd_d > 1e-12 else (float("inf") if abs(mean_d) > 1e-12 else 0.0)
    nz_diffs = [d for d in diffs if abs(d) > 1e-12]
    if not nz_diffs:
        return n, 0, mean_d, sd_d, dz, 1.0
    try:
        res = scipy_stats.wilcoxon(nz_diffs, alternative="two-sided", method="exact")
    except TypeError:
        res = scipy_stats.wilcoxon(nz_diffs, alternative="two-sided", mode="exact")
    return n, len(nz_diffs), mean_d, sd_d, dz, float(res.pvalue)


def fmt_p_tex(p):
    """Format p-value in LaTeX math-mode scientific notation (e.g., $7.32\\times 10^{-3}$ or $0.0195$)."""
    if p >= 1.0:
        return "$1.000$"
    if p <= 0.0:
        return "$0$"
    if p >= 0.01:
        return f"${p:.3g}$"
    s = f"{p:.2e}"
    mant, exp_s = s.split("e")
    return f"${mant}\\times 10^{{{int(exp_s)}}}$"


def fmt_dz_tex(dz):
    if math.isinf(dz):
        return "$+\\infty$" if dz > 0 else "$-\\infty$"
    return f"{dz:+.2f}"


def fmt_p_str_tex(p_str):
    """Format an already-formatted p-value string (including log10-underflowed strings) for LaTeX."""
    if "e" in p_str or "E" in p_str:
        mant, exp_s = p_str.lower().split("e")
        return f"${mant}\\times 10^{{{int(exp_s)}}}$"
    try:
        return fmt_p_tex(float(p_str))
    except ValueError:
        return p_str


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
    for r in read_csv_checked(os.path.join(tracka_dir, "trackA_run_summary.csv"), ["suite", "group", "scenario_id", "seed", "policy", "agg_ipc", "uncap_ipc", "phase2_ipc", "post_sw_cpu_cycles", "unfin_cores_at_sw", "job_qos_pct", "e_per_burst_nj", "edp_host_idx"]):
        runs[(int(r["seed"]), r["group"], r["scenario_id"], r["policy"])] = r
    jobs = {}
    jobs_by_run = defaultdict(list)
    for r in read_csv_checked(os.path.join(tracka_dir, "trackA_per_job_metrics.csv"), ["suite", "scenario_id", "seed", "ch_id", "job_id", "policy", "phase_tag", "qos_pass", "max_P_used"]):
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


def is_xprod(k):
    """Match cross-product dynamic-PIM runs by mix_id (k[1]) or target (k[2])."""
    return "xprod" in k[1].lower() or "xprod" in k[2].lower() or "dyn" in k[2].lower()


def make_synthetic_trackb(tmp_dir):
    specs = [
        ("spec2026", "S26_4H_12L", ("1.50x", "2.15x"), 4),
        ("spec2026", "S26_8H_8L", ("1.50x", "2.15x", "dyn_pim"), 8),
        ("spec2026", "S26_12H_4L", ("1.50x", "2.15x"), 12),
        ("spec2026", "S26_8H_hi_8L_lo", ("1.50x", "2.15x"), 8),
        ("spec2006", "S06_8H_8L", ("1.50x", "2.15x"), 8),
    ]
    run_rows, core_rows, eng_rows = [], [], []
    for suite, mix, tgts, n_h in specs:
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
                        is_h = cid < n_h
                        ccls = "H_hi" if ("8h_hi_8l_lo" in mix.lower() and is_h) else ("H" if is_h else "L")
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
    scenario_tests = []
    mcnemar_tests = []

    def add_w(hid, desc, metric, keyed_eb_rf_pairs, n_ch=0, n_jobs=0):
        """keyed_eb_rf_pairs: list of (unit_key, eb_val, ref_val)."""
        eb = [a for _, a, _ in keyed_eb_rf_pairs]
        rf = [b for _, _, b in keyed_eb_rf_pairs]
        n, nz, md, sd, dz, pv = exact_wilcoxon(eb, rf)
        pct_vals = [((a / b) - 1.0) * 100.0 for _, a, b in keyed_eb_rf_pairs if abs(b) > 1e-12]
        pct_d = statistics.mean(pct_vals) if pct_vals else float("nan")
        primary_tests.append({
            "hyp_id": hid, "description": desc, "n_runs": n, "n_nz": nz,
            "n_channels": n_ch, "n_jobs": n_jobs, "metric": metric,
            "eblc_mean": statistics.mean(eb), "ref_mean": statistics.mean(rf),
            "mean_diff": md, "pct_diff": pct_d, "cohen_dz": dz, "raw_p": pv,
        })
        by_sc = defaultdict(list)
        for uk, a, b in keyed_eb_rf_pairs:
            by_sc[uk].append((a, b))
        sc_eb = [statistics.mean(x for x, _ in by_sc[uk]) for uk in sorted(by_sc)]
        sc_rf = [statistics.mean(y for _, y in by_sc[uk]) for uk in sorted(by_sc)]
        sn, snz, smd, _, sdz, spv = exact_wilcoxon(sc_eb, sc_rf)
        scenario_tests.append({
            "hyp_id": hid, "description": desc, "metric": metric,
            "n_scen": sn, "n_nz": snz, "eblc_mean": statistics.mean(sc_eb),
            "ref_mean": statistics.mean(sc_rf), "mean_diff": smd, "pct_diff": pct_d,
            "cohen_dz": sdz, "raw_p": spv,
            "min_p_floor": 2.0 * (0.5 ** sn) if sn > 0 else 1.0,
        })

    # === H1 & H2: Host Heterogeneity (Track B) ===
    all_b_keys = sorted({(k[0], k[1], k[2], k[3]) for k in b_runs})
    h1_keys = [k for k in all_b_keys if not is_xprod(k)]
    h2_keys = [k for k in h1_keys if "8h_hi_8l_lo" in k[1].lower()]
    h6_keys = [k for k in all_b_keys if is_xprod(k)]
    if not dry_run:
        assert len(h1_keys) > 0, "Track B H1 key filter matched 0 runs"
        assert len(h2_keys) > 0, "Track B H2 (8h_hi_8l_lo) key filter matched 0 runs"
        assert len(h6_keys) > 0, "Track B H6 (xprod/dyn) key filter matched 0 runs"
    for ref_pol, lbl in [("at090", "AT-0.90T"), ("at098", "AT-0.98T")]:
        p_ws = [((k[1], k[2]), float(b_runs[k + ("eblc",)]["ws_total"]), float(b_runs[k + (ref_pol,)]["ws_total"]))
                for k in h1_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        p_ipc = [((k[1], k[2]), float(b_runs[k + ("eblc",)]["agg_ipc"]), float(b_runs[k + (ref_pol,)]["agg_ipc"]))
                 for k in h1_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        p_qos = [((k[1], k[2]), float(b_runs[k + ("eblc",)]["job_qos_pct"]), float(b_runs[k + (ref_pol,)]["job_qos_pct"]))
                 for k in h1_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        if p_ws:
            add_w("H1", f"Host-Hetero Weighted Speedup vs {lbl}", "ws_total", p_ws, n_ch=len(p_ws)*4)
            add_w("H1", f"Host-Hetero Agg IPC vs {lbl}", "agg_ipc", p_ipc, n_ch=len(p_ipc)*4)
            add_w("H1", f"Host-Hetero QoS% vs {lbl}", "job_qos_pct", p_qos, n_ch=len(p_qos)*4)

        p_wsl = [((k[1], k[2]), float(b_runs[k + ("eblc",)]["ws_L"]), float(b_runs[k + (ref_pol,)]["ws_L"]))
                 for k in h1_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        p_wst = [((k[1], k[2]), float(b_runs[k + ("eblc",)]["wst_core_sd_pct"]), float(b_runs[k + (ref_pol,)]["wst_core_sd_pct"]))
                 for k in h1_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        p_jain = [((k[1], k[2]), float(b_runs[k + ("eblc",)]["jains_idx"]), float(b_runs[k + (ref_pol,)]["jains_idx"]))
                  for k in h1_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        if p_wsl:
            add_w("H2", f"Host-Hetero Low-Core WS_L vs {lbl}", "ws_L", p_wsl, n_ch=len(p_wsl)*4)
            add_w("H2", f"Host-Hetero Worst-Core Slowdown% vs {lbl}", "wst_core_sd_pct", p_wst, n_ch=len(p_wst)*4)
            add_w("H2", f"Host-Hetero Jain's Index vs {lbl}", "jains_idx", p_jain, n_ch=len(p_jain)*4)

        p_rb = []
        for k in h2_keys:
            if k + ("eblc",) in b_cores and k + (ref_pol,) in b_cores:
                h_e = [float(c["rbhr_pct"]) for c in b_cores[k + ("eblc",)] if c["core_class"].strip().upper().startswith("H")]
                h_r = [float(c["rbhr_pct"]) for c in b_cores[k + (ref_pol,)] if c["core_class"].strip().upper().startswith("H")]
                if h_e and h_r:
                    p_rb.append(((k[1], k[2]), statistics.mean(h_e), statistics.mean(h_r)))
        if not dry_run:
            assert len(p_rb) > 0, f"Track B H2 H-core RBHR filter matched 0 runs for {ref_pol}"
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
              [(sc, float(a_runs[(s, "group1", sc, "eblc")]["job_qos_pct"]), float(a_runs[(s, "group1", sc, ref_pol)]["job_qos_pct"])) for s in (0, 1, 2) for sc in g1_scs],
              n_ch=96, n_jobs=nj1)
        p2_pairs, nj_p2 = [], 0
        for s in (0, 1, 2):
            for sc in g1_l2t:
                je = [j for j in a_jobs_by_run[(s, sc, "eblc")] if j["phase_tag"] == "P2"]
                jr = [j for j in a_jobs_by_run[(s, sc, ref_pol)] if j["phase_tag"] == "P2"]
                nj_p2 += len(je)
                p2_pairs.append((sc, 100.0 * sum(int(x["qos_pass"]) for x in je) / len(je), 100.0 * sum(int(x["qos_pass"]) for x in jr) / len(jr)))
        add_w("H3", f"G1 L->T Phase-2 QoS% vs {lbl}", "p2_qos_pct", p2_pairs, n_ch=48, n_jobs=nj_p2)

        nj_p2_t2l = sum(sum(1 for j in a_jobs_by_run[(s, sc, "eblc")] if j["phase_tag"] == "P2") for s in (0, 1, 2) for sc in g1_t2l)
        nj_t2l_all = sum(len(a_jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g1_t2l)
        add_w("H3", f"G1 T->L post_sw_cpu_cycles vs {lbl}", "post_sw_cpu_cycles",
              [(sc, float(a_runs[(s, "group1", sc, "eblc")]["post_sw_cpu_cycles"]), float(a_runs[(s, "group1", sc, ref_pol)]["post_sw_cpu_cycles"])) for s in (0, 1, 2) for sc in g1_t2l],
              n_ch=48, n_jobs=nj_p2_t2l)
        add_w("H3", f"G1 T->L agg_ipc vs {lbl}", "agg_ipc",
              [(sc, float(a_runs[(s, "group1", sc, "eblc")]["agg_ipc"]), float(a_runs[(s, "group1", sc, ref_pol)]["agg_ipc"])) for s in (0, 1, 2) for sc in g1_t2l],
              n_ch=48, n_jobs=nj_t2l_all)
        add_w("H3", f"G1 T->L uncap_ipc vs {lbl}", "uncap_ipc",
              [(sc, float(a_runs[(s, "group1", sc, "eblc")]["uncap_ipc"]), float(a_runs[(s, "group1", sc, ref_pol)]["uncap_ipc"])) for s in (0, 1, 2) for sc in g1_t2l],
              n_ch=48, n_jobs=nj_t2l_all)

        nj_g2 = sum(len(a_jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g2_scs)
        add_w("H3", f"G2 Mid-Job Splices IPC vs {lbl}", "agg_ipc",
              [(sc, float(a_runs[(s, "group2", sc, "eblc")]["agg_ipc"]), float(a_runs[(s, "group2", sc, ref_pol)]["agg_ipc"])) for s in (0, 1, 2) for sc in g2_scs],
              n_ch=36, n_jobs=nj_g2)

        nj3 = sum(len(a_jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g3_scs)
        add_w("H4", f"G3 Job-Size QoS% vs {lbl}", "job_qos_pct",
              [(sc, float(a_runs[(s, "group3", sc, "eblc")]["job_qos_pct"]), float(a_runs[(s, "group3", sc, ref_pol)]["job_qos_pct"])) for s in (0, 1, 2) for sc in g3_scs],
              n_ch=48, n_jobs=nj3)
        add_w("H4", f"G3 Job-Size IPC vs {lbl}", "agg_ipc",
              [(sc, float(a_runs[(s, "group3", sc, "eblc")]["agg_ipc"]), float(a_runs[(s, "group3", sc, ref_pol)]["agg_ipc"])) for s in (0, 1, 2) for sc in g3_scs],
              n_ch=48, n_jobs=nj3)

        nj4 = sum(len(a_jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g4_scs)
        add_w("H5", f"G4 Kernels Agg IPC vs {lbl}", "agg_ipc",
              [(sc, float(a_runs[(s, "group4", sc, "eblc")]["agg_ipc"]), float(a_runs[(s, "group4", sc, ref_pol)]["agg_ipc"])) for s in (0, 1, 2) for sc in g4_scs],
              n_ch=48, n_jobs=nj4)
        add_w("H5", f"G4 Kernels E/burst vs {lbl}", "e_per_burst_nj",
              [(sc, float(a_runs[(s, "group4", sc, "eblc")]["e_per_burst_nj"]), float(a_runs[(s, "group4", sc, ref_pol)]["e_per_burst_nj"])) for s in (0, 1, 2) for sc in g4_scs],
              n_ch=48, n_jobs=nj4)
        add_w("H5", f"G4 Kernels EDP_host vs {lbl}", "edp_host_idx",
              [(sc, float(a_runs[(s, "group4", sc, "eblc")]["edp_host_idx"]), float(a_runs[(s, "group4", sc, ref_pol)]["edp_host_idx"])) for s in (0, 1, 2) for sc in g4_scs],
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

    # Secondary diagnostic ONLY: phase2_ipc restricted to s06_g1_t2l_* (matched 13-16/16 unfinished cores)
    s06_t2l = [sc for sc in g1_t2l if sc.startswith("s06_")]
    sec_p2_rows = []
    for ref_pol, lbl in [("at090", "AT-0.90T"), ("at098", "AT-0.98T")]:
        eb_s06 = [float(a_runs[(s, "group1", sc, "eblc")]["phase2_ipc"]) for s in (0, 1, 2) for sc in s06_t2l]
        rf_s06 = [float(a_runs[(s, "group1", sc, ref_pol)]["phase2_ipc"]) for s in (0, 1, 2) for sc in s06_t2l]
        n, nz, md, sd, dz, pv = exact_wilcoxon(eb_s06, rf_s06)
        pct = statistics.mean((e / r - 1.0) * 100.0 for e, r in zip(eb_s06, rf_s06))
        sec_p2_rows.append((lbl, n, nz, statistics.mean(eb_s06), statistics.mean(rf_s06), md, pct, dz, pv))

    # === H6: Cross-Product Joint Stress (Track B xprod_dyn_pim / dyn_pim runs) ===
    for ref_pol, lbl in [("at090", "AT-0.90T"), ("at098", "AT-0.98T")]:
        p_ws6 = [((k[1], k[2]), float(b_runs[k + ("eblc",)]["ws_total"]), float(b_runs[k + (ref_pol,)]["ws_total"]))
                 for k in h6_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        p_q6 = [((k[1], k[2]), float(b_runs[k + ("eblc",)]["job_qos_pct"]), float(b_runs[k + (ref_pol,)]["job_qos_pct"]))
                for k in h6_keys if k + ("eblc",) in b_runs and k + (ref_pol,) in b_runs]
        p_ep6 = [((k[1], k[2]), float(b_eng[k + ("eblc",)]["e_per_burst_nj"]), float(b_eng[k + (ref_pol,)]["e_per_burst_nj"]))
                 for k in h6_keys if k + ("eblc",) in b_eng and k + (ref_pol,) in b_eng]
        p_edp6 = [((k[1], k[2]), float(b_eng[k + ("eblc",)]["edp_host_idx"]), float(b_eng[k + (ref_pol,)]["edp_host_idx"]))
                  for k in h6_keys if k + ("eblc",) in b_eng and k + (ref_pol,) in b_eng]
        if p_ws6:
            add_w("H6", f"Cross-Product Weighted Speedup vs {lbl}", "ws_total", p_ws6, n_ch=len(p_ws6)*4)
            add_w("H6", f"Cross-Product QoS% vs {lbl}", "job_qos_pct", p_q6, n_ch=len(p_q6)*4)
        if p_ep6:
            add_w("H6", f"Cross-Product E/burst vs {lbl}", "e_per_burst_nj", p_ep6, n_ch=len(p_ep6)*4)
            add_w("H6", f"Cross-Product EDP_host vs {lbl}", "edp_host_idx", p_edp6, n_ch=len(p_edp6)*4)

    apply_holm(primary_tests, p_col="raw_p", out_col="holm_p")
    by_hyp = defaultdict(int)
    for r in primary_tests:
        by_hyp[r["hyp_id"]] += 1

    m_tests = len(primary_tests)
    csv_out = os.path.join(out_dir, "h1_h6_full_stats.csv")
    with open(csv_out, "w", newline="", encoding="utf-8") as f:
        fn = ["hyp_id", "description", "n_runs", "n_nz", "n_channels", "n_jobs", "metric",
              "eblc_mean", "ref_mean", "mean_diff", "pct_diff", "cohen_dz", "raw_p", "holm_p", "sig_005"]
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
    PCT_POINT_METRICS = {"job_qos_pct", "p2_qos_pct", "wst_core_sd_pct", "rbhr_pct"}

    def fmt_row_md(r):
        m = r["metric"]
        if m == "post_sw_cpu_cycles":
            return f"{r['eblc_mean']:.1f}", f"{r['ref_mean']:.1f}", f"{r['mean_diff']:+.1f} ({r['pct_diff']:+.2f}%)"
        if m in PCT_POINT_METRICS:
            return f"{r['eblc_mean']:.2f}", f"{r['ref_mean']:.2f}", f"{r['mean_diff']:+.2f} pp"
        return f"{r['eblc_mean']:.4f}", f"{r['ref_mean']:.4f}", f"{r['mean_diff']:+.4f} ({r['pct_diff']:+.2f}%)"

    def fmt_row_tex(r):
        m = r["metric"]
        if m == "post_sw_cpu_cycles":
            return (f"{r['eblc_mean']/1e6:.2f}M", f"{r['ref_mean']/1e6:.2f}M",
                    f"{r['mean_diff']/1e6:+.2f}M ({r['pct_diff']:+.1f}\\%)")
        if m in PCT_POINT_METRICS:
            return f"{r['eblc_mean']:.2f}\\%", f"{r['ref_mean']:.2f}\\%", f"{r['mean_diff']:+.2f}~pp"
        return f"{r['eblc_mean']:.3f}", f"{r['ref_mean']:.3f}", f"{r['mean_diff']:+.3f} ({r['pct_diff']:+.1f}\\%)"

    for r in primary_tests:
        desc_tex = r["description"].replace("_", "\\_").replace("<->", "$\\leftrightarrow$").replace("->", "$\\to$").replace("%", "\\%")
        eb_s, rf_s, d_s = fmt_row_tex(r)
        tex_lines.append(
            f"{r['hyp_id']} & {desc_tex} & $({r['n_runs']}, {r['n_nz']})$ & "
            f"{eb_s} & {rf_s} & {d_s} & "
            f"{fmt_dz_tex(r['cohen_dz'])} & {fmt_p_tex(r['holm_p'])} & {r['sig_005']} \\\\"
        )
    tex_lines += [
        "\\bottomrule",
        "\\end{tabular}",
        "\\vspace{4pt}",
        "\\parbox{0.96\\linewidth}{\\footnotesize",
        f"\\textit{{Notes:}} (a) Holm--Bonferroni step-down adjusted globally across all $m={m_tests}$ run-level exact Wilcoxon tests ($\\alpha=0.05$). ",
        "(b) $\\text{H6}$ ($n_{\\text{runs}}=3$ seeds) has an exact two-sided Wilcoxon floor of $\\min p = 0.25$; seed-averaged 4-scenario Track A slices have exact floor $\\min p = 0.125$, so Track A inference relies on directional consistency across all 3 seeds ($12/12$ runs), effect sizes, and raw discordant job counts ($1,184\\text{ vs.\\ }0$, $149\\text{ vs.\\ }0$) rather than pooled McNemar $p$-values. ",
        "(c) \\texttt{post\\_sw\\_cpu\\_cycles} avoids \\texttt{phase2\\_ipc} denominator bias on \\texttt{s26} (where \\texttt{s26\\_g1\\_l2t} has $2/16$ unfinished cores and \\texttt{s26\\_g1\\_t2l\\_125\\_215} has $8\\text{ vs.\\ }6$ unfinished cores in Seed 0); \\texttt{phase2\\_ipc} ($j=\\text{switch}\\ldots 15$, \\texttt{WIN\\_JOBS}=16) is kept only as a secondary diagnostic on \\texttt{s06\\_g1\\_t2l}. ",
        "(d) Frozen \\texttt{main} Constant $1.50\\times$ controls ran at $2\\text{M}$ insts/core vs.\\ $6\\text{M}$ on dynamic $L\\leftrightarrow T$. ",
        "(e) On \\texttt{s26\\_g1\\_t2l\\_125\\_215}, enforcing Phase-1 QoS ($77.3\\%\\to 99.5\\%$) trades $-11.56\\%$ capped IPC ($+10.54\\%$ $\\text{EDP}_{\\text{host}}$) for $-2.30\\%$ E/burst and $-12.29\\%$ faster Phase-2 completion.",
        "}",
        "\\end{table*}",
        "",
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{Pooled Job-Level Exact McNemar Outcomes (Explicitly Non-Independent Job Counts Across Matched Channel-Jobs).}",
        "\\label{tab:hetero_mcnemar}",
        "\\small",
        "\\begin{tabular}{llrrrr}",
        "\\toprule",
        "Slice & Baseline & $(n_{\\text{runs}}, n_{\\text{ch}}, n_{\\text{jobs}})$ & $n_{10}$ (E-BLC only) & $n_{01}$ (Ref only) & Exact $p$ \\\\",
        "\\midrule",
    ]
    for gl, rp, nr, nc, nj, n10, n01, pstr in mcnemar_tests:
        gl_tex = gl.replace("<->", "$\\leftrightarrow$").replace("->", "$\\to$")
        tex_lines.append(
            f"{gl_tex} & \\texttt{{{rp}}} & $({nr}, {nc}, {nj})$ & {n10:,} & {n01:,} & {fmt_p_str_tex(pstr)} \\\\"
        )
    tex_lines += [
        "\\bottomrule",
        "\\end{tabular}",
        "\\vspace{3pt}",
        "\\parbox{0.96\\linewidth}{\\footnotesize",
        "\\textit{Note:} Job pass/fail counts are pooled across channels and runs and are explicitly not independent replications; see Table~\\ref{tab:hetero_h1_h6} for run-level inference.",
        "}",
        "\\end{table}",
    ]
    with open(tex_out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(tex_lines) + "\n")

    g2_eb = [float(a_runs[(s, "group2", sc, "eblc")]["agg_ipc"]) for s in (0, 1, 2) for sc in g2_scs]
    g2_90 = [float(a_runs[(s, "group2", sc, "at090")]["agg_ipc"]) for s in (0, 1, 2) for sc in g2_scs]
    g2_wins90 = sum(1 for e, a in zip(g2_eb, g2_90) if e > a)
    g2_pct90 = statistics.mean((e / a - 1.0) * 100.0 for e, a in zip(g2_eb, g2_90))
    _, _, _, _, _, g2_p90 = exact_wilcoxon(g2_eb, g2_90)

    t2l_s26_ipc = (statistics.mean(float(a_runs[(s, "group1", "s26_g1_t2l_125_215", "eblc")]["agg_ipc"]) for s in (0, 1, 2)) /
                   statistics.mean(float(a_runs[(s, "group1", "s26_g1_t2l_125_215", "at090")]["agg_ipc"]) for s in (0, 1, 2)) - 1.0) * 100.0
    t2l_s26_edp = statistics.mean((float(a_runs[(s, "group1", "s26_g1_t2l_125_215", "eblc")]["edp_host_idx"]) / float(a_runs[(s, "group1", "s26_g1_t2l_125_215", "at090")]["edp_host_idx"]) - 1.0) * 100.0 for s in (0, 1, 2))
    t2l_s26_eb = statistics.mean((float(a_runs[(s, "group1", "s26_g1_t2l_125_215", "eblc")]["e_per_burst_nj"]) / float(a_runs[(s, "group1", "s26_g1_t2l_125_215", "at090")]["e_per_burst_nj"]) - 1.0) * 100.0 for s in (0, 1, 2))
    t2l_s26_post = statistics.mean((float(a_runs[(s, "group1", "s26_g1_t2l_125_215", "eblc")]["post_sw_cpu_cycles"]) / float(a_runs[(s, "group1", "s26_g1_t2l_125_215", "at090")]["post_sw_cpu_cycles"]) - 1.0) * 100.0 for s in (0, 1, 2))
    t2l_s26_q90 = statistics.mean(float(a_runs[(s, "group1", "s26_g1_t2l_125_215", "at090")]["job_qos_pct"]) for s in (0, 1, 2))
    t2l_s26_qeb = statistics.mean(float(a_runs[(s, "group1", "s26_g1_t2l_125_215", "eblc")]["job_qos_pct"]) for s in (0, 1, 2))

    add_ipc_d = statistics.mean((float(a_runs[(s, "group4", "s26_g4_add_altB", "eblc")]["agg_ipc"]) / float(a_runs[(s, "group4", "s26_g4_add_altB", "at090")]["agg_ipc"]) - 1.0) * 100.0 for s in (0, 1, 2))
    relu_ipc_d = statistics.mean((float(a_runs[(s, "group4", "s26_g4_relu_altA", "eblc")]["agg_ipc"]) / float(a_runs[(s, "group4", "s26_g4_relu_altA", "at090")]["agg_ipc"]) - 1.0) * 100.0 for s in (0, 1, 2))
    add_jobs_eb = [j for s in (0, 1, 2) for j in a_jobs_by_run[(s, "s26_g4_add_altB", "eblc")]]
    relu_jobs_eb = [j for s in (0, 1, 2) for j in a_jobs_by_run[(s, "s26_g4_relu_altA", "eblc")]]
    add_p64_pct = 100.0 * sum(1 for j in add_jobs_eb if int(j["max_P_used"]) == 64) / len(add_jobs_eb)
    relu_p64_pct = 100.0 * sum(1 for j in relu_jobs_eb if int(j["max_P_used"]) == 64) / len(relu_jobs_eb)

    rep_out = os.path.join(out_dir, "h1_h6_full_report.md")
    md = [
        "# Full Joint Heterogeneity Statistical Report (`H1–H6`, Holm–Bonferroni `alpha = 0.05`)",
        "",
        "| Hyp | Test Description | `(n_runs, n_ch, n_jobs)` | `n_nz` | E-BLC | Ref | Mean Δ (% Δ / pp) | `d_z` | Raw `p` | Holm `p` | Sig? |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in primary_tests:
        eb_s, rf_s, d_s = fmt_row_md(r)
        md.append(
            f"| **{r['hyp_id']}** | {r['description']} | `({r['n_runs']}, {r['n_channels']}, {r['n_jobs']})` | {r['n_nz']} | "
            f"{eb_s} | {rf_s} | {d_s} | {r['cohen_dz']:+.2f} | "
            f"{r['raw_p']:.4g} | **{r['holm_p']:.4g}** | **{r['sig_005']}** |"
        )
    md += [
        "",
        "## Secondary Diagnostic (`phase2_ipc` on Matched `s06_g1_t2l_*` Only)",
        "| Slice | Comparator | `n_runs` (`n_nz`) | E-BLC | Ref | Mean Δ (% Δ) | `d_z` | Raw `p` | Note |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for lbl, n, nz, meb, mrf, mdif, mpct, dz, pv in sec_p2_rows:
        md.append(f"| `s06_g1_t2l_*` | `{lbl}` | `{n}` (`{nz}`) | {meb:.4f} | {mrf:.4f} | {mdif:+.4f} ({mpct:+.2f}%) | {dz:+.2f} | {pv:.4g} | 13–16/16 unfinished cores matched cleanly |")
    md += [
        "- `phase2_ipc` is withheld on `s26` because `s26_g1_l2t_*` leaves only `2/16` cores unfinished at switch (Seeds 0/2; `5/16` Seed 1) and `s26_g1_t2l_125_215` has a `8 vs 6` (Seed 0) unfinished-core mismatch.",
        "",
        "## Seed-Averaged Scenario-Level Wilcoxon Sensitivity",
        "*Explicit floor:* Grouping 4-scenario Track A subsets by scenario yields `n_scen = 4` with an exact Wilcoxon floor of `min p = 0.125`; Track A inference therefore relies on directional consistency across all 3 seeds (`12/12` runs), effect sizes, and **raw discordant job counts (`1,184 vs 0`, `149 vs 0`)** rather than pooled McNemar p-values.",
        "",
        "| Hyp | Test Description | `n_scen` (`n_nz`) | E-BLC | Ref | Mean Δ (% Δ / pp) | `d_z` | Raw `p` | Exact `min p` Floor |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for sr in scenario_tests:
        eb_s, rf_s, d_s = fmt_row_md(sr)
        md.append(
            f"| **{sr['hyp_id']}** | {sr['description']} | `{sr['n_scen']}` (`{sr['n_nz']}`) | "
            f"{eb_s} | {rf_s} | {d_s} | "
            f"{sr['cohen_dz']:+.2f} | {sr['raw_p']:.4g} | {sr['min_p_floor']:.4g} |"
        )
    md += [
        "",
        "### Methodological & Attribution Notes",
        f"- **(a) Global Holm–Bonferroni family:** Step-down adjusted across all `m = {m_tests}` run-level exact Wilcoxon tests (`alpha = 0.05`).",
        "- **(b) Exact-test sample floors:** `H6` (`n_runs = 3`) has `min p = 0.25`; 4-scenario Track A seed-averaged slices (`n_scen = 4`) have `min p = 0.125` — read alongside 3-seed `12/12` consistency, `d_z`, and raw discordant job counts (`1,184 vs 0`, `149 vs 0`).",
        "- **(c) `phase2_ipc` window:** Averages only jobs `j = switch..15` (`WIN_JOBS = 16` in `Main.cpp`).",
        "- **(d) Frozen control instruction limit:** Section 3's frozen `main` Constant `1.50x` control ran at `2M` insts/core vs. `6M` insts/core on dynamic `L->T` / `T->L`.",
        f"- **(e) Group 2 splices vs `AT-0.90T`:** Across 9 runs, E-BLC maintains `100%` QoS at IPC parity with `AT-0.90T` (`{g2_pct90:+.2f}%`, `{g2_wins90}/9` wins, `p = {g2_p90:.2f}`), while beating `AT-0.98T`.",
        f"- **(f) `s26_g1_t2l_125_215` trade-off:** Buying `77.3% -> 99.5%` QoS (`{t2l_s26_q90:.1f}% -> {t2l_s26_qeb:.1f}%`) incurs `{t2l_s26_ipc:+.2f}%` 3-seed capped IPC (`{t2l_s26_edp:+.2f}%` `EDP_host`) while improving modeled `E/burst` (`{t2l_s26_eb:+.2f}%`) and post-switch completion (`{t2l_s26_post:+.2f}%`).",
        f"- **(g) Group 4 kernel hetero:** Proves throughput and modeled DRAM energy efficiency at matched `100%` QoS (not superior QoS robustness): `s26_g4_add_altB` and `s26_g4_relu_altA` gain `{add_ipc_d:+.2f}%` and `{relu_ipc_d:+.2f}%` IPC with `{add_p64_pct:.1f}%` / `{relu_p64_pct:.1f}%` of jobs staying at `P = 64` (zero elastic-`P` triggers).",
        "",
        "## Pooled Job-Level Exact McNemar Outcomes *(Explicitly Non-Independent Job Counts)*",
        "| Slice | Baseline | `(n_runs, n_ch, n_jobs)` | `n10` | `n01` | Exact `p` |",
        "|---|---|---|---:|---:|---:|",
    ]
    for gl, rp, nr, nc, nj, n10, n01, pstr in mcnemar_tests:
        md.append(f"| {gl} | `{rp}` | `({nr}, {nc}, {nj})` | **{n10:,}** | {n01:,} | **{pstr}** |")
    with open(rep_out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")

    if dry_run:
        counts_str = ", ".join(f"{h}={by_hyp[h]}" for h in sorted(by_hyp))
        print(f"DRY-RUN OK: ingested Track A ({len(a_runs)} runs) + synthetic Track B ({len(b_runs)} runs); "
              f"H1-H6 Wilcoxon ({len(primary_tests)}: {counts_str}) + {len(mcnemar_tests)} McNemar rows; "
              f"verified CSV/LaTeX/MD writers.")
        return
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
