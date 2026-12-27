# 3-Seed Coverage Matrix (`warm=off`, `gb=gb00`, `P<=256`)

| Suite | Target | Seed 0 (Base / Rank / E-BLC) | Seed 1 (Base / Rank / E-BLC) | Seed 2 (Base / Rank / E-BLC) |
|---|---:|:---:|:---:|:---:|
| `spec2006` | `1.25x` | ✅ / ❌ / ❌ | ❌ / ❌ / ❌ | ✅ / ✅ / ✅ |
| `spec2006` | `1.5x` | ✅ / ❌ / ✅ | ✅ / ✅ / ✅ | ✅ / ✅ / ✅ |
| `spec2006` | `1.75x` | ✅ / ❌ / ❌ | ❌ / ❌ / ❌ | ✅ / ✅ / ✅ |
| `spec2006` | `2.15x` | ✅ / ❌ / ❌ | ❌ / ❌ / ❌ | ✅ / ✅ / ✅ |
| `spec2006` | `3.0x` | ✅ / ❌ / ❌ | ❌ / ❌ / ❌ | ✅ / ✅ / ✅ |
| `spec2026` | `1.25x` | ✅ / ❌ / ❌ | ❌ / ❌ / ❌ | ✅ / ✅ / ✅ |
| `spec2026` | `1.5x` | ✅ / ❌ / ❌ | ❌ / ❌ / ❌ | ✅ / ✅ / ✅ |
| `spec2026` | `1.75x` | ✅ / ❌ / ❌ | ❌ / ❌ / ❌ | ✅ / ✅ / ✅ |
| `spec2026` | `2.15x` | ✅ / ❌ / ❌ | ❌ / ❌ / ❌ | ✅ / ✅ / ✅ |
| `spec2026` | `3.0x` | ✅ / ❌ / ❌ | ❌ / ❌ / ❌ | ✅ / ✅ / ✅ |

Legend: ✅ complete & passed audit | ⚠️ exists with audit warning/mismatch | 🟡 exploratory `seed0` fallback (`P<=128`) | ❌ missing

## Checklist #2: 6M `AT-BLC P=128` / `P=256` Ceiling Baselines (`seed0`)

- ✅ `spec2006` `2.15x` `atblc_p128` (`6M`): OK (`seed0/eblc/spec2006/target2.15/rerun_atblc_n64_p128`)
- ✅ `spec2006` `2.15x` `atblc_p256` (`6M`): OK (`seed0/eblc/spec2006/target2.15/rerun_atblc_n64_p256`)
- ✅ `spec2006` `3.0x` `atblc_p128` (`6M`): OK (`seed0/eblc/spec2006/target3.0/rerun_atblc_n64_p128`)
- ✅ `spec2006` `3.0x` `atblc_p256` (`6M`): OK (`seed0/eblc/spec2006/target3.0/rerun_atblc_n64_p256`)
- ✅ `spec2026` `2.15x` `atblc_p128` (`6M`): OK (`seed0/eblc/spec2026/target2.15/rerun_atblc_n64_p128`)
- ✅ `spec2026` `2.15x` `atblc_p256` (`6M`): OK (`seed0/eblc/spec2026/target2.15/rerun_atblc_n64_p256`)
- ✅ `spec2026` `3.0x` `atblc_p128` (`6M`): OK (`seed0/eblc/spec2026/target3.0/rerun_atblc_n64_p128`)
- ✅ `spec2026` `3.0x` `atblc_p256` (`6M`): OK (`seed0/eblc/spec2026/target3.0/rerun_atblc_n64_p256`)

## Sensitivity Audit (`intensity_and_clock_sensitivity`, `seed0`)

- `intensity_high`: `status=complete`, `insts=2000000`, `max_p_mult=2` (P<=128 (differs from P<=256 headline!))
- `intensity_high_atblc_rank`: `status=complete`, `insts=2000000`, `max_p_mult=N/A` (control)
- `intensity_low`: `status=complete`, `insts=8000000`, `max_p_mult=2` (P<=128 (differs from P<=256 headline!))
- `intensity_low_atblc_rank`: `status=complete`, `insts=8000000`, `max_p_mult=N/A` (control)
- `intensity_medium`: `status=complete`, `insts=2000000`, `max_p_mult=2` (P<=128 (differs from P<=256 headline!))
- `intensity_medium_atblc_rank`: `status=complete`, `insts=2000000`, `max_p_mult=N/A` (control)
- `sensitivity_3.2ghz`: `status=complete`, `insts=2000000`, `max_p_mult=2` (P<=128 (differs from P<=256 headline!))
- `sensitivity_3.2ghz_atblc_rank`: `status=complete`, `insts=2000000`, `max_p_mult=N/A` (control)
