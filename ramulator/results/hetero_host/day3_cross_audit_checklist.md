# Task B3.4 — Signed-Off Track A + Track B Cross-Audit Checklist

- **Audit Timestamp:** `2027-01-01` | **Track A Source:** `origin/hetero-pim` | **Track B Source:** `frozen_3seed/`
- **Overall Cross-Audit Verdict:** **`ALL CHECKS PASS (0 Discrepancies)`**

## Cross-Audit Verification Matrix

| Audit Item | Criterion | Observed Result | Verdict |
|---|---|---|---|
| Track A + B PIM Sample Floor | `>= 11` completed PIM jobs/ch in every run | Track A `min = 16` (`171/171`); Track B `min = 18` (`99/99`) | **PASS** |
| Zero Address Overflows & E-BLC UslACT | `addr_overflow == 0`; E-BLC `useless_acts == 0` | `0` overflows (`342/342` runs); `0` UslACT (`90/90` E-BLC runs) | **PASS** |
| Track A Geom-Mean EDP Split Disclosure | `ln(EDP) = ln(EB) + ln(IPC)` across 19 scenarios | vs90: `-6.29%` (`72.7%` IPC / `27.3%` E/B); vs98: `-6.23%` (`71.4%` / `28.6%`) | **PASS** |
| Track B Geom-Mean EDP Split Disclosure | `ln(EDP) = ln(EB) + ln(IPC)` across 11 conds | vs90: `-9.42%` (`80.1%` IPC / `19.9%` E/B); vs98: `-7.62%` (`71.9%` / `28.1%`) | **PASS** |
| `H1–H6` Exact Wilcoxon & Holm Rounding | `m = 44` tests + `4` McNemar rows vs raw CSVs | `max(|Holm_diff|) = 1.20e-07`; `44/44` LaTeX cells exact; `23/44` Sig (`alpha=0.05`) | **PASS** |
| Track B LaTeX Tables Parity | `tab:trackB_hetero` + `tab:trackB_energy` vs CSVs | All `11` conditions + global geom row match CSVs exactly | **PASS** |
| Publication Vector Figures (`Fig A–D`) | All `5` PDFs (`pdf.fonttype=42`) verified cleanly | `figA`, `figA2`, `figB`, `figC`, `figD` (`30,090–120,062` B) | **PASS** |

## Key Cross-Audit Highlights
- **`H1` (Hetero Host Throughput):** `WS_tot` improves `+0.387` (`d_z = +1.07`, `Holm p = 8.196e-08`) vs `AT-0.90T` and `+0.293` (`d_z = +0.92`, `Holm p = 4.00e-6`) vs `AT-0.98T`.
- **`H2` (Anti-Starvation & Locality):** `WstCore` slowdown drops `-3.76 pp` (`Holm p = 1.45e-6`) vs `0.90T` and `-4.88 pp` (`Holm p = 1.56e-7`) vs `0.98T`; `WS_L` improves significantly vs both baselines (`Holm p <= 0.0481`); `8H_hi+8L_lo` H-Core RBHR rises `+6.35 pp` / `+6.75 pp` (`d_z = +2.91` / `+3.37`, `6/6` runs win).
- **`H6` (Cross-Product Energy & EDP):** On `S26_8H_8L + dyn_pim` (`3` seeds, exact Wilcoxon floor `p = 0.25`), E-BLC achieves `100.0%` QoS across all `3` seeds while reducing `E/burst` by `-2.23%` (`d_z = -33.63`) and `EDP_host` by `-4.29%` (`48.7%` IPC / `51.3%` E/B) vs `AT-0.90T` (`-2.70%`, `8.4%` IPC / `91.6%` E/B vs `AT-0.98T`).

**Sign-Off:** Track B Day 3 EOD Gate — **APPROVED / READY FOR MANUSCRIPT INTEGRATION**
