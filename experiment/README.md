# ComPASS Experiment Harness (`experiment/`)

One-command runner for reproducing, sweeping, and logging Ramulator experiments across all benchmark traces in the repository.

## Available Traces (`42` Benchmark Traces + `2` Sample Traces)
- **SPEC CPU2006 (`16` traces):** `ramulator/cputraces/16core_traces/`
- **SPEC CPU2026 (`26` traces across `2` balanced 16-core mixes):** `ramulator/cputraces/spec2026_traces/` (falls back to `../spec2026_traces/` if present)
- **Sample traces:** `ramulator/cpu.trace`, `ramulator/dram.trace`

List all discovered traces and defined host mixes:
```bash
python3 experiment/run_experiment.py --list-traces
python3 experiment/run_experiment.py --list-mixes
```

## Common Commands
Run a single policy on SPEC CPU2006 and append to `experiment/results_log.csv`:
```bash
python3 experiment/run_experiment.py --policy AT_BLC --suite spec2006 --log
```

Run a defined 16-core intensity mix (`LOW-1..3`, `MED-1..3`, `HI-1..3`, or `ALL`):
```bash
python3 experiment/run_experiment.py --mix LOW-1 --policy AT_BLC --log
python3 experiment/run_experiment.py --mix ALL --policy BASELINE
```

Run all 6 policies (`BASELINE`, `FR-FCFS`, `BATCH`, `ST_BLC`, `AT_BLC`, `E_BLC`) across **both** SPEC CPU2006 and SPEC CPU2026 (all 42 traces):
```bash
python3 experiment/run_experiment.py --policy ALL --suite all --log
```

Run a single trace alone (e.g., for standalone trace classification):
```bash
python3 experiment/run_experiment.py --policy BASELINE --trace-names 706.stockfish_r
```

Override `N`, `P`, or any config key:
```bash
python3 experiment/run_experiment.py --policy ST_BLC --suite spec2006 --N 16 --P 64 --n-min 16 --n-max 16
```

## Trace Inventory & Classifier (`inventory_spec2026.py`, `classify_traces.py`)
Generate the SPEC CPU2026 static trace inventory (`spec2026_trace_inventory.csv` / `.md`):
```bash
python3 experiment/inventory_spec2026.py
```

Profile traces alone (1 core, `pim = false`) to measure alone-run bandwidth, queue utilization, and MPKI, and classify into `Low` / `Medium` / `High` memory intensity:
```bash
python3 experiment/classify_traces.py --suite spec2006 --jobs 4
python3 experiment/classify_traces.py --suite spec2026 --jobs 4
```
Outputs `experiment/trace_classification_<suite>.csv` and `experiment/trace_classification_<suite>.md` (with raw per-trace `.stats` under `experiment/runs/trace_classifier_<suite>/`).

## Host Workload Mixes (`experiment/mixes/`)
Defines 9 16-core host mixes across intensity tiers (`LOW-1..3`, `MED-1..3`, `HI-1..3`), documented with host-only baseline profiles in [`mixes/README.md`](mixes/README.md) and [`mixes/workload_matrix_mixes.csv`](mixes/workload_matrix_mixes.csv).
