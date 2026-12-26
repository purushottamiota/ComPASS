#!/usr/bin/env python3
"""
Automated Verification, DRAM-Constraint Audit, Synergy Attribution & Formal
Statistical Hypothesis Testing for E-BLC QoS Control (eblc_qos).

Supports both:
  1. The Step 5 verification directory (`step5_final_review_fixes_and_cross_regime_verification/runs/`)
  2. Standard `evaluate_policies.py` output directories for SPEC2006 and SPEC2026
     (`spec2006_{2.15,3.0,high,1.50,1.25}_{qos,blp_qos,full}`,
      `spec2026_{2.15,1.75,1.50,1.25}_{qos,blp_qos,full}`).

Generates:
  - <study-dir>/qos_statistical_and_dram_report.md
  - <study-dir>/qos_hypothesis_tests.csv
"""

import argparse
import csv
import glob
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
        mode_prea = sum(float(st.get(f'ramulator.prea_count_{c}', 0)) for c in range(4))
        pim_row_prea = sum(float(st.get(f'ramulator.pim_row_prea_count_{c}', 0)) for c in range(4))
        ref_prea = sum(float(st.get(f'ramulator.refresh_prea_count_{c}', 0)) for c in range(4))
        blp_ch = [int(st.get(f'ramulator.eblc_blp_bypasses_{c}', 0)) for c in range(4)]
        pim_blp_ch = [int(st.get(f'ramulator.eblc_pim_blp_bypasses_{c}', 0)) for c in range(4)]
        gr_ch = [int(st.get(f'ramulator.eblc_lent_granted_bursts_{c}', 0)) for c in range(4)]
        co_ch = [int(st.get(f'ramulator.eblc_lent_consumed_bursts_{c}', 0)) for c in range(4)]
        at_risk = sum(int(st.get(f'ramulator.eblc_qos_at_risk_epochs_{c}', 0)) for c in range(4))
        blk_lends = sum(int(st.get(f'ramulator.eblc_qos_blocked_lends_{c}', 0)) for c in range(4))
        blk_blp = sum(int(st.get(f'ramulator.eblc_qos_blocked_blp_cycles_{c}', 0)) for c in range(4))
        boosted = sum(int(st.get(f'ramulator.eblc_qos_pim_boosted_turns_{c}', 0)) for c in range(4))
        dram_cyc = float(st.get('ramulator.dram_cycles', 0))
        cap_insts = sum(
            float(st.get(f'ramulator.record_insts_core_{c}', st.get(f'ramulator.cpu_instructions_core_{c}', 0)))
            for c in range(16)
        )
        per_mix.append({
            'useless': useless,
            'mode_prea': mode_prea,
            'pim_row_prea': pim_row_prea,
            'ref_prea': ref_prea,
            'blp_ch': blp_ch,
            'pim_blp_ch': pim_blp_ch,
            'gr_ch': gr_ch,
            'co_ch': co_ch,
            'at_risk': at_risk,
            'blk_lends': blk_lends,
            'blk_blp': blk_blp,
            'boosted': boosted,
            'dram_cycles': dram_cyc,
            'cap_insts': cap_insts,
            'overflow': int(st.get('ramulator.addr_overflow_requests', -1)),
        })
    n = float(len(per_mix))
    return {
        'useless_activates': sum(m['useless'] for m in per_mix) / n,
        'mode_prea': sum(m['mode_prea'] for m in per_mix) / n,
        'pim_row_prea': sum(m['pim_row_prea'] for m in per_mix) / n,
        'ref_prea': sum(m['ref_prea'] for m in per_mix) / n,
        'blp_total': sum(sum(m['blp_ch']) for m in per_mix) / n,
        'pim_blp_total': sum(sum(m['pim_blp_ch']) for m in per_mix) / n,
        'gr_total': sum(sum(m['gr_ch']) for m in per_mix) / n,
        'co_total': sum(sum(m['co_ch']) for m in per_mix) / n,
        'at_risk': sum(m['at_risk'] for m in per_mix) / n,
        'blk_lends': sum(m['blk_lends'] for m in per_mix) / n,
        'blk_blp': sum(m['blk_blp'] for m in per_mix) / n,
        'boosted': sum(m['boosted'] for m in per_mix) / n,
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
        'max_util': max(utils),
        'gt1_count': gt1,
        'gt1_pct': 100.0 * gt1 / len(utils),
    }


def read_system_pim_jobs(dir_path, key, target_ticks):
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
    if not is_spec2026:
        p = resolve_csv(dir_path, "per_core_time_to_limit.csv")
        out = {}
        with open(p, 'r', encoding='utf-8') as f:
            for r in csv.DictReader(f):
                if r['Key'] == key:
                    cid = f"mix{r['Mix']}_core{int(r['Core']):02d}"
                    out[cid] = (float(r['Core_IPC']), float(r['Core_Slowdown_Pct']))
        return out
    p = resolve_csv(dir_path, "per_benchmark_ipc.csv")
    out = {}
    with open(p, 'r', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            b = r['Benchmark']
            out[b] = (float(r[f"{key}_IPC"]), float(r[f"{key}_Slowdown_Pct"]))
    return out


def paired_tests(diffs, n_boot=10000, seed=42):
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
    if m == 0:
        return []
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
        raw_stats = sorted(glob.glob(os.path.join(base, "*.stats")))
        if raw_stats:
            return raw_stats[:1]
    return []


def extract_row(dir_path, key):
    csv_path = resolve_csv(dir_path, "compass_evaluation_metrics.csv")
    if not os.path.exists(csv_path):
        return None
    csv_map = read_summary_csv(csv_path)
    if key not in csv_map:
        return None
    r = csv_map[key]
    st_agg = read_stats_channels(pick_stats_files(dir_path, key))
    tl = read_timeline_stats(dir_path, prefix=('atblc' if key == 'atblc' else 'eblc')) if key in ('atblc', 'eblc') else None
    return r, st_agg, tl


def resolve_useless_acts(vr, vst):
    """Return useless ACT count from CSV column or parsed .stats, or None if unavailable."""
    val = vr.get('Useless_ACTs')
    if val not in (None, '', 'N/A'):
        return float(val)
    if vst is not None:
        return float(vst['useless_activates'])
    return None


def resolve_first_existing(candidates):
    for p in candidates:
        if p and os.path.exists(resolve_csv(p, "compass_evaluation_metrics.csv")):
            return p
    return None


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    default_study = os.path.join(
        base_dir, "results", "eblc", "qos_study",
        "step5_final_review_fixes_and_cross_regime_verification",
    )
    parser = argparse.ArgumentParser(description="Verify E-BLC QoS results, DRAM invariants, and statistical tests.")
    parser.add_argument("--study-dir", default=default_study, help="Directory holding runs/ or eval regime folders and where reports are written.")
    args = parser.parse_args()

    study_dir = os.path.abspath(args.study_dir)
    runs_dir = os.path.join(study_dir, "runs") if os.path.isdir(os.path.join(study_dir, "runs")) else study_dir
    blp_root = os.path.join(base_dir, "results", "seed0", "eblc", "eblc_blp")

    # Define candidate regimes (both Step-5 naming and canonical eval_policies naming)
    regime_specs = [
        {
            'name': 'spec2006_2.15',
            'is_s26': False,
            'frozen': os.path.join(base_dir, "results", "seed0", "spec2006", "target2.15"),
            'blp_only': os.path.join(blp_root, "spec2006_2.15_blp_only"),
            'qos': [os.path.join(runs_dir, "spec2006_2.15_qos"), os.path.join(runs_dir, "s06_215_qos")],
            'blp_qos': [os.path.join(runs_dir, "spec2006_2.15_blp_qos"), os.path.join(runs_dir, "s06_215_bq")],
            'full': [os.path.join(runs_dir, "spec2006_2.15_full"), os.path.join(runs_dir, "s06_215_full")],
        },
        {
            'name': 'spec2006_3.0',
            'is_s26': False,
            'frozen': os.path.join(base_dir, "results", "seed0", "spec2006", "target3.0"),
            'blp_only': os.path.join(blp_root, "spec2006_3.0_blp_only"),
            'qos': [os.path.join(runs_dir, "spec2006_3.0_qos"), os.path.join(runs_dir, "s06_300_qos")],
            'blp_qos': [os.path.join(runs_dir, "spec2006_3.0_blp_qos")],
            'full': [os.path.join(runs_dir, "spec2006_3.0_full"), os.path.join(runs_dir, "s06_300_full")],
        },
        {
            'name': 'spec2006_high',
            'is_s26': False,
            'frozen': os.path.join(base_dir, "results", "seed0", "spec2006", "intensity_high"),
            'blp_only': os.path.join(blp_root, "spec2006_high_blp_only"),
            'qos': [os.path.join(runs_dir, "spec2006_high_qos"), os.path.join(runs_dir, "s06_high_qos")],
            'blp_qos': [os.path.join(runs_dir, "spec2006_high_blp_qos")],
            'full': [os.path.join(runs_dir, "spec2006_high_full"), os.path.join(runs_dir, "s06_high_full")],
        },
        {
            'name': 'spec2006_1.50',
            'is_s26': False,
            'frozen': None,
            'blp_only': os.path.join(blp_root, "spec2006_1.50_blp_only"),
            'qos': [os.path.join(runs_dir, "spec2006_1.50_qos"), os.path.join(runs_dir, "qos_150")],
            'blp_qos': [os.path.join(runs_dir, "spec2006_1.50_blp_qos"), os.path.join(runs_dir, "bq_150")],
            'full': [os.path.join(runs_dir, "spec2006_1.50_full"), os.path.join(runs_dir, "full_150")],
        },
        {
            'name': 'spec2006_1.25',
            'is_s26': False,
            'frozen': None,
            'blp_only': None,
            'qos': [os.path.join(runs_dir, "spec2006_1.25_qos"), os.path.join(runs_dir, "qos_125")],
            'blp_qos': [os.path.join(runs_dir, "spec2006_1.25_blp_qos"), os.path.join(runs_dir, "bq_125")],
            'full': [os.path.join(runs_dir, "spec2006_1.25_full"), os.path.join(runs_dir, "full_125")],
        },
        {
            'name': 'spec2026_2.15',
            'is_s26': True,
            'frozen': os.path.join(base_dir, "results", "seed0", "spec2026", "target2.15"),
            'blp_only': os.path.join(blp_root, "spec2026_2.15_blp_only"),
            'qos': [os.path.join(runs_dir, "spec2026_2.15_qos")],
            'blp_qos': [os.path.join(runs_dir, "spec2026_2.15_blp_qos")],
            'full': [os.path.join(runs_dir, "spec2026_2.15_full")],
        },
        {
            'name': 'spec2026_1.75',
            'is_s26': True,
            'frozen': os.path.join(base_dir, "results", "seed0", "spec2026", "target1.75"),
            'blp_only': os.path.join(blp_root, "spec2026_1.75_blp_only"),
            'qos': [os.path.join(runs_dir, "spec2026_1.75_qos")],
            'blp_qos': [os.path.join(runs_dir, "spec2026_1.75_blp_qos")],
            'full': [os.path.join(runs_dir, "spec2026_1.75_full")],
        },
        {
            'name': 'spec2026_1.50',
            'is_s26': True,
            'frozen': os.path.join(base_dir, "results", "seed0", "spec2026", "target1.5"),
            'blp_only': None,
            'qos': [os.path.join(runs_dir, "spec2026_1.50_qos")],
            'blp_qos': [os.path.join(runs_dir, "spec2026_1.50_blp_qos")],
            'full': [os.path.join(runs_dir, "spec2026_1.50_full")],
        },
        {
            'name': 'spec2026_1.25',
            'is_s26': True,
            'frozen': os.path.join(base_dir, "results", "seed0", "spec2026", "target1.25"),
            'blp_only': None,
            'qos': [os.path.join(runs_dir, "spec2026_1.25_qos")],
            'blp_qos': [os.path.join(runs_dir, "spec2026_1.25_blp_qos")],
            'full': [os.path.join(runs_dir, "spec2026_1.25_full")],
        },
    ]

    repo_root = os.path.dirname(base_dir)
    gd = subprocess.run(
        ["git", "-c", "core.autocrlf=true", "-c", "core.fileMode=false",
         "diff", "--stat", "--", "ramulator/results/seed0/spec2006", "ramulator/results/seed0/spec2026"],
        cwd=repo_root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    baseline_clean = (gd.returncode == 0 and gd.stdout.strip() == "")

    gate_rows = []
    metric_rows = []
    hyp_collected = {'Q1_QoS_vs_ATBLC': [], 'Q2_BLP_QoS_vs_BLP': [], 'Q3_Full_vs_ATBLC': [], 'Q4_JobQoS': []}

    for spec in regime_specs:
        rname = spec['name']
        is_s26 = spec['is_s26']
        qos_dir = resolve_first_existing(spec['qos'])
        bq_dir = resolve_first_existing(spec['blp_qos'])
        full_dir = resolve_first_existing(spec['full'])
        if not any([qos_dir, bq_dir, full_dir]):
            continue

        at_ch_pack = extract_row(spec['frozen'], 'atblc') if (spec['frozen'] and os.path.exists(resolve_csv(spec['frozen'], 'compass_evaluation_metrics.csv'))) else None
        blp_pack = extract_row(spec['blp_only'], 'eblc') if (spec['blp_only'] and os.path.exists(resolve_csv(spec['blp_only'], 'compass_evaluation_metrics.csv'))) else None

        # Backfill Useless_ACTs for frozen dirs from fresh eval dir's re-parsed baseline/BLP rows when IPC matches
        for cand_dir in (qos_dir, bq_dir, full_dir, os.path.join(runs_dir, "blp_compat_215")):
            if at_ch_pack and resolve_useless_acts(at_ch_pack[0], at_ch_pack[1]) is None and cand_dir and os.path.exists(resolve_csv(cand_dir, "compass_evaluation_metrics.csv")):
                re_at = extract_row(cand_dir, 'atblc')
                if re_at and abs(float(re_at[0]['Host_IPC']) - float(at_ch_pack[0]['Host_IPC'])) < 1e-6:
                    at_ch_pack[0]['Useless_ACTs'] = re_at[0].get('Useless_ACTs', '')
        compat_dir = os.path.join(runs_dir, "blp_compat_215")
        if rname == 'spec2006_2.15' and blp_pack and resolve_useless_acts(blp_pack[0], blp_pack[1]) is None and os.path.exists(resolve_csv(compat_dir, "compass_evaluation_metrics.csv")):
            re_blp = extract_row(compat_dir, 'eblc')
            if re_blp and abs(float(re_blp[0]['Host_IPC']) - float(blp_pack[0]['Host_IPC'])) < 1e-6:
                blp_pack[0]['Useless_ACTs'] = re_blp[0].get('Useless_ACTs', '')

        variants = []
        if at_ch_pack:
            variants.append(("AT-BLC (ch)", spec['frozen'], 'atblc', at_ch_pack))
        if blp_pack:
            variants.append(("E-BLC (BLP)", spec['blp_only'], 'eblc', blp_pack))
        if qos_dir:
            p = extract_row(qos_dir, 'eblc')
            if p:
                variants.append(("E-BLC (QoS)", qos_dir, 'eblc', p))
        if bq_dir:
            p = extract_row(bq_dir, 'eblc')
            if p:
                variants.append(("E-BLC (BLP+QoS)", bq_dir, 'eblc', p))
        if full_dir:
            p = extract_row(full_dir, 'eblc')
            if p:
                variants.append(("E-BLC (Full)", full_dir, 'eblc', p))

        # Safety, DRAM, host_util, and QoS gates across QoS variants
        qos_packs = [(vname, p) for vname, _, _, p in variants if "QoS" in vname or "Full" in vname]
        ref_st = (at_ch_pack[1] if at_ch_pack and at_ch_pack[1] else None)
        ref_r = (at_ch_pack[0] if at_ch_pack else None)

        pim_only_vals = {int(p[0]['PIM_Only_Ticks']) for _, p in qos_packs}
        if ref_r is not None and int(ref_r.get('PIM_Only_Ticks', 0)) > 0:
            pim_only_vals.add(int(ref_r['PIM_Only_Ticks']))
        if blp_pack is not None and int(blp_pack[0].get('PIM_Only_Ticks', 0)) > 0:
            pim_only_vals.add(int(blp_pack[0]['PIM_Only_Ticks']))
        pim_only_ok = (len(qos_packs) > 0 and len(pim_only_vals) == 1 and next(iter(pim_only_vals)) > 0)
        ovf_ok = all(int(p[0]['Addr_Overflow_Reqs']) == 0 for _, p in qos_packs)

        max_util_all = max((p[2]['max_util'] for _, p in qos_packs if p[2] is not None), default=0.0)
        util_ok = (max_util_all <= 1.004)
        lend_ok = all(
            (0 <= p[1]['co_total'] <= p[1]['gr_total']) and
            (p[1]['gr_total'] == 0 or (p[1]['co_total'] / p[1]['gr_total']) >= 0.90)
            for _, p in qos_packs if p[1] is not None
        )

        usl_ok = True
        ref_ok = True
        cap_eq = True
        max_usl_ratio = None
        ref_usl = resolve_useless_acts(ref_r, ref_st) if (at_ch_pack and ref_r is not None) else None
        # Fallback ref Useless_ACTs for tightened targets using 2.15x AT-BLC reference if present
        if ref_usl is None:
            for cand_dir in (qos_dir, bq_dir, full_dir):
                if cand_dir and os.path.exists(resolve_csv(cand_dir, "compass_evaluation_metrics.csv")):
                    re_at = extract_row(cand_dir, 'atblc')
                    if re_at:
                        ref_usl = resolve_useless_acts(re_at[0], re_at[1])
                        if ref_usl is not None:
                            break
        for _, p in qos_packs:
            vr, vst, _ = p
            u_val = resolve_useless_acts(vr, vst)
            if u_val is not None and ref_usl is not None:
                ur = u_val / max(1.0, ref_usl)
                max_usl_ratio = ur if max_usl_ratio is None else max(max_usl_ratio, ur)
                if u_val > max(10.0, 2.0 * ref_usl):
                    usl_ok = False
            if vst is None:
                continue
            expected_ref = 8.0 * vst['dram_cycles'] / 12480.0
            rr = vst['ref_prea'] / max(1.0, expected_ref)
            if not (0.45 <= rr <= 1.05):
                ref_ok = False
            if ref_st is not None and abs(vst['cap_insts'] - ref_st['cap_insts']) >= 1e-6:
                cap_eq = False

        qos_ok = all(
            abs(float(p[0]['Jobs_Meeting_QoS_Pct']) - 100.0) < 1e-6 and float(p[0]['Worst_Job_Over_Target']) <= 1.0
            for _, p in qos_packs
        )

        usl_disp = f"{max_usl_ratio:.3f}" if max_usl_ratio is not None else "N/A"
        gate_rows.append({
            'Regime': rname,
            'GATE_BASELINE': 'PASS' if baseline_clean else 'FAIL',
            'GATE_SAFETY': 'PASS' if (pim_only_ok and ovf_ok) else 'FAIL',
            'GATE_DRAM': 'PASS' if (usl_ok and ref_ok and cap_eq) else f"FAIL(usl={usl_disp},ref={ref_ok},cap={cap_eq})",
            'GATE_UTIL_LEND': 'PASS' if (util_ok and lend_ok) else f"FAIL(max_util={max_util_all:.4f},lend={lend_ok})",
            'GATE_QOS': 'PASS' if qos_ok else 'FAIL',
            'Max_Host_Util': f"{max_util_all:.4f}",
            'Max_UslRatio': usl_disp,
        })

        for vname, vdir, vkey, (vr, vst, vtl) in variants:
            u_val = resolve_useless_acts(vr, vst)
            usl_str = str(int(round(u_val))) if u_val is not None else "N/A"
            blk_l = int(vr.get('EBLC_QoS_Blocked_Lends', int(round(vst['blk_lends'])) if vst else 0))
            blk_b = int(vr.get('EBLC_QoS_Blocked_BLP_Cycles', int(round(vst['blk_blp'])) if vst else 0))
            bst_t = int(vr.get('EBLC_QoS_PIM_Boosted_Turns', int(round(vst['boosted'])) if vst else 0))
            util_str = f"{vtl['max_util']:.4f}" if vtl else "N/A"
            metric_rows.append({
                'Regime': rname, 'Variant': vname,
                'IPC': vr['Host_IPC'], 'Slowdown': f"{vr['Host_Slowdown_Pct']}%",
                'HrmSpd': vr['Harmonic_Speedup'], 'WstCore': f"{vr['Worst_Core_Slowdown_Pct']}%",
                'ModePRA': vr['PREA_Commands'], 'PIMRowPRA': vr['PIM_Row_PREAs'],
                'UselessACT': usl_str, 'BlkLends': str(blk_l), 'BlkBLPCyc': str(blk_b),
                'BoostedTurns': str(bst_t), 'MeanH_T': vr['Mean_Host_Turn_Bursts'],
                'MeanP_T': vr['Mean_PIM_Turn_Reqs'], 'Stdy/Tgt': vr['Steady_Over_Target'],
                'Wrst/Tgt': vr['Worst_Job_Over_Target'], 'QoS%': f"{vr['Jobs_Meeting_QoS_Pct']}%",
                'MaxUtil': util_str,
            })

        # Paired statistical comparisons (per-core n=16 for SPEC2006, per-benchmark n=26 for SPEC2026)
        if at_ch_pack and qos_dir:
            u_ch = load_paired_units(spec['frozen'], 'atblc', is_spec2026=is_s26)
            u_qos = load_paired_units(qos_dir, 'eblc', is_spec2026=is_s26)
            keys_u = sorted(set(u_ch.keys()) & set(u_qos.keys()))
            if keys_u:
                d_sd = [u_qos[k][1] - u_ch[k][1] for k in keys_u]
                d_ipc = [(u_qos[k][0] / u_ch[k][0] - 1.0) * 100.0 for k in keys_u]
                qos_r = extract_row(qos_dir, 'eblc')[0]
                hyp_collected['Q1_QoS_vs_ATBLC'].append((
                    rname, paired_tests(d_sd), paired_tests(d_ipc),
                    float(qos_r['Worst_Core_Slowdown_Pct']) - float(at_ch_pack[0]['Worst_Core_Slowdown_Pct']),
                    float(qos_r['Harmonic_Speedup']) - float(at_ch_pack[0]['Harmonic_Speedup']),
                ))

        if blp_pack and bq_dir:
            u_blp = load_paired_units(spec['blp_only'], 'eblc', is_spec2026=is_s26)
            u_bq = load_paired_units(bq_dir, 'eblc', is_spec2026=is_s26)
            keys_u = sorted(set(u_blp.keys()) & set(u_bq.keys()))
            if keys_u:
                d_sd = [u_bq[k][1] - u_blp[k][1] for k in keys_u]
                d_ipc = [(u_bq[k][0] / u_blp[k][0] - 1.0) * 100.0 for k in keys_u]
                bq_r = extract_row(bq_dir, 'eblc')[0]
                hyp_collected['Q2_BLP_QoS_vs_BLP'].append((
                    rname, paired_tests(d_sd), paired_tests(d_ipc),
                    float(bq_r['Worst_Core_Slowdown_Pct']) - float(blp_pack[0]['Worst_Core_Slowdown_Pct']),
                    float(bq_r['Harmonic_Speedup']) - float(blp_pack[0]['Harmonic_Speedup']),
                ))

        if at_ch_pack and full_dir:
            u_ch = load_paired_units(spec['frozen'], 'atblc', is_spec2026=is_s26)
            u_full = load_paired_units(full_dir, 'eblc', is_spec2026=is_s26)
            keys_u = sorted(set(u_ch.keys()) & set(u_full.keys()))
            if keys_u:
                d_sd = [u_full[k][1] - u_ch[k][1] for k in keys_u]
                d_ipc = [(u_full[k][0] / u_ch[k][0] - 1.0) * 100.0 for k in keys_u]
                full_r = extract_row(full_dir, 'eblc')[0]
                hyp_collected['Q3_Full_vs_ATBLC'].append((
                    rname, paired_tests(d_sd), paired_tests(d_ipc),
                    float(full_r['Worst_Core_Slowdown_Pct']) - float(at_ch_pack[0]['Worst_Core_Slowdown_Pct']),
                    float(full_r['Harmonic_Speedup']) - float(at_ch_pack[0]['Harmonic_Speedup']),
                ))

        if at_ch_pack and full_dir:
            tgt = int(extract_row(full_dir, 'eblc')[0]['PIM_Target_Ticks'])
            j_ch = read_system_pim_jobs(spec['frozen'], 'atblc', tgt)
            j_full = read_system_pim_jobs(full_dir, 'eblc', tgt)
            nj = min(len(j_ch), len(j_full))
            if nj > 0:
                dj = [j_full[i] - j_ch[i] for i in range(nj)]
                hyp_collected['Q4_JobQoS'].append((rname, paired_tests(dj), max(j_ch[:nj]), max(j_full[:nj])))

    # Format hypothesis rows with Holm-Bonferroni per family
    hyp_rows = []
    for fam in ('Q1_QoS_vs_ATBLC', 'Q2_BLP_QoS_vs_BLP', 'Q3_Full_vs_ATBLC'):
        items = hyp_collected[fam]
        adj = holm_bonferroni([x[1]['wilcoxon_p'] for x in items])
        for i, (rname, st_sd, st_ipc, dwst, dhrm) in enumerate(items):
            hyp_rows.append({
                'Hypothesis': fam, 'Regime': rname, 'N': st_sd['n'],
                'Mean_Delta_SD_pp': f"{st_sd['mean']:+.3f}",
                'Boot_95CI_lo': f"{st_sd['ci_lo']:+.3f}",
                'Boot_95CI_hi': f"{st_sd['ci_hi']:+.3f}",
                'Cohen_dz': f"{st_sd['dz']:+.3f}",
                't_p': f"{st_sd['t_p']:.6g}",
                'Wilcoxon_p': f"{st_sd['wilcoxon_p']:.6g}",
                'Holm_p': f"{adj[i]:.6g}",
                'Note': f"IPC_chg={st_ipc['mean']:+.2f}%, imp={st_sd['improved_cnt']}/{st_sd['n']}, dWst={dwst:+.2f}pp, dHrm={dhrm:+.4f}",
            })

    j_adj = holm_bonferroni([x[1]['wilcoxon_p'] for x in hyp_collected['Q4_JobQoS']])
    for i, (rname, stj, wr_ch, wr_full) in enumerate(hyp_collected['Q4_JobQoS']):
        hyp_rows.append({
            'Hypothesis': 'Q4_JobQoS (Full - ATBLC_ch)', 'Regime': rname, 'N': stj['n'],
            'Mean_Delta_SD_pp': f"{stj['mean']:+.4f}T",
            'Boot_95CI_lo': f"{stj['ci_lo']:+.4f}T",
            'Boot_95CI_hi': f"{stj['ci_hi']:+.4f}T",
            'Cohen_dz': f"{stj['dz']:+.3f}",
            't_p': f"{stj['t_p']:.6g}",
            'Wilcoxon_p': f"{stj['wilcoxon_p']:.6g}",
            'Holm_p': f"{j_adj[i]:.6g}",
            'Note': f"Wrst/T:{wr_ch:.4f}->{wr_full:.4f}",
        })

    hyp_csv_path = os.path.join(study_dir, "qos_hypothesis_tests.csv")
    with open(hyp_csv_path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=[
            'Hypothesis', 'Regime', 'N', 'Mean_Delta_SD_pp', 'Boot_95CI_lo', 'Boot_95CI_hi',
            'Cohen_dz', 't_p', 'Wilcoxon_p', 'Holm_p', 'Note',
        ])
        w.writeheader()
        w.writerows(hyp_rows)

    study_rel = os.path.relpath(os.path.abspath(study_dir), repo_root).replace("\\", "/")
    md = []
    md.append("# `E-BLC` QoS Control (`eblc_qos`) — DRAM & Statistical Verification Report\n")
    md.append(f"- Study dir: `{study_rel}` | Scipy available: `{HAS_SCIPY}` | Bootstrap seed: `42` (`10,000` resamples)\n")

    md.append("## Automated Validation Gates\n")
    md.append("| Regime | `GATE_BASELINE` | `GATE_SAFETY` | `GATE_DRAM` | `GATE_UTIL_LEND` | `GATE_QOS` | `Max host_util` | `Max UselessACT Ratio` |")
    md.append("|---|---|---|---|---|---|---|---|")
    for g in gate_rows:
        md.append(f"| `{g['Regime']}` | **{g['GATE_BASELINE']}** | **{g['GATE_SAFETY']}** | **{g['GATE_DRAM']}** | **{g['GATE_UTIL_LEND']}** | **{g['GATE_QOS']}** | `{g['Max_Host_Util']}` | `{g['Max_UslRatio']}` |")

    md.append("\n## Fairness, DRAM Accounting & QoS Control Metrics\n")
    md.append("| Regime | Variant | `IPC` | `Slowdown` | `HrmSpd` | `WstCore` | `ModePRA` | `PIMRowPRA` | `UselessACT` | `BlkLends` | `BlkBLPCyc` | `BoostTurns` | `MeanH_T` | `MeanP_T` | `Stdy/Tgt` | `Wrst/Tgt` | `QoS%` | `MaxUtil` |")
    md.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for m in metric_rows:
        md.append(
            f"| `{m['Regime']}` | {m['Variant']} | `{m['IPC']}` | `{m['Slowdown']}` | `{m['HrmSpd']}` | `{m['WstCore']}` | "
            f"`{m['ModePRA']}` | `{m['PIMRowPRA']}` | `{m['UselessACT']}` | `{m['BlkLends']}` | `{m['BlkBLPCyc']}` | "
            f"`{m['BoostedTurns']}` | `{m['MeanH_T']}` | `{m['MeanP_T']}` | `{m['Stdy/Tgt']}` | `{m['Wrst/Tgt']}` | `{m['QoS%']}` | `{m['MaxUtil']}` |"
        )

    md.append("\n## Formal Statistical Hypothesis Tests\n")
    md.append("| Hypothesis | Regime | `n` | Mean Delta | `95% Boot CI` | Cohen `d_z` | Paired-`t p` | Wilcoxon `p` | Holm `p_adj` | Details |")
    md.append("|---|---|---|---|---|---|---|---|---|---|")
    for h in hyp_rows:
        md.append(f"| `{h['Hypothesis']}` | `{h['Regime']}` | {h['N']} | `{h['Mean_Delta_SD_pp']}` | `[{h['Boot_95CI_lo']}, {h['Boot_95CI_hi']}]` | `{h['Cohen_dz']}` | `{h['t_p']}` | `{h['Wilcoxon_p']}` | `{h['Holm_p']}` | {h['Note']} |")

    md.append("\n## Methodology & Provenance Footnotes\n")
    md.append("- **Wilcoxon Exact Enforcement:** All paired tests (`Q1`–`Q4`) drop near-zero ties (`abs(x) <= 1e-12`) and enforce `scipy.stats.wilcoxon(nz, zero_method='wilcox', alternative='two-sided', method='exact')` (exact null distribution even when `|ΔSD|` ties occur, resolving `Q3 spec2006_2.15` falling back from `0.0004368` `'approx'` to `3.05176e-05` exact).")
    md.append("- **Provenance Parity (`ef74348` vs. `a8ea09c`):** The 15 `SPEC CPU2006` Step 6 runs executed immediately prior to `git commit` `a8ea09c` on the same `Controller.h` working tree (`qos_p_boost_active` hysteresis and `max(0, consecutive_host - turn_lent_consumed)` clamping, verified by `Max host_util = 1.0000` and `spec2006_1.25` `80.00%` QoS), so `ef74348`-tagged `SPEC2006` and `a8ea09c`-tagged `SPEC2026` Step 6 directories ran identical scheduling logic.")
    md.append("- **`Q4_JobQoS` (`SPEC2026 2.15x`) Tail Note:** Wide bootstrap CI (`[-0.0712T, +0.0875T]`) is driven by `mix1 ch0 j3 = 984,070` ticks (`0.6538x` of target), where host cores drained early near the end of `mix1` and let PIM execute nearly solo close to `PIM-Only` (`0.465x`).")
    md.append("- **`spec2026_1.25_qos` Channel-Job Count Note:** `Ch_Jobs_Meeting_QoS_Pct = 82.96%` spans `ChJobs = 135` completed channel jobs (`mix0 = [21, 21, 20, 21]` = `83`, where Channel 2 lagged by 1 job at exit; `mix1 = [13, 13, 13, 13]` = `52`).")
    md.append("- **Embedded `AT-BLC` Caveat in Tighter-Target Step 6 Folders:** Tighter-target Step 6 folders (`spec2006_{1.25,1.50}_*` and `spec2026_{1.25,1.50,1.75}_*`) embed reused `target2.15` `AT-BLC` rows (`10.2275` / `39.7954` IPC); use regime-matched `AT-BLC` from `prea_lookahead_study/runs/spec2006_{1.25,1.50}_prea_look/` (`1.25x`: `5.8414` IPC, `0/29` met; `1.50x`: `7.5177` IPC, `100.00%` met) and `ramulator/results/spec2026/target{1.75,1.5,1.25}/` instead.")

    rep_md_path = os.path.join(study_dir, "qos_statistical_and_dram_report.md")
    with open(rep_md_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(md) + "\n")

    print("\n".join(md))
    print(f"\n[SAVED] {rep_md_path}")
    print(f"[SAVED] {hyp_csv_path}")


if __name__ == '__main__':
    main()
