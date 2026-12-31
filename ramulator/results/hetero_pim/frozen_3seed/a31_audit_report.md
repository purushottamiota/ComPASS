# Task A3.1 Verification Report: Fixed-Point Replay (INV-A8), Divider Audit & Micron Y4BM Energy (INV-A9)

## 1. INV-A8 Q0.16 / Q4.12 Fixed-Point Replay (`57` E-BLC Runs × `4` Channels)
- **Total `t_REFI` Epochs Replayed:** `580,431`
- **Overflow / Wrap-Around Clamps:** `0` bit-width wraps (`35b` pre-clamp `pred_comp >= 5*T` triggered `0` times; `Q4.12` saturation `0` times)
- **Max Operand Bit-Widths Observed:** `num << 16` = `6,442,450,944` (`33` bits `<= 33` bits in `35b` divider); `|T - pred_comp| << 12` = `11,167,879,168` (`34` bits mag `<= 34` bits + `1b` sign = `35b`)
- **`Q0.16` Rate Relative Error vs. IEEE-754 `double`:** max = **`0.1580%`**, mean = **`0.0208%`**
- **Signed `Q4.12` Slack-Ratio Absolute Error vs. `double`:** max = **`0.002333`**, mean = **`0.000208`**
- **Classification Agreement vs. `double`:** `qos_at_risk` = **`99.831%`** (`579,448/580,431`, target `>99%`), `qos_tier` = **`99.475%`** (`577,386/580,431`)

### Worst-Case Operand & LSB Corners
- **`1.5x GEMV` (`98,304` reqs/ch, `17b` limit check):** `50,262` epochs | `max(d_issued<<16)=73,138,176` (`27b`), `max(pim_rem<<16)=6,421,676,032` (`33b < 2^33`), max rate err `0.0867%`, max slack err `0.002333`, `at_risk` agreement `99.489%`
- **`0.5x ADD/ReLU` (lowest `Q0.16` service rates):** `90,432` epochs | `min_recent_q(nz)=756` LSBs, `min_blend_q=945` LSBs (`max 1-LSB quantization step=0.1058%`), max rate err `0.1580%`, max slack err `0.001464`, `at_risk` agreement `99.985%`

## 2. Controller Divider-Cycle & Adaptation Latency Audit
- **`t_REFI` Controller Updates (`57` E-BLC runs × `4` ch):** total = `580,431` (`mean = 10,183.0`/run, range `6,722–19,485`)
- **Shared `35b` Restoring Divider (`800 MHz` CK):** `140 CK`/update -> total `81,260,340` CK across all 57 runs | update frequency = **`256.4 kHz`** (`1` / `3.90 us`) | duty cycle = **`4.49%`** (`140 / 3,120` CK)
- **Observed Adaptation Latency Across Seeds 0–2:**
  - Group 1 `L->T` `base_N -> 16` drop: mean `2.50` epochs, max **`5` epochs**
  - Group 1 `T->L` `base_N >= 48` recovery (out of `N_min=16`): mean `17.04` epochs, max **`25` epochs** (`base_N=128` equilibrium ceiling when hit: mean `710.9`, max `970` epochs)
  - Group 2 mid-job Low->High splice `qos_at_risk=1` detection lag (strictly `epoch_idx > m` after splice): `m=5`: min/mean/max `2/6.7/16` ep (already `qos_at_risk=1` at `ep=5`: `0/12` ch), `m=20`: min/mean/max `1/7.8/17` ep (already `qos_at_risk=1` at `ep=20`: `1/12` ch), `m=40`: min/mean/max `1/18.5/36` ep (already `qos_at_risk=1` at `ep=40`: `1/12` ch)

## 3. INV-A9 Micron Y4BM (`7500 Mb/s WT`, `t_BL = 2.1333 ns`, `k_PREA = 4` Nominal, 8-Rank `active_cycles`) Energy & EDP
- **Group 4 `PIM_WRITE` Accounting:** Separated `Host_RD = read_transaction_bytes // 32`, `Host_WR = write_transaction_bytes // 32`, `PIM_RD = rd_count - Host_RD`, and `PIM_WR = wr_count - Host_WR`. Charges `Host_RD` at `E_RD_core + E_RD_io = 1.0638 nJ`, `PIM_RD` at `E_RD_core = 0.9407 nJ` (excludes `VDDQ` external DQ), and `Host_WR + PIM_WR` at `E_WR_core = 0.6120 nJ` (proxy assumption: internal bank write draws core array/periphery `P_IDD4W,core - P_IDD3N_core` without off-chip `VDDQ` termination; reduces identically to `GEMV` when `PIM_WR = 0`).
- **Note on `s26_g1_t2l_125_215`:** E-BLC reduces `E/burst` (`-2.30%` vs `AT-0.90T`), whereas the `+10.54%` `EDP_host` comes from the capped-IPC artifact where `AT-BLC` misses Phase-1 deadlines.
- **3-Seed Geometric Mean across all 19 Track A Scenarios (`57` E-BLC vs `57` AT-0.90T / AT-0.98T runs):**
  - vs. **`AT-BLC (0.90T)`**: `EDP_host` = **`-6.29%`**, `E/burst` = **`-1.76%`**, standalone IPC effect = **`-4.61%`** (log-additive attribution: **`72.7%` from Host IPC / `27.3%` from DRAM E/burst**)
  - vs. **`AT-BLC (0.98T)`**: `EDP_host` = **`-6.23%`**, `E/burst` = **`-1.82%`**, standalone IPC effect = **`-4.49%`** (log-additive attribution: **`71.4%` from Host IPC / `28.6%` from DRAM E/burst**)

| Group / Scenario | E/B `AT90` / `AT98` / `EBLC` (nJ) | Δ(E/B) vs90 / vs98 | Δ(EDP_h) vs90 / vs98 | 8-Rank Act% (90 / EB) | Sensitivity (`280ns` / `k=1` / `k=16` / `sym-all k=4,16` / `asym +16xRowPREA`) |
|---|---:|---:|---:|---:|---|
| `group1/s06_g1_l2t_215_125` | 1.364 / 1.364 / **1.352** | -0.92% / -0.90% | **-13.37%** / -12.24% | 53.5% / 61.7% | -0.98% / +0.76% / -6.86% / -0.41%, -5.01% / +1.11% |
| `group1/s06_g1_l2t_215_150` | 1.403 / 1.403 / **1.394** | -0.65% / -0.63% | **-9.76%** / -8.68% | 60.4% / 65.0% | -0.66% / +0.16% / -3.58% / -0.55%, -3.20% / -0.24% |
| `group1/s06_g1_t2l_125_215` | 1.438 / 1.437 / **1.429** | -0.59% / -0.56% | **-4.52%** / -4.53% | 65.1% / 80.2% | -0.66% / +0.05% / -2.96% / -0.53%, -2.75% / -0.37% |
| `group1/s06_g1_t2l_150_215` | 1.441 / 1.440 / **1.434** | -0.51% / -0.43% | **-4.08%** / -4.51% | 65.8% / 80.1% | -0.58% / +0.03% / -2.50% / -0.51%, -2.50% / -0.52% |
| `group1/s26_g1_l2t_215_125` | 1.310 / 1.311 / **1.251** | -4.49% / -4.53% | **-6.92%** / -6.51% | 51.2% / 55.0% | -4.53% / -3.02% / -9.70% / -4.04%, -8.08% / -2.71% |
| `group1/s26_g1_l2t_215_150` | 1.287 / 1.289 / **1.265** | -1.67% / -1.88% | **-4.03%** / -3.76% | 54.2% / 56.7% | -1.68% / -1.01% / -4.08% / -1.62%, -3.90% / -1.47% |
| `group1/s26_g1_t2l_125_215` | 1.277 / 1.279 / **1.247** | -2.30% / -2.51% | **+10.54%** / +10.29% | 55.6% / 61.8% | -2.34% / -1.66% / -4.64% / -2.22%, -4.36% / -2.00% |
| `group1/s26_g1_t2l_150_215` | 1.274 / 1.277 / **1.250** | -1.88% / -2.15% | **-5.41%** / -1.92% | 55.8% / 62.7% | -1.92% / -1.37% / -3.77% / -1.88%, -3.77% / -1.88% |
| `group2/s06_splice_m20` | 1.399 / 1.397 / **1.386** | -0.86% / -0.77% | **+0.39%** / -4.54% | 60.3% / 62.7% | -0.84% / +0.03% / -4.08% / -0.70%, -3.46% / -0.20% |
| `group2/s06_splice_m40` | 1.399 / 1.399 / **1.387** | -0.90% / -0.84% | **-4.27%** / -3.19% | 60.3% / 63.0% | -0.89% / -0.01% / -4.10% / -0.74%, -3.51% / -0.25% |
| `group2/s06_splice_m5` | 1.398 / 1.398 / **1.386** | -0.88% / -0.89% | **-0.15%** / -4.39% | 60.2% / 62.7% | -0.87% / +0.02% / -4.13% / -0.71%, -3.52% / -0.21% |
| `group3/s06_g3_fixed_200` | 1.444 / 1.443 / **1.433** | -0.73% / -0.68% | **-5.83%** / -5.67% | 66.1% / 76.6% | -0.78% / +0.01% / -3.46% / -0.59%, -2.93% / -0.17% |
| `group3/s06_g3_prop_175` | 1.420 / 1.417 / **1.415** | -0.38% / -0.16% | **-8.29%** / -7.23% | 62.8% / 79.0% | -0.43% / +0.23% / -2.59% / -0.38%, -2.59% / -0.38% |
| `group3/s26_g3_fixed_200` | 1.268 / 1.269 / **1.242** | -2.03% / -2.10% | **-3.18%** / -2.88% | 56.7% / 60.6% | -2.05% / -1.36% / -4.50% / -1.90%, -4.00% / -1.50% |
| `group3/s26_g3_prop_175` | 1.284 / 1.289 / **1.259** | -1.93% / -2.34% | **-4.86%** / -4.40% | 54.6% / 62.2% | -1.97% / -1.34% / -4.08% / -1.91%, -4.01% / -1.86% |
| `group4/s06_g4_mixed_rand` | 1.730 / 1.736 / **1.681** | -2.85% / -3.16% | **-15.38%** / -15.39% | 53.6% / 64.0% | -2.96% / -2.53% / -4.03% / -3.02%, -4.55% / -3.49% |
| `group4/s26_g4_add_altB` | 1.509 / 1.511 / **1.461** | -3.23% / -3.35% | **-13.04%** / -12.90% | 44.6% / 49.8% | -3.32% / -2.97% / -4.22% / -3.39%, -4.69% / -3.82% |
| `group4/s26_g4_mixed_rand` | 1.464 / 1.465 / **1.418** | -3.17% / -3.22% | **-11.02%** / -10.21% | 44.9% / 50.4% | -3.26% / -2.87% / -4.29% / -3.34%, -4.80% / -3.80% |
| `group4/s26_g4_relu_altA` | 1.486 / 1.486 / **1.437** | -3.31% / -3.31% | **-12.88%** / -12.65% | 41.5% / 46.7% | -3.42% / -3.06% / -4.27% / -3.49%, -4.80% / -3.95% |
