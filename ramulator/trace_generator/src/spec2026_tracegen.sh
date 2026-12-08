#!/bin/bash
# Automated SPEC CPU2026 -> Ramulator L3-Filtered Trace Generator (Pin 3.30)
# Usage: bash spec2026_tracegen.sh [max_lines] [skip_insts] [parallel_jobs]
set -euo pipefail

MAX_LINES="${1:-300000}"
SKIP_INSTS="${2:-5000000}"
JOBS="${3:-6}"

SPEC_DIR="${SPEC_DIR:-$HOME/spec_cpu2026}"
PIN_ROOT="${PIN_ROOT:-$HOME/pin-3.30-98830-g1d7b601b3-gcc-linux}"
TG_DIR="${TG_DIR:-$HOME/trace_generator/src}"
PINTOOL="$TG_DIR/obj-intel64/gettrace.so"
CACHE_CFG="$TG_DIR/Cache_L3.cfg"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT_DIR="${OUT_DIR:-$(cd "$SCRIPT_DIR/../.." && pwd)/cputraces/spec2026_traces}"

mkdir -p "$OUT_DIR"

if [ ! -x "$PIN_ROOT/pin" ]; then
  echo "Error: Pin binary not found at $PIN_ROOT/pin" >&2
  exit 1
fi
if [ ! -f "$PINTOOL" ]; then
  echo "Error: Pintool not found at $PINTOOL. Build gettrace.so first." >&2
  exit 1
fi

export PIN_ROOT SPEC_DIR PINTOOL CACHE_CFG OUT_DIR MAX_LINES SKIP_INSTS JOBS

python3 - <<'PY'
import os, glob, shlex, subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed

spec_dir = os.environ["SPEC_DIR"]
pin_bin = os.path.join(os.environ["PIN_ROOT"], "pin")
pintool = os.environ["PINTOOL"]
cache_cfg = os.environ["CACHE_CFG"]
out_dir = os.environ["OUT_DIR"]
max_lines = os.environ["MAX_LINES"]
skip_insts = os.environ["SKIP_INSTS"]
jobs = int(os.environ.get("JOBS", "6"))

run_dirs = sorted(glob.glob(os.path.join(spec_dir, "benchspec", "CPU", "*", "run", "run_base_test_mytest.*")))
tasks = []
for rdir in run_dirs:
    bench = rdir.split(os.sep)[-3]
    out_trace = os.path.join(out_dir, f"{bench}.trace")
    if os.path.exists(out_trace) and os.path.getsize(out_trace) > 100 * 1024:
        print(f"[SKIP] {bench}: {out_trace} already exists")
        continue
    spec_cmd_file = os.path.join(rdir, "speccmds.cmd")
    if not os.path.exists(spec_cmd_file):
        continue
    cmd_line = None
    with open(spec_cmd_file) as f:
        for line in f:
            s = line.strip()
            if s and not s.startswith("#") and not s.startswith("-E ") and not s.startswith("-C ") and not s.startswith("-r") and not s.startswith("-N "):
                cmd_line = s
    if not cmd_line:
        continue
    tasks.append((bench, rdir, cmd_line, out_trace))

print(f"Found {len(tasks)} SPEC CPU2026 benchmarks to trace (max_lines={max_lines}, skip_insts={skip_insts}, jobs={jobs})")

def run_bench(item):
    bench, rdir, cmd_line, out_trace = item
    # Strip specinvoke prefix flags (-o/-e/-i before executable) and trailing shell redirects
    tokens = shlex.split(cmd_line)
    clean_tokens = []
    stdin_file = None
    seen_exe = False
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t in (">", ">>", "2>", "2>>", "<"):
            if t == "<" and i + 1 < len(tokens):
                stdin_file = tokens[i + 1]
            i += 2
            continue
        if t.startswith(">") or t.startswith("2>"):
            i += 1
            continue
        if not seen_exe:
            if t in ("-o", "-e"):
                i += 2
                continue
            if t == "-i" and i + 1 < len(tokens):
                stdin_file = tokens[i + 1]
                i += 2
                continue
            if t.startswith("../") or t.startswith("./") or os.path.exists(os.path.join(rdir, t)):
                seen_exe = True
        clean_tokens.append(t)
        i += 1

    tmp_trace = f"/tmp/{bench}.trace"
    pin_cmd = [
        pin_bin, "-t", pintool,
        "-ifetch", "0", "-paddr", "0",
        "-skip_insts", str(skip_insts),
        "-max_lines", str(max_lines),
        "-c", cache_cfg,
        "-t", tmp_trace,
        "--"
    ] + clean_tokens

    stdin_fh = open(os.path.join(rdir, stdin_file), "rb") if stdin_file else subprocess.DEVNULL
    try:
        res = subprocess.run(pin_cmd, cwd=rdir, stdin=stdin_fh, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    finally:
        if stdin_fh is not subprocess.DEVNULL:
            stdin_fh.close()

    if not os.path.exists(tmp_trace):
        return (bench, False, 0, res.stdout.decode(errors="replace")[-400:])

    with open(tmp_trace, "rb") as f:
        lines = f.read().splitlines()
    # Keep only valid 2- or 3-column integer lines
    valid = []
    for ln in lines:
        parts = ln.split()
        if len(parts) in (2, 3):
            valid.append(ln)
    with open(out_trace, "wb") as f:
        if valid:
            f.write(b"\n".join(valid) + b"\n")
    os.remove(tmp_trace)
    return (bench, res.returncode == 0 and len(valid) > 1000, len(valid), "")

with ThreadPoolExecutor(max_workers=jobs) as ex:
    futs = [ex.submit(run_bench, t) for t in tasks]
    for fut in as_completed(futs):
        bench, ok, nlines, err = fut.result()
        status = "OK" if ok else "FAIL"
        print(f"[{status}] {bench}: {nlines:,} lines" + (f" | {err}" if err else ""))
PY
