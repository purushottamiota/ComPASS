#!/usr/bin/env python3
"""
ComPASS 2D Parameter Sweep & Sensitivity Analysis
Reproduces Figure 10-11 style sweeps and performs a full 2D sweep over (N, P):
  1. 2D (N, P) Sweep: N in [16, 32, 64, 96, 128] x P in [16, 32, 64, 96, 128]
     across ST-BLC, AT-BLC, and E-BLC (75 configurations)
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
            # Fast evaluation for sweep points
            new_lines.append(" expected_limit_insts = 1000000")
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


SPEED_TCK_NS = {
    'LPDDR5_6400': 0.3125,
}


def read_cfg_clock(cfg_path):
    cpu_tick, mem_tick, speed, channels = 1, 1, 'LPDDR5_6400', 4
    if os.path.exists(cfg_path):
        with open(cfg_path, 'r') as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith('#') or '=' not in s:
                    continue
                k, v = [p.strip() for p in s.split('=', 1)]
                v = v.split('#')[0].strip()
                if k == 'cpu_tick':
                    cpu_tick = int(v)
                elif k == 'mem_tick':
                    mem_tick = int(v)
                elif k == 'speed':
                    speed = v
                elif k == 'channels':
                    channels = int(v)
    tck_ns = SPEED_TCK_NS.get(speed, 0.3125)
    dram_freq_ghz = 1.0 / tck_ns
    cpu_freq_ghz = dram_freq_ghz * (cpu_tick / float(mem_tick)) if mem_tick > 0 else dram_freq_ghz
    return {
        'cpu_tick': cpu_tick,
        'mem_tick': mem_tick,
        'speed': speed,
        'channels': channels,
        'tck_ns': tck_ns,
        'dram_freq_ghz': dram_freq_ghz,
        'cpu_freq_ghz': cpu_freq_ghz,
    }


def parse_stats(stats_file):
    stats = {}
    if not os.path.exists(stats_file):
        return stats
    with open(stats_file, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = line.split('#')[0].split()
            if len(parts) >= 2:
                try:
                    val = float(parts[1]) if ('.' in parts[1] or 'e' in parts[1].lower()) else int(parts[1])
                    stats[parts[0]] = val
                except ValueError:
                    stats[parts[0]] = parts[1]
    return stats


def run_single_point(task):
    pol, n_val, p_val, base_cfg, configs_dir, results_dir, exec_bin, traces, work_cwd, cfg_prefix = task
    cfg_name = f"{cfg_prefix}sweep_{pol}_N{n_val}_P{p_val}.cfg"
    cfg_path = os.path.join(configs_dir, cfg_name)
    stats_name = f"sweep_{pol}_N{n_val}_P{p_val}.stats"
    stats_path = os.path.join(results_dir, stats_name)

    create_sweep_config(
        base_cfg, cfg_path, pol,
        pim_work=32768, target_time=3000000,
        n_limit=n_val, p_limit=p_val
    )

    cmd = [exec_bin, cfg_path, "--mode=cpu", "--stats", stats_path] + traces
    ret = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=work_cwd)
    if ret.returncode != 0:
        return (pol, n_val, p_val, None, ret.stdout)

    stats = parse_stats(stats_path)
    run_clk = read_cfg_clock(cfg_path)
    cpu_cycles = stats.get('ramulator.cpu_cycles', 1)
    dram_cycles = stats.get('ramulator.dram_cycles', cpu_cycles)
    freq_ghz = 1.0 / float(run_clk['tck_ns'])
    total_insts = sum(stats.get(f'ramulator.cpu_instructions_core_{c}', 0) for c in range(16))
    host_ipc = total_insts / float(cpu_cycles) if cpu_cycles > 0 else 0.0

    pim_bytes = sum(stats.get(f'ramulator.pim_transaction_bytes_{ch}', 0) for ch in range(4))
    pim_bw = (pim_bytes / float(dram_cycles)) * freq_ghz if dram_cycles > 0 else 0.0
    preas = sum(stats.get(f'ramulator.prea_count_{ch}', 0) for ch in range(4))
    host_reqs = sum(stats.get(f'ramulator.host_requests_served_{ch}', 0) for ch in range(4))
    pim_reqs = sum(stats.get(f'ramulator.pim_requests_served_{ch}', 0) for ch in range(4))

    row = {
        'Policy': pol,
        'N': n_val,
        'P': p_val,
        'NP_Ratio': f"{n_val}:{p_val}",
        'Host_IPC': f"{host_ipc:.4f}",
        'PIM_BW_GBps': f"{pim_bw:.3f}",
        'PREA_Count': preas,
        'Cycles': cpu_cycles,
        'Host_Reqs': host_reqs,
        'PIM_Reqs': pim_reqs,
    }
    return (pol, n_val, p_val, row, "")


def plot_1d_slice(sweep_rows, n_values, p_fixed, policies, results_dir):
    plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle(f'Figure 10-11 Reproduction: N:P Turn Ratio Sweep & Policy Comparison (P={p_fixed})', fontsize=13, fontweight='bold')

    markers = {'ST_BLC': 'o-', 'AT_BLC': 's--', 'E_BLC': '^:'}
    colors = {'ST_BLC': '#E67E22', 'AT_BLC': '#2980B9', 'E_BLC': '#27AE60'}
    labels = {'ST_BLC': 'ST-BLC (Static Turn)', 'AT_BLC': 'AT-BLC (Adaptive)', 'E_BLC': 'E-BLC (Elastic, Novel)'}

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
        'E_BLC': 'E-BLC (Elastic, Novel)'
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
    args = parser.parse_args()

    base_dir = os.path.dirname(os.path.abspath(__file__))
    configs_dir = os.path.join(base_dir, 'configs')
    if args.out_dir:
        results_dir = args.out_dir if os.path.isabs(args.out_dir) else os.path.join(base_dir, args.out_dir)
    elif args.suite == 'spec2026':
        results_dir = os.path.join(base_dir, 'results', 'spec2026')
    else:
        results_dir = os.path.join(base_dir, 'results')
    os.makedirs(results_dir, exist_ok=True)

    base_cfg = os.path.join(configs_dir, 'LPDDR5-PIM.cfg')
    ramulator_bin = os.path.join(base_dir, 'ramulator')
    if not os.path.exists(ramulator_bin):
        print(f"Error: Executable '{ramulator_bin}' not found! Run 'make -j' first.")
        sys.exit(1)

    # Copy binary to /tmp to avoid ETXTBSY ("Text file busy") under WSL parallel execution
    exec_bin = ramulator_bin
    work_cwd = tempfile.gettempdir()
    if os.name == 'posix':
        tmp_bin = os.path.join(tempfile.gettempdir(), 'ramulator_sweep_bin')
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
    n_values = [16, 32, 64, 96, 128]
    p_values = [16, 32, 64, 96, 128]
    policies = ['ST_BLC', 'AT_BLC', 'E_BLC']

    tasks = []
    for pol in policies:
        for p_val in p_values:
            for n_val in n_values:
                tasks.append((pol, n_val, p_val, base_cfg, configs_dir, results_dir, exec_bin, traces, work_cwd, cfg_prefix))

    max_workers = min(8, os.cpu_count() or 4)
    base_clk = read_cfg_clock(base_cfg)
    print("\n=======================================================")
    print(f"Running 2D Parameter Sweep ({len(tasks)} runs, {max_workers} parallel workers)")
    print(f"N in {n_values} x P in {p_values} across {policies}")
    print(
        f"[CLOCK] speed={base_clk['speed']} tCK={base_clk['tck_ns']}ns "
        f"dram={base_clk['dram_freq_ghz']:.2f}GHz cpu={base_clk['cpu_freq_ghz']:.2f}GHz "
        f"ratio={base_clk['cpu_tick']}:{base_clk['mem_tick']} target=3000000 ticks ({3000000 * base_clk['tck_ns'] / 1e6:.4f} ms)"
    )
    if base_clk['cpu_tick'] != base_clk['mem_tick']:
        print(
            f"[WARNING] Non-1:1 clock ratio (cpu_tick={base_clk['cpu_tick']}, mem_tick={base_clk['mem_tick']}): "
            f"Host IPC uses cpu_cycles while BW uses dram_cycles * tCK."
        )
    print("=======================================================")

    sweep_results = []
    completed = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(run_single_point, t) for t in tasks]
        for fut in as_completed(futures):
            pol, n_val, p_val, row, err = fut.result()
            completed += 1
            if row is not None:
                sweep_results.append(row)
                print(f"[{completed:2d}/{len(tasks)}] {pol:6s} | N={n_val:3d}, P={p_val:3d} -> IPC={row['Host_IPC']}, BW={row['PIM_BW_GBps']} GB/s, PREA={row['PREA_Count']}")
            else:
                print(f"[{completed:2d}/{len(tasks)}] {pol:6s} | N={n_val:3d}, P={p_val:3d} -> FAILED\n{err}")

    # Sort deterministically by Policy order, P, N
    pol_order = {pol: idx for idx, pol in enumerate(policies)}
    sweep_results.sort(key=lambda r: (pol_order.get(r['Policy'], 99), int(r['P']), int(r['N'])))

    # Save full 2D sweep CSV
    csv_2d = os.path.join(results_dir, 'parameter_sweep_2d_np.csv')
    with open(csv_2d, 'w', newline='') as f:
        writer = csv.DictWriter(
            f,
            fieldnames=['Policy', 'N', 'P', 'NP_Ratio', 'Host_IPC', 'PIM_BW_GBps', 'PREA_Count', 'Cycles', 'Host_Reqs', 'PIM_Reqs']
        )
        writer.writeheader()
        writer.writerows(sweep_results)
    print(f"\n[OUTPUT] Saved 2D sweep CSV: {csv_2d}")

    # Extract and save P=64 1D slice CSV (preserving Fig 10-11 CSV schema)
    p_fixed = 64
    slice_1d = [
        {k: r[k] for k in ['Policy', 'N', 'P', 'NP_Ratio', 'Host_IPC', 'PIM_BW_GBps', 'PREA_Count', 'Cycles']}
        for r in sweep_results if int(r['P']) == p_fixed
    ]
    csv_1d = os.path.join(results_dir, 'parameter_sweep_np_ratio.csv')
    with open(csv_1d, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['Policy', 'N', 'P', 'NP_Ratio', 'Host_IPC', 'PIM_BW_GBps', 'PREA_Count', 'Cycles'])
        writer.writeheader()
        writer.writerows(slice_1d)
    print(f"[OUTPUT] Saved 1D (P={p_fixed}) slice CSV: {csv_1d}")

    plot_1d_slice(sweep_results, n_values, p_fixed, policies, results_dir)
    plot_2d_heatmaps(sweep_results, n_values, p_values, policies, results_dir)


if __name__ == '__main__':
    run_parameter_sweeps()
