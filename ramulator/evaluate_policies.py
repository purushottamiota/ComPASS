#!/usr/bin/env python3
"""
ComPASS Full Policy Evaluation & Benchmark Suite
Runs 5 baseline configurations (plus optional #6 via --include-eblc):
  1. Baseline (Host Standalone - No PIM)
  2. FR-FCFS (Shared Queue Co-Execution)
  3. Batch (PAR-BS, batch=64, Shared Queue)
  4. Throughput Balancer (ST-BLC, P=64, N=64, Dedicated PIM Queue)
  5. Adaptive Balancer (AT-BLC, 50% Slot Rule, λ=0.01, Dynamic N)
  6. [Optional, --include-eblc] Elastic Balancer (E-BLC)

Collects:
  - Aggregate Host IPC & Slowdown (%)
  - Weighted Speedup
  - PIM Effective Bandwidth (GB/s) & Speedup
  - Total PREA commands & rank switch penalties
  - PIM completion ticks, completion/target ratio, deadline miss, and PIM slowdown vs PIM-only
  - Cross-channel PIM standard deviation (Fig. 9 style)
  - Detailed per-channel breakdown CSV and summary CSV
"""

import os
import sys
import glob
import shutil
import argparse
import tempfile
import subprocess
import math
import csv
import json
import hashlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

SPEED_SPECS = {
    'LPDDR5_6400': {'tck_ns': 0.3125, 'rate_mbps': 6400, 'ck_mhz': 800.0, 'wck_mhz': 3200.0},
}
SPEED_TCK_NS = {k: v['tck_ns'] for k, v in SPEED_SPECS.items()}

ORG_SPECS = {
    'LPDDR5_8Gb_x16': {'dq': 16, 'banks': 16, 'die_gb': 8},
    'LPDDR5_12Gb_x16': {'dq': 16, 'banks': 16, 'die_gb': 12},
}


def read_cfg_value(cfg_path, key, default=None):
    if os.path.exists(cfg_path):
        with open(cfg_path, 'r') as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith('#') or '=' not in s:
                    continue
                k, v = s.split('=', 1)
                if k.strip() == key:
                    return v.strip().split('#')[0].strip()
    return default


def read_cfg_clock(cfg_path):
    cpu_tick = 1
    mem_tick = 1
    speed = 'LPDDR5_6400'
    org = 'LPDDR5_8Gb_x16'
    channels = 4
    ranks = 2
    host_line_bursts = 2
    pim_duty_cycle = 0.83
    pim_streaming = True
    random_seed = 0
    expected_limit_insts = 2000000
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
                elif k == 'org':
                    org = v
                elif k == 'channels':
                    channels = int(v)
                elif k == 'ranks':
                    ranks = int(v)
                elif k == 'host_line_bursts':
                    host_line_bursts = max(1, int(v))
                elif k == 'pim_duty_cycle':
                    pim_duty_cycle = max(0.01, min(1.0, float(v)))
                elif k == 'pim_streaming':
                    pim_streaming = (v.lower() in ('on', 'true', '1'))
                elif k == 'random_seed':
                    random_seed = int(v)
                elif k == 'expected_limit_insts':
                    expected_limit_insts = int(v)
    sp = SPEED_SPECS.get(speed, SPEED_SPECS['LPDDR5_6400'])
    og = ORG_SPECS.get(org, ORG_SPECS['LPDDR5_8Gb_x16'])
    tck_ns = sp['tck_ns']
    dram_freq_ghz = 1.0 / tck_ns
    cpu_freq_ghz = dram_freq_ghz * (cpu_tick / float(mem_tick)) if mem_tick > 0 else dram_freq_ghz
    peak_bw_gbps = channels * sp['rate_mbps'] * (og['dq'] / 8.0) / 1000.0
    return {
        'cpu_tick': cpu_tick,
        'mem_tick': mem_tick,
        'speed': speed,
        'org': org,
        'channels': channels,
        'ranks': ranks,
        'banks': og['banks'],
        'tck_ns': tck_ns,
        'dram_freq_ghz': dram_freq_ghz,
        'cpu_freq_ghz': cpu_freq_ghz,
        'ck_mhz': sp['ck_mhz'],
        'wck_mhz': sp['wck_mhz'],
        'peak_bw_gbps': peak_bw_gbps,
        'host_line_bursts': host_line_bursts,
        'pim_duty_cycle': pim_duty_cycle,
        'pim_streaming': pim_streaming,
        'random_seed': random_seed,
        'expected_limit_insts': expected_limit_insts,
    }


def print_clock_banner(clock_info, target_time=None, prefix=""):
    cpu_tick = clock_info['cpu_tick']
    mem_tick = clock_info['mem_tick']
    tck_ns = clock_info['tck_ns']
    dram_ghz = clock_info['dram_freq_ghz']
    cpu_ghz = clock_info['cpu_freq_ghz']
    target_str = (
        f" target={target_time} ticks ({target_time * tck_ns / 1e6:.4f} ms)"
        if target_time is not None
        else ""
    )
    print(
        f"[CLOCK]{prefix} org={clock_info['org']} speed={clock_info['speed']} tCK={tck_ns}ns "
        f"dram={dram_ghz:.2f}GHz cpu={cpu_ghz:.2f}GHz peak={clock_info['peak_bw_gbps']:.1f}GB/s "
        f"ratio={cpu_tick}:{mem_tick}{target_str}"
    )
    if cpu_tick != mem_tick:
        print(
            f"[WARNING] Non-1:1 clock ratio (cpu_tick={cpu_tick}, mem_tick={mem_tick}): "
            f"IPC uses cpu_cycles while BW, latency, and QoS use dram_cycles * tCK."
        )


def create_config(base_cfg_path, out_cfg_path, pim=False, policy="FR-FCFS", pim_work=65536, target_time=100000, blc_lambda=0.01, pim_only=False, n_limit=None, p_limit=None, blc_step=None, pim_readq_cap=None, cpu_tick=None, mem_tick=None, pim_scope=None, eblc_lending=None, eblc_adaptive_lending=None, eblc_decouple_base_n=None, eblc_blp=None, eblc_qos=None, eblc_qos_warm_start=None, eblc_qos_max_p_mult=None, eblc_prea_look=None, eblc_max_turn_lend=None, eblc_max_epoch_lend=None, eblc_prea_look_max_age=None, eblc_prea_look_min_dwell=None, eblc_prea_look_cool_win=None, eblc_prea_look_max_pim_veto=None, eblc_qos_thresh_low=None, eblc_qos_thresh_recover=None, eblc_qos_thresh_high_exit=None, eblc_qos_thresh_high=None, eblc_qos_ema_alpha=None, protect_actq_banks=None, expected_limit_insts=None, random_seed=None, blc_target_margin=None):
    with open(base_cfg_path, 'r') as f:
        content = f.read()

    lines = content.split('\n')
    new_lines = []
    seen = set()
    for line in lines:
        sline = line.strip()
        if sline.startswith('pim =') or sline.startswith('pim='):
            new_lines.append(f" pim = {'true' if pim else 'false'}")
            seen.add('pim')
        elif sline.startswith('pim_only =') or sline.startswith('pim_only='):
            new_lines.append(f" pim_only = {'on' if pim_only else 'off'}")
            seen.add('pim_only')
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
        elif n_limit is not None and (sline.startswith('n_limit =') or sline.startswith('n_limit=')):
            new_lines.append(f" n_limit = {n_limit}")
            seen.add('n_limit')
        elif p_limit is not None and (sline.startswith('p_limit =') or sline.startswith('p_limit=')):
            new_lines.append(f" p_limit = {p_limit}")
            seen.add('p_limit')
        elif blc_step is not None and (sline.startswith('blc_step =') or sline.startswith('blc_step=')):
            new_lines.append(f" blc_step = {blc_step}")
            seen.add('blc_step')
        elif pim_readq_cap is not None and (sline.startswith('pim_readq_cap =') or sline.startswith('pim_readq_cap=')):
            new_lines.append(f" pim_readq_cap = {pim_readq_cap}")
            seen.add('pim_readq_cap')
        elif cpu_tick is not None and (sline.startswith('cpu_tick =') or sline.startswith('cpu_tick=')):
            new_lines.append(f" cpu_tick = {cpu_tick}")
            seen.add('cpu_tick')
        elif mem_tick is not None and (sline.startswith('mem_tick =') or sline.startswith('mem_tick=')):
            new_lines.append(f" mem_tick = {mem_tick}")
            seen.add('mem_tick')
        elif pim_scope is not None and (sline.startswith('pim_scope =') or sline.startswith('pim_scope=')):
            new_lines.append(f" pim_scope = {pim_scope}")
            seen.add('pim_scope')
        elif eblc_lending is not None and (sline.startswith('eblc_lending =') or sline.startswith('eblc_lending=')):
            new_lines.append(f" eblc_lending = {eblc_lending}")
            seen.add('eblc_lending')
        elif eblc_adaptive_lending is not None and (sline.startswith('eblc_adaptive_lending =') or sline.startswith('eblc_adaptive_lending=')):
            new_lines.append(f" eblc_adaptive_lending = {eblc_adaptive_lending}")
            seen.add('eblc_adaptive_lending')
        elif eblc_decouple_base_n is not None and (sline.startswith('eblc_decouple_base_n =') or sline.startswith('eblc_decouple_base_n=')):
            new_lines.append(f" eblc_decouple_base_n = {eblc_decouple_base_n}")
            seen.add('eblc_decouple_base_n')
        elif eblc_blp is not None and (sline.startswith('eblc_blp =') or sline.startswith('eblc_blp=')):
            new_lines.append(f" eblc_blp = {eblc_blp}")
            seen.add('eblc_blp')
        elif eblc_qos is not None and (sline.startswith('eblc_qos =') or sline.startswith('eblc_qos=')):
            new_lines.append(f" eblc_qos = {eblc_qos}")
            seen.add('eblc_qos')
        elif eblc_qos_warm_start is not None and (sline.startswith('eblc_qos_warm_start =') or sline.startswith('eblc_qos_warm_start=')):
            new_lines.append(f" eblc_qos_warm_start = {eblc_qos_warm_start}")
            seen.add('eblc_qos_warm_start')
        elif eblc_qos_max_p_mult is not None and (sline.startswith('eblc_qos_max_p_mult =') or sline.startswith('eblc_qos_max_p_mult=')):
            new_lines.append(f" eblc_qos_max_p_mult = {int(eblc_qos_max_p_mult)}")
            seen.add('eblc_qos_max_p_mult')
        elif expected_limit_insts is not None and (sline.startswith('expected_limit_insts =') or sline.startswith('expected_limit_insts=')):
            new_lines.append(f" expected_limit_insts = {int(expected_limit_insts)}")
            seen.add('expected_limit_insts')
        elif eblc_prea_look is not None and (sline.startswith('eblc_prea_look =') or sline.startswith('eblc_prea_look=')):
            new_lines.append(f" eblc_prea_look = {eblc_prea_look}")
            seen.add('eblc_prea_look')
        elif eblc_max_turn_lend is not None and (sline.startswith('eblc_max_turn_lend =') or sline.startswith('eblc_max_turn_lend=')):
            new_lines.append(f" eblc_max_turn_lend = {int(eblc_max_turn_lend)}")
            seen.add('eblc_max_turn_lend')
        elif eblc_max_epoch_lend is not None and (sline.startswith('eblc_max_epoch_lend =') or sline.startswith('eblc_max_epoch_lend=')):
            new_lines.append(f" eblc_max_epoch_lend = {int(eblc_max_epoch_lend)}")
            seen.add('eblc_max_epoch_lend')
        elif eblc_prea_look_max_age is not None and (sline.startswith('eblc_prea_look_max_age =') or sline.startswith('eblc_prea_look_max_age=')):
            new_lines.append(f" eblc_prea_look_max_age = {int(eblc_prea_look_max_age)}")
            seen.add('eblc_prea_look_max_age')
        elif eblc_prea_look_min_dwell is not None and (sline.startswith('eblc_prea_look_min_dwell =') or sline.startswith('eblc_prea_look_min_dwell=')):
            new_lines.append(f" eblc_prea_look_min_dwell = {int(eblc_prea_look_min_dwell)}")
            seen.add('eblc_prea_look_min_dwell')
        elif eblc_prea_look_cool_win is not None and (sline.startswith('eblc_prea_look_cool_win =') or sline.startswith('eblc_prea_look_cool_win=')):
            new_lines.append(f" eblc_prea_look_cool_win = {int(eblc_prea_look_cool_win)}")
            seen.add('eblc_prea_look_cool_win')
        elif eblc_prea_look_max_pim_veto is not None and (sline.startswith('eblc_prea_look_max_pim_veto =') or sline.startswith('eblc_prea_look_max_pim_veto=')):
            new_lines.append(f" eblc_prea_look_max_pim_veto = {int(eblc_prea_look_max_pim_veto)}")
            seen.add('eblc_prea_look_max_pim_veto')
        elif eblc_qos_thresh_low is not None and (sline.startswith('eblc_qos_thresh_low =') or sline.startswith('eblc_qos_thresh_low=')):
            new_lines.append(f" eblc_qos_thresh_low = {float(eblc_qos_thresh_low)}")
            seen.add('eblc_qos_thresh_low')
        elif eblc_qos_thresh_recover is not None and (sline.startswith('eblc_qos_thresh_recover =') or sline.startswith('eblc_qos_thresh_recover=')):
            new_lines.append(f" eblc_qos_thresh_recover = {float(eblc_qos_thresh_recover)}")
            seen.add('eblc_qos_thresh_recover')
        elif eblc_qos_thresh_high_exit is not None and (sline.startswith('eblc_qos_thresh_high_exit =') or sline.startswith('eblc_qos_thresh_high_exit=')):
            new_lines.append(f" eblc_qos_thresh_high_exit = {float(eblc_qos_thresh_high_exit)}")
            seen.add('eblc_qos_thresh_high_exit')
        elif eblc_qos_thresh_high is not None and (sline.startswith('eblc_qos_thresh_high =') or sline.startswith('eblc_qos_thresh_high=')):
            new_lines.append(f" eblc_qos_thresh_high = {float(eblc_qos_thresh_high)}")
            seen.add('eblc_qos_thresh_high')
        elif eblc_qos_ema_alpha is not None and (sline.startswith('eblc_qos_ema_alpha =') or sline.startswith('eblc_qos_ema_alpha=')):
            new_lines.append(f" eblc_qos_ema_alpha = {float(eblc_qos_ema_alpha)}")
            seen.add('eblc_qos_ema_alpha')
        elif protect_actq_banks is not None and (sline.startswith('protect_actq_banks =') or sline.startswith('protect_actq_banks=')):
            new_lines.append(f" protect_actq_banks = {protect_actq_banks}")
            seen.add('protect_actq_banks')
        elif random_seed is not None and (sline.startswith('random_seed =') or sline.startswith('random_seed=')):
            if int(random_seed) != 0:
                new_lines.append(f" random_seed = {int(random_seed)}")
            seen.add('random_seed')
        else:
            new_lines.append(line)

    if 'pim' not in seen:
        new_lines.append(f" pim = {'true' if pim else 'false'}")
    if 'pim_only' not in seen:
        new_lines.append(f" pim_only = {'on' if pim_only else 'off'}")
    if 'scheduling_policy' not in seen:
        new_lines.append(f" scheduling_policy = {policy}")
    if 'pim_work' not in seen:
        new_lines.append(f" pim_work = {pim_work}")
    if 'pim_target_time' not in seen:
        new_lines.append(f" pim_target_time = {target_time}")
    if 'blc_lambda' not in seen:
        new_lines.append(f" blc_lambda = {blc_lambda}")
    if blc_target_margin is not None and 'blc_target_margin' not in seen:
        new_lines.append(f" blc_target_margin = {float(blc_target_margin)}")
    if n_limit is not None and 'n_limit' not in seen:
        new_lines.append(f" n_limit = {n_limit}")
    if p_limit is not None and 'p_limit' not in seen:
        new_lines.append(f" p_limit = {p_limit}")
    if blc_step is not None and 'blc_step' not in seen:
        new_lines.append(f" blc_step = {blc_step}")
    if pim_readq_cap is not None and 'pim_readq_cap' not in seen:
        new_lines.append(f" pim_readq_cap = {pim_readq_cap}")
    if cpu_tick is not None and 'cpu_tick' not in seen:
        new_lines.append(f" cpu_tick = {cpu_tick}")
    if mem_tick is not None and 'mem_tick' not in seen:
        new_lines.append(f" mem_tick = {mem_tick}")
    if pim_scope is not None and 'pim_scope' not in seen:
        new_lines.append(f" pim_scope = {pim_scope}")
    if eblc_lending is not None and 'eblc_lending' not in seen:
        new_lines.append(f" eblc_lending = {eblc_lending}")
    if eblc_adaptive_lending is not None and 'eblc_adaptive_lending' not in seen:
        new_lines.append(f" eblc_adaptive_lending = {eblc_adaptive_lending}")
    if eblc_decouple_base_n is not None and 'eblc_decouple_base_n' not in seen:
        new_lines.append(f" eblc_decouple_base_n = {eblc_decouple_base_n}")
    if eblc_blp is not None and 'eblc_blp' not in seen:
        new_lines.append(f" eblc_blp = {eblc_blp}")
    if eblc_qos is not None and 'eblc_qos' not in seen:
        new_lines.append(f" eblc_qos = {eblc_qos}")
    if eblc_qos_warm_start is not None and 'eblc_qos_warm_start' not in seen:
        new_lines.append(f" eblc_qos_warm_start = {eblc_qos_warm_start}")
    if eblc_qos_max_p_mult is not None and 'eblc_qos_max_p_mult' not in seen:
        new_lines.append(f" eblc_qos_max_p_mult = {int(eblc_qos_max_p_mult)}")
    if eblc_prea_look is not None and 'eblc_prea_look' not in seen:
        new_lines.append(f" eblc_prea_look = {eblc_prea_look}")
    if eblc_max_turn_lend is not None and 'eblc_max_turn_lend' not in seen:
        new_lines.append(f" eblc_max_turn_lend = {int(eblc_max_turn_lend)}")
    if eblc_max_epoch_lend is not None and 'eblc_max_epoch_lend' not in seen:
        new_lines.append(f" eblc_max_epoch_lend = {int(eblc_max_epoch_lend)}")
    if eblc_prea_look_max_age is not None and 'eblc_prea_look_max_age' not in seen:
        new_lines.append(f" eblc_prea_look_max_age = {int(eblc_prea_look_max_age)}")
    if eblc_prea_look_min_dwell is not None and 'eblc_prea_look_min_dwell' not in seen:
        new_lines.append(f" eblc_prea_look_min_dwell = {int(eblc_prea_look_min_dwell)}")
    if eblc_prea_look_cool_win is not None and 'eblc_prea_look_cool_win' not in seen:
        new_lines.append(f" eblc_prea_look_cool_win = {int(eblc_prea_look_cool_win)}")
    if eblc_prea_look_max_pim_veto is not None and 'eblc_prea_look_max_pim_veto' not in seen:
        new_lines.append(f" eblc_prea_look_max_pim_veto = {int(eblc_prea_look_max_pim_veto)}")
    if eblc_qos_thresh_low is not None and 'eblc_qos_thresh_low' not in seen:
        new_lines.append(f" eblc_qos_thresh_low = {float(eblc_qos_thresh_low)}")
    if eblc_qos_thresh_recover is not None and 'eblc_qos_thresh_recover' not in seen:
        new_lines.append(f" eblc_qos_thresh_recover = {float(eblc_qos_thresh_recover)}")
    if eblc_qos_thresh_high_exit is not None and 'eblc_qos_thresh_high_exit' not in seen:
        new_lines.append(f" eblc_qos_thresh_high_exit = {float(eblc_qos_thresh_high_exit)}")
    if eblc_qos_thresh_high is not None and 'eblc_qos_thresh_high' not in seen:
        new_lines.append(f" eblc_qos_thresh_high = {float(eblc_qos_thresh_high)}")
    if eblc_qos_ema_alpha is not None and 'eblc_qos_ema_alpha' not in seen:
        new_lines.append(f" eblc_qos_ema_alpha = {float(eblc_qos_ema_alpha)}")
    if protect_actq_banks is not None and 'protect_actq_banks' not in seen:
        new_lines.append(f" protect_actq_banks = {protect_actq_banks}")
    if expected_limit_insts is not None and 'expected_limit_insts' not in seen:
        new_lines.append(f" expected_limit_insts = {int(expected_limit_insts)}")
    if random_seed is not None and int(random_seed) != 0 and 'random_seed' not in seen:
        new_lines.append(f" random_seed = {int(random_seed)}")

    with open(out_cfg_path, 'w') as f:
        f.write('\n'.join(new_lines) + '\n')

def parse_stats(stats_file):
    stats = {}
    if not os.path.exists(stats_file):
        print(f"Error: {stats_file} does not exist!")
        return stats

    current_vec_key = None
    with open(stats_file, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = line.split('#')[0].split()
            if len(parts) >= 2:
                key = parts[0]
                val_str = parts[1]
                try:
                    if '.' in val_str or 'e' in val_str.lower():
                        val = float(val_str)
                    else:
                        val = int(val_str)
                except ValueError:
                    val = val_str
                if key.startswith('[') and current_vec_key is not None:
                    stats.setdefault(f"{current_vec_key}_vec", []).append(val)
                else:
                    stats[key] = val
                    current_vec_key = key
    return stats

def _weighted_lat(lat_sums, lat_cnts, avg_list):
    tot_cnt = sum(lat_cnts)
    if tot_cnt > 0:
        return sum(lat_sums) / float(tot_cnt)
    pos = [v for v in avg_list if v > 0]
    return (sum(pos) / float(len(pos))) if pos else 0.0


def _interp_checkpoint_val(chk_map, target_cyc):
    if not chk_map or target_cyc <= 0:
        return None
    keys = sorted(chk_map.keys())
    if target_cyc <= keys[0]:
        return float(chk_map[keys[0]]) * (float(target_cyc) / float(keys[0]))
    for idx in range(1, len(keys)):
        t0, t1 = keys[idx - 1], keys[idx]
        if target_cyc <= t1:
            v0, v1 = float(chk_map[t0]), float(chk_map[t1])
            frac = (float(target_cyc) - float(t0)) / float(t1 - t0)
            return v0 + (v1 - v0) * frac
    return None


def _calc_percentile(sorted_vals, pct=95.0):
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    idx = (float(pct) / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return float(sorted_vals[lo])
    frac = idx - lo
    return float(sorted_vals[lo]) + (float(sorted_vals[hi]) - float(sorted_vals[lo])) * frac


def _read_pim_job_logs(job_log_paths, num_channels, target_time=0, pim_duty_cycle=0.83, dram_cycles=0, pim_streaming=True):
    if not job_log_paths or len(job_log_paths) < num_channels:
        return None
    per_ch_jobs = []
    per_ch_unfin = []
    ch_durs = []
    ch_sched_durs = []
    has_ext_cols = False
    period = int(round(float(target_time) / float(pim_duty_cycle))) if (pim_streaming and target_time > 0 and pim_duty_cycle > 0.0) else 0
    for p in job_log_paths[:num_channels]:
        if not p or not os.path.exists(p):
            return None
        ch_map = {}
        ch_u = {}
        try:
            with open(p, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                fieldnames = set(reader.fieldnames or [])
                has_ext = {'completed', 'sched_start', 'end_clk', 'sched_dur'}.issubset(fieldnames)
                has_ext_cols = has_ext_cols or has_ext
                for row in reader:
                    j_id = int(row['job'])
                    s_clk = int(row['start_clk'])
                    dur = int(row['dur'])
                    if has_ext:
                        comp = int(row['completed']) == 1
                        sc_s = int(row['sched_start'])
                        e_clk = int(row['end_clk'])
                        sc_d = int(row['sched_dur'])
                        if comp:
                            ch_map[j_id] = (s_clk, dur, sc_s, e_clk, sc_d)
                            ch_durs.append(dur)
                            ch_sched_durs.append(sc_d)
                        else:
                            ch_u[j_id] = (s_clk, sc_s, e_clk, sc_d)
                            ch_sched_durs.append(sc_d)
                    else:
                        ch_map[j_id] = (s_clk, dur, s_clk, s_clk + dur, dur)
                        ch_durs.append(dur)
        except Exception:
            return None
        if not ch_map and not ch_u:
            return None
        per_ch_jobs.append(ch_map)
        per_ch_unfin.append(ch_u)

    common_jobs = sorted(set.intersection(*(set(m.keys()) for m in per_ch_jobs))) if all(per_ch_jobs) else []
    s0 = min((m[0][2] if has_ext_cols else m[0][0]) for m in per_ch_jobs if 0 in m) if any(0 in m for m in per_ch_jobs) else 1
    sim_end = (s0 - 1) + dram_cycles if dram_cycles > 0 else max((m[j][3] for m in per_ch_jobs for j in m), default=s0)

    sys_sched_entries = []
    exec_job_durs = []
    if common_jobs:
        for j_id in common_jobs:
            min_act_s = min(m[j_id][0] for m in per_ch_jobs)
            max_end = max(m[j_id][3] for m in per_ch_jobs)
            exec_dur = max(0, max_end - min_act_s)
            sched_s = min(m[j_id][2] for m in per_ch_jobs) if has_ext_cols else (s0 + j_id * period if period > 0 else min_act_s)
            sched_dur = max(0, max_end - sched_s)
            exec_job_durs.append((j_id, exec_dur))
            sys_sched_entries.append((j_id, exec_dur, sched_dur, True))

    if not has_ext_cols:
        ch_sched_durs = []
        for ch_map in per_ch_jobs:
            ch_s0 = ch_map[0][0] if 0 in ch_map else s0
            for j_id, (s_clk, dur, _, e_clk, _) in ch_map.items():
                sc_s = ch_s0 + j_id * period if period > 0 else s_clk
                ch_sched_durs.append(max(0, e_clk - sc_s))

    next_j = (max(common_jobs) + 1) if common_jobs else 0
    if pim_streaming and period > 0 and target_time > 0 and sim_end > s0:
        unfin_ids = sorted(set().union(*(set(u.keys()) for u in per_ch_unfin)))
        if unfin_ids:
            for j_id in unfin_ids:
                if j_id < next_j:
                    continue
                sc_s = s0 + j_id * period
                e_clk = max([u[j_id][2] for u in per_ch_unfin if j_id in u] + [m[j_id][3] for m in per_ch_jobs if j_id in m] + [sim_end])
                sc_d = max(0, e_clk - sc_s)
                sys_sched_entries.append((j_id, None, sc_d, False))
        else:
            j_id = next_j
            while True:
                sc_s = s0 + j_id * period
                if sc_s + target_time <= sim_end:
                    sc_d = max(0, sim_end - sc_s)
                    sys_sched_entries.append((j_id, None, sc_d, False))
                    ch_sched_durs.extend([sc_d] * num_channels)
                    j_id += 1
                else:
                    break
    return sys_sched_entries, exec_job_durs, ch_sched_durs


def _format_missing_jobs(sched_entries, target_time, num_mixes=1):
    # sched_entries: list of (mix_idx, job_idx, sched_dur, completed)
    if target_time <= 0:
        return "none"
    by_mix = {}
    for m_idx, j_idx, sd, comp in sched_entries:
        if (not comp) or sd > target_time:
            by_mix.setdefault(m_idx, []).append(f"{j_idx}" if comp else f"{j_idx}*")
    if not by_mix:
        return "none"
    parts = []
    for m_idx in sorted(by_mix.keys()):
        jlist = ",".join(sorted(by_mix[m_idx], key=lambda x: int(x.rstrip('*'))))
        parts.append(f"mix{m_idx}:sched[{jlist}]")
    return "; ".join(parts)


def analyze_run(stats, target_time=1150000, num_cores=16, num_channels=4, tck_ns=None, pim_only_completion=None, pim_work=65536, host_line_bursts=2, job_log_paths=None, pim_duty_cycle=0.83, pim_streaming=True):
    cpu_cycles = stats.get('ramulator.cpu_cycles', 1)
    dram_cycles = stats.get('ramulator.dram_cycles', 1)
    dram_capacity = int(stats.get('ramulator.dram_capacity', 0))

    core_insts = []
    core_cycs = []
    core_ipcs = []
    total_insts = 0

    for c in range(num_cores):
        rec_insts = stats.get(f'ramulator.record_insts_core_{c}', 0)
        rec_cycs = stats.get(f'ramulator.record_cycs_core_{c}', 0)
        insts = stats.get(f'ramulator.cpu_instructions_core_{c}', 0)
        use_frozen = (rec_insts > 0 and rec_cycs > 0)
        core_insts.append(rec_insts if use_frozen else insts)
        core_cycs.append(rec_cycs if use_frozen else cpu_cycles)
        total_insts += insts
        ipc = (rec_insts / float(rec_cycs)) if use_frozen else (insts / float(cpu_cycles) if cpu_cycles > 0 else 0.0)
        core_ipcs.append(ipc)

    has_frozen = any(stats.get(f'ramulator.record_cycs_core_{c}', 0) > 0 for c in range(num_cores))
    agg_ipc = sum(core_ipcs) if has_frozen else (total_insts / float(cpu_cycles) if cpu_cycles > 0 else 0.0)

    all_cores_active_dcyc = int(stats.get('ramulator.all_cores_active_dram_cycles', 0))
    capped_host_insts = int(stats.get('ramulator.capped_host_instructions', 0))
    if capped_host_insts <= 0:
        capped_host_insts = int(sum(core_insts))

    pim_win_cpu_cycles = stats.get('ramulator.pim_win_cpu_cycles', 0)
    pim_win_dram_cycles = stats.get('ramulator.pim_win_dram_cycles', 0)
    pim_win_total_insts = stats.get('ramulator.pim_win_total_insts', 0)
    win_host_ipc = (pim_win_total_insts / float(pim_win_cpu_cycles)) if pim_win_cpu_cycles > 0 else 0.0

    iso_tgt_cpu_cycles = stats.get('ramulator.iso_tgt_cpu_cycles', 0)
    iso_tgt_dram_cycles = stats.get('ramulator.iso_tgt_dram_cycles', 0)
    iso_tgt_total_insts = stats.get('ramulator.iso_tgt_total_insts', 0)
    iso_tgt_ipc = (iso_tgt_total_insts / float(iso_tgt_cpu_cycles)) if iso_tgt_cpu_cycles > 0 else 0.0

    win_chk_insts = {}
    win_chk_cpu_cycles = {}
    for t in range(50000, 8000001, 50000):
        ik = f'ramulator.win_chk_insts_{t}'
        ck = f'ramulator.win_chk_cpu_cycles_{t}'
        if ik in stats and ck in stats and stats[ck] > 0:
            win_chk_insts[t] = stats[ik]
            win_chk_cpu_cycles[t] = stats[ck]

    job_wins = {}
    win_completed_jobs = []
    win_raw_completed = []
    for j in range(16):
        js = stats.get(f'ramulator.win_job_start_dcyc_{j}', 0)
        je = stats.get(f'ramulator.win_job_end_dcyc_{j}', 0)
        ji = stats.get(f'ramulator.win_job_insts_{j}', 0)
        jc = stats.get(f'ramulator.win_job_cpu_cycles_{j}', 0)
        if je > js:
            win_completed_jobs.append((j, je - js))
            win_raw_completed.append((j, js, je, je - js))
        if je > js and jc > 0:
            job_wins[j] = {'start': js, 'end': je, 'insts': ji, 'cpu_cycles': jc}

    pim_reqs = 0
    pim_bytes = 0
    host_bytes = 0
    win_host_bytes = 0
    steady_win_host_bytes = 0
    steady_win_dcyc_list = []
    pim_hits = 0
    pim_misses = 0
    pim_conflicts = 0
    host_reqs = 0
    total_acts = 0
    total_pim_acts = 0
    total_pres = 0
    total_preas = 0
    total_pim_row_preas = 0
    total_refresh_preas = 0
    total_rds = 0
    total_wrs = 0
    total_prea_stalls = 0
    total_host_turns = 0
    total_pim_turns = 0
    total_host_turn_bursts = 0
    total_host_turn_lines = 0
    total_pim_turn_reqs = 0
    total_eblc_quota_lends = 0
    total_eblc_blp_bypasses = 0
    total_eblc_pim_blp_bypasses = 0
    total_eblc_lent_granted = 0
    total_eblc_lent_consumed = 0
    total_eblc_adapt_lend_0 = 0
    total_eblc_adapt_lend_32 = 0
    total_eblc_adapt_lend_64 = 0
    total_eblc_qos_at_risk_epochs = 0
    total_eblc_qos_blocked_lends = 0
    total_eblc_qos_blocked_blp_cycles = 0
    total_eblc_qos_blocked_opp_host = 0
    total_eblc_qos_pim_boosted_turns = 0
    total_eblc_prea_vetoes = 0
    total_eblc_prea_cooled_acts = 0
    total_eblc_prea_delayed_cycles = 0
    total_eblc_prea_overlap_reqs = 0
    total_stall_refresh = 0
    total_stall_prea_rpab = 0
    total_stall_tras_drain = 0
    total_stall_qos_blp_gated = 0
    total_stall_turn_drain = 0
    total_stall_bank_timing = 0
    total_stall_idle = 0
    total_host_row_hits = 0
    total_host_row_accesses = 0
    total_useless_acts = 0

    ch_pim_reqs = []
    ch_host_reqs = []
    ch_win_host_reqs = []
    ch_acts = []
    ch_pim_acts = []
    ch_pres = []
    ch_preas = []
    ch_pim_row_preas = []
    ch_ref_preas = []
    ch_rds = []
    ch_wrs = []
    ch_prea_stalls = []
    ch_stall_refresh = []
    ch_stall_prea_rpab = []
    ch_stall_tras_drain = []
    ch_stall_qos_blp_gated = []
    ch_stall_turn_drain = []
    ch_stall_bank_timing = []
    ch_stall_idle = []
    ch_bws = []
    ch_host_bws = []
    ch_win_host_bws = []
    ch_pim_cas = []
    ch_host_cas = []
    ch_host_lines = []
    ch_host_burst_hit_rates = []
    ch_hit_rates = []
    ch_host_lat_avgs = []
    ch_host_lat_sums = []
    ch_host_lat_cnts = []
    ch_host_lat_ns = []
    ch_pim_lat_avgs = []
    ch_pim_lat_sums = []
    ch_pim_lat_cnts = []
    ch_pim_lat_ns = []
    ch_pim_exec_lat_avgs = []
    ch_pim_exec_lat_sums = []

    if tck_ns is not None and tck_ns > 0:
        eff_tck_ns = float(tck_ns)
        freq_ghz = 1.0 / eff_tck_ns
    else:
        peak_bw_gbps = float(stats.get('ramulator.maximum_bandwidth', 51200000000)) / 1e9
        freq_ghz = peak_bw_gbps / (num_channels * 4.0) if num_channels > 0 else 3.2
        eff_tck_ns = 1.0 / freq_ghz if freq_ghz > 0 else 0.3125

    for ch in range(num_channels):
        c_req = stats.get(f'ramulator.pim_requests_served_{ch}', 0)
        c_bytes = stats.get(f'ramulator.pim_transaction_bytes_{ch}', 0)
        c_rbytes = stats.get(f'ramulator.read_transaction_bytes_{ch}', 0)
        c_wbytes = stats.get(f'ramulator.write_transaction_bytes_{ch}', 0)
        c_hbytes = c_rbytes + c_wbytes
        c_hits = stats.get(f'ramulator.pim_row_hits_{ch}', 0)
        c_misses = stats.get(f'ramulator.pim_row_misses_{ch}', 0)
        c_conflicts = stats.get(f'ramulator.pim_row_conflicts_{ch}', 0)
        c_host = stats.get(f'ramulator.host_requests_served_{ch}', 0)
        c_act = stats.get(f'ramulator.act_count_{ch}', 0)
        c_useless_act = stats.get(f'ramulator.useless_activates_{ch}_core', 0)
        c_pim_act = stats.get(f'ramulator.pim_act_count_{ch}', 0)
        c_pre = stats.get(f'ramulator.pre_count_{ch}', 0)
        c_prea = stats.get(f'ramulator.prea_count_{ch}', 0)
        c_pim_row_prea = stats.get(f'ramulator.pim_row_prea_count_{ch}', 0)
        c_ref_prea = stats.get(f'ramulator.refresh_prea_count_{ch}', 0)
        c_rd = stats.get(f'ramulator.rd_count_{ch}', 0)
        c_wr = stats.get(f'ramulator.wr_count_{ch}', 0)
        c_prea_stall = stats.get(f'ramulator.prea_stall_cycles_{ch}', 0)
        c_st_ref = stats.get(f'ramulator.stall_refresh_{ch}', 0)
        c_st_rpab = stats.get(f'ramulator.stall_prea_rpab_{ch}', 0)
        c_st_tras = stats.get(f'ramulator.stall_tras_drain_{ch}', 0)
        c_st_qblp = stats.get(f'ramulator.stall_qos_blp_gated_{ch}', 0)
        c_st_tdrn = stats.get(f'ramulator.stall_turn_drain_{ch}', 0)
        c_st_bank = stats.get(f'ramulator.stall_bank_timing_{ch}', 0)
        c_st_idle = stats.get(f'ramulator.stall_idle_{ch}', 0)
        c_win_hreq = stats.get(f'ramulator.pim_win_host_requests_{ch}', 0)
        c_win_hbytes = stats.get(f'ramulator.pim_win_host_read_bytes_{ch}', 0) + stats.get(f'ramulator.pim_win_host_write_bytes_{ch}', 0)
        c_win_hcyc = stats.get(f'ramulator.pim_win_done_dram_cycles_{ch}', 0)
        c_swin_hbytes = stats.get(f'ramulator.pim_steady_win_host_read_bytes_{ch}', 0) + stats.get(f'ramulator.pim_steady_win_host_write_bytes_{ch}', 0)
        c_swin_hcyc = stats.get(f'ramulator.pim_steady_win_dram_cycles_{ch}', 0)

        c_hlat_sum = stats.get(f'ramulator.read_latency_sum_{ch}', 0)
        c_hlat_cnt = stats.get(f'ramulator.host_read_lat_count_{ch}', 0)
        c_hlat_cyc = (c_hlat_sum / float(c_hlat_cnt)) if c_hlat_cnt > 0 else float(stats.get(f'ramulator.read_latency_avg_{ch}', 0.0))

        total_host_turns += stats.get(f'ramulator.host_turns_count_{ch}', 0)
        total_pim_turns += stats.get(f'ramulator.pim_turns_count_{ch}', 0)
        total_host_turn_bursts += stats.get(f'ramulator.host_turn_bursts_sum_{ch}', 0)
        total_host_turn_lines += stats.get(f'ramulator.host_turn_lines_sum_{ch}', 0)
        total_pim_turn_reqs += stats.get(f'ramulator.pim_turn_reqs_sum_{ch}', 0)
        total_eblc_quota_lends += stats.get(f'ramulator.eblc_quota_lends_{ch}', 0)
        total_eblc_blp_bypasses += stats.get(f'ramulator.eblc_blp_bypasses_{ch}', 0)
        total_eblc_pim_blp_bypasses += stats.get(f'ramulator.eblc_pim_blp_bypasses_{ch}', 0)
        total_eblc_lent_granted += stats.get(f'ramulator.eblc_lent_granted_bursts_{ch}', 0)
        total_eblc_lent_consumed += stats.get(f'ramulator.eblc_lent_consumed_bursts_{ch}', 0)
        total_eblc_adapt_lend_0 += stats.get(f'ramulator.eblc_adapt_lend_0_epochs_{ch}', 0)
        total_eblc_adapt_lend_32 += stats.get(f'ramulator.eblc_adapt_lend_32_epochs_{ch}', 0)
        total_eblc_adapt_lend_64 += stats.get(f'ramulator.eblc_adapt_lend_64_epochs_{ch}', 0)
        total_eblc_qos_at_risk_epochs += stats.get(f'ramulator.eblc_qos_at_risk_epochs_{ch}', 0)
        c_blk_lends = stats.get(f'ramulator.eblc_qos_blocked_lends_{ch}', 0)
        c_blk_blp = stats.get(f'ramulator.eblc_qos_blocked_blp_cycles_{ch}', 0)
        total_eblc_qos_blocked_lends += c_blk_lends
        total_eblc_qos_blocked_blp_cycles += c_blk_blp
        total_eblc_qos_blocked_opp_host += stats.get(f'ramulator.eblc_qos_blocked_opp_host_{ch}', c_blk_lends + c_blk_blp)
        total_eblc_qos_pim_boosted_turns += stats.get(f'ramulator.eblc_qos_pim_boosted_turns_{ch}', 0)
        total_eblc_prea_vetoes += stats.get(f'ramulator.eblc_prea_vetoes_{ch}', 0)
        total_eblc_prea_cooled_acts += stats.get(f'ramulator.eblc_prea_cooled_acts_{ch}', 0)
        total_eblc_prea_delayed_cycles += stats.get(f'ramulator.eblc_prea_delayed_cycles_{ch}', 0)
        total_eblc_prea_overlap_reqs += stats.get(f'ramulator.eblc_prea_overlap_reqs_{ch}', 0)

        c_plat_sum = stats.get(f'ramulator.pim_latency_sum_{ch}', 0)
        c_plat_cnt = stats.get(f'ramulator.pim_read_lat_count_{ch}', 0)
        c_plat_cyc = (c_plat_sum / float(c_plat_cnt)) if c_plat_cnt > 0 else float(stats.get(f'ramulator.pim_latency_avg_{ch}', 0.0))
        c_pexec_sum = stats.get(f'ramulator.pim_exec_latency_sum_{ch}', 0)
        c_pexec_cyc = (c_pexec_sum / float(c_plat_cnt)) if c_plat_cnt > 0 else float(stats.get(f'ramulator.pim_exec_latency_avg_{ch}', 0.0))

        pim_reqs += c_req
        pim_bytes += c_bytes
        host_bytes += c_hbytes
        pim_hits += c_hits
        pim_misses += c_misses
        pim_conflicts += c_conflicts
        host_reqs += c_host
        total_acts += c_act
        total_useless_acts += c_useless_act
        total_pim_acts += c_pim_act
        total_pres += c_pre
        total_preas += c_prea
        total_pim_row_preas += c_pim_row_prea
        total_refresh_preas += c_ref_prea
        total_rds += c_rd
        total_wrs += c_wr
        total_prea_stalls += c_prea_stall
        total_stall_refresh += c_st_ref
        total_stall_prea_rpab += c_st_rpab
        total_stall_tras_drain += c_st_tras
        total_stall_qos_blp_gated += c_st_qblp
        total_stall_turn_drain += c_st_tdrn
        total_stall_bank_timing += c_st_bank
        total_stall_idle += c_st_idle
        win_host_bytes += c_win_hbytes
        steady_win_host_bytes += c_swin_hbytes
        if c_swin_hcyc > 0:
            steady_win_dcyc_list.append(c_swin_hcyc)

        ch_bw = (c_bytes / float(dram_cycles)) * freq_ghz if dram_cycles > 0 else 0.0
        ch_hbw = (c_hbytes / float(dram_cycles)) * freq_ghz if dram_cycles > 0 else 0.0
        eff_win_cyc = c_win_hcyc if c_win_hcyc > 0 else pim_win_dram_cycles
        ch_win_hbw = (c_win_hbytes / float(eff_win_cyc)) * freq_ghz if eff_win_cyc > 0 else 0.0
        tot_acc = c_hits + c_misses + c_conflicts
        c_p_cas = c_req
        c_h_cas = max(0, c_rd + c_wr - c_p_cas)
        c_h_lines = c_h_cas / float(max(1, host_line_bursts))
        c_r_hits = stats.get(f'ramulator.read_row_hits_channel_{ch}_core', 0)
        c_r_miss = stats.get(f'ramulator.read_row_misses_channel_{ch}_core', 0)
        c_r_conf = stats.get(f'ramulator.read_row_conflicts_channel_{ch}_core', 0)
        c_w_hits = stats.get(f'ramulator.write_row_hits_channel_{ch}_core', 0)
        c_w_miss = stats.get(f'ramulator.write_row_misses_channel_{ch}_core', 0)
        c_w_conf = stats.get(f'ramulator.write_row_conflicts_channel_{ch}_core', 0)
        c_h_row_hits = c_r_hits + c_w_hits
        c_h_row_tot = c_h_row_hits + c_r_miss + c_r_conf + c_w_miss + c_w_conf
        total_host_row_hits += c_h_row_hits
        total_host_row_accesses += c_h_row_tot
        if c_h_row_tot > 0:
            host_burst_hit_rt = (c_h_row_hits / float(c_h_row_tot)) * 100.0
        elif c_h_cas > 0:
            host_burst_hit_rt = max(0.0, 1.0 - (c_act / float(c_h_cas))) * 100.0
        else:
            host_burst_hit_rt = 0.0
        pim_hit_rt = (1.0 - (c_pim_act / float(c_p_cas))) * 100.0 if c_p_cas > 0 else 0.0

        ch_pim_reqs.append(c_req)
        ch_host_reqs.append(c_host)
        ch_win_host_reqs.append(c_win_hreq)
        ch_acts.append(c_act)
        ch_pim_acts.append(c_pim_act)
        ch_pres.append(c_pre)
        ch_preas.append(c_prea)
        ch_pim_row_preas.append(c_pim_row_prea)
        ch_ref_preas.append(c_ref_prea)
        ch_rds.append(c_rd)
        ch_wrs.append(c_wr)
        ch_prea_stalls.append(c_prea_stall)
        ch_stall_refresh.append(c_st_ref)
        ch_stall_prea_rpab.append(c_st_rpab)
        ch_stall_tras_drain.append(c_st_tras)
        ch_stall_qos_blp_gated.append(c_st_qblp)
        ch_stall_turn_drain.append(c_st_tdrn)
        ch_stall_bank_timing.append(c_st_bank)
        ch_stall_idle.append(c_st_idle)
        ch_bws.append(ch_bw)
        ch_host_bws.append(ch_hbw)
        ch_win_host_bws.append(ch_win_hbw)
        ch_pim_cas.append(c_p_cas)
        ch_host_cas.append(c_h_cas)
        ch_host_lines.append(c_h_lines)
        ch_host_burst_hit_rates.append(host_burst_hit_rt)
        ch_hit_rates.append(pim_hit_rt)
        ch_host_lat_avgs.append(c_hlat_cyc)
        ch_host_lat_sums.append(c_hlat_sum)
        ch_host_lat_cnts.append(c_hlat_cnt)
        ch_host_lat_ns.append(c_hlat_cyc * eff_tck_ns)
        ch_pim_lat_avgs.append(c_plat_cyc)
        ch_pim_lat_sums.append(c_plat_sum)
        ch_pim_lat_cnts.append(c_plat_cnt)
        ch_pim_lat_ns.append(c_plat_cyc * eff_tck_ns)
        ch_pim_exec_lat_avgs.append(c_pexec_cyc)
        ch_pim_exec_lat_sums.append(c_pexec_sum)

    pim_throughput_rpc = pim_reqs / float(dram_cycles) if dram_cycles > 0 else 0.0
    pim_reqs_per_minst = (pim_reqs / (float(capped_host_insts) / 1e6)) if capped_host_insts > 0 else 0.0
    pim_bandwidth_gbps = (pim_bytes / float(dram_cycles)) * freq_ghz if dram_cycles > 0 else 0.0
    host_bandwidth_gbps = (host_bytes / float(dram_cycles)) * freq_ghz if dram_cycles > 0 else 0.0
    if steady_win_dcyc_list and steady_win_host_bytes > 0:
        eff_swin_dcyc = max(steady_win_dcyc_list)
        win_host_bandwidth_gbps = (steady_win_host_bytes / float(eff_swin_dcyc)) * freq_ghz
    else:
        win_host_bandwidth_gbps = (win_host_bytes / float(pim_win_dram_cycles)) * freq_ghz if pim_win_dram_cycles > 0 else 0.0

    host_lat_cycles = _weighted_lat(ch_host_lat_sums, ch_host_lat_cnts, ch_host_lat_avgs)
    pim_lat_cycles = _weighted_lat(ch_pim_lat_sums, ch_pim_lat_cnts, ch_pim_lat_avgs)
    pim_exec_lat_cycles = _weighted_lat(ch_pim_exec_lat_sums, ch_pim_lat_cnts, ch_pim_exec_lat_avgs)
    host_lat_ns = host_lat_cycles * eff_tck_ns
    pim_lat_ns = pim_lat_cycles * eff_tck_ns
    pim_exec_lat_ns = pim_exec_lat_cycles * eff_tck_ns

    # Cross-channel standard deviation (Fig. 9 style)
    if num_channels > 1 and pim_reqs > 0:
        mean_bw = pim_bandwidth_gbps / num_channels
        variance = sum((bw - mean_bw) ** 2 for bw in ch_bws) / num_channels
        std_dev_ch_bw = math.sqrt(variance)
    else:
        std_dev_ch_bw = 0.0

    ch_start_ticks = [stats.get(f'ramulator.pim_start_ticks_{ch}', 0) for ch in range(num_channels)]
    ch_done_ticks = [stats.get(f'ramulator.pim_done_ticks_{ch}', 0) for ch in range(num_channels)]
    ch_completed = [stats.get(f'ramulator.pim_completed_{ch}', 0) for ch in range(num_channels)]
    ch_jobs = [stats.get(f'ramulator.pim_jobs_done_{ch}', 0) for ch in range(num_channels)]
    ch_max_job = [stats.get(f'ramulator.pim_max_job_ticks_{ch}', 0) for ch in range(num_channels)]
    ch_steady_ticks = [stats.get(f'ramulator.pim_steady_mean_ticks_{ch}', 0) for ch in range(num_channels)]
    ch_missed_jobs = [stats.get(f'ramulator.pim_missed_jobs_{ch}', 0) for ch in range(num_channels)]
    pos_starts = [t for t in ch_start_ticks if t > 0]
    pim_start = min(pos_starts) if pos_starts else 0
    pim_completion = max(ch_done_ticks) if ch_done_ticks else 0
    pos_steady = [t for t in ch_steady_ticks if t > 0]
    pim_steady_ticks = max(pos_steady) if pos_steady else pim_completion
    std_vals = pos_steady if len(pos_steady) > 1 else [t for t in ch_done_ticks if t > 0]
    if len(std_vals) > 1:
        mean_std_val = sum(std_vals) / float(len(std_vals))
        ch_pim_std_ticks = math.sqrt(sum((v - mean_std_val) ** 2 for v in std_vals) / float(len(std_vals)))
    else:
        ch_pim_std_ticks = 0.0
    pim_max_job_ticks = max(ch_max_job) if ch_max_job else 0
    job0_pim_bytes = min(pim_bytes, int(pim_work) * 32 * num_channels) if pim_bytes > 0 else 0
    eff_bw_ticks = pim_steady_ticks if pim_steady_ticks > 0 else pim_completion
    active_pim_bw_gbps = (job0_pim_bytes / float(eff_bw_ticks)) * freq_ghz if eff_bw_ticks > 0 else 0.0
    total_pim_cas = pim_reqs
    total_host_cas = max(0, total_rds + total_wrs - total_pim_cas)
    total_host_lines = total_host_cas / float(max(1, host_line_bursts))
    acts_per_host_line = (total_acts / total_host_lines) if total_host_lines > 0 else 0.0
    if total_host_row_accesses > 0:
        host_burst_hit_rate = (total_host_row_hits / float(total_host_row_accesses)) * 100.0
    elif total_host_cas > 0:
        host_burst_hit_rate = max(0.0, 1.0 - (total_acts / float(total_host_cas))) * 100.0
    else:
        host_burst_hit_rate = 0.0
    pim_hit_rate = (1.0 - (total_pim_acts / float(total_pim_cas))) * 100.0 if total_pim_cas > 0 else 0.0

    addr_overflow_requests = int(stats.get('ramulator.addr_overflow_requests', 0))
    def _cv_pct(vec):
        vals = [float(x) for x in vec if isinstance(x, (int, float))]
        if len(vals) < 2:
            return 0.0
        mean_v = sum(vals) / float(len(vals))
        if mean_v <= 0.0:
            return 0.0
        var_v = sum((x - mean_v) ** 2 for x in vals) / float(len(vals))
        return (math.sqrt(var_v) / mean_v) * 100.0
    rank_cv_pct = _cv_pct(stats.get('ramulator.incoming_requests_per_rank_vec', []))
    bg_cv_pct = _cv_pct(stats.get('ramulator.incoming_requests_per_bankgroup_vec', []))
    mean_host_turn_bursts = (total_host_turn_bursts / float(total_host_turns)) if total_host_turns > 0 else 0.0
    mean_host_turn_lines = (total_host_turn_lines / float(total_host_turns)) if total_host_turns > 0 else 0.0
    mean_pim_turn_reqs = (total_pim_turn_reqs / float(total_pim_turns)) if total_pim_turns > 0 else 0.0

    pim_jobs_done = (sum(ch_jobs) / float(num_channels)) if ch_jobs else 0.0
    frac_jobs = (float(pim_reqs) / float(pim_work * num_channels)) if (pim_work > 0 and num_channels > 0) else pim_jobs_done
    mode_preas_per_job = (total_preas / frac_jobs) if frac_jobs > 0 else 0.0
    total_preas_per_job = ((total_preas + total_pim_row_preas) / frac_jobs) if frac_jobs > 0 else 0.0
    pim_missed_jobs = max(ch_missed_jobs) if ch_missed_jobs else 0
    all_pim_completed = bool(ch_completed) and all(c == 1 for c in ch_completed)
    log_parsed = _read_pim_job_logs(
        job_log_paths, num_channels, target_time=target_time,
        pim_duty_cycle=pim_duty_cycle, dram_cycles=dram_cycles, pim_streaming=pim_streaming,
    )
    if log_parsed is not None:
        sched_job_entries, completed_job_durs, ch_sched_durs = log_parsed
    else:
        sched_job_entries = []
        completed_job_durs = win_completed_jobs
        ch_sched_durs = []
        if win_raw_completed or (pim_reqs > 0 and pim_streaming and target_time > 0):
            s0_w = win_raw_completed[0][1] if win_raw_completed else 1
            period_w = int(round(float(target_time) / float(pim_duty_cycle))) if (pim_streaming and target_time > 0 and pim_duty_cycle > 0.0) else 0
            for j_id, js, je, ex_d in win_raw_completed:
                sc_s = (s0_w + j_id * period_w) if period_w > 0 else js
                sched_job_entries.append((j_id, ex_d, max(0, je - sc_s), True))
            if period_w > 0 and target_time > 0 and pim_reqs > 0:
                next_j = (max(j_id for j_id, _, _, _ in win_raw_completed) + 1) if win_raw_completed else 0
                j_id = next_j
                while True:
                    sc_s = s0_w + j_id * period_w
                    if sc_s + target_time <= dram_cycles:
                        sched_job_entries.append((j_id, None, max(0, dram_cycles - sc_s), False))
                        j_id += 1
                    else:
                        break

    sched_steady_vals = [sd for j_id, _, sd, _ in sched_job_entries if j_id >= 1]
    if sched_steady_vals:
        pim_steady_ticks = int(round(sum(sched_steady_vals) / float(len(sched_steady_vals))))
    elif sched_job_entries:
        pim_steady_ticks = int(round(sum(sd for _, _, sd, _ in sched_job_entries) / float(len(sched_job_entries))))

    worst_job_ticks = max((sd for _, _, sd, _ in sched_job_entries), default=(pim_max_job_ticks if pim_max_job_ticks > 0 else pim_completion))
    if sched_job_entries:
        pim_max_job_ticks = worst_job_ticks

    eff_target_num = pim_max_job_ticks if pim_max_job_ticks > 0 else pim_completion
    completion_over_target = (eff_target_num / float(target_time)) if target_time > 0 else 0.0
    steady_over_target = (pim_steady_ticks / float(target_time)) if target_time > 0 else 0.0
    job0_over_target = (pim_completion / float(target_time)) if target_time > 0 else 0.0
    ch_jobs_meeting_qos_pct = (
        (100.0 * sum(1 for d in ch_sched_durs if target_time > 0 and d <= target_time) / float(len(ch_sched_durs)))
        if ch_sched_durs else None
    )
    jobs_completed_count = len(completed_job_durs)
    sched_total_count = len(sched_job_entries)
    unfinished_expired_count = sum(1 for _, _, _, comp in sched_job_entries if not comp)
    jobs_met_qos = sum(1 for _, _, sd, comp in sched_job_entries if comp and target_time > 0 and sd <= target_time)
    jobs_meeting_qos_pct = (
        (100.0 * jobs_met_qos / float(sched_total_count))
        if sched_total_count > 0
        else (100.0 if (all_pim_completed and (eff_target_num <= target_time) and pim_missed_jobs == 0) else 0.0)
    )
    perjob_met_qos = sum(1 for _, d in completed_job_durs if target_time > 0 and d <= target_time)
    perjob_qos_pct = (
        (100.0 * perjob_met_qos / float(jobs_completed_count))
        if jobs_completed_count > 0 else jobs_meeting_qos_pct
    )
    perjob_worst_ticks = max((d for _, d in completed_job_durs), default=pim_completion)
    perjob_worst_over_target = (perjob_worst_ticks / float(target_time)) if target_time > 0 else 0.0
    missing_job_indices_list = [(j, sd, comp) for j, _, sd, comp in sched_job_entries if (not comp) or (target_time > 0 and sd > target_time)]
    worst_job_over_target = (worst_job_ticks / float(target_time)) if target_time > 0 else 0.0
    job_ratios = (
        sorted((sd / float(target_time)) for _, _, sd, _ in sched_job_entries)
        if (sched_job_entries and target_time > 0)
        else ([eff_target_num / float(target_time)] if (eff_target_num > 0 and target_time > 0) else [])
    )
    p95_job_over_target = _calc_percentile(job_ratios, 95.0)
    deadline_miss = (not all_pim_completed) or (worst_job_over_target > 1.0) or (eff_target_num > target_time) or (pim_missed_jobs > 0) or (unfinished_expired_count > 0)
    eff_slow_num = pim_steady_ticks if pim_steady_ticks > 0 else pim_completion
    pim_slowdown = (
        (eff_slow_num / float(pim_only_completion))
        if (pim_only_completion is not None and pim_only_completion > 0)
        else None
    )

    return {
        'cpu_cycles': cpu_cycles,
        'dram_cycles': dram_cycles,
        'dram_capacity': dram_capacity,
        'all_cores_active_dcyc': all_cores_active_dcyc,
        'capped_host_insts': capped_host_insts,
        'pim_reqs_per_minst': pim_reqs_per_minst,
        'tck_ns': eff_tck_ns,
        'total_insts': total_insts,
        'agg_ipc': agg_ipc,
        'core_cycs': core_cycs,
        'core_ipcs': core_ipcs,
        'total_host_lines': total_host_lines,
        'acts_per_host_line': acts_per_host_line,
        'ch_pim_std_ticks': ch_pim_std_ticks,
        'mean_host_turn_bursts': mean_host_turn_bursts,
        'mean_host_turn_lines': mean_host_turn_lines,
        'mean_pim_turn_reqs': mean_pim_turn_reqs,
        'eblc_quota_lends': total_eblc_quota_lends,
        'eblc_blp_bypasses': total_eblc_blp_bypasses,
        'eblc_pim_blp_bypasses': total_eblc_pim_blp_bypasses,
        'eblc_lent_granted': total_eblc_lent_granted,
        'eblc_lent_consumed': total_eblc_lent_consumed,
        'eblc_adapt_lend_0': total_eblc_adapt_lend_0,
        'eblc_adapt_lend_32': total_eblc_adapt_lend_32,
        'eblc_adapt_lend_64': total_eblc_adapt_lend_64,
        'eblc_qos_at_risk_epochs': total_eblc_qos_at_risk_epochs,
        'eblc_qos_blocked_lends': total_eblc_qos_blocked_lends,
        'eblc_qos_blocked_blp_cycles': total_eblc_qos_blocked_blp_cycles,
        'eblc_qos_blocked_opp_host': total_eblc_qos_blocked_opp_host,
        'eblc_qos_pim_boosted_turns': total_eblc_qos_pim_boosted_turns,
        'eblc_prea_vetoes': total_eblc_prea_vetoes,
        'eblc_prea_cooled_acts': total_eblc_prea_cooled_acts,
        'eblc_prea_delayed_cycles': total_eblc_prea_delayed_cycles,
        'eblc_prea_overlap_reqs': total_eblc_prea_overlap_reqs,
        'pim_reqs': pim_reqs,
        'pim_bytes': pim_bytes,
        'host_bytes': host_bytes,
        'pim_hits': pim_hits,
        'pim_misses': pim_misses,
        'pim_conflicts': pim_conflicts,
        'host_reqs': host_reqs,
        'total_acts': total_acts,
        'total_useless_acts': total_useless_acts,
        'total_pim_acts': total_pim_acts,
        'total_pres': total_pres,
        'total_preas': total_preas,
        'total_pim_row_preas': total_pim_row_preas,
        'total_refresh_preas': total_refresh_preas,
        'total_rds': total_rds,
        'total_wrs': total_wrs,
        'total_prea_stalls': total_prea_stalls,
        'total_stall_refresh': total_stall_refresh,
        'total_stall_prea_rpab': total_stall_prea_rpab,
        'total_stall_tras_drain': total_stall_tras_drain,
        'total_stall_qos_blp_gated': total_stall_qos_blp_gated,
        'total_stall_turn_drain': total_stall_turn_drain,
        'total_stall_bank_timing': total_stall_bank_timing,
        'total_stall_idle': total_stall_idle,
        'host_burst_hit_rate': host_burst_hit_rate,
        'pim_hit_rate': pim_hit_rate,
        'addr_overflow_requests': addr_overflow_requests,
        'rank_cv_pct': rank_cv_pct,
        'bg_cv_pct': bg_cv_pct,
        'mode_preas_per_job': mode_preas_per_job,
        'total_preas_per_job': total_preas_per_job,
        'pim_rpc': pim_throughput_rpc,
        'pim_bw_gbps': pim_bandwidth_gbps,
        'active_pim_bw_gbps': active_pim_bw_gbps,
        'host_bw_gbps': host_bandwidth_gbps,
        'win_host_bw_gbps': win_host_bandwidth_gbps,
        'pim_win_cpu_cycles': pim_win_cpu_cycles,
        'pim_win_dram_cycles': pim_win_dram_cycles,
        'win_host_ipc': win_host_ipc,
        'iso_tgt_cpu_cycles': iso_tgt_cpu_cycles,
        'iso_tgt_dram_cycles': iso_tgt_dram_cycles,
        'iso_tgt_ipc': iso_tgt_ipc,
        'win_chk_insts': win_chk_insts,
        'win_chk_cpu_cycles': win_chk_cpu_cycles,
        'job_wins': job_wins,
        'host_lat_cycles': host_lat_cycles,
        'host_lat_ns': host_lat_ns,
        'pim_lat_cycles': pim_lat_cycles,
        'pim_lat_ns': pim_lat_ns,
        'pim_exec_lat_ns': pim_exec_lat_ns,
        'std_dev_ch_bw': std_dev_ch_bw,
        'pim_start': pim_start,
        'pim_completion': pim_completion,
        'pim_steady_ticks': pim_steady_ticks,
        'pim_target_time': target_time,
        'all_pim_completed': all_pim_completed,
        'pim_jobs_done': pim_jobs_done,
        'pim_max_job_ticks': pim_max_job_ticks,
        'pim_missed_jobs': pim_missed_jobs,
        'completion_over_target': completion_over_target,
        'steady_over_target': steady_over_target,
        'job0_over_target': job0_over_target,
        'completed_job_durs': completed_job_durs,
        'sched_job_entries': sched_job_entries,
        'ch_sched_durs': ch_sched_durs,
        'ch_jobs_meeting_qos_pct': ch_jobs_meeting_qos_pct,
        'jobs_completed_count': jobs_completed_count,
        'sched_total_count': sched_total_count,
        'unfinished_expired_count': unfinished_expired_count,
        'jobs_met_qos': jobs_met_qos,
        'jobs_meeting_qos_pct': jobs_meeting_qos_pct,
        'perjob_qos_pct': perjob_qos_pct,
        'perjob_worst_over_target': perjob_worst_over_target,
        'missing_job_indices_list': missing_job_indices_list,
        'worst_job_over_target': worst_job_over_target,
        'p95_job_over_target': p95_job_over_target,
        'deadline_miss': deadline_miss,
        'pim_slowdown': pim_slowdown,
        'ch_pim_reqs': ch_pim_reqs,
        'ch_host_reqs': ch_host_reqs,
        'ch_win_host_reqs': ch_win_host_reqs,
        'ch_acts': ch_acts,
        'ch_pim_acts': ch_pim_acts,
        'ch_pres': ch_pres,
        'ch_preas': ch_preas,
        'ch_pim_row_preas': ch_pim_row_preas,
        'ch_ref_preas': ch_ref_preas,
        'ch_rds': ch_rds,
        'ch_wrs': ch_wrs,
        'ch_prea_stalls': ch_prea_stalls,
        'ch_stall_refresh': ch_stall_refresh,
        'ch_stall_prea_rpab': ch_stall_prea_rpab,
        'ch_stall_tras_drain': ch_stall_tras_drain,
        'ch_stall_qos_blp_gated': ch_stall_qos_blp_gated,
        'ch_stall_turn_drain': ch_stall_turn_drain,
        'ch_stall_bank_timing': ch_stall_bank_timing,
        'ch_stall_idle': ch_stall_idle,
        'ch_bws': ch_bws,
        'ch_host_bws': ch_host_bws,
        'ch_win_host_bws': ch_win_host_bws,
        'ch_host_lat_ns': ch_host_lat_ns,
        'ch_pim_lat_ns': ch_pim_lat_ns,
        'ch_pim_cas': ch_pim_cas,
        'ch_host_cas': ch_host_cas,
        'ch_host_lines': ch_host_lines,
        'ch_host_burst_hit_rates': ch_host_burst_hit_rates,
        'ch_hit_rates': ch_hit_rates
    }

def load_baseline_metrics_from_csvs(
    baseline_dir,
    key,
    m_idx,
    num_mixes,
    target_time,
    num_cores,
    num_channels,
    tck_ns,
    pim_only_completion,
    pim_work=0,
    host_line_bursts=2,
    job_log_paths=None,
    pim_duty_cycle=0.83,
    pim_streaming=True,
):
    """Reconstruct metrics dict from committed _csvs/ when .stats files are absent (e.g. gitignored *.stats)."""
    def _f(d, col, default=0.0):
        v = d.get(col)
        if v is None or v == '' or str(v).strip().upper() == 'N/A':
            return default
        try:
            return float(v)
        except Exception:
            return default

    def _i(d, col, default=0):
        return int(round(_f(d, col, float(default))))

    comp_path = resolve_csv_path(baseline_dir, 'compass_evaluation_metrics.csv')
    comp_row = {}
    if os.path.exists(comp_path):
        with open(comp_path, 'r', newline='') as f:
            for r in csv.DictReader(f):
                if r.get('Key') == key:
                    comp_row = r
                    break

    mix_row = {}
    if num_mixes > 1:
        pm_path = resolve_csv_path(baseline_dir, 'per_mix_summary.csv')
        if os.path.exists(pm_path):
            with open(pm_path, 'r', newline='') as f:
                for r in csv.DictReader(f):
                    if r.get('Key') == key and int(float(r.get('Mix', -1))) == m_idx:
                        mix_row = r
                        break
    src_row = mix_row if mix_row else comp_row

    core_ipcs = [0.0] * num_cores
    core_cycs = [0] * num_cores
    ttl_path = resolve_csv_path(baseline_dir, 'per_core_time_to_limit.csv')
    if os.path.exists(ttl_path):
        with open(ttl_path, 'r', newline='') as f:
            for r in csv.DictReader(f):
                if r.get('Key') == key and int(float(r.get('Mix', 0))) == m_idx:
                    cid = int(float(r.get('Core', -1)))
                    if 0 <= cid < num_cores:
                        core_ipcs[cid] = _f(r, 'Core_IPC', 0.0)
                        core_cycs[cid] = _i(r, 'Time_To_Limit_CPU_Cycles', 0)

    ch_map = {}
    ch_path = resolve_csv_path(baseline_dir, 'per_channel_breakdown.csv')
    if os.path.exists(ch_path):
        with open(ch_path, 'r', newline='') as f:
            for r in csv.DictReader(f):
                if r.get('Key') == key:
                    ch_id = int(float(r.get('Channel', -1)))
                    if 0 <= ch_id < num_channels:
                        ch_map[ch_id] = r

    def _ch_i(col):
        return [_i(ch_map.get(ch, {}), col, 0) for ch in range(num_channels)]

    def _ch_f(col):
        return [_f(ch_map.get(ch, {}), col, 0.0) for ch in range(num_channels)]

    ch_pim_reqs = _ch_i('PIM_Requests')
    ch_host_reqs = _ch_i('Host_Requests')
    ch_win_host_reqs = _ch_i('Win_Host_Requests')
    ch_acts = _ch_i('ACT_Count')
    ch_pim_acts = _ch_i('PIM_ACT_Count')
    ch_pres = _ch_i('PRE_Count')
    ch_preas = _ch_i('PREA_Count')
    ch_pim_row_preas = _ch_i('PIM_Row_PREA_Count')
    ch_ref_preas = _ch_i('Refresh_PREA_Count')
    ch_rds = _ch_i('RD_Count')
    ch_wrs = _ch_i('WR_Count')
    ch_prea_stalls = _ch_i('PREA_Stall_Cycles')
    ch_stall_refresh = _ch_i('Stall_Refresh')
    ch_stall_prea_rpab = _ch_i('Stall_PREA_RPab')
    ch_stall_tras_drain = _ch_i('Stall_tRAS_Drain')
    ch_stall_qos_blp_gated = _ch_i('Stall_QoS_BLP_Gated')
    ch_stall_turn_drain = _ch_i('Stall_Turn_Drain')
    ch_stall_bank_timing = _ch_i('Stall_Bank_Timing')
    ch_stall_idle = _ch_i('Stall_Idle')
    ch_bws = _ch_f('PIM_BW_GBps')
    ch_host_bws = _ch_f('Host_BW_GBps')
    ch_win_host_bws = _ch_f('Win_Host_BW_GBps')
    ch_host_lat_ns = _ch_f('Host_Lat_ns')
    ch_pim_lat_ns = _ch_f('PIM_Lat_ns')
    ch_pim_cas = [0] * num_channels
    ch_host_cas = _ch_i('Host_CAS_Bursts')
    ch_host_lines = _ch_f('Host_Lines_64B')
    ch_host_burst_hit_rates = _ch_f('Host_Burst_Hit_Rate_Pct')
    ch_hit_rates = _ch_f('PIM_Hit_Rate_Pct')

    cpu_cycles = _i(src_row, 'Total_Cycles', 0)
    dram_cycles = _i(src_row, 'Total_DRAM_Cycles', 0)
    agg_ipc = _f(src_row, 'Host_IPC', 0.0)
    total_acts = _i(src_row, 'ACT_Commands', sum(ch_acts))
    acts_per_host_line = _f(src_row, 'ACTs_Per_Host_Line', 0.0)
    total_host_lines = sum(ch_host_lines) if any(ch_host_lines) else (
        (total_acts / acts_per_host_line) if acts_per_host_line > 0 else 0.0
    )
    pim_reqs = _i(mix_row, 'PIM_Requests', 0) if mix_row else 0
    if pim_reqs <= 0 and mix_row and dram_cycles > 0:
        pim_bw_mix = _f(mix_row, 'PIM_BW_GBps', 0.0)
        pim_reqs = int(round(pim_bw_mix * dram_cycles * tck_ns / 32.0)) if pim_bw_mix > 0 else _i(comp_row, 'PIM_Requests', sum(ch_pim_reqs))
    elif pim_reqs <= 0:
        pim_reqs = _i(comp_row, 'PIM_Requests', sum(ch_pim_reqs))
    pim_rpc = (pim_reqs / float(dram_cycles)) if dram_cycles > 0 else 0.0

    pim_completion = _i(comp_row, 'PIM_Completion', 0)
    pim_steady_ticks = _i(src_row, 'PIM_Steady_Ticks', 0)
    pim_max_job_ticks = _i(src_row, 'PIM_Max_Job_Ticks', 0)
    pim_jobs_done = (float(pim_reqs) / float(pim_work * num_channels)) if (pim_work > 0 and num_channels > 0 and pim_reqs > 0) else 0.0

    log_parsed = _read_pim_job_logs(
        job_log_paths, num_channels, target_time=target_time,
        pim_duty_cycle=pim_duty_cycle, dram_cycles=dram_cycles, pim_streaming=pim_streaming,
    )
    if log_parsed is not None:
        sched_job_entries, completed_job_durs, ch_sched_durs = log_parsed
        sched_steady_vals = [sd for j_id, _, sd, _ in sched_job_entries if j_id >= 1]
        if sched_steady_vals:
            pim_steady_ticks = int(round(sum(sched_steady_vals) / float(len(sched_steady_vals))))
        elif sched_job_entries:
            pim_steady_ticks = int(round(sum(sd for _, _, sd, _ in sched_job_entries) / float(len(sched_job_entries))))
        worst_job_ticks = max((sd for _, _, sd, _ in sched_job_entries), default=pim_max_job_ticks)
        if sched_job_entries:
            pim_max_job_ticks = worst_job_ticks
        ch_jobs_meeting_qos_pct = (
            (100.0 * sum(1 for d in ch_sched_durs if target_time > 0 and d <= target_time) / float(len(ch_sched_durs)))
            if ch_sched_durs else None
        )
        jobs_completed_count = len(completed_job_durs)
        sched_total_count = len(sched_job_entries)
        unfinished_expired_count = sum(1 for _, _, _, comp in sched_job_entries if not comp)
        jobs_met_qos = sum(1 for _, _, sd, comp in sched_job_entries if comp and target_time > 0 and sd <= target_time)
        jobs_meeting_qos_pct = (100.0 * jobs_met_qos / float(sched_total_count)) if sched_total_count > 0 else 0.0
        perjob_met_qos = sum(1 for _, d in completed_job_durs if target_time > 0 and d <= target_time)
        perjob_qos_pct = (100.0 * perjob_met_qos / float(jobs_completed_count)) if jobs_completed_count > 0 else jobs_meeting_qos_pct
        perjob_worst_ticks = max((d for _, d in completed_job_durs), default=pim_completion)
        perjob_worst_over_target = (perjob_worst_ticks / float(target_time)) if target_time > 0 else 0.0
        missing_job_indices_list = [(j, sd, comp) for j, _, sd, comp in sched_job_entries if (not comp) or (target_time > 0 and sd > target_time)]
        worst_job_over_target = (worst_job_ticks / float(target_time)) if target_time > 0 else 0.0
        job_ratios = sorted((sd / float(target_time)) for _, _, sd, _ in sched_job_entries) if (sched_job_entries and target_time > 0) else []
        p95_job_over_target = _calc_percentile(job_ratios, 95.0)
        deadline_miss = (worst_job_over_target > 1.0) or (unfinished_expired_count > 0) or (str(src_row.get('Deadline_Miss', '')).lower() == 'true')
    else:
        sched_job_entries = []
        completed_job_durs = []
        ch_sched_durs = []
        ch_jobs_meeting_qos_pct = _f(src_row, 'Ch_Jobs_Meeting_QoS_Pct', None)
        jobs_completed_count = _i(src_row, 'Jobs_Completed', 0)
        sched_total_count = _i(src_row, 'Sched_Total_Jobs', 0)
        unfinished_expired_count = _i(src_row, 'Unfinished_Expired_Jobs', 0)
        jobs_meeting_qos_pct = _f(src_row, 'Jobs_Meeting_QoS_Pct', 0.0)
        jobs_met_qos = int(round(jobs_meeting_qos_pct * sched_total_count / 100.0)) if sched_total_count > 0 else 0
        perjob_qos_pct = _f(src_row, 'PerJob_QoS_Pct', jobs_meeting_qos_pct)
        perjob_worst_over_target = _f(src_row, 'PerJob_Worst_Over_Target', 0.0)
        missing_job_indices_list = []
        worst_job_over_target = _f(src_row, 'Worst_Job_Over_Target', 0.0)
        p95_job_over_target = _f(src_row, 'P95_Job_Over_Target', worst_job_over_target)
        deadline_miss = str(src_row.get('Deadline_Miss', 'False')).strip().lower() == 'true'

    eff_target_num = pim_max_job_ticks if pim_max_job_ticks > 0 else pim_completion
    completion_over_target = _f(src_row, 'Completion_Over_Target', (eff_target_num / float(target_time)) if target_time > 0 else 0.0)
    steady_over_target = _f(src_row, 'Steady_Over_Target', (pim_steady_ticks / float(target_time)) if target_time > 0 else 0.0)
    mean_host_turn_bursts = _f(src_row, 'Mean_Host_Turn_Bursts', 0.0)
    mean_host_turn_lines = _f(comp_row, 'Mean_Host_Turn_Lines', mean_host_turn_bursts / float(max(1, host_line_bursts)))
    mean_pim_turn_reqs = _f(src_row, 'Mean_PIM_Turn_Reqs', 0.0)
    pim_slowdown_raw = src_row.get('PIM_Slowdown')
    pim_slowdown = _f(src_row, 'PIM_Slowdown', None) if (pim_slowdown_raw not in (None, '', 'N/A')) else (
        ((pim_steady_ticks if pim_steady_ticks > 0 else pim_completion) / float(pim_only_completion))
        if (pim_only_completion is not None and pim_only_completion > 0) else None
    )

    return {
        'cpu_cycles': cpu_cycles,
        'dram_cycles': dram_cycles,
        'dram_capacity': 0,
        'all_cores_active_dcyc': 0,
        'capped_host_insts': 0,
        'pim_reqs_per_minst': _f(src_row, 'PIM_Reqs_Per_MInst', 0.0),
        'tck_ns': tck_ns,
        'total_insts': 0,
        'agg_ipc': agg_ipc,
        'core_cycs': core_cycs,
        'core_ipcs': core_ipcs,
        'total_host_lines': total_host_lines,
        'acts_per_host_line': acts_per_host_line,
        'ch_pim_std_ticks': _f(src_row, 'Ch_PIM_Comp_StdDev_Ticks', 0.0),
        'mean_host_turn_bursts': mean_host_turn_bursts,
        'mean_host_turn_lines': mean_host_turn_lines,
        'mean_pim_turn_reqs': mean_pim_turn_reqs,
        'eblc_quota_lends': _i(comp_row, 'EBLC_Quota_Lends', 0),
        'eblc_blp_bypasses': _i(comp_row, 'EBLC_BLP_Bypasses', 0),
        'eblc_pim_blp_bypasses': _i(comp_row, 'EBLC_PIM_BLP_Bypasses', 0),
        'eblc_lent_granted': _i(comp_row, 'EBLC_Lent_Granted_Bursts', 0),
        'eblc_lent_consumed': _i(comp_row, 'EBLC_Lent_Consumed_Bursts', 0),
        'eblc_adapt_lend_0': _i(comp_row, 'EBLC_Adapt_Lend_0_Epochs', 0),
        'eblc_adapt_lend_32': _i(comp_row, 'EBLC_Adapt_Lend_32_Epochs', 0),
        'eblc_adapt_lend_64': _i(comp_row, 'EBLC_Adapt_Lend_64_Epochs', 0),
        'eblc_qos_at_risk_epochs': _i(comp_row, 'EBLC_QoS_At_Risk_Epochs', 0),
        'eblc_qos_blocked_lends': _i(comp_row, 'EBLC_QoS_Blocked_Lends', 0),
        'eblc_qos_blocked_blp_cycles': _i(comp_row, 'EBLC_QoS_Blocked_BLP_Cycles', 0),
        'eblc_qos_blocked_opp_host': _i(comp_row, 'EBLC_QoS_Blocked_Opp_Host', 0),
        'eblc_qos_pim_boosted_turns': _i(comp_row, 'EBLC_QoS_PIM_Boosted_Turns', 0),
        'eblc_prea_vetoes': _i(comp_row, 'EBLC_PREA_Vetoes', 0),
        'eblc_prea_cooled_acts': _i(comp_row, 'EBLC_PREA_Cooled_ACTs', 0),
        'eblc_prea_delayed_cycles': _i(comp_row, 'EBLC_PREA_Delayed_Cycles', 0),
        'eblc_prea_overlap_reqs': _i(comp_row, 'EBLC_PREA_Overlap_Reqs', 0),
        'pim_reqs': pim_reqs,
        'pim_bytes': 0,
        'host_bytes': 0,
        'pim_hits': 0,
        'pim_misses': 0,
        'pim_conflicts': 0,
        'host_reqs': sum(ch_host_reqs),
        'total_acts': total_acts,
        'total_useless_acts': _i(src_row, 'Useless_ACTs', 0),
        'total_pim_acts': _i(src_row, 'PIM_ACT_Commands', sum(ch_pim_acts)),
        'total_pres': _i(src_row, 'PRE_Commands', sum(ch_pres)),
        'total_preas': _i(src_row, 'PREA_Commands', sum(ch_preas)),
        'total_pim_row_preas': _i(src_row, 'PIM_Row_PREAs', sum(ch_pim_row_preas)),
        'total_refresh_preas': _i(src_row, 'Refresh_PREAs', sum(ch_ref_preas)),
        'total_rds': _i(src_row, 'RD_Commands', sum(ch_rds)),
        'total_wrs': _i(src_row, 'WR_Commands', sum(ch_wrs)),
        'total_prea_stalls': _i(src_row, 'PREA_Stall_Cycles', sum(ch_prea_stalls)),
        'total_stall_refresh': _i(comp_row, 'Stall_Refresh', sum(ch_stall_refresh)),
        'total_stall_prea_rpab': _i(comp_row, 'Stall_PREA_RPab', sum(ch_stall_prea_rpab)),
        'total_stall_tras_drain': _i(comp_row, 'Stall_tRAS_Drain', sum(ch_stall_tras_drain)),
        'total_stall_qos_blp_gated': _i(comp_row, 'Stall_QoS_BLP_Gated', sum(ch_stall_qos_blp_gated)),
        'total_stall_turn_drain': _i(comp_row, 'Stall_Turn_Drain', sum(ch_stall_turn_drain)),
        'total_stall_bank_timing': _i(comp_row, 'Stall_Bank_Timing', sum(ch_stall_bank_timing)),
        'total_stall_idle': _i(comp_row, 'Stall_Idle', sum(ch_stall_idle)),
        'host_burst_hit_rate': _f(src_row, 'Host_Burst_Hit_Rate_Pct', 0.0),
        'pim_hit_rate': _f(src_row, 'PIM_Hit_Rate_Pct', 0.0),
        'addr_overflow_requests': _i(src_row, 'Addr_Overflow_Reqs', 0),
        'rank_cv_pct': _f(src_row, 'Rank_CV_Pct', 0.0),
        'bg_cv_pct': _f(src_row, 'BG_CV_Pct', 0.0),
        'mode_preas_per_job': _f(src_row, 'Mode_PREAs_Per_Job', 0.0),
        'total_preas_per_job': _f(src_row, 'Total_PREAs_Per_Job', 0.0),
        'pim_rpc': pim_rpc,
        'pim_bw_gbps': _f(src_row, 'PIM_BW_GBps', 0.0),
        'active_pim_bw_gbps': _f(src_row, 'Active_PIM_BW_GBps', 0.0),
        'host_bw_gbps': _f(src_row, 'Host_BW_GBps', 0.0),
        'win_host_bw_gbps': _f(src_row, 'Win_Host_BW_GBps', 0.0),
        'pim_win_cpu_cycles': 0,
        'pim_win_dram_cycles': 0,
        'win_host_ipc': 0.0,
        'iso_tgt_cpu_cycles': 0,
        'iso_tgt_dram_cycles': 0,
        'iso_tgt_ipc': 0.0,
        'win_chk_insts': {},
        'win_chk_cpu_cycles': {},
        'job_wins': {},
        'host_lat_cycles': 0.0,
        'host_lat_ns': _f(src_row, 'Host_Lat_ns', 0.0),
        'pim_lat_cycles': 0.0,
        'pim_lat_ns': _f(src_row, 'PIM_Lat_ns', 0.0),
        'pim_exec_lat_ns': _f(src_row, 'PIM_Exec_Lat_ns', 0.0),
        'std_dev_ch_bw': _f(comp_row, 'Ch_BW_StdDev', 0.0),
        'pim_start': _i(src_row, 'PIM_Start_Ticks', 0),
        'pim_completion': pim_completion,
        'pim_steady_ticks': pim_steady_ticks,
        'pim_target_time': target_time,
        'all_pim_completed': (unfinished_expired_count == 0),
        'pim_jobs_done': pim_jobs_done,
        'pim_max_job_ticks': pim_max_job_ticks,
        'pim_missed_jobs': 0,
        'completion_over_target': completion_over_target,
        'steady_over_target': steady_over_target,
        'job0_over_target': 0.0,
        'completed_job_durs': completed_job_durs,
        'sched_job_entries': sched_job_entries,
        'ch_sched_durs': ch_sched_durs,
        'ch_jobs_meeting_qos_pct': ch_jobs_meeting_qos_pct,
        'jobs_completed_count': jobs_completed_count,
        'sched_total_count': sched_total_count,
        'unfinished_expired_count': unfinished_expired_count,
        'jobs_met_qos': jobs_met_qos,
        'jobs_meeting_qos_pct': jobs_meeting_qos_pct,
        'perjob_qos_pct': perjob_qos_pct,
        'perjob_worst_over_target': perjob_worst_over_target,
        'missing_job_indices_list': missing_job_indices_list,
        'worst_job_over_target': worst_job_over_target,
        'p95_job_over_target': p95_job_over_target,
        'deadline_miss': deadline_miss,
        'pim_slowdown': pim_slowdown,
        'ch_pim_reqs': ch_pim_reqs,
        'ch_host_reqs': ch_host_reqs,
        'ch_win_host_reqs': ch_win_host_reqs,
        'ch_acts': ch_acts,
        'ch_pim_acts': ch_pim_acts,
        'ch_pres': ch_pres,
        'ch_preas': ch_preas,
        'ch_pim_row_preas': ch_pim_row_preas,
        'ch_ref_preas': ch_ref_preas,
        'ch_rds': ch_rds,
        'ch_wrs': ch_wrs,
        'ch_prea_stalls': ch_prea_stalls,
        'ch_stall_refresh': ch_stall_refresh,
        'ch_stall_prea_rpab': ch_stall_prea_rpab,
        'ch_stall_tras_drain': ch_stall_tras_drain,
        'ch_stall_qos_blp_gated': ch_stall_qos_blp_gated,
        'ch_stall_turn_drain': ch_stall_turn_drain,
        'ch_stall_bank_timing': ch_stall_bank_timing,
        'ch_stall_idle': ch_stall_idle,
        'ch_bws': _ch_f('PIM_BW_GBps'),
        'ch_host_bws': _ch_f('Host_BW_GBps'),
        'ch_win_host_bws': _ch_f('Win_Host_BW_GBps'),
        'ch_host_lat_ns': _ch_f('Host_Lat_ns'),
        'ch_pim_lat_ns': _ch_f('PIM_Lat_ns'),
        'ch_pim_cas': ch_pim_cas,
        'ch_host_cas': ch_host_cas,
        'ch_host_lines': ch_host_lines,
        'ch_host_burst_hit_rates': ch_host_burst_hit_rates,
        'ch_hit_rates': ch_hit_rates,
    }


def build_trace_mixes(traces, cores=16):
    n = len(traces)
    if n < cores:
        return []
    if n == cores:
        return [traces]
    num_mixes = math.ceil(n / cores)
    mixes = []
    for m in range(num_mixes):
        start = m * cores
        chunk = list(traces[start:start + cores])
        if len(chunk) < cores:
            need = cores - len(chunk)
            pool = traces[:start]
            step = len(pool) / float(need)
            pad = [pool[int(i * step)] for i in range(need)]
            chunk.extend(pad)
        mixes.append(chunk)
    return mixes


def compute_mix_comparative(experiments, mix_results, num_cores=None):
    base_m = mix_results['baseline']['metrics']
    base_ipc = base_m['agg_ipc']
    base_core_ipcs = base_m['core_ipcs']
    base_iso_tgt_ipc = base_m['iso_tgt_ipc']
    eff_cores = num_cores if num_cores is not None else len(base_core_ipcs)
    frfcfs_rpc = mix_results['frfcfs']['metrics']['pim_rpc']
    rows = {}
    for exp in experiments:
        key = exp['key']
        m = mix_results[key]['metrics']
        host_ipc = m['agg_ipc']
        iso_tgt_ipc = m['iso_tgt_ipc']
        iso_tgt_slowdown = (
            (1.0 - (iso_tgt_ipc / base_iso_tgt_ipc)) * 100.0
            if (base_iso_tgt_ipc > 0 and iso_tgt_ipc > 0)
            else 0.0
        )
        if key == 'baseline':
            slowdown = 0.0
            wspeedup = 1.0
            harmonic_speedup = 1.0
            worst_core_slowdown = 0.0
            wasted_acts_per_switch = 0.0
            win_host_ipc = 0.0
            base_win_ipc = 0.0
            win_slowdown = 0.0
            tail_win_slowdown = 0.0
            job0_win_slowdown = 0.0
            pim_bw = 0.0
            active_pim_bw = 0.0
            speedup = 0.0
            pim_start = 0
            pim_completion = 0
            pim_steady_ticks = 0
            pim_target_time = 0
            completion_over_target = 0.0
            steady_over_target = 0.0
            job0_over_target = 0.0
            completed_job_durs = []
            sched_job_entries = []
            ch_sched_durs = []
            ch_jobs_meeting_qos_pct = None
            jobs_completed_count = 0
            sched_total_count = 0
            unfinished_expired_count = 0
            jobs_met_qos = 0
            jobs_meeting_qos_pct = 0.0
            perjob_qos_pct = 0.0
            perjob_worst_over_target = 0.0
            missing_job_indices_list = []
            worst_job_over_target = 0.0
            p95_job_over_target = 0.0
            deadline_miss = False
            pim_slowdown = 0.0
            pim_lat_ns = 0.0
            pim_exec_lat_ns = 0.0
        else:
            slowdown = (1.0 - (host_ipc / base_ipc)) * 100.0 if base_ipc > 0 else 0.0
            valid_ratios = [
                (m['core_ipcs'][c] / base_core_ipcs[c])
                for c in range(eff_cores)
                if c < len(base_core_ipcs) and c < len(m['core_ipcs']) and base_core_ipcs[c] > 0 and m['core_ipcs'][c] > 0
            ]
            wspeedup = (sum(valid_ratios) / float(len(valid_ratios))) if valid_ratios else 1.0
            harm_den = sum((1.0 / r) for r in valid_ratios)
            harmonic_speedup = (float(len(valid_ratios)) / harm_den) if (valid_ratios and harm_den > 0) else 1.0
            worst_core_slowdown = max(((1.0 - r) * 100.0 for r in valid_ratios), default=0.0)
            extra_acts = max(0.0, float(m['total_acts']) - base_m['acts_per_host_line'] * float(m['total_host_lines']))
            wasted_acts_per_switch = (extra_acts / float(m['total_preas'])) if m['total_preas'] > 0 else 0.0
            # Primary WinSlow: use all-16-core active jobs (t1 <= all_cores_active_dram_cycles), falling back to Job 0
            # (never exhausted 1-3-core tails). Track late-run steady jobs (j >= 1) separately as TailWin.
            jw = m.get('job_wins', {})
            base_chk_insts = base_m['win_chk_insts']
            base_chk_ccyc = base_m['win_chk_cpu_cycles']
            b_act = base_m.get('all_cores_active_dcyc', 0)
            m_act = m.get('all_cores_active_dcyc', 0)
            active_core_limit = min(b_act, m_act) if (b_act > 0 and m_act > 0) else 0
            active_core_job_stats = []
            tail_job_stats = []
            job0_stat = None
            has_steady_jobs = any(j >= 1 for j in jw.keys())
            for j_idx in sorted(jw.keys()):
                jr = jw[j_idx]
                t0, t1 = jr['start'], jr['end']
                j_ipc = jr['insts'] / float(jr['cpu_cycles']) if jr['cpu_cycles'] > 0 else 0.0
                b_i1 = _interp_checkpoint_val(base_chk_insts, t1)
                b_c1 = _interp_checkpoint_val(base_chk_ccyc, t1)
                b_i0 = _interp_checkpoint_val(base_chk_insts, t0) if t0 > 0 else 0.0
                b_c0 = _interp_checkpoint_val(base_chk_ccyc, t0) if t0 > 0 else 0.0
                if b_i1 is not None and b_c1 is not None and b_i0 is not None and b_c0 is not None and (b_c1 - b_c0) > 0:
                    b_j_ipc = (b_i1 - b_i0) / float(b_c1 - b_c0)
                    if b_j_ipc > 0 and j_ipc > 0:
                        j_sd = (1.0 - (j_ipc / b_j_ipc)) * 100.0
                        if j_idx == 0:
                            job0_stat = (j_ipc, b_j_ipc, j_sd)
                        else:
                            tail_job_stats.append((j_ipc, b_j_ipc, j_sd))
                        if active_core_limit > 0 and t1 <= active_core_limit:
                            active_core_job_stats.append((j_ipc, b_j_ipc, j_sd))
            job0_win_slowdown = job0_stat[2] if job0_stat is not None else None
            if has_steady_jobs:
                tail_win_slowdown = (sum(x[2] for x in tail_job_stats) / len(tail_job_stats)) if tail_job_stats else None
            else:
                tail_win_slowdown = job0_win_slowdown

            use_active = active_core_job_stats if active_core_job_stats else ([job0_stat] if job0_stat is not None else [])
            if use_active:
                win_host_ipc = sum(x[0] for x in use_active) / len(use_active)
                base_win_ipc = sum(x[1] for x in use_active) / len(use_active)
                win_slowdown = sum(x[2] for x in use_active) / len(use_active)
            else:
                win_host_ipc = m['win_host_ipc']
                win_dcyc = m['pim_win_dram_cycles']
                b_inst = _interp_checkpoint_val(base_chk_insts, win_dcyc)
                b_ccyc = _interp_checkpoint_val(base_chk_ccyc, win_dcyc)
                base_win_ipc = (b_inst / b_ccyc) if (b_inst is not None and b_ccyc is not None and b_ccyc > 0) else 0.0
                win_slowdown = (
                    (1.0 - (win_host_ipc / base_win_ipc)) * 100.0
                    if (base_win_ipc > 0 and win_host_ipc > 0)
                    else None
                )
            pim_bw = m['pim_bw_gbps']
            active_pim_bw = m['active_pim_bw_gbps']
            speedup = (m['pim_rpc'] / frfcfs_rpc) if frfcfs_rpc > 0 else 1.0
            pim_start = m['pim_start']
            pim_completion = m['pim_completion']
            pim_steady_ticks = m['pim_steady_ticks']
            pim_target_time = m['pim_target_time']
            completion_over_target = m['completion_over_target']
            steady_over_target = m['steady_over_target']
            job0_over_target = m['job0_over_target']
            completed_job_durs = m['completed_job_durs']
            sched_job_entries = m['sched_job_entries']
            ch_sched_durs = m['ch_sched_durs']
            ch_jobs_meeting_qos_pct = m['ch_jobs_meeting_qos_pct']
            jobs_completed_count = m['jobs_completed_count']
            sched_total_count = m['sched_total_count']
            unfinished_expired_count = m['unfinished_expired_count']
            jobs_met_qos = m['jobs_met_qos']
            jobs_meeting_qos_pct = m['jobs_meeting_qos_pct']
            perjob_qos_pct = m['perjob_qos_pct']
            perjob_worst_over_target = m['perjob_worst_over_target']
            missing_job_indices_list = m['missing_job_indices_list']
            worst_job_over_target = m['worst_job_over_target']
            p95_job_over_target = m['p95_job_over_target']
            deadline_miss = m['deadline_miss']
            pim_slowdown = m['pim_slowdown']
            pim_lat_ns = m['pim_lat_ns']
            pim_exec_lat_ns = m['pim_exec_lat_ns']
        rows[key] = {
            'host_ipc': host_ipc,
            'slowdown': slowdown,
            'wspeedup': wspeedup,
            'harmonic_speedup': harmonic_speedup,
            'worst_core_slowdown': worst_core_slowdown,
            'acts_per_host_line': m['acts_per_host_line'],
            'wasted_acts_per_switch': wasted_acts_per_switch,
            'ch_pim_std_ticks': m['ch_pim_std_ticks'],
            'mean_host_turn_bursts': m['mean_host_turn_bursts'],
            'mean_host_turn_lines': m['mean_host_turn_lines'],
            'mean_pim_turn_reqs': m['mean_pim_turn_reqs'],
            'eblc_quota_lends': m['eblc_quota_lends'],
            'eblc_blp_bypasses': m['eblc_blp_bypasses'],
            'eblc_pim_blp_bypasses': m['eblc_pim_blp_bypasses'],
            'eblc_lent_granted': m['eblc_lent_granted'],
            'eblc_lent_consumed': m['eblc_lent_consumed'],
            'eblc_adapt_lend_0': m['eblc_adapt_lend_0'],
            'eblc_adapt_lend_32': m['eblc_adapt_lend_32'],
            'eblc_adapt_lend_64': m['eblc_adapt_lend_64'],
            'eblc_qos_at_risk_epochs': m['eblc_qos_at_risk_epochs'],
            'eblc_qos_blocked_lends': m['eblc_qos_blocked_lends'],
            'eblc_qos_blocked_blp_cycles': m['eblc_qos_blocked_blp_cycles'],
            'eblc_qos_blocked_opp_host': m['eblc_qos_blocked_opp_host'],
            'eblc_qos_pim_boosted_turns': m['eblc_qos_pim_boosted_turns'],
            'eblc_prea_vetoes': m['eblc_prea_vetoes'],
            'eblc_prea_cooled_acts': m['eblc_prea_cooled_acts'],
            'eblc_prea_delayed_cycles': m['eblc_prea_delayed_cycles'],
            'eblc_prea_overlap_reqs': m['eblc_prea_overlap_reqs'],
            'core_cycs': m['core_cycs'],
            'win_host_ipc': win_host_ipc,
            'base_win_ipc': base_win_ipc,
            'win_slowdown': win_slowdown,
            'tail_win_slowdown': tail_win_slowdown,
            'job0_win_slowdown': job0_win_slowdown,
            'pim_reqs_per_minst': m['pim_reqs_per_minst'],
            'iso_tgt_ipc': iso_tgt_ipc,
            'iso_tgt_slowdown': iso_tgt_slowdown,
            'win_dram_cycles': m['pim_win_dram_cycles'],
            'pim_reqs': m['pim_reqs'],
            'pim_bw_gbps': pim_bw,
            'active_pim_bw_gbps': active_pim_bw,
            'host_bw_gbps': m['host_bw_gbps'],
            'win_host_bw_gbps': m['win_host_bw_gbps'],
            'host_lat_ns': m['host_lat_ns'],
            'pim_lat_ns': pim_lat_ns,
            'pim_exec_lat_ns': pim_exec_lat_ns,
            'pim_speedup': speedup,
            'acts': m['total_acts'],
            'useless_acts': m['total_useless_acts'],
            'pim_acts': m['total_pim_acts'],
            'pres': m['total_pres'],
            'preas': m['total_preas'],
            'pim_row_preas': m['total_pim_row_preas'],
            'refresh_preas': m['total_refresh_preas'],
            'rds': m['total_rds'],
            'wrs': m['total_wrs'],
            'prea_stalls': m['total_prea_stalls'],
            'stall_refresh': m['total_stall_refresh'],
            'stall_prea_rpab': m['total_stall_prea_rpab'],
            'stall_tras_drain': m['total_stall_tras_drain'],
            'stall_qos_blp_gated': m['total_stall_qos_blp_gated'],
            'stall_turn_drain': m['total_stall_turn_drain'],
            'stall_bank_timing': m['total_stall_bank_timing'],
            'stall_idle': m['total_stall_idle'],
            'host_burst_hit_rate': m['host_burst_hit_rate'],
            'pim_hit_rate': m['pim_hit_rate'],
            'addr_overflow_requests': m['addr_overflow_requests'],
            'rank_cv_pct': m['rank_cv_pct'],
            'bg_cv_pct': m['bg_cv_pct'],
            'mode_preas_per_job': m['mode_preas_per_job'],
            'total_preas_per_job': m['total_preas_per_job'],
            'pim_start': pim_start,
            'pim_completion': pim_completion,
            'pim_steady_ticks': pim_steady_ticks,
            'pim_target_time': pim_target_time,
            'pim_jobs_done': m['pim_jobs_done'],
            'pim_max_job_ticks': m['pim_max_job_ticks'],
            'pim_missed_jobs': m['pim_missed_jobs'],
            'dram_capacity': m['dram_capacity'],
            'completion_over_target': completion_over_target,
            'steady_over_target': steady_over_target,
            'job0_over_target': job0_over_target,
            'completed_job_durs': completed_job_durs,
            'sched_job_entries': sched_job_entries,
            'ch_sched_durs': ch_sched_durs,
            'ch_jobs_meeting_qos_pct': ch_jobs_meeting_qos_pct,
            'jobs_completed_count': jobs_completed_count,
            'sched_total_count': sched_total_count,
            'unfinished_expired_count': unfinished_expired_count,
            'jobs_met_qos': m['jobs_met_qos'],
            'jobs_meeting_qos_pct': m['jobs_meeting_qos_pct'],
            'perjob_qos_pct': perjob_qos_pct,
            'perjob_worst_over_target': perjob_worst_over_target,
            'missing_job_indices_list': m['missing_job_indices_list'],
            'worst_job_over_target': m['worst_job_over_target'],
            'p95_job_over_target': m['p95_job_over_target'],
            'deadline_miss': deadline_miss,
            'pim_slowdown': pim_slowdown,
            'ch_std': m['std_dev_ch_bw'],
            'cpu_cycles': m['cpu_cycles'],
            'dram_cycles': m['dram_cycles'],
            'core_ipcs': m['core_ipcs'],
            'ch_pim_reqs': m['ch_pim_reqs'],
            'ch_host_reqs': m['ch_host_reqs'],
            'ch_win_host_reqs': m['ch_win_host_reqs'],
            'ch_acts': m['ch_acts'],
            'ch_pim_acts': m['ch_pim_acts'],
            'ch_pres': m['ch_pres'],
            'ch_preas': m['ch_preas'],
            'ch_pim_row_preas': m['ch_pim_row_preas'],
            'ch_ref_preas': m['ch_ref_preas'],
            'ch_rds': m['ch_rds'],
            'ch_wrs': m['ch_wrs'],
            'ch_prea_stalls': m['ch_prea_stalls'],
            'ch_stall_refresh': m['ch_stall_refresh'],
            'ch_stall_prea_rpab': m['ch_stall_prea_rpab'],
            'ch_stall_tras_drain': m['ch_stall_tras_drain'],
            'ch_stall_qos_blp_gated': m['ch_stall_qos_blp_gated'],
            'ch_stall_turn_drain': m['ch_stall_turn_drain'],
            'ch_stall_bank_timing': m['ch_stall_bank_timing'],
            'ch_stall_idle': m['ch_stall_idle'],
            'ch_bws': m['ch_bws'],
            'ch_host_bws': m['ch_host_bws'],
            'ch_win_host_bws': m['ch_win_host_bws'],
            'ch_host_lat_ns': m['ch_host_lat_ns'],
            'ch_pim_lat_ns': m['ch_pim_lat_ns'],
            'ch_pim_cas': m['ch_pim_cas'],
            'ch_host_cas': m['ch_host_cas'],
            'ch_host_lines': m['ch_host_lines'],
            'ch_host_burst_hit_rates': m['ch_host_burst_hit_rates'],
            'ch_hit_rates': m['ch_hit_rates'],
        }
    return rows


def resolve_stats_path(dir_path, filename, for_write=False):
    """Return path inside _stats/<filename>, falling back to legacy <dir_path>/<filename> on read."""
    sub_path = os.path.join(dir_path, '_stats', filename)
    root_path = os.path.join(dir_path, filename)
    if for_write:
        return sub_path
    if os.path.exists(sub_path):
        return sub_path
    if os.path.exists(root_path):
        return root_path
    return sub_path


def resolve_csv_path(dir_path, filename, for_write=False):
    """Return path inside _csvs/<filename>, falling back to legacy <dir_path>/<filename> on read."""
    sub_path = os.path.join(dir_path, '_csvs', filename)
    root_path = os.path.join(dir_path, filename)
    if for_write:
        return sub_path
    if os.path.exists(sub_path):
        return sub_path
    if os.path.exists(root_path):
        return root_path
    return sub_path


def build_run_signature(args, eff_cpu_tick, eff_mem_tick, expected_insts_in_force, rerun_keys_set, base_clk):
    """Return canonical config signature and readable variant slug for isolated output folders."""
    eblc_cfg = None
    if args.include_eblc:
        eblc_cfg = {
            'eblc_lending': args.eblc_lending,
            'eblc_adaptive_lending': args.eblc_adaptive_lending,
            'eblc_decouple_base_n': args.eblc_decouple_base_n,
            'eblc_blp': args.eblc_blp,
            'eblc_qos': args.eblc_qos,
            'eblc_qos_warm_start': args.eblc_qos_warm_start,
            'eblc_qos_max_p_mult': args.eblc_qos_max_p_mult if args.eblc_qos_max_p_mult is not None else 2,
            'eblc_prea_look': args.eblc_prea_look,
            'eblc_prea_look_max_age': args.eblc_prea_look_max_age,
            'eblc_prea_look_min_dwell': args.eblc_prea_look_min_dwell,
            'eblc_prea_look_cool_win': args.eblc_prea_look_cool_win,
            'eblc_prea_look_max_pim_veto': args.eblc_prea_look_max_pim_veto,
            'eblc_qos_thresh_low': args.eblc_qos_thresh_low,
            'eblc_qos_thresh_recover': args.eblc_qos_thresh_recover,
            'eblc_qos_thresh_high_exit': args.eblc_qos_thresh_high_exit,
            'eblc_qos_thresh_high': args.eblc_qos_thresh_high,
            'eblc_qos_ema_alpha': args.eblc_qos_ema_alpha,
            'eblc_max_turn_lend': args.eblc_max_turn_lend,
            'eblc_max_epoch_lend': args.eblc_max_epoch_lend,
        }
    signature = {
        'suite': args.suite,
        'mix': args.mix,
        'target_multiplier': args.target_multiplier if args.target_time is None else None,
        'target_time': args.target_time,
        'pim_work': args.pim_work,
        'cpu_tick': eff_cpu_tick,
        'mem_tick': eff_mem_tick,
        'random_seed': args.random_seed,
        'expected_limit_insts': expected_insts_in_force,
        'pim_scope': args.pim_scope,
        'n_limit': args.n_limit,
        'p_limit': args.p_limit,
        'blc_target_margin': args.blc_target_margin,
        'pim_readq_cap': args.pim_readq_cap,
        'include_sharedq_100': bool(args.include_sharedq_100),
        'protect_actq_banks': args.protect_actq_banks,
        'include_eblc': bool(args.include_eblc),
        'rerun_keys': sorted(rerun_keys_set) if args.baseline_dir else None,
        'eblc': eblc_cfg,
    }

    has_variant_flags = any([
        args.baseline_dir is not None,
        args.include_eblc,
        args.eblc_parity_check,
        args.pim_scope != 'channel',
        args.n_limit is not None,
        args.p_limit is not None,
        args.blc_target_margin is not None,
        args.protect_actq_banks is not None,
        args.pim_readq_cap is not None,
        args.include_sharedq_100,
        args.expected_insts is not None,
        args.pim_work is not None,
    ])

    clk_tag = ""
    if (eff_cpu_tick, eff_mem_tick) != (base_clk['cpu_tick'], base_clk['mem_tick']):
        clk_tag = f"_clk{eff_cpu_tick}to{eff_mem_tick}"

    if args.mix != 'all' and args.suite == 'spec2006':
        regime_tag = f"intensity_{args.mix}{clk_tag}"
    else:
        target_tag = f"target{args.target_time}" if args.target_time is not None else f"target{args.target_multiplier:g}"
        if target_tag == "target3":
            target_tag = "target3.0"
        regime_tag = f"{target_tag}{clk_tag}"
    if args.expected_insts is not None:
        regime_tag += f"_inst{expected_insts_in_force}"
    if args.pim_work is not None:
        regime_tag += f"_w{args.pim_work}"

    parts = []
    if args.baseline_dir is not None:
        if args.include_eblc and rerun_keys_set == {'eblc'}:
            parts.append('eblc')
        else:
            parts.append('rerun_' + '-'.join(sorted(rerun_keys_set)))
    else:
        parts.append('all' if args.include_eblc else 'baselines')

    if args.pim_scope != 'channel':
        parts.append(f"scope_{args.pim_scope}")
    if args.protect_actq_banks is not None:
        parts.append(f"pa_{args.protect_actq_banks}")
    if args.n_limit is not None:
        parts.append(f"n{args.n_limit}")
    if args.p_limit is not None:
        parts.append(f"p{args.p_limit}")
    if args.blc_target_margin is not None:
        parts.append(f"m{int(round(args.blc_target_margin * 100))}")
    if args.pim_readq_cap is not None:
        parts.append(f"rcap{int(round(args.pim_readq_cap * 100))}")
    if args.include_sharedq_100:
        parts.append('sq100')

    if args.include_eblc:
        if args.eblc_blp == 'on':
            parts.append('blp')
        if args.eblc_qos == 'on':
            q_parts = ['qos']
            p_mult = args.eblc_qos_max_p_mult if args.eblc_qos_max_p_mult is not None else 2
            if p_mult != 2:
                q_parts.append(f"p{64 * p_mult}")
            if args.eblc_qos_warm_start == 'on':
                q_parts.append('warm')
            threshs = (
                args.eblc_qos_thresh_low,
                args.eblc_qos_thresh_recover,
                args.eblc_qos_thresh_high_exit,
                args.eblc_qos_thresh_high,
            )
            if any(v is not None for v in threshs):
                lo = args.eblc_qos_thresh_low if args.eblc_qos_thresh_low is not None else 0.0
                re = args.eblc_qos_thresh_recover if args.eblc_qos_thresh_recover is not None else round(lo + 0.03, 4)
                he = args.eblc_qos_thresh_high_exit if args.eblc_qos_thresh_high_exit is not None else round(lo + 0.04, 4)
                hi = args.eblc_qos_thresh_high if args.eblc_qos_thresh_high is not None else round(lo + 0.06, 4)
                if abs(re - (lo + 0.03)) < 1e-6 and abs(he - (lo + 0.04)) < 1e-6 and abs(hi - (lo + 0.06)) < 1e-6:
                    gb_cent = int(round(lo * 100))
                    if abs(lo * 100 - gb_cent) < 1e-4:
                        q_parts.append(f"gb{gb_cent:02d}")
                    else:
                        q_parts.append(f"gb{lo:g}")
                else:
                    q_parts.append(f"th_{lo:g}_{re:g}_{he:g}_{hi:g}")
            else:
                q_parts.append('gb00')
            if args.eblc_qos_ema_alpha is not None:
                q_parts.append(f"ema{args.eblc_qos_ema_alpha:g}")
            parts.append('_'.join(q_parts))
        if args.eblc_prea_look == 'on':
            p_parts = ['prea']
            if args.eblc_prea_look_max_age is not None:
                p_parts.append(f"age{args.eblc_prea_look_max_age}")
            if args.eblc_prea_look_min_dwell is not None:
                p_parts.append(f"dw{args.eblc_prea_look_min_dwell}")
            if args.eblc_prea_look_cool_win is not None:
                p_parts.append(f"cw{args.eblc_prea_look_cool_win}")
            if args.eblc_prea_look_max_pim_veto is not None:
                p_parts.append(f"vt{args.eblc_prea_look_max_pim_veto}")
            parts.append('_'.join(p_parts))
        if args.eblc_lending == 'off':
            parts.append('lend_off')
        else:
            l_tag = 'adapt' if args.eblc_adaptive_lending == 'on' else f"s{args.eblc_max_epoch_lend if args.eblc_max_epoch_lend is not None else 32}"
            if args.eblc_decouple_base_n == 'on':
                l_tag += '_dec'
            if args.eblc_max_turn_lend is not None:
                l_tag += f"_tl{args.eblc_max_turn_lend}"
            parts.append(l_tag)
    if args.eblc_parity_check:
        parts.append('parity')

    variant_slug = '_'.join(parts)
    if len(variant_slug) > 96:
        sig_hash = hashlib.sha1(json.dumps(signature, sort_keys=True).encode('utf-8')).hexdigest()[:8]
        variant_slug = f"{variant_slug[:84]}_{sig_hash}"
    return signature, has_variant_flags, regime_tag, variant_slug


def check_results_dir_safety(results_dir, baseline_src_dir, signature, args, base_expected_insts):
    """Prevent overwriting or mixing incompatible results inside results_dir."""
    if args.reparse:
        return
    if baseline_src_dir is not None and os.path.abspath(results_dir) == os.path.abspath(baseline_src_dir):
        print(
            f"[ERROR] Refusing to write results into read-only --baseline-dir '{results_dir}'. "
            f"Omit --out-dir to auto-route into an isolated folder, or pass a separate --out-dir."
        )
        sys.exit(1)
    if not os.path.isdir(results_dir):
        return

    manifest_path = os.path.join(results_dir, 'run_manifest.json')
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, 'r') as mf:
                old_manifest = json.load(mf)
            old_sig = old_manifest.get('signature', {})
            diffs = []
            for k in sorted(set(old_sig.keys()) | set(signature.keys())):
                if old_sig.get(k) != signature.get(k):
                    diffs.append(f"{k}: existing={old_sig.get(k)!r} vs new={signature.get(k)!r}")
            if diffs and not args.force_overwrite:
                print(
                    f"[ERROR] Output directory '{results_dir}' already holds results for a DIFFERENT configuration:\n  "
                    + "\n  ".join(diffs[:8])
                    + "\nUse a fresh --out-dir, omit --out-dir for automatic folder isolation, or pass --force-overwrite."
                )
                sys.exit(1)
        except SystemExit:
            raise
        except Exception as exc:
            if not args.force_overwrite:
                print(f"[ERROR] Could not verify '{manifest_path}': {exc}. Refusing to overwrite without --force-overwrite.")
                sys.exit(1)
        return

    existing_stats = sorted(
        glob.glob(os.path.join(results_dir, '*.stats'))
        + glob.glob(os.path.join(results_dir, '_stats', '*.stats'))
    )
    if existing_stats and not args.force_overwrite:
        if not args.reuse_existing:
            print(
                f"[ERROR] Output directory '{results_dir}' already contains {len(existing_stats)} existing .stats file(s) "
                f"from an earlier run. Refusing to overwrite or mix results without --force-overwrite "
                f"(or pass --reuse-existing only if continuing that exact same configuration)."
            )
            sys.exit(1)
        # Verify legacy folder's provenance / _cfgs match current seed and instruction limit before reusing
        for bcfg_path in sorted(glob.glob(os.path.join(results_dir, '_cfgs', '*.cfg'))):
            bcfg_name = os.path.basename(bcfg_path)
            if 'exp_pim_only' in bcfg_name or 'exp_eblc_parity_' in bcfg_name:
                continue
            bcfg_info = read_cfg_clock(bcfg_path)
            bcfg_seed = bcfg_info.get('random_seed', 0)
            bcfg_insts = bcfg_info.get('expected_limit_insts', base_expected_insts)
            if bcfg_seed != signature['random_seed'] or bcfg_insts != signature['expected_limit_insts']:
                print(
                    f"[ERROR] Existing config '{bcfg_path}' in '{results_dir}' has seed={bcfg_seed}, insts={bcfg_insts:,}, "
                    f"which conflicts with current seed={signature['random_seed']}, insts={signature['expected_limit_insts']:,}."
                )
                sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description='ComPASS Full Policy Evaluation Suite')
    parser.add_argument('--suite', choices=['spec2006', 'spec2026'], default='spec2006',
                        help='Benchmark trace suite to evaluate (default: spec2006)')
    parser.add_argument('--trace-dir', default=None, help='Override trace directory')
    parser.add_argument('--out-dir', default=None, help='Override output results directory')
    parser.add_argument('--pim-work', type=int, default=None, help='Override pim_work per channel from base config')
    parser.add_argument('--target-time', type=int, default=None, help='Override pim_target_time explicitly (disables dynamic PIM-Only scaling)')
    parser.add_argument('--target-multiplier', type=float, default=2.15, help='Dynamic QoS target = multiplier * PIM-Only completion ticks (default: 2.15)')
    parser.add_argument('--cpu-tick', type=int, default=None, help='Override cpu_tick (e.g. 1 for 3.2 GHz sensitivity)')
    parser.add_argument('--mem-tick', type=int, default=None, help='Override mem_tick (e.g. 1 for 3.2 GHz sensitivity)')
    parser.add_argument('--pim-readq-cap', type=float, default=None, help='Override default FR-FCFS/BATCH PIM readq share cap (default: 0.50)')
    parser.add_argument('--include-sharedq-100', action='store_true', help='Also run 100%% shared readq variants (frfcfs_100pct, batch_100pct)')
    parser.add_argument('--include-eblc', action='store_true', help='Also include E-BLC in evaluation tables and CSVs')
    parser.add_argument('--eblc-lending', choices=['on', 'off'], default='on', help='Set eblc_lending when --include-eblc is passed (default: on)')
    parser.add_argument('--eblc-adaptive-lending', choices=['on', 'off'], default='off', help='Set eblc_adaptive_lending over {0,32,64} when --include-eblc is passed (default: off)')
    parser.add_argument('--eblc-decouple-base-n', choices=['on', 'off'], default='off', help='Decouple base_N updates from lending-induced step-downs when --include-eblc is passed (default: off)')
    parser.add_argument('--eblc-blp', choices=['on', 'off'], default='off', help='Set eblc_blp when --include-eblc is passed (default: off)')
    parser.add_argument('--eblc-qos', choices=['on', 'off'], default='off', help='Set eblc_qos when --include-eblc is passed (default: off)')
    parser.add_argument('--eblc-qos-warm-start', choices=['on', 'off'], default='off', help='Carry over qos_at_risk / P boost across back-to-back boosted PIM jobs (default: off)')
    parser.add_argument('--eblc-qos-max-p-mult', type=int, default=None, help='Max P boost multiplier under eblc_qos (2=128 default, 4=256)')
    parser.add_argument('--eblc-prea-look', choices=['on', 'off'], default='off', help='Set eblc_prea_look when --include-eblc is passed (default: off)')
    parser.add_argument('--eblc-prea-look-max-age', type=int, default=None, help='Set eblc_prea_look_max_age DRAM cycles for E-BLC PREA lookahead')
    parser.add_argument('--eblc-prea-look-min-dwell', type=int, default=None, help='Set eblc_prea_look_min_dwell host bursts before PREA lookahead exit')
    parser.add_argument('--eblc-prea-look-cool-win', type=int, default=None, help='Set eblc_prea_look_cool_win DRAM cycles cooldown for PREA lookahead')
    parser.add_argument('--eblc-prea-look-max-pim-veto', type=int, default=None, help='Set eblc_prea_look_max_pim_veto max consecutive vetoed PIM hits per turn')
    parser.add_argument('--eblc-qos-thresh-low', type=float, default=None, help='Set eblc_qos_thresh_low slack threshold (default: controller 0.00)')
    parser.add_argument('--eblc-qos-thresh-recover', type=float, default=None, help='Set eblc_qos_thresh_recover slack threshold (default: controller 0.03)')
    parser.add_argument('--eblc-qos-thresh-high-exit', type=float, default=None, help='Set eblc_qos_thresh_high_exit slack threshold (default: controller 0.04)')
    parser.add_argument('--eblc-qos-thresh-high', type=float, default=None, help='Set eblc_qos_thresh_high slack threshold (default: controller 0.06)')
    parser.add_argument('--eblc-qos-ema-alpha', type=float, default=None, help='Set eblc_qos_ema_alpha EMA smoothing factor (default: controller 0.25)')
    parser.add_argument('--eblc-max-turn-lend', type=int, default=None, help='Set eblc_max_turn_lend per host turn for E-BLC (default: controller default 16)')
    parser.add_argument('--eblc-max-epoch-lend', type=int, default=None, help='Set eblc_max_epoch_lend per tREFI epoch for E-BLC (default: controller default 32)')
    parser.add_argument('--baseline-dir', default=None, help='Reuse already-run PIM-Only and baseline policies (.stats / _pim_jobs) from this read-only directory; only run E-BLC into --out-dir')
    parser.add_argument('--n-limit', type=int, default=None, help='Override initial/static host turn quota n_limit on BLC schedulers (ST-BLC, AT-BLC, E-BLC)')
    parser.add_argument('--p-limit', type=int, default=None, help='Override PIM turn quota p_limit on BLC schedulers (ST-BLC, AT-BLC, E-BLC)')
    parser.add_argument('--blc-target-margin', type=float, default=None, help='Override BLC progress target fraction of pim_target_time (default: 0.90)')
    parser.add_argument('--pim-scope', choices=['channel', 'rank', 'eblc_rank'], default='channel', help='PIM mode tracking scope for generated configs (default: channel)')
    parser.add_argument('--protect-actq-banks', choices=['on', 'off'], default=None, help='Explicitly set protect_actq_banks on BLC schedulers (for rank control ablations; omitted by default)')
    parser.add_argument('--rerun-keys', nargs='+', default=None, help='When --baseline-dir is set, force re-running these policy keys into --out-dir (e.g. --rerun-keys atblc eblc)')
    parser.add_argument('--reuse-existing', action='store_true', help='Reuse existing .stats in results_dir when present instead of re-running')
    parser.add_argument('--eblc-parity-check', action='store_true', help='Run E-BLC (all flags off) on Mix 0 and verify byte-level parity with AT-BLC')
    parser.add_argument('--mix', choices=['all', 'high', 'medium', 'low'], default='all', help='SPEC2006 host-intensity mix subset (default: all)')
    parser.add_argument('--expected-insts', type=int, default=None, help='Override expected_limit_insts per core (default: 8,000,000 for --mix low, 2,000,000 otherwise)')
    parser.add_argument('--random-seed', type=int, default=0, help='Random seed for Memory physical page translation (default: 0)')
    parser.add_argument('--force-overwrite', action='store_true', help='Allow writing into an existing output directory whose recorded config differs')
    parser.add_argument('--workers', type=int, default=1, help='Number of parallel Ramulator worker processes across policies/mixes (default: 1)')
    parser.add_argument('--reparse', action='store_true', help='Regenerate tables/CSVs from existing .stats files in results_dir without running simulations')
    args = parser.parse_args()

    baseline_src_dir = None
    if args.baseline_dir:
        baseline_src_dir = args.baseline_dir if os.path.isabs(args.baseline_dir) else os.path.join(os.path.dirname(os.path.abspath(__file__)), args.baseline_dir)
    rerun_keys_set = set(args.rerun_keys) if args.rerun_keys else {'eblc'}

    base_dir = os.path.dirname(os.path.abspath(__file__))
    configs_dir = os.path.join(base_dir, 'configs')
    base_cfg = os.path.join(configs_dir, 'LPDDR5-PIM.cfg')
    default_clk = read_cfg_clock(base_cfg)
    base_expected_insts = default_clk.get('expected_limit_insts', 2000000)
    eff_expected_insts = args.expected_insts
    if eff_expected_insts is None:
        if args.suite == 'spec2006' and args.mix == 'low':
            eff_expected_insts = 8000000
            print("[MIX-LOW] Setting expected_limit_insts=8,000,000 so low-intensity co-run executes >= 3 PIM jobs.")
        elif args.target_time is None and args.target_multiplier >= 2.0:
            eff_expected_insts = 6000000
            print(f"[LOOSE-TARGET] Setting expected_limit_insts=6,000,000 at {args.target_multiplier:g}x so run executes >= 10 PIM jobs.")
    expected_insts_in_force = eff_expected_insts if eff_expected_insts is not None else base_expected_insts

    if baseline_src_dir is not None:
        base_seed_mismatches = []
        base_inst_mismatches = []
        checked_seed_evidence = False
        bprov_path = os.path.join(baseline_src_dir, 'baseline_provenance.json')
        if os.path.exists(bprov_path):
            try:
                with open(bprov_path, 'r') as bpf:
                    bprov = json.load(bpf)
                checked_seed_evidence = True
                prov_seed = int(bprov.get('random_seed', 0))
                if prov_seed != args.random_seed:
                    base_seed_mismatches.append(f"baseline_provenance.json random_seed={prov_seed}")
                if 'expected_limit_insts' in bprov:
                    prov_insts = int(bprov['expected_limit_insts'])
                    if prov_insts != expected_insts_in_force:
                        base_inst_mismatches.append(f"baseline_provenance.json expected_limit_insts={prov_insts:,}")
            except Exception as exc:
                print(f"[WARNING] Could not read baseline_provenance.json in '{baseline_src_dir}': {exc}")
        for bcfg_path in sorted(glob.glob(os.path.join(baseline_src_dir, '_cfgs', '*.cfg'))):
            bcfg_name = os.path.basename(bcfg_path)
            if 'exp_pim_only' in bcfg_name or 'exp_eblc_parity_' in bcfg_name:
                continue
            key_part = bcfg_name.split('exp_', 1)[-1][:-4] if 'exp_' in bcfg_name and bcfg_name.endswith('.cfg') else bcfg_name
            if key_part in rerun_keys_set:
                continue
            checked_seed_evidence = True
            bcfg_info = read_cfg_clock(bcfg_path)
            bcfg_seed = bcfg_info.get('random_seed', 0)
            if bcfg_seed != args.random_seed:
                base_seed_mismatches.append(f"{bcfg_name}={bcfg_seed}")
            bcfg_insts = bcfg_info.get('expected_limit_insts', base_expected_insts)
            if bcfg_insts != expected_insts_in_force:
                base_inst_mismatches.append(f"{bcfg_name}={bcfg_insts:,}")
        if not checked_seed_evidence and args.random_seed != 0:
            base_seed_mismatches.append("no baseline_provenance.json or _cfgs/*.cfg found (assumed seed=0)")
        if base_seed_mismatches:
            msg = (
                f"Seed mismatch between --random-seed={args.random_seed} and --baseline-dir '{baseline_src_dir}' "
                f"({', '.join(base_seed_mismatches[:4])}). Each seed needs its own Baseline-to-AT-BLC run "
                f"(only PIM-Only is seed-invariant)."
            )
            if args.reparse:
                print(f"[WARNING] {msg}")
            else:
                print(f"[ERROR] {msg}")
                sys.exit(1)
        if base_inst_mismatches:
            msg = (
                f"Instruction-limit mismatch between current run ({expected_insts_in_force:,}) and --baseline-dir "
                f"'{baseline_src_dir}' ({', '.join(base_inst_mismatches[:4])}). Re-run baselines at matching expected_limit_insts."
            )
            if args.reparse:
                print(f"[WARNING] {msg}")
            else:
                print(f"[ERROR] {msg}")
                sys.exit(1)
    eff_cpu_tick = args.cpu_tick if args.cpu_tick is not None else default_clk['cpu_tick']
    eff_mem_tick = args.mem_tick if args.mem_tick is not None else default_clk['mem_tick']
    clk_tag = ""
    if (eff_cpu_tick, eff_mem_tick) != (default_clk['cpu_tick'], default_clk['mem_tick']):
        clk_tag = f"_clk{eff_cpu_tick}to{eff_mem_tick}"
    seed_tag = f"_seed{args.random_seed}" if args.random_seed != 0 else ""

    run_signature, has_variant_flags, regime_tag, variant_slug = build_run_signature(
        args, eff_cpu_tick, eff_mem_tick, expected_insts_in_force, rerun_keys_set, default_clk
    )

    seed_root = os.path.join(base_dir, 'results', f'seed{args.random_seed}')
    if args.out_dir:
        results_dir = args.out_dir if os.path.isabs(args.out_dir) else os.path.join(base_dir, args.out_dir)
    elif has_variant_flags:
        if args.include_eblc and args.eblc_qos == 'on':
            warm_dir = 'warm_on' if args.eblc_qos_warm_start == 'on' else 'warm_off'
            results_dir = os.path.join(
                seed_root, 'eblc', args.suite, regime_tag, warm_dir, variant_slug
            )
        else:
            results_dir = os.path.join(
                seed_root, 'eblc', args.suite, regime_tag, variant_slug
            )
    elif args.mix != 'all' and args.suite == 'spec2006':
        results_dir = os.path.join(seed_root, args.suite, f'intensity_{args.mix}{clk_tag}')
    else:
        target_tag = f"target{args.target_time}" if args.target_time is not None else f"target{args.target_multiplier:g}"
        if target_tag == "target3":
            target_tag = "target3.0"
        results_dir = os.path.join(seed_root, args.suite, f"{target_tag}{clk_tag}")

    check_results_dir_safety(results_dir, baseline_src_dir, run_signature, args, base_expected_insts)
    print(f"[OUT-DIR] {results_dir}")

    os.makedirs(results_dir, exist_ok=True)
    run_cfgs_dir = os.path.join(results_dir, '_cfgs')
    os.makedirs(run_cfgs_dir, exist_ok=True)
    run_stats_dir = os.path.join(results_dir, '_stats')
    os.makedirs(run_stats_dir, exist_ok=True)
    run_csv_dir = os.path.join(results_dir, '_csvs')
    os.makedirs(run_csv_dir, exist_ok=True)
    manifest_path = os.path.join(results_dir, 'run_manifest.json')
    if not args.reparse:
        with open(manifest_path, 'w') as mf:
            json.dump({
                'status': 'in_progress',
                'timestamp': datetime.now().isoformat(),
                'out_dir': os.path.abspath(results_dir),
                'baseline_dir': os.path.abspath(baseline_src_dir) if baseline_src_dir else None,
                'signature': run_signature,
            }, mf, indent=2)

    if args.trace_dir:
        trace_dir = args.trace_dir if os.path.isabs(args.trace_dir) else os.path.join(base_dir, args.trace_dir)
        traces = sorted(glob.glob(os.path.join(trace_dir, '*.trace')))
    elif args.suite == 'spec2026':
        trace_dir = os.path.join(base_dir, 'cputraces', 'spec2026_traces')
        traces = sorted(glob.glob(os.path.join(trace_dir, '*.trace')))
    else:
        trace_dir = os.path.join(base_dir, 'cputraces', '16core_traces')
        traces = [
            os.path.join(trace_dir, 'core0_mcf.trace'),
            os.path.join(trace_dir, 'core1_lbm.trace'),
            os.path.join(trace_dir, 'core2_milc.trace'),
            os.path.join(trace_dir, 'core3_leslie3d.trace'),
            os.path.join(trace_dir, 'core4_soplex.trace'),
            os.path.join(trace_dir, 'core5_gemsfdtd.trace'),
            os.path.join(trace_dir, 'core6_libquantum.trace'),
            os.path.join(trace_dir, 'core7_omnetpp.trace'),
            os.path.join(trace_dir, 'core8_bzip2.trace'),
            os.path.join(trace_dir, 'core9_zeusmp.trace'),
            os.path.join(trace_dir, 'core10_gromacs.trace'),
            os.path.join(trace_dir, 'core11_cactusadm.trace'),
            os.path.join(trace_dir, 'core12_hmmer.trace'),
            os.path.join(trace_dir, 'core13_sjeng.trace'),
            os.path.join(trace_dir, 'core14_h264ref.trace'),
            os.path.join(trace_dir, 'core15_xalancbmk.trace'),
        ]

    if len(traces) < 16:
        print(f"Error: Expected at least 16 .trace files in '{trace_dir}', found {len(traces)}.")
        sys.exit(1)

    if args.suite == 'spec2006' and args.mix != 'all':
        intensity_groups = {
            'high': ['milc', 'lbm', 'zeusmp', 'mcf', 'omnetpp', 'libquantum'],
            'medium': ['soplex', 'leslie3d', 'cactusadm', 'xalancbmk', 'gemsfdtd'],
            'low': ['hmmer', 'bzip2', 'gromacs', 'h264ref', 'sjeng'],
        }
        wanted = intensity_groups[args.mix]
        matched = []
        for w in wanted:
            for tp in traces:
                if f"_{w}." in os.path.basename(tp) or os.path.basename(tp).startswith(w):
                    matched.append(tp)
                    break
        if len(matched) < len(wanted):
            print(f"Error: Could not find all {args.mix}-intensity SPEC2006 traces ({wanted}).")
            sys.exit(1)
        mixes = [[matched[i % len(matched)] for i in range(16)]]
    else:
        mixes = build_trace_mixes(traces, cores=16)

    base_clk = dict(default_clk)
    if args.cpu_tick is not None or args.mem_tick is not None:
        if args.cpu_tick is not None:
            base_clk['cpu_tick'] = args.cpu_tick
        if args.mem_tick is not None:
            base_clk['mem_tick'] = args.mem_tick
        if base_clk['mem_tick'] > 0:
            base_clk['cpu_freq_ghz'] = base_clk['dram_freq_ghz'] * (base_clk['cpu_tick'] / float(base_clk['mem_tick']))
    pim_work = (
        args.pim_work
        if args.pim_work is not None
        else int(read_cfg_value(base_cfg, 'pim_work', 65536))
    )
    target_time = (
        args.target_time
        if args.target_time is not None
        else int(read_cfg_value(base_cfg, 'pim_target_time', 1150000))
    )
    # Run inside a staging cwd so Controller.h's relative "results/<pol>_N_timeline_ch*.csv"
    # writes into results_dir without clobbering concurrent runs.
    stage_cwd = tempfile.mkdtemp(prefix='ram_eval_')
    os.makedirs(os.path.join(stage_cwd, 'results'), exist_ok=True)
    ramulator_bin = os.path.join(base_dir, 'ramulator')
    exec_bin = ramulator_bin
    if os.name == 'posix':
        tmp_bin = os.path.join(stage_cwd, 'ramulator_eval_bin')
        shutil.copy2(ramulator_bin, tmp_bin)
        os.chmod(tmp_bin, 0o755)
        exec_bin = tmp_bin
    cfg_prefix = 'spec2026_' if args.suite == 'spec2026' else ''
    if args.suite == 'spec2026':
        suite_label = (
            f"{len(traces)} SPEC CPU2026 Traces"
            if len(mixes) == 1
            else f"{len(traces)} SPEC CPU2026 Traces ({len(mixes)}x16-Core Mixes Avg)"
        )
    elif args.mix != 'all':
        suite_label = f"16 Cores (SPEC2006 {args.mix.upper()} Host-Intensity Mix)"
    else:
        suite_label = '16 SPEC CPU2006 Traces'

    experiments = [
        {
            'name': 'Baseline (Host Standalone)',
            'key': 'baseline',
            'pim': False,
            'policy': 'FR-FCFS',
            'work': 0
        },
        {
            'name': 'FR-FCFS (Shared Queue 50%)',
            'key': 'frfcfs',
            'pim': True,
            'policy': 'FR-FCFS',
            'work': pim_work,
            'pim_readq_cap': args.pim_readq_cap if args.pim_readq_cap is not None else 0.50,
        },
        {
            'name': 'Batch (PAR-BS, 50% Cap)',
            'key': 'batch',
            'pim': True,
            'policy': 'BATCH',
            'work': pim_work,
            'pim_readq_cap': args.pim_readq_cap if args.pim_readq_cap is not None else 0.50,
        },
        {
            'name': 'Throughput Balancer (ST-BLC)'
                    + (f" [N={args.n_limit}]" if (args.n_limit is not None and (baseline_src_dir is None or 'stblc' in rerun_keys_set)) else '')
                    + (f" [P={args.p_limit}]" if (args.p_limit is not None and (baseline_src_dir is None or 'stblc' in rerun_keys_set)) else '')
                    + (f" [protect_actq={args.protect_actq_banks}]" if (args.protect_actq_banks is not None and (baseline_src_dir is None or 'stblc' in rerun_keys_set)) else ''),
            'key': 'stblc',
            'pim': True,
            'policy': 'ST_BLC',
            'work': pim_work,
            'n_limit': args.n_limit,
            'p_limit': args.p_limit,
            'protect_actq_banks': args.protect_actq_banks,
        },
        {
            'name': 'Throughput Balancer (AT-BLC)'
                    + (f" [N={args.n_limit}]" if (args.n_limit is not None and (baseline_src_dir is None or 'atblc' in rerun_keys_set)) else '')
                    + (f" [P={args.p_limit}]" if (args.p_limit is not None and (baseline_src_dir is None or 'atblc' in rerun_keys_set)) else '')
                    + (f" [margin={args.blc_target_margin:.2f}]" if (args.blc_target_margin is not None and (baseline_src_dir is None or 'atblc' in rerun_keys_set)) else '')
                    + (f" [protect_actq={args.protect_actq_banks}]" if (args.protect_actq_banks is not None and (baseline_src_dir is None or 'atblc' in rerun_keys_set)) else ''),
            'key': 'atblc',
            'pim': True,
            'policy': 'AT_BLC',
            'work': pim_work,
            'n_limit': args.n_limit,
            'p_limit': args.p_limit,
            'blc_target_margin': args.blc_target_margin,
            'protect_actq_banks': args.protect_actq_banks,
        },
    ]
    if args.include_eblc:
        eblc_active_parts = []
        if args.eblc_lending == 'on':
            l_tag = 'AdaptLend' if args.eblc_adaptive_lending == 'on' else 'Lending'
            if args.eblc_decouple_base_n == 'on':
                l_tag += '+DecoupleN'
            eblc_active_parts.append(l_tag)
        if args.eblc_blp == 'on':
            eblc_active_parts.append('BLP')
        if args.eblc_qos == 'on':
            q_tag = 'QoS'
            if args.eblc_qos_warm_start == 'on':
                q_tag += '+Warm'
            if args.eblc_qos_max_p_mult is not None and args.eblc_qos_max_p_mult != 2:
                q_tag += f'+P{64 * args.eblc_qos_max_p_mult}'
            eblc_active_parts.append(q_tag)
        if args.eblc_prea_look == 'on':
            eblc_active_parts.append('PREA')
        if args.protect_actq_banks is not None:
            eblc_active_parts.append(f'protect_actq={args.protect_actq_banks}')
        eblc_label = f"E-BLC ({'+'.join(eblc_active_parts)})" if eblc_active_parts else "E-BLC (Flags Off)"
        experiments.append({
            'name': eblc_label,
            'key': 'eblc',
            'pim': True,
            'policy': 'E_BLC',
            'work': pim_work,
            'n_limit': args.n_limit,
            'p_limit': args.p_limit,
            'eblc_lending': args.eblc_lending,
            'eblc_adaptive_lending': args.eblc_adaptive_lending,
            'eblc_decouple_base_n': args.eblc_decouple_base_n,
            'eblc_blp': args.eblc_blp,
            'eblc_qos': args.eblc_qos,
            'eblc_qos_warm_start': args.eblc_qos_warm_start,
            'eblc_qos_max_p_mult': args.eblc_qos_max_p_mult,
            'eblc_prea_look': args.eblc_prea_look,
            'eblc_prea_look_max_age': args.eblc_prea_look_max_age,
            'eblc_prea_look_min_dwell': args.eblc_prea_look_min_dwell,
            'eblc_prea_look_cool_win': args.eblc_prea_look_cool_win,
            'eblc_prea_look_max_pim_veto': args.eblc_prea_look_max_pim_veto,
            'eblc_qos_thresh_low': args.eblc_qos_thresh_low,
            'eblc_qos_thresh_recover': args.eblc_qos_thresh_recover,
            'eblc_qos_thresh_high_exit': args.eblc_qos_thresh_high_exit,
            'eblc_qos_thresh_high': args.eblc_qos_thresh_high,
            'eblc_qos_ema_alpha': args.eblc_qos_ema_alpha,
            'eblc_max_turn_lend': args.eblc_max_turn_lend,
            'eblc_max_epoch_lend': args.eblc_max_epoch_lend,
            'protect_actq_banks': args.protect_actq_banks,
        })
    if args.include_sharedq_100:
        experiments.insert(2, {
            'name': 'FR-FCFS (Shared Queue 100%)',
            'key': 'frfcfs_100',
            'pim': True,
            'policy': 'FR-FCFS',
            'work': pim_work,
            'pim_readq_cap': 1.0,
        })
        experiments.insert(4, {
            'name': 'Batch (PAR-BS, 100% Cap)',
            'key': 'batch_100',
            'pim': True,
            'policy': 'BATCH',
            'work': pim_work,
            'pim_readq_cap': 1.0,
        })

    # PIM-only reference run with near-idle host trace (or load existing stats under --reparse / --baseline-dir / --reuse-existing)
    pim_only_src_dir = baseline_src_dir if baseline_src_dir else results_dir
    pim_only_cfg = os.path.join(pim_only_src_dir, '_cfgs', f"{cfg_prefix}exp_pim_only.cfg")
    pim_only_stats_file = resolve_stats_path(pim_only_src_dir, "exp_pim_only.stats", for_write=False)
    local_pim_only_exists = os.path.exists(resolve_stats_path(results_dir, "exp_pim_only.stats", for_write=False))
    baseline_csv_exists = (baseline_src_dir is not None) and os.path.exists(
        resolve_csv_path(baseline_src_dir, "compass_evaluation_metrics.csv")
    )
    can_run_local_pim_only = (not os.path.exists(pim_only_stats_file)) and (not args.reparse) and baseline_csv_exists
    if (args.reparse or baseline_src_dir is not None or (args.reuse_existing and local_pim_only_exists)) and not can_run_local_pim_only:
        if not os.path.exists(pim_only_stats_file):
            print(f"Error: Expected existing PIM-Only stats at '{pim_only_stats_file}'")
            sys.exit(1)
        legacy_cfg = os.path.join(configs_dir, f"{cfg_prefix}exp_pim_only.cfg")
        local_cfg = os.path.join(run_cfgs_dir, f"{cfg_prefix}exp_pim_only.cfg")
        use_cfg = pim_only_cfg if os.path.exists(pim_only_cfg) else (local_cfg if os.path.exists(local_cfg) else (legacy_cfg if os.path.exists(legacy_cfg) else base_cfg))
        pim_only_clk = read_cfg_clock(use_cfg)
        print(f"[REUSE] Loaded PIM-Only stats from '{pim_only_stats_file}'")
    else:
        print("\n=======================================================")
        print("Running Reference: PIM-Only (near-idle host trace)")
        print("=======================================================")
        idle_trace_path = os.path.join(stage_cwd, 'idle_host.trace')
        with open(idle_trace_path, 'w') as f:
            f.write("1000000000 0\n")
        pim_only_cfg_write = os.path.join(run_cfgs_dir, f"{cfg_prefix}exp_pim_only.cfg") if baseline_src_dir is not None else pim_only_cfg
        create_config(
            base_cfg,
            pim_only_cfg_write,
            pim=True,
            policy='FR-FCFS',
            pim_work=pim_work,
            target_time=target_time,
            blc_lambda=0.01,
            pim_only=True,
            cpu_tick=args.cpu_tick,
            mem_tick=args.mem_tick,
            pim_scope=args.pim_scope,
            random_seed=args.random_seed,
        )
        pim_only_clk = read_cfg_clock(pim_only_cfg_write)
        pim_only_stats_file = resolve_stats_path(results_dir, "exp_pim_only.stats", for_write=True)
        print_clock_banner(pim_only_clk, target_time=target_time, prefix=" exp=pim_only")
        pim_only_cmd = [exec_bin, pim_only_cfg_write, "--mode=cpu", "--stats", pim_only_stats_file, idle_trace_path]
        pim_only_ret = subprocess.run(pim_only_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=stage_cwd)
        if pim_only_ret.returncode != 0:
            print("Error running PIM-Only reference:")
            print(pim_only_ret.stdout)
            sys.exit(1)
    pim_only_metrics = analyze_run(
        parse_stats(pim_only_stats_file),
        target_time=target_time,
        num_cores=1,
        num_channels=pim_only_clk['channels'],
        tck_ns=pim_only_clk['tck_ns'],
        pim_work=pim_work,
        host_line_bursts=pim_only_clk.get('host_line_bursts', 2),
        pim_duty_cycle=pim_only_clk.get('pim_duty_cycle', 0.83),
        pim_streaming=pim_only_clk.get('pim_streaming', True),
    )
    pim_only_completion = pim_only_metrics['pim_completion']
    if args.target_time is None and pim_only_completion > 0:
        target_time = max(1, int(round(args.target_multiplier * pim_only_completion)))
        target_note = f"{args.target_multiplier:.2f}x PIM-Only"
    else:
        target_note = "explicit override"
    print(
        f"[PIM-ONLY] dram_capacity={pim_only_metrics['dram_capacity']:,}B "
        f"({pim_only_metrics['dram_capacity'] / (1024.0**3):.2f}GiB), "
        f"pim_start={pim_only_metrics['pim_start']} ticks, "
        f"pim_completion={pim_only_completion} ticks ({pim_only_completion * pim_only_clk['tck_ns'] / 1e6:.4f} ms), "
        f"pim_lat={pim_only_metrics['pim_lat_ns']:.2f}ns, "
        f"active_bw={pim_only_metrics['active_pim_bw_gbps']:.2f}GB/s, "
        f"cmds(PIM-ACT={pim_only_metrics['total_pim_acts']}, PIMRowPREA={pim_only_metrics['total_pim_row_preas']}, "
        f"RefPREA={pim_only_metrics['total_refresh_preas']}, RD={pim_only_metrics['total_rds']}, Stall={pim_only_metrics['total_prea_stalls']}), "
        f"overflow={pim_only_metrics['addr_overflow_requests']}, "
        f"all_completed={pim_only_metrics['all_pim_completed']}"
    )
    print(
        f"[TARGET] pim_target_time={target_time} ticks ({target_time * pim_only_clk['tck_ns'] / 1e6:.4f} ms) "
        f"[{target_note}]"
    )

    all_mix_comps = []
    per_mix_csv_rows = []
    per_bench_accum = {}  # bench -> policy_key -> list of (ipc, base_ipc)

    pending_jobs = []
    written_cfgs = set()
    for m_idx, mix_traces in enumerate(mixes):
        mix_tag = f"_mix{m_idx}" if len(mixes) > 1 else ""
        for exp in experiments:
            key = exp['key']
            use_baseline_src = (baseline_src_dir is not None and key not in rerun_keys_set)
            exp_src_dir = baseline_src_dir if use_baseline_src else results_dir
            cfg_file = os.path.join(exp_src_dir, '_cfgs', f"{cfg_prefix}exp_{key}.cfg")
            existing_stats_file = resolve_stats_path(exp_src_dir, f"exp_{key}{mix_tag}.stats", for_write=False)
            stats_file = existing_stats_file if (args.reparse or use_baseline_src or (args.reuse_existing and os.path.exists(existing_stats_file))) else resolve_stats_path(exp_src_dir, f"exp_{key}{mix_tag}.stats", for_write=True)
            if args.reparse or use_baseline_src or (args.reuse_existing and os.path.exists(existing_stats_file)):
                continue
            if cfg_file not in written_cfgs:
                create_config(
                    base_cfg, cfg_file, pim=exp['pim'], policy=exp['policy'],
                    pim_work=exp['work'], target_time=target_time, blc_lambda=0.01,
                    blc_target_margin=exp.get('blc_target_margin'),
                    n_limit=exp.get('n_limit'), p_limit=exp.get('p_limit'),
                    pim_readq_cap=exp.get('pim_readq_cap'),
                    cpu_tick=args.cpu_tick, mem_tick=args.mem_tick, pim_scope=args.pim_scope,
                    eblc_lending=exp.get('eblc_lending'), eblc_adaptive_lending=exp.get('eblc_adaptive_lending'),
                    eblc_decouple_base_n=exp.get('eblc_decouple_base_n'), eblc_blp=exp.get('eblc_blp'),
                    eblc_qos=exp.get('eblc_qos'), eblc_qos_warm_start=exp.get('eblc_qos_warm_start'),
                    eblc_qos_max_p_mult=exp.get('eblc_qos_max_p_mult'), eblc_prea_look=exp.get('eblc_prea_look'),
                    eblc_max_turn_lend=exp.get('eblc_max_turn_lend'),
                    eblc_max_epoch_lend=exp.get('eblc_max_epoch_lend'),
                    eblc_prea_look_max_age=exp.get('eblc_prea_look_max_age'),
                    eblc_prea_look_min_dwell=exp.get('eblc_prea_look_min_dwell'),
                    eblc_prea_look_cool_win=exp.get('eblc_prea_look_cool_win'),
                    eblc_prea_look_max_pim_veto=exp.get('eblc_prea_look_max_pim_veto'),
                    eblc_qos_thresh_low=exp.get('eblc_qos_thresh_low'),
                    eblc_qos_thresh_recover=exp.get('eblc_qos_thresh_recover'),
                    eblc_qos_thresh_high_exit=exp.get('eblc_qos_thresh_high_exit'),
                    eblc_qos_thresh_high=exp.get('eblc_qos_thresh_high'),
                    eblc_qos_ema_alpha=exp.get('eblc_qos_ema_alpha'),
                    protect_actq_banks=exp.get('protect_actq_banks'),
                    expected_limit_insts=eff_expected_insts,
                    random_seed=args.random_seed,
                )
                written_cfgs.add(cfg_file)
            pending_jobs.append((m_idx, mix_tag, mix_traces, exp, cfg_file, stats_file))

    def _run_one_sim(job):
        m_idx, mix_tag, mix_traces, exp, cfg_file, stats_file = job
        key = exp['key']
        name = exp['name']
        run_clk = read_cfg_clock(cfg_file)
        job_stage = tempfile.mkdtemp(prefix=f"ram_job_{key}_m{m_idx}_")
        os.makedirs(os.path.join(job_stage, 'results'), exist_ok=True)
        try:
            cmd = [exec_bin, cfg_file, "--mode=cpu", "--stats", stats_file] + mix_traces
            ret = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=job_stage)
            if ret.returncode != 0:
                return (False, m_idx, name, key, cmd, ret.stdout)
            if m_idx == 0 and len(mixes) > 1:
                shutil.copy2(stats_file, os.path.join(run_stats_dir, f"exp_{key}.stats"))
            if key in ('atblc', 'eblc'):
                for ch in range(run_clk['channels']):
                    tl_src = os.path.join(job_stage, 'results', f"{key}_N_timeline_ch{ch}.csv")
                    if os.path.exists(tl_src):
                        if m_idx == 0:
                            shutil.copy2(tl_src, os.path.join(run_csv_dir, f"{key}_N_timeline_ch{ch}.csv"))
                        if len(mixes) > 1:
                            shutil.copy2(tl_src, os.path.join(run_csv_dir, f"{key}_N_timeline{mix_tag}_ch{ch}.csv"))
            for ch in range(run_clk['channels']):
                jl_src = os.path.join(job_stage, 'results', f"pim_jobs_ch{ch}.csv")
                if os.path.exists(jl_src):
                    if m_idx == 0:
                        shutil.copy2(jl_src, os.path.join(run_csv_dir, f"{key}_pim_jobs_ch{ch}.csv"))
                    if len(mixes) > 1:
                        shutil.copy2(jl_src, os.path.join(run_csv_dir, f"{key}_pim_jobs{mix_tag}_ch{ch}.csv"))
            return (True, m_idx, name, key, cmd, "")
        finally:
            shutil.rmtree(job_stage, ignore_errors=True)

    if pending_jobs and args.workers > 1:
        n_workers = min(max(1, args.workers), len(pending_jobs))
        print(f"\n[PARALLEL] Launching {len(pending_jobs)} simulations across {n_workers} workers...")
        with ThreadPoolExecutor(max_workers=n_workers) as pool:
            futs = [pool.submit(_run_one_sim, j) for j in pending_jobs]
            for fut in as_completed(futs):
                ok, m_idx, name, key, cmd, err_out = fut.result()
                if not ok:
                    print(f"Error running {name} (mix {m_idx}):\n{err_out}")
                    sys.exit(1)
                print(f"[PARALLEL DONE] mix={m_idx} exp={key} ({name})")
    elif pending_jobs:
        for j in pending_jobs:
            m_idx, _, mix_traces, exp, cfg_file, _ = j
            run_clk = read_cfg_clock(cfg_file)
            print(f"\n=======================================================")
            print(f"Running Experiment{f' [Mix {m_idx + 1}/{len(mixes)}]' if len(mixes) > 1 else ''}: {exp['name']}")
            print(f"=======================================================")
            print_clock_banner(run_clk, target_time=target_time, prefix=f" exp={exp['key']}")
            ok, _, name, key, cmd, err_out = _run_one_sim(j)
            if not ok:
                print(f"Error running {name}:\n{err_out}")
                sys.exit(1)
            print("Run completed successfully.")

    for m_idx, mix_traces in enumerate(mixes):
        mix_tag = f"_mix{m_idx}" if len(mixes) > 1 else ""
        if len(mixes) > 1:
            print(f"\n#######################################################")
            print(f"Evaluating 16-Core Mix {m_idx + 1}/{len(mixes)}: {[os.path.basename(t) for t in mix_traces]}")
            print(f"#######################################################")

        mix_results = {}
        for exp in experiments:
            name = exp['name']
            key = exp['key']
            use_baseline_src = (baseline_src_dir is not None and key not in rerun_keys_set)
            exp_src_dir = baseline_src_dir if use_baseline_src else results_dir
            cfg_file = os.path.join(exp_src_dir, '_cfgs', f"{cfg_prefix}exp_{key}.cfg")
            stats_file = resolve_stats_path(exp_src_dir, f"exp_{key}{mix_tag}.stats", for_write=False)

            legacy_cfg = os.path.join(configs_dir, f"{cfg_prefix}exp_{key}.cfg")
            local_cfg = os.path.join(run_cfgs_dir, f"{cfg_prefix}exp_{key}.cfg")
            use_cfg = cfg_file if os.path.exists(cfg_file) else (local_cfg if os.path.exists(local_cfg) else (legacy_cfg if os.path.exists(legacy_cfg) else base_cfg))
            run_clk = read_cfg_clock(use_cfg)

            job_log_paths = []
            for ch in range(run_clk['channels']):
                p_mix = resolve_csv_path(exp_src_dir, f"{key}_pim_jobs{mix_tag}_ch{ch}.csv") if len(mixes) > 1 else None
                p_single = resolve_csv_path(exp_src_dir, f"{key}_pim_jobs_ch{ch}.csv")
                if p_mix and os.path.exists(p_mix):
                    job_log_paths.append(p_mix)
                elif os.path.exists(p_single):
                    job_log_paths.append(p_single)

            if not os.path.exists(stats_file):
                if use_baseline_src and os.path.exists(resolve_csv_path(baseline_src_dir, "compass_evaluation_metrics.csv")):
                    print(f"[REUSE-CSV] Loaded {name} metrics from '{baseline_src_dir}/_csvs' (.stats absent)")
                    metrics = load_baseline_metrics_from_csvs(
                        baseline_src_dir,
                        key=key,
                        m_idx=m_idx,
                        num_mixes=len(mixes),
                        target_time=target_time,
                        num_cores=len(mix_traces),
                        num_channels=run_clk['channels'],
                        tck_ns=run_clk['tck_ns'],
                        pim_only_completion=pim_only_completion,
                        pim_work=exp['work'] if exp['work'] > 0 else pim_work,
                        host_line_bursts=run_clk.get('host_line_bursts', 2),
                        job_log_paths=job_log_paths if len(job_log_paths) == run_clk['channels'] else None,
                        pim_duty_cycle=run_clk.get('pim_duty_cycle', 0.83),
                        pim_streaming=run_clk.get('pim_streaming', True),
                    )
                else:
                    print(f"Error: Expected existing stats at '{stats_file}'")
                    sys.exit(1)
            else:
                if args.reparse or use_baseline_src or (args.reuse_existing and (m_idx, mix_tag, mix_traces, exp, cfg_file, stats_file) not in pending_jobs):
                    print(f"[REUSE] Loaded {name} stats from '{stats_file}'")

                parsed_stats = parse_stats(stats_file)
                metrics = analyze_run(
                    parsed_stats,
                    target_time=target_time,
                    num_cores=len(mix_traces),
                    num_channels=run_clk['channels'],
                    tck_ns=run_clk['tck_ns'],
                    pim_only_completion=pim_only_completion,
                    pim_work=exp['work'] if exp['work'] > 0 else pim_work,
                    host_line_bursts=run_clk.get('host_line_bursts', 2),
                    job_log_paths=job_log_paths if len(job_log_paths) == run_clk['channels'] else None,
                    pim_duty_cycle=run_clk.get('pim_duty_cycle', 0.83),
                    pim_streaming=run_clk.get('pim_streaming', True),
                )
            print(
                f"[ADDR-CHECK] exp={key}: addr_overflow_requests={metrics['addr_overflow_requests']}, "
                f"rank_cv={metrics['rank_cv_pct']:.2f}%, bg_cv={metrics['bg_cv_pct']:.2f}%"
            )
            mix_results[key] = {'info': exp, 'metrics': metrics}

        comp = compute_mix_comparative(experiments, mix_results, num_cores=len(mix_traces))
        all_mix_comps.append(comp)

        base_core_ipcs = comp['baseline']['core_ipcs']
        for c_idx, t_path in enumerate(mix_traces):
            bname = os.path.basename(t_path).replace('.trace', '')
            b_dict = per_bench_accum.setdefault(bname, {})
            b_ipc = base_core_ipcs[c_idx] if c_idx < len(base_core_ipcs) else 0.0
            for exp in experiments:
                k = exp['key']
                c_ipcs = comp[k]['core_ipcs']
                c_ipc = c_ipcs[c_idx] if c_idx < len(c_ipcs) else 0.0
                b_dict.setdefault(k, []).append((c_ipc, b_ipc))

        for exp in experiments:
            k = exp['key']
            r = comp[k]
            per_mix_csv_rows.append({
                'Mix': m_idx,
                'Policy': exp['name'],
                'Key': k,
                'Host_IPC': f"{r['host_ipc']:.4f}",
                'Host_Slowdown_Pct': f"{r['slowdown']:.2f}",
                'Weighted_Speedup': f"{r['wspeedup']:.4f}",
                'Host_BW_GBps': f"{r['host_bw_gbps']:.3f}",
                'Win_Host_BW_GBps': f"{r['win_host_bw_gbps']:.3f}" if k != 'baseline' else "0.000",
                'PIM_BW_GBps': f"{r['pim_bw_gbps']:.3f}",
                'Active_PIM_BW_GBps': f"{r['active_pim_bw_gbps']:.3f}",
                'Host_Lat_ns': f"{r['host_lat_ns']:.2f}",
                'PIM_Lat_ns': f"{r['pim_lat_ns']:.2f}" if k != 'baseline' else "0.00",
                'PIM_Exec_Lat_ns': f"{r['pim_exec_lat_ns']:.2f}" if k != 'baseline' else "0.00",
                'Host_Burst_Hit_Rate_Pct': f"{r['host_burst_hit_rate']:.2f}",
                'PIM_Hit_Rate_Pct': f"{r['pim_hit_rate']:.2f}" if k != 'baseline' else "0.00",
                'PIM_Speedup': f"{r['pim_speedup']:.2f}",
                'ACT_Commands': r['acts'],
                'Useless_ACTs': r['useless_acts'],
                'PIM_ACT_Commands': r['pim_acts'],
                'PRE_Commands': r['pres'],
                'PREA_Commands': r['preas'],
                'PIM_Row_PREAs': r['pim_row_preas'],
                'Refresh_PREAs': r['refresh_preas'],
                'Mode_PREAs_Per_Job': f"{r['mode_preas_per_job']:.1f}" if k != 'baseline' else "0.0",
                'Total_PREAs_Per_Job': f"{r['total_preas_per_job']:.1f}" if k != 'baseline' else "0.0",
                'RD_Commands': r['rds'],
                'WR_Commands': r['wrs'],
                'PREA_Stall_Cycles': r['prea_stalls'],
                'PIM_Start_Ticks': int(r['pim_start']) if k != 'baseline' else 0,
                'PIM_Steady_Ticks': int(r['pim_steady_ticks']) if k != 'baseline' else 0,
                'PIM_Max_Job_Ticks': int(r['pim_max_job_ticks']) if k != 'baseline' else 0,
                'PIM_Target_Ticks': target_time if k != 'baseline' else 0,
                'Completion_Over_Target': f"{r['completion_over_target']:.4f}" if k != 'baseline' else "0.0000",
                'Steady_Over_Target': f"{r['steady_over_target']:.4f}" if k != 'baseline' else "0.0000",
                'Jobs_Meeting_QoS_Pct': f"{r['jobs_meeting_qos_pct']:.2f}" if k != 'baseline' else "0.00",
                'Ch_Jobs_Meeting_QoS_Pct': (
                    f"{r['ch_jobs_meeting_qos_pct']:.2f}"
                    if (k != 'baseline' and r['ch_jobs_meeting_qos_pct'] is not None)
                    else ("0.00" if k == 'baseline' else "N/A")
                ),
                'Worst_Job_Over_Target': f"{r['worst_job_over_target']:.4f}" if k != 'baseline' else "0.0000",
                'P95_Job_Over_Target': f"{r['p95_job_over_target']:.4f}" if k != 'baseline' else "0.0000",
                'PerJob_QoS_Pct': f"{r['perjob_qos_pct']:.2f}" if k != 'baseline' else "0.00",
                'PerJob_Worst_Over_Target': f"{r['perjob_worst_over_target']:.4f}" if k != 'baseline' else "0.0000",
                'Jobs_Completed': r['jobs_completed_count'] if k != 'baseline' else 0,
                'Sched_Total_Jobs': r['sched_total_count'] if k != 'baseline' else 0,
                'Unfinished_Expired_Jobs': r['unfinished_expired_count'] if k != 'baseline' else 0,
                'Missing_Job_Indices': (
                    f"mix{m_idx}:sched[" + ",".join(f"{j}" if comp else f"{j}*" for j, _, comp in r['missing_job_indices_list']) + "]"
                    if r['missing_job_indices_list'] else "none"
                ) if k != 'baseline' else "none",
                'Addr_Overflow_Reqs': r['addr_overflow_requests'],
                'Rank_CV_Pct': f"{r['rank_cv_pct']:.2f}",
                'BG_CV_Pct': f"{r['bg_cv_pct']:.2f}",
                'PIM_Reqs_Per_MInst': f"{r['pim_reqs_per_minst']:.1f}" if k != 'baseline' else "0.0",
                'PIM_Only_Ticks': int(pim_only_completion) if (k != 'baseline' and pim_only_completion) else 0,
                'PIM_Slowdown': (
                    f"{r['pim_slowdown']:.4f}"
                    if (k != 'baseline' and r['pim_slowdown'] is not None)
                    else ("0.0000" if k == 'baseline' else "N/A")
                ),
                'Harmonic_Speedup': f"{r['harmonic_speedup']:.4f}",
                'Worst_Core_Slowdown_Pct': f"{r['worst_core_slowdown']:.2f}",
                'ACTs_Per_Host_Line': f"{r['acts_per_host_line']:.3f}",
                'Wasted_ACTs_Per_Switch': f"{r['wasted_acts_per_switch']:.2f}",
                'Ch_PIM_Comp_StdDev_Ticks': f"{r['ch_pim_std_ticks']:.1f}",
                'Mean_Host_Turn_Bursts': f"{r['mean_host_turn_bursts']:.2f}",
                'Mean_PIM_Turn_Reqs': f"{r['mean_pim_turn_reqs']:.2f}",
                'Total_Cycles': r['cpu_cycles'],
                'Total_DRAM_Cycles': r['dram_cycles'],
                'Deadline_Miss': r['deadline_miss'] if k != 'baseline' else False,
            })

    if args.eblc_parity_check and mixes:
        at_tl_dir = baseline_src_dir if (baseline_src_dir and 'atblc' not in rerun_keys_set) else results_dir
        parity_cases = [
            ("all_flags_off", "E-BLC (all flags off)", dict(eblc_lending='off', eblc_blp='off', eblc_qos='off', eblc_prea_look='off', eblc_max_epoch_lend=None)),
            ("max_epoch_lend_0", "E-BLC (lending=on, max_epoch_lend=0)", dict(eblc_lending='on', eblc_blp='off', eblc_qos='off', eblc_prea_look='off', eblc_max_epoch_lend=0)),
        ]
        for case_tag, case_label, p_kwargs in parity_cases:
            for m_idx, mix_traces in enumerate(mixes):
                mix_tag = f"_mix{m_idx}" if len(mixes) > 1 else ""
                p_cfg = os.path.join(run_cfgs_dir, f"{cfg_prefix}exp_eblc_parity_{case_tag}.cfg")
                p_stats = resolve_stats_path(results_dir, f"exp_eblc_parity_{case_tag}{mix_tag}.stats", for_write=(not args.reparse))
                if not args.reparse:
                    for stale_pat in ('pim_jobs_ch*.csv', '*_N_timeline_ch*.csv'):
                        for stale_f in glob.glob(os.path.join(stage_cwd, 'results', stale_pat)):
                            try:
                                os.remove(stale_f)
                            except OSError:
                                pass
                    parity_scope = 'channel' if args.pim_scope == 'eblc_rank' else args.pim_scope
                    atblc_overridden = (baseline_src_dir is None or 'atblc' in rerun_keys_set)
                    parity_protect = args.protect_actq_banks if atblc_overridden else None
                    parity_n_limit = args.n_limit if atblc_overridden else None
                    parity_p_limit = args.p_limit if atblc_overridden else None
                    create_config(
                        base_cfg, p_cfg, pim=True, policy='E_BLC',
                        pim_work=pim_work, target_time=target_time, blc_lambda=0.01,
                        n_limit=parity_n_limit, p_limit=parity_p_limit,
                        cpu_tick=args.cpu_tick, mem_tick=args.mem_tick, pim_scope=parity_scope,
                        protect_actq_banks=parity_protect,
                        expected_limit_insts=eff_expected_insts,
                        random_seed=args.random_seed,
                        **p_kwargs,
                    )
                    p_ret = subprocess.run([exec_bin, p_cfg, "--mode=cpu", "--stats", p_stats] + mix_traces,
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=stage_cwd)
                    if p_ret.returncode != 0:
                        print(f"Error running {case_label} parity test (mix {m_idx}):\n" + p_ret.stdout)
                        sys.exit(1)
                    for ch in range(base_clk['channels']):
                        tl_src = os.path.join(stage_cwd, 'results', f"eblc_N_timeline_ch{ch}.csv")
                        if os.path.exists(tl_src):
                            shutil.copy2(tl_src, os.path.join(run_csv_dir, f"eblc_parity_{case_tag}_N_timeline{mix_tag}_ch{ch}.csv"))
                        jl_src = os.path.join(stage_cwd, 'results', f"pim_jobs_ch{ch}.csv")
                        if os.path.exists(jl_src):
                            shutil.copy2(jl_src, os.path.join(run_csv_dir, f"eblc_parity_{case_tag}_pim_jobs{mix_tag}_ch{ch}.csv"))

                p_job_logs = []
                for ch in range(base_clk['channels']):
                    jp = resolve_csv_path(results_dir, f"eblc_parity_{case_tag}_pim_jobs{mix_tag}_ch{ch}.csv")
                    if os.path.exists(jp):
                        p_job_logs.append(jp)
                at_m = all_mix_comps[m_idx]['atblc']
                eb_m = analyze_run(
                    parse_stats(p_stats), target_time=target_time, num_cores=len(mix_traces),
                    num_channels=base_clk['channels'], tck_ns=base_clk['tck_ns'],
                    pim_only_completion=pim_only_completion, pim_work=pim_work,
                    host_line_bursts=base_clk.get('host_line_bursts', 2),
                    job_log_paths=p_job_logs if len(p_job_logs) == base_clk['channels'] else None,
                    pim_duty_cycle=base_clk.get('pim_duty_cycle', 0.83),
                    pim_streaming=base_clk.get('pim_streaming', True),
                )
                check_fields = [
                    ('cpu_cycles', at_m['cpu_cycles'], eb_m['cpu_cycles']),
                    ('dram_cycles', at_m['dram_cycles'], eb_m['dram_cycles']),
                    ('acts', at_m['acts'], eb_m['total_acts']),
                    ('pres', at_m['pres'], eb_m['total_pres']),
                    ('preas', at_m['preas'], eb_m['total_preas']),
                    ('rds', at_m['rds'], eb_m['total_rds']),
                    ('wrs', at_m['wrs'], eb_m['total_wrs']),
                    ('pim_steady_ticks', at_m['pim_steady_ticks'], eb_m['pim_steady_ticks']),
                    ('pim_max_job_ticks', at_m['pim_max_job_ticks'], eb_m['pim_max_job_ticks']),
                ]
                mismatches = [(f, a, b) for f, a, b in check_fields if a != b]
                ipc_diff = abs(at_m['host_ipc'] - eb_m['agg_ipc'])
                core_cyc_diffs = [
                    (c_i, ac, ec) for c_i, (ac, ec) in enumerate(zip(at_m['core_cycs'], eb_m['core_cycs'])) if ac != ec
                ]
                tl_diffs = []
                tl_checked = 0
                for ch in range(base_clk['channels']):
                    at_tl_mix = resolve_csv_path(at_tl_dir, f"atblc_N_timeline{mix_tag}_ch{ch}.csv")
                    at_tl_single = resolve_csv_path(at_tl_dir, f"atblc_N_timeline_ch{ch}.csv")
                    at_tl = at_tl_mix if os.path.exists(at_tl_mix) else (at_tl_single if m_idx == 0 and os.path.exists(at_tl_single) else None)
                    eb_tl = resolve_csv_path(results_dir, f"eblc_parity_{case_tag}_N_timeline{mix_tag}_ch{ch}.csv")
                    if at_tl and os.path.exists(eb_tl):
                        tl_checked += 1
                        with open(at_tl, 'r') as fa, open(eb_tl, 'r') as fb:
                            la, lb = fa.readlines(), fb.readlines()
                        if la != lb:
                            tl_diffs.append((ch, len(la), len(lb)))
                if tl_checked != base_clk['channels']:
                    print(f"[PARITY-FAIL] {case_label} (mix {m_idx}): expected {base_clk['channels']} timeline channels checked, got {tl_checked} (at_tl_dir='{at_tl_dir}')")
                    sys.exit(1)
                if mismatches or ipc_diff > 1e-12 or core_cyc_diffs or tl_diffs:
                    print(
                        f"[PARITY-FAIL] {case_label} (mix {m_idx}) diverged from AT-BLC: "
                        f"fields={mismatches}, ipc_diff={ipc_diff}, core_cycs={core_cyc_diffs[:4]}, tl={tl_diffs}"
                    )
                    sys.exit(1)
                print(
                    f"[PARITY-PASS] {case_label} == AT-BLC (scope={args.pim_scope}, mix {m_idx}, {len(mix_traces)} cores record_cycs + {tl_checked}ch N_timeline exact, "
                    f"cpu_cyc={at_m['cpu_cycles']}, dram_cyc={at_m['dram_cycles']}, ipc={at_m['host_ipc']:.4f}, Steady={at_m['pim_steady_ticks']})"
                )

    git_commit = "unknown"
    try:
        git_commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=base_dir, text=True).strip()
    except Exception:
        pass
    if not args.reparse:
        with open(manifest_path, 'w') as mf:
            json.dump({
                'status': 'complete',
                'timestamp': datetime.now().isoformat(),
                'git_commit': git_commit,
                'out_dir': os.path.abspath(results_dir),
                'baseline_dir': os.path.abspath(baseline_src_dir) if baseline_src_dir else None,
                'signature': run_signature,
            }, mf, indent=2)
    if baseline_src_dir is not None:
        prov_path = os.path.join(results_dir, "baseline_provenance.json")
        with open(prov_path, 'w') as pf:
            prov_obj = {
                "timestamp": datetime.now().isoformat(),
                "git_commit": git_commit,
                "pim_scope": args.pim_scope,
                "random_seed": args.random_seed,
                "expected_limit_insts": expected_insts_in_force,
                "rerun_keys": sorted(rerun_keys_set),
                "baseline_dir": os.path.abspath(baseline_src_dir),
                "out_dir": os.path.abspath(results_dir),
            }
            if args.n_limit is not None:
                prov_obj["n_limit"] = args.n_limit
            if args.p_limit is not None:
                prov_obj["p_limit"] = args.p_limit
            json.dump(prov_obj, pf, indent=2)

    shutil.rmtree(stage_cwd, ignore_errors=True)

    # Generate Summary Table (averaged across mixes when >16 traces)
    num_mixes = float(len(all_mix_comps))
    num_channels = base_clk['channels']
    tck_ns = base_clk['tck_ns']
    report_lines = []
    report_lines.append("=" * 254)
    report_lines.append("                                            ComPASS SIMULATION EVALUATION RESULTS                                   ")
    base_dram_cap = int(all_mix_comps[0]['baseline'].get('dram_capacity', 0))
    report_lines.append(
        f"  Hardware:      16 OOO Cores | {num_channels} Ch x {base_clk['ranks']} Ranks x {base_clk['banks']} Banks | "
        f"{base_clk['org']} @ {base_clk['speed']} (Cap={base_dram_cap:,} B / {base_dram_cap / (1024.0**3):.2f} GiB, Peak={base_clk['peak_bw_gbps']:.1f} GB/s)"
    )
    report_lines.append(
        f"  Timing:        tCK_sim={tck_ns}ns | DRAM={base_clk['dram_freq_ghz']:.2f}GHz "
        f"(WCK {base_clk['wck_mhz']:.0f}MHz / CK {base_clk['ck_mhz']:.0f}MHz) | "
        f"CPU={base_clk['cpu_freq_ghz']:.2f}GHz (ratio {base_clk['cpu_tick']}:{base_clk['mem_tick']})"
    )
    max_overflow = max(c[k]['addr_overflow_requests'] for c in all_mix_comps for k in c)
    base_rank_cv = sum(c['baseline']['rank_cv_pct'] for c in all_mix_comps) / num_mixes
    base_bg_cv = sum(c['baseline']['bg_cv_pct'] for c in all_mix_comps) / num_mixes
    report_lines.append(
        f"  QoS Ref:       Workload={suite_label} | pim_work={pim_work}/ch | "
        f"Target={target_time} ticks ({target_time * tck_ns / 1e6:.4f} ms) | "
        f"PIM-Only={pim_only_completion} ticks ({pim_only_completion * tck_ns / 1e6:.4f} ms) | "
        f"PIM-Only Cmds(PIM-ACT={pim_only_metrics['total_pim_acts']}, PIMRowPREA={pim_only_metrics['total_pim_row_preas']}, RefPREA={pim_only_metrics['total_refresh_preas']}, Stall={pim_only_metrics['total_prea_stalls']})"
    )
    report_lines.append(
        f"  Addr/Balance:  Max addr_overflow_requests={max_overflow} | "
        f"Host Rank CV={base_rank_cv:.2f}% | Host BG CV={base_bg_cv:.2f}% | Scope={args.pim_scope} | Seed={args.random_seed} | InstLim={expected_insts_in_force:,} | Commit={git_commit}"
        + (f" | ReusedBaselines={os.path.relpath(baseline_src_dir, base_dir)} (rerun={','.join(sorted(rerun_keys_set))})" if baseline_src_dir else "")
    )
    report_lines.append("=" * 340)
    report_lines.append(
        f"{'Scheduling Policy':<36} | {'Host IPC':<9} | {'Slowdown':<8} | {'Wt Spd':<8} | {'Hrm Spd':<8} | {'WstCore':<8} | "
        f"{'Host BW':<10} | {'WinHostBW':<10} | {'HostLat':<8} | {'ACT/HLine':<9} | {'WstACT/Sw':<9} | "
        f"{'ActPIM BW':<10} | {'ExecLat':<8} | {'PIMHit%':<7} | "
        f"{'ModePRA':<7} | {'PREA/Job':<9} | {'RowPRA':<7} | {'RefPRA':<7} | {'StallCyc':<9} | {'ChPIMStd':<8} | "
        f"{'MeanH_T':<7} | {'MeanP_T':<7} | {'PIMStart':<8} | {'SteadyMn':<8} | {'Stdy/Tgt':<8} | {'MaxJob':<8} | {'Wrst/Tgt':<8} | {'P95/Tgt':<8} | {'QoS%':<6} | {'PIMSlow':<8} | {'PerJobXtra':<10}"
    )
    report_lines.append("-" * 340)

    summary_csv_rows = []
    channel_csv_rows = []
    base_cpu_cycles = sum(c['baseline']['cpu_cycles'] for c in all_mix_comps) / num_mixes
    base_dram_cycles = sum(c['baseline']['dram_cycles'] for c in all_mix_comps) / num_mixes
    eblc_counter_lines = []
    qos_diag_lines = []

    for exp in experiments:
        key = exp['key']
        host_ipc = sum(c[key]['host_ipc'] for c in all_mix_comps) / num_mixes
        acts = int(round(sum(c[key]['acts'] for c in all_mix_comps) / num_mixes))
        useless_acts = int(round(sum(c[key].get('useless_acts', 0) for c in all_mix_comps) / num_mixes))
        pim_acts = int(round(sum(c[key]['pim_acts'] for c in all_mix_comps) / num_mixes))
        pres = int(round(sum(c[key]['pres'] for c in all_mix_comps) / num_mixes))
        preas = int(round(sum(c[key]['preas'] for c in all_mix_comps) / num_mixes))
        pim_row_preas = int(round(sum(c[key]['pim_row_preas'] for c in all_mix_comps) / num_mixes))
        refresh_preas = int(round(sum(c[key]['refresh_preas'] for c in all_mix_comps) / num_mixes))
        rds = int(round(sum(c[key]['rds'] for c in all_mix_comps) / num_mixes))
        wrs = int(round(sum(c[key]['wrs'] for c in all_mix_comps) / num_mixes))
        prea_stalls = int(round(sum(c[key]['prea_stalls'] for c in all_mix_comps) / num_mixes))
        st_refresh = int(round(sum(c[key].get('stall_refresh', 0) for c in all_mix_comps) / num_mixes))
        st_prea_rpab = int(round(sum(c[key].get('stall_prea_rpab', 0) for c in all_mix_comps) / num_mixes))
        st_tras_drain = int(round(sum(c[key].get('stall_tras_drain', 0) for c in all_mix_comps) / num_mixes))
        st_qos_blp = int(round(sum(c[key].get('stall_qos_blp_gated', 0) for c in all_mix_comps) / num_mixes))
        st_turn_drain = int(round(sum(c[key].get('stall_turn_drain', 0) for c in all_mix_comps) / num_mixes))
        st_bank_timing = int(round(sum(c[key].get('stall_bank_timing', 0) for c in all_mix_comps) / num_mixes))
        st_idle = int(round(sum(c[key].get('stall_idle', 0) for c in all_mix_comps) / num_mixes))
        host_burst_hit_val = sum(c[key]['host_burst_hit_rate'] for c in all_mix_comps) / num_mixes
        acts_per_line_val = sum(c[key]['acts_per_host_line'] for c in all_mix_comps) / num_mixes
        wasted_acts_sw_val = sum(c[key]['wasted_acts_per_switch'] for c in all_mix_comps) / num_mixes
        pim_hit_val = sum(c[key]['pim_hit_rate'] for c in all_mix_comps) / num_mixes
        ch_std = sum(c[key]['ch_std'] for c in all_mix_comps) / num_mixes
        ch_pim_std = sum(c[key]['ch_pim_std_ticks'] for c in all_mix_comps) / num_mixes
        mean_h_t = sum(c[key]['mean_host_turn_bursts'] for c in all_mix_comps) / num_mixes
        mean_h_lines = sum(c[key]['mean_host_turn_lines'] for c in all_mix_comps) / num_mixes
        mean_p_t = sum(c[key]['mean_pim_turn_reqs'] for c in all_mix_comps) / num_mixes
        q_lends = int(round(sum(c[key]['eblc_quota_lends'] for c in all_mix_comps) / num_mixes))
        blp_byp = int(round(sum(c[key]['eblc_blp_bypasses'] for c in all_mix_comps) / num_mixes))
        pim_blp_byp = int(round(sum(c[key]['eblc_pim_blp_bypasses'] for c in all_mix_comps) / num_mixes))
        lent_grnt = int(round(sum(c[key]['eblc_lent_granted'] for c in all_mix_comps) / num_mixes))
        lent_cons = int(round(sum(c[key]['eblc_lent_consumed'] for c in all_mix_comps) / num_mixes))
        adapt_0_ep = int(round(sum(c[key].get('eblc_adapt_lend_0', 0) for c in all_mix_comps) / num_mixes))
        adapt_32_ep = int(round(sum(c[key].get('eblc_adapt_lend_32', 0) for c in all_mix_comps) / num_mixes))
        adapt_64_ep = int(round(sum(c[key].get('eblc_adapt_lend_64', 0) for c in all_mix_comps) / num_mixes))
        qos_risk_ep = int(round(sum(c[key].get('eblc_qos_at_risk_epochs', 0) for c in all_mix_comps) / num_mixes))
        qos_blk_lends = int(round(sum(c[key].get('eblc_qos_blocked_lends', 0) for c in all_mix_comps) / num_mixes))
        qos_blk_blp = int(round(sum(c[key].get('eblc_qos_blocked_blp_cycles', 0) for c in all_mix_comps) / num_mixes))
        qos_blk_opp = int(round(sum(c[key].get('eblc_qos_blocked_opp_host', 0) for c in all_mix_comps) / num_mixes))
        qos_pim_bst = int(round(sum(c[key].get('eblc_qos_pim_boosted_turns', 0) for c in all_mix_comps) / num_mixes))
        prea_vetoes = int(round(sum(c[key].get('eblc_prea_vetoes', 0) for c in all_mix_comps) / num_mixes))
        prea_cooled = int(round(sum(c[key].get('eblc_prea_cooled_acts', 0) for c in all_mix_comps) / num_mixes))
        prea_delayed = int(round(sum(c[key].get('eblc_prea_delayed_cycles', 0) for c in all_mix_comps) / num_mixes))
        prea_overlap = int(round(sum(c[key].get('eblc_prea_overlap_reqs', 0) for c in all_mix_comps) / num_mixes))
        cpu_cycles = int(round(sum(c[key]['cpu_cycles'] for c in all_mix_comps) / num_mixes))
        dram_cycles = int(round(sum(c[key]['dram_cycles'] for c in all_mix_comps) / num_mixes))
        pim_reqs = int(round(sum(c[key]['pim_reqs'] for c in all_mix_comps) / num_mixes))
        max_overflow_pol = max(c[key]['addr_overflow_requests'] for c in all_mix_comps)
        rank_cv_pol = sum(c[key]['rank_cv_pct'] for c in all_mix_comps) / num_mixes
        bg_cv_pol = sum(c[key]['bg_cv_pct'] for c in all_mix_comps) / num_mixes
        host_bw_val = sum(c[key]['host_bw_gbps'] for c in all_mix_comps) / num_mixes
        host_lat_val = sum(c[key]['host_lat_ns'] for c in all_mix_comps) / num_mixes
        host_bw_str = f"{host_bw_val:5.2f} GB/s"
        acts_line_str = f"{acts_per_line_val:6.3f}"

        if key == 'baseline':
            slowdown = 0.0
            slowdown_str = "0.00%   "
            pim_minst_val = 0.0
            win_host_bw_val = 0.0
            win_host_bw_str = "N/A       "
            wspeedup = 1.0
            wspeedup_str = "1.0000x "
            hrm_speedup = 1.0
            hrm_str = "1.0000x "
            wst_core = 0.0
            wst_core_str = "0.00%   "
            wst_sw_str = "0.00     "
            pim_bw_val = 0.0
            active_pim_bw_val = 0.0
            pim_lat_val = 0.0
            pim_exec_lat_val = 0.0
            act_bw_str = "N/A"
            exec_lat_str = "N/A"
            pim_hit_str = "N/A    "
            mode_preas_job_val = 0.0
            total_preas_job_val = 0.0
            prea_job_str = "N/A      "
            speedup = 0.0
            pim_start_val = 0
            pim_start_str = "N/A"
            pim_comp_val = 0
            pim_steady_val = 0
            pim_steady_str = "N/A"
            pim_max_job_val = 0
            pim_max_job_str = "N/A"
            tgt_val = 0
            comp_tgt_val = 0.0
            comp_tgt_str = "N/A"
            steady_tgt_val = 0.0
            steady_tgt_str = "N/A"
            jobs_qos_pct = 0.0
            perjob_qos_pct = 0.0
            perjob_worst_tgt_val = 0.0
            jobs_completed_total = 0
            sched_total_jobs = 0
            unfinished_exp_total = 0
            ch_jobs_qos_pct = None
            jobs_qos_str = "N/A"
            worst_job_tgt_val = 0.0
            worst_job_tgt_str = "N/A"
            p95_job_tgt_val = 0.0
            p95_job_tgt_str = "N/A"
            missing_jobs_str = "none"
            miss_count = 0
            miss_val = False
            pim_slow_val = 0.0
            pim_slow_str = "N/A"
            per_job_extra_cyc = 0.0
            per_job_extra_str = "0.0       "
            ch_pim_std_str = "N/A"
            mean_ht_str = "N/A"
            mean_pt_str = "N/A"
            serial_gain_flag = False
        else:
            slowdown = sum(c[key]['slowdown'] for c in all_mix_comps) / num_mixes
            slowdown_str = f"{slowdown:5.2f}% "
            pim_minst_val = sum(c[key]['pim_reqs_per_minst'] for c in all_mix_comps) / num_mixes
            win_host_bw_val = sum(c[key]['win_host_bw_gbps'] for c in all_mix_comps) / num_mixes
            win_host_bw_str = f"{win_host_bw_val:5.2f} GB/s"
            wspeedup = sum(c[key]['wspeedup'] for c in all_mix_comps) / num_mixes
            wspeedup_str = f"{wspeedup:6.4f}x"
            hrm_speedup = sum(c[key]['harmonic_speedup'] for c in all_mix_comps) / num_mixes
            hrm_str = f"{hrm_speedup:6.4f}x"
            wst_core = sum(c[key]['worst_core_slowdown'] for c in all_mix_comps) / num_mixes
            wst_core_str = f"{wst_core:5.2f}% "
            wst_sw_str = f"{wasted_acts_sw_val:6.2f}  "
            pim_bw_val = sum(c[key]['pim_bw_gbps'] for c in all_mix_comps) / num_mixes
            active_pim_bw_val = sum(c[key]['active_pim_bw_gbps'] for c in all_mix_comps) / num_mixes
            pim_lat_val = sum(c[key]['pim_lat_ns'] for c in all_mix_comps) / num_mixes
            pim_exec_lat_val = sum(c[key]['pim_exec_lat_ns'] for c in all_mix_comps) / num_mixes
            act_bw_str = f"{active_pim_bw_val:5.2f} GB/s"
            exec_lat_str = f"{pim_exec_lat_val:5.2f}ns"
            pim_hit_str = f"{pim_hit_val:5.2f}%"
            mode_preas_job_val = sum(c[key]['mode_preas_per_job'] for c in all_mix_comps) / num_mixes
            total_preas_job_val = sum(c[key]['total_preas_per_job'] for c in all_mix_comps) / num_mixes
            prea_job_str = f"{total_preas_job_val:7.1f}"
            speedup = sum(c[key]['pim_speedup'] for c in all_mix_comps) / num_mixes
            pim_start_val = int(round(sum(c[key]['pim_start'] for c in all_mix_comps) / num_mixes))
            pim_start_str = f"{pim_start_val}"
            pim_comp_val = int(round(sum(c[key]['pim_completion'] for c in all_mix_comps) / num_mixes))
            pim_steady_val = int(round(sum(c[key]['pim_steady_ticks'] for c in all_mix_comps) / num_mixes))
            pim_steady_str = f"{pim_steady_val}"
            pim_max_job_val = max(c[key]['pim_max_job_ticks'] for c in all_mix_comps)
            pim_max_job_str = f"{pim_max_job_val}"
            tgt_val = target_time
            comp_tgt_val = max(c[key]['completion_over_target'] for c in all_mix_comps)
            comp_tgt_str = f"{comp_tgt_val:6.3f}x"
            steady_tgt_val = sum(c[key]['steady_over_target'] for c in all_mix_comps) / num_mixes
            steady_tgt_str = f"{steady_tgt_val:6.3f}x"
            pim_jobs_val = sum(c[key]['pim_jobs_done'] for c in all_mix_comps) / num_mixes
            frac_jobs = (float(pim_reqs) / float(pim_work * num_channels)) if (pim_work > 0 and num_channels > 0) else pim_jobs_val
            # Unit-consistent DRAM-tick comparison vs PIM-Only (fixes 3:4 cpu_cycles vs dram_cycles mixing)
            per_job_extra_cyc = ((dram_cycles - base_dram_cycles) / frac_jobs) if frac_jobs > 0 else 0.0
            per_job_extra_str = f"{per_job_extra_cyc:9.1f}"
            serial_gain_flag = (per_job_extra_cyc < float(pim_only_completion)) if (frac_jobs > 0 and pim_only_completion) else False
            miss_count = sum(1 for c in all_mix_comps if c[key]['deadline_miss'])
            miss_val = miss_count > 0
            pooled_sched = [
                (m_idx, j_id, sd, comp)
                for m_idx, c in enumerate(all_mix_comps)
                for (j_id, _, sd, comp) in c[key].get('sched_job_entries', [])
            ]
            pooled_exec = [
                (m_idx, j_id, d)
                for m_idx, c in enumerate(all_mix_comps)
                for (j_id, d) in c[key].get('completed_job_durs', [])
            ]
            perjob_qos_pct = (
                (100.0 * sum(1 for _, _, d in pooled_exec if d <= target_time) / float(len(pooled_exec)))
                if (pooled_exec and target_time > 0) else 0.0
            )
            perjob_worst_tgt_val = (max(d for _, _, d in pooled_exec) / float(target_time)) if (pooled_exec and target_time > 0) else comp_tgt_val
            jobs_completed_total = len(pooled_exec)
            sched_total_jobs = len(pooled_sched)
            unfinished_exp_total = sum(1 for _, _, _, comp in pooled_sched if not comp)
            if pooled_sched and target_time > 0:
                met_cnt = sum(1 for _, _, sd, comp in pooled_sched if comp and sd <= target_time)
                jobs_qos_pct = 100.0 * met_cnt / float(len(pooled_sched))
                worst_job_tgt_val = max(sd for _, _, sd, _ in pooled_sched) / float(target_time)
                p95_job_tgt_val = _calc_percentile(sorted(sd / float(target_time) for _, _, sd, _ in pooled_sched), 95.0)
                missing_jobs_str = _format_missing_jobs(pooled_sched, target_time, len(all_mix_comps))
                jobs_ex_j0 = [x for x in pooled_sched if x[1] >= 1]
                j0_list = [x for x in pooled_sched if x[1] == 0]
                if jobs_ex_j0:
                    met_ex_j0 = sum(1 for _, _, sd, comp in jobs_ex_j0 if comp and sd <= target_time)
                    pct_ex_j0 = 100.0 * met_ex_j0 / float(len(jobs_ex_j0))
                else:
                    pct_ex_j0 = jobs_qos_pct
                j0_note = ""
                if j0_list and jobs_ex_j0 and (abs(pct_ex_j0 - jobs_qos_pct) > 1e-6 or any((not comp) or sd > target_time for _, _, sd, comp in j0_list) != (met_cnt < len(pooled_sched))):
                    j0_ratios = ",".join(f"m{m}:{sd / float(target_time):.3f}x" for m, _, sd, _ in j0_list)
                    j0_note = f", ex_J0={pct_ex_j0:.2f}% (J0={j0_ratios})"
                miss_detail = ""
                missed_entries = [(m, j, sd, comp) for m, j, sd, comp in pooled_sched if (not comp) or sd > target_time]
                if missed_entries:
                    miss_detail = " [" + ", ".join(
                        f"m{m}:j{j}{'*' if not comp else ''}={sd}({sd / float(target_time):.3f}x)"
                        for m, j, sd, comp in missed_entries
                    ) + "]"
                pooled_ch_durs = [
                    d for c in all_mix_comps for d in c[key].get('ch_sched_durs', [])
                ]
                ch_jobs_qos_pct = (
                    (100.0 * sum(1 for d in pooled_ch_durs if d <= target_time) / float(len(pooled_ch_durs)))
                    if pooled_ch_durs else None
                )
                ch_qos_note = f", ch_qos={ch_jobs_qos_pct:.2f}%" if ch_jobs_qos_pct is not None else ""
                qos_diag_lines.append(
                    f"  [QoS-JOB-DIAG] {key:<7} | sched_total={len(pooled_sched):2d} (done={len(pooled_exec):2d}, unfin_exp={unfinished_exp_total:2d}), "
                    f"met={met_cnt:2d}/{len(pooled_sched):2d} ({jobs_qos_pct:6.2f}%{j0_note}{ch_qos_note}; per_job={perjob_qos_pct:6.2f}%@{perjob_worst_tgt_val:.3f}x) | "
                    f"worst_sched={worst_job_tgt_val:.3f}x, p95_sched={p95_job_tgt_val:.3f}x | missed={missing_jobs_str}{miss_detail}"
                )
            else:
                jobs_qos_pct = 0.0 if miss_val else 100.0
                ch_jobs_qos_pct = None
                worst_job_tgt_val = comp_tgt_val
                p95_job_tgt_val = comp_tgt_val
                missing_jobs_str = "incomplete" if miss_val else "none"
            jobs_qos_str = f"{jobs_qos_pct:5.1f}%"
            worst_job_tgt_str = f"{worst_job_tgt_val:6.3f}x"
            p95_job_tgt_str = f"{p95_job_tgt_val:6.3f}x"
            slowdowns = [c[key]['pim_slowdown'] for c in all_mix_comps if c[key]['pim_slowdown'] is not None]
            pim_slow_val = (sum(slowdowns) / len(slowdowns)) if slowdowns else None
            pim_slow_str = f"{pim_slow_val:6.3f}x" if pim_slow_val is not None else "N/A"
            ch_pim_std_str = f"{ch_pim_std:6.1f}"
            is_blc_pol = key in ('stblc', 'atblc', 'eblc')
            mean_ht_str = f"{mean_h_t:5.1f}" if (is_blc_pol and mean_h_t > 0) else "N/A"
            mean_pt_str = f"{mean_p_t:5.1f}" if (is_blc_pol and mean_p_t > 0) else "N/A"
            if key == 'eblc':
                eblc_counter_lines.append(
                    f"  [E-BLC Counters] quota_lends={q_lends}, blp_bypasses={blp_byp}, pim_blp_bypasses={pim_blp_byp}, "
                    f"lent_granted_bursts={lent_grnt}, lent_consumed_bursts={lent_cons}, "
                    f"adapt_lend_epochs(0/32/64)={adapt_0_ep}/{adapt_32_ep}/{adapt_64_ep}, "
                    f"qos_at_risk_epochs={qos_risk_ep}, qos_blocked_lends={qos_blk_lends}, qos_blocked_blp_cycles={qos_blk_blp}, qos_pim_boosted_turns={qos_pim_bst}, "
                    f"prea_vetoes={prea_vetoes}, prea_cooled_acts={prea_cooled}, prea_delayed_cycles={prea_delayed}, prea_overlap_reqs={prea_overlap}"
                )

        report_lines.append(
            f"{exp['name']:<36} | {host_ipc:9.4f} | {slowdown_str:<8} | {wspeedup_str:<8} | {hrm_str:<8} | {wst_core_str:<8} | "
            f"{host_bw_str:<10} | {win_host_bw_str:<10} | {host_lat_val:5.1f}ns  | {acts_line_str:<9} | {wst_sw_str:<9} | "
            f"{act_bw_str:<10} | {exec_lat_str:<8} | {pim_hit_str:<7} | "
            f"{preas:<7} | {prea_job_str:<9} | {pim_row_preas:<7} | {refresh_preas:<7} | {prea_stalls:<9} | {ch_pim_std_str:<8} | "
            f"{mean_ht_str:<7} | {mean_pt_str:<7} | {pim_start_str:<8} | {pim_steady_str:<8} | {steady_tgt_str:<8} | "
            f"{pim_max_job_str:<8} | {worst_job_tgt_str:<8} | {p95_job_tgt_str:<8} | {jobs_qos_str:<6} | {pim_slow_str:<8} | {per_job_extra_str:<10}"
        )

        summary_csv_rows.append({
            'Policy': exp['name'],
            'Key': key,
            'Host_IPC': f"{host_ipc:.4f}",
            'Host_Slowdown_Pct': f"{slowdown:.2f}",
            'Weighted_Speedup': f"{wspeedup:.4f}",
            'Harmonic_Speedup': f"{hrm_speedup:.4f}",
            'Worst_Core_Slowdown_Pct': f"{wst_core:.2f}",
            'Host_BW_GBps': f"{host_bw_val:.3f}",
            'Win_Host_BW_GBps': f"{win_host_bw_val:.3f}" if key != 'baseline' else "0.000",
            'PIM_Requests': pim_reqs,
            'PIM_Max_Job_Ticks': pim_max_job_val,
            'PIM_BW_GBps': f"{pim_bw_val:.3f}",
            'Active_PIM_BW_GBps': f"{active_pim_bw_val:.3f}",
            'Host_Lat_ns': f"{host_lat_val:.2f}",
            'PIM_Lat_ns': f"{pim_lat_val:.2f}" if key != 'baseline' else "0.00",
            'PIM_Exec_Lat_ns': f"{pim_exec_lat_val:.2f}" if key != 'baseline' else "0.00",
            'ACTs_Per_Host_Line': f"{acts_per_line_val:.3f}",
            'Wasted_ACTs_Per_Switch': f"{wasted_acts_sw_val:.2f}",
            'Host_Burst_Hit_Rate_Pct': f"{host_burst_hit_val:.2f}",
            'PIM_Hit_Rate_Pct': f"{pim_hit_val:.2f}" if key != 'baseline' else "0.00",
            'PIM_Speedup': f"{speedup:.2f}",
            'ACT_Commands': acts,
            'Useless_ACTs': useless_acts,
            'PIM_ACT_Commands': pim_acts,
            'PRE_Commands': pres,
            'PREA_Commands': preas,
            'PIM_Row_PREAs': pim_row_preas,
            'Refresh_PREAs': refresh_preas,
            'Mode_PREAs_Per_Job': f"{mode_preas_job_val:.1f}" if key != 'baseline' else "0.0",
            'Total_PREAs_Per_Job': f"{total_preas_job_val:.1f}" if key != 'baseline' else "0.0",
            'RD_Commands': rds,
            'WR_Commands': wrs,
            'PREA_Stall_Cycles': prea_stalls,
            'Mean_Host_Turn_Bursts': f"{mean_h_t:.2f}",
            'Mean_Host_Turn_Lines': f"{mean_h_lines:.2f}",
            'Mean_PIM_Turn_Reqs': f"{mean_p_t:.2f}",
            'PIM_Start_Ticks': pim_start_val,
            'PIM_Completion': pim_comp_val,
            'PIM_Steady_Ticks': pim_steady_val,
            'PIM_Target_Ticks': tgt_val,
            'Completion_Over_Target': f"{comp_tgt_val:.4f}",
            'Steady_Over_Target': f"{steady_tgt_val:.4f}" if key != 'baseline' else "0.0000",
            'Jobs_Meeting_QoS_Pct': f"{jobs_qos_pct:.2f}" if key != 'baseline' else "0.00",
            'Ch_Jobs_Meeting_QoS_Pct': (
                f"{ch_jobs_qos_pct:.2f}"
                if (key != 'baseline' and ch_jobs_qos_pct is not None)
                else ("0.00" if key == 'baseline' else "N/A")
            ),
            'Worst_Job_Over_Target': f"{worst_job_tgt_val:.4f}" if key != 'baseline' else "0.0000",
            'P95_Job_Over_Target': f"{p95_job_tgt_val:.4f}" if key != 'baseline' else "0.0000",
            'PerJob_QoS_Pct': f"{perjob_qos_pct:.2f}" if key != 'baseline' else "0.00",
            'PerJob_Worst_Over_Target': f"{perjob_worst_tgt_val:.4f}" if key != 'baseline' else "0.0000",
            'Jobs_Completed': jobs_completed_total if key != 'baseline' else 0,
            'Sched_Total_Jobs': sched_total_jobs if key != 'baseline' else 0,
            'Unfinished_Expired_Jobs': unfinished_exp_total if key != 'baseline' else 0,
            'Missing_Job_Indices': missing_jobs_str if key != 'baseline' else "none",
            'Addr_Overflow_Reqs': max_overflow_pol,
            'Rank_CV_Pct': f"{rank_cv_pol:.2f}",
            'BG_CV_Pct': f"{bg_cv_pol:.2f}",
            'PIM_Reqs_Per_MInst': f"{pim_minst_val:.1f}" if key != 'baseline' else "0.0",
            'PIM_Only_Ticks': int(pim_only_completion) if (key != 'baseline' and pim_only_completion) else 0,
            'PIM_Slowdown': f"{pim_slow_val:.4f}" if (key != 'baseline' and pim_slow_val is not None) else ("0.0000" if key == 'baseline' else "N/A"),
            'PerJob_Extra_Cyc': f"{per_job_extra_cyc:.1f}",
            'Beats_Serial_Bound': serial_gain_flag if key != 'baseline' else False,
            'Ch_PIM_Comp_StdDev_Ticks': f"{ch_pim_std:.2f}",
            'Ch_BW_StdDev': f"{ch_std:.4f}",
            'EBLC_Quota_Lends': q_lends,
            'EBLC_BLP_Bypasses': blp_byp,
            'EBLC_PIM_BLP_Bypasses': pim_blp_byp,
            'EBLC_Lent_Granted_Bursts': lent_grnt,
            'EBLC_Lent_Consumed_Bursts': lent_cons,
            'EBLC_Adapt_Lend_0_Epochs': adapt_0_ep,
            'EBLC_Adapt_Lend_32_Epochs': adapt_32_ep,
            'EBLC_Adapt_Lend_64_Epochs': adapt_64_ep,
            'EBLC_QoS_At_Risk_Epochs': qos_risk_ep,
            'EBLC_QoS_Blocked_Lends': qos_blk_lends,
            'EBLC_QoS_Blocked_BLP_Cycles': qos_blk_blp,
            'EBLC_QoS_Blocked_Opp_Host': qos_blk_opp,
            'EBLC_QoS_PIM_Boosted_Turns': qos_pim_bst,
            'EBLC_PREA_Vetoes': prea_vetoes,
            'EBLC_PREA_Cooled_ACTs': prea_cooled,
            'EBLC_PREA_Delayed_Cycles': prea_delayed,
            'EBLC_PREA_Overlap_Reqs': prea_overlap,
            'Stall_Refresh': st_refresh,
            'Stall_PREA_RPab': st_prea_rpab,
            'Stall_tRAS_Drain': st_tras_drain,
            'Stall_QoS_BLP_Gated': st_qos_blp,
            'Stall_Turn_Drain': st_turn_drain,
            'Stall_Bank_Timing': st_bank_timing,
            'Stall_Idle': st_idle,
            'Total_Cycles': cpu_cycles,
            'Total_DRAM_Cycles': dram_cycles,
            'Deadline_Miss': miss_val,
            'Deadline_Miss_Count': miss_count,
        })

        for ch in range(num_channels):
            channel_csv_rows.append({
                'Policy': exp['name'],
                'Key': key,
                'Channel': ch,
                'PIM_Requests': int(round(sum(c[key]['ch_pim_reqs'][ch] for c in all_mix_comps) / num_mixes)),
                'Host_Requests': int(round(sum(c[key]['ch_host_reqs'][ch] for c in all_mix_comps) / num_mixes)),
                'Host_CAS_Bursts': int(round(sum(c[key]['ch_host_cas'][ch] for c in all_mix_comps) / num_mixes)),
                'Host_Lines_64B': f"{(sum(c[key]['ch_host_lines'][ch] for c in all_mix_comps) / num_mixes):.1f}",
                'Win_Host_Requests': int(round(sum(c[key]['ch_win_host_reqs'][ch] for c in all_mix_comps) / num_mixes)) if key != 'baseline' else 0,
                'ACT_Count': int(round(sum(c[key]['ch_acts'][ch] for c in all_mix_comps) / num_mixes)),
                'PIM_ACT_Count': int(round(sum(c[key]['ch_pim_acts'][ch] for c in all_mix_comps) / num_mixes)),
                'PRE_Count': int(round(sum(c[key]['ch_pres'][ch] for c in all_mix_comps) / num_mixes)),
                'PREA_Count': int(round(sum(c[key]['ch_preas'][ch] for c in all_mix_comps) / num_mixes)),
                'PIM_Row_PREA_Count': int(round(sum(c[key]['ch_pim_row_preas'][ch] for c in all_mix_comps) / num_mixes)),
                'Refresh_PREA_Count': int(round(sum(c[key]['ch_ref_preas'][ch] for c in all_mix_comps) / num_mixes)),
                'RD_Count': int(round(sum(c[key]['ch_rds'][ch] for c in all_mix_comps) / num_mixes)),
                'WR_Count': int(round(sum(c[key]['ch_wrs'][ch] for c in all_mix_comps) / num_mixes)),
                'PREA_Stall_Cycles': int(round(sum(c[key]['ch_prea_stalls'][ch] for c in all_mix_comps) / num_mixes)),
                'Stall_Refresh': int(round(sum(c[key].get('ch_stall_refresh', [0]*num_channels)[ch] for c in all_mix_comps) / num_mixes)),
                'Stall_PREA_RPab': int(round(sum(c[key].get('ch_stall_prea_rpab', [0]*num_channels)[ch] for c in all_mix_comps) / num_mixes)),
                'Stall_tRAS_Drain': int(round(sum(c[key].get('ch_stall_tras_drain', [0]*num_channels)[ch] for c in all_mix_comps) / num_mixes)),
                'Stall_QoS_BLP_Gated': int(round(sum(c[key].get('ch_stall_qos_blp_gated', [0]*num_channels)[ch] for c in all_mix_comps) / num_mixes)),
                'Stall_Turn_Drain': int(round(sum(c[key].get('ch_stall_turn_drain', [0]*num_channels)[ch] for c in all_mix_comps) / num_mixes)),
                'Stall_Bank_Timing': int(round(sum(c[key].get('ch_stall_bank_timing', [0]*num_channels)[ch] for c in all_mix_comps) / num_mixes)),
                'Stall_Idle': int(round(sum(c[key].get('ch_stall_idle', [0]*num_channels)[ch] for c in all_mix_comps) / num_mixes)),
                'Host_BW_GBps': f"{(sum(c[key]['ch_host_bws'][ch] for c in all_mix_comps) / num_mixes):.3f}",
                'Win_Host_BW_GBps': f"{(sum(c[key]['ch_win_host_bws'][ch] for c in all_mix_comps) / num_mixes):.3f}" if key != 'baseline' else "0.000",
                'PIM_BW_GBps': f"{(sum(c[key]['ch_bws'][ch] for c in all_mix_comps) / num_mixes):.3f}",
                'Host_Lat_ns': f"{(sum(c[key]['ch_host_lat_ns'][ch] for c in all_mix_comps) / num_mixes):.2f}",
                'PIM_Lat_ns': f"{(sum(c[key]['ch_pim_lat_ns'][ch] for c in all_mix_comps) / num_mixes):.2f}",
                'Host_Burst_Hit_Rate_Pct': f"{(sum(c[key]['ch_host_burst_hit_rates'][ch] for c in all_mix_comps) / num_mixes):.2f}",
                'PIM_Hit_Rate_Pct': f"{(sum(c[key]['ch_hit_rates'][ch] for c in all_mix_comps) / num_mixes):.2f}" if key != 'baseline' else "0.00"
            })

    report_lines.append("=" * 340)
    report_lines.append(
        "  Metrics: Stdy/Tgt = steady-state (jobs >= 1) mean / Target; ExecLat = PIM DRAM execution latency (excludes queue wait); "
        "ACT/HLine = Host ACTs per 64B line; WstACT/Sw = extra host ACTs per Mode PREA; "
        "PerJobXtra = extra DRAM ticks vs Host-Only per PIM job (same clock domain as PIM-Only)."
    )
    report_lines.extend(eblc_counter_lines)
    report_lines.extend(qos_diag_lines)

    summary_txt = '\n'.join(report_lines)
    print("\n" + summary_txt)

    summary_path = os.path.join(results_dir, 'summary_table.txt')
    with open(summary_path, 'w') as f:
        f.write(summary_txt + '\n')
    print(f"\n[OUTPUT] Saved summary table: {summary_path}")

    # Write summary CSV
    summary_csv_path = os.path.join(run_csv_dir, 'compass_evaluation_metrics.csv')
    with open(summary_csv_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'Policy', 'Key', 'Host_IPC', 'Host_Slowdown_Pct', 'Weighted_Speedup', 'Harmonic_Speedup', 'Worst_Core_Slowdown_Pct',
            'Host_BW_GBps', 'Win_Host_BW_GBps', 'PIM_Requests', 'PIM_Max_Job_Ticks', 'PIM_BW_GBps', 'Active_PIM_BW_GBps',
            'Host_Lat_ns', 'PIM_Lat_ns', 'PIM_Exec_Lat_ns',
            'ACTs_Per_Host_Line', 'Wasted_ACTs_Per_Switch',
            'Host_Burst_Hit_Rate_Pct', 'PIM_Hit_Rate_Pct', 'PIM_Speedup',
            'ACT_Commands', 'Useless_ACTs', 'PIM_ACT_Commands', 'PRE_Commands', 'PREA_Commands', 'PIM_Row_PREAs', 'Refresh_PREAs',
            'Mode_PREAs_Per_Job', 'Total_PREAs_Per_Job', 'RD_Commands', 'WR_Commands', 'PREA_Stall_Cycles',
            'Mean_Host_Turn_Bursts', 'Mean_Host_Turn_Lines', 'Mean_PIM_Turn_Reqs',
            'PIM_Start_Ticks', 'PIM_Completion', 'PIM_Steady_Ticks', 'PIM_Target_Ticks',
            'Completion_Over_Target', 'Steady_Over_Target',
            'Jobs_Meeting_QoS_Pct', 'Ch_Jobs_Meeting_QoS_Pct', 'Worst_Job_Over_Target', 'P95_Job_Over_Target',
            'PerJob_QoS_Pct', 'PerJob_Worst_Over_Target', 'Jobs_Completed', 'Sched_Total_Jobs', 'Unfinished_Expired_Jobs', 'Missing_Job_Indices',
            'Addr_Overflow_Reqs', 'Rank_CV_Pct', 'BG_CV_Pct', 'PIM_Reqs_Per_MInst',
            'PIM_Only_Ticks', 'PIM_Slowdown', 'PerJob_Extra_Cyc', 'Beats_Serial_Bound', 'Ch_PIM_Comp_StdDev_Ticks', 'Ch_BW_StdDev',
            'EBLC_Quota_Lends', 'EBLC_BLP_Bypasses', 'EBLC_PIM_BLP_Bypasses', 'EBLC_Lent_Granted_Bursts', 'EBLC_Lent_Consumed_Bursts',
            'EBLC_Adapt_Lend_0_Epochs', 'EBLC_Adapt_Lend_32_Epochs', 'EBLC_Adapt_Lend_64_Epochs',
            'EBLC_QoS_At_Risk_Epochs', 'EBLC_QoS_Blocked_Lends', 'EBLC_QoS_Blocked_BLP_Cycles', 'EBLC_QoS_Blocked_Opp_Host', 'EBLC_QoS_PIM_Boosted_Turns',
            'EBLC_PREA_Vetoes', 'EBLC_PREA_Cooled_ACTs', 'EBLC_PREA_Delayed_Cycles', 'EBLC_PREA_Overlap_Reqs',
            'Stall_Refresh', 'Stall_PREA_RPab', 'Stall_tRAS_Drain', 'Stall_QoS_BLP_Gated', 'Stall_Turn_Drain', 'Stall_Bank_Timing', 'Stall_Idle',
            'Total_Cycles', 'Total_DRAM_Cycles', 'Deadline_Miss', 'Deadline_Miss_Count'
        ])
        writer.writeheader()
        writer.writerows(summary_csv_rows)
    print(f"[OUTPUT] Saved summary CSV: {summary_csv_path}")

    # Write per-core time-to-N-instructions CSV
    per_core_ttl_path = os.path.join(run_csv_dir, 'per_core_time_to_limit.csv')
    ttl_rows = []
    for m_idx, comp in enumerate(all_mix_comps):
        base_cc = comp['baseline']['core_cycs']
        for exp in experiments:
            k = exp['key']
            c_cycs = comp[k]['core_cycs']
            c_ipcs = comp[k]['core_ipcs']
            b_ipcs = comp['baseline']['core_ipcs']
            for c_id in range(len(c_cycs)):
                sd = ((1.0 - (c_ipcs[c_id] / b_ipcs[c_id])) * 100.0) if (k != 'baseline' and b_ipcs[c_id] > 0) else 0.0
                ttl_rows.append({
                    'Mix': m_idx,
                    'Core': c_id,
                    'Policy': exp['name'],
                    'Key': k,
                    'Time_To_Limit_CPU_Cycles': int(c_cycs[c_id]),
                    'Baseline_CPU_Cycles': int(base_cc[c_id]) if c_id < len(base_cc) else 0,
                    'Core_IPC': f"{c_ipcs[c_id]:.4f}",
                    'Core_Slowdown_Pct': f"{sd:.2f}",
                })
    with open(per_core_ttl_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'Mix', 'Core', 'Policy', 'Key', 'Time_To_Limit_CPU_Cycles', 'Baseline_CPU_Cycles', 'Core_IPC', 'Core_Slowdown_Pct'
        ])
        writer.writeheader()
        writer.writerows(ttl_rows)
    print(f"[OUTPUT] Saved per-core time-to-limit CSV: {per_core_ttl_path}")

    # Write per-channel breakdown CSV
    channel_csv_path = os.path.join(run_csv_dir, 'per_channel_breakdown.csv')
    with open(channel_csv_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'Policy', 'Key', 'Channel', 'PIM_Requests', 'Host_Requests', 'Host_CAS_Bursts', 'Host_Lines_64B', 'Win_Host_Requests',
            'ACT_Count', 'PIM_ACT_Count', 'PRE_Count', 'PREA_Count', 'PIM_Row_PREA_Count', 'Refresh_PREA_Count',
            'RD_Count', 'WR_Count', 'PREA_Stall_Cycles',
            'Stall_Refresh', 'Stall_PREA_RPab', 'Stall_tRAS_Drain', 'Stall_QoS_BLP_Gated', 'Stall_Turn_Drain', 'Stall_Bank_Timing', 'Stall_Idle',
            'Host_BW_GBps', 'Win_Host_BW_GBps', 'PIM_BW_GBps', 'Host_Lat_ns', 'PIM_Lat_ns',
            'Host_Burst_Hit_Rate_Pct', 'PIM_Hit_Rate_Pct'
        ])
        writer.writeheader()
        writer.writerows(channel_csv_rows)
    print(f"[OUTPUT] Saved per-channel breakdown CSV: {channel_csv_path}")

    if len(mixes) > 1:
        per_mix_csv_path = os.path.join(run_csv_dir, 'per_mix_summary.csv')
        with open(per_mix_csv_path, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=[
                'Mix', 'Policy', 'Key', 'Host_IPC', 'Host_Slowdown_Pct',
                'Weighted_Speedup', 'Harmonic_Speedup', 'Worst_Core_Slowdown_Pct',
                'Host_BW_GBps', 'Win_Host_BW_GBps', 'PIM_BW_GBps', 'Active_PIM_BW_GBps',
                'Host_Lat_ns', 'PIM_Lat_ns', 'PIM_Exec_Lat_ns',
                'ACTs_Per_Host_Line', 'Wasted_ACTs_Per_Switch',
                'Host_Burst_Hit_Rate_Pct', 'PIM_Hit_Rate_Pct', 'PIM_Speedup',
                'ACT_Commands', 'Useless_ACTs', 'PIM_ACT_Commands', 'PRE_Commands', 'PREA_Commands', 'PIM_Row_PREAs', 'Refresh_PREAs',
                'Mode_PREAs_Per_Job', 'Total_PREAs_Per_Job', 'RD_Commands', 'WR_Commands', 'PREA_Stall_Cycles',
                'Mean_Host_Turn_Bursts', 'Mean_PIM_Turn_Reqs', 'Ch_PIM_Comp_StdDev_Ticks',
                'PIM_Start_Ticks', 'PIM_Steady_Ticks', 'PIM_Max_Job_Ticks', 'PIM_Target_Ticks',
                'Completion_Over_Target', 'Steady_Over_Target',
                'Jobs_Meeting_QoS_Pct', 'Ch_Jobs_Meeting_QoS_Pct', 'Worst_Job_Over_Target', 'P95_Job_Over_Target',
                'PerJob_QoS_Pct', 'PerJob_Worst_Over_Target', 'Jobs_Completed', 'Sched_Total_Jobs', 'Unfinished_Expired_Jobs', 'Missing_Job_Indices',
                'Addr_Overflow_Reqs', 'Rank_CV_Pct', 'BG_CV_Pct', 'PIM_Reqs_Per_MInst',
                'PIM_Only_Ticks', 'PIM_Slowdown', 'Total_Cycles', 'Total_DRAM_Cycles', 'Deadline_Miss'
            ])
            writer.writeheader()
            writer.writerows(per_mix_csv_rows)
        print(f"[OUTPUT] Saved per-mix CSV: {per_mix_csv_path}")

        per_bench_rows = []
        for bname in sorted(per_bench_accum.keys()):
            b_data = per_bench_accum[bname]
            base_vals = [x[0] for x in b_data.get('baseline', [])]
            base_avg = sum(base_vals) / len(base_vals) if base_vals else 0.0
            row = {'Benchmark': bname, 'Appearances': len(base_vals), 'Baseline_IPC': f"{base_avg:.4f}"}
            for exp in experiments:
                if exp['key'] == 'baseline':
                    continue
                k = exp['key']
                pairs = b_data.get(k, [])
                avg_ipc = sum(x[0] for x in pairs) / len(pairs) if pairs else 0.0
                avg_sd = (sum((1.0 - (x[0] / x[1])) * 100.0 for x in pairs if x[1] > 0) / len(pairs)) if pairs else 0.0
                row[f"{k}_IPC"] = f"{avg_ipc:.4f}"
                row[f"{k}_Slowdown_Pct"] = f"{avg_sd:.2f}"
            per_bench_rows.append(row)

        per_bench_csv_path = os.path.join(run_csv_dir, 'per_benchmark_ipc.csv')
        fieldnames = ['Benchmark', 'Appearances', 'Baseline_IPC'] + [
            col for exp in experiments if exp['key'] != 'baseline'
            for col in (f"{exp['key']}_IPC", f"{exp['key']}_Slowdown_Pct")
        ]
        with open(per_bench_csv_path, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(per_bench_rows)
        print(f"[OUTPUT] Saved per-benchmark IPC CSV: {per_bench_csv_path}")
        padded_names = [r['Benchmark'] for r in per_bench_rows if int(r['Appearances']) > 1]
        if padded_names:
            print(f"[NOTE R5] {len(padded_names)} Mix 0 traces padded into Mix 1 (weight 2x in 2-mix mean): {padded_names}")
            uniq_parts = []
            for exp in experiments:
                if exp['key'] == 'baseline':
                    continue
                k = exp['key']
                mean_sd = sum(float(r[f"{k}_Slowdown_Pct"]) for r in per_bench_rows) / float(len(per_bench_rows))
                uniq_parts.append(f"{k}={mean_sd:.2f}%")
            print(f"[NOTE R5] Unique-{len(per_bench_rows)}-benchmark equal-weight mean slowdown: " + ", ".join(uniq_parts))

if __name__ == '__main__':
    main()
