#!/usr/bin/env python3
"""
Task #5: AAO Assumption Calibration & Sensitivity Analysis (PIMSimulator)

1. Separates measured/standard HBM2 device timings (ini/HBM2_samsung_2M_16B_x64.ini)
   and empirical trace measurements ([AAO-HIST], mode-switch overhead) from assumed
   AAO scaling factors & clamp floors (src/PimActTiming.h).
2. Runs uniform scaling and one-at-a-time (OAT) sweeps on AAO_TRCD, AAO_TRAS,
   AAO_TRC, and AAO_TRP to test whether the GEMV-with-AAO shortfall (+6.32% vs +9.65%)
   can be explained by the assumed AAO timing factors and identifies which parameters
   actually control sensitivity.
3. Saves CSV tables and publication plots in PIMSimulator/results/.
"""

import argparse
import csv
import math
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


PAPER_TARGET_NO_AAO_PCT = 2.54
PAPER_TARGET_WITH_AAO_PCT = 9.65

DEFAULT_FACTORS = (0.5, 0.6, 0.6, 0.5)  # (tRCD, tRAS, tRC, tRP)


def parse_ini_timings(ini_path):
    params = {}
    with open(ini_path, 'r') as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith('#') or '=' not in s:
                continue
            k, v = [p.strip() for p in s.split('=', 1)]
            try:
                params[k] = int(v)
            except ValueError:
                try:
                    params[k] = float(v)
                except ValueError:
                    params[k] = v
    return params


def calc_effective_timings(ini_params, f_trcd, f_tras, f_trc, f_trp, aao_enabled=True):
    """Exact replica of src/PimActTiming.h (lines 25-51) cycle math."""
    al = int(ini_params.get('AL', 0))
    std_trcd = int(ini_params['tRCDRD'])
    std_trcdw = int(ini_params['tRCDWR'])
    std_tras = int(ini_params['tRAS'])
    std_trc = int(ini_params['tRC'])
    std_trp = int(ini_params['tRP'])

    if not aao_enabled:
        return {
            'eff_tRCD': (std_trcd - al) + 1,
            'eff_tRCDW': (std_trcdw - al) + 1,
            'eff_tRAS': std_tras,
            'eff_tRC': std_trc,
            'eff_tRP': std_trp,
        }

    return {
        'eff_tRCD': max(2, int(std_trcd * f_trcd)),
        'eff_tRCDW': max(2, int(std_trcdw * f_trcd)),
        'eff_tRAS': max(4, int(std_tras * f_tras)),
        'eff_tRC': max(6, int(std_trc * f_trc)),
        'eff_tRP': max(2, int(std_trp * f_trp)),
    }


def parse_sim_output(text):
    res = {
        'total_cycles': None,
        'region_first': None,
        'region_last': None,
        'region_cycles': None,
        'last_preload_wr': None,
        'num_act': 0,
        'num_pim_act': 0,
        'num_pre': 0,
        'aao_op32_count': 0,
        'aao_total': 0,
        'passed': ('[  PASSED  ]' in text) and ('FAILED' not in text),
    }

    m = re.search(r"\[CYCLES\]\s+\S+.*?total_cycles=(\d+)", text)
    if m:
        res['total_cycles'] = int(m.group(1))

    m = re.search(
        r"\[PIM-REGION\]\s+\S+.*?first=(\d+)\s+last=(\d+)\s+total=(\d+)(?:\s+last_preload_wr=(\d+))?",
        text,
    )
    if m:
        res['region_first'] = int(m.group(1))
        res['region_last'] = int(m.group(2))
        res['region_cycles'] = int(m.group(3))
        if m.group(4):
            res['last_preload_wr'] = int(m.group(4))

    m = re.search(
        r"\[CMD-COUNTS\]\s+\S+.*?#ACT=(\d+)\s+#PIM_ACT=(\d+)\s+#PRE=(\d+)",
        text,
    )
    if m:
        res['num_act'] = int(m.group(1))
        res['num_pim_act'] = int(m.group(2))
        res['num_pre'] = int(m.group(3))

    m = re.search(r"\[AAO-HIST\]\s+\S+.*?optype=32\s+count=(\d+)", text)
    if m:
        res['aao_op32_count'] = int(m.group(1))

    m = re.search(r"\[AAO-HIST\]\s+\S+.*?total=(\d+)", text)
    if m:
        res['aao_total'] = int(m.group(1))

    return res


def run_sim_case(sim_dir, gtest_filter, aao_enabled, factors):
    f_trcd, f_tras, f_trc, f_trp = factors
    env = os.environ.copy()
    env['AAO'] = '1' if aao_enabled else '0'
    env['AAO_TRCD'] = str(f_trcd)
    env['AAO_TRAS'] = str(f_tras)
    env['AAO_TRC'] = str(f_trc)
    env['AAO_TRP'] = str(f_trp)
    env['PIMACT_PREA_AWARE'] = '1'

    cmd = ['./sim', f'--gtest_filter={gtest_filter}']
    proc = subprocess.run(
        cmd, cwd=sim_dir, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    parsed = parse_sim_output(proc.stdout)
    parsed['returncode'] = proc.returncode
    if proc.returncode != 0:
        parsed['passed'] = False
    return parsed


def calc_speedup_pct(ref_cyc, test_cyc):
    if ref_cyc and test_cyc and test_cyc > 0:
        return ((ref_cyc / float(test_cyc)) - 1.0) * 100.0
    return 0.0


def build_classification_rows(ini_params, base_res, aao0_res, def_res):
    std_trcd = int(ini_params['tRCDRD'])
    std_trcdw = int(ini_params['tRCDWR'])
    std_tras = int(ini_params['tRAS'])
    std_trc = int(ini_params['tRC'])
    std_trp = int(ini_params['tRP'])
    def_eff = calc_effective_timings(ini_params, *DEFAULT_FACTORS, aao_enabled=True)

    return [
        {
            'Category': 'Standard_HBM2_Device',
            'Parameter': 'tRCDRD / tRCDWR',
            'Value': f'{std_trcd} / {std_trcdw} cycles (ns @ 1GHz)',
            'Origin': 'ini/HBM2_samsung_2M_16B_x64.ini',
            'Notes': 'Standard HBM2 bank activation-to-read/write delay',
        },
        {
            'Category': 'Standard_HBM2_Device',
            'Parameter': 'tRAS / tRC / tRP',
            'Value': f'{std_tras} / {std_trc} / {std_trp} cycles',
            'Origin': 'ini/HBM2_samsung_2M_16B_x64.ini',
            'Notes': 'Standard HBM2 row active, row cycle, and precharge timings',
        },
        {
            'Category': 'Standard_HBM2_Device',
            'Parameter': 'tRRDS / tRRDL / tRFC / tREFI',
            'Value': f"{ini_params['tRRDS']} / {ini_params['tRRDL']} / {ini_params['tRFC']} / {ini_params['tREFI']} cycles",
            'Origin': 'ini/HBM2_samsung_2M_16B_x64.ini',
            'Notes': 'Same-BG / diff-BG ACT spacing and refresh parameters',
        },
        {
            'Category': 'Measured_Empirical',
            'Parameter': 'Mode_Switch_Overhead',
            'Value': '351 cycles (GEMV baseline)',
            'Origin': 'docs/deviations.md Sec. 7.3 (measured trace)',
            'Notes': 'parkIn (87) + SB->HAB + HAB_PIM + exit + parkOut = ~351ns',
        },
        {
            'Category': 'Measured_Empirical',
            'Parameter': 'GEMV_Baseline_Region_Cycles',
            'Value': f"{base_res['region_cycles']} cycles (total {base_res['total_cycles']})",
            'Origin': 'PIMKernelFixture.gemv_paper_4kx4k',
            'Notes': f"first={base_res['region_first']}, last={base_res['region_last']}",
        },
        {
            'Category': 'Measured_Empirical',
            'Parameter': 'GEMV_PIM_ACT_AAO0_Region_Cycles',
            'Value': f"{aao0_res['region_cycles']} cycles (+{calc_speedup_pct(base_res['region_cycles'], aao0_res['region_cycles']):.2f}%)",
            'Origin': 'PIMKernelFixture.gemv_pim_act (AAO=0)',
            'Notes': 'PIM-ACT without AAO; +1 cycle added to tRCD/tRCDW in PimActTiming.h',
        },
        {
            'Category': 'Measured_Empirical',
            'Parameter': 'AAO_Eligible_Activations_GEMV',
            'Value': f"{def_res['aao_op32_count']} / {def_res['num_pim_act']} PIM_ACTs (optype=32 OP_MOV_HOST_TO_RF)",
            'Origin': '[AAO-HIST] runtime counter in MemoryController.cpp',
            'Notes': 'ADD/MUL/ReLU record 0 AAO-eligible activations (all touch DRAM banks)',
        },
        {
            'Category': 'Assumed_AAO_Model',
            'Parameter': 'AAO_TRCD_FACTOR',
            'Value': f"{DEFAULT_FACTORS[0]} (eff tRCD={def_eff['eff_tRCD']}, tRCDW={def_eff['eff_tRCDW']}, clamp>=2)",
            'Origin': 'Assumed in PrintMacros.cpp / PimActTiming.h (Deviation B8)',
            'Notes': 'Paper Sec. 4.5/4.7 states register ops bypass sensing; exact cycle not published',
        },
        {
            'Category': 'Assumed_AAO_Model',
            'Parameter': 'AAO_TRAS_FACTOR',
            'Value': f"{DEFAULT_FACTORS[1]} (eff tRAS={def_eff['eff_tRAS']}, clamp>=4)",
            'Origin': 'Assumed in PrintMacros.cpp / PimActTiming.h (Deviation B8)',
            'Notes': 'Paper omits shortened tRAS cycle value',
        },
        {
            'Category': 'Assumed_AAO_Model',
            'Parameter': 'AAO_TRC_FACTOR',
            'Value': f"{DEFAULT_FACTORS[2]} (eff tRC={def_eff['eff_tRC']}, clamp>=6)",
            'Origin': 'Assumed in PrintMacros.cpp / PimActTiming.h (Deviation B8)',
            'Notes': 'Paper omits shortened tRC cycle value',
        },
        {
            'Category': 'Assumed_AAO_Model',
            'Parameter': 'AAO_TRP_FACTOR',
            'Value': f"{DEFAULT_FACTORS[3]} (eff tRP={def_eff['eff_tRP']}, clamp>=2)",
            'Origin': 'Assumed in PrintMacros.cpp / PimActTiming.h (Deviation B8)',
            'Notes': 'Paper omits shortened tRP cycle value',
        },
    ]


def generate_plots(rows, out_dir, base_region_cycles, aao0_region_cycles):
    plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5))
    fig.suptitle('Task #5: AAO Parameter Calibration & Sensitivity Analysis (GEMV 4Kx4K Region)', fontsize=13, fontweight='bold')

    # Left panel: Uniform scaling curve
    uni = sorted(
        [r for r in rows if r['Sweep_Group'] == 'uniform'],
        key=lambda x: float(x['AAO_TRCD'])
    )
    xs = [float(r['AAO_TRCD']) for r in uni]
    spds = [float(r['Region_Speedup_Pct']) for r in uni]
    ax1.plot(xs, spds, 'o-', color='#2980B9', linewidth=2.2, markersize=7, label='Measured Sim (Uniform AAO Factor)')

    def_row = next((r for r in rows if r['Case_ID'] == 'default_05_06_06_05'), None)
    if def_row:
        ax1.scatter([0.55], [float(def_row['Region_Speedup_Pct'])], color='#E67E22', s=110, zorder=5,
                    marker='D', label=f"Assumed Default (0.5/0.6/0.6/0.5): +{float(def_row['Region_Speedup_Pct']):.2f}%")

    ax1.axhline(PAPER_TARGET_WITH_AAO_PCT, color='#C0392B', linestyle='--', linewidth=1.6,
                label=f'Paper Target (AAO=1): +{PAPER_TARGET_WITH_AAO_PCT:.2f}%')
    aao0_pct = calc_speedup_pct(base_region_cycles, aao0_region_cycles)
    ax1.axhline(aao0_pct, color='#7F8C8D', linestyle=':', linewidth=1.5,
                label=f'PIM-ACT No AAO (AAO=0): +{aao0_pct:.2f}%')

    ax1.set_title('(a) Uniform AAO Scaling Factor vs. Region Speedup', fontsize=11, fontweight='bold')
    ax1.set_xlabel('Uniform Scaling Factor ($\\alpha$ applied to tRCD, tRAS, tRC, tRP)', fontsize=10)
    ax1.set_ylabel('GEMV Region Speedup vs. Baseline (%)', fontsize=10)
    ax1.invert_xaxis()
    ax1.set_ylim(0, max(13.0, max(spds) + 1.5))
    ax1.legend(loc='best', fontsize=8.5, frameon=True)

    # Right panel: OAT sensitivity across each individual factor (min 0.0 vs max 1.0 holding others at default)
    oat_params = ['AAO_TRCD', 'AAO_TRAS', 'AAO_TRC', 'AAO_TRP']
    labels = ['tRCD / tRCDW\n(AAO_TRCD)', 'tRAS\n(AAO_TRAS)', 'tRC\n(AAO_TRC)', 'tRP\n(AAO_TRP)']
    min_spds, def_spds, max_spds = [], [], []
    def_spd_val = float(def_row['Region_Speedup_Pct']) if def_row else 6.32
    for p in oat_params:
        sub = [r for r in rows if r['Sweep_Group'] == f'oat_{p}']
        # Find speedup when this param=0.0 (most aggressive) and when this param=1.0 (no AAO on this param)
        r0 = next((r for r in sub if float(r[p]) == 0.0), None)
        r1 = next((r for r in sub if float(r[p]) == 1.0), None)
        min_spds.append(float(r0['Region_Speedup_Pct']) if r0 else def_spd_val)
        def_spds.append(def_spd_val)
        max_spds.append(float(r1['Region_Speedup_Pct']) if r1 else def_spd_val)

    y_pos = np.arange(len(labels))
    for i in range(len(labels)):
        low = min(min_spds[i], max_spds[i])
        high = max(min_spds[i], max_spds[i])
        ax2.barh(y_pos[i], high - low, left=low, height=0.45, color='#27AE60', alpha=0.85, edgecolor='black')
        ax2.text(high + 0.12, y_pos[i], f'{low:.2f}% .. {high:.2f}% (span {high - low:.2f} pp)',
                 va='center', ha='left', fontsize=8.5, fontweight='semibold')

    ax2.axvline(def_spd_val, color='#E67E22', linestyle='--', linewidth=1.6, label=f'Default (+{def_spd_val:.2f}%)')
    ax2.axvline(PAPER_TARGET_WITH_AAO_PCT, color='#C0392B', linestyle=':', linewidth=1.5, label=f'Paper Target (+{PAPER_TARGET_WITH_AAO_PCT:.2f}%)')
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(labels, fontsize=9)
    ax2.set_title('(b) Single-Parameter Sensitivity (Factor 1.0 -> 0.0, Others Default)', fontsize=11, fontweight='bold')
    ax2.set_xlabel('GEMV Region Speedup (%)', fontsize=10)
    ax2.set_xlim(0.0, max(12.5, max(min_spds + max_spds) + 3.2))
    ax2.legend(loc='lower right', fontsize=8.5, frameon=True)

    plt.tight_layout()
    png_path = os.path.join(out_dir, 'aao_sensitivity_analysis.png')
    pdf_path = os.path.join(out_dir, 'aao_sensitivity_analysis.pdf')
    plt.savefig(png_path, dpi=300)
    plt.savefig(pdf_path)
    plt.close()
    print(f'[OUTPUT] Saved sensitivity plots: {png_path} and {pdf_path}')


def main():
    parser = argparse.ArgumentParser(description='PIMSimulator Task #5 AAO Sensitivity & Calibration Suite')
    parser.add_argument('--workers', type=int, default=8, help='Parallel simulation workers (default: 8)')
    args = parser.parse_args()

    sim_dir = os.path.dirname(os.path.abspath(__file__))
    ini_path = os.path.join(sim_dir, 'ini', 'HBM2_samsung_2M_16B_x64.ini')
    out_dir = os.path.join(sim_dir, 'results')
    os.makedirs(out_dir, exist_ok=True)

    ini_params = parse_ini_timings(ini_path)

    print('Running reference baselines (gemv_paper_4kx4k & gemv_pim_act AAO=0)...')
    base_res = run_sim_case(sim_dir, 'PIMKernelFixture.gemv_paper_4kx4k', False, DEFAULT_FACTORS)
    aao0_res = run_sim_case(sim_dir, 'PIMKernelFixture.gemv_pim_act', False, (1.0, 1.0, 1.0, 1.0))

    base_reg = base_res['region_cycles']
    base_tot = base_res['total_cycles']
    aao0_reg = aao0_res['region_cycles']
    print(f"[REF] Baseline: region={base_reg}, total={base_tot}")
    print(f"[REF] AAO=0:    region={aao0_reg} (+{calc_speedup_pct(base_reg, aao0_reg):.2f}%), total={aao0_res['total_cycles']}")

    cases = []
    cases.append(('default_05_06_06_05', 'default', True, DEFAULT_FACTORS))

    for alpha in [1.0, 0.8, 0.6, 0.5, 0.4, 0.35, 0.3, 0.25, 0.2, 0.1, 0.0]:
        cases.append((f'uni_{alpha:.2f}'.replace('.', ''), 'uniform', True, (alpha, alpha, alpha, alpha)))

    # One-at-a-time (OAT) holding remaining parameters at DEFAULT_FACTORS
    oat_defs = [
        ('AAO_TRCD', 0, [0.0, 0.25, 1.0]),
        ('AAO_TRAS', 1, [0.0, 0.25, 1.0]),
        ('AAO_TRC',  2, [0.0, 0.25, 1.0]),
        ('AAO_TRP',  3, [0.0, 0.25, 1.0]),
    ]
    for pname, idx, vals in oat_defs:
        for v in vals:
            facs = list(DEFAULT_FACTORS)
            facs[idx] = v
            cases.append((f'oat_{pname}_{v:.2f}'.replace('.', ''), f'oat_{pname}', True, tuple(facs)))

    print(f'Launching {len(cases)} GEMV PIM-ACT runs across {args.workers} workers...')
    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {
            pool.submit(run_sim_case, sim_dir, 'PIMKernelFixture.gemv_pim_act', aao_en, facs): (cid, grp, aao_en, facs)
            for cid, grp, aao_en, facs in cases
        }
        for fut in as_completed(futs):
            cid, grp, aao_en, facs = futs[fut]
            res = fut.result()
            eff = calc_effective_timings(ini_params, *facs, aao_enabled=aao_en)
            reg_cyc = res['region_cycles']
            tot_cyc = res['total_cycles']
            reg_spd = calc_speedup_pct(base_reg, reg_cyc)
            aao_gain_vs_noaao = calc_speedup_pct(aao0_reg, reg_cyc)
            reanch_spd = calc_speedup_pct(base_reg - 43, reg_cyc)
            whole_spd = calc_speedup_pct(base_tot, tot_cyc)
            gap_pp = reg_spd - PAPER_TARGET_WITH_AAO_PCT

            row = {
                'Case_ID': cid,
                'Sweep_Group': grp,
                'AAO_Enabled': aao_en,
                'AAO_TRCD': facs[0],
                'AAO_TRAS': facs[1],
                'AAO_TRC': facs[2],
                'AAO_TRP': facs[3],
                'eff_tRCD': eff['eff_tRCD'],
                'eff_tRCDW': eff['eff_tRCDW'],
                'eff_tRAS': eff['eff_tRAS'],
                'eff_tRC': eff['eff_tRC'],
                'eff_tRP': eff['eff_tRP'],
                'PIM_ACT_Count': res['num_pim_act'],
                'AAO_Op32_Count': res['aao_op32_count'],
                'Region_Cycles': reg_cyc,
                'Total_Cycles': tot_cyc,
                'Region_Speedup_Pct': f'{reg_spd:.2f}',
                'Reanchored_Speedup_Pct': f'{reanch_spd:.2f}',
                'AAO_Delta_vs_AAO0_Pct': f'{aao_gain_vs_noaao:.2f}',
                'WholeRun_Speedup_Pct': f'{whole_spd:.2f}',
                'Gap_vs_965_pp': f'{gap_pp:+.2f}',
                'FP16_Passed': res['passed'],
            }
            results.append(row)
            print(
                f"  {cid:<24} | eff=({eff['eff_tRCD']:2d},{eff['eff_tRCDW']:2d},{eff['eff_tRAS']:2d},{eff['eff_tRC']:2d},{eff['eff_tRP']:2d}) | "
                f"reg={reg_cyc:5d} (+{reg_spd:5.2f}%, gap={gap_pp:+5.2f}pp) | whole={tot_cyc:5d} (+{whole_spd:.2f}%) | pass={res['passed']}"
            )

    order = {cid: idx for idx, (cid, _, _, _) in enumerate(cases)}
    results.sort(key=lambda r: order.get(r['Case_ID'], 999))

    # Prepend reference rows (Baseline & AAO=0)
    ref_rows = [
        {
            'Case_ID': 'ref_baseline',
            'Sweep_Group': 'reference',
            'AAO_Enabled': False,
            'AAO_TRCD': 1.0, 'AAO_TRAS': 1.0, 'AAO_TRC': 1.0, 'AAO_TRP': 1.0,
            'eff_tRCD': int(ini_params['tRCDRD']),
            'eff_tRCDW': int(ini_params['tRCDWR']),
            'eff_tRAS': int(ini_params['tRAS']),
            'eff_tRC': int(ini_params['tRC']),
            'eff_tRP': int(ini_params['tRP']),
            'PIM_ACT_Count': base_res['num_pim_act'],
            'AAO_Op32_Count': base_res['aao_op32_count'],
            'Region_Cycles': base_reg,
            'Total_Cycles': base_tot,
            'Region_Speedup_Pct': '0.00',
            'Reanchored_Speedup_Pct': '0.00',
            'AAO_Delta_vs_AAO0_Pct': 'N/A',
            'WholeRun_Speedup_Pct': '0.00',
            'Gap_vs_965_pp': 'N/A',
            'FP16_Passed': base_res['passed'],
        },
        {
            'Case_ID': 'ref_pimact_aao0',
            'Sweep_Group': 'reference',
            'AAO_Enabled': False,
            'AAO_TRCD': 1.0, 'AAO_TRAS': 1.0, 'AAO_TRC': 1.0, 'AAO_TRP': 1.0,
            'eff_tRCD': int(ini_params['tRCDRD']) + 1,
            'eff_tRCDW': int(ini_params['tRCDWR']) + 1,
            'eff_tRAS': int(ini_params['tRAS']),
            'eff_tRC': int(ini_params['tRC']),
            'eff_tRP': int(ini_params['tRP']),
            'PIM_ACT_Count': aao0_res['num_pim_act'],
            'AAO_Op32_Count': aao0_res['aao_op32_count'],
            'Region_Cycles': aao0_reg,
            'Total_Cycles': aao0_res['total_cycles'],
            'Region_Speedup_Pct': f'{calc_speedup_pct(base_reg, aao0_reg):.2f}',
            'Reanchored_Speedup_Pct': f'{calc_speedup_pct(base_reg - 43, aao0_reg):.2f}',
            'AAO_Delta_vs_AAO0_Pct': '0.00',
            'WholeRun_Speedup_Pct': f'{calc_speedup_pct(base_tot, aao0_res["total_cycles"]):.2f}',
            'Gap_vs_965_pp': f'{calc_speedup_pct(base_reg, aao0_reg) - PAPER_TARGET_WITH_AAO_PCT:+.2f}',
            'FP16_Passed': aao0_res['passed'],
        },
    ]

    all_rows = ref_rows + results
    sens_csv = os.path.join(out_dir, 'aao_sensitivity_matrix.csv')
    with open(sens_csv, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
        writer.writeheader()
        writer.writerows(all_rows)
    print(f'[OUTPUT] Saved sensitivity matrix: {sens_csv}')

    def_row_obj = next((r for r in results if r['Case_ID'] == 'default_05_06_06_05'), None)
    def_sim_res = {'aao_op32_count': def_row_obj['AAO_Op32_Count'], 'num_pim_act': def_row_obj['PIM_ACT_Count']} if def_row_obj else aao0_res
    cls_rows = build_classification_rows(ini_params, base_res, aao0_res, def_sim_res)
    cls_csv = os.path.join(out_dir, 'aao_parameter_classification.csv')
    with open(cls_csv, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(cls_rows[0].keys()))
        writer.writeheader()
        writer.writerows(cls_rows)
    print(f'[OUTPUT] Saved timing classification table: {cls_csv}')

    generate_plots(results, out_dir, base_reg, aao0_reg)


if __name__ == '__main__':
    main()
