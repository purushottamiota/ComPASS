# Frozen 3-Seed Track B (`hetero-host`) Bundle

This folder contains the finalized, checksum-locked Day 3 CSV bundle, publication vector figures, and LaTeX tables for Track B (`EBLC_TrackB_Teammate_Plan-v2`).

## Standardized CSV Bundle (Verified in `FROZEN_MANIFEST.json`)
- `standalone_trace_profile.csv` (`42` rows): 1-core standalone baselines (`26` SPEC2026 + `16` SPEC2006).
- `trackB_per_core_metrics.csv` (`1,584` rows): per-core metrics across `99` co-execution runs (`11` conditions × `3` policies × `3` seeds × `16` cores).
- `trackB_run_summary.csv` (`99` rows): run-level throughput, `WS_H`/`WS_L`, `WstCore`, Jain's $J$, QoS%, `Mode_PREA`, `Useless_ACTs`, CAS conservation, and 8-rank active dwell.
- `trackB_energy_edp.csv` (`99` rows): Micron Y4BM (`7500 Mb/s WT`, `t_BL = 2.1333 ns`, `k_PREA = 4`, 8-rank `active_cycles`) energy and `EDP_host` metrics.
- `trackB_energy_edp_3seed.csv` (`11` rows): 3-seed condition summary with sensitivity bounds (`tRFCab=280ns`, `k_PREA=1/16`, `const3N`, `sym_all_prea`, `asym +16x Row_PREA`).

## Reproducibility Commands (from `ComPASS/`)
```bash
python3 ramulator/scripts/trackB_verify_invariants_b31.py
python3 ramulator/scripts/trackB_energy_edp_b31.py
python3 ramulator/scripts/trackB_freeze_bundle_b32.py
python3 ramulator/scripts/trackB_verify_handoff_b32.py
python3 ramulator/scripts/fig_host_hetero.py --csv-dir ramulator/results/hetero_host/frozen_3seed --tag 3seed
python3 ramulator/scripts/fig_dyn_pim.py --seed 0 --tag 3seed
python3 ramulator/scripts/fig_size_cross.py --trackb-dir ramulator/results/hetero_host/frozen_3seed --seeds 0 1 2 --tag 3seed
python3 ramulator/scripts/fig_energy_edp_b33.py
python3 ramulator/scripts/trackB_emit_latex_b34.py
python3 ramulator/scripts/trackB_cross_audit_b34.py
```
