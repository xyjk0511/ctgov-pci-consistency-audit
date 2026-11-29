# -*- coding: utf-8 -*-
"""
Pre-numerical verification entrypoint:
1. Verifies all hashes in prereg_seal.json and raw ZIP against SOURCE_MANIFEST.json.
2. Reproduces sealed M=7,096, L=7,087, distinct NCTs in L=3,155 (plus Sens3/Sens4)
   using streaming metadata/lexical filtering ONLY (ZERO numerical conversion).
"""
from __future__ import annotations

import json
import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from analysis.pipeline import (  # noqa: E402
    extract_cohort_streaming,
    iter_zip_studies,
    set_low_priority,
    verify_seal_and_inputs,
)


def main() -> int:
    set_low_priority()
    v = verify_seal_and_inputs(_REPO_ROOT)
    if not v["all_ok"]:
        print("FATAL: Seal or input hash verification FAILED!", file=sys.stderr)
        print(json.dumps(v["sealed_checks_failed"], indent=2, ensure_ascii=False), file=sys.stderr)
        print(json.dumps(v["manifest_meta"], indent=2, ensure_ascii=False), file=sys.stderr)
        return 2

    zip_path = v["manifest_meta"]["zip_path"]
    expected = v["preseal_counts_gate_summary"]

    extracted = extract_cohort_streaming(
        lambda: iter_zip_studies(zip_path),
        collect_candidates=False,
        progress_every=50000,
    )
    cc = extracted["cohort_counts"]
    sm = extracted["sensitivities_metadata"]

    repro_checks = {
        "M": (cc["M"], expected["M"]),
        "L": (cc["L"], expected["L"]),
        "distinct_nct_in_M": (cc["distinct_nct_in_M"], expected["distinct_nct_in_M"]),
        "distinct_nct_in_L": (cc["distinct_nct_in_L"], expected["distinct_nct_in_L"]),
        "sens3_L_rows": (sm["sens3_L_rows"], expected["sens3_L_rows"]),
        "sens3_L_ncts": (sm["sens3_L_ncts"], expected["sens3_L_ncts"]),
        "sens4_L_rows": (sm["sens4_L_rows"], expected["sens4_L_rows"]),
        "sens4_L_ncts": (sm["sens4_L_ncts"], expected["sens4_L_ncts"]),
    }
    all_match = all(actual == exp for actual, exp in repro_checks.values())

    report = {
        "seal_and_zip_hashes_ok": v["all_ok"],
        "sealed_checks_passed": v["sealed_checks_passed"],
        "sealed_checks_total": v["sealed_checks_total"],
        "zip_sha256_actual": v["manifest_meta"]["zip_sha256_actual"],
        "repro_all_match": all_match,
        "repro_checks": {
            k: {"actual": a, "expected": e, "match": a == e}
            for k, (a, e) in repro_checks.items()
        },
        "stage_counts": [
            cc["primary_analyses"],
            cc["superiority_primary"],
            cc["recognized_param"],
            cc["two_sided_95"],
            cc["two_valid_groups"],
            cc["method_ok"],
        ],
        "peak_rss_mb": round(extracted["peak_rss_mb"], 2),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if all_match else 1


if __name__ == "__main__":
    sys.exit(main())
