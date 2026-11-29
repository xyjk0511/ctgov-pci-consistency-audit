# M39: Pre-registered rounding-robust p-value vs. 95% CI decision discordance audit on ClinicalTrials.gov

This repository contains the code, pre-registered protocol, and derived audit tables for an outcome-blind audit of decision discordance between nominal p-values and 95% confidence intervals in ClinicalTrials.gov outcome-analysis records, evaluated under exact decimal rounding rules.

## Directory layout

- `analysis/` — post-seal numerical pipeline and tests.
  - `pipeline.py` — cohort reproduction, extraction, analysis orchestration.
  - `numeric_engine.py` — exact decimal/fraction rounding-set classification (D/C/U).
  - `stats_engine.py` — intercept model, NCT-cluster variance, CI.
  - `run_preseal_repro.py` — zero-numerical-conversion reproduction of sealed counts.
  - `run_official.py` — sole formal post-seal execution entrypoint.
  - `verify_outputs.py` — independent hash and cross-check of outputs.
  - `RUN_RECORD.md`, `STAGE_D_REPORT.md` — execution records.
  - `tests/` — synthetic controls and intentional negative controls.
  - `out/` — `RESULTS.json`, `RESULTS.md`, `AUDIT_SAMPLE.csv`, `AUDIT_TABLE_RECEIPT.json`.
- `preseal/` — pre-seal data acquisition, manifest, lexical counting, and structural-gate code (sealed set plus tests).
- `plan/` — sealed protocol `PREREG_v2_9fafa2875604.md`, `prereg_seal.json` (hash registry), `DEVIATIONS.md`.
- `validation/` — S8 manual-review form generation and review code.
- `results/` — `AUDIT_TABLE.csv` (7,087-row row-level derived audit table).

## Reproduction

Requires **Python 3.12** (tested: 3.12.10; numpy 2.3.5, scipy 1.17.1, pytest 9.1.1).

1. Obtain the frozen source data (not distributed here):
   - Source: ClinicalTrials.gov API v2 bulk download, `https://clinicaltrials.gov/api/v2/studies/download?format=json.zip`
   - File: `ctgov_studies_r2.json.zip`, `2,799,873,712` bytes, SHA-256 `40fa68e1d90f54a4bf616e631503462bd67777ba269b76efa14bc7b3afc791e6`
   - Acquisition script: `preseal/acquire_bulk_r2.py` (records `api/v2/version` before and after; both must agree).
   - Place the file at `<DATA_ROOT>/bulk_r2/ctgov_studies_r2.json.zip` and verify the SHA-256.

2. Set the data location (the release uses the placeholder `<DATA_ROOT>` in `plan/prereg_seal.json`):
   - Edit `plan/prereg_seal.json` field `data_root` to point at the directory containing `bulk_r2/`, **or** keep the original sealed value if you hold the sealed archive.
   - Alternatively set environment variables documented below.

3. Run the pre-seal metadata/lexical reproduction (zero numerical conversion):
   - `py -3.12 -X utf8 analysis/run_preseal_repro.py` from `<WORK>` (this directory).

4. Run the single formal post-seal execution (as recorded in `analysis/RUN_RECORD.md`):
   - `py -3.12 -X utf8 analysis/run_official.py`
   - Writes `analysis/out/RESULTS.json`, `RESULTS.md`, `AUDIT_SAMPLE.csv`, `AUDIT_TABLE_RECEIPT.json`, and `results/AUDIT_TABLE.csv`.

5. Independent post-run verification:
   - `py -3.12 -X utf8 analysis/verify_outputs.py`

### Environment variables

- `M39_DATA_DIR` — directory holding `bulk_r2/` (or the `bulk_r2` directory itself, depending on script; see each script's header).
- `M39_ZIP` — explicit path to `ctgov_studies_r2.json.zip`.
- `M39_MANIFEST` — explicit path to `SOURCE_MANIFEST.json`.
- `M39_PROTOCOL` — path to the sealed protocol file.
- `M39_LARGE_OUT_DIR` — output directory for `AUDIT_TABLE.csv` (default `<WORK>/results`).
- `M39_AUDIT_TABLE` — explicit path to `AUDIT_TABLE.csv` for `verify_outputs.py`.
- `M39_FROZEN_ZIP` — explicit path to the frozen ZIP for `validation/s8_review.py`.

## Tests

Synthetic test suite and negative controls (no real data required):

``
py -3.12 -m pytest analysis/tests validation -q -p no:cacheprovider
``

The intentional negative-control file `analysis/tests/neg_control_ablation.py` must fail (exit code 1); the rest must pass.

## Preregistration

The analysis protocol was registered on OSF (Open Science Framework) before any numerical outcome values were accessed; the registration is embargoed until acceptance. The sealed copy is `plan/PREREG_v2_9fafa2875604.md` (SHA-256 `9fafa287560485707e8bb6cc4ae5808a7600ae4c9e1fad8f78885466ede0fd7a`); the registration identifier is withheld for peer review.

## License

- Code: MIT License (see `LICENSE`).
- Derived result tables (`analysis/out/*`, `results/AUDIT_TABLE.csv`, `validation/S8_REVIEW_FORM.csv`): CC BY 4.0.

## Release changes

The sealed code files in `preseal/` were byte-identical at seal time; for this release the following sealed files were edited to remove hard-coded local paths (logic unchanged). Their current hashes therefore differ from `plan/prereg_seal.json` — use the hash table in `plan/prereg_seal.json` for the sealed values:

| File | Sealed SHA-256 | Change |
| --- | --- | --- |
| `preseal/acquire_bulk_r2.py` | `5bb3a2b1c966a7d60d874b8bb8167f02b8156c0e86c44e0e2a4339ad3b96f864` | `DATA_DIR` now reads `M39_DATA_DIR` env / script-relative default. |
| `preseal/acquire_pages.py` | `039e5d57e94b71476946287652671e42f65a550f885e96b6704d878e7aa2bddd` | Same `DATA_DIR` parameterization. |
| `preseal/acquire_pages_v3.py` | `b1951ed535a28db50d8ef70c80af5cad7034ced6c3dd83555a13dd142970093e` | Same `DATA_DIR` parameterization. |
| `preseal/build_manifest.py` | `92a6838a489b3f8eb04891f583565de087df030ff1d1b7da87357ee8e54a2f33` | Same `DATA_DIR` parameterization. |
| `preseal/build_manifest_bulk.py` | `68ccdf5373172a54d0689d53baad6a2e187bbb77241fa7cb3cf6d01e19a383d0` | Same `DATA_DIR` parameterization. |
| `preseal/build_report.py` | `7d30f17c627904a5987d83e645b47275acd67c0bc553129b100a4fa732512de8` | `DATA_DIR`/`OUT_DIR`/`M39_PROTOCOL` parameterized. |
| `preseal/fetch_schema.py` | `1e31f6ed8236d3c306b99bc7408fbd28677001bb8833d3afb299780986f888e8` | Same `DATA_DIR` parameterization. |
| `preseal/preseal_counts.py` | `38c89c4e6be8f5e51300383c2d6564f386457c02be91bacd14b81265d3a8f596` | `DATA_DIR`/`M39_PROTOCOL` defaults made script-relative. |

Additionally, `analysis/out/AUDIT_TABLE_RECEIPT.json` had its `file_path` field changed from a machine-specific absolute path to the release-relative `results/AUDIT_TABLE.csv` (all other fields unchanged), and `analysis/out/RESULTS.json`/`RESULTS.md` had local paths replaced by `<DATA_ROOT>`/release-relative placeholders.
