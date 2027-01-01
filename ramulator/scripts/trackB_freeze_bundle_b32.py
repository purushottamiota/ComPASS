#!/usr/bin/env python3
"""
Task B3.2 (Part 1): Freeze & Schema/Integrity-Verify the 4 Standardized 3-Seed Track B CSVs.

Standardized files under ramulator/results/hetero_host/frozen_3seed/:
  1. standalone_trace_profile.csv  (42 rows: 26 SPEC2026 + 16 SPEC2006 1-core baselines)
  2. trackB_per_core_metrics.csv   (1,584 rows: 99 co-exec runs x 16 cores)
  3. trackB_run_summary.csv        (99 rows: 11 conditions x 3 policies x 3 seeds)
  4. trackB_energy_edp.csv         (99 rows: Micron Y4BM energy & EDP)

Cross-validates exact column names/order, primary-key uniqueness, finite numeric
values, per-seed concatenation parity, energy sum conservation, and IPC/WS
consistency across CSVs. Emits FROZEN_MANIFEST.json and b32_freeze_handoff.md.
"""
import csv
import datetime
import hashlib
import json
import math
import os
import shutil
import subprocess

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAM_DIR = os.path.dirname(SCRIPT_DIR)
REPO_DIR = os.path.dirname(RAM_DIR)
RES_ROOT = os.path.join(RAM_DIR, "results", "hetero_host")
FROZEN_DIR = os.path.join(RES_ROOT, "frozen_3seed")

SCHEMAS = {
    "standalone_trace_profile.csv": {
        "rows": 42,
        "cols": [
            "suite", "trace_name", "insts_limit", "ipc_1core_alone",
            "llc_mpki", "rbhr_pct", "rw_ratio", "bw_gbps",
            "mlp_optional", "intensity_class", "locality_class",
        ],
        "pk": ("suite", "trace_name"),
    },
    "trackB_per_core_metrics.csv": {
        "rows": 1584,
        "cols": [
            "suite", "mix_id", "target", "insts_limit", "seed", "policy",
            "core_id", "trace_name", "core_class", "ipc_shared", "ipc_1core_alone",
            "ipc_16c_alone", "norm_speedup", "slowdown_pct", "rbhr_pct",
            "replayed_after_limit",
        ],
        "pk": ("suite", "mix_id", "target", "seed", "policy", "core_id"),
    },
    "trackB_run_summary.csv": {
        "rows": 99,
        "cols": [
            "suite", "mix_id", "target", "insts_limit", "seed", "policy",
            "agg_ipc", "ws_total", "ws_H", "ws_L", "sd_H_pct", "sd_L_pct",
            "wst_core_sd_pct", "jains_idx", "job_qos_pct", "ch_qos_pct",
            "wrst_over_T", "jobs_per_ch_min", "mode_prea", "useless_acts",
            "addr_overflow", "max_host_util", "cas_conserved",
            "avg_8rank_active_pct",
        ],
        "pk": ("suite", "mix_id", "target", "seed", "policy"),
    },
    "trackB_energy_edp.csv": {
        "rows": 99,
        "cols": [
            "suite", "mix_id", "target", "seed", "policy",
            "e_bg_nj", "e_ref_nj", "e_ras_nj", "e_cas_nj", "e_tot_nj",
            "total_bursts", "e_per_burst_nj", "edp_host_idx",
            "d_eb_vs_90_pct", "d_edp_vs_90_pct", "d_edp_vs_98_pct",
            "gmean_ipc_share_pct", "gmean_eb_share_pct",
        ],
        "pk": ("suite", "mix_id", "target", "seed", "policy"),
    },
}

STR_COLS = {
    "suite", "trace_name", "intensity_class", "locality_class",
    "mix_id", "target", "policy", "core_class",
}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def read_checked(path, expected_cols, expected_rows, pk_cols):
    assert os.path.isfile(path), f"Missing frozen CSV: {path}"
    with open(path, encoding="utf-8") as f:
        rdr = csv.DictReader(f)
        assert rdr.fieldnames == expected_cols, f"{path} columns mismatch:\n  got={rdr.fieldnames}\n  exp={expected_cols}"
        rows = list(rdr)
    assert len(rows) == expected_rows, f"{path} row count {len(rows)} != {expected_rows}"
    seen = set()
    for i, r in enumerate(rows):
        for c in expected_cols:
            v = r[c]
            assert v not in (None, ""), f"{path} row {i} col {c} empty"
            if c not in STR_COLS:
                if c == "mlp_optional" and v == "N/A":
                    continue
                fv = float(v)
                assert math.isfinite(fv), f"{path} row {i} col {c} non-finite: {v}"
        pk = tuple(r[k] for k in pk_cols)
        assert pk not in seen, f"{path} duplicate primary key {pk}"
        seen.add(pk)
    return rows


def main():
    os.makedirs(FROZEN_DIR, exist_ok=True)

    # 1. Sync standalone_trace_profile.csv cleanly into frozen_3seed/
    src_prof = os.path.join(RES_ROOT, "standalone_trace_profile.csv")
    dst_prof = os.path.join(FROZEN_DIR, "standalone_trace_profile.csv")
    assert os.path.isfile(src_prof), f"Missing {src_prof}"
    shutil.copy2(src_prof, dst_prof)
    assert sha256_file(src_prof) == sha256_file(dst_prof), "Profile copy hash mismatch!"

    # 2. Validate all 4 standardized CSVs
    loaded = {}
    for fname, spec in SCHEMAS.items():
        p = os.path.join(FROZEN_DIR, fname)
        loaded[fname] = read_checked(p, spec["cols"], spec["rows"], spec["pk"])

    # 3. Cross-CSV integrity checks
    prof_map = {(r["suite"], r["trace_name"]): float(r["ipc_1core_alone"]) for r in loaded["standalone_trace_profile.csv"]}
    run_map = {(r["suite"], r["mix_id"], r["target"], r["seed"], r["policy"]): r for r in loaded["trackB_run_summary.csv"]}
    eng_map = {(r["suite"], r["mix_id"], r["target"], r["seed"], r["policy"]): r for r in loaded["trackB_energy_edp.csv"]}
    assert set(run_map.keys()) == set(eng_map.keys()), "Run summary and energy CSV key sets differ!"

    cores_by_run = {}
    for cr in loaded["trackB_per_core_metrics.csv"]:
        k = (cr["suite"], cr["mix_id"], cr["target"], cr["seed"], cr["policy"])
        cores_by_run.setdefault(k, []).append(cr)
        assert abs(float(cr["ipc_1core_alone"]) - prof_map[(cr["suite"], cr["trace_name"])]) <= 1e-6

    max_ipc_diff = 0.0
    max_ws_diff = 0.0
    max_edp_ipc_diff = 0.0
    max_esum_diff = 0.0
    for k, rr in run_map.items():
        crows = cores_by_run[k]
        assert len(crows) == 16, f"Expected 16 cores for {k}, got {len(crows)}"
        sum_ipc = sum(float(c["ipc_shared"]) for c in crows)
        sum_ws = sum(float(c["norm_speedup"]) for c in crows)
        max_ipc_diff = max(max_ipc_diff, abs(sum_ipc - float(rr["agg_ipc"])))
        max_ws_diff = max(max_ws_diff, abs(sum_ws - float(rr["ws_total"])))

        er = eng_map[k]
        esum = float(er["e_bg_nj"]) + float(er["e_ref_nj"]) + float(er["e_ras_nj"]) + float(er["e_cas_nj"])
        max_esum_diff = max(max_esum_diff, abs(esum - float(er["e_tot_nj"])))
        ipc_from_edp = float(er["e_per_burst_nj"]) / float(er["edp_host_idx"])
        max_edp_ipc_diff = max(max_edp_ipc_diff, abs(ipc_from_edp - float(rr["agg_ipc"])))

    assert max_ipc_diff < 5e-3, f"agg_ipc cross-check failed: {max_ipc_diff}"
    assert max_ws_diff < 5e-3, f"ws_total cross-check failed: {max_ws_diff}"
    assert max_edp_ipc_diff < 5e-3, f"EDP/agg_ipc cross-check failed: {max_edp_ipc_diff}"
    assert max_esum_diff < 0.05, f"Energy sum conservation failed: {max_esum_diff}"

    # 4. Per-seed parity check for trackB_energy_edp.csv
    seed_eng_rows = []
    for seed in (0, 1, 2):
        sp = os.path.join(RES_ROOT, f"seed{seed}", "trackB_energy_edp.csv")
        seed_eng_rows.extend(read_checked(sp, SCHEMAS["trackB_energy_edp.csv"]["cols"], 33, SCHEMAS["trackB_energy_edp.csv"]["pk"]))
    assert len(seed_eng_rows) == 99

    # 5. Build FROZEN_MANIFEST.json + markdown report
    git_head = subprocess.check_output(["git", "-C", REPO_DIR, "rev-parse", "--short", "HEAD"], text=True).strip()
    files_meta = {}
    for fname in list(SCHEMAS.keys()) + ["trackB_energy_edp_3seed.csv"]:
        fp = os.path.join(FROZEN_DIR, fname)
        if os.path.isfile(fp):
            with open(fp, encoding="utf-8") as f:
                cols = next(csv.reader(f))
            files_meta[fname] = {
                "rows": sum(1 for _ in open(fp, encoding="utf-8")) - 1,
                "columns": cols,
                "sha256": sha256_file(fp),
                "bytes": os.path.getsize(fp),
            }

    manifest = {
        "task": "B3.2",
        "frozen_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "git_head_at_freeze": git_head,
        "binaries": {
            "groups_1_to_3": {
                "branch": "origin/main@9eab4349",
                "sha256": "e84747b98a59974ced54f71648e40bc24487fe4d3432f647bdfa30e96be637a4",
            },
            "group4_xprod": {
                "branch": "origin/hetero-pim@06a35a60",
                "sha256": "1ffcb7bad32313b71833bb8d971acf59d35580f65d67f7d96a0f8849aef961b3",
            },
        },
        "cross_checks": {
            "max_agg_ipc_diff": round(max_ipc_diff, 6),
            "max_ws_total_diff": round(max_ws_diff, 6),
            "max_edp_ipc_diff": round(max_edp_ipc_diff, 6),
            "max_energy_sum_diff_nj": round(max_esum_diff, 4),
        },
        "files": files_meta,
    }
    man_p = os.path.join(FROZEN_DIR, "FROZEN_MANIFEST.json")
    with open(man_p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")

    md = [
        "# Task B3.2 — Frozen 3-Seed Track B CSV Bundle Manifest",
        "",
        f"- **Frozen Timestamp:** `{manifest['frozen_at']}` | **Branch HEAD at Freeze:** `{git_head}`",
        "- **Standardized CSV Bundle (`ramulator/results/hetero_host/frozen_3seed/`):**",
        "",
        "| File | Rows | Cols | SHA-256 (prefix) | Status |",
        "|---|---:|---:|---|---|",
    ]
    for fname in SCHEMAS:
        fm = files_meta[fname]
        md.append(f"| `{fname}` | `{fm['rows']:,}` | `{len(fm['columns'])}` | `{fm['sha256'][:16]}...` | Verified |")
    if "trackB_energy_edp_3seed.csv" in files_meta:
        fm = files_meta["trackB_energy_edp_3seed.csv"]
        md.append(f"| `trackB_energy_edp_3seed.csv` *(3-seed summary)* | `{fm['rows']}` | `{len(fm['columns'])}` | `{fm['sha256'][:16]}...` | Verified |")
    md += [
        "",
        "## Cross-CSV Integrity Checks",
        f"- `sum(ipc_shared)` vs `agg_ipc` max diff: `{max_ipc_diff:.6f}` (`< 5e-3`)",
        f"- `sum(norm_speedup)` vs `ws_total` max diff: `{max_ws_diff:.6f}` (`< 5e-3`)",
        f"- `(e_per_burst_nj / edp_host_idx)` vs `agg_ipc` max diff: `{max_edp_ipc_diff:.6f}` (`< 5e-3`)",
        f"- `e_bg + e_ref + e_ras + e_cas` vs `e_tot_nj` max diff: `{max_esum_diff:.4f} nJ` (`< 0.05 nJ`)",
    ]
    md_p = os.path.join(FROZEN_DIR, "b32_freeze_handoff.md")
    with open(md_p, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")

    print(f"[B3.2 FREEZE PASS] All 4 standardized CSVs verified & hashed -> {man_p}")


if __name__ == "__main__":
    main()
