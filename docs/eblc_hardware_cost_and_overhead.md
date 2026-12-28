# E-BLC Hardware Implementation Cost, Assumptions, and Derivation

> **Purpose:** Complete, reviewer-auditable hardware storage and logic cost derivation for **E-BLC** incremental over ComPASS **AT-BLC**, derived directly from [ramulator/src/Controller.h](../ramulator/src/Controller.h), [ramulator/src/Request.h](../ramulator/src/Request.h), and [ramulator/src/LPDDR5.h](../ramulator/src/LPDDR5.h).
> **Methodology Note:** Because no RTL synthesis (e.g., Yosys/OpenROAD or Synopsys DC) was performed, this document reports **exact state-bit / flip-flop counts** and **combinational / iterative arithmetic primitives** without fabricated `mm²` or `mW` estimates.

---

## 1. Verified Architectural Facts (from Source)

All queue depths, timing bounds, and controller parameters below come directly from the simulator source:

- **Channel & DRAM organization** ([LPDDR5.h](../ramulator/src/LPDDR5.h#L140-L199), `4`-channel controller):
  - `LPDDR5_8Gb_x16` (`{1024, 16, {0, 0, 16, 1<<15, 1<<10}}` at [L153](../ramulator/src/LPDDR5.h#L153)): `16` banks × `32,768` rows ($2^{15}$) × `2,048` B/row (`64` BL16 bursts × `32` B) = **`1,024 MiB` (`1 GiB`) per rank**, i.e., **`2,048 MiB` (`2 GiB`) per dual-rank channel** and **`8.00 GiB` total across `4` channels**.
  - Speed grade `LPDDR5_6400`: real LPDDR5 CA command clock runs at **`800 MHz` CK** (`1.25 ns`), while Ramulator v1.0 steps the DQ/WCK domain at **`3,200 MHz` WCK** (`tCK_sim = 0.3125 ns`, `CKR 4:1`) with `CPU:DRAM = 3:4` (`2.40 GHz` CPU).
  - Timing constants bounding hardware timers: `nRAS = 136` WCK ticks (`< 256`, fits `8b`), `nRTP = 24` WCK ticks (`nRAS - nRTP = 112` WCK), `ref_interval = nREFI = 12,480` WCK ticks (`3.90 µs`, fits `14b`, since $2^{14} = 16,384$).
- **Request queue capacities per channel** ([Controller.h](../ramulator/src/Controller.h#L161-L175), [L1509-L1511](../ramulator/src/Controller.h#L1509-L1511)):
  - `readq.max = 64`, `writeq.max = 64`, `actq.max = 32` (bounded physically by `2` ranks × `16` banks = `32` in-flight activates at most; [L3206](../ramulator/src/Controller.h#L3206) pushes without checking `.max`), `pim_q.max = 2`, `otherq.max = 32` (refresh/powerdown only).
- **Queue entry metadata** ([Request.h](../ramulator/src/Request.h#L16-L24)):
  - `is_blp_bypass` (`1b` per entry) marks bypassed host/PIM requests so turn-quota counters (`consecutive_host`, `consecutive_pim`, `epoch_host_served`) exclude opportunistic BLP and PREA-overlap traffic ([Controller.h L3069–3077, L3217–3221](../ramulator/src/Controller.h#L3069-L3077)).
- **Baseline AT-BLC state already present (excluded from incremental cost):**
  - `channel_in_pim_mode` (`1b`), `channel_active_pim_row` (`15b` row + `1b` valid = `16b`), `tb_pim_turn` (`1b`), `N_limit` (`8b`, `[16, 128]`), `P_limit` (`8b`/`9b`), `consecutive_host` (`8b`), `consecutive_pim` (`9b`), `last_ref_epoch` (`14b` `tREFI` timer), `prev_epoch_clk`, `pim_job_work_issued`, `pim_job_start_clk`, `readq` / `writeq` / `actq` / `pim_q` queues, `rowtable`, `refresh`, `PIMRequestGenerator` (`4 KB` `data_buffer` + `32`-entry macro buffer).
- **DRAM-side changes beyond ComPASS:**
  - **Zero (`0` bits, `0` pins, `0` DRAM die logic changes).** Per-rank `PREA` uses standard LPDDR5 per-rank chip-select (`CS0`/`CS1`) signaling already present on dual-rank channels. 100% of `E-BLC` state resides in the host memory controller.

---

## 2. Explicit Modeling & Hardware Sizing Assumptions

1. **Compact RTL vs. Literal C++ Mapping:**
   - Software timestamps (`long clk`) are replaced by **saturating relative timers / counters** sized to exact architectural maxima (e.g., `prea_rank_last_host_act_clk` becomes an `8`-bit down-counter initialized to `nRAS = 136`, not a `64`-bit wall-clock timestamp).
   - **Dead / observational C++ fields are excluded from Compact RTL:**
     - `prea_host_bank_cnt[2][16]` (`32 × 8b = 256b`) + `prea_host_bank_bmp[2]` (`2 × 16b = 32b`) = **`288b/ch`**: in [Controller.h L2771, L2791](../ramulator/src/Controller.h#L2771-L2791), only `prea_host_bank_bmp[prk] != 0` is ever checked before calling `find_safe_no_prea_req(&readq, ...)`. That exact condition (`host read pending on rank prk`) is already tracked by `prea_host_rd_rank_cnt[prk] > 0` (which is strictly cleaner because it skips futile `&readq` probes when only host writes exist on rank `prk`). For transparency, `288b` is retained in the **Literal `Controller.h`** column.
     - Under the default headline lookahead settings (`max_age = 1, min_dwell = 0, cool_win = 0, max_pim_veto = 2`), the host-turn deferral/cooling block ([L2823–2872](../ramulator/src/Controller.h#L2823-L2872)) is inactive — only `rd_rank_cnt[2]` (`14b`), `nRAS` timers (`16b`), and `veto_bursts` (`2b–4b`) execute (**`32–34b` active**). Likewise, `actq` has at most `16` banks/rank (`<= 1` pending ACT per bank, `5b` per rank = `10b`), so the `71b` PREA-lookahead budget (`6b`/rank = `12b` for `actq_cnt`, plus `wr_rank_cnt[2]` + deferral state) is safely conservative.
     - `prea_host_bg_bmp[2]` ([L408](../ramulator/src/Controller.h#L408)), `bg_in_pim_mode[8]` ([L348](../ramulator/src/Controller.h#L348)), `last_qos_slack` ([L414](../ramulator/src/Controller.h#L414)), and `prev_epoch_delta_lend` (read at [L2369](../ramulator/src/Controller.h#L2369) into `d_trend` only for the non-QoS `adaptive_lending` branch [L2395](../ramulator/src/Controller.h#L2395), written at [L2404](../ramulator/src/Controller.h#L2404)): updated/logged in C++ only, never read by headline `E-BLC` (`eblc_qos=on`) scheduling decisions (**`0b` RTL**; supporting non-QoS `adaptive_lending` adds `+16b` for `prev_epoch_delta_lend`).
     - `ScalarStat`, `VectorStat`, `rank_last_prea_clk` (`L360`, observational `stall_prea_rpab` logging only), `N_timeline`, and `pim_job_log` are simulation instrumentation (**`0b` hardware**).
2. **`is_blp_bypass` queue scope:**
   - Only `readq` (`64`), `pim_q` (`2`), and promoted `actq` (`32`) entries ever perform BLP bypasses (`98b/ch`). If `writeq` (`64`) uses a uniform queue-entry tag layout in RTL, it adds `+64b` (`162b/ch`), shown in the **Literal** column.
3. **Job & epoch counters / reused vs. incremental fields:**
   - Across `468` **deduplicated** timeline CSVs (`347,853` QoS epoch rows across `decoupled_and_tight_qos/` [`335,343` deduped QoS rows, skipping the non-`_mix` SPEC2026 duplicate aliases] + `intensity_and_clock_sensitivity/`), `max_elapsed = 2,084,160` WCK ticks (`2^22 = 4.19M` covers the `2.13M`-tick `3.0×` target; **`24b`** covers up to `16.77M` WCK).
   - `job_sched_elapsed` (`24b`) tracks `clk - pim_job_sched_start_clk` (`L2242–2243`) and is conservatively counted as incremental even though it replaces `AT-BLC`'s `pim_job_start_clk` timer; `prev_epoch_clk` (`L377`) and `pim_job_work_issued` (`L373`) are reused from `AT-BLC`; `fallback_rate = W / (0.90 × T)` is a static per-`T` constant (no runtime divide).
   - Optional `2b/ch` optimization: since `eblc_elastic_quota` and `turn_lent_consumed` step in `64 B` cache-line units (`lend_step = 2` bursts, `0..16`), storing them in line units (`0..8`) takes `4b` each instead of `5b`.
4. **Fixed-point arithmetic (zero FPU):**
   - Service rates use **unsigned `Q0.16`** (`16b`, step $2^{-16} \approx 1.53 \times 10^{-5}$, range `[0, 0.999985]`). Across all `347,853` deduplicated QoS epochs, `qos_rate` lies strictly in `[0.025641, 0.084776]` req/WCK.
   - Slack ratios use **signed `Q4.12` with saturation clamping** (`16b`, step $2^{-12} \approx 2.44 \times 10^{-4}$, clamp range `[-8.0, +7.9998]` = `[-32768, +32767]`). Saturation prevents wrap-around on extreme low-rate transient epochs (e.g., if `d_issued = 1` in Epoch 1 over `epoch_dt = 12,480`, `rate_q = 5`, `pred_rem ≈ 859M`, giving raw `slack/T ≈ -968`, which cleanly saturates to `-8.0` / `at_risk`). Observed `qos_slack_ratio` across `347,853` deduplicated epochs lies in `[-1.057270, +0.544995]`, while threshold granularity is `0.005–0.03` (`20×–120×` coarser than 1 LSB).
5. **Programmable CSRs vs. hardwired constants:**
   - Headline `warm_off_gb02` thresholds (`0.02, 0.05, 0.06, 0.08`, i.e., `82, 205, 246, 328` in `Q4.12`), `qos_ema_alpha = 0.25`, caps, `warm_start = off`, and lookahead knobs can be hardwired (`0b` per-channel). If exposed as software-programmable CSRs shared across all `4` channels, they require **`118 bits` (`14.8 B`)**: `4 × 16b` QoS thresholds (`64b`) + `8b` `ema_alpha` + `14b` lending/`P`-cap (`5b max_turn_lend + 7b max_epoch_lend + 2b max_p_mult`) + `26b` PREA-lookahead knobs (`10b max_age + 8b min_dwell + 4b cool_win + 4b max_pim_veto`) + `6b` mode enables (`blp, qos, lending, adapt, decouple, prea_look`) (`+1b` `warm_start` if warm-start toggling is exposed).
   - Under `warm_off_gb02` (`eblc_qos_warm_start = off`), `prev_job_boost_mult` (`2b`, read only under `eblc_qos_warm_start && prev_job_p_boosted` at [Controller.h L1958, L2075](../ramulator/src/Controller.h#L1958-L2075)) is unused and omitted (**`0b`**), while `cur_job_p_boosted` + `prev_job_p_boosted` (`2b`) remain active (`L2338`: `min_epochs = prev_job_p_boosted ? 2 : 3`). (Enabling runtime `warm_on` adds those `+2b/ch` = `280 b/ch` / `140 B` under Branch A, or `378 b/ch` / `189 B` with lending.)

---

## 3. Exact Per-Channel Storage Derivation (Incremental over `AT-BLC`)

Assumptions: `R = 2` ranks/channel, `B = 16` banks/rank (`8Gb_x16`: `32,768` rows = `15b`), `readq = 64`, `writeq = 64`, `actq = 32`, `pim_q = 2`.

| Component | Register / Field ([Controller.h](../ramulator/src/Controller.h) / [Request.h](../ramulator/src/Request.h)) | Sizing Derivation | Compact RTL (bits) | Literal C++ (bits) |
|---|---|---|---:|---:|
| **1. Rank-Scoped BLP** | `rank_in_pim_mode[2]` (`L347`) | `2b` vs `1b` `channel_in_pim_mode` | **`+1`** | `+1` |
| | `rank_active_pim_row[2]` (`L349`) | `2 × (15b row + 1b valid) = 32b` vs `16b` `channel_active_pim_row` | **`+16`** | `+16` |
| | `is_blp_bypass` tag ([Request.h:18](../ramulator/src/Request.h#L18)) | `1b × (64 readq + 32 actq + 2 pim_q)` = `98b` (`+64b` `writeq` in uniform layout) | **`98`** | `162` |
| *Subtotal (BLP)* | | | **115 (14.4 B)** | **179 (22.4 B)** |
| **2. Slack QoS + `P`-Boost** | `job_sched_elapsed` (`L376, L2242–2243`) | `clk - sched_start`; `24b` covers up to `16.77M` WCK (`max obs = 2.08M`) | **`24`** | `24` |
| | `prev_epoch_pim_issued` (`L378`) | `0..65,536` ($\lceil \log_2 65537 \rceil = 17$) | **`17`** | `17` |
| | `qos_smoothed_rate` (`L411`) | Unsigned `Q0.16` | **`16`** | `16` |
| | `last_qos_slack_ratio` (`L415`) | Signed `Q4.12` (clamped `[-8.0, +7.9998]`) | **`16`** | `16` |
| | `qos_epoch_cnt` (`L413`) | `8b` saturating epoch counter (covers `3.18M` WCK; only `>= 1,2,3` tested) | **`8`** | `8` |
| | FSM / boost flags (`L412,416–421,460`) | `rate_valid`(1) + `tier`(2) + `at_risk`(1) + `p_boost_act`(1) + `p_mult`(2) + `cur_bst`(1) + `prev_bst`(1) + `turn_P_limit`(2, `{64,128,256}`); `prev_job_boost_mult`(2b) omitted under `warm_off` (`+2b` if `warm_on`) | **`11`** | `13` |
| *Subtotal (QoS + `P`)* | | | **92 (11.5 B)** | **94 (11.8 B)** |
| **3. PREA Lookahead** | `prea_host_{rd,wr}_rank_cnt[2]` (`L403–404`) | `2 × 7b` (`readq = 64`) + `2 × 7b` (`writeq = 64`) | **`28`** | `28` |
| | `prea_host_actq_cnt[2]` (`L405`) | `2 × 6b` (`actq = 32` cap; physically `<= 16`/rank fits `5b` = `10b`) | **`12`** | `12` |
| | `prea_rank_last_host_act_clk[2]` (`L409`) | `2 × 8b` saturating down-counters for `nRAS = 136` WCK | **`16`** | `16` |
| | Veto / defer state (`L400–402`) | `veto_bursts` (`4b`, `0..15`) + `defer_active` (`1b`) + `defer_age_timer` (`10b`, `0..1023`) | **`15`** | `15` |
| | Redundant bank map (`L406–407`) | `prea_host_bank_cnt[2][16]` (`32 × 8b = 256b`) + `bank_bmp[2]` (`2 × 16b = 32b`); replaced in RTL by `prea_host_rd_rank_cnt[rk] > 0` | **`0`** | `288` |
| *Subtotal (PREA-Look)* | | | **71 (8.9 B)** | **359 (44.9 B)** |
| *Optional (Unused in Branch A):* `4. Decoupled Lending` | `eblc_elastic_quota`, `turn_lent_consumed`, `turn_base_N`, `epoch_lent_bursts`, `adaptive_epoch_lend` + cooldown, `job/epoch_lent_ticks`, decoupled EMA/trend | `L368–369, 428–430, 451–459` (omitted when `lending=off`) | *`+98`* (*`+12.3 B`*) | *`+98`* (*`+12.3 B`*) |
| **TOTAL (1 Channel)** | **Headline 3-Mech Branch A (`warm_off_gb02`, lending disabled)** | | **278 bits (34.75 B)** | **632 bits (79.0 B)** |
| **TOTAL (4 Channels)** | **Full LPDDR5-6400 Controller** *(adding optional lending = 376 b/ch, 188 B)* | | **1,112 bits (139 B)** | **2,528 bits (316 B)** |

- **12Gb_x16 variant (`49,152` rows):** `rank_active_pim_row` expands from `16b` to `17b` per rank (`+17b` BLP delta vs. `16b` on 8Gb), totaling `279b` / ch (`1,116b` = `139.5 B` across 4 channels; or `377b` / `188.5 B` if optional lending is included).
- **Contextualization vs. baseline controller queues:** Each channel already maintains `64 readq + 64 writeq + 32 actq + 2 pim_q = 162` entries; at `>= 50` bits/entry just for physical row/bank/rank/column/valid/type/batch fields (excluding data buffers and `4 KB` ComPASS `PIMRequestGenerator::data_buffer`), queue storage alone exceeds `8,100 bits` (`> 1 KB`/ch) + `32,768 bits` (`4 KB`/ch) PIM buffer = `> 40 Kb`/ch. **`278 bits/channel` represents `< 3.5%` of queue metadata alone and `< 0.7%` of combined queue + ComPASS buffer state.**

---

## 4. Arithmetic Implementation & Fixed-Point Accuracy (Zero FPU)

All floating-point code in [Controller.h L2205–2405](../ramulator/src/Controller.h#L2205-L2405) (`double` division, EMA, and slack estimation) executes **strictly off the CA scheduling path**, once per `tREFI` epoch (`12,480` WCK cycles = `3.90 µs`):

1. **Multiplier-free EMA (`qos_ema_alpha = 0.25`):**
   - `ema_new = 0.25 * recent + 0.75 * ema_old` compiles to pure shift-add:
     `ema_q = ema_q - (ema_q >> 2) + (recent_q >> 2)` (plus `(ema_q + cum_q) >> 1` for the `0.5/0.5` rate blend).
2. **One shared multi-cycle integer/fixed-point restoring divider (`1` per channel, `35`-bit unsigned + sign):**
   - Computes `4` sequential integer divisions once per epoch under the 3-mechanism Branch A controller (`d_issued << 16 / epoch_dt`, `issued << 16 / log_elapsed`, `pim_rem << 16 / rate_q`, `(T - pred_comp) << 12 / T`; baseline `AT-BLC`'s `delta` divide already exists; enabling optional decoupled lending adds 4 `base_*` divisions).
   - **Operand width check:** `pim_job_work_issued << 16` and `pim_rem << 16` reach $65,536 \times 2^{16} = 2^{32}$ (**`33` bits**), and `(T - pred_comp) << 12` at `T = 2,129,784` (`3.0×`) requires **`34` bits magnitude + `1` sign bit (`35` bits)** whenever $|T - \text{pred\_comp}| < 4T$ (comfortably covering the worst observed slack `-1.221`). If a transient startup epoch ever exceeds `pred_comp >= 5*T` (up to the `-8.0` clamp, where `8T << 12` would take `37` bits), a simple pre-clamp comparator (`if pred_comp >= 5*T`) saturates directly to `-8.0` (`-32768`) before dividing without overflowing the `35`-bit divider.
   - Clocked in the controller's existing **`800 MHz` CK domain** (`1.25 ns`), one **`35`-bit unsigned restoring divider + sign bit** completes the 4 sequential radix-2 divides in **`~140` CK cycles (`175 ns`)** out of every `3,120`-CK `tREFI` epoch (`3.90 µs`, **`~4.5%` divider duty cycle**, avoiding any `3.2 GHz` clock crossing; or `~275` CK cycles / `~8.8%` when optional decoupled lending's 4 divides are also enabled), completely off the per-cycle arbitration path with **zero FPUs**.
3. **Empirically verified fixed-point accuracy (end-to-end vs. IEEE-754 `double`):**
   - Replaying the exact integer/shift-add pipeline (`Q0.16` unsigned rates, signed `Q4.12` slack ratios with `[-32768, 32767]` saturation, `gb02` rounded `Q4.12` thresholds `82 / 205 / 246 / 328`, `alpha = 0.25` shift-add, and truncating integer divides) across all **`228,487` deduplicated `tREFI` epochs** across all **`30` headline 3-mechanism Branch A runs (`warm_off_gb02_nolend`, `3` seeds × `10` regimes)** yields:
     - **`Q0.16` combined rate error:** **`0.0934%` max relative error** (`0.0174%` mean) across `[0.023457, 0.084776]`
     - **Signed `Q4.12` slack-ratio error:** **`0.000922` max absolute error** (`0.000193` mean; **`0` clamps triggered** across `[-1.220860, +0.538432]`)
     - **Single-epoch `at_risk` / `tier` threshold boundary agreement:** **`99.89%`** (`228,247 / 228,487` `at_risk`) and **`99.54%`** (`227,434 / 228,487` `tier`), with any rare `~0.11%` borderline flip resolved at the next `3,120`-CK epoch.
   *(Previously, replaying `36,931` deduplicated epochs across six Seed 0 lending-enabled runs yielded `0.0674%` max rate error, `0.000820` max slack error, `0` clamps, and `99.66%` `at_risk` agreement.)*

---

## 5. Timing-Path Separation

A key architectural property of `E-BLC` is isolating DRAM command arbitration from multi-cycle arithmetic:

| Execution Path | Trigger Rate | Logic Primitives Used | Latency / Timing Impact |
|---|---|---|---|
| **(a) Per-Cycle CA Arbitration Path** | Every CA clock (`800 MHz` CK / `1.25 ns` in LPDDR5; modeled at `3.2 GHz` WCK in Ramulator v1.0) | `2`-bit `rank_in_pim_mode` XOR/AND gates, `qos_at_risk` `1b` mux (`N_limit` vs `N_min`), per-rank `rd`/`wr`/`actq` zero-check NORs, `nRAS` `8b` countdown decrement + compare (`<= nRAS - nRTP`), `is_blp_bypass` `1b` tag mux, queue scan (`readq`/`pim_q` shared with baseline `FR-FCFS`) | **Zero wide multipliers/dividers;** adds only `O(1)` 1–2 gate levels alongside existing `AT-BLC` `find_best_req()` / `is_ready()` checks |
| **(b) Turn-Boundary Logic** | Every `N`/`P` turn switch (~`50–300` WCK) | Small `P` boost `2b` shift mux `{1×, 2×, 4×}` (plus optional `5b–8b` adders/comparators for `eblc_elastic_quota <= 16` and `epoch_lent_bursts <= cap`, unused in Branch A) | Off CA selection critical path (sets next-turn register state) |
| **(c) Per-`tREFI` Control Loop** | Once per `3,120` CK (`3.90 µs`) | Shift-add EMA (`α = 0.25`), `1` shared `35b` unsigned restoring divider + sign bit (`Q0.16` / `Q4.12`) in `800 MHz` CK domain, `8b` `N_limit` clamp/step adder, threshold comparators | **Completely off critical path** (`~140` CK = `175 ns` = `~4.5%` divider duty cycle once per `3.9 µs`; `~275` CK / `~8.8%` if optional lending enabled); **zero FPUs** |

---

## 6. Incremental Hardware Overhead Summary

> **Summary Caption:** *Incremental hardware overhead of E-BLC over baseline AT-BLC per memory channel and across the 4-channel LPDDR5-6400 controller (`64 readq`, `64 writeq`, `32 actq`, `2 pim_q`, `2` ranks, `16` banks/rank). No DRAM-die or pin modifications are required beyond ComPASS. Under the **headline 3-mechanism Branch A configuration (`warm_off_gb02`, lending disabled)**, incremental storage is **`278 bits/channel` (`139 B` across 4 channels)**, and the shared 35-bit divider (clocked at `800 MHz` CK) executes 4 divisions in `~140 CK` cycles (`175 ns`, `~4.5%` duty cycle per `3.90 µs` epoch).*

| E-BLC Component | Key Incremental State (per Channel) | Compact RTL (bits / B) | Literal C++ (bits / B) | Logic & Timing Path |
|---|---|---:|---:|---|
| **Rank-Scoped BLP** | `rank_in_pim_mode` (`+1b`), `rank_active_pim_row` (`+16b`), `is_blp_bypass` tag (`98b` `readq+actq+pim_q` / `162b` incl. `writeq`) | **115 b** (14.4 B) | 179 b (22.4 B) | 2-bit rank-mask XOR/AND + `1b` tag mux (per-cycle) |
| **Slack QoS + `P`-Boost** | `job_sched_elapsed` (`24b`), `prev_epoch_pim_issued` (`17b`), `qos_smoothed_rate` (`16b` Q0.16), `last_qos_slack_ratio` (`16b` Q4.12), `qos_epoch_cnt` (`8b`), FSM/boost (`11b` under `warm_off`; `13b` w/ `warm_on`) | **92 b** (11.5 B) | 94 b (11.8 B) | Shift-add EMA (`α=0.25`), thresholds, `1` shared `35b` `800 MHz` CK divider (`~4.5%` duty cycle / `3.9 µs`) |
| **PREA-Lookahead** | `rd`/`wr`/`actq` rank counters (`40b`), `2×8b` `nRAS=136` countdown timers (`16b`), veto/defer FSM & age (`15b`); literal adds redundant `bank_cnt[2][16]` + `bank_bmp[2]` (`+288b`) | **71 b** (8.9 B) | 359 b (44.9 B) | Up/down counters, zero-check NORs, `8b` compare (per-cycle) |
| **Total — Headline 3-Mech (1 Ch / 4 Ch)** | **Branch A (`warm_off_gb02`, no lending)** | **278 bits (34.75 B) / 139 B** | **632 bits / 316 B** | **Zero FPUs; `0` DRAM-chip bits/pins** |
| *Optional: Decoupled Lending (unused in Branch A)* | `elastic_quota` (`5b`), `lent_consumed` (`5b`), `turn_base_N` (`8b`), `epoch_lent_bursts` (`7b`), adapt/cooldown (`4b`), `job/epoch_lent_ticks` (`22b+14b`), decoupled EMA/slack (`33b`) | *98 b (12.3 B)* | *98 b (12.3 B)* | *Small `5b–8b` adders/comparators (adds +98 b/ch = 188 B total)* |
