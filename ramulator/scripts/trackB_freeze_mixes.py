#!/usr/bin/env python3
"""
Task B1.3: Reproducible Quartile Bucketing, Freeze 5 Mix Configs & Freeze Policy Cfgs.

Reads:
  ramulator/results/hetero_host/standalone_trace_profile.csv
Writes under ramulator/configs/hetero_host/:
  - mixes.json                    (exact 16-core trace list & core_class H/L per mix)
  - MIX_MANIFEST.md               (Rule 2 & Rule 3 quartile/replication documentation)
  - mix_<MIX_ID>.cfg              (human-readable 16-core mix definition)
  - base_standalone_{2m,6m}.cfg
  - base_at090_{150_2m,215_6m}.cfg
  - base_at098_{150_2m,215_6m}.cfg
  - base_eblc_{150_2m,215_6m}.cfg
"""
import csv
import json
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAM_DIR = os.path.dirname(SCRIPT_DIR)
PROFILE_CSV = os.path.join(RAM_DIR, "results", "hetero_host", "standalone_trace_profile.csv")
CFG_DIR = os.path.join(RAM_DIR, "configs", "hetero_host")

COMMON_HEADER = """################################################################################
# Track B (hetero-host) Frozen Configuration
# Base: main @ 85f4cb62 / 9eab4349 | LPDDR5-6400 8Gb_x16 | 3:4 (2.40 GHz CPU)
################################################################################
standard = LPDDR5
channels = 4
ranks = 2
speed = LPDDR5_6400
org = LPDDR5_8Gb_x16

record_cmd_trace = off
print_cmd_trace = off

cpu_tick = 3
mem_tick = 4

early_exit = on
expected_limit_insts = {insts}
warmup_insts = 200000
cache = no
translation = Random
addr_map_fix = on
host_line_bursts = 2
"""


def write_policy_cfgs():
    os.makedirs(CFG_DIR, exist_ok=True)
    for insts, tag in ((2000000, "2m"), (6000000, "6m")):
        with open(os.path.join(CFG_DIR, f"base_standalone_{tag}.cfg"), "w", newline="\n") as f:
            f.write(COMMON_HEADER.format(insts=insts) + """
pim = false
pim_only = off
pim_streaming = on
pim_duty_cycle = 0.83
pim_scope = channel
scheduling_policy = FR-FCFS
pim_work = 65536
pim_target_time = 1526345
n_limit = 64
p_limit = 64
n_min = 16
n_max = 128
blc_step = 8
blc_lambda = 0.01
batch_size = 64
pim_readq_cap = 0.50
eblc_lending = off
eblc_blp = off
eblc_qos = off
eblc_prea_look = off
""")

    targets = [("150", 1064892, 2000000, "2m"), ("215", 1526345, 6000000, "6m")]
    for t_tag, t_ticks, insts, itag in targets:
        # AT-BLC 0.90T
        with open(os.path.join(CFG_DIR, f"base_at090_{t_tag}_{itag}.cfg"), "w", newline="\n") as f:
            f.write(COMMON_HEADER.format(insts=insts) + f"""
pim = true
pim_only = off
pim_streaming = on
pim_duty_cycle = 0.83
pim_scope = channel
scheduling_policy = AT_BLC
pim_work = 65536
pim_target_time = {t_ticks}
n_limit = 64
p_limit = 64
n_min = 16
n_max = 128
blc_step = 8
blc_lambda = 0.01
batch_size = 64
pim_readq_cap = 0.50
eblc_lending = off
eblc_blp = off
eblc_qos = off
eblc_prea_look = off
blc_target_margin = 0.90
""")
        # AT-BLC 0.98T
        with open(os.path.join(CFG_DIR, f"base_at098_{t_tag}_{itag}.cfg"), "w", newline="\n") as f:
            f.write(COMMON_HEADER.format(insts=insts) + f"""
pim = true
pim_only = off
pim_streaming = on
pim_duty_cycle = 0.83
pim_scope = channel
scheduling_policy = AT_BLC
pim_work = 65536
pim_target_time = {t_ticks}
n_limit = 64
p_limit = 64
n_min = 16
n_max = 128
blc_step = 8
blc_lambda = 0.01
batch_size = 64
pim_readq_cap = 0.50
eblc_lending = off
eblc_blp = off
eblc_qos = off
eblc_prea_look = off
blc_target_margin = 0.98
""")
        # E-BLC Branch A (warm_off_gb02_nolend, P <= 256)
        with open(os.path.join(CFG_DIR, f"base_eblc_{t_tag}_{itag}.cfg"), "w", newline="\n") as f:
            f.write(COMMON_HEADER.format(insts=insts) + f"""
pim = true
pim_only = off
pim_streaming = on
pim_duty_cycle = 0.83
pim_scope = eblc_rank
scheduling_policy = E_BLC
pim_work = 65536
pim_target_time = {t_ticks}
n_limit = 64
p_limit = 64
n_min = 16
n_max = 128
blc_step = 8
blc_lambda = 0.01
batch_size = 64
pim_readq_cap = 0.50
eblc_lending = off
eblc_blp = on
eblc_qos = on
eblc_prea_look = on
eblc_adaptive_lending = off
eblc_decouple_base_n = off
eblc_qos_warm_start = off
eblc_qos_max_p_mult = 4
eblc_max_epoch_lend = 0
eblc_qos_thresh_low = 0.02
eblc_qos_thresh_recover = 0.05
eblc_qos_thresh_high_exit = 0.06
eblc_qos_thresh_high = 0.08
""")


def load_profiles():
    rows = []
    with open(PROFILE_CSV, "r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r["ipc_1core_alone"] = float(r["ipc_1core_alone"])
            r["llc_mpki"] = float(r["llc_mpki"])
            r["rbhr_pct"] = float(r["rbhr_pct"])
            r["rw_ratio"] = float(r["rw_ratio"])
            r["bw_gbps"] = float(r["bw_gbps"])
            rows.append(r)
    return rows


def rank_suite(items):
    by_mpki = sorted(items, key=lambda x: (x["llc_mpki"], x["bw_gbps"]))
    by_bw = sorted(items, key=lambda x: (x["bw_gbps"], x["llc_mpki"]))
    mpki_r = {x["trace_name"]: i for i, x in enumerate(by_mpki)}
    bw_r = {x["trace_name"]: i for i, x in enumerate(by_bw)}
    return sorted(
        items,
        key=lambda x: (-(mpki_r[x["trace_name"]] + bw_r[x["trace_name"]]), -x["llc_mpki"], -x["bw_gbps"], x["trace_name"]),
    )


def main():
    write_policy_cfgs()
    rows = load_profiles()
    s26_ord = rank_suite([r for r in rows if r["suite"] == "spec2026"])
    s06_ord = rank_suite([r for r in rows if r["suite"] == "spec2006"])
    by_key = {(r["suite"], r["trace_name"]): r for r in rows}

    # S26 quartiles (26 traces -> 6-trace top quartile H_Q1, 6-trace bottom quartile L_Q4)
    s26_hq1 = [r["trace_name"] for r in s26_ord[:6]]
    s26_lq4 = [r["trace_name"] for r in s26_ord[-6:]]
    s26_top_half = s26_ord[:13]
    s26_bot_half = s26_ord[13:]

    # Diverse RBHR inside H for S26_8H_8L: add 2 lower-RBHR upper-half traces not in H_Q1
    s26_top_non_q1 = sorted([r for r in s26_top_half if r["trace_name"] not in s26_hq1], key=lambda x: x["rbhr_pct"])
    s26_8h_pool = s26_hq1 + [s26_top_non_q1[0]["trace_name"], s26_top_non_q1[1]["trace_name"]]
    s26_bot_non_q4 = [r["trace_name"] for r in reversed(s26_bot_half) if r["trace_name"] not in s26_lq4]
    s26_8l_pool = s26_bot_non_q4[:2] + s26_lq4

    # Opposing locality: 8 highest-RBHR in top-half + 8 lowest-RBHR in bottom-half
    s26_h_hi = [r["trace_name"] for r in sorted(s26_top_half, key=lambda x: (-x["rbhr_pct"], -x["llc_mpki"]))[:8]]
    s26_l_lo = [r["trace_name"] for r in sorted(s26_bot_half, key=lambda x: (x["rbhr_pct"], x["llc_mpki"]))[:8]]

    # S06 quartiles (16 traces -> 4-trace H_Q1, 4-trace L_Q4, replicated 2x cleanly)
    s06_hq1 = [r["trace_name"] for r in s06_ord[:4]]
    s06_lq4 = [r["trace_name"] for r in s06_ord[-4:]]

    mix_specs = [
        (
            "S26_4H_12L", "spec2026",
            s26_hq1[:4], s26_lq4 * 2,
            "Top 4 from 6-trace S26 H_Q1 + 2x balanced replication of all 6 traces in S26 L_Q4.",
        ),
        (
            "S26_8H_8L", "spec2026",
            s26_8h_pool, s26_8l_pool,
            f"All 6 S26 H_Q1 + 2 lowest-RBHR upper-half H traces ({s26_8h_pool[6]}, {s26_8h_pool[7]}) for diverse H RBHR + 8 distinct lower-half L traces (6 L_Q4 + {s26_8l_pool[0]}, {s26_8l_pool[1]}).",
        ),
        (
            "S26_12H_4L", "spec2026",
            s26_hq1 * 2, s26_lq4[:4],
            "2x balanced replication of all 6 S26 H_Q1 traces + 4 distinct memory-accessing traces from S26 L_Q4 (721.gcc_r, 729.abc_r, 749.fotonik3d_r, 765.roms_r).",
        ),
        (
            "S26_8H_hi_8L_lo", "spec2026",
            s26_h_hi, s26_l_lo,
            "Top-half MPKI+BW (13 traces) sorted by highest RBHR (top 8 streaming H) + bottom-half MPKI+BW (13 traces) sorted by lowest RBHR (bottom 8 random L).",
        ),
        (
            "S06_8H_8L", "spec2006",
            s06_hq1 * 2, s06_lq4 * 2,
            "2x balanced replication of 4-trace SPEC2006 H_Q1 (core0_mcf, core2_milc, core1_lbm, core9_zeusmp) + 2x replication of 4-trace L_Q4 (core8_bzip2, core10_gromacs, core14_h264ref, core13_sjeng).",
        ),
    ]

    manifest = {}
    md_lines = [
        "# Track B (`hetero-host`) Frozen 5-Mix Manifest",
        "",
        "Generated reproducibly from `ramulator/results/hetero_host/standalone_trace_profile.csv` (Rules 2 & 3).",
        "- **Rule 2 (Suite Separation):** `SPEC CPU2026` and `SPEC CPU2006` are kept strictly separate.",
        "- **Rule 3 (Quartile Replication Transparency):** Every replication rule and exact 16-core trace assignment is listed below.",
        "",
    ]

    for mix_id, suite, h_list, l_list, rule_desc in mix_specs:
        assert len(h_list) + len(l_list) == 16
        tdir = "spec2026_traces" if suite == "spec2026" else "16core_traces"
        cores = []
        for idx, tname in enumerate(h_list + l_list):
            ccls = "H" if idx < len(h_list) else "L"
            p = by_key[(suite, tname)]
            cores.append({
                "core_id": idx,
                "trace_name": tname,
                "trace_rel": f"cputraces/{tdir}/{tname}.trace",
                "core_class": ccls,
                "ipc_1core_alone": p["ipc_1core_alone"],
                "llc_mpki": p["llc_mpki"],
                "bw_gbps": p["bw_gbps"],
                "rbhr_pct": p["rbhr_pct"],
            })

        manifest[mix_id] = {
            "mix_id": mix_id,
            "suite": suite,
            "n_H": len(h_list),
            "n_L": len(l_list),
            "rule": rule_desc,
            "cores": cores,
        }

        # Write mix_<MIX_ID>.cfg
        with open(os.path.join(CFG_DIR, f"mix_{mix_id}.cfg"), "w", newline="\n") as cf:
            cf.write(f"# Track B Frozen Mix: {mix_id} ({suite})\n")
            cf.write(f"# Rule: {rule_desc}\n")
            cf.write(f"mix_id = {mix_id}\nsuite = {suite}\nn_H = {len(h_list)}\nn_L = {len(l_list)}\n")
            for c in cores:
                cf.write(f"core_{c['core_id']} = {c['trace_rel']}  # {c['core_class']} (MPKI={c['llc_mpki']:.2f}, BW={c['bw_gbps']:.3f}, RBHR={c['rbhr_pct']:.2f}%)\n")

        md_lines.append(f"## {mix_id} (`{suite}`, `{len(h_list)}H + {len(l_list)}L`)")
        md_lines.append(f"- **Selection Rule:** {rule_desc}")
        md_lines.append("| Core | Class | Trace | `IPC_1c` | `MPKI` | `BW (GB/s)` | `RBHR%` |")
        md_lines.append("|---:|:---:|---|---:|---:|---:|---:|")
        for c in cores:
            md_lines.append(
                f"| {c['core_id']} | **{c['core_class']}** | `{c['trace_name']}` | "
                f"{c['ipc_1core_alone']:.4f} | {c['llc_mpki']:.2f} | {c['bw_gbps']:.3f} | {c['rbhr_pct']:.2f}% |"
            )
        md_lines.append("")

    with open(os.path.join(CFG_DIR, "mixes.json"), "w", encoding="utf-8") as jf:
        json.dump(manifest, jf, indent=2)
    with open(os.path.join(CFG_DIR, "MIX_MANIFEST.md"), "w", encoding="utf-8") as mf:
        mf.write("\n".join(md_lines) + "\n")

    print(f"Froze 5 mixes + 8 policy base cfgs under {CFG_DIR}")


if __name__ == "__main__":
    main()
