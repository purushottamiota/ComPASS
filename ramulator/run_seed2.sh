#!/usr/bin/env bash
set -euo pipefail

SEED="2"
SUITES="${SUITES:-spec2006 spec2026}"
MULTS="${MULTS:-1.25 1.5 1.75 2.15 3.0}"
WARMS="${WARMS-off on}"
GBS="${GBS-gb00 gb02 gb04}"
RUN_ATBLC_RANK="${RUN_ATBLC_RANK:-1}"
RUN_TIGHT_125_BASELINES="${RUN_TIGHT_125_BASELINES:-1}"
RUN_LOOSE_CEILINGS="${RUN_LOOSE_CEILINGS:-0}"
SKIP_PULL="${SKIP_PULL:-0}"
FORCE_BASELINES="${FORCE_BASELINES:-0}"
FORCE_EBLC="${FORCE_EBLC:-0}"
FORCE_TIGHT_125="${FORCE_TIGHT_125:-0}"
FORCE_LOOSE_CEILINGS="${FORCE_LOOSE_CEILINGS:-0}"
export PYTHONDONTWRITEBYTECODE=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "=== [1/4] Updating repository (git pull) ==="
if [ "$SKIP_PULL" != "1" ]; then
  cd "$REPO_ROOT"
  git checkout -- ramulator/__pycache__/ 2>/dev/null || true
  git pull --ff-only
else
  echo "[SKIP] SKIP_PULL=1"
fi

echo "=== [2/4] Building Ramulator (make -j) ==="
cd "$SCRIPT_DIR"
NPROC="$(nproc 2>/dev/null || getconf _NPROCESSORS_ONLN 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)"
make -j"$NPROC"

if [ -r /proc/meminfo ]; then
  MEM_GIB="$(awk '/MemTotal/ {printf "%d", $2/1048576}' /proc/meminfo 2>/dev/null || echo 8)"
elif command -v sysctl >/dev/null 2>&1; then
  MEM_BYTES="$(sysctl -n hw.memsize 2>/dev/null || echo 8589934592)"
  MEM_GIB="$(( MEM_BYTES / 1073741824 ))"
else
  MEM_GIB="8"
fi
SAFE_MEM_SLOTS=$(( MEM_GIB > 2 ? MEM_GIB * 2 : 2 ))
DEFAULT_SLOTS=$(( NPROC < SAFE_MEM_SLOTS ? NPROC : SAFE_MEM_SLOTS ))
[ "$DEFAULT_SLOTS" -lt 1 ] && DEFAULT_SLOTS=1
MAX_SLOTS="${MAX_SLOTS:-$DEFAULT_SLOTS}"

echo "=== [3/4] Running Seed ${SEED} sweep (MAX_SLOTS=${MAX_SLOTS}, SUITES='${SUITES}', MULTS='${MULTS}') ==="
python3 - "$SEED" "$SUITES" "$MULTS" "$WARMS" "$GBS" "$RUN_ATBLC_RANK" "$RUN_TIGHT_125_BASELINES" "$RUN_LOOSE_CEILINGS" "$MAX_SLOTS" "$FORCE_BASELINES" "$FORCE_EBLC" "$FORCE_TIGHT_125" "$FORCE_LOOSE_CEILINGS" "$SCRIPT_DIR" <<'PYEOF'
import json
import os
import subprocess
import sys
import threading
import time

seed = int(sys.argv[1])
suites = sys.argv[2].split()
mults = sys.argv[3].split()
warms = sys.argv[4].split()
gbs = sys.argv[5].split()
run_atblc_rank = sys.argv[6] == "1"
run_tight_125 = sys.argv[7] == "1"
run_loose_ceilings = sys.argv[8] == "1"
max_slots = max(1, int(sys.argv[9]))
force_baselines = sys.argv[10] == "1"
force_eblc = sys.argv[11] == "1"
force_tight_125 = sys.argv[12] == "1"
force_loose_ceilings = sys.argv[13] == "1"
ram_dir = sys.argv[14]

log_dir = os.path.join(ram_dir, "results", f"seed{seed}", "_logs")
os.makedirs(log_dir, exist_ok=True)

GB_MAP = {
    "gb00": [],
    "gb02": [
        "--eblc-qos-thresh-low", "0.02",
        "--eblc-qos-thresh-recover", "0.05",
        "--eblc-qos-thresh-high-exit", "0.06",
        "--eblc-qos-thresh-high", "0.08",
    ],
    "gb04": [
        "--eblc-qos-thresh-low", "0.04",
        "--eblc-qos-thresh-recover", "0.07",
        "--eblc-qos-thresh-high-exit", "0.08",
        "--eblc-qos-thresh-high", "0.10",
    ],
}

slot_cond = threading.Condition()
used_slots = 0
io_lock = threading.Lock()


def acquire_slots(n):
    global used_slots
    need = min(n, max_slots)
    with slot_cond:
        while used_slots + need > max_slots:
            slot_cond.wait()
        used_slots += need
    return need


def release_slots(need):
    global used_slots
    with slot_cond:
        used_slots -= need
        slot_cond.notify_all()


def is_complete(folder):
    mpath = os.path.join(folder, "run_manifest.json")
    spath = os.path.join(folder, "summary_table.txt")
    if not (os.path.exists(mpath) and os.path.exists(spath)):
        return False
    try:
        with open(mpath, "r") as f:
            return json.load(f).get("status") == "complete"
    except Exception:
        return False


def run_cmd_job(tag, cmd, workers, log_path):
    held = acquire_slots(workers)
    t0 = time.time()
    try:
        with open(log_path, "w") as lf:
            proc = subprocess.run(cmd, cwd=ram_dir, stdout=lf, stderr=subprocess.STDOUT, text=True)
        elapsed = time.time() - t0
        with io_lock:
            print(f"[DONE] {tag} (rc={proc.returncode}, {elapsed:.1f}s) -> {os.path.relpath(log_path, ram_dir)}", flush=True)
        return proc.returncode
    finally:
        release_slots(held)


# Phase 1: Channel-scope baselines (Baseline, FR-FCFS, Batch, ST-BLC, AT-BLC)
base_tasks = []
for suite in suites:
    for mult in mults:
        bdir = os.path.join(ram_dir, "results", f"seed{seed}", suite, f"target{mult}")
        if not force_baselines and is_complete(bdir):
            print(f"[SKIP-BASE] seed{seed}/{suite}/target{mult} already complete", flush=True)
            continue
        w = min(max_slots, 6 if suite == "spec2026" else 5)
        cmd = [
            "python3", "evaluate_policies.py",
            "--suite", suite,
            "--target-multiplier", mult,
            "--random-seed", str(seed),
            "--reuse-existing",
            "--workers", str(w),
        ]
        if force_baselines:
            cmd.append("--force-overwrite")
        log_path = os.path.join(log_dir, f"base_{suite}_t{mult}.log")
        base_tasks.append((f"base/{suite}/t{mult}", cmd, w, log_path))

if base_tasks:
    print(f"--- Phase 1: Running {len(base_tasks)} baseline folder(s) ---", flush=True)
    base_rcs = {}

    def _run_b(item):
        tag, cmd, w, lp = item
        base_rcs[tag] = run_cmd_job(tag, cmd, w, lp)

    threads = [threading.Thread(target=_run_b, args=(it,)) for it in base_tasks]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    bad = [t for t, rc in base_rcs.items() if rc != 0]
    if bad:
        print(f"[ERROR] Baseline tasks failed: {bad}. Check logs in {log_dir}", flush=True)
        sys.exit(1)

# Phase 2: AT-BLC (rank) + E-BLC (AdaptLend + DecoupleN + BLP + QoS P<=256 + PREA) across warm_off/warm_on & gb00/02/04
eblc_tasks = []
for suite in suites:
    for mult in mults:
        bdir_rel = os.path.join("results", f"seed{seed}", suite, f"target{mult}")
        w = min(max_slots, 2 if suite == "spec2026" else 1)

        rank_dir = os.path.join(ram_dir, "results", f"seed{seed}", "eblc", suite, f"target{mult}", "rerun_atblc_scope_rank")
        if run_atblc_rank:
            if force_eblc or not is_complete(rank_dir):
                rcmd = [
                    "python3", "evaluate_policies.py",
                    "--suite", suite,
                    "--target-multiplier", mult,
                    "--random-seed", str(seed),
                    "--baseline-dir", bdir_rel,
                    "--rerun-keys", "atblc",
                    "--pim-scope", "rank",
                    "--reuse-existing",
                    "--workers", str(w),
                ]
                if force_eblc:
                    rcmd.append("--force-overwrite")
                eblc_tasks.append((f"atblc_rank/{suite}/t{mult}", rcmd, w, os.path.join(log_dir, f"atblc_rank_{suite}_t{mult}.log")))
            else:
                print(f"[SKIP] atblc_rank/{suite}/t{mult} already complete", flush=True)

        for warm in warms:
            warm_dir = "warm_on" if warm == "on" else "warm_off"
            warm_slug_tok = "_warm" if warm == "on" else ""
            for gb in gbs:
                slug = f"eblc_scope_eblc_rank_blp_qos_p256{warm_slug_tok}_{gb}_prea_adapt_dec"
                out_abs = os.path.join(ram_dir, "results", f"seed{seed}", "eblc", suite, f"target{mult}", warm_dir, slug)
                if not force_eblc and is_complete(out_abs):
                    print(f"[SKIP] {suite}/t{mult}/{warm_dir}/{gb} already complete", flush=True)
                    continue
                ecmd = [
                    "python3", "evaluate_policies.py",
                    "--suite", suite,
                    "--target-multiplier", mult,
                    "--random-seed", str(seed),
                    "--baseline-dir", bdir_rel,
                    "--include-eblc",
                    "--pim-scope", "eblc_rank",
                    "--eblc-blp", "on",
                    "--eblc-qos", "on",
                    "--eblc-qos-max-p-mult", "4",
                    "--eblc-qos-warm-start", warm,
                    *GB_MAP[gb],
                    "--eblc-prea-look", "on",
                    "--eblc-lending", "on",
                    "--eblc-adaptive-lending", "on",
                    "--eblc-decouple-base-n", "on",
                    "--reuse-existing",
                    "--workers", str(w),
                ]
                if force_eblc:
                    ecmd.append("--force-overwrite")
                eblc_tasks.append((f"{suite}/t{mult}/{warm_dir}/{gb}", ecmd, w, os.path.join(log_dir, f"eblc_{suite}_t{mult}_{warm_dir}_{gb}.log")))

if eblc_tasks or (run_tight_125 and "1.25" in mults) or run_loose_ceilings:
    # Phase 3: 1.25x tight higher-P ST-BLC (N=16, P=128/256) and AT-BLC (N=64, P=128/256) baselines
    if run_tight_125 and "1.25" in mults:
        tight_specs = [
            ("stblc_n16_p128", "stblc", "16", "128"),
            ("stblc_n16_p256", "stblc", "16", "256"),
            ("atblc_p128", "atblc", "64", "128"),
            ("atblc_p256", "atblc", "64", "256"),
        ]
        for suite in suites:
            bdir_rel = os.path.join("results", f"seed{seed}", suite, "target1.25")
            w = min(max_slots, 2 if suite == "spec2026" else 1)
            for tag_name, rkey, nlim, plim in tight_specs:
                out_rel = os.path.join("results", f"seed{seed}", "eblc", "tight_125x_baselines", suite, tag_name)
                out_abs = os.path.join(ram_dir, out_rel)
                if not force_tight_125 and is_complete(out_abs):
                    print(f"[SKIP] tight_125x/{suite}/{tag_name} already complete", flush=True)
                    continue
                tcmd = [
                    "python3", "evaluate_policies.py",
                    "--suite", suite,
                    "--target-multiplier", "1.25",
                    "--random-seed", str(seed),
                    "--baseline-dir", bdir_rel,
                    "--rerun-keys", rkey,
                    "--n-limit", nlim,
                    "--p-limit", plim,
                    "--pim-scope", "channel",
                    "--out-dir", out_rel,
                    "--reuse-existing",
                    "--workers", str(w),
                ]
                if force_tight_125:
                    tcmd.append("--force-overwrite")
                eblc_tasks.append((f"tight_125x/{suite}/{tag_name}", tcmd, w, os.path.join(log_dir, f"tight_125x_{suite}_{tag_name}.log")))

    # Optional Phase 4: Loose-target (2.15x/3.0x) AT-BLC P=128 / P=256 ceiling baselines
    if run_loose_ceilings:
        for suite in suites:
            w = min(max_slots, 2 if suite == "spec2026" else 1)
            for mult in mults:
                if mult not in ("2.15", "3.0"):
                    continue
                bdir_rel = os.path.join("results", f"seed{seed}", suite, f"target{mult}")
                for plim in ("128", "256"):
                    out_rel = os.path.join("results", f"seed{seed}", "eblc", suite, f"target{mult}", f"rerun_atblc_n64_p{plim}")
                    out_abs = os.path.join(ram_dir, out_rel)
                    if not force_loose_ceilings and is_complete(out_abs):
                        print(f"[SKIP] loose_ceiling/{suite}/t{mult}/p{plim} already complete", flush=True)
                        continue
                    ccmd = [
                        "python3", "evaluate_policies.py",
                        "--suite", suite,
                        "--target-multiplier", mult,
                        "--random-seed", str(seed),
                        "--baseline-dir", bdir_rel,
                        "--rerun-keys", "atblc",
                        "--n-limit", "64",
                        "--p-limit", plim,
                        "--pim-scope", "channel",
                        "--out-dir", out_rel,
                        "--reuse-existing",
                        "--workers", str(w),
                    ]
                    if force_loose_ceilings:
                        ccmd.append("--force-overwrite")
                    eblc_tasks.append((f"loose_ceiling/{suite}/t{mult}/p{plim}", ccmd, w, os.path.join(log_dir, f"loose_ceiling_{suite}_t{mult}_p{plim}.log")))

if eblc_tasks:
    print(f"--- Phase 2/3: Running {len(eblc_tasks)} AT-BLC / E-BLC / Higher-P baseline run(s) ---", flush=True)
    eblc_rcs = {}

    def _run_e(item):
        tag, cmd, w, lp = item
        eblc_rcs[tag] = run_cmd_job(tag, cmd, w, lp)

    threads = [threading.Thread(target=_run_e, args=(it,)) for it in eblc_tasks]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    bad = [t for t, rc in eblc_rcs.items() if rc != 0]
    if bad:
        print(f"[ERROR] Phase 2/3 tasks failed: {bad}. Check logs in {log_dir}", flush=True)
        sys.exit(1)

print(f"=== [4/4] Seed {seed} sweep complete! Results under results/seed{seed}/ ===", flush=True)
PYEOF
