#!/usr/bin/env python3
"""
Automated Verification, DRAM-Constraint Audit, Attribution Waterfall & Formal
Statistical Hypothesis Testing for E-BLC Rank-Level Parallelism (BLP).

Reads raw .stats, compass_evaluation_metrics.csv, per_core_time_to_limit.csv,
per_benchmark_ipc.csv, per_channel_breakdown.csv, *_N_timeline*.csv, and
*_pim_jobs*.csv directly under ramulator/results/eblc/eblc_blp/ and
baseline directories, generating:
  - results/eblc/eblc_blp/blp_verification_report.md
  - results/eblc/eblc_blp/blp_hypothesis_tests.csv
"""

import csv
import glob
import json
import math
import os
import random
import statistics
import subprocess
import sys

try:
    from scipy import stats as scipy_stats
    HAS_SCIPY = True
except ImportError:
    scipy_stats = None
    HAS_SCIPY = False


def parse_stats(path):
    out = {}
    cur_vec = None
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith('#'):
                continue
            parts = s.split('#')[0].split()
            if len(parts) < 2:
                continue
            k, v_str = parts[0], parts[1]
            try:
                v = float(v_str) if ('.' in v_str or 'e' in v_str.lower()) else int(v_str)
            except ValueError:
                v = v_str
            if k.startswith('[') and cur_vec is not None:
                out.setdefault(f"{cur_vec}_vec", []).append(v)
            else:
                out[k] = v
                cur_vec = k
    return out


def read_summary_csv(path):
    with open(path, 'r', encoding='utf-8') as f:
        return {r['Key']: r for r in csv.DictReader(f)}


def read_stats_channels(stats_paths):
    """Aggregate stats across 1 or more mix .stats files (averaging mixes)."""
    if not stats_paths:
        return None
    per_mix = []
    for sp in stats_paths:
        st = parse_stats(sp)
        useless = sum(float(st.get(f'ramulator.useless_activates_{c}_core', 0)) for c in range(4))
        ref_prea = sum(float(st.get(f'ramulator.refresh_prea_count_{c}', 0)) for c in range(4))
        blp_ch = [int(st.get(f'ramulator.eblc_blp_bypasses_{c}', 0)) for c in range(4)]
        pim_blp_ch = [int(st.get(f'ramulator.eblc_pim_blp_bypasses_{c}', 0)) for c in range(4)]
        gr_ch = [int(st.get(f'ramulator.eblc_lent_granted_bursts_{c}', 0)) for c in range(4)]
        co_ch = [int(st.get(f'ramulator.eblc_lent_consumed_bursts_{c}', 0)) for c in range(4)]
        dram_cyc = float(st.get('ramulator.dram_cycles', 0))
        cap_insts = sum(
            float(st.get(f'ramulator.record_insts_core_{c}', st.get(f'ramulator.cpu_instructions_core_{c}', 0)))
            for c in range(16)
        )
        # Note expected limit insts if record_insts not printed per core: check cpu_instructions sum
        cpu_insts = sum(float(st.get(f'ramulator.cpu_instructions_core_{c}', 0)) for c in range(16))
        per_mix.append({
            'useless': useless,
            'ref_prea': ref_prea,
            'blp_ch': blp_ch,
            'pim_blp_ch': pim_blp_ch,
            'gr_ch': gr_ch,
            'co_ch': co_ch,
            'dram_cycles': dram_cyc,
            'cpu_insts': cpu_insts,
            'cap_insts': cap_insts,
            'overflow': int(st.get('ramulator.addr_overflow_requests', -1)),
        })
    n = float(len(per_mix))
    blp_min_ch = min(min(m['blp_ch']) for m in per_mix)
    blp_max_ch = max(max(m['blp_ch']) for m in per_mix)
    return {
        'useless_activates': sum(m['useless'] for m in per_mix) / n,
        'ref_prea': sum(m['ref_prea'] for m in per_mix) / n,
        'blp_min_ch': blp_min_ch,
        'blp_max_ch': blp_max_ch,
        'blp_total': sum(sum(m['blp_ch']) for m in per_mix) / n,
        'pim_blp_total': sum(sum(m['pim_blp_ch']) for m in per_mix) / n,
        'gr_total': sum(sum(m['gr_ch']) for m in per_mix) / n,
        'co_total': sum(sum(m['co_ch']) for m in per_mix) / n,
        'all_channels_gt0': all(min(m['blp_ch']) > 0 for m in per_mix),
        'dram_cycles': sum(m['dram_cycles'] for m in per_mix) / n,
        'cap_insts': sum(m['cap_insts'] for m in per_mix) / n,
        'overflow': max(m['overflow'] for m in per_mix),
    }


def resolve_csv(dir_path, filename):
    sub = os.path.join(dir_path, "_csvs", filename)
    return sub if os.path.exists(sub) else os.path.join(dir_path, filename)


def read_timeline_stats(dir_path, prefix='eblc'):
    files = []
    for sub in ("_csvs", ""):
        base = os.path.join(dir_path, sub) if sub else dir_path
        if os.path.exists(os.path.join(base, f"{prefix}_N_timeline_mix0_ch0.csv")):
            files = sorted(glob.glob(os.path.join(base, f"{prefix}_N_timeline_mix*_ch*.csv")))
            break
        cand = sorted(glob.glob(os.path.join(base, f"{prefix}_N_timeline_ch*.csv")))
        if cand:
            files = cand
            break
    if not files:
        return None
    base_ns = []
    utils = []
    for fp in files:
        with open(fp, 'r', encoding='utf-8') as f:
            for r in csv.DictReader(f):
                base_ns.append(int(r['base_N']))
                utils.append(float(r['host_util']))
    if not base_ns:
        return None
    gt1 = sum(1 for u in utils if u > 1.000001)
    return {
        'rows': len(base_ns),
        'mean_base_N': statistics.mean(base_ns),
        'mean_util': statistics.mean(utils),
        'gt1_count': gt1,
        'gt1_pct': 100.0 * gt1 / len(utils),
    }


def read_system_pim_jobs(dir_path, key, target_ticks):
    """Reconstruct system-level sched_dur / target for completed jobs (0..J-1)."""
    # Group files by mix tag cleanly
    mix_tags = []
    base_dir_csv = dir_path
    for sub in ("_csvs", ""):
        cand_base = os.path.join(dir_path, sub) if sub else dir_path
        if glob.glob(os.path.join(cand_base, f"{key}_pim_jobs_mix0_ch0.csv")):
            base_dir_csv = cand_base
            m = 0
            while glob.glob(os.path.join(cand_base, f"{key}_pim_jobs_mix{m}_ch0.csv")):
                mix_tags.append(f"_mix{m}")
                m += 1
            break
        elif glob.glob(os.path.join(cand_base, f"{key}_pim_jobs_ch0.csv")):
            base_dir_csv = cand_base
            mix_tags.append("")
            break

    ratios = []
    for mt in mix_tags:
        per_ch = {}
        for ch in range(4):
            fp = os.path.join(base_dir_csv, f"{key}_pim_jobs{mt}_ch{ch}.csv")
            if not os.path.exists(fp):
                continue
            with open(fp, 'r', encoding='utf-8') as f:
                for r in csv.DictReader(f):
                    j = int(r['job'])
                    comp = int(r['completed'])
                    ss = int(r['sched_start'])
                    ec = int(r['end_clk'])
                    per_ch.setdefault(j, []).append((comp, ss, ec))
        for j in sorted(per_ch.keys()):
            entries = per_ch[j]
            if len(entries) < 4:
                continue
            if all(c == 1 for c, _, _ in entries):
                min_ss = min(ss for _, ss, _ in entries)
                max_ec = max(ec for _, _, ec in entries)
                ratios.append((max_ec - min_ss) / float(target_ticks))
            else:
                max_sd = max((ec - ss) for _, ss, ec in entries)
                ratios.append(max_sd / float(target_ticks))
    return ratios


def load_paired_units(dir_path, key, is_spec2026=False):
    """
    Returns ordered dict {unit_id: (ipc, slowdown_pct)} cleanly:
      - SPEC2006: per-core rows from per_core_time_to_limit.csv (n=16)
      - SPEC2026: unique benchmarks from per_benchmark_ipc.csv (n=26)
    """
    if not is_spec2026:
        p = resolve_csv(dir_path, "per_core_time_to_limit.csv")
        out = {}
        with open(p, 'r', encoding='utf-8') as f:
            for r in csv.DictReader(f):
                if r['Key'] == key:
                    cid = f"mix{r['Mix']}_core{int(r['Core']):02d}"
                    out[cid] = (float(r['Core_IPC']), float(r['Core_Slowdown_Pct']))
        return out
    else:
        p = resolve_csv(dir_path, "per_benchmark_ipc.csv")
        out = {}
        with open(p, 'r', encoding='utf-8') as f:
            for r in csv.DictReader(f):
                b = r['Benchmark']
                ipc = float(r[f"{key}_IPC"])
                sd = float(r[f"{key}_Slowdown_Pct"])
                out[b] = (ipc, sd)
        return out


def paired_tests(diffs, n_boot=10000, seed=42):
    """
    Returns statistical summary for paired differences `diffs`:
    mean, sd, cohen_dz, t_p, wilcoxon_p, boot_ci_lo, boot_ci_hi, sign_neg, sign_n.

    Wilcoxon signed-rank policy (aligned across BLP/QoS audits):
    - Drops near-zero ties (`abs(x) <= 1e-12`) explicitly (`nz`) before calling SciPy.
    - Enforces `zero_method='wilcox', alternative='two-sided', method='exact'`
      (exact null distribution across both n=16 SPEC2006 and n=26 SPEC2026 paired units).
    """
    n = len(diffs)
    mean_d = statistics.mean(diffs) if n else 0.0
    sd_d = statistics.stdev(diffs) if n > 1 else 0.0
    dz = (mean_d / sd_d) if sd_d > 0 else 0.0
    if HAS_SCIPY and n >= 2:
        nz = [x for x in diffs if abs(x) > 1e-12]
        if nz:
            _, w_p = scipy_stats.wilcoxon(
                nz, zero_method='wilcox', alternative='two-sided', method='exact'
            )
        else:
            w_p = 1.0
        if sd_d > 0:
            _, t_p = scipy_stats.ttest_1samp(diffs, 0.0)
        else:
            t_p = 1.0 if abs(mean_d) < 1e-12 else 0.0
    else:
        # Pure-Python fallback normal approx
        se = (sd_d / math.sqrt(n)) if (n > 0 and sd_d > 0) else 1e-9
        z = mean_d / se
        t_p = math.erfc(abs(z) / math.sqrt(2.0))
        w_p = t_p

    rng = random.Random(seed)
    boots = []
    if n > 0:
        for _ in range(n_boot):
            samp = [diffs[rng.randrange(n)] for _ in range(n)]
            boots.append(sum(samp) / n)
        boots.sort()
        ci_lo = boots[int(0.025 * n_boot)]
        ci_hi = boots[int(0.975 * n_boot)]
    else:
        ci_lo = ci_hi = 0.0

    improved_cnt = sum(1 for x in diffs if x < -1e-9)
    return {
        'n': n,
        'mean': float(mean_d),
        'sd': float(sd_d),
        'dz': float(dz),
        't_p': float(t_p),
        'wilcoxon_p': float(w_p),
        'ci_lo': float(ci_lo),
        'ci_hi': float(ci_hi),
        'improved_cnt': improved_cnt,
    }


def holm_bonferroni(pvals):
    m = len(pvals)
    indexed = sorted(enumerate(pvals), key=lambda x: x[1])
    adj = [1.0] * m
    prev_max = 0.0
    for rank, (orig_i, p) in enumerate(indexed):
        val = min(1.0, (m - rank) * p)
        val = max(prev_max, val)
        prev_max = val
        adj[orig_i] = val
    return adj


def pick_stats_files(dir_path, key):
    for sub in ('_stats', ''):
        base = os.path.join(dir_path, sub) if sub else dir_path
        mix_files = sorted(glob.glob(os.path.join(base, f"exp_{key}_mix*.stats")))
        if mix_files:
            return mix_files
        single = os.path.join(base, f"exp_{key}.stats")
        if os.path.exists(single):
            return [single]
    return []


def extract_row(dir_path, key):
    csv_map = read_summary_csv(resolve_csv(dir_path, "compass_evaluation_metrics.csv"))
    r = csv_map[key]
    st_agg = read_stats_channels(pick_stats_files(dir_path, key))
    tl = read_timeline_stats(dir_path, prefix=('atblc' if key == 'atblc' else 'eblc')) if key in ('atblc', 'eblc') else None
    return r, st_agg, tl


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    study_dir = os.path.join(base_dir, "results", "seed0", "eblc", "eblc_blp")
    regimes = [
        ("spec2006_2.15", os.path.join(base_dir, "results", "seed0", "spec2006", "target2.15"), False),
        ("spec2006_3.0",  os.path.join(base_dir, "results", "seed0", "spec2006", "target3.0"),  False),
        ("spec2026_2.15", os.path.join(base_dir, "results", "seed0", "spec2026", "target2.15"), True),
        ("spec2026_1.75", os.path.join(base_dir, "results", "seed0", "spec2026", "target1.75"), True),
    ]

    # Verify baseline directories remain unmodified
    repo_root = os.path.dirname(base_dir)
    gd = subprocess.run(
        ["git", "-c", "core.autocrlf=true", "-c", "core.fileMode=false",
         "diff", "--stat", "--", "ramulator/results/seed0/spec2006", "ramulator/results/seed0/spec2026"],
        cwd=repo_root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    baseline_clean = (gd.returncode == 0 and gd.stdout.strip() == "")

    gate_rows = []
    waterfall_lines = []
    causal_lines = []
    hyp_rows = []
    ablation_rows = []
    ablation_md = []

    # Collect p-values across 4 regimes for Holm-Bonferroni per hypothesis
    h_raw = {'H1': [], 'H2': [], 'H3': [], 'H4_blp': [], 'H4_lend': [], 'H5': [], 'H5_L64': []}

    for rname, frozen_dir, is_s26 in regimes:
        s1_dir = os.path.join(study_dir, f"{rname}_blp_only")
        s2_dir = os.path.join(study_dir, f"{rname}_blp_lend32")

        at_ch_r, at_ch_st, at_ch_tl = extract_row(frozen_dir, 'atblc')
        at_rk_r, at_rk_st, at_rk_tl = extract_row(s1_dir, 'atblc')
        blp_r, blp_st, blp_tl = extract_row(s1_dir, 'eblc')
        l32_r, l32_st, l32_tl = extract_row(s2_dir, 'eblc')

        # --- HARD GATES ---
        pim_only_vals = {int(x['PIM_Only_Ticks']) for x in (at_ch_r, at_rk_r, blp_r, l32_r)}
        pim_only_ok = (len(pim_only_vals) == 1 and next(iter(pim_only_vals)) > 0)
        ovf_ok = all(int(x['Addr_Overflow_Reqs']) == 0 for x in (at_ch_r, at_rk_r, blp_r, l32_r))

        # DRAM constraints: useless_activates ratio, refresh cadence (4 ch * 2 ranks = 8 ranks), exec latency, record_insts & CAS equivalence
        usl_ok_blp = blp_st['useless_activates'] <= max(10.0, 2.0 * at_rk_st['useless_activates'])
        usl_ok_l32 = l32_st['useless_activates'] <= max(10.0, 2.0 * at_rk_st['useless_activates'])
        usl_ratio_blp = blp_st['useless_activates'] / max(1.0, at_rk_st['useless_activates'])
        expected_ref_blp = 8.0 * blp_st['dram_cycles'] / 12480.0
        ref_ratio_blp = blp_st['ref_prea'] / max(1.0, expected_ref_blp)
        cap_insts_eq = (
            abs(blp_st['cap_insts'] - at_rk_st['cap_insts']) < 1e-6 and
            abs(l32_st['cap_insts'] - at_rk_st['cap_insts']) < 1e-6
        )
        # Note Host_CAS_Bursts equivalence: sum across channels in per_channel_breakdown.csv
        def sum_cas_lines(dp, k):
            tot_cas = 0
            tot_lines = 0.0
            with open(resolve_csv(dp, "per_channel_breakdown.csv"), 'r') as f:
                for row in csv.DictReader(f):
                    if row['Key'] == k:
                        tot_cas += int(row['Host_CAS_Bursts'])
                        tot_lines += float(row['Host_Lines_64B'])
            return tot_cas, tot_lines

        cas_rk, _ = sum_cas_lines(s1_dir, 'atblc')
        cas_blp, _ = sum_cas_lines(s1_dir, 'eblc')
        cas_l32, _ = sum_cas_lines(s2_dir, 'eblc')
        cas_diff_blp = abs(cas_blp - cas_rk) / max(1.0, float(cas_rk))
        exec_lat_blp = float(blp_r['PIM_Exec_Lat_ns'])
        exec_lat_rk = float(at_rk_r['PIM_Exec_Lat_ns'])
        dram_ok = (usl_ok_blp and usl_ok_l32 and 0.45 <= ref_ratio_blp <= 1.05 and exec_lat_blp <= exec_lat_rk + 1.0 and cap_insts_eq and cas_diff_blp < 0.12)

        # Counters gate
        cons_ratio_l32 = (l32_st['co_total'] / l32_st['gr_total']) if l32_st['gr_total'] > 0 else 1.0
        blp_gt1_cnt = blp_tl['gt1_count'] if blp_tl is not None else 999999
        l32_gt1_cnt = l32_tl['gt1_count'] if l32_tl is not None else 999999
        blp_gt1 = blp_tl['gt1_pct'] if blp_tl is not None else 999.0
        l32_gt1 = l32_tl['gt1_pct'] if l32_tl is not None else 999.0
        counters_ok = (
            blp_st['all_channels_gt0'] and
            l32_st['all_channels_gt0'] and
            (0 <= l32_st['co_total'] <= l32_st['gr_total']) and
            cons_ratio_l32 >= 0.90 and
            blp_gt1_cnt == 0 and
            l32_gt1_cnt == 0
        )

        # QoS gate
        qos_ok = all(
            abs(float(x['Jobs_Meeting_QoS_Pct']) - 100.0) < 1e-6 and float(x['Worst_Job_Over_Target']) <= 1.0
            for x in (at_rk_r, blp_r, l32_r)
        )

        gate_rows.append({
            'Regime': rname,
            'GATE_BASELINE': 'PASS' if baseline_clean else 'FAIL',
            'GATE_SAFETY': 'PASS' if (pim_only_ok and ovf_ok) else 'FAIL',
            'GATE_DRAM': 'PASS' if dram_ok else f"FAIL(usl={usl_ratio_blp:.2f},ref={ref_ratio_blp:.2f},cap={cap_insts_eq},cas={cas_diff_blp:.3f})",
            'GATE_COUNTERS': 'PASS' if counters_ok else f"FAIL(ch4={blp_st['all_channels_gt0']},util={cons_ratio_l32:.3f},blp_gt1={blp_gt1:.2f}%,gt1={l32_gt1:.2f}%)",
            'GATE_QOS': 'PASS' if qos_ok else 'FAIL',
            'BLP_ChMin_Max': f"{blp_st['blp_min_ch']}..{blp_st['blp_max_ch']}",
            'PIM_BLP': int(round(blp_st['pim_blp_total'])),
            'UslRatio': f"{usl_ratio_blp:.3f}",
            'CasDiff': f"{cas_diff_blp*100:.2f}%",
        })

        # --- WATERFALL & CAUSAL ---
        variants = [
            ("AT-BLC (ch)",   at_ch_r, at_ch_st, at_ch_tl, None),
            ("AT-BLC (rank)", at_rk_r, at_rk_st, at_rk_tl, None),
            ("E-BLC (BLP)",   blp_r,   blp_st,   blp_tl,   None),
            ("E-BLC (BLP+L32)", l32_r, l32_st,   l32_tl,   None),
        ]
        s64_dir = os.path.join(study_dir, f"{rname}_blp_lend64")
        if os.path.exists(s64_dir):
            l64_r, l64_st, l64_tl = extract_row(s64_dir, 'eblc')
            variants.append(("E-BLC (BLP+L64)", l64_r, l64_st, l64_tl, None))

        sd_ch = float(at_ch_r['Host_Slowdown_Pct'])
        sd_rk = float(at_rk_r['Host_Slowdown_Pct'])
        sd_blp = float(blp_r['Host_Slowdown_Pct'])
        sd_l32 = float(l32_r['Host_Slowdown_Pct'])
        d_scope = sd_rk - sd_ch
        d_blp = sd_blp - sd_rk
        d_lend = sd_l32 - sd_blp

        waterfall_lines.append(
            f"| `{rname}` | `{at_ch_r['Host_IPC']}` (`{sd_ch:.2f}%`) | `{at_rk_r['Host_IPC']}` (`{sd_rk:.2f}%`) | "
            f"`{blp_r['Host_IPC']}` (`{sd_blp:.2f}%`) | `{l32_r['Host_IPC']}` (`{sd_l32:.2f}%`) | "
            f"`{d_scope:+.2f}` | `{d_blp:+.2f}` | `{d_lend:+.2f}` | `{sd_l32 - sd_ch:+.2f}` |"
        )

        for vname, vr, vst, vtl, _ in variants:
            comb_bw = float(vr['Win_Host_BW_GBps']) + float(vr['Active_PIM_BW_GBps'])
            mbn = f"{vtl['mean_base_N']:.2f}" if vtl else "N/A"
            lent_str = f"{int(round(vst['co_total']))}/{int(round(vst['gr_total']))}" if vst['gr_total'] > 0 else "0/0"
            byp_str = f"{int(round(vst['blp_total']))} ({vst['blp_min_ch']}..{vst['blp_max_ch']})" if vst['blp_total'] > 0 else "0"
            causal_lines.append(
                f"| `{rname}` | {vname} | `{vr['Host_Slowdown_Pct']}%` | `{vr['Harmonic_Speedup']}` | `{vr['Worst_Core_Slowdown_Pct']}%` | "
                f"`{vr['Host_Lat_ns']}` | `{vr['ACTs_Per_Host_Line']}` | `{vr['Wasted_ACTs_Per_Switch']}` | `{vr['PREA_Commands']}` | "
                f"`{vr['PREA_Stall_Cycles']}` | `{int(round(vst['useless_activates']))}` | `{byp_str}` | `{int(round(vst['pim_blp_total']))}` | "
                f"`{lent_str}` | `{comb_bw:.2f}` | `{vr['PerJob_Extra_Cyc']}` | `{mbn}` | `{vr['Steady_Over_Target']}` | `{vr['Worst_Job_Over_Target']}` | `{vr['Jobs_Meeting_QoS_Pct']}%` |"
            )

        # --- HYPOTHESIS TESTS H1..H5 ---
        u_ch = load_paired_units(frozen_dir, 'atblc', is_spec2026=is_s26)
        u_rk = load_paired_units(s1_dir, 'atblc', is_spec2026=is_s26)
        u_blp = load_paired_units(s1_dir, 'eblc', is_spec2026=is_s26)
        u_l32 = load_paired_units(s2_dir, 'eblc', is_spec2026=is_s26)

        keys_u = sorted(u_rk.keys())
        # H1: BLP_only - ATBLC_rank (Slowdown pp diff; negative = improved slowdown!)
        d_h1_sd = [u_blp[k][1] - u_rk[k][1] for k in keys_u]
        d_h1_ipc = [(u_blp[k][0] / u_rk[k][0] - 1.0) * 100.0 for k in keys_u]
        st_h1 = paired_tests(d_h1_sd)
        st_h1_ipc = paired_tests(d_h1_ipc)
        h_raw['H1'].append((rname, st_h1, st_h1_ipc))

        # Control ablation: AT-BLC (rank + protect_actq_banks) when present
        pa_dir = os.path.join(study_dir, f"{rname}_atblc_protect_actq")
        if os.path.exists(pa_dir):
            pa_r, pa_st, _ = extract_row(pa_dir, 'atblc')
            u_pa = load_paired_units(pa_dir, 'atblc', is_spec2026=is_s26)
            keys_eq = (set(u_pa.keys()) == set(keys_u))
            usl_zero = (int(round(pa_st['useless_activates'])) == 0)
            blp_zero = (int(pa_r['EBLC_BLP_Bypasses']) == 0)
            qos_full = (abs(float(pa_r['Jobs_Meeting_QoS_Pct']) - 100.0) < 1e-6)
            pa_gate_ok = (keys_eq and usl_zero and blp_zero and qos_full)
            pa_gate_str = 'PASS' if pa_gate_ok else f"FAIL(keys={keys_eq},usl0={usl_zero},blp0={blp_zero},qos100={qos_full})"
            d_pa_sd = [u_blp[k][1] - u_pa[k][1] for k in keys_u]
            d_pa_ipc = [(u_blp[k][0] / u_pa[k][0] - 1.0) * 100.0 for k in keys_u]
            st_pa = paired_tests(d_pa_sd)
            st_pa_ipc = paired_tests(d_pa_ipc)
            sd_pa = float(pa_r['Host_Slowdown_Pct'])
            d_prot = sd_pa - sd_rk
            d_pure_blp = sd_blp - sd_pa
            for vlabel, vr, vst in [
                ("AT-BLC (ch)", at_ch_r, at_ch_st),
                ("AT-BLC (rank)", at_rk_r, at_rk_st),
                ("AT-BLC (rank+protect_actq)", pa_r, pa_st),
                ("E-BLC (BLP only)", blp_r, blp_st),
            ]:
                ablation_rows.append({
                    'Regime': rname,
                    'Variant': vlabel,
                    'Host_IPC': vr['Host_IPC'],
                    'Host_Slowdown_Pct': vr['Host_Slowdown_Pct'],
                    'Worst_Core_Slowdown_Pct': vr['Worst_Core_Slowdown_Pct'],
                    'ACT_Commands': vr['ACT_Commands'],
                    'Useless_ACTs': int(round(vst['useless_activates'])),
                    'Mode_PREAs': vr['PREA_Commands'],
                    'EBLC_BLP_Bypasses': vr['EBLC_BLP_Bypasses'],
                    'Worst_Job_Over_Target': vr['Worst_Job_Over_Target'],
                    'Jobs_Meeting_QoS_Pct': vr['Jobs_Meeting_QoS_Pct'],
                    'Control_Ablation_Gate': pa_gate_str if vlabel == "AT-BLC (rank+protect_actq)" else "",
                    'Delta_ProtectACTQ_pp': f"{d_prot:+.2f}" if vlabel == "AT-BLC (rank+protect_actq)" else "",
                    'Agg_Delta_PureBLP_Over_Protect_pp': f"{d_pure_blp:+.2f}" if vlabel == "E-BLC (BLP only)" else "",
                    'Paired_Mean_Delta_SD_pp': f"{st_pa['mean']:+.3f}" if vlabel == "E-BLC (BLP only)" else "",
                    'PureBLP_vs_Protect_Wilcoxon_p': f"{st_pa['wilcoxon_p']:.6g}" if vlabel == "E-BLC (BLP only)" else "",
                    'PureBLP_vs_Protect_Holm_p': "",
                    'PureBLP_vs_Protect_IPC_Pct': f"{st_pa_ipc['mean']:+.2f}%" if vlabel == "E-BLC (BLP only)" else "",
                })
            ablation_md.append((
                st_pa['wilcoxon_p'], pa_gate_str, rname, at_ch_r, at_ch_st, at_rk_r, at_rk_st,
                pa_r, pa_st, blp_r, blp_st, sd_ch, sd_rk, sd_pa, sd_blp,
                d_prot, d_pure_blp, st_pa, st_pa_ipc
            ))

        # H2: BLP_only - ATBLC_ch (Total rank+BLP gain)
        d_h2_sd = [u_blp[k][1] - u_ch[k][1] for k in keys_u]
        d_h2_ipc = [(u_blp[k][0] / u_ch[k][0] - 1.0) * 100.0 for k in keys_u]
        st_h2 = paired_tests(d_h2_sd)
        st_h2_ipc = paired_tests(d_h2_ipc)
        tot_sd_chg = sd_blp - sd_ch
        scope_share = (100.0 * d_scope / tot_sd_chg) if abs(tot_sd_chg) > 1e-6 else 0.0
        blp_share = (100.0 * d_blp / tot_sd_chg) if abs(tot_sd_chg) > 1e-6 else 0.0
        h_raw['H2'].append((rname, st_h2, st_h2_ipc, scope_share, blp_share))

        # H3: Tail & fairness safety (BLP_only vs ATBLC_rank & ATBLC_ch)
        max_reg_vs_rk = max(d_h1_sd)
        max_reg_vs_ch = max(d_h2_sd)
        h_raw['H3'].append((rname, st_h1['improved_cnt'], st_h2['improved_cnt'], len(keys_u),
                            float(at_ch_r['Harmonic_Speedup']), float(at_rk_r['Harmonic_Speedup']), float(blp_r['Harmonic_Speedup']),
                            float(at_ch_r['Worst_Core_Slowdown_Pct']), float(at_rk_r['Worst_Core_Slowdown_Pct']), float(blp_r['Worst_Core_Slowdown_Pct']),
                            max_reg_vs_rk, max_reg_vs_ch, st_h1['wilcoxon_p']))

        # H4: PIM QoS non-inferiority (`sched_dur / T` vs ATBLC_rank)
        tgt_ticks = int(blp_r['PIM_Target_Ticks'])
        j_rk = read_system_pim_jobs(s1_dir, 'atblc', tgt_ticks)
        j_blp = read_system_pim_jobs(s1_dir, 'eblc', tgt_ticks)
        j_l32 = read_system_pim_jobs(s2_dir, 'eblc', tgt_ticks)
        n_j_blp = min(len(j_rk), len(j_blp))
        n_j_l32 = min(len(j_rk), len(j_l32))
        dj_blp = [j_blp[i] - j_rk[i] for i in range(n_j_blp)]
        dj_l32 = [j_l32[i] - j_rk[i] for i in range(n_j_l32)]
        st_j_blp = paired_tests(dj_blp)
        st_j_l32 = paired_tests(dj_l32)
        h_raw['H4_blp'].append((rname, st_j_blp, max(j_rk) if j_rk else 0.0, max(j_blp) if j_blp else 0.0))
        h_raw['H4_lend'].append((rname, st_j_l32, max(j_rk) if j_rk else 0.0, max(j_l32) if j_l32 else 0.0))

        # H5: BLP+Lend32 vs BLP_only
        d_h5_sd = [u_l32[k][1] - u_blp[k][1] for k in keys_u]
        st_h5 = paired_tests(d_h5_sd)
        h_raw['H5'].append((rname, st_h5, float(l32_r['Worst_Core_Slowdown_Pct']) - float(blp_r['Worst_Core_Slowdown_Pct']),
                            int(l32_r['PREA_Commands']) - int(blp_r['PREA_Commands']),
                            (l32_tl['mean_base_N'] - blp_tl['mean_base_N']) if (l32_tl and blp_tl) else 0.0))

        # H5 sensitivity: BLP+Lend64 vs BLP_only (when _blp_lend64 exists)
        s64_dir_hyp = os.path.join(study_dir, f"{rname}_blp_lend64")
        if os.path.exists(s64_dir_hyp):
            l64_h_r, _, l64_h_tl = extract_row(s64_dir_hyp, 'eblc')
            u_l64 = load_paired_units(s64_dir_hyp, 'eblc', is_spec2026=is_s26)
            d_h5_64_sd = [u_l64[k][1] - u_blp[k][1] for k in keys_u]
            d_h5_64_ipc = [(u_l64[k][0] / u_blp[k][0] - 1.0) * 100.0 for k in keys_u]
            st_h5_64 = paired_tests(d_h5_64_sd)
            st_h5_64_ipc = paired_tests(d_h5_64_ipc)
            h_raw['H5_L64'].append((
                rname, st_h5_64, st_h5_64_ipc,
                float(l64_h_r['Host_IPC']), float(l64_h_r['Worst_Core_Slowdown_Pct']),
                float(l64_h_r['Worst_Core_Slowdown_Pct']) - float(blp_r['Worst_Core_Slowdown_Pct']),
                int(l64_h_r['PREA_Commands']) - int(blp_r['PREA_Commands']),
                (l64_h_tl['mean_base_N'] - blp_tl['mean_base_N']) if (l64_h_tl and blp_tl) else 0.0,
            ))

    # Apply Holm-Bonferroni per hypothesis family (pool H5 L32 + L64 into m=6 lending family)
    n_reg = len(regimes)
    h1_adj = holm_bonferroni([x[1]['wilcoxon_p'] for x in h_raw['H1']])
    h2_adj = holm_bonferroni([x[1]['wilcoxon_p'] for x in h_raw['H2']])
    h4a_adj = holm_bonferroni([x[1]['wilcoxon_p'] for x in h_raw['H4_blp']])
    h4b_adj = holm_bonferroni([x[1]['wilcoxon_p'] for x in h_raw['H4_lend']])
    h5_pooled_adj = holm_bonferroni(
        [x[1]['wilcoxon_p'] for x in h_raw['H5']] +
        [x[1]['wilcoxon_p'] for x in h_raw['H5_L64']]
    )
    h5_adj = h5_pooled_adj[:n_reg]
    h5_l64_adj = h5_pooled_adj[n_reg:]
    h5_l64_unpooled = holm_bonferroni([x[1]['wilcoxon_p'] for x in h_raw['H5_L64']])

    for i, rname in enumerate([r[0] for r in regimes]):
        _, st1, st1_ipc = h_raw['H1'][i]
        hyp_rows.append({
            'Hypothesis': 'H1_Pure_BLP (BLP_only - ATBLC_rank)', 'Regime': rname,
            'N': st1['n'], 'Mean_Delta_SD_pp': f"{st1['mean']:+.3f}",
            'Boot_95CI_lo': f"{st1['ci_lo']:+.3f}", 'Boot_95CI_hi': f"{st1['ci_hi']:+.3f}",
            'Cohen_dz': f"{st1['dz']:+.3f}", 't_p': f"{st1['t_p']:.6g}",
            'Wilcoxon_p': f"{st1['wilcoxon_p']:.6g}", 'Holm_p': f"{h1_adj[i]:.6g}",
            'Note': f"IPC_chg={st1_ipc['mean']:+.2f}%, improved={st1['improved_cnt']}/{st1['n']}"
        })
        _, st2, st2_ipc, sc_sh, bl_sh = h_raw['H2'][i]
        hyp_rows.append({
            'Hypothesis': 'H2_Rank+BLP (BLP_only - ATBLC_ch)', 'Regime': rname,
            'N': st2['n'], 'Mean_Delta_SD_pp': f"{st2['mean']:+.3f}",
            'Boot_95CI_lo': f"{st2['ci_lo']:+.3f}", 'Boot_95CI_hi': f"{st2['ci_hi']:+.3f}",
            'Cohen_dz': f"{st2['dz']:+.3f}", 't_p': f"{st2['t_p']:.6g}",
            'Wilcoxon_p': f"{st2['wilcoxon_p']:.6g}", 'Holm_p': f"{h2_adj[i]:.6g}",
            'Note': f"IPC_chg={st2_ipc['mean']:+.2f}%, attr(Scope={sc_sh:.1f}%, BLP={bl_sh:.1f}%)"
        })
        _, imp_rk, imp_ch, nu, hrm_c, hrm_r, hrm_b, wst_c, wst_r, wst_b, mreg_r, mreg_c, wp3 = h_raw['H3'][i]
        hyp_rows.append({
            'Hypothesis': 'H3_Fairness_Tail (BLP_only)', 'Regime': rname,
            'N': nu, 'Mean_Delta_SD_pp': f"{(wst_b - wst_r):+.2f} (WstCore vs rank)",
            'Boot_95CI_lo': "N/A", 'Boot_95CI_hi': "N/A",
            'Cohen_dz': "N/A", 't_p': "N/A", 'Wilcoxon_p': "N/A", 'Holm_p': "N/A",
            'Note': f"Hrm:{hrm_r:.4f}->{hrm_b:.4f}, MaxReg:{mreg_r:+.2f}pp, imp_vs_rank={imp_rk}/{nu}, imp_vs_ch={imp_ch}/{nu}, Wst:{wst_c:.2f}%->{wst_r:.2f}%->{wst_b:.2f}% (H1 W_p={wp3:.6g})"
        })
        _, stj_b, wr_rk, wr_b = h_raw['H4_blp'][i]
        hyp_rows.append({
            'Hypothesis': 'H4a_PIM_QoS (BLP_only vs ATBLC_rank)', 'Regime': rname,
            'N': stj_b['n'], 'Mean_Delta_SD_pp': f"{stj_b['mean']:+.4f}T",
            'Boot_95CI_lo': f"{stj_b['ci_lo']:+.4f}T", 'Boot_95CI_hi': f"{stj_b['ci_hi']:+.4f}T",
            'Cohen_dz': f"{stj_b['dz']:+.3f}", 't_p': f"{stj_b['t_p']:.6g}",
            'Wilcoxon_p': f"{stj_b['wilcoxon_p']:.6g}", 'Holm_p': f"{h4a_adj[i]:.6g}",
            'Note': f"Wrst/Tgt:{wr_rk:.4f}->{wr_b:.4f}, NI(+0.02T)={'PASS' if stj_b['ci_hi']<=0.02 else 'CHECK'}"
        })
        _, stj_l, _, wr_l = h_raw['H4_lend'][i]
        hyp_rows.append({
            'Hypothesis': 'H4b_PIM_QoS (BLP+L32 vs ATBLC_rank)', 'Regime': rname,
            'N': stj_l['n'], 'Mean_Delta_SD_pp': f"{stj_l['mean']:+.4f}T",
            'Boot_95CI_lo': f"{stj_l['ci_lo']:+.4f}T", 'Boot_95CI_hi': f"{stj_l['ci_hi']:+.4f}T",
            'Cohen_dz': f"{stj_l['dz']:+.3f}", 't_p': f"{stj_l['t_p']:.6g}",
            'Wilcoxon_p': f"{stj_l['wilcoxon_p']:.6g}", 'Holm_p': f"{h4b_adj[i]:.6g}",
            'Note': f"Wrst/Tgt:{wr_rk:.4f}->{wr_l:.4f}, NI(+0.02T)={'PASS' if stj_l['ci_hi']<=0.02 else 'CHECK'}"
        })
        _, st5, dwst5, dpra5, dbn5 = h_raw['H5'][i]
        hyp_rows.append({
            'Hypothesis': 'H5_Lending_Synergy (BLP+L32 - BLP_only)', 'Regime': rname,
            'N': st5['n'], 'Mean_Delta_SD_pp': f"{st5['mean']:+.3f}",
            'Boot_95CI_lo': f"{st5['ci_lo']:+.3f}", 'Boot_95CI_hi': f"{st5['ci_hi']:+.3f}",
            'Cohen_dz': f"{st5['dz']:+.3f}", 't_p': f"{st5['t_p']:.6g}",
            'Wilcoxon_p': f"{st5['wilcoxon_p']:.6g}", 'Holm_p': f"{h5_adj[i]:.6g}",
            'Note': f"dWstCore={dwst5:+.2f}pp, dPREA={dpra5:+d}, dBaseN={dbn5:+.2f}"
        })

    for j, (rname64, st64, st64_ipc, ipc64, wst64, dwst64, dpra64, dbn64) in enumerate(h_raw['H5_L64']):
        hyp_rows.append({
            'Hypothesis': 'H5_Lending_Synergy (BLP+L64 - BLP_only)', 'Regime': rname64,
            'N': st64['n'], 'Mean_Delta_SD_pp': f"{st64['mean']:+.3f}",
            'Boot_95CI_lo': f"{st64['ci_lo']:+.3f}", 'Boot_95CI_hi': f"{st64['ci_hi']:+.3f}",
            'Cohen_dz': f"{st64['dz']:+.3f}", 't_p': f"{st64['t_p']:.6g}",
            'Wilcoxon_p': f"{st64['wilcoxon_p']:.6g}", 'Holm_p': f"{h5_l64_adj[j]:.6g}",
            'Note': f"Host_IPC={ipc64:.4f} ({st64_ipc['mean']:+.2f}%), WstCore={wst64:.2f}% ({dwst64:+.2f}pp), dPREA={dpra64:+d}, dBaseN={dbn64:+.2f}, m2_Holm={h5_l64_unpooled[j]:.4g}"
        })

    # Write CSV
    hyp_csv_path = os.path.join(study_dir, "blp_hypothesis_tests.csv")
    with open(hyp_csv_path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=[
            'Hypothesis', 'Regime', 'N', 'Mean_Delta_SD_pp', 'Boot_95CI_lo', 'Boot_95CI_hi',
            'Cohen_dz', 't_p', 'Wilcoxon_p', 'Holm_p', 'Note'
        ])
        w.writeheader()
        w.writerows(hyp_rows)

    # Write Markdown Report
    md = []
    md.append("# `E-BLC` Rank-Level Parallelism (`eblc_blp`) Verification Report\n")
    md.append(f"- Scipy available: `{HAS_SCIPY}` | Bootstrap seed: `42` (`10,000` resamples)\n")
    md.append("## Automated Validation Gates\n")
    md.append("| Regime | `GATE_BASELINE` | `GATE_SAFETY` | `GATE_DRAM` | `GATE_COUNTERS` | `GATE_QOS` | `BLP Ch Min..Max` | `PIM_BLP` | `UselessACT Ratio` | `CAS Diff` |")
    md.append("|---|---|---|---|---|---|---|---|---|---|")
    for g in gate_rows:
        md.append(f"| `{g['Regime']}` | **{g['GATE_BASELINE']}** | **{g['GATE_SAFETY']}** | **{g['GATE_DRAM']}** | **{g['GATE_COUNTERS']}** | **{g['GATE_QOS']}** | `{g['BLP_ChMin_Max']}` | `{g['PIM_BLP']}` | `{g['UslRatio']}` | `{g['CasDiff']}` |")

    md.append("\n## Attribution Waterfall (`Slowdown_Pct`)\n")
    md.append("> **Architectural Scope Note:** ComPASS §5.1 models channel-wide `PIM-ACT` (`pim_scope = channel`). Independent per-rank mode tracking (`pim_scope = rank`, separate `CS0`/`CS1` `PREA` domains) is an explicit architectural assumption evaluated via the `Delta_Scope` (`AT-BLC (rank) - AT-BLC (ch)`) vs. `Delta_BLP` (`E-BLC (BLP) - AT-BLC (rank)`) decomposition below.\n")
    md.append("| Regime | `AT-BLC (ch)` | `AT-BLC (rank)` | `E-BLC (BLP only)` | `E-BLC (BLP+Lend32)` | `Delta_Scope (pp)` | `Delta_BLP (pp)` | `Delta_Lend (pp)` | `Total Delta (pp)` |")
    md.append("|---|---|---|---|---|---|---|---|---|")
    md.extend(waterfall_lines)

    md.append("\n## Causal Mechanism & DRAM Metrics Table\n")
    md.append("| Regime | Variant | `Slowdown` | `HrmSpd` | `WstCore` | `HostLat(ns)` | `ACT/HLine` | `WstACT/Sw` | `ModePRA` | `StallCyc` | `UselessACT` | `HostBLP (chMin..Max)` | `PIM_BLP` | `Lent(C/G)` | `WinHBW+PIMBW` | `PerJobXtra` | `MeanBaseN` | `Stdy/Tgt` | `Wrst/Tgt` | `QoS%` |")
    md.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    md.extend(causal_lines)

    md.append("\n## Formal Statistical Hypothesis Tests (`H1–H5`)\n")
    md.append("| Hypothesis | Regime | `n` | Mean Delta | `95% Boot CI` | Cohen `d_z` | Paired-`t p` | Wilcoxon `p` | Holm `p_adj` | Details |")
    md.append("|---|---|---|---|---|---|---|---|---|---|")
    for h in hyp_rows:
        md.append(f"| `{h['Hypothesis']}` | `{h['Regime']}` | {h['N']} | `{h['Mean_Delta_SD_pp']}` | `[{h['Boot_95CI_lo']}, {h['Boot_95CI_hi']}]` | `{h['Cohen_dz']}` | `{h['t_p']}` | `{h['Wilcoxon_p']}` | `{h['Holm_p']}` | {h['Note']} |")

    if ablation_rows:
        abl_holm = holm_bonferroni([item[0] for item in ablation_md])
        e_idx = 0
        for row in ablation_rows:
            if row['Variant'] == "E-BLC (BLP only)":
                row['PureBLP_vs_Protect_Holm_p'] = f"{abl_holm[e_idx]:.6g}"
                e_idx += 1
        abl_csv_path = os.path.join(study_dir, "protect_actq_ablation.csv")
        with open(abl_csv_path, 'w', newline='', encoding='utf-8') as f:
            aw = csv.DictWriter(f, fieldnames=list(ablation_rows[0].keys()))
            aw.writeheader()
            aw.writerows(ablation_rows)

        md.append("\n## Control Ablation: `protect_actq_banks` Alone vs. Cross-Rank BLP Bypasses\n")
        md.append("Isolates `protect_actq_banks` (bank-level `actq` conflict avoidance during normal host scheduling, `0` BLP bypasses) on `AT-BLC (rank)` so `Delta_PureBLP` (`E-BLC (BLP only) - AT-BLC (rank+protect_actq)`) measures the pure effect of cross-rank BLP bypasses without `Useless_ACT` confounding.\n")
        md.append("| Regime | `Gate` | `AT-BLC (ch)` (`IPC, SD, ACT, Usl`) | `AT-BLC (rank)` (`IPC, SD, ACT, Usl`) | `AT-BLC (rank+protect_actq)` (`IPC, SD, ACT, Usl`) | `E-BLC (BLP only)` (`IPC, SD, ACT, Usl`) | `Delta_Protect (pp)` | `agg ΔSD; paired (mean ΔSD, IPC%, W_p, Holm)` |")
        md.append("|---|---|---|---|---|---|---|---|")
        for idx_a, (_, pa_g, rname, at_ch_r, at_ch_st, at_rk_r, at_rk_st, pa_r, pa_st, blp_r, blp_st, sd_ch, sd_rk, sd_pa, sd_blp, d_prot, d_pure_blp, st_pa, st_pa_ipc) in enumerate(ablation_md):
            md.append(
                f"| `{rname}` | **{pa_g}** | `{at_ch_r['Host_IPC']}` (`{sd_ch:.2f}%`, `{at_ch_r['ACT_Commands']}`, `{int(round(at_ch_st['useless_activates']))}`) | "
                f"`{at_rk_r['Host_IPC']}` (`{sd_rk:.2f}%`, `{at_rk_r['ACT_Commands']}`, `{int(round(at_rk_st['useless_activates']))}`) | "
                f"`{pa_r['Host_IPC']}` (`{sd_pa:.2f}%`, `{pa_r['ACT_Commands']}`, `{int(round(pa_st['useless_activates']))}`) | "
                f"`{blp_r['Host_IPC']}` (`{sd_blp:.2f}%`, `{blp_r['ACT_Commands']}`, `{int(round(blp_st['useless_activates']))}`) | "
                f"`{d_prot:+.2f}` | `{d_pure_blp:+.2f}` pp (`{st_pa['mean']:+.3f}` pp, `{st_pa_ipc['mean']:+.2f}%`, `W_p={st_pa['wilcoxon_p']:.3g}`, `Holm={abl_holm[idx_a]:.3g}`, `{st_pa['improved_cnt']}/{st_pa['n']}`) |"
            )

    # Extended all-multiplier coverage (1.25x-3.00x, SPEC2006 & SPEC2026)
    all_regimes = [
        ("spec2006_1.25", os.path.join(base_dir, "results", "seed0", "spec2006", "target1.25"), False, "jedec_blp_and_coupled_lending_ablation/s06_1.25"),
        ("spec2006_1.5",  os.path.join(base_dir, "results", "seed0", "spec2006", "target1.5"),  False, "jedec_blp_and_coupled_lending_ablation/s06_1.5"),
        ("spec2006_1.75", os.path.join(base_dir, "results", "seed0", "spec2006", "target1.75"), False, "jedec_blp_and_coupled_lending_ablation/s06_1.75"),
        ("spec2006_2.15", os.path.join(base_dir, "results", "seed0", "spec2006", "target2.15"), False, "rank_anchor"),
        ("spec2006_3.0",  os.path.join(base_dir, "results", "seed0", "spec2006", "target3.0"),  False, "rank_anchor"),
        ("spec2026_1.25", os.path.join(base_dir, "results", "seed0", "spec2026", "target1.25"), True,  "jedec_blp_and_coupled_lending_ablation/s26_1.25"),
        ("spec2026_1.5",  os.path.join(base_dir, "results", "seed0", "spec2026", "target1.5"),  True,  "jedec_blp_and_coupled_lending_ablation/s26_1.5"),
        ("spec2026_1.75", os.path.join(base_dir, "results", "seed0", "spec2026", "target1.75"), True,  "rank_anchor"),
        ("spec2026_2.15", os.path.join(base_dir, "results", "seed0", "spec2026", "target2.15"), True,  "rank_anchor"),
        ("spec2026_3.0",  os.path.join(base_dir, "results", "seed0", "spec2026", "target3.0"),  True,  "eblc_blp/spec2026_3.0_blp_only (6M)"),
    ]
    all_mult_rows = []
    md.append("\n## Extended All-Multiplier BLP Summary (`1.25x–3.00x`, `SPEC2006` & `SPEC2026`)\n")
    md.append("Covers all 5 multipliers across both suites (`blp_only`, `blp_lend32`, `blp_lend64`): all `20` `BLP+L32` and `BLP+L64` configurations use decoupled `base_N` (`--eblc-decouple-base-n on`; `6` reused identically from `decoupled_and_tight_qos/decoupled_lending/` and `14` freshly run on `HEAD`). The `4` primary regimes include dedicated `AT-BLC (rank)` and `protect_actq` anchors, while `BLP`-only in the `5` remaining `2M` multipliers (`jedec_blp_and_coupled_lending_ablation/*`, plus `6M` `eblc_blp/spec2026_3.0_blp_only`) and all extended rows compare against frozen `AT-BLC (ch)`. Unthrottled `eblc_blp` without `eblc_qos` misses tight `1.25x`/`1.50x` deadlines as expected.\n")
    md.append("| Regime | Source | Variant | `AT-BLC(ch) IPC (SD, QoS%)` | `Variant IPC (SD)` | `Delta vs AT(ch) (pp, IPC%, W_p)` | `QoS% (Wrst/Tgt)` | `ModePRA` | `UselessACT` | `HostBLP / PIM_BLP` | `Lent(C/G)` | `Checks` |")
    md.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for rname, frozen_dir, is_s26, src_tag in all_regimes:
        at_ch_r, at_ch_st, _ = extract_row(frozen_dir, 'atblc')
        u_ch = load_paired_units(frozen_dir, 'atblc', is_spec2026=is_s26)
        for vdir, vlabel in [("blp_only", "E-BLC (BLP)"), ("blp_lend32", "E-BLC (BLP+L32)"), ("blp_lend64", "E-BLC (BLP+L64)")]:
            vpath = os.path.join(study_dir, f"{rname}_{vdir}")
            if not os.path.exists(vpath):
                continue
            row_src = src_tag
            if vdir != "blp_only":
                prov_path = os.path.join(vpath, "baseline_provenance.json")
                if os.path.exists(prov_path):
                    with open(prov_path, 'r', encoding='utf-8') as pf:
                        prov_obj = json.load(pf)
                    row_src = "decoupled (reused)" if "reused_from" in prov_obj else f"decoupled ({prov_obj.get('git_commit', 'fresh')})"
                else:
                    row_src = "decoupled"
            vr, vst, vtl = extract_row(vpath, 'eblc')
            u_v = load_paired_units(vpath, 'eblc', is_spec2026=is_s26)
            keys_m = sorted(set(u_ch.keys()) & set(u_v.keys()))
            st_m_sd = paired_tests([u_v[k][1] - u_ch[k][1] for k in keys_m])
            st_m_ipc = paired_tests([(u_v[k][0] / u_ch[k][0] - 1.0) * 100.0 for k in keys_m])
            agg_dsd = float(vr['Host_Slowdown_Pct']) - float(at_ch_r['Host_Slowdown_Pct'])
            gt1_cnt = vtl['gt1_count'] if vtl is not None else -1
            chk_ok = (
                int(vr['PIM_Only_Ticks']) == int(at_ch_r['PIM_Only_Ticks']) and
                int(vr['Addr_Overflow_Reqs']) == 0 and
                int(round(vst['useless_activates'])) == 0 and
                vst['all_channels_gt0'] and
                (0 <= vst['co_total'] <= vst['gr_total']) and
                gt1_cnt == 0
            )
            chk_str = "PASS" if chk_ok else f"CHECK(usl={int(round(vst['useless_activates']))},gt1={gt1_cnt})"
            md.append(
                f"| `{rname}` | `{row_src}` | `{vlabel}` | `{at_ch_r['Host_IPC']}` (`{float(at_ch_r['Host_Slowdown_Pct']):.2f}%`, `{float(at_ch_r['Jobs_Meeting_QoS_Pct']):.1f}%`) | "
                f"`{vr['Host_IPC']}` (`{float(vr['Host_Slowdown_Pct']):.2f}%`) | "
                f"`{agg_dsd:+.2f}` pp (`{st_m_ipc['mean']:+.2f}%`, `W_p={st_m_sd['wilcoxon_p']:.3g}`) | "
                f"`{float(vr['Jobs_Meeting_QoS_Pct']):.2f}%` (`{float(vr['Worst_Job_Over_Target']):.3f}x`) | "
                f"`{vr['PREA_Commands']}` | `{int(round(vst['useless_activates']))}` | "
                f"`{int(round(vst['blp_total']))} / {int(round(vst['pim_blp_total']))}` | "
                f"`{int(round(vst['co_total']))}/{int(round(vst['gr_total']))}` | **{chk_str}** |"
            )
            all_mult_rows.append({
                'Regime': rname,
                'Source': row_src,
                'Variant': vlabel,
                'ATBLC_ch_IPC': at_ch_r['Host_IPC'],
                'ATBLC_ch_SD_Pct': at_ch_r['Host_Slowdown_Pct'],
                'ATBLC_ch_QoS_Pct': at_ch_r['Jobs_Meeting_QoS_Pct'],
                'Host_IPC': vr['Host_IPC'],
                'Host_SD_Pct': vr['Host_Slowdown_Pct'],
                'Agg_Delta_SD_pp_vs_ATch': f"{agg_dsd:+.2f}",
                'Paired_Mean_Delta_SD_pp': f"{st_m_sd['mean']:+.3f}",
                'Paired_IPC_Pct': f"{st_m_ipc['mean']:+.2f}",
                'Wilcoxon_p_vs_ATch': f"{st_m_sd['wilcoxon_p']:.6g}",
                'Improved_Cores_or_Mixes': f"{st_m_sd['improved_cnt']}/{st_m_sd['n']}",
                'QoS_Pct': vr['Jobs_Meeting_QoS_Pct'],
                'Ch_QoS_Pct': vr['Ch_Jobs_Meeting_QoS_Pct'],
                'Worst_Over_Target': vr['Worst_Job_Over_Target'],
                'Mode_PREAs': vr['PREA_Commands'],
                'Useless_ACTs': int(round(vst['useless_activates'])),
                'Host_BLP_Bypasses': int(round(vst['blp_total'])),
                'PIM_BLP_Bypasses': int(round(vst['pim_blp_total'])),
                'Lent_Consumed': int(round(vst['co_total'])),
                'Lent_Granted': int(round(vst['gr_total'])),
                'MaxUtil_gt1_Count': gt1_cnt,
                'Addr_Overflow': vr['Addr_Overflow_Reqs'],
                'Checks': chk_str,
            })

    if all_mult_rows:
        all_mult_csv = os.path.join(study_dir, "all_multipliers_blp_summary.csv")
        with open(all_mult_csv, 'w', newline='', encoding='utf-8') as f:
            mw = csv.DictWriter(f, fieldnames=list(all_mult_rows[0].keys()))
            mw.writeheader()
            mw.writerows(all_mult_rows)

    md.append("\n## Statistical & Parity Methodology Notes\n")
    md.append("- **Wilcoxon Signed-Rank Configuration:** Paired tests explicitly drop near-zero ties (`nz = [x for x in diffs if abs(x) > 1e-12]`) and enforce `scipy.stats.wilcoxon(nz, zero_method='wilcox', alternative='two-sided', method='exact')` (exact null distribution; falls back to pure-Python normal approximation only when SciPy is absent or `n < 2`).")
    m_h5_pool = len(h_raw['H5']) + len(h_raw['H5_L64'])
    m_h5_l64 = len(h_raw['H5_L64'])
    l64_notes = ", ".join(
        f"`{h_raw['H5_L64'][j][0]}` `Holm_p={h5_l64_adj[j]:.4g}` vs. unpooled `m={m_h5_l64}` `{h5_l64_unpooled[j]:.4g}`"
        for j in range(m_h5_l64)
    )
    md.append(f"- **Holm-Bonferroni & Schema Notes (`H3`–`H5`):** `H1` (`m={n_reg}`), `H2` (`m={n_reg}`), `H4a` (`m={n_reg}`), and `H4b` (`m={n_reg}`) each adjust two-sided Wilcoxon `p` within their family, while `H5` pools `BLP+L32` and `BLP+L64` (`m={m_h5_pool}`, yielding {l64_notes}). `H3` summarizes tail/harmonic fairness descriptively (`N/A` in CI/`p`/Holm columns, referencing `H1` Wilcoxon `p` in `Note`), and `H4` evaluates non-inferiority (`CI_hi <= +0.02T`) separately in `Note`.")

    noop_eblc = os.path.join(study_dir, "gate_channel_blp_noop", "_stats", "exp_eblc.stats")
    if not os.path.exists(noop_eblc):
        noop_eblc = os.path.join(study_dir, "gate_channel_blp_noop", "exp_eblc.stats")
    anchor_atblc = os.path.join(base_dir, "results", "seed0", "spec2006", "target2.15", "_stats", "exp_atblc.stats")
    if not os.path.exists(anchor_atblc):
        anchor_atblc = os.path.join(base_dir, "results", "seed0", "spec2006", "target2.15", "exp_atblc.stats")
    if os.path.exists(noop_eblc) and os.path.exists(anchor_atblc):
        st_noop = parse_stats(noop_eblc)
        st_anch = parse_stats(anchor_atblc)
        shared_keys = sorted(set(st_noop.keys()) & set(st_anch.keys()))
        shared_vec = [k for k in shared_keys if k.endswith('_vec')]
        shared_scalar = [k for k in shared_keys if not k.endswith('_vec')]
        diffs_noop = [k for k in shared_keys if st_noop[k] != st_anch[k]]
        added_keys = sorted(set(st_noop.keys()) - set(st_anch.keys()))
        added_nz = [k for k in added_keys if st_noop[k] != 0]
        md.append(
            f"- **Channel-Scope No-Op Parity (`gate_channel_blp_noop`):** Comparing `ramulator/results/eblc/eblc_blp/gate_channel_blp_noop/exp_eblc.stats` (`--pim-scope channel --eblc-blp on --eblc-lending off`) against `ramulator/results/spec2006/target2.15/exp_atblc.stats` showed **{len(diffs_noop)} differences across all {len(shared_scalar):,} shared scalar keys** (**{len(shared_keys):,} total shared keys** including `{len(shared_vec)}` `*_vec` vector keys parsed by `verify_blp_results.py`), with `{len(added_keys)}` newly added counter keys (`{len(added_nz)}` non-zero)."
        )

    rep_md_path = os.path.join(study_dir, "blp_verification_report.md")
    with open(rep_md_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(md) + "\n")

    print("\n".join(md))
    print(f"\n[SAVED] {rep_md_path}")
    print(f"[SAVED] {hyp_csv_path}")
    if ablation_rows:
        print(f"[SAVED] {os.path.join(study_dir, 'protect_actq_ablation.csv')}")


if __name__ == '__main__':
    main()
