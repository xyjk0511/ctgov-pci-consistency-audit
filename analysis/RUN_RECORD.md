# M39 Post-Seal Official Execution Run Record (`analysis/RUN_RECORD.md`)

- **first_numerical_outcome_access:** `2026-11-29T05:14:35-08:00` (America/Los_Angeles, PST UTC-08:00; recorded immediately prior to launching the single formal post-seal execution `analysis/run_official.py`)
- **Protocol sealed copy:** `PREREG.md` / `sealed/PREREG_v2_9fafa2875604.md` (SHA-256 `9fafa287560485707e8bb6cc4ae5808a7600ae4c9e1fad8f78885466ede0fd7a`, OSF registry (registration ID withheld for peer review))
- **Pre-execution gates verified:**
  1. All 36 files registered in `prereg_seal.json` verified (36/36 SHA-256 match).
  2. Raw data ZIP `<DATA_ROOT>/bulk_r2/ctgov_studies_r2.json.zip` verified against `SOURCE_MANIFEST.json` (`2,799,873,712` bytes, SHA-256 `40fa68e1d90f54a4bf616e631503462bd67777ba269b76efa14bc7b3afc791e6`).
  3. Metadata/lexical cohort reproduction (`analysis/run_preseal_repro.py`, zero numerical conversion) matched sealed `PRESEAL_COUNTS.json` exactly: `M = 7,096`, `L = 7,087`, `distinct_nct_in_M = 3,157`, `distinct_nct_in_L = 3,155`, `Sens3 L = 394 (183 NCTs)`, `Sens4 L = 12,797 (5,176 NCTs)`, stage decay `[86905, 29594, 10544, 8450, 7814, 7233]`.
  4. Synthetic test suite (`analysis/tests/test_synthetic_controls.py`) passed 11/11 under both default encoding and `-X utf8` (0 warnings).
  5. Intentional negative controls (`analysis/tests/neg_control_ablation.py`: omitting `G/(G-1)` and replacing `t_{G-1}` with normal `z`) both failed as expected (exit code 1).
- **Environment:** Python 3.12.10, numpy 2.3.5, scipy 1.17.1, pytest 9.1.1; Windows BelowNormal priority, streaming single-pass extraction, 3 GB RSS guard.

## Official Run Log

- **Run #1 (sole official post-seal execution; no defect discovered, no rerun):**
  - **Command:** `py -3.12 -X utf8 analysis/run_official.py` (cwd: `<WORK>`)
  - **Started (America/Los_Angeles):** `2026-11-29T05:15:01-08:00`
  - **Finished (America/Los_Angeles):** `2026-11-29T05:21:41-08:00`
  - **Exit code:** `0`
  - **Process priority:** `BELOW_NORMAL_PRIORITY_CLASS` (`set_low_priority() == True`)
  - **Peak RSS:** `654.24 MB` (limit: `3,072 MB`)
  - **Sealed cohort reproduction:** `M = 7,096`, `L = 7,087`, `distinct_nct_in_M = 3,157`, `distinct_nct_in_L = 3,155`, `Sens3 L = 394 (183 NCTs)`, `Sens4 L = 12,797 (5,176 NCTs)` (all exact matches to `PRESEAL_COUNTS.json`)
  - **Primary outcome summary:** `N = 7,068`, `G = 3,146`, `D = 174` (`D_A = 123`, `D_B = 51`), `C = 6,798`, `U = 96`, `q̂ = 0.024618`, `SE = 0.006283`, `95% CI = [0.014885, 0.040455]`, `threshold_decision = supports`
  - **Output files & SHA-256 receipts:**
    - `analysis/out/RESULTS.json`: `1a3f328f3ed08684db7d391febbc833ddaf00307a81f9102c5116a4f1c06f6f8`
    - `analysis/out/RESULTS.md`: `cc793efd20b295821044350dbcb6407e248bddbc4fa06f59850eecd00d4725a0`
    - `analysis/out/AUDIT_SAMPLE.csv` (200 rows: A=50, B=50, C=50, U=50): `b399f2de52467e5c794b40c459d4ff5b887f720380eecdcc285ac04f72b2b716`
    - `analysis/out/AUDIT_TABLE_RECEIPT.json`: `0dc68ef961928d95bcf5c73c0a7f039f8365ae815f2d67420318b1e7e6557d9a`
    - `results/AUDIT_TABLE.csv` (7,087 rows excluding header, 629,317 bytes): `6a8ebf97806dae10925ac06aa6832c9abf574cb937c743a51b262d3944570615`
  - **Post-run integrity checks:**
    - GNU `sha256sum -c` on all 36 files in `prereg_seal.json`: `36/36 OK` (zero bytes modified in `preseal/` or sealed files).
    - `analysis/verify_outputs.py`: independent cross-check of `AUDIT_TABLE.csv` and `AUDIT_SAMPLE.csv` vs `RESULTS.json` all matched (`True`), confirming `raw_inverted (lo > hi) = 0` and `raw_outside (pe < lo or pe > hi) = 0`.
  - **Code defects discovered after viewing numerical outcomes:** None (no rerun performed; no analysis rule modified).
