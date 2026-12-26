# Organized `unified_gb04_qos` Full Run Archives (`6M` Loose Multipliers)

This directory archives the organized, self-contained simulation outputs (including full `.stats`, `_cfgs/*.cfg`, `baseline_provenance.json`, `*_N_timeline*.csv`, `*_pim_jobs*.csv`, `per_core_time_to_limit.csv` / `per_benchmark_ipc.csv`, `per_channel_breakdown.csv`, `compass_evaluation_metrics.csv`, and `summary_table.txt`) for the headline **`gb04`** (`guardband = 0.04`, `warm_start = on`, `P_limit <= 256`, `PREA-Lookahead = on`, `BLP = on`) configurations and their rank-scoped `AT-BLC(rank)` anchor at **`6M` (`expected_limit_insts = 6,000,000`, `10+` PIM jobs)** for `2.15×` and `3.0×`:

```text
runs/
├── spec2006/
│   ├── 2.15/
│   │   ├── atblc_rank/   # Rank-scoped AT-BLC anchor (23 PIM jobs; exp_atblc.stats)
│   │   ├── gb04_off/     # E-BLC Full(off) gb04 (20 PIM jobs; exp_eblc.stats)
│   │   └── gb04_adp/     # E-BLC Full(adp) gb04 + decoupled adaptive lending (20 PIM jobs; exp_eblc.stats)
│   └── 3.0/
│       ├── atblc_rank/   # Rank-scoped AT-BLC anchor (14 PIM jobs; exp_atblc.stats)
│       ├── gb04_off/     # E-BLC Full(off) gb04 (12 PIM jobs; exp_eblc.stats)
│       └── gb04_adp/     # E-BLC Full(adp) gb04 + decoupled adaptive lending (12 PIM jobs; exp_eblc.stats)
└── spec2026/
    ├── 2.15/
    │   ├── atblc_rank/   # Rank-scoped AT-BLC anchor (29 PIM jobs across mix0+mix1; exp_atblc*.stats)
    │   ├── gb04_off/     # E-BLC Full(off) gb04 (26 PIM jobs across mix0+mix1; exp_eblc*.stats)
    │   └── gb04_adp/     # E-BLC Full(adp) gb04 + decoupled adaptive lending (26 PIM jobs across mix0+mix1; exp_eblc*.stats)
    └── 3.0/
        ├── atblc_rank/   # Rank-scoped AT-BLC anchor (16 PIM jobs across mix0+mix1; exp_atblc*.stats)
        ├── gb04_off/     # E-BLC Full(off) gb04 (15 PIM jobs across mix0+mix1; exp_eblc*.stats)
        └── gb04_adp/     # E-BLC Full(adp) gb04 + decoupled adaptive lending (15 PIM jobs across mix0+mix1; exp_eblc*.stats)
```

> **Note:** Tighter multipliers (`1.25×`, `1.50×`, `1.75×`) remain at `2M` instructions where they already execute `11–46` PIM jobs. Static-lending variants `gb04_s32` and `gb04_s64` at `2.15×`/`3.0×` were not re-run at `6M` and remain clearly labeled as `(2M)` in [`../unified_gb04_summary.csv`](../unified_gb04_summary.csv) and [`../baseline_comparison_table.csv`](../baseline_comparison_table.csv).
