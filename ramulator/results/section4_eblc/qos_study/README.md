# Section 4.2 E-BLC QoS/Slack-Aware Control (`eblc_qos`) — Step-by-Step Study Index

- **Report**: [`qos_verification_report.md`](qos_verification_report.md)

## Folders by Step

1. [`step1_hardware_slack_predictor_and_parity/`](step1_hardware_slack_predictor_and_parity/)
   - Hardware-simple EMA + cumulative PIM service-rate slack predictor (`sched_ref`-anchored) with no scheduling changes yet, verified bit-for-bit against frozen `AT-BLC`.
   - Summary CSV: [`step1_slack_predictor_and_parity_summary.csv`](step1_hardware_slack_predictor_and_parity/step1_slack_predictor_and_parity_summary.csv)
   - Plots: [`step1_slack_predictor_and_parity_diagnostics.png`](step1_hardware_slack_predictor_and_parity/step1_slack_predictor_and_parity_diagnostics.png) / `.pdf`

2. [`step2_slack_driven_quota_and_opp_host_gate/`](step2_slack_driven_quota_and_opp_host_gate/)
   - Dynamic host quota adaptation (`N_limit`), `qos_at_risk` hysteresis, PIM turn boost escalation, and blocking opportunistic host lending/BLP when slack tightens.
   - Summary CSV: [`step2_slack_driven_quota_and_gate_summary.csv`](step2_slack_driven_quota_and_opp_host_gate/step2_slack_driven_quota_and_gate_summary.csv)
   - Plots: [`step2_slack_driven_quota_and_gate_dynamics.png`](step2_slack_driven_quota_and_opp_host_gate/step2_slack_driven_quota_and_gate_dynamics.png) / `.pdf`

3. [`step3_edge_hardening_and_row_aligned_pim_turns/`](step3_edge_hardening_and_row_aligned_pim_turns/)
   - Inter-job pause resets, `target_time_T > 0` guards, row-aligned `turn_P_limit` latching (fixing mid-turn 64-col PIM row slicing), and cross-regime `SPEC2006` validation (`2.15x`, `3.0x`, `low`, `med`, `high`, `clk 1:1`, `1.50x`, `1.25x`, `pim_only`).
   - Summary CSV: [`step3_edge_hardening_and_cross_regime_summary.csv`](step3_edge_hardening_and_row_aligned_pim_turns/step3_edge_hardening_and_cross_regime_summary.csv)
   - Plots: [`step3_edge_hardening_and_row_aligned_pim_plots.png`](step3_edge_hardening_and_row_aligned_pim_turns/step3_edge_hardening_and_row_aligned_pim_plots.png) / `.pdf`

4. [`step4_threshold_calibration_and_blp_lending_ablation/`](step4_threshold_calibration_and_blp_lending_ablation/)
   - `QoS + Lending` gate refinement (`last_epoch_delta > blc_lambda`), threshold & EMA `alpha` sensitivity sweeps, Pareto selection of **Profile B (`0.06 / 0.04 / 0.00`)**, and full component synergy ablation (`QoS`, `BLP+QoS`, `BLP+Lend32+QoS`).
   - Summary CSVs:
     - [`step4_blp_lending_qos_ablation_summary.csv`](step4_threshold_calibration_and_blp_lending_ablation/step4_blp_lending_qos_ablation_summary.csv)
     - [`step4_threshold_and_ema_calibration_sweep.csv`](step4_threshold_calibration_and_blp_lending_ablation/step4_threshold_and_ema_calibration_sweep.csv)
     - [`step4_profile_b_cross_regime_summary.csv`](step4_threshold_calibration_and_blp_lending_ablation/step4_profile_b_cross_regime_summary.csv)
     - [`step4_frozen_profile_b_verification.csv`](step4_threshold_calibration_and_blp_lending_ablation/step4_frozen_profile_b_verification.csv)
   - Plots: [`step4_threshold_calibration_and_blp_lending_ablation.png`](step4_threshold_calibration_and_blp_lending_ablation/step4_threshold_calibration_and_blp_lending_ablation.png) / `.pdf`

5. [`step5_final_review_fixes_and_cross_regime_verification/`](step5_final_review_fixes_and_cross_regime_verification/)
   - Post-review fixes (`prev_job_p_boosted` carry-over hint, `[0.03, 0.06)` tier-0 deadband, rollover `turn_P_limit` reset, `host_util` clamping, split `eblc_qos_blocked_lends` & `eblc_qos_blocked_blp_cycles` telemetry, monotonic threshold guard) with full `SPEC2006` + `PARITY-PASS` + `BLP-COMPAT-PASS` verification.
   - Summary CSV: [`step5_final_review_fixes_cross_regime_summary.csv`](step5_final_review_fixes_and_cross_regime_verification/step5_final_review_fixes_cross_regime_summary.csv)
   - Plots: [`step5_final_review_fixes_cross_regime_plots.png`](step5_final_review_fixes_and_cross_regime_verification/step5_final_review_fixes_cross_regime_plots.png) / `.pdf`

6. [`step6_p_boost_hysteresis_and_statistical_verification/`](step6_p_boost_hysteresis_and_statistical_verification/)
   - Final fixes (`qos_p_boost_active` hysteresis latch eliminating `64<->128` chattering on `1.25x`, `max(0, consecutive_host - turn_lent_consumed)` `epoch_host_budget` clamp reducing `max_host_util` to `1.0000`, `Useless_ACTs` export in `evaluate_policies.py`, and [`verify_qos_results.py`](../../../verify_qos_results.py) DRAM + Wilcoxon/bootstrap statistical audit).
   - Report: [`qos_statistical_and_dram_report.md`](step6_p_boost_hysteresis_and_statistical_verification/qos_statistical_and_dram_report.md)
   - Hypothesis Tests CSV: [`qos_hypothesis_tests.csv`](step6_p_boost_hysteresis_and_statistical_verification/qos_hypothesis_tests.csv)
