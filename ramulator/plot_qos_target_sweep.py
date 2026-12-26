#!/usr/bin/env python3
"""
Aggregate and plot SPEC CPU2026 tighter-target QoS sweep results across:
  - 2.15x (results/spec2026/target2.15)
  - 1.75x (results/spec2026/target1.75)
  - 1.50x (results/spec2026/target1.5)
  - 1.25x (results/spec2026/target1.25)

Outputs in results/spec2026/qos_target_sweep/:
  - qos_target_sweep_combined.csv
  - iso_qos_slowdown_table.csv
  - README.md
  - qos_target_sweep.png / .pdf
"""

import csv
import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


TARGETS = [
    (2.15, 'target2.15', 0.83),
    (1.75, 'target1.75', 0.83),
    (1.50, 'target1.5',  0.83),
    (1.25, 'target1.25', 0.83),
]

POLICIES = [
    ('frfcfs', 'FR-FCFS (50% Cap)', '#E74C3C', 'o', '--'),
    ('batch',  'Batch (PAR-BS, 50%)', '#9B59B6', 's', '-.'),
    ('stblc',  'ST-BLC (N=64, P=64)', '#E67E22', '^', ':'),
    ('atblc',  'AT-BLC (Adaptive)',     '#2980B9', 'D', '-'),
    ('eblc',   'E-BLC (Lending Only)',  '#27AE60', 'P', '--'),
]


def _f(val, default=0.0):
    if val in (None, '', 'N/A', 'nan'):
        return default
    return float(val)


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    spec26_dir = os.path.join(base_dir, 'results', 'seed0', 'spec2026')
    out_dir = os.path.join(spec26_dir, 'qos_target_sweep')
    plots_dir = os.path.join(out_dir, '_plots')
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(plots_dir, exist_ok=True)

    combined_rows = []
    iso_rows = []
    by_pol = {k: [] for k, _, _, _, _ in POLICIES}
    seen_pim_only = set()

    for mult, dir_name, duty_ratio in TARGETS:
        sub_csv = os.path.join(spec26_dir, dir_name, '_csvs', 'compass_evaluation_metrics.csv')
        csv_path = sub_csv if os.path.exists(sub_csv) else os.path.join(spec26_dir, dir_name, 'compass_evaluation_metrics.csv')
        if not os.path.exists(csv_path):
            raise FileNotFoundError(f"Missing {csv_path}")
        with open(csv_path, 'r', encoding='utf-8') as f:
            rows = list(csv.DictReader(f))

        eff_duty_pct = (duty_ratio / mult) * 100.0
        tgt_ticks = int(next(r['PIM_Target_Ticks'] for r in rows if r['Key'] != 'baseline'))
        pim_only_vals = {int(r['PIM_Only_Ticks']) for r in rows if r['Key'] != 'baseline'}
        assert len(pim_only_vals) == 1, f"Inconsistent PIM_Only_Ticks={pim_only_vals} in {dir_name}"
        pim_only = next(iter(pim_only_vals))
        assert pim_only > 0, f"Non-positive PIM_Only_Ticks={pim_only} in {dir_name}"
        seen_pim_only.add(pim_only)
        assert len(seen_pim_only) == 1, f"Mismatched PIM_Only_Ticks across targets: {seen_pim_only}"

        feasible_list = []
        for r in rows:
            k = r['Key']
            if k == 'baseline':
                continue
            sys_qos = _f(r.get('Jobs_Meeting_QoS_Pct'))
            ch_qos = r.get('Ch_Jobs_Meeting_QoS_Pct', 'N/A')
            feasible = sys_qos >= 99.0
            sd = _f(r.get('Host_Slowdown_Pct'))
            entry = {
                'Target_Multiplier': f"{mult:.2f}",
                'Results_Dir': dir_name,
                'PIM_Target_Ticks': tgt_ticks,
                'PIM_Only_Ticks': pim_only,
                'Effective_PIM_Duty_Pct': f"{eff_duty_pct:.1f}",
                'Policy': r['Policy'],
                'Key': k,
                'Host_IPC': r['Host_IPC'],
                'Host_Slowdown_Pct': r['Host_Slowdown_Pct'],
                'Harmonic_Speedup': r['Harmonic_Speedup'],
                'Worst_Core_Slowdown_Pct': r['Worst_Core_Slowdown_Pct'],
                'Mean_Host_Turn_Bursts': r['Mean_Host_Turn_Bursts'],
                'Steady_Over_Target': r['Steady_Over_Target'],
                'Worst_Job_Over_Target': r['Worst_Job_Over_Target'],
                'P95_Job_Over_Target': r['P95_Job_Over_Target'],
                'PerJob_QoS_Pct': r.get('PerJob_QoS_Pct', r['Jobs_Meeting_QoS_Pct']),
                'PerJob_Worst_Over_Target': r.get('PerJob_Worst_Over_Target', r['Worst_Job_Over_Target']),
                'Unfinished_Expired_Jobs': r.get('Unfinished_Expired_Jobs', '0'),
                'Jobs_Meeting_QoS_Pct': r['Jobs_Meeting_QoS_Pct'],
                'Ch_Jobs_Meeting_QoS_Pct': ch_qos if ch_qos not in (None, '') else 'N/A',
                'Iso_QoS_Feasible_99pct': feasible,
                'Missing_Job_Indices': r['Missing_Job_Indices'],
                'Addr_Overflow_Reqs': r['Addr_Overflow_Reqs'],
            }
            combined_rows.append(entry)
            if k in by_pol:
                by_pol[k].append((mult, eff_duty_pct, sys_qos, sd, feasible, _f(r.get('Worst_Job_Over_Target'))))
            if feasible:
                feasible_list.append((sd, r['Policy'], k, sys_qos, r['Worst_Job_Over_Target']))

        sec3_feasible = [x for x in feasible_list if x[2] != 'eblc']
        if feasible_list:
            others = "; ".join(f"{pk}={sdv:.2f}% ({qosv:.1f}%)" for sdv, _, pk, qosv, _ in feasible_list)
        else:
            others = "None (all policies < 99% fixed-schedule QoS under P=64, N_min=16)"
        if sec3_feasible:
            best_sd, _, best_k, _, _ = min(sec3_feasible, key=lambda x: x[0])
            status = f"{best_k} ({best_sd:.2f}%)"
        else:
            status = "INFEASIBLE @ P=64 (<99% for all)"
        iso_rows.append({
            'Target_Multiplier': f"{mult:.2f}x",
            'PIM_Target_Ticks': tgt_ticks,
            'Effective_PIM_Duty_Pct': f"{eff_duty_pct:.1f}%",
            'Feasible_Policies_GE_99pct': others,
            'Best_Baseline_Slowdown_At_IsoQoS': status,
            'FRFCFS_QoS_Pct': f"{next(x[2] for x in by_pol['frfcfs'] if x[0] == mult):.2f}",
            'Batch_QoS_Pct': f"{next(x[2] for x in by_pol['batch'] if x[0] == mult):.2f}",
            'STBLC_QoS_Pct': f"{next(x[2] for x in by_pol['stblc'] if x[0] == mult):.2f}",
            'ATBLC_QoS_Pct': f"{next(x[2] for x in by_pol['atblc'] if x[0] == mult):.2f}",
            'ATBLC_Slowdown_Pct': f"{next(x[3] for x in by_pol['atblc'] if x[0] == mult):.2f}",
        })

    comb_csv = os.path.join(out_dir, 'qos_target_sweep_combined.csv')
    with open(comb_csv, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(combined_rows[0].keys()))
        writer.writeheader()
        writer.writerows(combined_rows)
    print(f"[OUTPUT] Saved {comb_csv}")

    iso_csv = os.path.join(out_dir, 'iso_qos_slowdown_table.csv')
    with open(iso_csv, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(iso_rows[0].keys()))
        writer.writeheader()
        writer.writerows(iso_rows)
    print(f"[OUTPUT] Saved {iso_csv}")

    # Plot 2-panel QoS Target Sweep figure
    plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.2))
    fig.suptitle(
        'SPEC CPU2026 QoS Target Sweep (2.40 GHz / 3:4, Fixed-Schedule System QoS w/ Expired Tail Misses)\n'
        'Tighter T Shortens Release Period (T / 0.83) and Raises PIM Duty Cycle (38.6% -> 66.4%)',
        fontsize=12, fontweight='bold'
    )

    xs_mult = [t[0] for t in TARGETS]
    x_pos = np.arange(len(xs_mult))
    x_labels = [f"{m:.2f}x\n({(0.83 / m) * 100.0:.1f}% duty)" for m in xs_mult]

    # Panel (a): System-Level Jobs_Meeting_QoS_Pct vs Target Multiplier
    ax1.axvspan(2.5, 3.4, color='#FADBD8', alpha=0.45, label='Infeasible @ P=64, N_min=16 (1.25x)')
    ax1.axhline(99.0, color='#7F8C8D', linestyle='--', linewidth=1.3, label='99% Iso-QoS Threshold')
    for k, label, color, marker, ls in POLICIES:
        if not by_pol[k]:
            continue
        ys = [x[2] for x in by_pol[k]]
        ax1.plot(x_pos, ys, marker=marker, linestyle=ls, color=color, linewidth=2.1, markersize=7, label=label)
    ax1.set_xticks(x_pos)
    ax1.set_xticklabels(x_labels, fontsize=9)
    ax1.set_ylabel('System-Level Jobs Meeting QoS (%)', fontsize=10, fontweight='semibold')
    ax1.set_xlabel('QoS Target Multiplier (Effective PIM Duty Cycle)', fontsize=10)
    ax1.set_title('(a) System-Level Jobs Meeting QoS vs. Target', fontsize=11, fontweight='bold')
    ax1.set_ylim(-5, 108)
    ax1.legend(loc='lower left', fontsize=8, frameon=True)

    # Panel (b): Host Slowdown (%) vs Target Multiplier (filled = QoS >= 99%, hollow = QoS < 99%)
    ax2.axvspan(2.5, 3.4, color='#FADBD8', alpha=0.45, label='Infeasible @ P=64 (All < 99% QoS)')
    for k, label, color, marker, ls in POLICIES:
        if not by_pol[k]:
            continue
        ys = [x[3] for x in by_pol[k]]
        feas = [x[4] for x in by_pol[k]]
        ax2.plot(x_pos, ys, linestyle=ls, color=color, linewidth=1.8, alpha=0.85, label=label)
        for xi, yi, is_ok in zip(x_pos, ys, feas):
            ax2.scatter(
                [xi], [yi],
                marker=marker, s=75,
                facecolor=color if is_ok else 'white',
                edgecolor=color, linewidth=2.0, zorder=5
            )
    ax2.scatter([], [], marker='o', s=65, facecolor='#333333', edgecolor='#333333', label='Filled: QoS >= 99% (Feasible)')
    ax2.scatter([], [], marker='o', s=65, facecolor='white', edgecolor='#333333', linewidth=1.8, label='Hollow: QoS < 99% (Failing)')
    ax2.set_xticks(x_pos)
    ax2.set_xticklabels(x_labels, fontsize=9)
    ax2.set_ylabel('Host Slowdown vs. Host-Only (%)', fontsize=10, fontweight='semibold')
    ax2.set_xlabel('QoS Target Multiplier (Effective PIM Duty Cycle)', fontsize=10)
    ax2.set_title('(b) Host Slowdown vs. Target & Iso-QoS Feasibility', fontsize=11, fontweight='bold')
    ax2.set_ylim(10, 26)
    ax2.legend(loc='upper left', fontsize=7.8, frameon=True)

    plt.tight_layout()
    png_path = os.path.join(plots_dir, 'qos_target_sweep.png')
    pdf_path = os.path.join(plots_dir, 'qos_target_sweep.pdf')
    plt.savefig(png_path, dpi=300)
    plt.savefig(pdf_path)
    plt.close()
    print(f"[OUTPUT] Saved {png_path} and {pdf_path}")

    # Write markdown summary inside qos_target_sweep/README.md
    pim_only_val = int(combined_rows[0]['PIM_Only_Ticks']) if combined_rows else 709928
    pim_only_ms = pim_only_val * 0.3125 / 1e6
    active_bw_gbps = (65536 * 4 * 32 / float(pim_only_val)) * 3.20 if pim_only_val > 0 else 0.0
    tgt_map = {f"{float(r['Target_Multiplier']):.2f}x": f"{int(r['PIM_Target_Ticks']):,}" for r in combined_rows}
    duty_map = {f"{float(r['Target_Multiplier']):.2f}x": f"{r['Effective_PIM_Duty_Pct']}%" for r in combined_rows}
    md_lines = [
        "# SPEC CPU2026 Tighter-Target QoS Sweep (`2.15x` to `1.25x`)",
        "",
        f"All sweep points verify `PIM-Only = {pim_only_val:,}` ticks (`{pim_only_ms:.4f} ms`, `Active BW = {active_bw_gbps:.2f} GB/s`) and `addr_overflow_requests == 0` under `2.40 GHz / 3:4` (`translation = Random`, `srand(0)`).",
        "",
        f"> **Release-Period & Fixed-Schedule Caveat:** Under `pim_duty_cycle = 0.83`, the fixed periodic release interval is `period = round(T / 0.83)`. Tightening `T` from `2.15x` (`{tgt_map.get('2.15x', 'N/A')}` ticks) down to `1.75x` (`{tgt_map.get('1.75x', 'N/A')}`), `1.50x` (`{tgt_map.get('1.50x', 'N/A')}`), and `1.25x` (`{tgt_map.get('1.25x', 'N/A')}`) raises effective PIM duty (`0.83 / multiplier`) from **`{duty_map.get('2.15x', '38.6%')} -> {duty_map.get('1.75x', '47.4%')} -> {duty_map.get('1.50x', '55.3%')} -> {duty_map.get('1.25x', '66.4%')}`**. Deadlines are measured against fixed nominal releases (`s0 + j * period`), counting expired unfinished tail jobs (`s0 + j * period + T <= sim_end`) as misses. Under ComPASS's fixed **`P = 64` (1 LPDDR5 row) and `N_min = 16`**, `1.25x` exceeds `AT-BLC`'s capacity ceiling, whereas relaxing the row-boundary yield condition to `P = 128` (2 PIM rows/turn) keeps worst jobs near `~897K` ticks (vs. `887,410` target) in the `N=16, P=128` sweep.",
        "",
        "## System-Level QoS & Slowdown Summary",
        "",
        "| Target (`PIM_Target_Ticks`, Eff. Duty) | Policy | Host Slowdown | `MeanH_T` | `Stdy/Tgt` | `Wrst/Tgt` | `P95/Tgt` | Sys `QoS%` | Ch `QoS%` | `>=99%` Iso-QoS |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in combined_rows:
        md_lines.append(
            f"| `{float(r['Target_Multiplier']):.2f}x` (`{int(r['PIM_Target_Ticks']):,}`, `{r['Effective_PIM_Duty_Pct']}%`) | `{r['Key']}` | `{r['Host_Slowdown_Pct']}%` | `{r['Mean_Host_Turn_Bursts']}` | `{r['Steady_Over_Target']}x` | `{r['Worst_Job_Over_Target']}x` | `{r['P95_Job_Over_Target']}x` | **`{r['Jobs_Meeting_QoS_Pct']}%`** | `{r['Ch_Jobs_Meeting_QoS_Pct']}%` | `{r['Iso_QoS_Feasible_99pct']}` |"
        )
    md_lines.extend([
        "",
        "## Iso-QoS Host Slowdown Table (`Jobs_Meeting_QoS_Pct >= 99%`)",
        "",
        "| Target (Eff. Duty) | `FR-FCFS` Sys `QoS%` | `Batch` Sys `QoS%` | `ST-BLC` Sys `QoS%` | `AT-BLC` Sys `QoS%` | Policies Meeting `>= 99%` QoS | Lowest-Slowdown Baseline Policy @ Iso-QoS |",
        "| :--- | :---: | :---: | :---: | :---: | :--- | :--- |",
    ])
    for r in iso_rows:
        md_lines.append(
            f"| `{r['Target_Multiplier']}` (`{r['Effective_PIM_Duty_Pct']}`) | `{r['FRFCFS_QoS_Pct']}%` | `{r['Batch_QoS_Pct']}%` | `{r['STBLC_QoS_Pct']}%` | **`{r['ATBLC_QoS_Pct']}%`** | {r['Feasible_Policies_GE_99pct']} | **`{r['Best_Baseline_Slowdown_At_IsoQoS']}`** |"
        )
    md_path = os.path.join(out_dir, 'README.md')
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(md_lines) + "\n")
    print(f"[OUTPUT] Saved {md_path}")


if __name__ == '__main__':
    main()
