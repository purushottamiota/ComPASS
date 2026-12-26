# Preserved Paper Findings (Local Only — Untracked / Not Pushed to GitHub)

**Timing Model:** `LPDDR5_8Gb_x16 @ LPDDR5_6400` (JESD209-5C WCK timings, `tCK_sim = 0.3125 ns`, `2.40 GHz` CPU / `3.20 GHz` WCK, `3:4` clock ratio, `PIM-Only = 709,928` ticks).  
**Data Location:** `ramulator/results/eblc/jedec_blp_and_coupled_lending_ablation/` (`ablation_summary.csv` and `s06_1.5/`, `s06_2.15/`, `s06_3.0/`, `s26_2.15/`).

---

## 1. Why `blp_off` Breaks `1.50x` QoS (`0.00%`) and Why `eblc_qos` (+ `0.01` Guard Band) Rescues It (`94.12% -> 100.00%`)

On `SPEC CPU2006 1.50x` (`Target = 1,064,892` ticks), channel-wide `AT-BLC` (`base_ch_off`) is pinned at `N_min = 16` (`MeanH_T = 15.74`, `Wrst/Tgt = 0.9935x`, `100.00%` QoS) with just `0.65%` deadline headroom.

| Config (`SPEC2006 1.50x`) | Scope / Flags | Host IPC | Slowdown | `QoS%` (`Ch QoS%`) | `Wrst/Tgt` (`Stdy/Tgt`) | `Mode PREAs` (`RowPRA` / `RefPRA`) | `BLP_Bypasses` (`BlkBLP Cyc`) | `AtRisk` (`Boost`) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`AT-BLC` (`base_ch_off`)** | `channel` (`blp=off, qos=off`) | `6.9854` | `56.68%` | **`100.00%`** (`100.00%`) | `0.9935x` (`0.9849x`) | `197,966` (`618` / `9,020`) | `0` (`0`) | `0` (`0`) |
| **`blp_off`** | `eblc_rank` (`blp=on, qos=off`) | `7.8358` | `51.40%` | **`0.00%`** (`0.00%`) | **`1.0326x`** (`1.0274x`) | `115,898` (`3,228` / `11,952`) | **`410,408`** (`0`) | `0` (`0`) |
| **`qos_off`** | `channel` (`blp=off, qos=on`) | `6.9162` | `57.10%` | **`100.00%`** (`100.00%`) | `0.9901x` (`0.9835x`) | `197,507` (`820` / `8,948`) | `0` (`0`) | `1,189` (`268`) |
| **`qos_adapt`** | `channel` (`qos=on, adapt_lend=on`) | `7.0149` | `56.49%` | **`100.00%`** (`100.00%`) | **`0.9881x`** (`0.9819x`) | `197,290` (`905` / `8,963`) | `0` (`0`) | `833` (`283`) |
| **`blp_qos_off`** *(Profile B, `m=0.00`)* | `eblc_rank` (`blp=on, qos=on`) | `7.0515` | `56.27%` | `94.12%` (`98.53%`) | `1.0010x` (`0.9912x`) | `115,149` (`8,994` / `13,259`) | `65,393` (`27,392,885`) | `4,585` (`747`) |
| **`blp_qos_adapt`** *(`m=0.00`)* | `eblc_rank` (`blp+qos+adapt_lend`) | `7.0769` | `56.11%` | **`100.00%`** (`100.00%`) | `0.9970x` (`0.9898x`) | `114,295` (`9,396` / `13,252`) | `68,618` (`26,815,134`) | `4,471` (`776`) |
| **`blp_qos_off_gb01`** *(Guard band `m=0.01`)* | `eblc_rank` (`low=0.01,rec=0.04,he=0.05,hi=0.07`) | **`7.0865`** | **`56.05%`** | **`100.00%`** (`100.00%`) | `0.9968x` (`0.9871x`) | `114,657` (`9,201` / `13,257`) | **`34,821`** (`30,265,898`) | `5,149` (`771`) |
| **`full_off`** *(`Config F`, pre-fix `prea_look=on`)* | `eblc_rank` (`blp+qos+prea_look`) | `7.8168` | `51.52%` | **`0.00%`** (`7.81%`) | `1.0166x` (`1.0132x`) | `114,083` (`5,761` / `12,339`) | **`402,872`** (`36,289`) | `4,284` (`2,595`) |

1. **Shared `CA`/`DQ` bus contention under `blp_off`:** Although `pim_scope = rank` isolates row buffers across Rank 0 and Rank 1 (`Mode PREAs` `-41.5%`: `197,966 -> 115,898`), both ranks share one channel `CA` bus and `DQ` bus (`nBL = 8`, `nRTRS = 2`). Unthrottled `blp_off` emits `410,408` Host BLP bypasses during PIM turns, slowing PIM jobs by `~3.9%` (`0.9935x -> 1.0326x`, `0.00%` QoS) because `N_limit` is already floored at `16` and `P` is fixed at `64`.
2. **Co-design payoff (`blp_qos_off` and `blp_qos_off_gb01`):** `eblc_qos` gates off `27.39M` Host BLP bypass cycles (`BLP_Bypasses` `-84%`: `410,408 -> 65,393`) and adds `747` PIM-boosted turns (`P = 128`), pulling `Wrst/Tgt` from `1.0326x` (`0.00%`) to `1.0010x` (`94.12%`, single edge miss `mix0:sched[8]`). Adding a `0.01` slack guard band (`blp_qos_off_gb01`: `low=0.01, recover=0.04, high_exit=0.05, high=0.07`) increases gated cycles to `30.27M` (`34,821` BLP bypasses), clearing that edge miss to **`100.00%` QoS** (`0.9968x` worst) with higher Host IPC (`7.0865` vs `6.9854` `AT-BLC`) and `42.1%` fewer `Mode PREAs`.
3. **Config F (`full_off`) risk-overlap caveat (pre-fix baseline):** Allowing `PRE`/`ACT` and `clk + interrank_cas_gap <= pim_cas_floor` `RD` bypasses during `qos_at_risk` drops `BlkBLP` to `36,289` and raises `BLP_Bypasses` to `402,872`, breaking `1.50x` (`0.00%` QoS, `1.0166x`).

---

## 2. Repro Commands (Local JESD209-5C Binary)

```bash
# Guard-band m=0.01 run that cleared 1.50x BLP+QoS to 100.00%:
cd ramulator
python3 evaluate_policies.py --suite spec2006 --target-multiplier 1.5 \
  --baseline-dir results/spec2006/target1.5 \
  --out-dir results/eblc/jedec_blp_and_coupled_lending_ablation/s06_1.5/blp_qos_off_gb01 \
  --include-eblc --pim-scope eblc_rank --eblc-blp on --eblc-qos on \
  --eblc-lending off --eblc-prea-look off \
  --eblc-qos-thresh-low 0.01 --eblc-qos-thresh-recover 0.04 \
  --eblc-qos-thresh-high-exit 0.05 --eblc-qos-thresh-high 0.07
```

---

## 3. Adaptive Lending (`{0, 32, 64}`) Key Takeaway Across 80 Runs (`ablation_summary.csv`)

- **Scorecard (`(QoS >= 99%, Host_IPC)` across 20 mode × regime cells, pre-fix):** `off` (`9/20`), `adaptive {0,32,64}` (`5/20`), `static 32` (`3/20`), `static 64` (`3/20`).
- **Why `off` dominates on `SPEC2006 2.15x/3.0x` when `eblc_qos = on`:** `eblc_qos` already raises `base_N` to use available slack; aggressive lending (`14.4K–16.3K` bursts under `adapt`) cuts slack on the following epoch, dropping `base_N` (`40.99 -> 38.52` in `full 2.15x`, `80.62 -> 75.93` in `full 3.0x`) and hurting IPC (`full_off`: `10.7290` at `2.15x` and `11.8360` at `3.0x`). Adaptive `{0,32,64}` helps selectively on `blp` (`SPEC2006 3.0x`: `11.6882`; `SPEC2026 2.15x`: `40.6923`), `full` (`SPEC2026 2.15x`: `40.6789`), and `1.50x` (`qos`/`blp_qos`).

---

## 4. Appended Fix & Reasoning: Strict `qos_at_risk` Override Over `eblc_prea_look` (`commit 2c65a85`)

- **Modification (`ramulator/src/Controller.h`, `tb_pim_turn`):** Added `&& !(enable_qos && qos_at_risk)` to the `nRAS` pre-`PREA` Host `RD` drain and removed the `if (enable_prea_look)` overlap carve-out inside `if (enable_qos && qos_at_risk)`, strictly blocking Host BLP bypasses (`eblc_qos_blocked_blp_cycles++`, `dbg_qos_blp_gated = true`) during `qos_at_risk`.
- **Reasoning:** Eliminates priority inversion where `eblc_prea_look` emitted `PRE`/`ACT` and `RD` bypasses on the shared `CA`/`DQ` bus during `qos_at_risk` (`BlkBLP` `36,289 -> 26,628,043`, `BLP_Bypasses` `402,872 -> 71,510`), restoring `full` on `1.50x` from `0.00%` (`1.0166x`) to **`100.00%` QoS (`0.9989x` worst)** and **`7.1596` IPC** (beating `AT-BLC` `6.9854`, `blp_qos_off` `7.0515`, and `blp_qos_off_gb01` `7.0865`) without altering any non-`full` run (`full_off` `2.15x`: `10.7290 -> 10.7551`; `3.0x`: `11.8360 -> 11.8267`; `SPEC2026 full_adapt`: `40.6789 -> 40.6812`).

---

## 5. Why Coupled `base_N` Causes Neutral/Poor Average Performance With Lending (and Final `200`-Run Scorecard, commit `733ff3e`)

### A. Partial Decoupling in `Controller.h`
1. **`host_util` accounting IS decoupled** (`L3139–L3149`, `L2187–L2191`, `L2628–L2631`): Lent bursts (`is_lent_burst`) are excluded from `epoch_host_served`, and `epoch_host_budget` / `cur_turn_base` count only `base_N = min(N_max, N_limit)`, preventing lent bursts from distorting `host_util` (`MaxUtil = 1.0000`).
2. **Closed-loop `base_N` (`N_limit`) adaptation is STILL coupled via PIM progress rate** (`L2289–L2293`, `L2259–L2280`):
   - **Lending without `eblc_qos` (`base_ch`, `blp`):** Extending host turns gives the host extra bursts during that `tREFI` (`12,480`-tick) epoch, slightly slowing `pim_job_work_issued` and lowering `delta = (current_rate - expected_rate) / expected_rate`. Because `AT-BLC` updates `N_limit` against `±blc_lambda` using live `delta`, **the closed loop compensates by pulling `base_N` down `-5.0` to `-7.9` bursts**, holding `MeanH_T` nearly flat while increasing turn-switch `Mode PREAs` when non-hit turns end sooner at lower `base_N`.
   - **Lending with `eblc_qos` (`qos`, `blp_qos`, `full`):** Even though `N_limit` follows `log_slack_ratio` instead of `0.90T`, heavy lending (`16.2K–16.4K` bursts under `adapt` on `SPEC2006`) consumes slack earlier in the epoch, dropping `qos_slack_tier` / `sr_trend` below exit thresholds and pulling `base_N` (and average `MeanH_T`) below `full_off`.

### B. Observed Closed-Loop Cancellation (JESD209-5C, `ablation_summary.csv`)

| Config / Regime | `off` IPC (`SD`) | `s32` IPC (`SD`) | `s64` IPC (`SD`) | `adapt` IPC (`SD`) | `Mean Base N` (`off -> s32 / s64 / adapt`) | `MeanH_T` (`off -> adapt`) | `Mode PREAs` (`off -> adapt`) | Lent (`Cons/Grnt`, `s32` / `adapt`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`s06_2.15` `base_ch`** | `9.5241` (`40.93%`) | `9.5518` (`40.76%`) | `9.6065` (`40.42%`) | `9.5498` (`40.77%`) | `46.61 -> 39.19 / 38.66 / 39.56` | `35.95 -> 36.72` | `89,745 -> 93,282` | `8,252` / `7,968` (`100%`) |
| **`s06_3.0` `base_ch`** | `10.9481` (`32.10%`) | `10.9769` (`31.92%`) | `11.0582` (`31.42%`) | `11.0104` (`31.71%`) | `81.92 -> 74.97 / 74.56 / 75.11` | `70.95 -> 71.64` | `58,175 -> 57,625` | `6,526` / `4,652` (`100%`) |
| **`s26_2.15` `base_ch`** *(2-mix)* | `39.5019` (`12.87%`) | `39.5310` (`12.81%`) | `39.4868` (`12.91%`) | `39.5188` (`12.83%`) | `64.65 -> 59.59 / 62.12 / 59.56` | `40.81 -> 39.81` | `56,650 -> 58,198` | `7,748` / `6,623` (`100%`) |
| **`s06_2.15` `full`** | **`10.7551`** (`33.29%`) | `10.7507` (`33.32%`) | `10.5417` (`34.62%`) | `10.3588` (`35.75%`) | `41.13 -> ... / ... / 38.76` | `40.31 -> 38.67` | `54,681 -> 56,305` | `1,486/1,488` / `16,174/16,246` |
| **`s06_3.0` `full`** | **`11.8267`** (`26.65%`) | `11.7055` (`27.40%`) | `11.8135` (`26.73%`) | `11.5223` (`28.54%`) | `80.18 -> ... / ... / 75.91` | `78.45 -> 75.13` | `32,693 -> 34,111` | `3,827/3,842` / `16,374/16,418` |
| **`s26_2.15` `full`** *(2-mix)* | `40.5095` (`10.62%`) | `40.5700` (`10.50%`) | `40.5718` (`10.50%`) | **`40.6812`** (`10.26%`) | `58.50 -> ... / ... / 57.71` | `43.17 -> 43.06` | `36,767 -> 37,382` | `1,764/1,765` / `8,246/8,250` |

- **Takeaways for Paper (§3.4 & §4.5):**
  1. **Row-hit lending tail benefit vs. mean cancellation:** In `base_ch`, lending improves tail Worst-Core Slowdown (`s06_2.15`: `56.57% -> 53.53%`, `s06_3.0`: `45.08% -> 43.34%`), yet closed-loop `base_N` clawback (`-5.0` to `-7.9` bursts) cancels mean Host IPC (`+0.0%` to `+1.0%`) and adds `~3.5K` `Mode PREAs` at `s06_2.15`.
  2. **Final `200`-run scorecard (`ablation_summary.csv`, `50` mode × regime cells):** `off` wins `14` strictly + `16` ties (`30` cells), `adapt` wins `9`, `s32` wins `6`, `s64` wins `5`. Without truly decoupling `base_N` update (e.g., freezing or compensating `base_N` against temporary row-hit borrows rather than feeding post-lend PIM rate drops back into `N_limit`), aggressive lending cannot consistently outperform `off`.
