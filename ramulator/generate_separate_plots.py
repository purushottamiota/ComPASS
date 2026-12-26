#!/usr/bin/env python3
"""
Generate Separate High-Resolution Publication Plots for:
1. Baseline Results (baseline_results.png / .pdf)
2. Contribution Results (contribution_results.png / .pdf)
"""

import os
import sys
import csv
import argparse
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

def load_metrics(csv_path):
    data = {}
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            data[row['Key']] = {
                'Policy': row['Policy'],
                'Host_IPC': float(row['Host_IPC']),
                'Host_Slowdown_Pct': float(row['Host_Slowdown_Pct']),
                'Weighted_Speedup': float(row['Weighted_Speedup']),
                'Host_BW_GBps': float(row['Host_BW_GBps']) if row.get('Host_BW_GBps') not in (None, '', 'N/A') else 0.0,
                'PIM_BW_GBps': float(row['PIM_BW_GBps']),
                'Active_PIM_BW_GBps': float(row['Active_PIM_BW_GBps']) if row.get('Active_PIM_BW_GBps') not in (None, '', 'N/A') else float(row['PIM_BW_GBps']),
                'Host_Lat_ns': float(row['Host_Lat_ns']) if row.get('Host_Lat_ns') not in (None, '', 'N/A') else 0.0,
                'PIM_Lat_ns': float(row['PIM_Lat_ns']) if row.get('PIM_Lat_ns') not in (None, '', 'N/A') else 0.0,
                'PREA_Commands': int(row['PREA_Commands']),
                'PIM_Start_Ticks': int(row['PIM_Start_Ticks']) if row.get('PIM_Start_Ticks') not in (None, '', 'N/A') else 0,
                'PIM_Completion': int(row['PIM_Completion']) if row.get('PIM_Completion') not in (None, '', 'N/A') else 0,
                'Completion_Over_Target': float(row['Completion_Over_Target']) if row.get('Completion_Over_Target') not in (None, '', 'N/A') else float(row.get('QoS_Metric', 0.0)),
                'PIM_Slowdown': float(row['PIM_Slowdown']) if row.get('PIM_Slowdown') not in (None, '', 'N/A') else 0.0,
                'Total_Cycles': int(row['Total_Cycles'])
            }
    return data

def plot_baseline(data, out_dir, suite_label='16 SPEC Cores'):
    keys = ['baseline', 'frfcfs', 'batch']
    labels = ['Host Standalone\n(Reference)', 'FR-FCFS\n(Shared Queue)', 'Batch (PAR-BS)\n(batch=64)']
    colors = ['#34495E', '#C0392B', '#D35400']
    
    ipcs = [data[k]['Host_IPC'] for k in keys]
    slowdowns = [data[k]['Host_Slowdown_Pct'] for k in keys]
    preas = [data[k]['PREA_Commands'] for k in keys]
    wspeeds = [data[k]['Weighted_Speedup'] for k in keys]

    plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
    fig, axs = plt.subplots(2, 2, figsize=(13, 9))
    fig.suptitle(f'ComPASS Baseline Evaluation on LPDDR5-6400 ({suite_label} + GEMV)', fontsize=15, fontweight='bold', y=0.98)

    # 1. Host IPC
    ax1 = axs[0, 0]
    bars1 = ax1.bar(labels, ipcs, color=colors, width=0.48, edgecolor='black', linewidth=1.1)
    ax1.set_title('(a) Host Aggregate Instructions Per Cycle (IPC)', fontsize=12, fontweight='bold')
    ax1.set_ylabel('Aggregate IPC [Higher is Better]', fontsize=10)
    ipc_min, ipc_max = min(ipcs), max(ipcs)
    ipc_pad = max(0.3, (ipc_max - ipc_min) * 0.45)
    ax1.set_ylim(max(0.0, ipc_min - ipc_pad), ipc_max + ipc_pad)
    for bar in bars1:
        yval = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2.0, yval + ipc_pad * 0.08, f'{yval:.4f}', ha='center', va='bottom', fontsize=10, fontweight='bold')

    # 2. Host Slowdown
    ax2 = axs[0, 1]
    coexec_labels = labels[1:]
    coexec_slowdown = slowdowns[1:]
    coexec_colors = colors[1:]
    bars2 = ax2.bar(coexec_labels, coexec_slowdown, color=coexec_colors, width=0.45, edgecolor='black', linewidth=1.1)
    ax2.set_title('(b) Host CPU Slowdown vs Standalone (%)', fontsize=12, fontweight='bold')
    ax2.set_ylabel('Slowdown [%] [Lower is Better]', fontsize=10)
    sd_max = max(coexec_slowdown) if coexec_slowdown else 5.0
    sd_min = min(0.0, min(coexec_slowdown)) if coexec_slowdown else 0.0
    ax2.set_ylim(sd_min, max(6.0, sd_max * 1.22))
    ax2.axhline(0, color='gray', linestyle='--', linewidth=0.8)
    for bar in bars2:
        yval = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2.0, yval + max(0.12, sd_max * 0.025), f'{yval:.2f}%', ha='center', va='bottom', fontsize=10, fontweight='bold')

    # 3. PREA Overhead
    ax3 = axs[1, 0]
    bars3 = ax3.bar(labels, preas, color=colors, width=0.48, edgecolor='black', linewidth=1.1)
    ax3.set_title('(c) All-Bank Precharge (PREA) Commands Issued', fontsize=12, fontweight='bold')
    ax3.set_ylabel('Total PREA Count [Lower is Better]', fontsize=10)
    prea_max = max(preas) if preas else 100000
    ax3.set_ylim(0, prea_max * 1.18)
    for bar in bars3:
        yval = bar.get_height()
        ax3.text(bar.get_x() + bar.get_width()/2.0, yval + prea_max * 0.02, f'{yval:,}', ha='center', va='bottom', fontsize=10, fontweight='bold')

    # 4. Weighted Speedup (Fairness)
    ax4 = axs[1, 1]
    bars4 = ax4.bar(labels, wspeeds, color=colors, width=0.48, edgecolor='black', linewidth=1.1)
    ax4.set_title('(d) Weighted Speedup Across 16 Cores (Fairness)', fontsize=12, fontweight='bold')
    ax4.set_ylabel('Weighted Speedup [Higher is Better]', fontsize=10)
    ws_min = min(wspeeds)
    ws_max = max(wspeeds)
    ax4.set_ylim(max(0.0, ws_min - 0.05), max(1.05, ws_max + 0.04))
    for bar in bars4:
        yval = bar.get_height()
        ax4.text(bar.get_x() + bar.get_width()/2.0, yval + 0.005, f'{yval:.4f}x', ha='center', va='bottom', fontsize=10, fontweight='bold')

    plt.tight_layout(rect=[0, 0.02, 1, 0.95])
    plots_dir = os.path.join(out_dir, '_plots')
    os.makedirs(plots_dir, exist_ok=True)
    png_path = os.path.join(plots_dir, 'baseline_results.png')
    pdf_path = os.path.join(plots_dir, 'baseline_results.pdf')
    plt.savefig(png_path, dpi=300)
    plt.savefig(pdf_path)
    plt.close()
    print(f"[OK] Generated: {png_path} and {pdf_path}")

def plot_contribution(data, out_dir, suite_label='16 SPEC Cores'):
    keys = [k for k in ['frfcfs', 'stblc', 'atblc', 'eblc'] if k in data]
    lbl_map = {'frfcfs': 'FR-FCFS\n(Shared Base)', 'stblc': 'ST-BLC\n(Static)', 'atblc': 'AT-BLC\n(Adaptive)', 'eblc': 'E-BLC\n(Lending)'}
    clr_map = {'frfcfs': '#7F8C8D', 'stblc': '#F39C12', 'atblc': '#2980B9', 'eblc': '#27AE60'}
    labels = [lbl_map[k] for k in keys]
    colors = [clr_map[k] for k in keys]
    
    ipcs = [data[k]['Host_IPC'] for k in keys]
    slowdowns = [data[k]['Host_Slowdown_Pct'] for k in keys]
    bws = [data[k]['PIM_BW_GBps'] for k in keys]
    wspeeds = [data[k]['Weighted_Speedup'] for k in keys]

    plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
    fig, axs = plt.subplots(2, 2, figsize=(14, 9.5))
    fig.suptitle(f'ComPASS Contribution Evaluation ({suite_label}): Balancers vs FR-FCFS Baseline', fontsize=15, fontweight='bold', y=0.98)

    # 1. Host Slowdown
    ax1 = axs[0, 0]
    bars1 = ax1.bar(labels, slowdowns, color=colors, width=0.50, edgecolor='black', linewidth=1.1)
    ax1.set_title('(a) Host CPU Slowdown vs Standalone (%)', fontsize=12, fontweight='bold')
    ax1.set_ylabel('Slowdown [%] [Lower is Better]', fontsize=10)
    sd_min, sd_max = min(slowdowns), max(slowdowns)
    sd_span = max(0.5, sd_max - sd_min)
    ax1.set_ylim(max(0.0, sd_min - sd_span * 0.45), sd_max + sd_span * 0.45)
    for bar in bars1:
        yval = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2.0, yval + sd_span * 0.04, f'{yval:.2f}%', ha='center', va='bottom', fontsize=10, fontweight='bold')
    best_sd_idx = int(np.argmin(slowdowns))
    best_sd = slowdowns[best_sd_idx]
    ax1.annotate(f'Lowest Slowdown\n({best_sd:.2f}%)', xy=(best_sd_idx, best_sd),
                 xytext=(max(0, best_sd_idx - 0.55), best_sd + sd_span * 0.30),
                 arrowprops=dict(facecolor='#27AE60', shrink=0.08, width=1.5, headwidth=7),
                 fontsize=9, fontweight='bold', color='#1E8449')

    # 2. Host Aggregate IPC
    ax2 = axs[0, 1]
    bars2 = ax2.bar(labels, ipcs, color=colors, width=0.50, edgecolor='black', linewidth=1.1)
    ax2.set_title('(b) Host Aggregate Instructions Per Cycle (IPC)', fontsize=12, fontweight='bold')
    ax2.set_ylabel('Aggregate IPC [Higher is Better]', fontsize=10)
    ipc_min, ipc_max = min(ipcs), max(ipcs)
    ipc_span = max(0.2, ipc_max - ipc_min)
    ax2.set_ylim(max(0.0, ipc_min - ipc_span * 0.5), ipc_max + ipc_span * 0.45)
    for bar in bars2:
        yval = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2.0, yval + ipc_span * 0.04, f'{yval:.4f}', ha='center', va='bottom', fontsize=10, fontweight='bold')

    # 3. PIM Memory Bandwidth (GB/s)
    ax3 = axs[1, 0]
    bars3 = ax3.bar(labels, bws, color=colors, width=0.50, edgecolor='black', linewidth=1.1)
    ax3.set_title('(c) PIM Memory Bandwidth (GB/s)', fontsize=12, fontweight='bold')
    ax3.set_ylabel('Throughput [GB/s] [Higher is Better]', fontsize=10)
    bw_min, bw_max = min(bws), max(bws)
    ax3.set_ylim(max(0.0, bw_min - 0.35), bw_max + 0.25)
    for bar in bars3:
        yval = bar.get_height()
        ax3.text(bar.get_x() + bar.get_width()/2.0, yval + 0.015, f'{yval:.2f} GB/s', ha='center', va='bottom', fontsize=10, fontweight='bold')

    # 4. Weighted Speedup (Fairness across Cores)
    ax4 = axs[1, 1]
    bars4 = ax4.bar(labels, wspeeds, color=colors, width=0.50, edgecolor='black', linewidth=1.1)
    ax4.set_title('(d) Weighted Speedup Across 16 Cores (Fairness)', fontsize=12, fontweight='bold')
    ax4.set_ylabel('Weighted Speedup [Higher is Better]', fontsize=10)
    ws_min, ws_max = min(wspeeds), max(wspeeds)
    ws_span = max(0.01, ws_max - ws_min)
    ax4.set_ylim(max(0.0, ws_min - ws_span * 0.8), min(1.05, ws_max + ws_span * 0.8))
    for bar in bars4:
        yval = bar.get_height()
        ax4.text(bar.get_x() + bar.get_width()/2.0, yval + ws_span * 0.06, f'{yval:.4f}x', ha='center', va='bottom', fontsize=10, fontweight='bold')

    plt.tight_layout(rect=[0, 0.02, 1, 0.95])
    plots_dir = os.path.join(out_dir, '_plots')
    os.makedirs(plots_dir, exist_ok=True)
    png_path = os.path.join(plots_dir, 'contribution_results.png')
    pdf_path = os.path.join(plots_dir, 'contribution_results.pdf')
    plt.savefig(png_path, dpi=300)
    plt.savefig(pdf_path)
    plt.close()
    print(f"[OK] Generated: {png_path} and {pdf_path}")

def main():
    parser = argparse.ArgumentParser(description='Generate separate Baseline and Contribution plots')
    parser.add_argument('pos_out_dir', nargs='?', default=None, help='Optional results directory')
    parser.add_argument('--out-dir', default=None, help='Results directory containing compass_evaluation_metrics.csv')
    parser.add_argument('--label', default=None, help='Suite label for plot title')
    args = parser.parse_args()

    base_dir = os.path.dirname(os.path.abspath(__file__))
    chosen = args.out_dir or args.pos_out_dir
    if chosen:
        results_dir = chosen if os.path.isabs(chosen) else os.path.join(base_dir, chosen)
    else:
        results_dir = os.path.join(base_dir, 'results', 'seed0', 'spec2006', 'target2.15')

    suite_label = args.label or ('SPEC CPU2026' if 'spec2026' in results_dir.lower() else '16 SPEC Cores')
    sub_csv = os.path.join(results_dir, '_csvs', 'compass_evaluation_metrics.csv')
    csv_path = sub_csv if os.path.exists(sub_csv) else os.path.join(results_dir, 'compass_evaluation_metrics.csv')
    data = load_metrics(csv_path)
    
    plot_baseline(data, results_dir, suite_label=suite_label)
    plot_contribution(data, results_dir, suite_label=suite_label)

if __name__ == '__main__':
    main()
