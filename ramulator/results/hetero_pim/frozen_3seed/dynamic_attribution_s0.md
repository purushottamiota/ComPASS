# Seed 0 Dynamic Mechanism Attribution Controls (`attribution_s0`)

- **Binary SHA256:** `a75deb09b6fb13db21ae17443f216f6f04b3acb7aea5022b704107b21c1f64c2` (frozen `pim-hetero-v1`, zero C++ edits)
- **Isolates two mechanisms on Seed 0 (`6M` insts/core):**
  1. `AT-0.90T P=256` (`--p-limit 256` on `AT-BLC 0.90T`): static wide PIM burst without BLP, PREA-Look, or closed-loop slack pacing.
  2. `E-BLC P<=128 (clamped mult=2)` (`--eblc-qos-max-p-mult 1` on `E-BLC`): in the untouched `pim-hetero-v1` binary (`Controller.h:1706`), `eblc_qos_max_p_mult` is clamped to `[2, 4]`, so passing `1` caps escalation at `max_p_mult=2` (`P in {64, 128}` with `-0.02` trigger threshold) rather than disabling `P` escalation completely (`max_P=64` would require a C++ change).

## `s06_g1_l2t_215_125`
| Configuration | `agg_ipc` (Δ vs AT-64) | `Job QoS%` | `Wrst C/T` | `Useless_ACTs` | `Mode_PREA` | `E/burst (nJ)` | `EDP_host` (Δ vs AT-64) | `max_P` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `AT-0.90T P=64` | 9.6338 (+0.00%) | 6.02% | 1.1954 | 21,481 | 967,716 | 1.3639 | 0.14157 (+0.00%) | 64 |
| `AT-0.90T P=256` | 10.0825 (+4.66%) | 100.00% | 0.9446 | 81,721 | 165,075 | 1.3517 | 0.13406 (-5.31%) | 256 |
| `E-BLC P<=128 (clamped mult=2)` | 11.0170 (+14.36%) | 84.68% | 1.0111 | 0 | 254,322 | 1.3512 | 0.12265 (-13.37%) | 128 |
| `Full E-BLC P<=256` | 11.0224 (+14.41%) | 99.19% | 1.0013 | 0 | 244,303 | 1.3515 | 0.12262 (-13.39%) | 256 |

## `s06_g3_fixed_200`
| Configuration | `agg_ipc` (Δ vs AT-64) | `Job QoS%` | `Wrst C/T` | `Useless_ACTs` | `Mode_PREA` | `E/burst (nJ)` | `EDP_host` (Δ vs AT-64) | `max_P` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `AT-0.90T P=64` | 12.0170 (+0.00%) | 69.23% | 1.1655 | 61,096 | 294,044 | 1.4438 | 0.12015 (+0.00%) | 64 |
| `AT-0.90T P=256` | 11.9758 (-0.34%) | 100.00% | 0.9091 | 84,766 | 65,135 | 1.4327 | 0.11963 (-0.43%) | 256 |
| `E-BLC P<=128 (clamped mult=2)` | 12.8387 (+6.84%) | 87.50% | 1.0192 | 0 | 146,806 | 1.4322 | 0.11156 (-7.15%) | 128 |
| `Full E-BLC P<=256` | 12.8603 (+7.02%) | 98.96% | 1.0004 | 0 | 143,401 | 1.4318 | 0.11134 (-7.34%) | 256 |

