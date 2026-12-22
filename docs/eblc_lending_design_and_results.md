# `E-BLC` Row-Hit Lending: Design Decisions, Verification & Results Summary

This document records the architecture, design decisions, invariant verification, and experimental evaluation of **`E-BLC` (`eblc_lending`)** row-hit lending in [`ramulator/src/Controller.h`](../ramulator/src/Controller.h).

> **Which Results Folder to Use (Staleness Guide):**
> - **Current JESD209-5C + Decoupled `base_N` (`§3.6` — USE THESE):** [`ramulator/results/eblc/decoupled_and_tight_qos/`](../ramulator/results/eblc/decoupled_and_tight_qos/README.md) contains the current post-fix decoupled-`base_N` and fixed `eblc_adaptive_lending` (`last_epoch_delta > blc_lambda`) matrix (`1.50x/1.75x` at `2M`, `AT-BLC = 6.9854/8.0995` and `35.8480/38.1562`; `2.15x/3.0x` at `6M` for `12–29` PIM jobs, `AT-BLC = 11.0889/13.0139` and `40.1380/41.9293`).
> - **JESD209-5C `*_off` / Coupled Ablation (`§3.5`):** [`ramulator/results/eblc/jedec_blp_and_coupled_lending_ablation/`](../ramulator/results/eblc/jedec_blp_and_coupled_lending_ablation/README.md) is on JESD209-5C (`*_off` / BLP rows valid), but its coupled lending rows (`s32`/`s64`/`adapt`) are pre-decoupling & pre-fix (superseded by `decoupled_and_tight_qos/`).
> - **Archived Pre-JESD209-5C Sweeps (`§3.1–3.4` — LEGACY ONLY):** `ramulator/results/eblc/archive_pre_jedec_coupled_lending/` used pre-JESD209-5C timings (`nCL=58`, `AT-BLC = 10.2275`); removed from `main` and archived under Git tag `archive-pre-jedec-studies` (restore via `git checkout archive-pre-jedec-studies -- ramulator/results/eblc/archive_pre_jedec_coupled_lending`). **Do NOT mix §3.1–3.4 numbers into JESD209-5C tables.**

> **Isolation Scope:** In [`ramulator/src/Controller.h`](../ramulator/src/Controller.h), the `E-BLC` lending logic is gated behind `policy_type == PolicyType::E_BLC && eblc_lending`. The five baseline configurations (`Baseline`, `FR-FCFS`, `Batch`, `ST-BLC`, `AT-BLC`) and `E-BLC` with all flags `off` were not modified or re-run; all `E-BLC` evaluations reuse the existing baseline `.stats` and job logs read-only via `--baseline-dir` (`baseline_provenance.json` recorded against commit `6c076cc`).

---

## 1. Key Design Decisions & Mechanics

| Component | Design Choice | Rationale & Hardware Behavior |
|---|---|---|
| **Trigger Mechanism** | **Demand-driven mid-turn extension only** (removed blind `compute_turn_boundary_lend()` pre-lending) | Unconditional turn-boundary pre-grants added unused quota into `epoch_host_budget` when host queues drained early (e.g., `SPEC2026`), lowering `host_util` and shrinking subsequent host turns (`~87%` of pre-grants went unused). Demand-driven mid-turn lending only grants bursts when a ready open-row hit actually exists. |
| **Extension Granularity** | **`lend_step = 2` (`64 B` cache line)** | Because `host_line_bursts = 2` splits every `64 B` host line into two `32 B` bursts paired via `draining_host`, `+1`-burst grants drifted progressively out of sync (`consecutive_host` ran `+2` while `host_quota` moved `+1`). Incrementing by `+2` keeps burst accounting and 2-burst pairing in exact lockstep. |
| **Row-Hit Eligibility Predicate** | `has_same_mode_hit_in_q(hostq) \|\| (hostq->q.empty() && has_same_mode_hit_in_q(altq))` | Checking `is_ready(CAS)` via `has_ready_same_mode_hit` immediately after burst `N` issued its CAS returned `false` during the 7 busy ticks of `nCCD = 8`, suppressing ~98.5% of first lends and blocking every second extend (`+4..+32`). Checking queued same-mode row hits (plus `altq` fallback when `hostq` empties) captures queued hits waiting out `nCCD` without causing a mode switch. |
| **Two-Level Safety Caps** | `eblc_max_turn_lend = 16` + `eblc_max_epoch_lend = 32` | Bounds burst borrowing to at most `16` bursts per host turn (clamped by `N_max = 128`) and `32` bursts per `12,480`-tick `tREFI` epoch (`epoch_lent_bursts`), preventing multi-turn overshoot between once-per-epoch `last_epoch_delta` updates. Both caps are CLI/config-configurable. |
| **Orthogonal `host_util` Accounting** | Exclude `is_lent_burst` from `epoch_host_served`; match `cur_turn_base = min(consecutive_host, turn_base_N)` in `active_budget` and `min(N_max, N_limit)` at turn end | Keeps `AT-BLC`'s base `host_util > 0.50` adaptation independent of borrowed bursts. Clamping `host_util <= 1.0` alone would still allow lent bursts to push mixed busy/idle epochs across `0.50`; excluding lent bursts from numerator and turn-end budget keeps base utilization faithful (`util > 1` rows dropped from `6.0%–6.7%` to `0.00%–0.09%`, matching `AT-BLC`). |
| **Lent Consumed Counter & Telemetry** | `consecutive_host > turn_base_N` (up to `eblc_elastic_quota`) + clamped `min(N_max, N_limit + lent_now)` in `N_timeline` | Avoids misclassifying base bursts as lent if `N_limit` drops mid-turn. Across `20,330` sampled `tREFI` rows, `N_limit` changed while `lent_quota > 0` in only `26` rows (`0.128%`), so latching `turn_base_N` per turn adds negligible drift without modifying shared `AT-BLC` accounting. |
| **Zero-Re-Run Evaluation Harness** | `--baseline-dir <dir>` + `--reuse-existing` in [`evaluate_policies.py`](../ramulator/evaluate_policies.py) | Loads `exp_pim_only.stats` and baseline `.stats`/`_pim_jobs`/`_N_timeline` read-only from `<dir>`, runs only `E-BLC` (and optional parity checks) into a separate `--out-dir`, and writes full comparative CSVs, `summary_table.txt`, and `baseline_provenance.json`. |

---

## 2. Verification & Parity Suite

All checks below ran after the final edits on rebuilt `./ramulator`:

1. **Dual Bit-for-Bit Parity (`--eblc-parity-check`, all mixes):**
   - Verified **both** `E-BLC (all flags off) == AT-BLC` **and** `E-BLC (eblc_lending=on, eblc_max_epoch_lend=0) == AT-BLC` across `SPEC2006 2.15x` (Mix 0), `SPEC2006 3.0x` (Mix 0), and `SPEC2026 2.15x` (**both Mix 0 and Mix 1**).
   - Asserts exact match across **all 16 cores' `record_cycs` (`core_cycs`)**, row-for-row **`_N_timeline_ch*.csv` equality**, `cpu_cycles`, `dram_cycles`, `ACT`/`PRE`/`PREA`/`RD`/`WR` counts, `Steady`, `MaxJob`, and aggregate IPC (`100%` `[PARITY-PASS]`).
2. **Boundary & Invariant Checks:**
   - `eblc_max_turn_lend = 0` and `eblc_max_epoch_lend = 0` with `eblc_lending = on` both match `AT-BLC` across all `1,669` `.stats` entries.
   - `addr_overflow_requests == 0` and `eblc_blp_bypasses == 0` across all runs.
   - **Lent-Burst Utilization:** `eblc_lent_consumed_bursts == eblc_lent_granted_bursts` (`100.00%`) across all cross-regime and 1-D sweep runs, and `99.99%` (`13,818 / 13,820`) at `(32, 128)` (`0 <= consumed <= granted` in all cases, vs. `12.7%` on `SPEC2026` prior to these fixes).
   - **Timeline Bounds:** Across `20,330+` cross-regime rows and `16,000+` sweep/interaction rows, `base_N ∈ [16, 128]`, `lent_quota` is even and `<= max_turn_lend`, and `effective_N == min(128, base_N + lent_quota)` (`bad = 0` on bounds checks); rows with `host_util > 1.0` match `AT-BLC`'s `0.00%–0.09%` (`<= 1.0039`, attributable to paired second-half `b1` completion at turn end).

---

## 3. Experimental Results Summary (`2.40 GHz / 3:4`, Channel Scope)

### 3.1 Cross-Regime Comparison (`AT-BLC` vs. `E-BLC Lending Only`, `max_turn_lend=16`, `max_epoch_lend=32`)

| Regime | `AT-BLC` IPC (`Slowdown`) | `E-BLC` IPC (`Slowdown`) | `Worst-Core` (`AT -> EB`) | `Mean Base N` (`AT -> EB`) | `Mode PREAs` (`AT -> EB`) | `Stdy/Tgt` (`Wrst/Tgt`) | `QoS%` | Lent Bursts (`Cons/Grnt`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`SPEC2006 2.15x`** | `10.2275` (`38.85%`) | `10.2189` (`38.90%`) | `53.25% -> 52.37%` (**`-0.88 pp`**) | `49.20 -> 42.08` | `86,190 -> 88,683` | `0.9058x` (`0.9090x`) | `100.0%` | `6,960 / 6,960` (`100%`) |
| **`SPEC2006 3.0x`** | `11.6362` (`30.43%`) | `11.5947` (`30.68%`) | `42.10% -> 40.74%` (**`-1.36 pp`**) | `88.70 -> 80.19` | `53,342 -> 52,636` | `0.9018x` (`0.9074x`) | `100.0%` | `5,008 / 5,008` (`100%`) |
| **`SPEC2006 Medium`** | `5.3214` (`46.72%`) | `5.3497` (`46.44%`) | `49.95% -> 48.85%` (**`-1.10 pp`**) | `48.17 -> 43.51` | `80,733 -> 79,737` | `0.9034x` (`0.9101x`) | `100.0%` | `6,048 / 6,048` (`100%`) |
| **`SPEC2006 High`** | `2.6667` (`50.37%`) | **`2.7151`** (**`49.47%`**) | `52.72% -> 51.40%` (**`-1.32 pp`**) | `53.37 -> 43.83` | `121,581 -> 125,935` | `0.9055x` (`0.9089x`) | `100.0%` | `11,718 / 11,718` (`100%`) |
| **`SPEC2026 2.15x`** *(2-mix)* | `39.7954` (`12.54%`) | `39.7687` (`12.60%`) | `53.51% -> 53.52%` (`+0.01 pp`) | `68.22 -> 64.47` | `56,872 -> 57,076` | `0.8803x` (`0.9115x`) | `100.0%` | `7,296 / 7,296` (`100%`) |

- **Paired statistical tests across the 5 main regimes (vs. `AT-BLC`):**
  - *Cross-regime (`N = 5` paired `t`-test):* `Worst-Core Slowdown` changes by **`-0.93 pp`** mean (`t = -3.717`) — lending row-hit extensions eases tail latency on memory-bound cores. Aggregate `IPC %` / `Slowdown pp` is neutral (`+0.37%`, `t = +0.943` / `-0.16 pp`, `t = -0.809`), with **`Mean_Base_N` pulled down `-3.75` to `-9.54` bursts** (`49.20 -> 42.08` at `SPEC2006 2.15x`; `88.70 -> 80.19` at `SPEC2006 3.0x`) and `Mean_Host_Turn_Bursts` `-0.50` bursts (`t = -3.562`).
  - *Within-regime paired Wilcoxon signed-rank (`16` cores on `SPEC2006`, `26` unique benchmarks on `SPEC2026`):* Only **`SPEC2006 High`** shows a statistically significant mean slowdown reduction (**`-0.848 pp`**, `15/16` cores improved, `W_p = 6.10e-5`). The other four main regimes are statistically neutral on mean slowdown (`-0.326` to `+0.051 pp`, `W_p >= 0.093`): `SPEC2006 Medium` (`-0.326 pp`, `10/16`, `W_p = 0.0934`), `SPEC2006 3.0x` (`-0.103 pp`, `13/16`, `W_p = 0.1046`), `SPEC2006 2.15x` (`-0.113 pp`, `10/16`, `W_p = 0.3484`), and `SPEC2026 2.15x` (`+0.051 pp`, `12/26`, `W_p = 0.5965`).

### 3.2 Per-Epoch Cap Sensitivity (`--eblc-max-epoch-lend` $\in \{0, 16, 32, 64, 128\}$, `max_turn_lend = 16`)

#### SPEC CPU2026 (`2.15x`, 2-Mix Avg)
| `max_epoch_lend` | Host IPC | Slowdown | Worst-Core | `Mean Base N` | `Mode PREAs` | `Stdy/Tgt` (`QoS%`) | Lent Bursts (`Cons/Grnt`) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0` *(Parity)* | `39.7954` | `12.54%` | `53.51%` | `68.22` | `56,872` | `0.8800x` (`100%`) | `0 / 0` |
| `16` | `39.7519` | `12.64%` | `53.54%` | `67.93` | `56,904` | `0.8795x` (`100%`) | `5,357 / 5,357` |
| `32` *(Default)* | `39.7687` | `12.60%` | `53.52%` | `64.47` | `57,076` | `0.8803x` (`100%`) | `7,296 / 7,296` |
| `64` | `39.7678` | `12.60%` | `53.43%` | `65.25` | `57,171` | `0.8794x` (`100%`) | `9,059 / 9,059` |
| `128` | `39.7762` | `12.58%` | `53.48%` | `64.54` | `57,318` | `0.8816x` (`100%`) | `10,549 / 10,549` |

#### SPEC CPU2006 (`3.0x`)
| `max_epoch_lend` | Host IPC | Slowdown | Worst-Core | `Mean Base N` | `Mode PREAs` | `Stdy/Tgt` (`QoS%`) | Lent Bursts (`Cons/Grnt`) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0` *(Parity)* | `11.6362` | `30.43%` | `42.10%` | `88.70` | `53,342` | `0.9105x` (`100%`) | `0 / 0` |
| `16` | `11.6182` | `30.54%` | `41.02%` | `82.18` | `52,717` | `0.9059x` (`100%`) | `3,920 / 3,920` |
| `32` *(Default)* | `11.5947` | `30.68%` | `40.74%` | `80.19` | `52,636` | `0.9018x` (`100%`) | `5,008 / 5,008` |
| `64` | `11.5730` | `30.81%` | `40.92%` | `80.57` | `52,718` | `0.8983x` (`100%`) | `5,652 / 5,652` |
| `128` | `11.5859` | `30.73%` | **`40.50%`** | `80.73` | **`52,163`** | `0.9037x` (`100%`) | `5,744 / 5,744` |

### 3.3 Per-Turn Cap Sensitivity (`--eblc-max-turn-lend` $\in \{0, 4, 8, 16, 32\}$ on `SPEC2006 2.15x`, `max_epoch_lend = 32`)

| `max_turn_lend` | Host IPC | Slowdown | Worst-Core | `Mode PREAs` | `Stdy/Tgt` (`Wrst/Tgt`, `QoS%`) | Lent Bursts (`Cons/Grnt`) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0` *(Parity)* | `10.2275` | `38.85%` | `53.25%` | `86,190` | `0.9058x` (`0.9180x`, `100%`) | `0 / 0` |
| `4` | `10.0288` | `40.04%` | `52.68%` | `87,293` | `0.9059x` (`0.9115x`, `100%`) | `5,026 / 5,026` |
| `8` | `10.1332` | `39.42%` | **`52.35%`** | `89,329` | `0.9055x` (`0.9090x`, `100%`) | `6,808 / 6,808` |
| `16` *(Default)* | `10.2189` | `38.90%` | `52.37%` | `88,683` | `0.9058x` (`0.9090x`, `100%`) | `6,960 / 6,960` |
| `32` | `10.1705` | `39.19%` | `52.44%` | `87,633` | `0.9051x` (`0.9089x`, `100%`) | `8,954 / 8,954` |

### 3.4 Sparse 2-D Interaction Check (`max_turn_lend` $\times$ `max_epoch_lend` on `SPEC2006 2.15x`)

Reference `AT-BLC`: `10.2275` IPC, `38.85%` slowdown, `53.25%` worst-core slowdown, `86,190` Mode PREAs, `100.0%` QoS.

| `(max_turn_lend, max_epoch_lend)` | Host IPC | Slowdown | Worst-Core | `Mean Base N` | `Mode PREAs` | `Stdy/Tgt` (`Wrst/Tgt`, `QoS%`) | Lent Bursts (`Cons/Grnt`) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `(8, 32)` | `10.1332` | `39.42%` | `52.35%` | `42.51` | `89,329` | `0.9055x` (`0.9090x`, `100%`) | `6,808 / 6,808` |
| `(8, 64)` | `10.1148` | `39.53%` | `52.82%` | `42.48` | `88,332` | `0.9045x` (`0.9079x`, `100%`) | `7,136 / 7,136` |
| `(8, 128)` | `10.1148` | `39.53%` | `52.82%` | `42.48` | `88,332` | `0.9045x` (`0.9079x`, `100%`) | `7,136 / 7,136` |
| `(16, 32)` *(Default)* | `10.2189` | `38.90%` | `52.37%` | `42.08` | `88,683` | `0.9058x` (`0.9090x`, `100%`) | `6,960 / 6,960` |
| `(16, 64)` | **`10.2567`** | **`38.68%`** | **`52.17%`** | `41.62` | `88,903` | `0.9003x` (`0.9071x`, `100%`) | `10,026 / 10,026` |
| `(32, 32)` | `10.1705` | `39.19%` | `52.44%` | `42.62` | `87,633` | `0.9051x` (`0.9089x`, `100%`) | `8,954 / 8,954` |
| `(32, 64)` | `10.2141` | `38.93%` | `52.49%` | `42.13` | `89,509` | `0.9025x` (`0.9090x`, `100%`) | `13,034 / 13,034` |
| `(32, 128)` | `10.0466` | `39.94%` | `53.08%` | `41.15` | `89,728` | `0.9056x` (`0.9088x`, `100%`) | `13,818 / 13,820` |

*(Aggressive-cap IPC regressions vs. `AT-BLC` `10.2275` IPC: `max_turn_lend = 4` regresses `-1.94%` (`10.0288` IPC); `(8, 64)` and `(8, 128)` both regress `-1.10%` (`10.1148` IPC, exact `(8, 64) == (8, 128)` equivalence because epochs hit the per-turn bound of `8` before reaching `64`); and `(32, 128)` regresses `-1.77%` (`10.0466` IPC).)*

### 3.5 Cross-Mode Static (`0`, `32`, `64`) vs. Adaptive (`{0, 32, 64}`) Lending Summary (JESD209-5C)

To evaluate whether dynamically adapting the epoch lend cap across `{0, 32, 64}` (`--eblc-adaptive-lending on`) outperforms static caps across all `E-BLC` feature combinations (`base_ch`, `blp`, `qos`, `blp_qos`, and `full`), all `200` configurations (`5` modes × `4` lending settings × `5` multipliers `{1.25x, 1.50x, 1.75x, 2.15x, 3.0x}` × `2` suites `SPEC2006` and `SPEC2026`) were evaluated on the JESD209-5C build ([`jedec_blp_and_coupled_lending_ablation/ablation_summary.csv`](../ramulator/results/eblc/jedec_blp_and_coupled_lending_ablation/ablation_summary.csv), `0` address overflows, `Cons <= Grnt` across all `200` runs; *note: its coupled `adapt` + `qos` rows predate the decoupling & `blc_lambda` fixes in §3.6*):

- **Overall Scorecard (`(QoS >= 99%, Host_IPC)` across all `50` mode × regime cells):** Lending `off` (`0`) strictly wins **`14/50`** cells (`+ 16` exact 4-way ties at `1.25x` and `1.50x` where tight slack gates lending off), `adaptive {0, 32, 64}` strictly wins **`9/50`**, `static 32` strictly wins **`6/50`**, and `static 64` strictly wins **`5/50`**.
- **Where Adaptive (`{0, 32, 64}`) Outperforms Static (`0`, `32`, `64`):**
  - `blp` at `SPEC2006 3.0x` (`11.6882` IPC / `27.51%` SD / `100%` QoS vs. `11.5607–11.6432` static), `SPEC2026 2.15x` (`40.6923` IPC / `10.22%` SD / `100%` QoS vs. `40.5932–40.6768`), and `SPEC2026 3.0x` (`40.8467` IPC / `9.87%` SD / `100%` QoS vs. `40.7583–40.8411`).
  - `full` at `SPEC2026 2.15x` (`40.6812` IPC / `10.26%` SD / `100%` QoS vs. `40.5095–40.5718`) and `SPEC2026 1.50x` (`37.6979` IPC / `17.02%` SD / `100%` QoS vs. `37.6567–37.6571`).
  - Tight `1.50x` regimes in `qos` / `blp_qos`: `SPEC2006 1.50x` (`qos`: `7.0149` vs. `6.9162`; `blp_qos`: `7.0769`, **`100.00%` QoS** vs. `7.0515`, `94.12%`) and `SPEC2026 1.50x` (`blp_qos`: **`38.0045` IPC / `16.33%` SD / `100.00%` QoS** vs. `37.5243` / `17.44%`), plus `SPEC2026 3.0x` `blp_qos` (`40.8518` vs. `40.7500–40.8402`).
- **Why Lending `off` Often Leads Under `eblc_qos`:** When `eblc_qos` is enabled with positive headroom (`1.75x`, `2.15x`, `3.0x` on `SPEC2006`; `1.75x` / `qos` on `SPEC2026`), `base_N` already adapts smoothly to the QoS margin. Extra borrowed bursts (`14K–21K` under `adapt`) push predicted slack down on the next `tREFI` boundary, lowering `base_N` and raising `Mode PREAs` (`full` with lending `off` leads `SPEC2006` across `1.50x`, `1.75x`, `2.15x`, and `3.0x`).

### 3.6 Decoupled `base_N` & Adaptive Lending Fix Validation (JESD209-5C)

To prevent lent host turns from depressing `base_N` and to fix `eblc_adaptive_lending && eblc_qos` missing the `last_epoch_delta > blc_lambda` gate, `Controller.h` adds `--eblc-decouple-base-n` (tracking cumulative `job_lent_ticks` and per-epoch `epoch_lent_ticks` to exclude lent-turn cycles from pullback slack/delta denominators while still requiring real headroom to raise `N_limit`) and adds `last_epoch_delta > blc_lambda` to adaptive QoS lending. All **40** regime pairs (`{SPEC2006, SPEC2026}` × `{1.50x, 1.75x, 2.15x, 3.0x}` × `{base_ch_s32, base_ch_adapt, blp_s32/s64, full_s32, full_adapt}`) plus channel/rank parity gates are archived in [`ramulator/results/eblc/decoupled_and_tight_qos/`](../ramulator/results/eblc/decoupled_and_tight_qos/README.md) (`1.50x`/`1.75x` at `2M` instructions, and `2.15x`/`3.0x` updated to `6M` instructions in `e1842c8` so every loose-target configuration executes `12–29` PIM jobs against regenerated `6M` baselines):

- **Parity & Invariants:** Dual `channel` and `rank` parity checks pass (`0` diffs across all `16` cores and `4` channel timelines), `Addr_Overflow_Reqs = 0`, `MaxUtil <= 1.0000` on all `BLP`/`Full` runs, and all `40` decoupled runs maintain `100.0%` QoS on every QoS/loose-target point (`1.50x` `blp_s32` intentionally disables `eblc_qos`).
- **`6M` `2.15x` & `3.0x` Gains Over `AT-BLC` (`12–29` PIM jobs):** Adding `last_epoch_delta > blc_lambda` + decoupling cuts `SPEC2006 2.15x` `full_adapt` lending to `1,556` bursts (`12.4355` IPC / `31.21%` SD / `45.77%` WstCore SD vs. `6M` `AT-BLC` `11.0889` IPC / `38.66%` SD / `55.80%` WstCore SD at `100.0%` QoS across `20` jobs), and `SPEC2006 3.0x` `full_adapt` to `2,431` bursts (`13.8522` IPC / `23.37%` SD / `35.67%` WstCore SD vs. `6M` `AT-BLC` `13.0139` IPC / `28.01%` SD / `45.00%` WstCore SD across `12` jobs). On `SPEC2026`, `2.15x` `full_s32` / `full_adapt` reach `41.1829` / `41.1681` IPC (`100.0%` QoS, `26` jobs vs. `AT-BLC` `40.1380` IPC, `29` jobs) while `3.0x` `full_adapt` / `full_s32` reach `42.7463` / `42.7451` IPC (`100.0%` QoS, `15` jobs vs. `AT-BLC` `41.9293` IPC, `16` jobs).
- **`2M` `1.50x`–`1.75x` Iso-JEDEC Standing:** Decoupled `full_adapt` / `full_s32` achieves **`100.0%` QoS** and matches or outperforms `2M` `Full (lend=off)` on `SPEC2006 1.50x` (`7.1596` IPC), `SPEC2006 1.75x` (`9.0163` vs `9.0127` IPC), `SPEC2026 1.50x` (`37.6569` vs `37.6567` IPC), and `SPEC2026 1.75x` (`40.0225` vs `39.8763` IPC).
- **Updated BLP+Lending Study ([`ramulator/results/eblc/eblc_blp/`](../ramulator/results/eblc/eblc_blp/blp_verification_report.md)):** All `20` `*_blp_lend32` and `*_blp_lend64` configurations (`SPEC2006` and `SPEC2026`, `1.25x–3.00x`: `1.25x–1.75x` at `2M` instructions, `2.15x` & `3.0x` updated to `6M` instructions with `12–29` PIM jobs) run with `--eblc-decouple-base-n on` (eliminating all prior coupled-lending runs from `eblc_blp/`):
  - At **`6M` `SPEC2006 2.15x`**, decoupled `BLP+L32` improves over `BLP_only` (`12.0655 -> 12.1801` IPC, `-0.713 pp` paired `Delta_SD`, `Wilcoxon p = 0.0335`) and `BLP+L64` improves to `12.1320` IPC (`100.0%` QoS).
  - At **`6M` `SPEC2006 3.0x`**, decoupled `BLP+L64` improves over `BLP_only` (`13.7042 -> 13.8157` IPC, `-0.834 pp` paired `Delta_SD`, `+1.25%` paired IPC, `Wilcoxon p = 0.00418`, pooled `Holm p = 0.03345`) and `BLP+L32` improves to `13.7620` IPC (`-0.733 pp` paired `Delta_SD`, `Wilcoxon p = 0.00629`, pooled `Holm p = 0.0440`).
  - At **`6M` `SPEC2026 2.15x` & `3.0x`**, decoupled `BLP+L32`/`BLP+L64` preserve `100.0%` QoS across all `26` benchmarks (`41.0781` / `41.0901` IPC at `2.15x` vs. `41.0715` `BLP_only`; `42.7312` / `42.7222` IPC at `3.0x` vs. `42.7865` `BLP_only`).

---

## 4. Key Takeaways & Next Extensions

1. **Measured lending behavior & parity:** Removing blind pre-lending, aligning extensions to 2-burst `64 B` lines, gating on queued row hits (`has_same_mode_hit_in_q`), isolating `epoch_host_served`, and bounding per-epoch grants (`eblc_max_epoch_lend = 32`) achieved **`99.99%–100.00%`** lent-burst consumption across all tested runs, exact dual parity against `AT-BLC` (`flags off` and `cap = 0`), `100.0%` QoS across every regime, and `-0.88` to `-1.60 pp` lower worst-core slowdown across the `SPEC2006` mixes (`t = -3.72` across all 5 regimes).
2. **Closed-loop cancellation limits aggregate throughput gains:** Whenever `E-BLC` borrows bursts during positive-slack turns (`delta > blc_lambda`), `AT-BLC`'s fixed `0.90T` `tREFI` control loop lowers `base_N` proportionally (`49.20 -> 42.08` on `SPEC2006 2.15x`, `88.70 -> 80.19` on `SPEC2006 3.0x`), keeping average host bandwidth roughly constant (`±0.1%–0.4%` outside `SPEC2006 High` `+1.81%`) across both 1-D sweeps and the 2-D interaction points (`38.68%–39.94%` slowdown).
3. **Follow-on `E-BLC` mechanisms implemented & next lever:**
   - **Slack-aware QoS control (`eblc_qos` — implemented & verified):** Replaces `AT-BLC`'s fixed `0.90T` progress rule with a hardware-simple EMA (`alpha = 0.25`) + cumulative service-rate slack predictor, `[0.03, 0.06)` hold deadband, row-aligned `P = 128` escalation, and opportunistic host lending/BLP gates; see [`docs/eblc_qos_control_design_and_results.md`](./eblc_qos_control_design_and_results.md) (`100.0%` QoS on `1.50x`, `+9.12%` IPC on `SPEC2006 2.15x` and `+15.42%` IPC on `High` with `Full`).
   - **Bank-group / cross-rank parallelism (`eblc_blp` — implemented & verified):** Overlaps non-conflicting host/PIM accesses on idle ranks during rank-scoped execution (`ramulator/results/eblc/eblc_blp/blp_verification_report.md`).
   - **Adaptive `P` / `PREA` lookahead (`eblc_prea_look` — implemented & evaluated):** Defers PIM takeover on bounded-age queued host row hits (`eblc_prea_look`) to cut mode-switch `PREA`s; see [`docs/eblc_prea_lookahead_design_and_results.md`](./eblc_prea_lookahead_design_and_results.md).
