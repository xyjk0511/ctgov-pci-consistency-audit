# -*- coding: utf-8 -*-
"""
Streaming cohort extraction, pre-seal reproduction, and post-seal formal
analysis pipeline for M39 (PREREG.md §2–§9).

Imports frozen rules from preseal/preseal_counts.py without modifying preseal/.
Strictly separates metadata/lexical extraction from post-seal numerical audit.
"""
from __future__ import annotations

import collections
import csv
import ctypes
import datetime
import gc
import hashlib
import json
import os
import sys
import zipfile
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import numpy as np

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PRESEAL_DIR = os.path.join(_REPO_ROOT, "preseal")
if _PRESEAL_DIR not in sys.path:
    sys.path.insert(0, _PRESEAL_DIR)

import preseal_counts as pc  # noqa: E402
from analysis.numeric_engine import evaluate_analysis_numerical  # noqa: E402
from analysis.stats_engine import (  # noqa: E402
    compute_clustered_proportion,
    compute_equal_nct_weighted,
)

AUDIT_SEED_PREFIX = "M39-v2-audit-20261128"
AUDIT_SAMPLE_PER_STRATUM = 50
MEMORY_LIMIT_MB = 3072.0  # 3 GB hard cap per task resource rule

POSTSEAL_REASONS = (
    "p_out_of_domain",
    "empty_p_set",
    "ratio_out_of_domain",
    "infeasible_ci",
)


def set_low_priority() -> bool:
    """Set Windows process priority to BELOW_NORMAL_PRIORITY_CLASS (0x4000)."""
    if os.name != "nt":
        return False
    try:
        BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.SetPriorityClass.restype = ctypes.c_int
        handle = kernel32.GetCurrentProcess()
        return bool(kernel32.SetPriorityClass(handle, BELOW_NORMAL_PRIORITY_CLASS))
    except Exception:
        return False


def get_memory_mb() -> Tuple[float, float]:
    """Return (current_rss_mb, peak_rss_mb) on Windows, or (0.0, 0.0) if unavailable."""
    if os.name != "nt":
        return (0.0, 0.0)
    try:
        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_uint32),
                ("PageFaultCount", ctypes.c_uint32),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
        kernel32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
            ctypes.c_uint32,
        ]
        psapi.GetProcessMemoryInfo.restype = ctypes.c_int
        handle = kernel32.GetCurrentProcess()
        ok = psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb)
        if ok:
            return (
                counters.WorkingSetSize / (1024.0 * 1024.0),
                counters.PeakWorkingSetSize / (1024.0 * 1024.0),
            )
    except Exception:
        pass
    return (0.0, 0.0)


def check_memory_guard(limit_mb: float = MEMORY_LIMIT_MB) -> Tuple[float, float]:
    curr_mb, peak_mb = get_memory_mb()
    if curr_mb > limit_mb:
        raise MemoryError(
            f"Process RSS {curr_mb:.1f} MB exceeded safety limit {limit_mb:.1f} MB; aborting."
        )
    return curr_mb, peak_mb


def sha256_file_stream(path: str, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def verify_seal_and_inputs(work_dir: str) -> Dict[str, Any]:
    """
    Verify all file hashes listed in prereg_seal.json and verify the raw ZIP
    against SOURCE_MANIFEST.json (without loading full member list into memory
    more than necessary).
    """
    seal_path = os.path.join(work_dir, "prereg_seal.json")
    with open(seal_path, "r", encoding="utf-8") as f:
        seal = json.load(f)
    data_root = seal["data_root"]

    def _resolve(key_path: str) -> str:
        if key_path.startswith("<DATA_ROOT>/"):
            return os.path.join(data_root, key_path[len("<DATA_ROOT>/"):])
        if key_path.startswith("<WORK>/"):
            return os.path.join(work_dir, key_path[len("<WORK>/"):])
        return os.path.join(work_dir, key_path)

    targets: List[Tuple[str, str, str]] = [
        ("PREREG.md", _resolve(seal["prereg_file"]), seal["prereg_sha256"]),
        ("PREREG_DRAFT_PRO_v2.md", _resolve("PREREG_DRAFT_PRO_v2.md"), seal["prereg_draft_v2_sha256"]),
        ("PREREG_MERGE_MAP.md", _resolve("PREREG_MERGE_MAP.md"), seal["prereg_merge_map_sha256"]),
        ("DEVIATIONS.md", _resolve(seal["deviations_log"]), seal["deviations_sha256"]),
        (seal["sealed_copy"], _resolve(seal["sealed_copy"]), seal["sealed_copy_sha256"]),
    ]
    for k, v in seal["code_sha256"].items():
        targets.append((k, _resolve(k), v))
    for k, v in seal["tests_sha256"].items():
        targets.append((k, _resolve(k), v))
    for k, v in seal["data_artifacts_sha256"].items():
        targets.append((k, _resolve(k), v))
    for _, v in seal["synthetic_validation"].items():
        targets.append((v["log"], _resolve(v["log"]), v["sha256"]))
    for k, v in seal["round_reports_sha256"].items():
        targets.append((k, _resolve(k), v))

    results = []
    all_ok = True
    for label, path, expected in targets:
        actual = sha256_file_stream(path) if os.path.exists(path) else None
        ok = actual == expected
        if not ok:
            all_ok = False
        results.append(
            {"label": label, "path": path, "expected": expected, "actual": actual, "ok": ok}
        )

    man_path = os.path.join(data_root, "bulk_r2", "SOURCE_MANIFEST.json")
    with open(man_path, "r", encoding="utf-8") as f:
        man = json.load(f)
    src = man["source"]
    zip_path = os.path.join(data_root, "bulk_r2", os.path.basename(src["zip_file"]))
    zip_sha_actual = sha256_file_stream(zip_path)
    zip_bytes_actual = os.path.getsize(zip_path)
    zip_ok = (
        zip_sha_actual == src["zip_sha256"]
        and zip_bytes_actual == src["zip_bytes"]
        and bool(man["acceptance"]["all_pass"])
    )
    if not zip_ok:
        all_ok = False

    manifest_meta = {
        "manifest_path": man_path,
        "manifest_sha256_field": man.get("manifest_sha256"),
        "manifest_file_sha256": sha256_file_stream(man_path),
        "zip_path": zip_path,
        "zip_bytes_expected": src["zip_bytes"],
        "zip_bytes_actual": zip_bytes_actual,
        "zip_sha256_expected": src["zip_sha256"],
        "zip_sha256_actual": zip_sha_actual,
        "zip_ok": zip_ok,
        "n_members": src["n_members"],
        "unique_valid_nct": src["unique_valid_nct"],
        "timing": man.get("timing"),
        "version_check": man.get("version_check"),
        "acceptance_all_pass": bool(man["acceptance"]["all_pass"]),
    }
    del man  # free 119 MB manifest object immediately
    gc.collect()

    preseal_counts_path = os.path.join(data_root, "bulk_r2", "PRESEAL_COUNTS.json")
    with open(preseal_counts_path, "r", encoding="utf-8") as f:
        preseal_counts = json.load(f)

    return {
        "all_ok": all_ok,
        "sealed_checks_total": len(results),
        "sealed_checks_passed": sum(1 for r in results if r["ok"]),
        "sealed_checks_failed": [r for r in results if not r["ok"]],
        "sealed_checks": results,
        "manifest_meta": manifest_meta,
        "preseal_counts_path": preseal_counts_path,
        "preseal_counts_gate_summary": {
            "M": preseal_counts["cohort_counts"]["M"],
            "L": preseal_counts["cohort_counts"]["L"],
            "distinct_nct_in_M": preseal_counts["cohort_counts"]["distinct_nct_in_M"],
            "distinct_nct_in_L": preseal_counts["cohort_counts"]["distinct_nct_in_L"],
            "sens3_L_rows": preseal_counts["sensitivities_metadata"]["sens3_ttest_2sided_L_rows"],
            "sens3_L_ncts": preseal_counts["sensitivities_metadata"]["sens3_ttest_2sided_L_ncts"],
            "sens4_L_rows": preseal_counts["sensitivities_metadata"]["sens4_superiority_or_other_L_rows"],
            "sens4_L_ncts": preseal_counts["sensitivities_metadata"]["sens4_superiority_or_other_L_ncts"],
        },
    }


def iter_zip_studies(zip_path: str) -> Iterable[Tuple[Optional[dict], str]]:
    """Stream study JSON objects one member at a time from bulk ZIP."""
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            raw = zf.read(info)
            try:
                yield json.loads(raw), info.filename
            except Exception:
                yield None, info.filename


def _extract_cohort_pass(
    iter_factory: Callable[[], Iterable[Tuple[Optional[dict], str]]],
    *,
    skip_conflict_ncts: Optional[set] = None,
    collect_candidates: bool = True,
    progress_every: int = 50000,
) -> Dict[str, Any]:
    """
    Single streaming pass over studies performing ONLY §4/§9 metadata + lexical
    filtering (ZERO numerical conversion of the four outcome fields).
    """
    skip_conflict_ncts = skip_conflict_ncts or set()
    nct_digest: Dict[str, Optional[bytes]] = {}
    conflict_ncts: set = set(skip_conflict_ncts)

    studies_total = 0
    studies_with_results = 0
    parse_errors = 0
    nct_bad_format = 0
    dup_exact = 0
    dup_conflict = 0
    ogroup_dup_n = 0
    excluded_structural = collections.Counter()

    counts = collections.Counter()
    flow_first_fail = collections.Counter()
    flow_all_reasons = collections.Counter()
    stage_ncts: Dict[str, set] = collections.defaultdict(set)

    # Per-family pre-seal flow (PRIMARY -> M -> L)
    fam_flow: Dict[str, collections.Counter] = {
        fam: collections.Counter() for fam in pc.FAMILIES
    }

    sens3_meta = {"M_rows": 0, "L_rows": 0, "M_ncts": set(), "L_ncts": set()}
    sens4_meta = {"M_rows": 0, "L_rows": 0, "M_ncts": set(), "L_ncts": set()}

    candidates: List[Dict[str, Any]] = []
    peak_rss_seen = 0.0

    for idx_rec, (st, _member_name) in enumerate(iter_factory(), start=1):
        if progress_every and idx_rec % progress_every == 0:
            curr_mb, peak_mb = check_memory_guard()
            peak_rss_seen = max(peak_rss_seen, curr_mb, peak_mb)

        if st is None:
            parse_errors += 1
            continue

        ps = st.get("protocolSection") or {}
        nct = (ps.get("identificationModule") or {}).get("nctId")
        if not (isinstance(nct, str) and pc.NCT_RE.match(nct)):
            nct_bad_format += 1
            excluded_structural["bad_nct_format"] += 1
            continue

        if nct in skip_conflict_ncts:
            excluded_structural["dup_conflict"] += 1
            continue

        canon_digest = hashlib.sha256(
            json.dumps(st, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).digest()

        if nct in nct_digest:
            if nct_digest[nct] is None:
                continue
            if canon_digest == nct_digest[nct]:
                dup_exact += 1
                continue
            nct_digest[nct] = None
            conflict_ncts.add(nct)
            dup_conflict += 1
            continue

        nct_digest[nct] = canon_digest
        studies_total += 1

        rs = st.get("resultsSection") or {}
        oms = (rs.get("outcomeMeasuresModule") or {}).get("outcomeMeasures") or []
        if oms:
            studies_with_results += 1

        sp_raw = (
            ((ps.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name")
        )
        sp_present = pc.missing_state(sp_raw) == "present"
        sponsor_key = ("named", pc.norm_sponsor(sp_raw)) if sp_present else ("missing", nct)

        for i_om, o in enumerate(oms):
            counts["outcome_measures_total"] += 1
            gids = [g.get("id") for g in (o.get("groups") or []) if isinstance(g, dict)]
            if len(gids) != len(set(gids)):
                ogroup_dup_n += 1
                excluded_structural["outcome_dup_group_defs"] += 1
                continue
            otype = o.get("type")
            for j_an, a in enumerate(o.get("analyses") or []):
                counts["analysis_objects_total"] += 1
                stage_ncts["has_analysis"].add(nct)
                if otype != "PRIMARY":
                    flow_first_fail["not_primary"] += 1
                    flow_all_reasons["not_primary"] += 1
                    continue

                counts["primary_analyses"] += 1
                stage_ncts["primary"].add(nct)

                # Primary cohort filter (exact reuse of preseal_counts.stage_reasons)
                passed, reasons, fam, mnorm, ms = pc.stage_reasons(a, gids, "primary")

                if not passed:
                    for r in reasons:
                        flow_all_reasons[r] += 1
                    flow_first_fail[reasons[0]] += 1
                    first_fail = min(pc._REASON_STAGE[r] for r in reasons)
                    stages_passed = first_fail
                else:
                    stages_passed = 6

                if stages_passed >= 1:
                    counts["superiority_primary"] += 1
                    stage_ncts["superiority"].add(nct)
                if stages_passed >= 2:
                    counts["recognized_param"] += 1
                    stage_ncts["param"].add(nct)
                if stages_passed >= 3:
                    counts["two_sided_95"] += 1
                    stage_ncts["sided95"].add(nct)
                if stages_passed >= 4:
                    counts["two_valid_groups"] += 1
                    stage_ncts["groups"].add(nct)
                if stages_passed >= 5:
                    counts["method_ok"] += 1
                    stage_ncts["method"].add(nct)

                # Per-family flow tracking (for mapped PRIMARY analyses)
                if fam is not None:
                    ff = fam_flow[fam]
                    ff["primary_mapped"] += 1
                    if stages_passed >= 2:
                        ff["superiority_and_param"] += 1
                    if stages_passed >= 3:
                        ff["two_sided_95"] += 1
                    if stages_passed >= 4:
                        ff["two_valid_groups"] += 1
                    if stages_passed >= 5:
                        ff["method_ok"] += 1
                    if not passed and reasons[0] == "numfield_missing_or_unavailable":
                        ff["excluded_missing_or_unavailable"] += 1

                in_primary_L = False
                in_sens3_L = False
                if passed:
                    counts["M_objects"] += 1
                    stage_ncts["M"].add(nct)
                    fam_flow[fam]["M"] += 1

                    is_s3 = mnorm == "t test, 2 sided" and fam in (
                        "mean_difference_final",
                        "mean_difference_net",
                    )
                    if is_s3:
                        sens3_meta["M_rows"] += 1
                        sens3_meta["M_ncts"].add(nct)

                    lex_ok = all(
                        pc.lex_state(f, a.get(f)) == "supported" for f in pc.NUM_FIELDS
                    )
                    if not lex_ok:
                        flow_first_fail["lexical_unsupported"] += 1
                        flow_all_reasons["lexical_unsupported"] += 1
                        fam_flow[fam]["excluded_lexical_unsupported"] += 1
                    else:
                        in_primary_L = True
                        counts["L_objects"] += 1
                        stage_ncts["L"].add(nct)
                        fam_flow[fam]["L"] += 1
                        if is_s3:
                            in_sens3_L = True
                            sens3_meta["L_rows"] += 1
                            sens3_meta["L_ncts"].add(nct)

                # Sensitivity 4 (superiority-or-other)
                passed_s4, _r4, fam_s4, mnorm_s4, _ms4 = pc.stage_reasons(a, gids, "soo")
                in_sens4_L = False
                if passed_s4:
                    sens4_meta["M_rows"] += 1
                    sens4_meta["M_ncts"].add(nct)
                    if all(
                        pc.lex_state(f, a.get(f)) == "supported" for f in pc.NUM_FIELDS
                    ):
                        in_sens4_L = True
                        sens4_meta["L_rows"] += 1
                        sens4_meta["L_ncts"].add(nct)

                if collect_candidates and (in_primary_L or in_sens4_L):
                    rec = {
                        "nctId": nct,
                        "outcome_index_i": i_om,
                        "analysis_index_j": j_an,
                        "family": fam_s4 if fam is None else fam,
                        "method_norm": mnorm_s4 if mnorm is None else mnorm,
                        "paramValue_raw": a.get("paramValue"),
                        "ciLowerLimit_raw": a.get("ciLowerLimit"),
                        "ciUpperLimit_raw": a.get("ciUpperLimit"),
                        "pValue_raw": a.get("pValue"),
                        "sponsor_key": sponsor_key,
                        "sponsor_present": sp_present,
                        "in_primary_L": in_primary_L,
                        "in_sens3_L": in_sens3_L,
                        "in_sens4_L": in_sens4_L,
                    }
                    if in_primary_L:
                        rec["audit_raw"] = {
                            "paramType_raw": a.get("paramType"),
                            "statisticalMethod_raw": a.get("statisticalMethod"),
                            "nonInferiorityType": a.get("nonInferiorityType"),
                            "testedNonInferiority": a.get("testedNonInferiority"),
                            "ciNumSides": a.get("ciNumSides"),
                            "ciPctValue": a.get("ciPctValue"),
                            "groupIds_json": json.dumps(a.get("groupIds"), ensure_ascii=False),
                            "groupDescription": a.get("groupDescription"),
                            "pValueComment": a.get("pValueComment"),
                            "statisticalComment": a.get("statisticalComment"),
                            "estimateComment": a.get("estimateComment"),
                            "nonInferiorityComment": a.get("nonInferiorityComment"),
                            "otherAnalysisDescription": a.get("otherAnalysisDescription"),
                        }
                    candidates.append(rec)

    curr_mb, peak_mb = check_memory_guard()
    peak_rss_seen = max(peak_rss_seen, curr_mb, peak_mb)

    M = counts["M_objects"]
    L = counts["L_objects"]
    return {
        "conflict_ncts": conflict_ncts,
        "dup_conflict": dup_conflict,
        "dup_exact": dup_exact,
        "parse_errors": parse_errors,
        "nct_bad_format": nct_bad_format,
        "ogroup_dup_n": ogroup_dup_n,
        "studies_total": studies_total,
        "studies_with_results": studies_with_results,
        "unique_valid_nct": sum(1 for v in nct_digest.values() if v is not None),
        "excluded_structural": dict(excluded_structural),
        "cohort_counts": {
            "analysis_objects_total": counts["analysis_objects_total"],
            "primary_analyses": counts["primary_analyses"],
            "superiority_primary": counts["superiority_primary"],
            "recognized_param": counts["recognized_param"],
            "two_sided_95": counts["two_sided_95"],
            "two_valid_groups": counts["two_valid_groups"],
            "method_ok": counts["method_ok"],
            "M": M,
            "L": L,
            "distinct_nct_in_M": len(stage_ncts["M"]),
            "distinct_nct_in_L": len(stage_ncts["L"]),
            "M_minus_L": M - L,
            "M_minus_L_over_M": (M - L) / M if M else None,
        },
        "stage_distinct_nct": {k: len(v) for k, v in stage_ncts.items()},
        "cohort_flow_first_fail": dict(flow_first_fail),
        "cohort_flow_all_reasons": dict(flow_all_reasons),
        "family_preseal_flow": {fam: dict(c) for fam, c in fam_flow.items()},
        "sensitivities_metadata": {
            "sens3_M_rows": sens3_meta["M_rows"],
            "sens3_M_ncts": len(sens3_meta["M_ncts"]),
            "sens3_L_rows": sens3_meta["L_rows"],
            "sens3_L_ncts": len(sens3_meta["L_ncts"]),
            "sens4_M_rows": sens4_meta["M_rows"],
            "sens4_M_ncts": len(sens4_meta["M_ncts"]),
            "sens4_L_rows": sens4_meta["L_rows"],
            "sens4_L_ncts": len(sens4_meta["L_ncts"]),
        },
        "candidates": candidates,
        "peak_rss_mb": peak_rss_seen,
    }


def extract_cohort_streaming(
    iter_factory: Callable[[], Iterable[Tuple[Optional[dict], str]]],
    *,
    collect_candidates: bool = True,
    progress_every: int = 50000,
) -> Dict[str, Any]:
    """
    Order-invariant streaming extraction. Runs in ONE pass when dup_conflict == 0;
    if any transport conflict NCT is discovered, runs a clean second pass excluding
    those conflict NCTs so all counters match preseal_counts.py identically.
    """
    res = _extract_cohort_pass(
        iter_factory,
        skip_conflict_ncts=None,
        collect_candidates=collect_candidates,
        progress_every=progress_every,
    )
    if res["dup_conflict"] > 0:
        conflict_set = res["conflict_ncts"]
        dup_conflict_n = res["dup_conflict"]
        res = _extract_cohort_pass(
            iter_factory,
            skip_conflict_ncts=conflict_set,
            collect_candidates=collect_candidates,
            progress_every=progress_every,
        )
        res["dup_conflict"] = dup_conflict_n
    # Sort candidates deterministically by (nctId, i, j) so downstream order is invariant
    if collect_candidates:
        res["candidates"].sort(
            key=lambda r: (r["nctId"], r["outcome_index_i"], r["analysis_index_j"])
        )
    res.pop("conflict_ncts", None)
    return res


def _summarize_subset(
    rows_eval: List[Tuple[Dict[str, Any], Any]],
    *,
    cluster_key_fn: Callable[[Dict[str, Any]], Any] = lambda r: r["nctId"],
) -> Dict[str, Any]:
    """Summarize D/A/B/C/U, compatible range, and clustered proportion CI for a cohort N."""
    N = len(rows_eval)
    D_A = sum(1 for _, ev in rows_eval if ev.primary_state == "A")
    D_B = sum(1 for _, ev in rows_eval if ev.primary_state == "B")
    D = D_A + D_B
    C = sum(1 for _, ev in rows_eval if ev.primary_state == "C")
    U = sum(1 for _, ev in rows_eval if ev.primary_state == "U")
    assert D + C + U == N

    cluster_dn: Dict[Any, List[int]] = {}
    ncts = set()
    for r, ev in rows_eval:
        ncts.add(r["nctId"])
        ck = cluster_key_fn(r)
        pair = cluster_dn.setdefault(ck, [0, 0])
        pair[1] += 1
        if ev.primary_state in ("A", "B"):
            pair[0] += 1

    stats = compute_clustered_proportion({k: (v[0], v[1]) for k, v in cluster_dn.items()})
    compat_range = [D / N, (D + U) / N] if N > 0 else None

    return {
        "N": N,
        "G_ncts": len(ncts),
        "G_clusters": len(cluster_dn),
        "D": D,
        "D_A": D_A,
        "D_B": D_B,
        "C": C,
        "U": U,
        "prop_D": (D / N) if N > 0 else None,
        "prop_D_A": (D_A / N) if N > 0 else None,
        "prop_D_B": (D_B / N) if N > 0 else None,
        "prop_C": (C / N) if N > 0 else None,
        "prop_U": (U / N) if N > 0 else None,
        "compatible_range": compat_range,
        "inference": stats,
    }


def audit_sort_hash(nct_id: str, i: int, j: int) -> str:
    payload = f"{AUDIT_SEED_PREFIX}|{nct_id}|{i}|{j}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def select_audit_sample(
    primary_N_rows: List[Tuple[Dict[str, Any], Any]],
    per_stratum: int = AUDIT_SAMPLE_PER_STRATUM,
) -> Dict[str, List[Dict[str, Any]]]:
    """PREREG §8 stratified deterministic sampling: A, B, C, U each min(50, stratum size)."""
    strata: Dict[str, List[Tuple[str, Dict[str, Any]]]] = {
        "A": [],
        "B": [],
        "C": [],
        "U": [],
    }
    for r, ev in primary_N_rows:
        st = ev.primary_state
        h = audit_sort_hash(r["nctId"], r["outcome_index_i"], r["analysis_index_j"])
        strata[st].append((h, r))

    out: Dict[str, List[Dict[str, Any]]] = {}
    for st in ("A", "B", "C", "U"):
        strata[st].sort(key=lambda x: x[0])
        selected = []
        for rank, (h, r) in enumerate(strata[st][:per_stratum], start=1):
            raw = r.get("audit_raw") or {}
            selected.append(
                {
                    "stratum": st,
                    "rank_in_stratum": rank,
                    "audit_sha256": h,
                    "nctId": r["nctId"],
                    "outcome_index_i": r["outcome_index_i"],
                    "analysis_index_j": r["analysis_index_j"],
                    "paramType_raw": raw.get("paramType_raw"),
                    "param_family": r["family"],
                    "statisticalMethod_raw": raw.get("statisticalMethod_raw"),
                    "nonInferiorityType": raw.get("nonInferiorityType"),
                    "testedNonInferiority": raw.get("testedNonInferiority"),
                    "ciNumSides": raw.get("ciNumSides"),
                    "ciPctValue": raw.get("ciPctValue"),
                    "groupIds_json": raw.get("groupIds_json"),
                    "paramValue_raw": r["paramValue_raw"],
                    "ciLowerLimit_raw": r["ciLowerLimit_raw"],
                    "ciUpperLimit_raw": r["ciUpperLimit_raw"],
                    "pValue_raw": r["pValue_raw"],
                    "groupDescription": raw.get("groupDescription"),
                    "pValueComment": raw.get("pValueComment"),
                    "statisticalComment": raw.get("statisticalComment"),
                    "estimateComment": raw.get("estimateComment"),
                    "nonInferiorityComment": raw.get("nonInferiorityComment"),
                    "otherAnalysisDescription": raw.get("otherAnalysisDescription"),
                }
            )
        out[st] = selected
    return out


def analyze_extracted_cohort(
    extracted: Dict[str, Any],
    *,
    manifest_meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Run full PREREG §2, §5, §6, §7, §8 post-seal numerical audit on an extracted
    cohort (works identically on synthetic cohorts and the frozen real dataset).
    """
    candidates = extracted["candidates"]

    primary_L_records = [r for r in candidates if r["in_primary_L"]]
    sens4_L_records = [r for r in candidates if r["in_sens4_L"]]

    # ---- Primary cohort: evaluate L -> N ----
    primary_evals: List[Tuple[Dict[str, Any], Any]] = []
    primary_N_rows: List[Tuple[Dict[str, Any], Any]] = []
    primary_excl_first = collections.Counter()
    primary_excl_all = collections.Counter()
    fam_excl_first = {f: collections.Counter() for f in pc.FAMILIES}
    fam_excl_all = {f: collections.Counter() for f in pc.FAMILIES}

    bare_zero_exact_in_L = 0
    bare_zero_exact_in_N = 0
    bare_zero_unit_in_N = 0

    for r in primary_L_records:
        ev = evaluate_analysis_numerical(
            r["family"],
            r["paramValue_raw"],
            r["ciLowerLimit_raw"],
            r["ciUpperLimit_raw"],
            r["pValue_raw"],
            truncation=False,
        )
        primary_evals.append((r, ev))
        if ev.bare_zero_p_exact:
            bare_zero_exact_in_L += 1
        if ev.in_N:
            primary_N_rows.append((r, ev))
            if ev.bare_zero_p_exact:
                bare_zero_exact_in_N += 1
            if ev.bare_zero_p_unit:
                bare_zero_unit_in_N += 1
        else:
            primary_excl_first[ev.exclusion_first_reason] += 1
            fam_excl_first[r["family"]][ev.exclusion_first_reason] += 1
            for reason in ev.exclusion_all_reasons:
                primary_excl_all[reason] += 1
                fam_excl_all[r["family"]][reason] += 1

    # Primary summary (§6)
    primary_summary = _summarize_subset(primary_N_rows, cluster_key_fn=lambda r: r["nctId"])
    primary_summary["L"] = len(primary_L_records)
    primary_summary["excluded_postseal_total"] = len(primary_L_records) - len(primary_N_rows)
    primary_summary["excluded_postseal_first_reason"] = {
        k: primary_excl_first.get(k, 0) for k in POSTSEAL_REASONS
    }
    primary_summary["excluded_postseal_all_reasons"] = {
        k: primary_excl_all.get(k, 0) for k in POSTSEAL_REASONS
    }
    primary_summary["bare_zero_p_exact_in_L"] = bare_zero_exact_in_L
    primary_summary["bare_zero_p_exact_in_N"] = bare_zero_exact_in_N
    primary_summary["bare_zero_p_unit_in_N"] = bare_zero_unit_in_N

    # ---- Secondary Question 1: directions A & B + 7 parameter families ----
    dir_A_clusters: Dict[str, List[int]] = {}
    dir_B_clusters: Dict[str, List[int]] = {}
    for r, ev in primary_N_rows:
        nct = r["nctId"]
        pa = dir_A_clusters.setdefault(nct, [0, 0])
        pa[1] += 1
        if ev.primary_state == "A":
            pa[0] += 1
        pb = dir_B_clusters.setdefault(nct, [0, 0])
        pb[1] += 1
        if ev.primary_state == "B":
            pb[0] += 1

    sec1_dir_A = compute_clustered_proportion({k: (v[0], v[1]) for k, v in dir_A_clusters.items()})
    sec1_dir_B = compute_clustered_proportion({k: (v[0], v[1]) for k, v in dir_B_clusters.items()})

    by_family: Dict[str, Any] = {}
    for fam in pc.FAMILIES:
        fam_rows = [(r, ev) for r, ev in primary_N_rows if r["family"] == fam]
        fs = _summarize_subset(fam_rows, cluster_key_fn=lambda r: r["nctId"])
        pre_f = extracted["family_preseal_flow"].get(fam, {})
        L_fam = pre_f.get("L", 0)
        fs["preseal_flow"] = {
            "primary_mapped": pre_f.get("primary_mapped", 0),
            "superiority_and_param": pre_f.get("superiority_and_param", 0),
            "two_sided_95": pre_f.get("two_sided_95", 0),
            "two_valid_groups": pre_f.get("two_valid_groups", 0),
            "method_ok": pre_f.get("method_ok", 0),
            "excluded_missing_or_unavailable": pre_f.get("excluded_missing_or_unavailable", 0),
            "M": pre_f.get("M", 0),
            "excluded_lexical_unsupported": pre_f.get("excluded_lexical_unsupported", 0),
            "L": L_fam,
        }
        fs["postseal_exclusions"] = {
            "total": L_fam - fs["N"],
            "first_reason": {k: fam_excl_first[fam].get(k, 0) for k in POSTSEAL_REASONS},
            "all_reasons": {k: fam_excl_all[fam].get(k, 0) for k in POSTSEAL_REASONS},
        }
        by_family[fam] = fs

    secondary_1 = {
        "direction_A": {
            "count": primary_summary["D_A"],
            "N": primary_summary["N"],
            "proportion": primary_summary["prop_D_A"],
            "inference": sec1_dir_A,
        },
        "direction_B": {
            "count": primary_summary["D_B"],
            "N": primary_summary["N"],
            "proportion": primary_summary["prop_D_B"],
            "inference": sec1_dir_B,
        },
        "by_parameter_family": by_family,
    }

    # ---- Secondary Question 2: Point estimate outside every compatible CI ----
    outside_clusters: Dict[str, List[int]] = {}
    outside_total = 0
    for r, ev in primary_N_rows:
        nct = r["nctId"]
        pair = outside_clusters.setdefault(nct, [0, 0])
        pair[1] += 1
        if ev.point_outside_ci:
            pair[0] += 1
            outside_total += 1
    sec2_inf = compute_clustered_proportion({k: (v[0], v[1]) for k, v in outside_clusters.items()})
    secondary_2 = {
        "count_outside": outside_total,
        "N": primary_summary["N"],
        "G_ncts": primary_summary["G_ncts"],
        "proportion": (outside_total / primary_summary["N"]) if primary_summary["N"] > 0 else None,
        "inference": sec2_inf,
    }

    # ---- Secondary Question 3: NCT-level any-flag proportion & per-NCT volume ----
    nct_du_n: Dict[str, List[int]] = {}
    for r, ev in primary_N_rows:
        nct = r["nctId"]
        triple = nct_du_n.setdefault(nct, [0, 0, 0])  # [d_g, u_g, n_g]
        triple[2] += 1
        if ev.primary_state in ("A", "B"):
            triple[0] += 1
        elif ev.primary_state == "U":
            triple[1] += 1

    nct_any_flag_clusters = {
        nct: (1 if triple[0] >= 1 else 0, 1) for nct, triple in nct_du_n.items()
    }
    sec3_inf = compute_clustered_proportion(nct_any_flag_clusters)
    n_g_list = sorted(triple[2] for triple in nct_du_n.values())
    if n_g_list:
        arr = np.array(n_g_list, dtype=float)
        vol_dist = {
            "G_ncts": len(n_g_list),
            "min": int(n_g_list[0]),
            "p25": float(np.percentile(arr, 25)),
            "median": float(np.percentile(arr, 50)),
            "p75": float(np.percentile(arr, 75)),
            "p90": float(np.percentile(arr, 90)),
            "p95": float(np.percentile(arr, 95)),
            "p99": float(np.percentile(arr, 99)),
            "max": int(n_g_list[-1]),
            "mean": float(np.mean(arr)),
            "sd": float(np.std(arr, ddof=1)) if len(n_g_list) >= 2 else 0.0,
            "histogram": {str(k): int(v) for k, v in sorted(collections.Counter(n_g_list).items())},
        }
    else:
        vol_dist = {"G_ncts": 0}

    secondary_3 = {
        "ncts_with_any_flag": sum(v[0] for v in nct_any_flag_clusters.values()),
        "G_ncts": len(nct_du_n),
        "proportion": sec3_inf["q_hat"],
        "inference": sec3_inf,
        "analyses_per_nct_distribution": vol_dist,
    }

    # ---- Sensitivity 1: Display truncation [x-h, x+h] on UNCHANGED primary N ----
    s1_rows: List[Tuple[Dict[str, Any], Any]] = []
    s1_state_by_key: Dict[Tuple[str, int, int], str] = {}
    for r, _ev_prim in primary_N_rows:
        ev_s1 = evaluate_analysis_numerical(
            r["family"],
            r["paramValue_raw"],
            r["ciLowerLimit_raw"],
            r["ciUpperLimit_raw"],
            r["pValue_raw"],
            truncation=True,
        )
        assert ev_s1.in_N, "Widening bands on primary N cannot drop any object from N"
        s1_rows.append((r, ev_s1))
        s1_state_by_key[(r["nctId"], r["outcome_index_i"], r["analysis_index_j"])] = ev_s1.primary_state
    sens_1 = _summarize_subset(s1_rows, cluster_key_fn=lambda r: r["nctId"])

    # ---- Sensitivity 2: Recorded lead-sponsor-name clustering on UNCHANGED primary N ----
    sens_2 = _summarize_subset(primary_N_rows, cluster_key_fn=lambda r: r["sponsor_key"])
    named_ncts: Dict[str, set] = {}
    named_rows = collections.Counter()
    missing_sponsor_ncts = set()
    present_sponsor_ncts = set()
    for r, _ in primary_N_rows:
        tag, val = r["sponsor_key"]
        if tag == "named":
            named_rows[val] += 1
            named_ncts.setdefault(val, set()).add(r["nctId"])
            present_sponsor_ncts.add(r["nctId"])
        else:
            missing_sponsor_ncts.add(r["nctId"])

    prim_inf = primary_summary["inference"]
    s2_inf = sens_2["inference"]
    prim_dec = prim_inf["threshold_decision"]
    s2_dec = s2_inf["threshold_decision"]
    width_ratio = (
        (s2_inf["ci_width"] / prim_inf["ci_width"])
        if (s2_inf["ci_width"] is not None and prim_inf["ci_width"] not in (None, 0.0))
        else None
    )
    sens_2["sponsor_structure_in_N"] = {
        "K_total_sponsor_clusters": sens_2["G_clusters"],
        "distinct_normalized_names_in_N": len(named_rows),
        "ncts_with_missing_sponsor_in_N": len(missing_sponsor_ncts),
        "ncts_with_present_sponsor_in_N": len(present_sponsor_ncts),
        "rows_with_present_sponsor_in_N": sum(named_rows.values()),
        "rows_with_missing_sponsor_in_N": primary_summary["N"] - sum(named_rows.values()),
        "top_cluster_max_rows": max(named_rows.values()) if named_rows else 0,
        "top_cluster_max_ncts": max((len(s) for s in named_ncts.values()), default=0),
    }
    sens_2["comparison_with_primary_nct_clustering"] = {
        "primary_nct_ci_width": prim_inf["ci_width"],
        "sponsor_ci_width": s2_inf["ci_width"],
        "width_ratio_sponsor_over_nct": width_ratio,
        "primary_threshold_decision": prim_dec,
        "sponsor_threshold_decision": s2_dec,
        "threshold_decisions_agree": (prim_dec == s2_dec),
        "robust_to_sponsor_clustering": (prim_dec == s2_dec),
    }

    # ---- Sensitivity 3: Narrow two-sided t-test subset ----
    s3_L_count = sum(1 for r in primary_L_records if r["in_sens3_L"])
    s3_excl_first = collections.Counter()
    s3_N_rows: List[Tuple[Dict[str, Any], Any]] = []
    for r, ev in primary_evals:
        if not r["in_sens3_L"]:
            continue
        if ev.in_N:
            s3_N_rows.append((r, ev))
        else:
            s3_excl_first[ev.exclusion_first_reason] += 1
    sens_3 = _summarize_subset(s3_N_rows, cluster_key_fn=lambda r: r["nctId"])
    sens_3["M"] = extracted["sensitivities_metadata"]["sens3_M_rows"]
    sens_3["L"] = s3_L_count
    sens_3["excluded_postseal_total"] = s3_L_count - len(s3_N_rows)
    sens_3["excluded_postseal_first_reason"] = {
        k: s3_excl_first.get(k, 0) for k in POSTSEAL_REASONS
    }

    # ---- Sensitivity 4: Historical mixed hypothesis codes (superiority-or-other) ----
    s4_excl_first = collections.Counter()
    s4_excl_all = collections.Counter()
    s4_N_rows: List[Tuple[Dict[str, Any], Any]] = []
    for r in sens4_L_records:
        ev4 = evaluate_analysis_numerical(
            r["family"],
            r["paramValue_raw"],
            r["ciLowerLimit_raw"],
            r["ciUpperLimit_raw"],
            r["pValue_raw"],
            truncation=False,
        )
        if ev4.in_N:
            s4_N_rows.append((r, ev4))
        else:
            s4_excl_first[ev4.exclusion_first_reason] += 1
            for reason in ev4.exclusion_all_reasons:
                s4_excl_all[reason] += 1
    sens_4 = _summarize_subset(s4_N_rows, cluster_key_fn=lambda r: r["nctId"])
    sens_4["population_label"] = "superiority-or-other"
    sens_4["M"] = extracted["sensitivities_metadata"]["sens4_M_rows"]
    sens_4["L"] = len(sens4_L_records)
    sens_4["excluded_postseal_total"] = len(sens4_L_records) - len(s4_N_rows)
    sens_4["excluded_postseal_first_reason"] = {
        k: s4_excl_first.get(k, 0) for k in POSTSEAL_REASONS
    }
    sens_4["excluded_postseal_all_reasons"] = {
        k: s4_excl_all.get(k, 0) for k in POSTSEAL_REASONS
    }

    # ---- Sensitivity 5: Equal NCT weighting on unchanged primary N ----
    sens_5 = compute_equal_nct_weighted({k: (v[0], v[1], v[2]) for k, v in nct_du_n.items()})

    # ---- §8 Audit sample ----
    audit_sample = select_audit_sample(primary_N_rows, per_stratum=AUDIT_SAMPLE_PER_STRATUM)

    # ---- Row-level derived audit table rows (every object in primary L) ----
    audit_table_rows = []
    for r, ev in primary_evals:
        key = (r["nctId"], r["outcome_index_i"], r["analysis_index_j"])
        audit_table_rows.append(
            {
                "nctId": r["nctId"],
                "outcome_index_i": r["outcome_index_i"],
                "analysis_index_j": r["analysis_index_j"],
                "param_family": r["family"],
                "paramValue_raw": r["paramValue_raw"],
                "ciLowerLimit_raw": r["ciLowerLimit_raw"],
                "ciUpperLimit_raw": r["ciUpperLimit_raw"],
                "pValue_raw": r["pValue_raw"],
                "in_N": ev.in_N,
                "primary_state": ev.primary_state,
                "exclusion_first_reason": ev.exclusion_first_reason or "",
                "exclusion_all_reasons": ";".join(ev.exclusion_all_reasons),
                "p_class": ev.p_class or "",
                "ci_class": ev.ci_class or "",
                "point_outside_ci": "" if ev.point_outside_ci is None else str(ev.point_outside_ci),
                "s1_truncation_state": s1_state_by_key.get(key, ""),
            }
        )

    return {
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "manifest_meta": manifest_meta,
        "acquisition_repro": {
            "studies_total": extracted["studies_total"],
            "studies_with_results": extracted["studies_with_results"],
            "unique_valid_nct": extracted["unique_valid_nct"],
            "parse_errors": extracted["parse_errors"],
            "nct_bad_format": extracted["nct_bad_format"],
            "duplicate_exact_collapsed": extracted["dup_exact"],
            "duplicate_conflict": extracted["dup_conflict"],
            "outcomes_with_duplicate_group_defs": extracted["ogroup_dup_n"],
            "excluded_structural": extracted["excluded_structural"],
        },
        "cohort_flow": {
            "counts": extracted["cohort_counts"],
            "stage_distinct_nct": extracted["stage_distinct_nct"],
            "first_fail_preseal": extracted["cohort_flow_first_fail"],
            "all_reasons_preseal": extracted["cohort_flow_all_reasons"],
            "postseal_L_to_N": {
                "L": primary_summary["L"],
                "N": primary_summary["N"],
                "distinct_nct_in_N": primary_summary["G_ncts"],
                "excluded_total": primary_summary["excluded_postseal_total"],
                "first_reason": primary_summary["excluded_postseal_first_reason"],
                "all_reasons": primary_summary["excluded_postseal_all_reasons"],
            },
        },
        "primary": primary_summary,
        "secondary": {
            "q1_directions_and_families": secondary_1,
            "q2_point_outside_ci": secondary_2,
            "q3_study_level_any_flag": secondary_3,
        },
        "sensitivities": {
            "S1_display_truncation": sens_1,
            "S2_lead_sponsor_clustering": sens_2,
            "S3_ttest_2sided": sens_3,
            "S4_superiority_or_other": sens_4,
            "S5_equal_nct_weighting": sens_5,
        },
        "audit_sample_counts": {k: len(v) for k, v in audit_sample.items()},
        "_audit_sample_records": audit_sample,
        "_audit_table_rows": audit_table_rows,
    }


def write_outputs(
    analysis_result: Dict[str, Any],
    *,
    out_dir: str,
    large_out_dir: str,
) -> Dict[str, Any]:
    """Write RESULTS.json, RESULTS.md, AUDIT_SAMPLE.csv, AUDIT_TABLE.csv (G:), receipt."""
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(large_out_dir, exist_ok=True)

    audit_sample = analysis_result.pop("_audit_sample_records")
    audit_table_rows = analysis_result.pop("_audit_table_rows")

    # 1. Write large AUDIT_TABLE.csv to G:
    audit_table_path = os.path.join(large_out_dir, "AUDIT_TABLE.csv")
    at_fields = [
        "nctId",
        "outcome_index_i",
        "analysis_index_j",
        "param_family",
        "paramValue_raw",
        "ciLowerLimit_raw",
        "ciUpperLimit_raw",
        "pValue_raw",
        "in_N",
        "primary_state",
        "exclusion_first_reason",
        "exclusion_all_reasons",
        "p_class",
        "ci_class",
        "point_outside_ci",
        "s1_truncation_state",
    ]
    with open(audit_table_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=at_fields)
        w.writeheader()
        w.writerows(audit_table_rows)

    audit_table_sha = sha256_file_stream(audit_table_path)
    audit_table_bytes = os.path.getsize(audit_table_path)
    audit_table_receipt = {
        "file_path": audit_table_path,
        "row_count_excluding_header": len(audit_table_rows),
        "bytes": audit_table_bytes,
        "sha256": audit_table_sha,
    }
    receipt_path = os.path.join(out_dir, "AUDIT_TABLE_RECEIPT.json")
    with open(receipt_path, "w", encoding="utf-8") as f:
        json.dump(audit_table_receipt, f, indent=2, ensure_ascii=False)
    analysis_result["audit_table_receipt"] = audit_table_receipt

    # 2. Write AUDIT_SAMPLE.csv (project dir, <= 200 rows)
    audit_sample_path = os.path.join(out_dir, "AUDIT_SAMPLE.csv")
    as_fields = [
        "stratum",
        "rank_in_stratum",
        "audit_sha256",
        "nctId",
        "outcome_index_i",
        "analysis_index_j",
        "paramType_raw",
        "param_family",
        "statisticalMethod_raw",
        "nonInferiorityType",
        "testedNonInferiority",
        "ciNumSides",
        "ciPctValue",
        "groupIds_json",
        "paramValue_raw",
        "ciLowerLimit_raw",
        "ciUpperLimit_raw",
        "pValue_raw",
        "groupDescription",
        "pValueComment",
        "statisticalComment",
        "estimateComment",
        "nonInferiorityComment",
        "otherAnalysisDescription",
    ]
    flat_sample = []
    for st in ("A", "B", "C", "U"):
        flat_sample.extend(audit_sample[st])
    with open(audit_sample_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=as_fields)
        w.writeheader()
        w.writerows(flat_sample)
    audit_sample_sha = sha256_file_stream(audit_sample_path)
    analysis_result["audit_sample_receipt"] = {
        "file_path": audit_sample_path,
        "row_count_excluding_header": len(flat_sample),
        "strata_counts": {st: len(audit_sample[st]) for st in ("A", "B", "C", "U")},
        "sha256": audit_sample_sha,
    }

    # 3. Write RESULTS.json
    results_json_path = os.path.join(out_dir, "RESULTS.json")
    with open(results_json_path, "w", encoding="utf-8") as f:
        json.dump(analysis_result, f, indent=2, ensure_ascii=False)
    results_json_sha = sha256_file_stream(results_json_path)

    # 4. Write RESULTS.md (Chinese explanation + exact §6 Primary result sentence)
    results_md_path = os.path.join(out_dir, "RESULTS.md")
    md_text = render_results_md(analysis_result)
    with open(results_md_path, "w", encoding="utf-8") as f:
        f.write(md_text)
    results_md_sha = sha256_file_stream(results_md_path)

    return {
        "results_json": {"path": results_json_path, "sha256": results_json_sha},
        "results_md": {"path": results_md_path, "sha256": results_md_sha},
        "audit_sample_csv": {"path": audit_sample_path, "sha256": audit_sample_sha},
        "audit_table_csv": audit_table_receipt,
        "audit_table_receipt_json": {"path": receipt_path, "sha256": sha256_file_stream(receipt_path)},
    }


def _fmt_pct(val: Optional[float], digits: int = 2) -> str:
    if val is None:
        return "不可估计"
    return f"{val * 100:.{digits}f}%"


def _fmt_ci_pct(inf: Dict[str, Any], digits: int = 2) -> str:
    if not inf.get("ci_available") or inf.get("ci_95") is None:
        reasons = ", ".join(inf.get("ci_unavailable_reasons") or ["unavailable"])
        return f"不可用（{reasons}）"
    lo, hi = inf["ci_95"]
    return f"[{lo * 100:.{digits}f}%, {hi * 100:.{digits}f}%]"


def render_results_md(res: Dict[str, Any]) -> str:
    prim = res["primary"]
    inf = prim["inference"]
    cf = res["cohort_flow"]
    cc = cf["counts"]
    meta = res.get("manifest_meta") or {}
    timing = meta.get("timing") or {}
    vcheck = meta.get("version_check") or {}

    acq_interval = (
        f"{timing.get('start_utc', 'N/A')} to {timing.get('end_utc', 'N/A')}"
        if timing
        else "N/A"
    )
    data_ts = vcheck.get("data_timestamp_pre", "N/A")

    N = prim["N"]
    G = prim["G_ncts"]
    D = prim["D"]
    U = prim["U"]
    L = prim["L"]

    dec_en_map = {
        "supports": "supported",
        "does_not_support": "did not support",
        "uncertain": "left uncertain",
    }
    dec_zh_map = {
        "supports": "支持（supports：95% 区间下限严格大于 1%）",
        "does_not_support": "不支持（does not support：95% 区间上限严格小于 1%）",
        "uncertain": "不确定（uncertain：95% 区间跨过/触及 1% 或区间不可用）",
    }
    dec_code = inf["threshold_decision"]

    if N > 0 and inf["ci_available"] and inf["ci_95"] is not None:
        ci_en = f"NCT-cluster model-based 95% CI [{inf['ci_95'][0]*100:.2f}%, {inf['ci_95'][1]*100:.2f}%]"
    else:
        ci_en = "unavailable under the preregistered insufficient-cluster/sparse-event rule"

    if N > 0:
        q_pct = f"{prim['prop_D']*100:.2f}%"
        u_pct = f"{prim['prop_U']*100:.2f}%"
        cr_lo = f"{prim['compatible_range'][0]*100:.2f}%"
        cr_hi = f"{prim['compatible_range'][1]*100:.2f}%"
        primary_sentence = (
            f"In the frozen ClinicalTrials.gov extract acquired on {acq_interval}; "
            f"registry dataTimestamp {data_ts}, the pre-seal lexical cohort contained {L:,} analyses. "
            f"Among the {N:,} numerically valid analyses from {G:,} represented studies, "
            f"{D:,} had rounding-robust nominal p–95% CI decision discordance ({q_pct}; {ci_en}). "
            f"An additional {U:,} analyses ({u_pct}) were indeterminate because of displayed precision "
            f"or bounded p-value reporting; the rounding-compatibility range for nominal discordance "
            f"was [{cr_lo}, {cr_hi}]. This {dec_en_map[dec_code]} the prespecified 1% "
            f"detectable-screening-burden threshold. These flags do not by themselves demonstrate "
            f"mathematical errors or false-positive trial conclusions."
        )
    else:
        primary_sentence = (
            f"In the frozen ClinicalTrials.gov extract acquired on {acq_interval}; "
            f"registry dataTimestamp {data_ts}, the pre-seal lexical cohort contained {L:,} analyses, "
            f"yielding N = 0 numerically valid analyses; the primary estimand is not estimable."
        )

    lines = [
        "# M39 封存后正式分析结果（RESULTS.md）",
        "",
        f"- **生成时间（UTC）**：`{res['generated_utc']}`",
        f"- **冻结数据源**：`{meta.get('zip_path', 'N/A')}`（SHA-256 `{meta.get('zip_sha256_actual', 'N/A')}`）",
        f"- **采集窗口与版本**：`{acq_interval}`；API `{vcheck.get('api_version_pre', 'N/A')}`；`dataTimestamp = {data_ts}`",
        "",
        "## 一、主结果句（严格按 PREREG.md §6 Primary result sentence template）",
        "",
        f"> {primary_sentence}",
        "",
        "## 二、主分析结果与数字来源说明（§2、§5、§6）",
        "",
        "本部分所有数字来自冻结 bulk ZIP 经 §4 筛选得到词法队列 `L` 后，按 §5 精确十进制（`decimal`/`fractions`）舍入集规则判定数值有效性与 D/C/U，再按 §6 截距模型与 NCT 聚类方差公式计算。",
        "",
        "| 指标 | 数值 | 来源说明 |",
        "| --- | ---: | --- |",
        f"| 词法队列 L / NCT 数 | {L:,} / {cc['distinct_nct_in_L']:,} | 与封存 `PRESEAL_COUNTS.json` 复现一致 |",
        f"| 封存后数值排除合计（L − N） | {prim['excluded_postseal_total']:,} | §5 越域、空 p 集合、端点不可行排除 |",
        f"| 最终数值分母 N / 代表 NCT 数 G | {N:,} / {G:,} | 进入主分析 D/C/U 分母 |",
        f"| 明确不一致 D（A + B） | {D:,} ({_fmt_pct(prim['prop_D'])}) | 方向 A（p 显著且 CI 含零值）+ 方向 B（p 不显著且 CI 排零值） |",
        f"| 　其中：方向 A（D_A） | {prim['D_A']:,} ({_fmt_pct(prim['prop_D_A'])}) | `p_class == sig` 且 `ci_class == contains` |",
        f"| 　其中：方向 B（D_B） | {prim['D_B']:,} ({_fmt_pct(prim['prop_D_B'])}) | `p_class == nonsig` 且 `ci_class == excludes` |",
        f"| 明确一致 C | {prim['C']:,} ({_fmt_pct(prim['prop_C'])}) | p 与 CI 明确决策同向 |",
        f"| 不确定 U | {U:,} ({_fmt_pct(prim['prop_U'])}) | 舍入边界或不等式截断导致无法明确判定（含裸零 p='0'） |",
        f"| 　其中：N 中裸整数 p='0' 条数 | {prim['bare_zero_p_exact_in_N']:,} | §5 刻意保守规则，裸 `'0'` 产生 P=[0, 0.5] 必入 U |",
        f"| 舍入兼容范围 [D/N, (D+U)/N] | [{_fmt_pct(prim['compatible_range'][0]) if prim['compatible_range'] else 'N/A'}, {_fmt_pct(prim['compatible_range'][1]) if prim['compatible_range'] else 'N/A'}] | 仅反映舍入不确定性，非置信区间 |",
        f"| 截距估计 q̂ = D/N | {prim['prop_D']:.6f} | §6 截距模型点估计 |" if prim["prop_D"] is not None else "| 截距估计 q̂ | 不可估计 | N=0 |",
        f"| NCT 聚类标准误 SE | {inf['se']:.6f} | §6 `sqrt([G/(G-1)] * sum(d_g - q̂ n_g)^2 / N^2)` |" if inf["se"] is not None else "| NCT 聚类标准误 SE | 不可用 | 簇数不足 |",
        f"| 含标记 NCT 数 / 含非标记 NCT 数 | {inf['clusters_with_event']:,} / {inf['clusters_with_nonevent']:,} | §6 20/20 簇条件检验 |",
        f"| NCT 聚类 95% logit 区间（t_{{G-1}}） | {_fmt_ci_pct(inf)} | `df = {inf['df']}`，`t_crit = {inf['t_critical']:.6f}` |" if inf["t_critical"] is not None else f"| NCT 聚类 95% logit 区间 | {_fmt_ci_pct(inf)} | §6 不可用分支 |",
        f"| 1% 筛查负担阈值判定 | {dec_zh_map[dec_code]} | §6 冻结判定规则（delta = 0.01） |",
        "",
        "## 三、完整队列与排除流（总体及按七个参数族）",
        "",
        "### 3.1 总体队列流（从冻结 ZIP 到最终分母 N）",
        "",
        "| 阶段 | 分析对象数 | 不同 NCT 数 | 备注 |",
        "| --- | ---: | ---: | --- |",
        f"| 冻结研究总数 / 含结果研究 | {res['acquisition_repro']['studies_total']:,} / {res['acquisition_repro']['studies_with_results']:,} | {res['acquisition_repro']['unique_valid_nct']:,} | 重复冲突={res['acquisition_repro']['duplicate_conflict']}，解析错误={res['acquisition_repro']['parse_errors']} |",
        f"| 全部分析对象 | {cc['analysis_objects_total']:,} | {cf['stage_distinct_nct'].get('has_analysis', 0):,} | 含非 PRIMARY |",
        f"| PRIMARY 分析 | {cc['primary_analyses']:,} | {cf['stage_distinct_nct'].get('primary', 0):,} | 排除 `not_primary = {cf['first_fail_preseal'].get('not_primary', 0):,}` |",
        f"| SUPERIORITY（且无 tni 冲突） | {cc['superiority_primary']:,} | {cf['stage_distinct_nct'].get('superiority', 0):,} | §4 阶段 1 |",
        f"| 可识别参数（7 族 13 别名） | {cc['recognized_param']:,} | {cf['stage_distinct_nct'].get('param', 0):,} | §4 阶段 2 |",
        f"| TWO_SIDED + 95% CI | {cc['two_sided_95']:,} | {cf['stage_distinct_nct'].get('sided95', 0):,} | §4 阶段 3 |",
        f"| 两个有效组 | {cc['two_valid_groups']:,} | {cf['stage_distinct_nct'].get('groups', 0):,} | §4 阶段 4 |",
        f"| 方法通过（非缺失、非单侧） | {cc['method_ok']:,} | {cf['stage_distinct_nct'].get('method', 0):,} | §4 阶段 5 |",
        f"| **M（四数值字段非缺失）** | **{cc['M']:,}** | **{cc['distinct_nct_in_M']:,}** | 缺失排除 `{cf['first_fail_preseal'].get('numfield_missing_or_unavailable', 0):,}` |",
        f"| **L（四 token 通过冻结词法）** | **{cc['L']:,}** | **{cc['distinct_nct_in_L']:,}** | 词法不支持排除 `{cf['first_fail_preseal'].get('lexical_unsupported', 0):,}` |",
        f"| **N（封存后数值有效最终分母）** | **{N:,}** | **{G:,}** | 封存后数值排除 `{prim['excluded_postseal_total']:,}` |",
        "",
        "### 3.2 封存后 L → N 数值排除原因明细（主队列）",
        "",
        "| 排除原因 | 首失败计数（first-fail） | 全原因计数（all-reasons） |",
        "| --- | ---: | ---: |",
    ]
    for rkey in POSTSEAL_REASONS:
        lines.append(
            f"| `{rkey}` | {prim['excluded_postseal_first_reason'][rkey]:,} | {prim['excluded_postseal_all_reasons'][rkey]:,} |"
        )

    lines.extend([
        "",
        "### 3.3 按七个参数族分列的排除流与 D/C/U（兼答次要问题 1）",
        "",
        "| 参数族 | PRIMARY 映射 | 缺失排除 (method_ok→M) | M | 词法不支持 (M→L) | L | p越域 | 空p集 | 比值越域 | 端点不可行 | N | NCT 数 | D (A/B) | C | U | 比例 q̂ | 95% 描述性区间 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ])
    by_fam = res["secondary"]["q1_directions_and_families"]["by_parameter_family"]
    for fam in pc.FAMILIES:
        fs = by_fam[fam]
        pf = fs["preseal_flow"]
        pe = fs["postseal_exclusions"]["first_reason"]
        lines.append(
            f"| `{fam}` | {pf['primary_mapped']:,} | {pf['excluded_missing_or_unavailable']:,} | {pf['M']:,} | "
            f"{pf['excluded_lexical_unsupported']:,} | {pf['L']:,} | "
            f"{pe['p_out_of_domain']:,} | {pe['empty_p_set']:,} | {pe['ratio_out_of_domain']:,} | {pe['infeasible_ci']:,} | "
            f"{fs['N']:,} | {fs['G_ncts']:,} | {fs['D']:,} ({fs['D_A']}/{fs['D_B']}) | {fs['C']:,} | {fs['U']:,} | "
            f"{_fmt_pct(fs['prop_D'])} | {_fmt_ci_pct(fs['inference'])} |"
        )

    s1 = res["secondary"]["q1_directions_and_families"]
    s2 = res["secondary"]["q2_point_outside_ci"]
    s3 = res["secondary"]["q3_study_level_any_flag"]
    vd = s3["analyses_per_nct_distribution"]

    lines.extend([
        "",
        "## 四、三个描述性次要问题（§2）",
        "",
        "### 次要问题 1：两方向分布与参数族分布",
        f"- **方向 A**（p 明确 < 0.05 且 CI 明确包含零值）：`{s1['direction_A']['count']:,} / {N:,}` = `{_fmt_pct(s1['direction_A']['proportion'])}`；描述性 95% CI：`{_fmt_ci_pct(s1['direction_A']['inference'])}`。",
        f"- **方向 B**（p 明确 >= 0.05 且 CI 明确排除零值）：`{s1['direction_B']['count']:,} / {N:,}` = `{_fmt_pct(s1['direction_B']['proportion'])}`；描述性 95% CI：`{_fmt_ci_pct(s1['direction_B']['inference'])}`。",
        "- 七个参数族的明确不一致比例见上表 3.3（按协议不计算也不称“假阳性偏倚比”）。",
        "",
        "### 次要问题 2：点估计落在所有舍入兼容 CI 之外的比例（§5 containment flag）",
        f"- 计数与比例：`{s2['count_outside']:,} / {s2['N']:,}` = `{_fmt_pct(s2['proportion'])}`（代表 NCT 数 `{s2['G_ncts']:,}`）；描述性 NCT 聚类 95% CI：`{_fmt_ci_pct(s2['inference'])}`。",
        "- 说明：此项为包含标记（containment flag），不自动代表区间无效，也不改变 D/C/U 或资格。",
        "",
        "### 次要问题 3：研究层（NCT）至少出现 1 条明确不一致的比例及每 NCT 分析量分布",
        f"- 至少含 1 条明确标记的 NCT：`{s3['ncts_with_any_flag']:,} / {s3['G_ncts']:,}` = `{_fmt_pct(s3['proportion'])}`；描述性 95% CI：`{_fmt_ci_pct(s3['inference'])}`。",
    ])
    if vd.get("G_ncts", 0) > 0:
        lines.append(
            f"- 每个 NCT 合格分析数分布（G={vd['G_ncts']:,}）：min={vd['min']}，P25={vd['p25']:.1f}，中位数={vd['median']:.1f}，"
            f"P75={vd['p75']:.1f}，P90={vd['p90']:.1f}，P95={vd['p95']:.1f}，P99={vd['p99']:.1f}，max={vd['max']}，均值={vd['mean']:.2f}（SD={vd['sd']:.2f}）。"
        )

    sens = res["sensitivities"]
    s_1 = sens["S1_display_truncation"]
    s_2 = sens["S2_lead_sponsor_clustering"]
    s_3 = sens["S3_ttest_2sided"]
    s_4 = sens["S4_superiority_or_other"]
    s_5 = sens["S5_equal_nct_weighting"]

    lines.extend([
        "",
        "## 五、五项预设敏感性分析（§7，全部为描述性）",
        "",
        "| 敏感性 | 分母 N | NCT / 簇数 | D (A/B) | C | U | 比例 | 兼容范围 | 95% 区间（描述性） |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
        f"| S1 显示截断 `[x-h, x+h]`（不变 N） | {s_1['N']:,} | {s_1['G_ncts']:,} NCT | {s_1['D']:,} ({s_1['D_A']}/{s_1['D_B']}) | {s_1['C']:,} | {s_1['U']:,} | {_fmt_pct(s_1['prop_D'])} | [{_fmt_pct(s_1['compatible_range'][0]) if s_1['compatible_range'] else 'N/A'}, {_fmt_pct(s_1['compatible_range'][1]) if s_1['compatible_range'] else 'N/A'}] | {_fmt_ci_pct(s_1['inference'])} |",
        f"| S2 申办方名称聚类（不变 N、q̂） | {s_2['N']:,} | {s_2['G_ncts']:,} NCT / {s_2['G_clusters']:,} 申办方簇 | {s_2['D']:,} ({s_2['D_A']}/{s_2['D_B']}) | {s_2['C']:,} | {s_2['U']:,} | {_fmt_pct(s_2['prop_D'])} | [{_fmt_pct(s_2['compatible_range'][0]) if s_2['compatible_range'] else 'N/A'}, {_fmt_pct(s_2['compatible_range'][1]) if s_2['compatible_range'] else 'N/A'}] | {_fmt_ci_pct(s_2['inference'])} |",
        f"| S3 仅 `t test, 2 sided` 均值差 | {s_3['N']:,} | {s_3['G_ncts']:,} NCT | {s_3['D']:,} ({s_3['D_A']}/{s_3['D_B']}) | {s_3['C']:,} | {s_3['U']:,} | {_fmt_pct(s_3['prop_D'])} | [{_fmt_pct(s_3['compatible_range'][0]) if s_3['compatible_range'] else 'N/A'}, {_fmt_pct(s_3['compatible_range'][1]) if s_3['compatible_range'] else 'N/A'}] | {_fmt_ci_pct(s_3['inference'])} |",
        f"| S4 `superiority-or-other` 扩展 | {s_4['N']:,} | {s_4['G_ncts']:,} NCT | {s_4['D']:,} ({s_4['D_A']}/{s_4['D_B']}) | {s_4['C']:,} | {s_4['U']:,} | {_fmt_pct(s_4['prop_D'])} | [{_fmt_pct(s_4['compatible_range'][0]) if s_4['compatible_range'] else 'N/A'}, {_fmt_pct(s_4['compatible_range'][1]) if s_4['compatible_range'] else 'N/A'}] | {_fmt_ci_pct(s_4['inference'])} |",
        f"| S5 等权 NCT 加权 `q_T`（不变 N） | {s_5['N']:,} | {s_5['G']:,} NCT | {s_5['D']:,} (同主队列) | {s_5['C']:,} | {s_5['U']:,} | {_fmt_pct(s_5['q_T'])} | [{_fmt_pct(s_5['compatible_range'][0]) if s_5['compatible_range'] else 'N/A'}, {_fmt_pct(s_5['compatible_range'][1]) if s_5['compatible_range'] else 'N/A'}] | {_fmt_ci_pct(s_5)} |",
        "",
        "### S2 申办方聚类与主分析 NCT 聚类对照（§7 必报项）",
    ])
    sp_st = s_2["sponsor_structure_in_N"]
    sp_cmp = s_2["comparison_with_primary_nct_clustering"]
    lines.extend([
        f"- N 中申办方簇总数 `K = {sp_st['K_total_sponsor_clusters']:,}`（其中归一化申办方名 `{sp_st['distinct_normalized_names_in_N']:,}` 个，缺失申办方按 NCT 独立建键 `{sp_st['ncts_with_missing_sponsor_in_N']:,}` 个；最大单申办方簇含 `{sp_st['top_cluster_max_rows']:,}` 条分析 / `{sp_st['top_cluster_max_ncts']:,}` 个 NCT）。",
        f"- 95% 区间宽度比较：主分析 NCT 聚类宽度 = `{sp_cmp['primary_nct_ci_width']*100:.4f}` 个百分点，S2 申办方聚类宽度 = `{sp_cmp['sponsor_ci_width']*100:.4f}` 个百分点（比值 = `{sp_cmp['width_ratio_sponsor_over_nct']:.4f}`）。" if (sp_cmp["primary_nct_ci_width"] is not None and sp_cmp["sponsor_ci_width"] is not None) else "- 95% 区间宽度比较：至少一项区间不可用。",
        f"- 相对 1% 阈值判定：主分析 `{sp_cmp['primary_threshold_decision']}` vs S2 `{sp_cmp['sponsor_threshold_decision']}`；一致性：`{'一致（对该相依设定稳健）' if sp_cmp['threshold_decisions_agree'] else '不一致（主阈值结论对该相依设定不稳健）'}`。",
        "",
        "## 六、人工核对抽样清单与行级审计表（§8）",
        "",
        f"- 人工核对抽样清单：`analysis/out/AUDIT_SAMPLE.csv`（共 `{res['audit_sample_receipt']['row_count_excluding_header']}` 条：A={res['audit_sample_receipt']['strata_counts']['A']}，B={res['audit_sample_receipt']['strata_counts']['B']}，C={res['audit_sample_receipt']['strata_counts']['C']}，U={res['audit_sample_receipt']['strata_counts']['U']}；SHA-256 `{res['audit_sample_receipt']['sha256']}`）。仅含键与冻结原始字段，不含人工判断。",
        f"- 行级派生审计表（G 盘）：`{res['audit_table_receipt']['file_path']}`（行数不含表头 `{res['audit_table_receipt']['row_count_excluding_header']:,}`，字节数 `{res['audit_table_receipt']['bytes']:,}`，SHA-256 `{res['audit_table_receipt']['sha256']}`）。",
        "",
    ])
    return "\n".join(lines)
