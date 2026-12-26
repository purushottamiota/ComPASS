#!/usr/bin/env python3
"""
ComPASS 2D Parameter Sweep & Sensitivity Analysis
Reproduces Figure 10-11 style sweeps and performs a full 2D sweep over (N, P):
  1. 2D (N, P) Sweep: N in [16, 32, 64, 96, 128] x P in [16, 32, 64, 96, 128]
     across ST-BLC and AT-BLC (ComPASS baseline policies; 50 configurations)
  2. 1D N:P Ratio Slice (P=64): Extracted directly from the 2D sweep

Outputs:
  - results/parameter_sweep_2d_np.csv
  - results/parameter_sweep_np_ratio.csv
  - results/parameter_sweep_2d_heatmap.png & .pdf
  - results/fig10_parameter_sweep.png & .pdf
"""

import os
import sys
import glob
import argparse
import shutil
import subprocess
import csv
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from evaluate_policies import (
    read_cfg_value,
    read_cfg_clock,
    print_clock_banner,
    parse_stats,
    analyze_run,
    create_config,
    build_trace_mixes,
    _calc_percentile,
    _format_missing_jobs,
)


def create_sweep_config(base_cfg_path, out_cfg_path, policy, pim_work, target_time, n_limit, p_limit,
                        blc_step=8, blc_lambda=0.01, cpu_tick=None, mem_tick=None, pim_scope=None,
                        expected_limit_insts=None):
    create_config(
        base_cfg_path,
        out_cfg_path,
        pim=True,
        policy=policy,
        pim_work=pim_work,
        target_time=target_time,
        blc_lambda=blc_lambda,
        pim_only=False,
        n_limit=n_limit,
        p_limit=p_limit,
        blc_step=blc_step,
        cpu_tick=cpu_tick,
        mem_tick=mem_tick,
        pim_scope=pim_scope,
        expected_limit_insts=expected_limit_insts,
    )


def run_single_point(task):
    (pol, n_val, p_val, b_step, b_lam, pim_work, target_time, pim_only_completion,
     base_cfg, configs_dir, results_dir, exec_bin, mixes, work_cwd, cfg_prefix,
     cpu_tick, mem_tick, pim_scope, expected_insts) = task
    lam_tag = f"{b_lam:g}".replace('.', 'p')
    cfg_name = f"{cfg_prefix}sweep_{pol}_N{n_val}_P{p_val}_d{b_step}_l{lam_tag}.cfg"
    cfg_path = os.path.join(configs_dir, cfg_name)

    create_sweep_config(
        base_cfg, cfg_path, pol,
        pim_work=pim_work, target_time=target_time,
        n_limit=n_val, p_limit=p_val, blc_step=b_step, blc_lambda=b_lam,
        cpu_tick=cpu_tick, mem_tick=mem_tick, pim_scope=pim_scope,
        expected_limit_insts=expected_insts,
    )

    run_clk = read_cfg_clock(cfg_path)
    num_channels = run_clk['channels']
    mix_metrics = []

    for m_idx, mix_traces in enumerate(mixes):
        mix_tag = f"_mix{m_idx}" if len(mixes) > 1 else ""
        stats_name = f"sweep_{pol}_N{n_val}_P{p_val}_d{b_step}_l{lam_tag}{mix_tag}.stats"
        stats_dir = os.path.join(results_dir, "_stats")
        os.makedirs(stats_dir, exist_ok=True)
        stats_path = os.path.join(stats_dir, stats_name)

        task_cwd = tempfile.mkdtemp(prefix=f"swp_{pol}_N{n_val}_P{p_val}_m{m_idx}_")
        try:
            os.makedirs(os.path.join(task_cwd, "results"), exist_ok=True)
            cmd = [exec_bin, cfg_path, "--mode=cpu", "--stats", stats_path,
                   "--n-limit", str(n_val), "--p-limit", str(p_val),
                   "--blc-step", str(b_step), "--blc-lambda", str(b_lam)] + mix_traces
            ret = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=task_cwd)
            if ret.returncode != 0:
                return (pol, n_val, p_val, b_step, b_lam, None, ret.stdout)

            stats = parse_stats(stats_path)
            job_log_paths = [os.path.join(task_cwd, "results", f"pim_jobs_ch{c}.csv") for c in range(num_channels)]
            m = analyze_run(
                stats,
                target_time=target_time,
                num_cores=len(mix_traces),
                num_channels=num_channels,
                tck_ns=run_clk['tck_ns'],
                pim_only_completion=pim_only_completion,
                pim_work=pim_work,
                host_line_bursts=run_clk.get('host_line_bursts', 2),
                job_log_paths=job_log_paths,
                pim_duty_cycle=run_clk.get('pim_duty_cycle', 0.83),
                pim_streaming=run_clk.get('pim_streaming', True),
            )
            mix_metrics.append(m)
        finally:
            shutil.rmtree(task_cwd, ignore_errors=True)

    num_mixes = float(len(mix_metrics))
    avg = lambda k: sum(x[k] for x in mix_metrics) / num_mixes
    pim_slow_vals = [x['pim_slowdown'] for x in mix_metrics if x['pim_slowdown'] is not None]
    pim_slow_avg = (sum(pim_slow_vals) / float(len(pim_slow_vals))) if pim_slow_vals else None

    pooled_sched = [
        (m_idx, j_id, sd, comp)
        for m_idx, x in enumerate(mix_metrics)
        for (j_id, _, sd, comp) in x.get('sched_job_entries', [])
    ]
    pooled_exec = [
        (m_idx, j_id, d)
        for m_idx, x in enumerate(mix_metrics)
        for (j_id, d) in x.get('completed_job_durs', [])
    ]
    pooled_ch_durs = [d for x in mix_metrics for d in x.get('ch_sched_durs', [])]

    comp_over_tgt = max(x['completion_over_target'] for x in mix_metrics)
    if pooled_sched and target_time > 0:
        met_cnt = sum(1 for _, _, sd, comp in pooled_sched if comp and sd <= target_time)
        jobs_qos_pct = 100.0 * met_cnt / float(len(pooled_sched))
        worst_job_tgt = max(sd for _, _, sd, _ in pooled_sched) / float(target_time)
        p95_job_tgt = _calc_percentile(sorted(sd / float(target_time) for _, _, sd, _ in pooled_sched), 95.0)
        missing_jobs_str = _format_missing_jobs(pooled_sched, target_time, len(mix_metrics))
    else:
        jobs_qos_pct = avg('jobs_meeting_qos_pct')
        worst_job_tgt = max(x['worst_job_over_target'] for x in mix_metrics)
        p95_job_tgt = max(x['p95_job_over_target'] for x in mix_metrics)
        missing_jobs_str = "none"

    ch_jobs_qos_pct = (
        (100.0 * sum(1 for d in pooled_ch_durs if d <= target_time) / float(len(pooled_ch_durs)))
        if (pooled_ch_durs and target_time > 0) else None
    )
    perjob_qos_pct = (
        (100.0 * sum(1 for _, _, d in pooled_exec if d <= target_time) / float(len(pooled_exec)))
        if (pooled_exec and target_time > 0) else avg('perjob_qos_pct')
    )
    perjob_worst_tgt = (
        (max(d for _, _, d in pooled_exec) / float(target_time))
        if (pooled_exec and target_time > 0) else max(x['perjob_worst_over_target'] for x in mix_metrics)
    )
    unfinished_exp_total = sum(1 for _, _, _, comp in pooled_sched if not comp) if pooled_sched else sum(x['unfinished_expired_count'] for x in mix_metrics)
    deadline_miss = any(x['deadline_miss'] for x in mix_metrics)

    row = {
        'Policy': pol,
        'N': n_val,
        'P': p_val,
        'd': b_step,
        'lambda': f"{b_lam:g}",
        'NP_Ratio': f"{n_val}:{p_val}",
        'Host_IPC': f"{avg('agg_ipc'):.4f}",
        'Host_BW_GBps': f"{avg('host_bw_gbps'):.3f}",
        'Win_Host_BW_GBps': f"{avg('win_host_bw_gbps'):.3f}",
        'PIM_BW_GBps': f"{avg('pim_bw_gbps'):.3f}",
        'Active_PIM_BW_GBps': f"{avg('active_pim_bw_gbps'):.3f}",
        'Host_Lat_ns': f"{avg('host_lat_ns'):.2f}",
        'PIM_Lat_ns': f"{avg('pim_lat_ns'):.2f}",
        'PIM_Exec_Lat_ns': f"{avg('pim_exec_lat_ns'):.2f}",
        'ACTs_Per_Host_Line': f"{avg('acts_per_host_line'):.3f}",
        'Host_Burst_Hit_Rate_Pct': f"{avg('host_burst_hit_rate'):.2f}",
        'PIM_Hit_Rate_Pct': f"{avg('pim_hit_rate'):.2f}",
        'PREA_Count': int(round(avg('total_preas'))),
        'PIM_Row_PREAs': int(round(avg('total_pim_row_preas'))),
        'Refresh_PREAs': int(round(avg('total_refresh_preas'))),
        'Mode_PREAs_Per_Job': f"{avg('mode_preas_per_job'):.1f}",
        'Total_PREAs_Per_Job': f"{avg('total_preas_per_job'):.1f}",
        'PREA_Stall_Cycles': int(round(avg('total_prea_stalls'))),
        'Mean_Host_Turn_Bursts': f"{avg('mean_host_turn_bursts'):.2f}",
        'Mean_Host_Turn_Lines': f"{avg('mean_host_turn_lines'):.2f}",
        'Mean_PIM_Turn_Reqs': f"{avg('mean_pim_turn_reqs'):.2f}",
        'Ch_PIM_Comp_StdDev_Ticks': f"{avg('ch_pim_std_ticks'):.1f}",
        'PIM_Start_Ticks': int(round(avg('pim_start'))),
        'PIM_Completion': int(round(avg('pim_completion'))),
        'PIM_Steady_Ticks': int(round(avg('pim_steady_ticks'))),
        'PIM_Max_Job_Ticks': max(x['pim_max_job_ticks'] for x in mix_metrics),
        'PIM_Target_Ticks': target_time,
        'Completion_Over_Target': f"{comp_over_tgt:.4f}",
        'Steady_Over_Target': f"{avg('steady_over_target'):.4f}",
        'Jobs_Meeting_QoS_Pct': f"{jobs_qos_pct:.1f}",
        'Ch_Jobs_Meeting_QoS_Pct': f"{ch_jobs_qos_pct:.1f}" if ch_jobs_qos_pct is not None else "N/A",
        'Worst_Job_Over_Target': f"{worst_job_tgt:.4f}",
        'P95_Job_Over_Target': f"{p95_job_tgt:.4f}",
        'Unfinished_Expired_Jobs': unfinished_exp_total,
        'PerJob_QoS_Pct': f"{perjob_qos_pct:.1f}",
        'PerJob_Worst_Over_Target': f"{perjob_worst_tgt:.4f}",
        'Missing_Job_Indices': missing_jobs_str,
        'Addr_Overflow_Reqs': max(x['addr_overflow_requests'] for x in mix_metrics),
        'Deadline_Miss': deadline_miss,
        'PIM_Slowdown': f"{pim_slow_avg:.4f}" if pim_slow_avg is not None else "N/A",
        'Cycles': int(round(avg('cpu_cycles'))),
        'DRAM_Cycles': int(round(avg('dram_cycles'))),
        'Host_Reqs': int(round(avg('host_reqs'))),
        'PIM_Reqs': int(round(avg('pim_reqs'))),
    }
    return (pol, n_val, p_val, b_step, b_lam, row, "")


def plot_1d_slice(sweep_rows, n_values, p_fixed, policies, results_dir):
    plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle(f'Figure 10-11 Reproduction: N:P Turn Ratio Sweep & Policy Comparison (P={p_fixed})', fontsize=13, fontweight='bold')

    markers = {'ST_BLC': 'o-', 'AT_BLC': 's--', 'E_BLC': '^:'}
    colors = {'ST_BLC': '#E67E22', 'AT_BLC': '#2980B9', 'E_BLC': '#27AE60'}
    labels = {'ST_BLC': 'ST-BLC (Static Turn)', 'AT_BLC': 'AT-BLC (Adaptive)', 'E_BLC': 'E-BLC (Elastic)'}

    for pol in policies:
        pol_rows = sorted([r for r in sweep_rows if r['Policy'] == pol and int(r['P']) == p_fixed], key=lambda x: int(x['N']))
        if not pol_rows:
            continue
        xs = [int(r['N']) for r in pol_rows]
        ipcs = [float(r['Host_IPC']) for r in pol_rows]
        bws = [float(r['PIM_BW_GBps']) for r in pol_rows]

        ax1.plot(xs, ipcs, markers[pol], color=colors[pol], label=labels[pol], linewidth=2.0, markersize=7)
        ax2.plot(xs, bws, markers[pol], color=colors[pol], label=labels[pol], linewidth=2.0, markersize=7)

    ax1.set_title('(a) Host Aggregate IPC vs. Host Turn Quota $N$', fontsize=11, fontweight='bold')
    ax1.set_xlabel('Host Quota $N$ (Turn Slots)', fontsize=10)
    ax1.set_ylabel('Host Aggregate IPC', fontsize=10)
    ax1.set_xticks(n_values)
    ax1.legend(loc='best', frameon=True)

    ax2.set_title('(b) PIM Effective Bandwidth vs. Host Turn Quota $N$', fontsize=11, fontweight='bold')
    ax2.set_xlabel('Host Quota $N$ (Turn Slots)', fontsize=10)
    ax2.set_ylabel('PIM Bandwidth (GB/s)', fontsize=10)
    ax2.set_xticks(n_values)
    ax2.legend(loc='best', frameon=True)

    plt.tight_layout()
    out_fig_png = os.path.join(results_dir, '_plots', 'fig10_parameter_sweep.png')
    out_fig_pdf = os.path.join(results_dir, '_plots', 'fig10_parameter_sweep.pdf')
    os.makedirs(os.path.dirname(out_fig_png), exist_ok=True)
    plt.savefig(out_fig_png, dpi=300)
    plt.savefig(out_fig_pdf)
    plt.close()
    print(f"[SUCCESS] Saved 1D sweep figures: {out_fig_png} and {out_fig_pdf}")


def plot_2d_heatmaps(sweep_rows, n_values, p_values, policies, results_dir):
    plt.style.use('default')
    fig, axes = plt.subplots(2, len(policies), figsize=(16, 9.5), constrained_layout=True)
    fig.suptitle('2D Parameter Sweep over Host Quota ($N$) and PIM Quota ($P$)', fontsize=14, fontweight='bold')

    titles = {
        'ST_BLC': 'ST-BLC (Static Turn)',
        'AT_BLC': 'AT-BLC (Adaptive Turn)',
        'E_BLC': 'E-BLC (Elastic)'
    }

    ipc_mats = {}
    bw_mats = {}
    for pol in policies:
        ipc_mat = np.zeros((len(p_values), len(n_values)))
        bw_mat = np.zeros((len(p_values), len(n_values)))
        lookup = {(int(r['N']), int(r['P'])): r for r in sweep_rows if r['Policy'] == pol}
        for i, p_val in enumerate(p_values):
            for j, n_val in enumerate(n_values):
                row = lookup.get((n_val, p_val))
                if row:
                    ipc_mat[i, j] = float(row['Host_IPC'])
                    bw_mat[i, j] = float(row['PIM_BW_GBps'])
        ipc_mats[pol] = ipc_mat
        bw_mats[pol] = bw_mat

    ipc_vmin = min(m.min() for m in ipc_mats.values())
    ipc_vmax = max(m.max() for m in ipc_mats.values())
    bw_vmin = min(m.min() for m in bw_mats.values())
    bw_vmax = max(m.max() for m in bw_mats.values())

    for col_idx, pol in enumerate(policies):
        # Row 0: Host IPC
        ax_ipc = axes[0, col_idx]
        mat_ipc = ipc_mats[pol]
        im1 = ax_ipc.imshow(mat_ipc, origin='lower', cmap='YlGnBu', vmin=ipc_vmin, vmax=ipc_vmax, aspect='auto')
        ax_ipc.set_title(f'{titles[pol]}\nHost Aggregate IPC', fontsize=11, fontweight='bold')
        ax_ipc.set_xticks(range(len(n_values)))
        ax_ipc.set_xticklabels(n_values)
        ax_ipc.set_yticks(range(len(p_values)))
        ax_ipc.set_yticklabels(p_values)
        ax_ipc.set_xlabel('Host Turn Quota $N$', fontsize=9.5)
        if col_idx == 0:
            ax_ipc.set_ylabel('PIM Turn Quota $P$', fontsize=9.5)

        mid_ipc = 0.5 * (ipc_vmin + ipc_vmax)
        for i in range(len(p_values)):
            for j in range(len(n_values)):
                val = mat_ipc[i, j]
                txt_color = 'white' if val > mid_ipc else 'black'
                ax_ipc.text(j, i, f'{val:.3f}', ha='center', va='center', color=txt_color, fontsize=8.5, fontweight='bold')

        # Row 1: PIM BW
        ax_bw = axes[1, col_idx]
        mat_bw = bw_mats[pol]
        im2 = ax_bw.imshow(mat_bw, origin='lower', cmap='OrRd', vmin=bw_vmin, vmax=bw_vmax, aspect='auto')
        ax_bw.set_title(f'{titles[pol]}\nPIM Bandwidth (GB/s)', fontsize=11, fontweight='bold')
        ax_bw.set_xticks(range(len(n_values)))
        ax_bw.set_xticklabels(n_values)
        ax_bw.set_yticks(range(len(p_values)))
        ax_bw.set_yticklabels(p_values)
        ax_bw.set_xlabel('Host Turn Quota $N$', fontsize=9.5)
        if col_idx == 0:
            ax_bw.set_ylabel('PIM Turn Quota $P$', fontsize=9.5)

        mid_bw = 0.5 * (bw_vmin + bw_vmax)
        for i in range(len(p_values)):
            for j in range(len(n_values)):
                val = mat_bw[i, j]
                txt_color = 'white' if val > mid_bw else 'black'
                ax_bw.text(j, i, f'{val:.3f}', ha='center', va='center', color=txt_color, fontsize=8.5, fontweight='bold')

    fig.colorbar(im1, ax=axes[0, :], location='right', shrink=0.85, label='Host Aggregate IPC [Higher is Better]')
    fig.colorbar(im2, ax=axes[1, :], location='right', shrink=0.85, label='PIM Bandwidth (GB/s) [Higher is Better]')

    out_png = os.path.join(results_dir, '_plots', 'parameter_sweep_2d_heatmap.png')
    out_pdf = os.path.join(results_dir, '_plots', 'parameter_sweep_2d_heatmap.pdf')
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    plt.savefig(out_png, dpi=300)
    plt.savefig(out_pdf)
    plt.close()
    print(f"[SUCCESS] Saved 2D heatmap figures: {out_png} and {out_pdf}")


def run_parameter_sweeps():
    parser = argparse.ArgumentParser(description='ComPASS 2D (N, P) Parameter Sweep')
    parser.add_argument('--suite', choices=['spec2006', 'spec2026'], default='spec2006',
                        help='Benchmark trace suite (default: spec2006)')
    parser.add_argument('--trace-dir', default=None, help='Override trace directory')
    parser.add_argument('--out-dir', default=None, help='Override output directory')
    parser.add_argument('--pim-work', type=int, default=None, help='Override pim_work per channel from base config')
    parser.add_argument('--target-time', type=int, default=None, help='Override pim_target_time explicitly (disables dynamic PIM-Only scaling)')
    parser.add_argument('--target-multiplier', type=float, default=2.15, help='Dynamic QoS target = multiplier * PIM-Only completion ticks (default: 2.15)')
    parser.add_argument('--cpu-tick', type=int, default=None, help='Override cpu_tick (e.g. 1 for 3.2 GHz sensitivity)')
    parser.add_argument('--mem-tick', type=int, default=None, help='Override mem_tick (e.g. 1 for 3.2 GHz sensitivity)')
    parser.add_argument('--pim-scope', choices=['channel', 'rank', 'eblc_rank'], default='channel', help='PIM mode tracking scope for generated configs (default: channel)')
    parser.add_argument('--expected-insts', type=int, default=None, help='Override expected_limit_insts per core (default: from base config)')
    parser.add_argument('--n-limit', type=int, nargs='+', default=None, help='List of host N limits to sweep (default: 16 32 64 96 128)')
    parser.add_argument('--p-limit', type=int, nargs='+', default=None, help='List of PIM P limits to sweep (default: 16 32 64 96 128)')
    parser.add_argument('--grid-dl', action='store_true', help='Run AT-BLC d x lambda grid (d in [4,8,16], lambda in [0.001,0.01,0.05])')
    parser.add_argument('--workers', type=int, default=8, help='Max parallel worker threads (default: 8)')
    args = parser.parse_args()

    base_dir = os.path.dirname(os.path.abspath(__file__))
    if args.out_dir:
        results_dir = args.out_dir if os.path.isabs(args.out_dir) else os.path.join(base_dir, args.out_dir)
    else:
        results_dir = os.path.join(base_dir, 'results', 'seed0', args.suite, 'parameter_sweep')
    os.makedirs(results_dir, exist_ok=True)
    configs_dir = os.path.join(results_dir, '_cfgs')
    os.makedirs(configs_dir, exist_ok=True)
    stats_dir = os.path.join(results_dir, '_stats')
    os.makedirs(stats_dir, exist_ok=True)
    base_cfg = os.path.join(base_dir, 'configs', 'LPDDR5-PIM.cfg')
    ramulator_bin = os.path.join(base_dir, 'ramulator')
    if not os.path.exists(ramulator_bin):
        print(f"Error: Executable '{ramulator_bin}' not found! Run 'make -j' first.")
        sys.exit(1)

    if args.trace_dir:
        trace_dir = args.trace_dir if os.path.isabs(args.trace_dir) else os.path.join(base_dir, args.trace_dir)
        traces = sorted(glob.glob(os.path.join(trace_dir, '*.trace')))
    elif args.suite == 'spec2026':
        trace_dir = os.path.join(base_dir, 'cputraces', 'spec2026_traces')
        traces = sorted(glob.glob(os.path.join(trace_dir, '*.trace')))
    else:
        trace_dir = os.path.join(base_dir, 'cputraces', '16core_traces')
        traces = [os.path.join(trace_dir, f'core{i}_{name}.trace') for i, name in enumerate([
            'mcf', 'lbm', 'milc', 'leslie3d', 'soplex', 'gemsfdtd',
            'libquantum', 'omnetpp', 'bzip2', 'zeusmp', 'gromacs',
            'cactusadm', 'hmmer', 'sjeng', 'h264ref', 'xalancbmk'
        ])]

    mixes = build_trace_mixes(traces, cores=16)
    if not mixes:
        print(f"Error: Expected >= 16 .trace files in '{trace_dir}', found {len(traces)}.")
        sys.exit(1)

    cfg_prefix = 'spec2026_' if args.suite == 'spec2026' else ''
    pim_work = args.pim_work if args.pim_work is not None else int(read_cfg_value(base_cfg, 'pim_work', 65536))
    target_time = args.target_time if args.target_time is not None else int(read_cfg_value(base_cfg, 'pim_target_time', 1150000))

    # Copy binary to /tmp to avoid ETXTBSY ("Text file busy") under WSL parallel execution
    exec_bin = ramulator_bin
    tmp_bin = None
    work_cwd = tempfile.gettempdir()
    idle_trace = os.path.join(work_cwd, f'sweep_idle_host_{os.getpid()}.trace')
    try:
        if os.name == 'posix':
            tmp_bin = os.path.join(tempfile.gettempdir(), f'ramulator_sweep_bin_{os.getpid()}')
            shutil.copy2(ramulator_bin, tmp_bin)
            os.chmod(tmp_bin, 0o755)
            exec_bin = tmp_bin

        with open(idle_trace, 'w') as f:
            f.write("1000000000 0\n")
        pim_only_cfg = os.path.join(configs_dir, f"{cfg_prefix}sweep_pim_only.cfg")
        pim_only_stats = os.path.join(stats_dir, 'sweep_pim_only.stats')
        create_config(
            base_cfg, pim_only_cfg,
            pim=True, policy='FR-FCFS', pim_work=pim_work,
            target_time=target_time, blc_lambda=0.01, pim_only=True,
            cpu_tick=args.cpu_tick, mem_tick=args.mem_tick, pim_scope=args.pim_scope,
            expected_limit_insts=args.expected_insts,
        )
        base_clk = read_cfg_clock(pim_only_cfg)
        print("\n=======================================================")
        print(f"Running Sweep Reference: PIM-Only ({len(mixes)} trace mix(es), {len(traces)} traces)")
        print_clock_banner(base_clk, target_time=target_time, prefix=" sweep=pim_only")
        ref_ret = subprocess.run([exec_bin, pim_only_cfg, "--mode=cpu", "--stats", pim_only_stats, idle_trace],
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=work_cwd)
        if ref_ret.returncode != 0:
            print("Error running sweep PIM-Only reference:\n" + ref_ret.stdout)
            sys.exit(1)
        ref_m = analyze_run(
            parse_stats(pim_only_stats),
            target_time=target_time, num_cores=1, num_channels=base_clk['channels'],
            tck_ns=base_clk['tck_ns'], pim_work=pim_work,
            host_line_bursts=base_clk.get('host_line_bursts', 2),
        )
        pim_only_completion = ref_m['pim_completion']
        if args.target_time is None and pim_only_completion > 0:
            target_time = max(1, int(round(args.target_multiplier * pim_only_completion)))
        print(f"[SWEEP PIM-ONLY] pim_start={ref_m['pim_start']} pim_completion={pim_only_completion} ticks ({pim_only_completion * base_clk['tck_ns'] / 1e6:.4f} ms) -> target_time={target_time} ticks")

        max_workers = min(args.workers, os.cpu_count() or 4)
        if args.grid_dl:
            d_values = [4, 8, 16]
            lam_values = [0.001, 0.01, 0.05]
            dl_tasks = [
                ('AT_BLC', 64, 64, d_val, l_val, pim_work, target_time, pim_only_completion,
                 base_cfg, configs_dir, results_dir, exec_bin, mixes, work_cwd, cfg_prefix,
                 args.cpu_tick, args.mem_tick, args.pim_scope, args.expected_insts)
                for d_val in d_values for l_val in lam_values
            ]
            print(f"\nRunning AT-BLC d x lambda sensitivity grid ({len(dl_tasks)} runs, {len(mixes)} mix(es))")
            dl_rows = []
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                for fut in as_completed([pool.submit(run_single_point, t) for t in dl_tasks]):
                    pol, n_val, p_val, d_val, l_val, row, err = fut.result()
                    if row is not None:
                        dl_rows.append(row)
                        print(f"  AT_BLC d={d_val:2d} lambda={l_val:5.3f} -> IPC={row['Host_IPC']}, Steady/T={row['Steady_Over_Target']}x, Max/T={row['Completion_Over_Target']}x, Miss={row['Deadline_Miss']}, MeanH_T={row['Mean_Host_Turn_Bursts']}")
                    else:
                        print(f"  AT_BLC d={d_val} lambda={l_val} FAILED: {err}")
            dl_rows.sort(key=lambda r: (int(r['d']), float(r['lambda'])))
            dl_fields = [
                'Policy', 'd', 'lambda', 'N', 'P', 'Host_IPC', 'Host_BW_GBps', 'Win_Host_BW_GBps',
                'PIM_BW_GBps', 'Active_PIM_BW_GBps', 'Host_Lat_ns', 'PIM_Exec_Lat_ns', 'ACTs_Per_Host_Line',
                'PREA_Count', 'Mode_PREAs_Per_Job', 'Mean_Host_Turn_Bursts', 'Mean_PIM_Turn_Reqs',
                'PIM_Steady_Ticks', 'PIM_Max_Job_Ticks', 'PIM_Target_Ticks', 'Steady_Over_Target',
                'Completion_Over_Target', 'Jobs_Meeting_QoS_Pct', 'Ch_Jobs_Meeting_QoS_Pct',
                'Worst_Job_Over_Target', 'P95_Job_Over_Target', 'Unfinished_Expired_Jobs', 'PerJob_QoS_Pct',
                'PerJob_Worst_Over_Target', 'Missing_Job_Indices', 'Addr_Overflow_Reqs',
                'Deadline_Miss', 'PIM_Slowdown', 'Cycles', 'DRAM_Cycles'
            ]
            csv_dl = os.path.join(results_dir, 'parameter_sweep_dl_grid.csv')
            with open(csv_dl, 'w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=dl_fields, extrasaction='ignore')
                writer.writeheader()
                writer.writerows(dl_rows)
            print(f"[OUTPUT] Saved d x lambda grid CSV: {csv_dl}")
            return

        n_values = args.n_limit if args.n_limit else [16, 32, 64, 96, 128]
        p_values = args.p_limit if args.p_limit else [16, 32, 64, 96, 128]
        policies = ['ST_BLC', 'AT_BLC']

        tasks = []
        for pol in policies:
            for p_val in p_values:
                for n_val in n_values:
                    tasks.append((
                        pol, n_val, p_val, 8, 0.01, pim_work, target_time, pim_only_completion,
                        base_cfg, configs_dir, results_dir, exec_bin, mixes, work_cwd, cfg_prefix,
                        args.cpu_tick, args.mem_tick, args.pim_scope, args.expected_insts
                    ))

        print("\n=======================================================")
        print(f"Running 2D Parameter Sweep ({len(tasks)} configs x {len(mixes)} mix(es), {max_workers} parallel workers)")
        print(f"N in {n_values} x P in {p_values} across {policies}, pim_work={pim_work}, target={target_time}, scope={args.pim_scope}")
        print_clock_banner(base_clk, target_time=target_time, prefix=" sweep")
        print("=======================================================")

        sweep_results = []
        completed = 0
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = [pool.submit(run_single_point, t) for t in tasks]
            for fut in as_completed(futures):
                pol, n_val, p_val, b_step, b_lam, row, err = fut.result()
                completed += 1
                if row is not None:
                    sweep_results.append(row)
                    print(f"[{completed:2d}/{len(tasks)}] {pol:6s} | N={n_val:3d}, P={p_val:3d} -> IPC={row['Host_IPC']}, MeanH={row['Mean_Host_Turn_Bursts']}, MeanP={row['Mean_PIM_Turn_Reqs']}, Stdy/T={row['Steady_Over_Target']}x, Miss={row['Deadline_Miss']}")
                else:
                    print(f"[{completed:2d}/{len(tasks)}] {pol:6s} | N={n_val:3d}, P={p_val:3d} -> FAILED\n{err}")

        # Sort deterministically by Policy order, P, N
        pol_order = {pol: idx for idx, pol in enumerate(policies)}
        sweep_results.sort(key=lambda r: (pol_order.get(r['Policy'], 99), int(r['P']), int(r['N'])))

        fields_2d = [
            'Policy', 'N', 'P', 'NP_Ratio', 'Host_IPC', 'Host_BW_GBps', 'Win_Host_BW_GBps', 'PIM_BW_GBps', 'Active_PIM_BW_GBps',
            'Host_Lat_ns', 'PIM_Lat_ns', 'PIM_Exec_Lat_ns', 'ACTs_Per_Host_Line', 'Host_Burst_Hit_Rate_Pct', 'PIM_Hit_Rate_Pct',
            'PREA_Count', 'PIM_Row_PREAs', 'Refresh_PREAs', 'Mode_PREAs_Per_Job', 'Total_PREAs_Per_Job', 'PREA_Stall_Cycles',
            'Mean_Host_Turn_Bursts', 'Mean_Host_Turn_Lines', 'Mean_PIM_Turn_Reqs', 'Ch_PIM_Comp_StdDev_Ticks',
            'PIM_Start_Ticks', 'PIM_Completion', 'PIM_Steady_Ticks', 'PIM_Max_Job_Ticks', 'PIM_Target_Ticks',
            'Completion_Over_Target', 'Steady_Over_Target', 'Jobs_Meeting_QoS_Pct', 'Ch_Jobs_Meeting_QoS_Pct',
            'Worst_Job_Over_Target', 'P95_Job_Over_Target', 'Unfinished_Expired_Jobs', 'PerJob_QoS_Pct',
            'PerJob_Worst_Over_Target', 'Missing_Job_Indices', 'Addr_Overflow_Reqs',
            'Deadline_Miss', 'PIM_Slowdown', 'Cycles', 'DRAM_Cycles', 'Host_Reqs', 'PIM_Reqs'
        ]
        # Save full 2D sweep CSV
        csv_2d = os.path.join(results_dir, 'parameter_sweep_2d_np.csv')
        with open(csv_2d, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fields_2d, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(sweep_results)
        print(f"\n[OUTPUT] Saved 2D sweep CSV: {csv_2d}")

        # Extract and save P=64 1D slice CSV
        p_fixed = 64
        fields_1d = [
            'Policy', 'N', 'P', 'NP_Ratio', 'Host_IPC', 'Host_BW_GBps', 'Win_Host_BW_GBps', 'PIM_BW_GBps', 'Active_PIM_BW_GBps',
            'Host_Lat_ns', 'PIM_Lat_ns', 'PIM_Exec_Lat_ns', 'ACTs_Per_Host_Line', 'Host_Burst_Hit_Rate_Pct', 'PIM_Hit_Rate_Pct',
            'PREA_Count', 'PIM_Row_PREAs', 'Refresh_PREAs', 'Mode_PREAs_Per_Job', 'Total_PREAs_Per_Job', 'PREA_Stall_Cycles',
            'Mean_Host_Turn_Bursts', 'Mean_Host_Turn_Lines', 'Mean_PIM_Turn_Reqs', 'Ch_PIM_Comp_StdDev_Ticks',
            'PIM_Start_Ticks', 'PIM_Completion', 'PIM_Steady_Ticks', 'PIM_Max_Job_Ticks', 'PIM_Target_Ticks',
            'Completion_Over_Target', 'Steady_Over_Target', 'Jobs_Meeting_QoS_Pct', 'Ch_Jobs_Meeting_QoS_Pct',
            'Worst_Job_Over_Target', 'P95_Job_Over_Target', 'Unfinished_Expired_Jobs', 'PerJob_QoS_Pct',
            'PerJob_Worst_Over_Target', 'Missing_Job_Indices', 'Addr_Overflow_Reqs',
            'Deadline_Miss', 'PIM_Slowdown', 'Cycles', 'DRAM_Cycles'
        ]
        slice_1d = [{k: r[k] for k in fields_1d} for r in sweep_results if int(r['P']) == p_fixed]
        csv_1d = os.path.join(results_dir, 'parameter_sweep_np_ratio.csv')
        with open(csv_1d, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fields_1d)
            writer.writeheader()
            writer.writerows(slice_1d)
        print(f"[OUTPUT] Saved 1D (P={p_fixed}) slice CSV: {csv_1d}")

        if len(n_values) > 1 and any(int(r['P']) == p_fixed for r in sweep_results):
            plot_1d_slice(sweep_results, n_values, p_fixed, policies, results_dir)
        if len(n_values) > 1 and len(p_values) > 1:
            plot_2d_heatmaps(sweep_results, n_values, p_values, policies, results_dir)
    finally:
        if tmp_bin and os.path.exists(tmp_bin):
            try:
                os.remove(tmp_bin)
            except OSError:
                pass
        if idle_trace and os.path.exists(idle_trace):
            try:
                os.remove(idle_trace)
            except OSError:
                pass


if __name__ == '__main__':
    run_parameter_sweeps()
