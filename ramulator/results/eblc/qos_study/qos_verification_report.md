# `E-BLC` QoS/Slack-Aware Control (`eblc_qos`) Verification Report

## 1. Frozen Control Architecture & Calibrated Parameters
- **Slack predictor**: Hardware-simple exponential moving average (`alpha = 0.25`, shift-add `>> 2`) blended `50/50` with job-cumulative service rate, using deadline-anchored elapsed time (`clk - pim_job_sched_start_clk`).
- **Thresholds & hysteresis deadband**:
  - `qos_thresh_high = 0.06` (`tier 1`: grow `N_limit` when `host_util > 0.50 && sr_trend >= -0.004`)
  - `qos_thresh_high_exit = 0.04` -> `tier 0` **hold deadband** `[0.03, 0.06)` (only decrements when `log_slack_ratio < qos_thresh_recover || sr_trend < -0.015`)
  - `qos_thresh_low = 0.00`, `qos_thresh_recover = 0.03` (`qos_at_risk` hysteresis)
- **Row-aligned PIM escalation with hysteresis (`qos_p_boost_active`)**: `tREFI` logic latches `qos_p_boost_active = true` once `qos_at_risk && qos_epoch_cnt >= (prev_job_p_boosted ? 2 : 3) && N_limit <= N_min && log_slack_ratio < -0.02`, holding `turn_P_limit = 128` until slack recovers to `+0.03` (`!qos_at_risk`), eliminating `64 <-> 128` chattering around `-0.06`.
- **Opportunistic Host Gates & Telemetry**: `eblc_qos_blocked_lends` (turn-end lending blocks) and `eblc_qos_blocked_blp_cycles` (PIM-turn BLP bypass block cycles) tracked separately; `epoch_host_budget` preserves `max(base_budget_q, max(0, (int)consecutive_host - turn_lent_consumed))` under mid-turn `qos_at_risk` clamping (`max host_util = 1.0000`).

## 2. Backward-Compatibility & Accounting Gates (`SPEC2006 2.15x`)
- **`[PARITY-PASS]` (`all_flags_off`)**: Exact bit-for-bit match vs `AT-BLC` (`IPC = 10.2275`, `dram_cyc = 13,437,209`, 16 cores `record_cycs` + 4 channel timelines exact).
- **`[PARITY-PASS]` (`lending=on, max_epoch_lend=0`)**: Exact bit-for-bit match vs `AT-BLC`.
- **`[BLP-COMPAT-PASS]` (`rank, blp=on, qos=off`)**: Exact bit-for-bit match vs `AT-BLC`/`E-BLC` baseline in `results/eblc/eblc_blp/spec2006_2.15_blp_only` (`IPC = 10.9340`, `DRAM_cyc = 12,579,167`, all 4 channel timelines exact).
- **Host utilization clamping**: Max observed `host_util = 1.0000` across all Step 6 runs (`0` rows `> 1.0` after switching turn-end transition accounting to `max(0, consecutive_host - turn_lent_consumed)`).
- **Useless ACT & DRAM gates (`verify_qos_results.py`)**: All feasible `SPEC2006` regimes pass `GATE_BASELINE`, `GATE_SAFETY`, `GATE_DRAM`, `GATE_UTIL_LEND`, and `GATE_QOS` (`Useless_ACTs` ratio `0.846..1.075` vs. `AT-BLC (ch)`, `0` on `BLP`/`Full`), using `scipy.stats.wilcoxon(..., zero_method='wilcox', alternative='two-sided', method='exact')` consistently across all `Q1`–`Q4` rows (`Q3 spec2006_2.15` exact `W_p = 3.05176e-05`).
- **Step 6 Provenance Parity (`ef74348` vs. `a8ea09c`)**: Although the `15` `SPEC2006` Step 6 folders log commit `ef74348` and the `12` `SPEC2026` folders log `a8ea09c`, `SPEC2006` ran immediately prior to `git commit a8ea09c` on the same `Controller.h` working tree (`qos_p_boost_active` hysteresis + `max(0, consecutive_host - turn_lent_consumed)` clamp, verified by `Max host_util = 1.0000` and `spec2006_1.25` `80.00%` QoS), so there is **no `Controller.h` scheduling difference** between them.
- **Monotonic override clamp guard**: Enforced `low < recover <= high_exit <= high` in [`Controller.h`](../../../../ramulator/src/Controller.h) and verified under inverted overrides (`inverted_guard_215`: `IPC = 11.1583`, `Wrst/T = 0.9836x`, `100.00%` QoS).

## 3. Final Cross-Regime Results (`SPEC2006`)

| Regime | Variant | Host IPC | Worst/T | Steady/T | QoS % | Blocked Lends / BLP Cyc | Boosted Turns |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `2.15x` | `AT-BLC (ch)` | `10.2275` | `0.9180x` | `0.9058x` | `100.00%` | `0 / 0` | `0` |
| `2.15x` | `E-BLC (QoS)` | `10.3268` | `0.9686x` | `0.9627x` | `100.00%` | `0 / 0` | `0` |
| `2.15x` | `E-BLC (BLP+QoS)` | `11.1722` | `0.9656x` | `0.9637x` | `100.00%` | `0 / 71022` | `0` |
| `2.15x` | `E-BLC (Full)` | `11.1601` | `0.9673x` | `0.9609x` | `100.00%` | `15262 / 64950` | `0` |
| `3.0x` | `E-BLC (QoS)` | `11.6686` | `0.9690x` | `0.9654x` | `100.00%` | `0 / 0` | `0` |
| `3.0x` | `E-BLC (Full)` | `12.3156` | `0.9674x` | `0.9637x` | `100.00%` | `8071 / 28857` | `0` |
| `high` | `E-BLC (QoS)` | `2.7144` | `0.9708x` | `0.9615x` | `100.00%` | `0 / 0` | `0` |
| `high` | `E-BLC (Full)` | `3.0780` | `0.9680x` | `0.9579x` | `100.00%` | `23467 / 58850` | `0` |
| `1.50x` | `E-BLC (QoS)` | `7.5465` | `0.9631x` | `0.9594x` | `100.00%` | `0 / 0` | `114` |
| `1.50x` | `E-BLC (BLP+QoS)` | `8.0083` | `0.9976x` | `0.9937x` | `100.00%` | `0 / 8635918` | `158` |
| `1.50x` | `E-BLC (Full)` | `8.0083` | `0.9976x` | `0.9937x` | `100.00%` | `24648 / 8635918` | `158` |
| `1.25x` | `E-BLC (QoS)` | `5.4373` | `1.0153x` | `1.0002x` | `52.00%` | `0 / 0` | `45381` |
| `1.25x` | `E-BLC (Full)` | `5.5108` | `1.0174x` | `0.9955x` | `80.00%` *(ch `95.0%`)* | `14807 / 43853655` | `47807` |
| `med` | `E-BLC (Full)` | `5.7431` | `0.9699x` | `0.9644x` | `100.00%` | `10785 / 46853` | `0` |
| `Low (8M)` | `E-BLC (Full)` | `37.1030` | `0.9653x` | `0.9157x` | `100.00%` | `1492 / 72641` | `0` |
| `clk 1:1` | `E-BLC (Full)` | `8.8802` | `0.9728x` | `0.9635x` | `100.00%` | `14927 / 94022` | `0` |

## 4. Final Cross-Regime Results (`SPEC CPU2026`, 26 Traces / 2 Mixes)

| Regime | Variant | Host IPC (`Slowdown`) | Worst/T | Steady/T | QoS % | Blocked Lends / BLP Cyc | Boosted Turns |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `2.15x` | `AT-BLC (ch)` | `39.7954` (`12.54%`) | `0.9206x` | `0.8800x` | `100.00%` | `0 / 0` | `0` |
| `2.15x` | `E-BLC (QoS)` | `39.6937` (`12.77%`) | `0.9715x` | `0.9329x` | `100.00%` | `0 / 0` | `0` |
| `2.15x` | `E-BLC (BLP+QoS)` | **`40.9249`** (**`10.03%`**) | `0.9696x` | `0.9147x` | `100.00%` | `0 / 36574` | `0` |
| `2.15x` | `E-BLC (Full)` | `40.8575` (`10.20%`) | `0.9688x` | `0.9143x` | `100.00%` | `10064 / 20846` | `0` |
| `1.75x` | `AT-BLC (ch)` | `38.2478` (`16.09%`) | `0.9158x` | `0.8972x` | `100.00%` | `0 / 0` | `0` |
| `1.75x` | `E-BLC (QoS)` | `38.7779` (`14.87%`) | `0.9724x` | `0.9458x` | `100.00%` | `0 / 0` | `0` |
| `1.75x` | `E-BLC (BLP+QoS)` | `40.1256` (`11.89%`) | `0.9725x` | `0.9660x` | `100.00%` | `0 / 41870` | `0` |
| `1.75x` | `E-BLC (Full)` | **`40.1259`** (**`11.89%`**) | `0.9741x` | `0.9640x` | `100.00%` | `15808 / 68038` | `0` |
| `1.50x` | `AT-BLC (ch)` | `35.9567` (`21.26%`) | `0.9782x` | `0.9484x` | `100.00%` | `0 / 0` | `0` |
| `1.50x` | `E-BLC (QoS)` | `36.7322` (`19.46%`) | `0.9784x` | `0.9592x` | `100.00%` | `0 / 0` | `90` |
| `1.50x` | `E-BLC (BLP+QoS)` | `37.9945` (`16.64%`) | `0.9874x` | `0.9736x` | `100.00%` | `0 / 256398` | `66` |
| `1.50x` | `E-BLC (Full)` | **`38.0068`** (**`16.62%`**) | `0.9897x` | `0.9743x` | `100.00%` | `33428 / 215303` | `56` |
| `1.25x` | `AT-BLC (ch)` | `35.1640` (`22.99%`) | `1.1753x` | `1.1351x` | `0.00%` | `0 / 0` | `0` |
| `1.25x` | `E-BLC (QoS)` | `32.3997` (`29.15%`) | `1.0192x` | `0.9960x` | **`54.55%`** | `0 / 0` | `28006` |
| `1.25x` | `E-BLC (Full)` | `32.1681` (`29.67%`) | `1.0181x` | `0.9952x` | **`54.55%`** | `28384 / 20432168` | `25890` |

> **Result & Provenance Footnotes:**
> - **`Q4_JobQoS` (`SPEC2026 2.15x`) early host-drain tail:** `mix1 ch0 j3` completed in `984,070` ticks (`0.6538x` of target) after host cores drained early near mix end (`host_util` dropped, letting PIM run nearly solo near `PIM-Only` `0.465x`), widening `Q4`'s bootstrap CI (`[-0.0712T, +0.0875T]`).
> - **`spec2026_1.25_qos` channel-job count (`ChJobs = 135`):** `Ch_Jobs_Meeting_QoS_Pct = 82.96%` covers `mix0 = [21, 21, 20, 21]` (`83` channel jobs, Channel 2 lagged by 1 job at exit) plus `mix1 = [13, 13, 13, 13]` (`52` channel jobs).
> - **Tighter-target embedded `AT-BLC` rows:** The `compass_evaluation_metrics.csv` files inside tighter-target Step 6 folders (`spec2006_{1.25,1.50}_*`, `spec2026_{1.25,1.50,1.75}_*`) embed reused `target2.15` `AT-BLC` rows (`10.2275` / `39.7954` IPC). Always source regime-matched `AT-BLC` baselines from `prea_lookahead_study/runs/spec2006_{1.25,1.50}_prea_look/` (`1.25x`: `5.8414` IPC, `0/29` met; `1.50x`: `7.5177` IPC, `15/15` met) and `ramulator/results/spec2026/target{1.75,1.5,1.25}/`.

## 5. Profile B Guard-Band Sensitivity Sweep (`guard_band_sweep/`, Zero C++ Changes)
Shifting Profile B (`low=m, recover=0.03+m, high_exit=0.04+m, high=0.06+m`) across `m ∈ {0.00, 0.01, 0.02, 0.03}` on `SPEC CPU2006` (`E-BLC Full`) exposes a clean guard-band vs. throughput Pareto trade-off while holding frozen defaults (`m = 0.00`) unchanged:
- **`SPEC2006 2.15x`:** `Wrst/T` improves from `0.9673x -> 0.9380x` (`100.00%` QoS) with minimal IPC shift (`11.1601 -> 11.0082`, `-1.36%`).
- **`SPEC2006 1.50x`:** `Wrst/T` pulls safely away from the `1.000x` boundary (`0.9976x -> 0.9729x`, `100.00%` QoS) by trading `Host_IPC` (`8.0083 -> 7.4093`, `-7.48%`) via tighter `qos_at_risk` BLP gating (`8.64M -> 28.12M` blocked BLP cycles) and `P = 128` boosts (`158 -> 326` turns).
- CSV & Plot: [`guard_band_pareto_summary.csv`](guard_band_sweep/guard_band_pareto_summary.csv), [`guard_band_pareto.png`](guard_band_sweep/guard_band_pareto.png) / `.pdf`.

## 6. Artifact & Documentation Links
- **Design & Full Report**: [`docs/eblc_qos_control_design_and_results.md`](../../../../docs/eblc_qos_control_design_and_results.md)
- **Step-by-Step Index**: [`README.md`](README.md)
  - Step 1: [`step1_hardware_slack_predictor_and_parity/`](step1_hardware_slack_predictor_and_parity/)
  - Step 2: [`step2_slack_driven_quota_and_opp_host_gate/`](step2_slack_driven_quota_and_opp_host_gate/)
  - Step 3: [`step3_edge_hardening_and_row_aligned_pim_turns/`](step3_edge_hardening_and_row_aligned_pim_turns/)
  - Step 4: [`step4_threshold_calibration_and_blp_lending_ablation/`](step4_threshold_calibration_and_blp_lending_ablation/)
  - Step 5: [`step5_final_review_fixes_and_cross_regime_verification/`](step5_final_review_fixes_and_cross_regime_verification/)
  - Step 6: [`step6_p_boost_hysteresis_and_statistical_verification/`](step6_p_boost_hysteresis_and_statistical_verification/) ([`qos_statistical_and_dram_report.md`](step6_p_boost_hysteresis_and_statistical_verification/qos_statistical_and_dram_report.md), [`qos_hypothesis_tests.csv`](step6_p_boost_hysteresis_and_statistical_verification/qos_hypothesis_tests.csv))
