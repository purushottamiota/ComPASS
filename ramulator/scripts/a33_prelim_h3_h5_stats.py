#!/usr/bin/env python3
"""
Task A3.3a: Preliminary Track A Statistical Tests (H3, H4, H5) with Holm-Bonferroni (alpha=0.05).

Respects experimental units explicitly:
  - Reports (n_runs, n_channels, n_jobs) separately for every test.
  - Primary paired exact Wilcoxon signed-rank tests run strictly at the run (seed x scenario) level
    (never pseudo-replicating channels or jobs as independent N).
  - Pooled per-job exact McNemar (binomtest on discordant pass/fail pairs with matched
    (suite, scenario_id, seed, ch_id, job_id)) is reported alongside and labeled explicitly as
    a pooled job-level outcome.
  - Reuses Constant Tight (1.25x, 1.50x) & Constant Loose (2.15x) reference runs from
    main/85f4cb62 under ramulator/results/seed{0,1,2}/.
  - Holds H1, H2, H6 until Track B 3-seed CSVs arrive for Day 3 midday merge.
"""
import csv
import math
import os
import statistics
from collections import defaultdict
from scipy import stats as scipy_stats

ROOT_WIN = r"c:\Users\purushottam\Desktop\memory_project"
FROZEN_DIR = os.path.join(ROOT_WIN, "ramulator", "results", "hetero_pim", "frozen_3seed")
RES_MAIN = os.path.join(ROOT_WIN, "ramulator", "results")


def exact_wilcoxon(x_vals, y_vals):
    """Exact paired two-sided Wilcoxon signed-rank test + Hodges-Lehmann / mean delta + d_z."""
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


def _binom_two_sided_log10_p(k, n):
    """Compute exact two-sided binomial (p=0.5) log10(pvalue) using lgamma for underflowed tails."""
    k_hi = max(k, n - k)
    ln10 = math.log(10.0)
    log_p_terms = []
    lg_n1 = math.lgamma(n + 1)
    log_half_n = -n * math.log(2.0)
    for j in range(k_hi, n + 1):
        lp = lg_n1 - math.lgamma(j + 1) - math.lgamma(n - j + 1) + log_half_n
        log_p_terms.append(lp)
    m_max = max(log_p_terms)
    ln_tail = m_max + math.log(sum(math.exp(x - m_max) for x in log_p_terms))
    ln_two = math.log(2.0) + ln_tail
    return min(0.0, ln_two / ln10)


def fmt_p_exact(p, k=None, n=None):
    """Format p-value, falling back to log10-space exact binomial when float64 underflows to 0.0."""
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


def exact_mcnemar(eb_pass, ref_pass):
    """Exact two-sided McNemar test via exact binomial test on discordant pairs."""
    n10 = sum(1 for e, r in zip(eb_pass, ref_pass) if e == 1 and r == 0)  # EBLC pass, ref fail
    n01 = sum(1 for e, r in zip(eb_pass, ref_pass) if e == 0 and r == 1)  # EBLC fail, ref pass
    n_disc = n10 + n01
    if n_disc == 0:
        return len(eb_pass), n10, n01, 1.0, "1"
    p = float(scipy_stats.binomtest(n10, n_disc, 0.5, alternative="two-sided").pvalue)
    p_str = fmt_p_exact(p, k=n10, n=n_disc)
    return len(eb_pass), n10, n01, p, p_str


def apply_holm(rows, p_col="raw_p", out_col="holm_p"):
    """Holm-Bonferroni step-down adjusted p-values for primary run-level family."""
    indexed = sorted(enumerate(rows), key=lambda t: t[1][p_col])
    m = len(rows)
    prev_adj = 0.0
    for rank, (orig_idx, r) in enumerate(indexed):
        adj = min(1.0, r[p_col] * (m - rank))
        adj = max(prev_adj, adj)
        prev_adj = adj
        rows[orig_idx][out_col] = adj
        rows[orig_idx]["sig_005"] = "YES" if adj < 0.05 else "NO"


def load_main_control_ipcs():
    """Load Constant Tight (1.25x, 1.50x) and Constant Loose (2.15x) E-BLC & AT-BLC IPC from frozen main."""
    ctrl = {}
    for seed in (0, 1, 2):
        for suite in ("spec2006", "spec2026"):
            for tgt in ("1.25", "1.5", "2.15"):
                p = os.path.join(
                    RES_MAIN, f"seed{seed}", "eblc", "warm_off_gb02_nolend",
                    suite, f"target{tgt}", "_csvs", "compass_evaluation_metrics.csv"
                )
                if not os.path.isfile(p):
                    continue
                with open(p, encoding="utf-8") as f:
                    for r in csv.DictReader(f):
                        if r["Policy"] == "E-BLC (BLP+QoS+P256+PREA)":
                            ctrl[(seed, suite, tgt, "eblc")] = float(r["Host_IPC"])
                        elif r["Policy"] == "Throughput Balancer (AT-BLC)":
                            ctrl[(seed, suite, tgt, "at090")] = float(r["Host_IPC"])
    return ctrl


def main():
    run_sum_p = os.path.join(FROZEN_DIR, "trackA_run_summary.csv")
    per_job_p = os.path.join(FROZEN_DIR, "trackA_per_job_metrics.csv")
    assert os.path.isfile(run_sum_p) and os.path.isfile(per_job_p), "Run A3.2 before A3.3a"

    runs = {}
    with open(run_sum_p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            runs[(int(r["seed"]), r["group"], r["scenario_id"], r["policy"])] = r

    jobs = {}
    jobs_by_run = defaultdict(list)
    with open(per_job_p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            key = (r["suite"], r["scenario_id"], int(r["seed"]), int(r["ch_id"]), int(r["job_id"]))
            jobs[(key, r["policy"])] = r
            jobs_by_run[(int(r["seed"]), r["scenario_id"], r["policy"])].append(r)

    ctrl = load_main_control_ipcs()

    primary_tests = []
    mcnemar_tests = []

    def add_wilcoxon(hid, desc, grp_note, metric_name, pairs_eb_ref, n_ch=0, n_jobs=0):
        eb = [a for a, _ in pairs_eb_ref]
        rf = [b for _, b in pairs_eb_ref]
        n, nz, md, sd, dz, pv = exact_wilcoxon(eb, rf)
        primary_tests.append({
            "hyp_id": hid,
            "description": desc,
            "unit": "run (seed x scenario)",
            "n_runs": n,
            "n_nz": nz,
            "n_channels": n_ch,
            "n_jobs": n_jobs,
            "metric": metric_name,
            "eblc_mean": statistics.mean(eb),
            "ref_mean": statistics.mean(rf),
            "mean_diff": md,
            "sd_diff": sd,
            "cohen_dz": dz,
            "raw_p": pv,
            "notes": grp_note,
        })

    # === H3: Bidirectional L<->T & Mid-Job Splices ===
    # H3.1: Group 1 QoS% vs AT-0.90T & AT-0.98T (all 8 G1 scenarios x 3 seeds = 24 runs)
    g1_scs = sorted({sc for _, g, sc, _ in runs if g == "group1"})
    g1_l2t = [sc for sc in g1_scs if "l2t" in sc]
    g1_t2l = [sc for sc in g1_scs if "t2l" in sc]

    for ref_pol, lbl in [("at090", "AT-0.90T"), ("at098", "AT-0.98T")]:
        pairs_q = [(float(runs[(s, "group1", sc, "eblc")]["job_qos_pct"]),
                    float(runs[(s, "group1", sc, ref_pol)]["job_qos_pct"]))
                   for s in (0, 1, 2) for sc in g1_scs]
        nj = sum(len(jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g1_scs)
        add_wilcoxon("H3", f"G1 L<->T QoS% vs {lbl}", "Run-level L->T + T->L QoS compliance", "job_qos_pct", pairs_q, n_ch=len(pairs_q)*4, n_jobs=nj)

        # Phase-2 QoS% on L->T runs (n_runs = 12)
        p2_eb, p2_rf = [], []
        nj_p2_l2t = 0
        for s in (0, 1, 2):
            for sc in g1_l2t:
                je = [j for j in jobs_by_run[(s, sc, "eblc")] if j["phase_tag"] == "P2"]
                jr = [j for j in jobs_by_run[(s, sc, ref_pol)] if j["phase_tag"] == "P2"]
                nj_p2_l2t += len(je)
                p2_eb.append(100.0 * sum(int(x["qos_pass"]) for x in je) / len(je))
                p2_rf.append(100.0 * sum(int(x["qos_pass"]) for x in jr) / len(jr))
        add_wilcoxon("H3", f"G1 L->T Phase-2 QoS% vs {lbl}", "Tight shock phase only (12 runs)", "p2_qos_pct", list(zip(p2_eb, p2_rf)), n_ch=48, n_jobs=nj_p2_l2t)

        # Pooled job-level exact McNemar for L->T Phase-2 transient misses + overall G1 QoS
        ep_l2t, rp_l2t = [], []
        for s in (0, 1, 2):
            for sc in g1_l2t:
                for ch in range(4):
                    m_ids = sorted(
                        {k[4] for (k, p) in jobs if k[1] == sc and k[2] == s and k[3] == ch and p == "eblc" and jobs[(k, p)]["phase_tag"] == "P2"}
                        & {k[4] for (k, p) in jobs if k[1] == sc and k[2] == s and k[3] == ch and p == ref_pol and jobs[(k, p)]["phase_tag"] == "P2"}
                    )
                    for jid in m_ids:
                        su = "spec2026" if sc.startswith("s26_") else "spec2006"
                        k = (su, sc, s, ch, jid)
                        ep_l2t.append(int(jobs[(k, "eblc")]["qos_pass"]))
                        rp_l2t.append(int(jobs[(k, ref_pol)]["qos_pass"]))
        tot_j, n10, n01, mp, mp_str = exact_mcnemar(ep_l2t, rp_l2t)
        mcnemar_tests.append(("H3 (L->T Phase-2)", ref_pol, len(g1_l2t)*3, len(g1_l2t)*12, tot_j, n10, n01, mp, mp_str, "Pooled job-level outcome"))

    # H3.2: T->L Phase-2 IPC recovery, full agg_ipc, and uncap_ipc vs AT-0.90T/0.98T (n_runs = 12)
    nj_p2_t2l = sum(sum(1 for j in jobs_by_run[(s, sc, "eblc")] if j["phase_tag"] == "P2") for s in (0, 1, 2) for sc in g1_t2l)
    nj_t2l_all = sum(len(jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g1_t2l)
    for ref_pol, lbl in [("at090", "AT-0.90T"), ("at098", "AT-0.98T")]:
        pairs_p2ipc = [(float(runs[(s, "group1", sc, "eblc")]["phase2_ipc"]),
                        float(runs[(s, "group1", sc, ref_pol)]["phase2_ipc"]))
                       for s in (0, 1, 2) for sc in g1_t2l]
        add_wilcoxon("H3", f"G1 T->L Phase-2 IPC vs {lbl}", "Loose recovery phase IPC (n_runs=12)", "phase2_ipc", pairs_p2ipc, n_ch=48, n_jobs=nj_p2_t2l)
        pairs_agg_t2l = [(float(runs[(s, "group1", sc, "eblc")]["agg_ipc"]),
                          float(runs[(s, "group1", sc, ref_pol)]["agg_ipc"]))
                         for s in (0, 1, 2) for sc in g1_t2l]
        add_wilcoxon("H3", f"G1 T->L agg_ipc vs {lbl}", "Full-run capped IPC on T->L (n_runs=12)", "agg_ipc", pairs_agg_t2l, n_ch=48, n_jobs=nj_t2l_all)
        pairs_uncap_t2l = [(float(runs[(s, "group1", sc, "eblc")]["uncap_ipc"]),
                            float(runs[(s, "group1", sc, ref_pol)]["uncap_ipc"]))
                           for s in (0, 1, 2) for sc in g1_t2l]
        add_wilcoxon("H3", f"G1 T->L uncap_ipc vs {lbl}", "Full-run uncapped IPC on T->L (n_runs=12)", "uncap_ipc", pairs_uncap_t2l, n_ch=48, n_jobs=nj_t2l_all)

    # Group 2 mid-job splices: E-BLC vs AT-0.90T and AT-0.98T agg_ipc (n_runs = 9)
    g2_scs = sorted({sc for _, g, sc, _ in runs if g == "group2"})
    nj_g2 = sum(len(jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g2_scs)
    for ref_pol, lbl in [("at090", "AT-0.90T"), ("at098", "AT-0.98T")]:
        add_wilcoxon("H3", f"G2 Mid-Job Splices IPC vs {lbl}", "3 splice epochs x 3 seeds (100% QoS on E-BLC)", "agg_ipc",
                     [(float(runs[(s, "group2", sc, "eblc")]["agg_ipc"]), float(runs[(s, "group2", sc, ref_pol)]["agg_ipc"])) for s in (0, 1, 2) for sc in g2_scs], n_ch=36, n_jobs=nj_g2)

    # === H4: Job-Size Scaling & Fixed-Deadline Stress ===
    g3_scs = sorted({sc for _, g, sc, _ in runs if g == "group3"})
    for ref_pol, lbl in [("at090", "AT-0.90T"), ("at098", "AT-0.98T")]:
        pairs_q3 = [(float(runs[(s, "group3", sc, "eblc")]["job_qos_pct"]),
                     float(runs[(s, "group3", sc, ref_pol)]["job_qos_pct"]))
                    for s in (0, 1, 2) for sc in g3_scs]
        nj3 = sum(len(jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g3_scs)
        add_wilcoxon("H4", f"G3 Job-Size QoS% vs {lbl}", "Prop 1.75x + Fixed 2.00x (12 runs)", "job_qos_pct", pairs_q3, n_ch=48, n_jobs=nj3)

        pairs_i3 = [(float(runs[(s, "group3", sc, "eblc")]["agg_ipc"]),
                     float(runs[(s, "group3", sc, ref_pol)]["agg_ipc"]))
                    for s in (0, 1, 2) for sc in g3_scs]
        add_wilcoxon("H4", f"G3 Job-Size IPC vs {lbl}", "Agg capped IPC across size mixes (12 runs)", "agg_ipc", pairs_i3, n_ch=48, n_jobs=nj3)

        # Matched job-level McNemar across G3
        ep3, rp3 = [], []
        for s in (0, 1, 2):
            for sc in g3_scs:
                for ch in range(4):
                    m_ids = sorted(
                        {k[4] for (k, p) in jobs if k[1] == sc and k[2] == s and k[3] == ch and p == "eblc"}
                        & {k[4] for (k, p) in jobs if k[1] == sc and k[2] == s and k[3] == ch and p == ref_pol}
                    )
                    for jid in m_ids:
                        su = "spec2026" if sc.startswith("s26_") else "spec2006"
                        k = (su, sc, s, ch, jid)
                        ep3.append(int(jobs[(k, "eblc")]["qos_pass"]))
                        rp3.append(int(jobs[(k, ref_pol)]["qos_pass"]))
        tot_j, n10, n01, mp, mp_str = exact_mcnemar(ep3, rp3)
        mcnemar_tests.append(("H4 (All G3 sizes)", ref_pol, 12, 48, tot_j, n10, n01, mp, mp_str, "Pooled job-level outcome"))

    # === H5: Kernel Heterogeneity ===
    g4_scs = sorted({sc for _, g, sc, _ in runs if g == "group4"})
    for ref_pol, lbl in [("at090", "AT-0.90T"), ("at098", "AT-0.98T")]:
        nj4 = sum(len(jobs_by_run[(s, sc, "eblc")]) for s in (0, 1, 2) for sc in g4_scs)
        add_wilcoxon("H5", f"G4 Kernels Agg IPC vs {lbl}", "ADD, MUL, ReLU, GEMV 0.5x @ 6M (12 runs)", "agg_ipc",
                     [(float(runs[(s, "group4", sc, "eblc")]["agg_ipc"]), float(runs[(s, "group4", sc, ref_pol)]["agg_ipc"])) for s in (0, 1, 2) for sc in g4_scs], n_ch=48, n_jobs=nj4)
        add_wilcoxon("H5", f"G4 Kernels E/burst vs {lbl}", "Micron Y4BM 7500 WT w/ PIM_WR core pricing (12 runs)", "e_per_burst_nj",
                     [(float(runs[(s, "group4", sc, "eblc")]["e_per_burst_nj"]), float(runs[(s, "group4", sc, ref_pol)]["e_per_burst_nj"])) for s in (0, 1, 2) for sc in g4_scs], n_ch=48, n_jobs=nj4)
        add_wilcoxon("H5", f"G4 Kernels EDP_host vs {lbl}", "Host-normalized EDP across kernel hetero (12 runs)", "edp_host_idx",
                     [(float(runs[(s, "group4", sc, "eblc")]["edp_host_idx"]), float(runs[(s, "group4", sc, ref_pol)]["edp_host_idx"])) for s in (0, 1, 2) for sc in g4_scs], n_ch=48, n_jobs=nj4)

    apply_holm(primary_tests, p_col="raw_p", out_col="holm_p")

    # Save CSV
    csv_out = os.path.join(FROZEN_DIR, "h3_h5_prelim_stats.csv")
    with open(csv_out, "w", newline="", encoding="utf-8") as f:
        fn = ["hyp_id", "description", "unit", "n_runs", "n_nz", "n_channels", "n_jobs", "metric",
              "eblc_mean", "ref_mean", "mean_diff", "sd_diff", "cohen_dz", "raw_p", "holm_p", "sig_005", "notes"]
        w = csv.DictWriter(f, fieldnames=fn)
        w.writeheader()
        for r in primary_tests:
            w.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})

    # Control comparison summary vs frozen main (85f4cb62 Constant 1.25x, 1.50x, 2.15x)
    ctrl_lines = []
    for suite_lbl, prefix_sc in [("spec2006", "s06"), ("spec2026", "s26")]:
        c215 = [ctrl.get((s, suite_lbl, "2.15", "eblc")) for s in (0, 1, 2)]
        c150 = [ctrl.get((s, suite_lbl, "1.5", "eblc")) for s in (0, 1, 2)]
        t2l_150 = [float(runs[(s, "group1", f"{prefix_sc}_g1_t2l_150_215", "eblc")]["agg_ipc"]) for s in (0, 1, 2)]
        l2t_150 = [float(runs[(s, "group1", f"{prefix_sc}_g1_l2t_215_150", "eblc")]["agg_ipc"]) for s in (0, 1, 2)]
        if all(x is not None for x in c215 + c150):
            ctrl_lines.append(
                f"- **`{suite_lbl}` vs. Frozen `main` Controls:** Constant `1.50x` E-BLC IPC = `{statistics.mean(c150):.3f}` | Constant `2.15x` E-BLC IPC = `{statistics.mean(c215):.3f}` "
                f"| Dynamic `L->T (2.15->1.50)` = `{statistics.mean(l2t_150):.3f}` | Dynamic `T->L (1.50->2.15)` = `{statistics.mean(t2l_150):.3f}`"
            )

    md = [
        "# Preliminary Track A Statistical Tests (`H3–H5`, Holm–Bonferroni `alpha = 0.05`)",
        "",
        "**Experimental-Unit Discipline:** All primary paired exact Wilcoxon signed-rank tests operate at the **`run (seed x scenario)`** unit (no channel/job pseudo-replication). Exact McNemar outcomes on matched `(suite, scenario, seed, ch, job_id)` pairs are reported separately and explicitly labeled as **pooled job-level outcomes**. (`H1, H2, H6` held until Track B's 3-seed CSVs arrive.)",
        "",
        "## 1. Primary Run-Level Paired Exact Wilcoxon Tests (`Holm–Bonferroni alpha = 0.05`)",
        "| Hyp | Test Description | `(n_runs, n_ch, n_jobs)` | `n_nz` | E-BLC Mean | Ref Mean | Mean Δ | Cohen `d_z` | Raw `p` | Holm `p` | Sig? |",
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
        "*Note (`n_nz`):* `H4 G3 Job-Size QoS% vs AT-0.90T` has `n_nz=6` (`6` of `12` runs tie at `100.0%` QoS across `prop_175`, reducing the effective Wilcoxon rank sample to the `6` non-tied `fixed_200` runs).",
        "",
        "## 2. Pooled Job-Level Exact McNemar Outcomes *(Explicitly Not Independent Replications)*",
        "| Group Slice | Baseline | `(n_runs, n_ch, n_jobs_matched)` | `E-BLC Pass / Ref Fail (n10)` | `E-BLC Fail / Ref Pass (n01)` | Exact `p` |",
        "|---|---|---|---:|---:|---:|",
    ]
    for g_lbl, rpol, nr, nc, nj, n10, n01, mp, mp_str, nt in mcnemar_tests:
        md.append(f"| {g_lbl} | `{rpol}` | `({nr}, {nc}, {nj})` | **{n10:,}** | {n01:,} | **{mp_str}** |")

    md += [
        "",
        "## 3. Reference Comparison vs. Frozen `main` (`85f4cb62`) Constant Controls",
        *ctrl_lines,
        "",
        "### Methodological Footnotes",
        "1. `phase2_ipc` averages only jobs `j = switch..15` (`WIN_JOBS = 16` in `Main.cpp`).",
        "2. Section 3's frozen `main` Constant `1.50x` control (`7.011` / `37.404` IPC) ran at `2M` insts/core vs. `6M` insts/core on dynamic `L->T` / `T->L`.",
    ]

    rep_p = os.path.join(FROZEN_DIR, "h3_h5_prelim_report.md")
    with open(rep_p, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")
    print(f"Wrote {csv_out}\nWrote {rep_p}", flush=True)


if __name__ == "__main__":
    main()
