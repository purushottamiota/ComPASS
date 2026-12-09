# ComPASS Experiment Harness (`experiment/`)

One-command runner for reproducing, sweeping, and logging Ramulator experiments across all benchmark traces in the repository.

## Available Traces (`42` Benchmark Traces + `2` Sample Traces)
- **SPEC CPU2006 (`16` traces):** `ramulator/cputraces/16core_traces/`
- **SPEC CPU2026 (`26` traces across `2` balanced 16-core mixes):** `ramulator/cputraces/spec2026_traces/` (falls back to `../spec2026_traces/` if present)
- **Sample traces:** `ramulator/cpu.trace`, `ramulator/dram.trace`

List all discovered traces and mixes:
```bash
python3 experiment/run_experiment.py --list-traces
```

## Common Commands
Run a single policy on SPEC CPU2006 and append to `experiment/results_log.csv`:
```bash
python3 experiment/run_experiment.py --policy AT_BLC --suite spec2006 --log
```

Run all 6 policies (`BASELINE`, `FR-FCFS`, `BATCH`, `ST_BLC`, `AT_BLC`, `E_BLC`) across **both** SPEC CPU2006 and SPEC CPU2026 (all 42 traces):
```bash
python3 experiment/run_experiment.py --policy ALL --suite all --log
```

Run a single trace alone (e.g., for Day 4 trace classification):
```bash
python3 experiment/run_experiment.py --policy BASELINE --trace-names 706.stockfish_r
```

Override `N`, `P`, or any config key:
```bash
python3 experiment/run_experiment.py --policy ST_BLC --suite spec2006 --N 16 --P 64 --n-min 16 --n-max 16
```

## Trace Classifier (`classify_traces.py`)
Profile traces alone (1 core, `pim = false`) to measure alone-run bandwidth, queue utilization, and MPKI, and classify into `Low` / `Medium` / `High` memory intensity:
```bash
python3 experiment/classify_traces.py --suite spec2006 --jobs 4
```
Outputs `experiment/trace_classification_<suite>.csv` and `experiment/trace_classification_<suite>.md` (with raw per-trace `.stats` under `experiment/runs/trace_classifier_<suite>/`).
