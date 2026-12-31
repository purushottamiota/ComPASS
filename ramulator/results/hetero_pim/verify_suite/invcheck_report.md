# Invariant-Check Binary (`ramulator_invcheck`) Verification Report

Built from `pim-hetero-v1` (`607e6d4e`) on disposable worktree/branch `invcheck` with `g++ 13.3.0 -O3 -std=c++11 -g -Wall -DEBLC_CHECK_INVARIANTS` (no `-DNDEBUG`, so all `assert()` checks are live).

- **Total Stress Runs:** `6` runs × `4` channels = `24` channel instances (`0` assertion failures)
- **Total DRAM Commands Checked in `issue_cmd()`:** `24,544,056` (`450,791` BLP/PREA-lookahead bypasses)
- **Mechanisms Exercised:** `8,005` Mode-`PREA` vetoes, `14,546` `t_RAS`/lookahead overlaps, `15,731` `qos_at_risk` epochs
- **Global Violation Counts:** `prea_by_bypass = 0`, `actq_pre_violations = 0`, `vetoes_under_risk = 0`, `drains_under_risk = 0`, `deferrals_under_risk = 0`, `blp_bypasses_under_risk = 0`, `useless_activates = 0`, `max_veto_bursts_per_turn = 2 (<= 2)`

| Run | Time (s) | Commands Checked | BLP Bypasses Checked | Mode-`PREA` Vetoes | `t_RAS` Overlaps | `qos_at_risk` Ep | `max_veto_bursts` | Violations (All 6 Checks) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `T1_mixed_kernels` | 22.8 | 895,590 | 104,218 | 336 | 422 | 12 | 2 | **0** |
| `T5_overdue` | 270.9 | 16,333,751 | 55,386 | 208 | 528 | 13,103 | 2 | **0** |
| `T6a_splice` | 41.4 | 1,670,571 | 50,038 | 326 | 782 | 672 | 2 | **0** |
| `T7_warm_off` | 43.6 | 1,988,515 | 133,908 | 1,063 | 1,366 | 368 | 2 | **0** |
| `S06_125x` | 49.3 | 2,690,601 | 19,686 | 110 | 209 | 1,562 | 2 | **0** |
| `S26_150x` | 18.5 | 965,028 | 87,555 | 5,962 | 11,239 | 14 | 2 | **0** |
