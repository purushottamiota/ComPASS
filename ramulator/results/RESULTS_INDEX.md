# Ramulator Experiment Results Index (Nested by Seed `{0, 1, 2}`)

Every seed lives in its own top-level folder (`seed0/`, `seed1/`, `seed2/`), and every runnable directory keeps an identical internal layout (`_cfgs/`, `_stats/`, `_csvs/`, `_plots/`, `summary_table.txt`, `run_manifest.json`) guarded against overwrites and cross-seed mixing.

---

## 1. Seed `0` (`ramulator/results/seed0/`)
Complete machine-readable catalog: [seed0_inventory.csv](seed0/seed0_inventory.csv).

| Subtree | Status | Scope & Purpose |
|---|---|---|
| `seed0/spec2006/target{1.25,1.5,1.75}/` | **Current (`2M`)** | Frozen Seed `0` tight baselines (`random_seed=0`, JESD209-5C) |
| `seed0/spec2006/target{2.15,3.0}/` | **Current (`6M`)** | Frozen Seed `0` loose baselines (`>= 10` PIM jobs) + refreshed `6M` `_plots/` |
| `seed0/spec2006/intensity_{high,medium,low}/`, `sensitivity_3.2ghz/`, `sharedq_100pct/` | **Current** | Seed `0` intensity (`8M` `low`), `3.2 GHz`, and `100%`-cap baselines |
| `seed0/spec2026/target{1.25,1.5,1.75}/` | **Current (`2M`)** | Frozen Seed `0` tight baselines (`2` balanced mixes) |
| `seed0/spec2026/target{2.15,3.0}/` | **Current (`6M`)** | Frozen Seed `0` loose baselines (`>= 10` PIM jobs) + refreshed `6M` `target2.15` `_plots/` |
| `seed0/eblc/decoupled_and_tight_qos/` | **Current (Use)** | JESD209-5C decoupled `base_N` matrix (`1.50x–3.00x`, `6M` loose), parity gates, & `1.25x` `P<=256` QoS sweeps |
| `seed0/eblc/unified_gb04_qos/` | **Current (Use)** | Unified `warm_start + gb04 + P<=256` (`6M` `AT-BLC(rank)`, `gb04_off`, `gb04_adp`) + exact Wilcoxon tests |
| `seed0/eblc/tight_125x_baselines/` | **Current (Use)** | `1.25x` `ST-BLC N16/P{128,256}` & `AT-BLC P={128,256}` quota baselines |
| `seed0/eblc/intensity_and_clock_sensitivity/` | **Current (Partial)** | Headline `E-BLC` on `intensity_*` & `sensitivity_3.2ghz` (pending `AT-BLC rank` controls) |
| `seed0/eblc/eblc_blp/` | **Current (Use)** | Rank-scoped BLP + `protect_actq_banks` ablations and parity gates |
| `seed0/eblc/canonical_709928_5b85ec80/` | **Current (`P<=128`)** | Full component ablation summary (`102` JESD209-5C rows across `1.25x–3.00x`) |
| `seed0/eblc/jedec_blp_and_coupled_lending_ablation/` | **Mixed Motivation/Archive** | `*_off` rows valid on JESD209-5C; coupled `s32/s64/adapt` rows document closed-loop cancellation (§3.4/§4.5) |

*(Untracked pre-JESD209-5C `700,102`-tick leftovers were removed from disk; preserved under Git tag `archive-pre-jedec-studies`.)*

---

## 2. Seeds `1` & `2` (Created Automatically on Run)
When running `evaluate_policies.py` with `--random-seed 1` or `--random-seed 2` (and omitting `--out-dir`):
- **5-Policy Baselines:** `ramulator/results/seed<N>/<suite>/target<mult>/` (matching `seed0/` cleanly)
- **E-BLC / `--baseline-dir` / Variant Runs:** `ramulator/results/seed<N>/eblc/<suite>/<regime_tag>/warm_{off,on}/<variant_slug>/` (with `eblc_qos=on`; non-QoS / `AT-BLC (rank)` controls route to `.../<regime_tag>/<variant_slug>/`)
