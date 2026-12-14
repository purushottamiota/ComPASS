# SPEC CPU2026 Trace Inventory (`Task W2-07`)

## Trace Generation Provenance
- **Trace Directory:** `ramulator/cputraces/spec2026_traces` (`26` rate benchmarks, `146.83 MiB` total, `5,642,725` filtered trace lines)
- **Generator Script:** `ramulator/trace_generator/src/spec2026_tracegen.sh` (Intel Pin 3.30 `gettrace.so`, `-ifetch 0 -paddr 0`)
- **Instruction Window:** `skip_insts = 5,000,000`, `max_lines = 300,000`
- **SimPoint Weights:** None — fixed warmup skip (`5M` instructions) + `300K`-line cap (SimPoint3.2 was not invoked by `spec2026_tracegen.sh`).
- **Cache Filter Config:** `Cache_L3.cfg (3-level L3 filter per spec2026_tracegen.sh; Cache_L3.cfg untracked in repo, reference Cache.cfg exists) [ref Cache.cfg: level = 1, size  = 32768, assoc = 8, blocksize = 64]`
- **Cap Summary:** `17` benchmarks reached the `~300K` line cap; `9` benchmarks terminated naturally before `300K` lines; `5` traces have `0` write lines (`708.sqlite_r, 710.omnetpp_r, 727.cppcheck_r, 731.astcenc_r, 748.flightdm_r`).
- **Anomalous Lines Detected:** `706.stockfish_r` (3 lines > 1,000,000,000 bubble), `753.ns3_r` (9 lines > 1,000,000,000 bubble), `766.femflow_r` (1 lines > 1,000,000,000 bubble), `767.nest_r` (5 lines > 1,000,000,000 bubble) (likely multithreaded Pin trace-buffer interleaving).

## Per-Benchmark Inventory

| Benchmark | Size (MiB) | Lines | Reads | Writes | Capped (300K) | First Bubble | Median Bubble | Normal Inst Span | Anomalies |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `706.stockfish_r` | 7.90 | 299,923 | 125,059 | 174,864 | Yes | 10,881,696 | 7 | 362,842,429 | 3 |
| `707.ntest_r` | 8.30 | 300,000 | 128,865 | 171,135 | Yes | 3,883 | 400 | 1,240,876,428 | 0 |
| `708.sqlite_r` | 0.84 | 50,479 | 50,479 | 0 | No | 301,242 | 5 | 1,317,203,940 | 0 |
| `709.cactus_r` | 7.83 | 300,000 | 134,630 | 165,370 | Yes | 4,016 | 3 | 259,698,277 | 0 |
| `710.omnetpp_r` | 0.30 | 16,097 | 16,097 | 0 | No | 883 | 117 | 33,185,123 | 0 |
| `714.cpython_r` | 8.07 | 300,000 | 134,191 | 165,809 | Yes | 97 | 96 | 1,708,771,709 | 0 |
| `721.gcc_r` | 0.79 | 42,582 | 42,366 | 216 | No | 81,185 | 126 | 47,257,904 | 0 |
| `722.palm_r` | 7.83 | 300,000 | 126,738 | 173,262 | Yes | 99,930 | 5 | 4,655,753 | 0 |
| `723.llvm_r` | 2.95 | 142,196 | 120,594 | 21,602 | No | 3,077 | 11 | 1,685,446,374 | 0 |
| `727.cppcheck_r` | 0.73 | 39,263 | 39,263 | 0 | No | 1,810 | 150 | 38,196,743 | 0 |
| `729.abc_r` | 8.21 | 300,000 | 109,201 | 190,799 | Yes | 232,299 | 9 | 394,447,328 | 0 |
| `731.astcenc_r` | 0.94 | 48,294 | 48,294 | 0 | No | 722 | 657 | 2,271,905,367 | 0 |
| `734.vpr_r` | 7.77 | 300,000 | 142,059 | 157,941 | Yes | 628,115 | 178 | 696,232,761 | 0 |
| `735.gem5_r` | 7.86 | 300,000 | 127,876 | 172,124 | Yes | 5,113 | 343 | 1,016,019,566 | 0 |
| `736.ocio_r` | 7.81 | 300,000 | 125,581 | 174,419 | Yes | 49,982 | 5 | 1,480,292 | 0 |
| `737.gmsh_r` | 8.17 | 300,000 | 123,182 | 176,818 | Yes | 121,216 | 12 | 931,363,244 | 0 |
| `748.flightdm_r` | 0.22 | 11,580 | 11,580 | 0 | No | 1,242 | 300 | 1,058,035,041 | 0 |
| `749.fotonik3d_r` | 8.04 | 300,000 | 130,679 | 169,321 | Yes | 41,770 | 165 | 82,064,317 | 0 |
| `750.sealcrypto_r` | 8.31 | 300,000 | 129,142 | 170,858 | Yes | 718,920 | 2,300 | 2,002,602,251 | 0 |
| `753.ns3_r` | 1.67 | 84,877 | 83,792 | 1,085 | No | 3,286 | 518 | 1,630,120,094 | 9 |
| `765.roms_r` | 8.06 | 300,000 | 122,132 | 177,868 | Yes | 33,610 | 6 | 1,742,681,296 | 0 |
| `766.femflow_r` | 8.11 | 300,000 | 119,844 | 180,156 | Yes | 59,212 | 5 | 1,209,271,245 | 1 |
| `767.nest_r` | 2.12 | 107,373 | 95,969 | 11,404 | No | 51 | 16 | 2,490,906,144 | 5 |
| `772.marian_r` | 7.80 | 300,000 | 125,626 | 174,374 | Yes | 6,383 | 39 | 384,205,823 | 0 |
| `777.zstd_r` | 8.49 | 300,000 | 127,806 | 172,194 | Yes | 1,049 | 1,384 | 388,882,211 | 0 |
| `782.lbm_r` | 7.72 | 300,061 | 132,029 | 168,032 | Yes | 2 | 3 | 1,653,555 | 0 |
