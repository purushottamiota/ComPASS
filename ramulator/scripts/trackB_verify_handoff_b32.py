#!/usr/bin/env python3
"""
Task B3.2 (Part 2): Day 3 Midday Handoff Ingestion Verification.

Pulls Track A's unmodified `a33_full_h1_h6_stats.py` and frozen Track A CSVs from
`origin/hetero-pim` into an isolated temp workspace, executes `a33_full_h1_h6_stats.py`
directly against Track B's frozen 3-seed CSV bundle, and verifies zero-friction
ingestion across H1 (30 run-keys), H2 (30 + 6 keys), H6 (3 dyn_pim keys), and H3-H5.
"""
import csv
import os
import subprocess
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RAM_DIR = os.path.dirname(SCRIPT_DIR)
REPO_DIR = os.path.dirname(RAM_DIR)
TRACKB_FROZEN = os.path.join(RAM_DIR, "results", "hetero_host", "frozen_3seed")
TRACKA_REF = "origin/hetero-pim"


def git_extract(git_path, dst_path):
    raw = subprocess.check_output(
        ["git", "-C", REPO_DIR, "show", f"{TRACKA_REF}:{git_path}"],
    )
    with open(dst_path, "wb") as f:
        f.write(raw)


def main():
    with tempfile.TemporaryDirectory(prefix="b32_handoff_") as td:
        ta_dir = os.path.join(td, "tracka")
        out_dir = os.path.join(td, "merged")
        os.makedirs(ta_dir, exist_ok=True)
        os.makedirs(out_dir, exist_ok=True)

        a33_py = os.path.join(td, "a33_full_h1_h6_stats.py")
        git_extract("ramulator/scripts/a33_full_h1_h6_stats.py", a33_py)
        for fn in ("trackA_run_summary.csv", "trackA_per_job_metrics.csv"):
            git_extract(f"ramulator/results/hetero_pim/frozen_3seed/{fn}", os.path.join(ta_dir, fn))

        cmd = [
            sys.executable, a33_py,
            "--tracka-dir", ta_dir,
            "--trackb-dir", TRACKB_FROZEN,
            "--out-dir", out_dir,
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        assert proc.returncode == 0, f"a33_full_h1_h6_stats.py failed:\n{proc.stdout}"

        stats_csv = os.path.join(out_dir, "h1_h6_full_stats.csv")
        assert os.path.isfile(stats_csv), "Missing h1_h6_full_stats.csv"
        with open(stats_csv, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))

    by_hyp = {}
    for r in rows:
        by_hyp.setdefault(r["hyp_id"], []).append(r)

    for hid in ("H1", "H2", "H3", "H4", "H5", "H6"):
        assert hid in by_hyp and len(by_hyp[hid]) > 0, f"Missing hypothesis {hid}"

    # Verify exact expected run counts for Track B hypotheses
    for r in by_hyp["H1"]:
        assert int(r["n_runs"]) == 30, f"H1 n_runs={r['n_runs']} != 30: {r}"
    rbhr_rows = [r for r in by_hyp["H2"] if r["metric"] == "rbhr_pct"]
    other_h2 = [r for r in by_hyp["H2"] if r["metric"] != "rbhr_pct"]
    assert len(rbhr_rows) == 2 and all(int(r["n_runs"]) == 6 for r in rbhr_rows)
    assert len(other_h2) == 6 and all(int(r["n_runs"]) == 30 for r in other_h2)
    assert len(by_hyp["H6"]) == 8 and all(int(r["n_runs"]) == 3 for r in by_hyp["H6"])

    md = [
        "# Task B3.2 — Day 3 Midday Handoff & `a33_full_h1_h6_stats.py` Ingestion Check",
        "",
        f"- **Track A Script Verified:** `{TRACKA_REF}:ramulator/scripts/a33_full_h1_h6_stats.py` (`rc = 0`)",
        f"- **Track B Input Bundle:** `ramulator/results/hetero_host/frozen_3seed/` (`4` standardized CSVs)",
        f"- **Total Joint Tests Generated:** `{len(rows)}` primary run-level exact Wilcoxon tests (`"
        + ", ".join(f"{h}={len(by_hyp[h])}" for h in sorted(by_hyp)) + "`)",
        "",
        "## Track B Supported Hypotheses (`H1`, `H2`, `H6`) Ingestion Summary",
        "",
        f"| Hyp | Test Description | `n_runs` | `E-BLC` Mean | `Ref` Mean | `Mean Delta` | `d_z` | Raw `p` | Holm `p` (`m={len(rows)}`) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for hid in ("H1", "H2", "H6"):
        for r in by_hyp[hid]:
            md.append(
                f"| `{r['hyp_id']}` | {r['description']} | {r['n_runs']} | {r['eblc_mean']} | {r['ref_mean']} | "
                f"{r['mean_diff']} | {r['cohen_dz']} | {r['raw_p']} | {r['holm_p']} |"
            )

    out_md = os.path.join(TRACKB_FROZEN, "b32_handoff_check.md")
    with open(out_md, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")

    print(f"[B3.2 HANDOFF PASS] a33_full_h1_h6_stats.py ingested real Track B CSVs cleanly -> {out_md}")


if __name__ == "__main__":
    main()
