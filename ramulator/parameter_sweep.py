#!/usr/bin/env python3
"""
ComPASS 2D Parameter Sweep & Sensitivity Analysis
Reproduces Figure 10-11 style sweeps and performs a full 2D sweep over (N, P):
  1. 2D (N, P) Sweep: N in [16, 32, 64, 96, 128] x P in [16, 32, 64, 96, 128]
     across ST-BLC and AT-BLC (Section 3 baseline policies; 50 configurations)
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
)


def create_sweep_config(base_cfg_path, out_cfg_path, policy, pim_work, target_time, n_limit, p_limit, blc_step=8, blc_lambda=0.01):
    with open(base_cfg_path, 'r') as f:
        content = f.read()

    lines = content.split('\n')
    new_lines = []
    seen = set()
    for line in lines:
        sline = line.strip()
        if sline.startswith('pim =') or sline.startswith('pim='):
            new_lines.append(" pim = true")
            seen.add('pim')
        elif sline.startswith('scheduling_policy =') or sline.startswith('scheduling_policy='):
            new_lines.append(f" scheduling_policy = {policy}")
            seen.add('scheduling_policy')
        elif sline.startswith('pim_work =') or sline.startswith('pim_work='):
            new_lines.append(f" pim_work = {pim_work}")
            seen.add('pim_work')
        elif sline.startswith('pim_target_time =') or sline.startswith('pim_target_time='):
            new_lines.append(f" pim_target_time = {target_time}")
            seen.add('pim_target_time')
        elif sline.startswith('blc_lambda =') or sline.startswith('blc_lambda='):
            new_lines.append(f" blc_lambda = {blc_lambda}")
            seen.add('blc_lambda')
        elif sline.startswith('n_limit =') or sline.startswith('n_limit='):
            new_lines.append(f" n_limit = {n_limit}")
            seen.add('n_limit')
        elif sline.startswith('p_limit =') or sline.startswith('p_limit='):
            new_lines.append(f" p_limit = {p_limit}")
            seen.add('p_limit')
        elif sline.startswith('blc_step =') or sline.startswith('blc_step='):
            new_lines.append(f" blc_step = {blc_step}")
            seen.add('blc_step')
        elif sline.startswith('expected_limit_insts =') or sline.startswith('expected_limit_insts='):
            # Match main evaluation horizon (2M insts) for consistent IPC comparison
            new_lines.append(" expected_limit_insts = 2000000")
            seen.add('expected_limit_insts')
        else:
            new_lines.append(line)

    if 'pim' not in seen:
        new_lines.append(" pim = true")
    if 'scheduling_policy' not in seen:
        new_lines.append(f" scheduling_policy = {policy}")
    if 'pim_work' not in seen:
        new_lines.append(f" pim_work = {pim_work}")
    if 'pim_target_time' not in seen:
        new_lines.append(f" pim_target_time = {target_time}")
    if 'blc_lambda' not in seen:
        new_lines.append(f" blc_lambda = {blc_lambda}")
    if 'n_limit' not in seen:
        new_lines.append(f" n_limit = {n_limit}")
    if 'p_limit' not in seen:
        new_lines.append(f" p_limit = {p_limit}")
    if 'blc_step' not in seen:
        new_lines.append(f" blc_step = {blc_step}")

    with open(out_cfg_path, 'w') as f:
        f.write('\n'.join(new_lines) + '\n')


def run_single_point(task):
    pol, n_val, p_val, b_step, b_lam, pim_work, target_time, pim_only_completion, base_cfg, configs_dir, results_dir, exec_bin, traces, work_cwd, cfg_prefix = task
    lam_tag = f"{b_lam:g}".replace('.', 'p')
    cfg_name = f"{cfg_prefix}sweep_{pol}_N{n_val}_P{p_val}_d{b_step}_l{lam_tag}.cfg"
    cfg_path = os.path.join(configs_dir, cfg_name)
    stats_name = f"sweep_{pol}_N{n_val}_P{p_val}_d{b_step}_l{lam_tag}.stats"
    stats_path = os.path.join(results_dir, stats_name)

    create_sweep_config(
        base_cfg, cfg_path, pol,
        pim_work=pim_work, target_time=target_time,
        n_limit=n_val, p_limit=p_val, blc_step=b_step, blc_lambda=b_lam
    )

    task_cwd = tempfile.mkdtemp(prefix=f"swp_{pol}_N{n_val}_P{p_val}_")
    try:
        os.makedirs(os.path.join(task_cwd, "results"), exist_ok=True)
        cmd = [exec_bin, cfg_path, "--mode=cpu", "--stats", stats_path,
               "--n-limit", str(n_val), "--p-limit", str(p_val),
               "--blc-step", str(b_step), "--blc-lambda", str(b_lam)] + traces
        ret = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=task_cwd)
        if ret.returncode != 0:
            return (pol, n_val, p_val, b_step, b_lam, None, ret.stdout)

        stats = parse_stats(stats_path)
        run_clk = read_cfg_clock(cfg_path)
        job_log_paths = [os.path.join(task_cwd, "results", f"pim_jobs_ch{c}.csv") for c in range(run_clk['channels'])]
        m = analyze_run(
            stats,
            target_time=target_time,
            num_cores=len(traces),
            num_channels=run_clk['channels'],
            tck_ns=run_clk['tck_ns'],
            pim_only_completion=pim_only_completion,
            pim_work=pim_work,
            host_line_bursts=run_clk.get('host_line_bursts', 2),
            job_log_paths=job_log_paths,
            pim_duty_cycle=run_clk.get('pim_duty_cycle', 0.83),
            pim_streaming=run_clk.get('pim_streaming', True),
        )
    finally:
        shutil.rmtree(task_cwd, ignore_errors=True)

    row = {
        'Policy': pol,
        'N': n_val,
        'P': p_val,
        'd': b_step,
        'lambda': f"{b_lam:g}",
        'NP_Ratio': f"{n_val}:{p_val}",
        'Host_IPC': f"{m['agg_ipc']:.4f}",
        'Host_BW_GBps': f"{m['host_bw_gbps']:.3f}",
        'Win_Host_BW_GBps': f"{m['win_host_bw_gbps']:.3f}",
        'PIM_BW_GBps': f"{m['pim_bw_gbps']:.3f}",
        'Active_PIM_BW_GBps': f"{m['active_pim_bw_gbps']:.3f}",
        'Host_Lat_ns': f"{m['host_lat_ns']:.2f}",
        'PIM_Lat_ns': f"{m['pim_lat_ns']:.2f}",
        'PIM_Exec_Lat_ns': f"{m['pim_exec_lat_ns']:.2f}",
        'ACTs_Per_Host_Line': f"{m['acts_per_host_line']:.3f}",
        'Host_Burst_Hit_Rate_Pct': f"{m['host_burst_hit_rate']:.2f}",
        'PIM_Hit_Rate_Pct': f"{m['pim_hit_rate']:.2f}",
        'PREA_Count': m['total_preas'],
        'PIM_Row_PREAs': m['total_pim_row_preas'],
        'Refresh_PREAs': m['total_refresh_preas'],
        'Mode_PREAs_Per_Job': f"{m['mode_preas_per_job']:.1f}",
        'Total_PREAs_Per_Job': f"{m['total_preas_per_job']:.1f}",
        'PREA_Stall_Cycles': m['total_prea_stalls'],
        'Mean_Host_Turn_Bursts': f"{m['mean_host_turn_bursts']:.2f}",
        'Mean_Host_Turn_Lines': f"{m['mean_host_turn_lines']:.2f}",
        'Mean_PIM_Turn_Reqs': f"{m['mean_pim_turn_reqs']:.2f}",
        'Ch_PIM_Comp_StdDev_Ticks': f"{m['ch_pim_std_ticks']:.1f}",
        'PIM_Start_Ticks': m['pim_start'],
        'PIM_Completion': m['pim_completion'],
        'PIM_Steady_Ticks': m['pim_steady_ticks'],
        'PIM_Max_Job_Ticks': m['pim_max_job_ticks'],
        'PIM_Target_Ticks': target_time,
        'Completion_Over_Target': f"{m['completion_over_target']:.4f}",
        'Steady_Over_Target': f"{m['steady_over_target']:.4f}",
        'Jobs_Meeting_QoS_Pct': f"{m['jobs_meeting_qos_pct']:.1f}",
        'Worst_Job_Over_Target': f"{m['worst_job_over_target']:.4f}",
        'P95_Job_Over_Target': f"{m['p95_job_over_target']:.4f}",
        'Unfinished_Expired_Jobs': m['unfinished_expired_count'],
        'PerJob_QoS_Pct': f"{m['perjob_qos_pct']:.1f}",
        'PerJob_Worst_Over_Target': f"{m['perjob_worst_over_target']:.4f}",
        'Deadline_Miss': m['deadline_miss'],
        'PIM_Slowdown': f"{m['pim_slowdown']:.4f}" if m['pim_slowdown'] is not None else "N/A",
        'Cycles': m['cpu_cycles'],
        'DRAM_Cycles': m['dram_cycles'],
        'Host_Reqs': m['host_reqs'],
        'PIM_Reqs': m['pim_reqs'],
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
    out_fig_png = os.path.join(results_dir, 'fig10_parameter_sweep.png')
    out_fig_pdf = os.path.join(results_dir, 'fig10_parameter_sweep.pdf')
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

    out_png = os.path.join(results_dir, 'parameter_sweep_2d_heatmap.png')
    out_pdf = os.path.join(results_dir, 'parameter_sweep_2d_heatmap.pdf')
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
    parser.add_argument('--n-limit', type=int, nargs='+', default=None, help='List of host N limits to sweep (default: 16 32 64 96 128)')
    parser.add_argument('--p-limit', type=int, nargs='+', default=None, help='List of PIM P limits to sweep (default: 16 32 64 96 128)')
    parser.add_argument('--grid-dl', action='store_true', help='Run AT-BLC d x lambda grid (d in [4,8,16], lambda in [0.001,0.01,0.05])')
    parser.add_argument('--workers', type=int, default=8, help='Max parallel worker threads (default: 8)')
    args = parser.parse_args()

    base_dir = os.path.dirname(os.path.abspath(__file__))
    if args.out_dir:
        results_dir = args.out_dir if os.path.isabs(args.out_dir) else os.path.join(base_dir, args.out_dir)
    else:
        results_dir = os.path.join(base_dir, 'results', args.suite, 'parameter_sweep')
    os.makedirs(results_dir, exist_ok=True)
    configs_dir = os.path.join(results_dir, '_cfgs')
    os.makedirs(configs_dir, exist_ok=True)
    base_cfg = os.path.join(base_dir, 'configs', 'LPDDR5-PIM.cfg')
    ramulator_bin = os.path.join(base_dir, 'ramulator')
    if not os.path.exists(ramulator_bin):
        print(f"Error: Executable '{ramulator_bin}' not found! Run 'make -j' first.")
        sys.exit(1)

    # Copy binary to /tmp to avoid ETXTBSY ("Text file busy") under WSL parallel execution
    exec_bin = ramulator_bin
    work_cwd = tempfile.gettempdir()
    if os.name == 'posix':
        tmp_bin = os.path.join(tempfile.gettempdir(), f'ramulator_sweep_bin_{os.getpid()}')
        shutil.copy2(ramulator_bin, tmp_bin)
        os.chmod(tmp_bin, 0o755)
        exec_bin = tmp_bin

    if args.trace_dir:
        trace_dir = args.trace_dir if os.path.isabs(args.trace_dir) else os.path.join(base_dir, args.trace_dir)
        traces = sorted(glob.glob(os.path.join(trace_dir, '*.trace')))[:16]
    elif args.suite == 'spec2026':
        trace_dir = os.path.join(base_dir, 'cputraces', 'spec2026_traces')
        traces = sorted(glob.glob(os.path.join(trace_dir, '*.trace')))[:16]
    else:
        trace_dir = os.path.join(base_dir, 'cputraces', '16core_traces')
        traces = [os.path.join(trace_dir, f'core{i}_{name}.trace') for i, name in enumerate([
            'mcf', 'lbm', 'milc', 'leslie3d', 'soplex', 'gemsfdtd',
            'libquantum', 'omnetpp', 'bzip2', 'zeusmp', 'gromacs',
            'cactusadm', 'hmmer', 'sjeng', 'h264ref', 'xalancbmk'
        ])]

    if len(traces) != 16:
        print(f"Error: Expected 16 .trace files in '{trace_dir}', found {len(traces)}.")
        sys.exit(1)

    cfg_prefix = 'spec2026_' if args.suite == 'spec2026' else ''
    pim_work = args.pim_work if args.pim_work is not None else int(read_cfg_value(base_cfg, 'pim_work', 65536))
    target_time = args.target_time if args.target_time is not None else int(read_cfg_value(base_cfg, 'pim_target_time', 1150000))

    base_clk = read_cfg_clock(base_cfg)
    idle_trace = os.path.join(work_cwd, 'sweep_idle_host.trace')
    with open(idle_trace, 'w') as f:
        f.write("1000000000 0\n")
    pim_only_cfg = os.path.join(configs_dir, f"{cfg_prefix}sweep_pim_only.cfg")
    pim_only_stats = os.path.join(results_dir, 'sweep_pim_only.stats')
    create_config(
        base_cfg, pim_only_cfg,
        pim=True, policy='FR-FCFS', pim_work=pim_work,
        target_time=target_time, blc_lambda=0.01, pim_only=True,
    )
    print("\n=======================================================")
    print("Running Sweep Reference: PIM-Only")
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
            ('AT_BLC', 64, 64, d_val, l_val, pim_work, target_time, pim_only_completion, base_cfg, configs_dir, results_dir, exec_bin, traces, work_cwd, cfg_prefix)
            for d_val in d_values for l_val in lam_values
        ]
        print(f"\nRunning AT-BLC d x lambda sensitivity grid ({len(dl_tasks)} runs)")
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
            'Completion_Over_Target', 'Jobs_Meeting_QoS_Pct', 'Worst_Job_Over_Target',
            'P95_Job_Over_Target', 'Unfinished_Expired_Jobs', 'PerJob_QoS_Pct',
            'PerJob_Worst_Over_Target', 'Deadline_Miss', 'PIM_Slowdown', 'Cycles', 'DRAM_Cycles'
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
                tasks.append((pol, n_val, p_val, 8, 0.01, pim_work, target_time, pim_only_completion, base_cfg, configs_dir, results_dir, exec_bin, traces, work_cwd, cfg_prefix))

    print("\n=======================================================")
    print(f"Running 2D Parameter Sweep ({len(tasks)} runs, {max_workers} parallel workers)")
    print(f"N in {n_values} x P in {p_values} across {policies}, pim_work={pim_work}, target={target_time}")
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
        'Completion_Over_Target', 'Steady_Over_Target', 'Jobs_Meeting_QoS_Pct', 'Worst_Job_Over_Target',
        'P95_Job_Over_Target', 'Unfinished_Expired_Jobs', 'PerJob_QoS_Pct', 'PerJob_Worst_Over_Target',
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
        'Completion_Over_Target', 'Steady_Over_Target', 'Jobs_Meeting_QoS_Pct', 'Worst_Job_Over_Target',
        'P95_Job_Over_Target', 'Unfinished_Expired_Jobs', 'PerJob_QoS_Pct', 'PerJob_Worst_Over_Target',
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


if __name__ == '__main__':
    run_parameter_sweeps()
