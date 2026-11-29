# -*- coding: utf-8 -*-
"""
Official post-seal execution entrypoint for M39 (36-ctgov-stat-consistency).

Enforces:
1. analysis/RUN_RECORD.md already records `first_numerical_outcome_access` BEFORE
   any numerical conversion begins.
2. All prereg_seal.json hashes and raw ZIP hash match before reading data.
3. M, L, distinct NCTs in L (and Sens3/Sens4 L) match sealed PRESEAL_COUNTS.json
   before numerical evaluation begins.
4. Low priority (BelowNormal) and < 3 GB RSS memory guard.
5. Writes RESULTS.json, RESULTS.md, AUDIT_SAMPLE.csv, AUDIT_TABLE_RECEIPT.json
   to analysis/out/ and AUDIT_TABLE.csv to the directory given by the
   M39_LARGE_OUT_DIR environment variable (default: <WORK>/results).
"""
from __future__ import annotations

import datetime
import json
import os
import sys

try:
    from zoneinfo import ZoneInfo
    _LA_TZ = ZoneInfo("America/Los_Angeles")
except Exception:
    _LA_TZ = None

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from analysis.pipeline import (  # noqa: E402
    analyze_extracted_cohort,
    check_memory_guard,
    extract_cohort_streaming,
    iter_zip_studies,
    set_low_priority,
    verify_seal_and_inputs,
    write_outputs,
)

OUT_DIR = os.path.join(_REPO_ROOT, "analysis", "out")
LARGE_OUT_DIR = os.environ.get(
    "M39_LARGE_OUT_DIR",
    os.path.join(_REPO_ROOT, "results"),
)
RUN_RECORD_PATH = os.path.join(_REPO_ROOT, "analysis", "RUN_RECORD.md")


def _la_now_iso() -> str:
    if _LA_TZ is not None:
        return datetime.datetime.now(_LA_TZ).isoformat(timespec="seconds")
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def main() -> int:
    set_low_priority()

    if not os.path.exists(RUN_RECORD_PATH):
        print(
            "FATAL: analysis/RUN_RECORD.md must exist with first_numerical_outcome_access recorded before execution.",
            file=sys.stderr,
        )
        return 2
    with open(RUN_RECORD_PATH, "r", encoding="utf-8") as f:
        rr_text = f.read()
    if "first_numerical_outcome_access:" not in rr_text:
        print(
            "FATAL: analysis/RUN_RECORD.md missing 'first_numerical_outcome_access:' line.",
            file=sys.stderr,
        )
        return 2

    v = verify_seal_and_inputs(_REPO_ROOT)
    if not v["all_ok"]:
        print("FATAL: Seal/input hash verification FAILED!", file=sys.stderr)
        print(json.dumps(v["sealed_checks_failed"], indent=2, ensure_ascii=False), file=sys.stderr)
        return 2

    zip_path = v["manifest_meta"]["zip_path"]
    expected = v["preseal_counts_gate_summary"]

    t_start = _la_now_iso()
    extracted = extract_cohort_streaming(
        lambda: iter_zip_studies(zip_path),
        collect_candidates=True,
        progress_every=50000,
    )
    cc = extracted["cohort_counts"]
    sm = extracted["sensitivities_metadata"]

    repro_pairs = [
        ("M", cc["M"], expected["M"]),
        ("L", cc["L"], expected["L"]),
        ("distinct_nct_in_M", cc["distinct_nct_in_M"], expected["distinct_nct_in_M"]),
        ("distinct_nct_in_L", cc["distinct_nct_in_L"], expected["distinct_nct_in_L"]),
        ("sens3_L_rows", sm["sens3_L_rows"], expected["sens3_L_rows"]),
        ("sens3_L_ncts", sm["sens3_L_ncts"], expected["sens3_L_ncts"]),
        ("sens4_L_rows", sm["sens4_L_rows"], expected["sens4_L_rows"]),
        ("sens4_L_ncts", sm["sens4_L_ncts"], expected["sens4_L_ncts"]),
    ]
    mismatches = [x for x in repro_pairs if x[1] != x[2]]
    if mismatches:
        print(f"FATAL: Sealed cohort reproduction mismatch: {mismatches}", file=sys.stderr)
        return 3

    analysis_res = analyze_extracted_cohort(extracted, manifest_meta=v["manifest_meta"])
    receipts = write_outputs(analysis_res, out_dir=OUT_DIR, large_out_dir=LARGE_OUT_DIR)
    curr_mb, peak_mb = check_memory_guard()
    peak_total = max(extracted["peak_rss_mb"], curr_mb, peak_mb)
    t_end = _la_now_iso()

    summary = {
        "status": "OK",
        "started_la": t_start,
        "finished_la": t_end,
        "peak_rss_mb": round(peak_total, 2),
        "M": cc["M"],
        "L": cc["L"],
        "N": analysis_res["primary"]["N"],
        "G_ncts": analysis_res["primary"]["G_ncts"],
        "D": analysis_res["primary"]["D"],
        "D_A": analysis_res["primary"]["D_A"],
        "D_B": analysis_res["primary"]["D_B"],
        "C": analysis_res["primary"]["C"],
        "U": analysis_res["primary"]["U"],
        "q_hat": analysis_res["primary"]["prop_D"],
        "se": analysis_res["primary"]["inference"]["se"],
        "ci_95": analysis_res["primary"]["inference"]["ci_95"],
        "threshold_decision": analysis_res["primary"]["inference"]["threshold_decision"],
        "receipts": receipts,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
