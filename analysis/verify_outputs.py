# -*- coding: utf-8 -*-
"""
Post-run independent verification script for M39 Stage D:
1. Verifies SHA-256 of every file registered in prereg_seal.json (zero bytes changed).
2. Independently cross-checks AUDIT_TABLE.csv (G:) and AUDIT_SAMPLE.csv against RESULTS.json.
"""
from __future__ import annotations

import collections
import csv
import hashlib
import json
import os
import sys
from decimal import Decimal

WORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LARGE_AUDIT_TABLE = os.environ.get(
    "M39_AUDIT_TABLE",
    os.path.join(WORK, "results", "AUDIT_TABLE.csv"),
)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    seal = json.load(open(os.path.join(WORK, "prereg_seal.json"), encoding="utf-8"))
    data_root = seal["data_root"]

    def resolve(k: str) -> str:
        if k.startswith("<DATA_ROOT>/"):
            return os.path.join(data_root, k[len("<DATA_ROOT>/"):])
        if k.startswith("<WORK>/"):
            return os.path.join(WORK, k[len("<WORK>/"):])
        return os.path.join(WORK, k)

    items = [
        ("PREREG.md", resolve(seal["prereg_file"]), seal["prereg_sha256"]),
        ("PREREG_DRAFT_PRO_v2.md", resolve("PREREG_DRAFT_PRO_v2.md"), seal["prereg_draft_v2_sha256"]),
        ("PREREG_MERGE_MAP.md", resolve("PREREG_MERGE_MAP.md"), seal["prereg_merge_map_sha256"]),
        ("DEVIATIONS.md", resolve(seal["deviations_log"]), seal["deviations_sha256"]),
        (seal["sealed_copy"], resolve(seal["sealed_copy"]), seal["sealed_copy_sha256"]),
    ]
    for d in (
        seal["code_sha256"],
        seal["tests_sha256"],
        seal["data_artifacts_sha256"],
        seal["round_reports_sha256"],
    ):
        for k, v in d.items():
            items.append((k, resolve(k), v))
    for _, v in seal["synthetic_validation"].items():
        items.append((v["log"], resolve(v["log"]), v["sha256"]))

    print("=== SEALED FILES SHA-256 VERIFICATION (36 entries in prereg_seal.json) ===")
    n_ok = 0
    for label, path, exp in items:
        act = sha256_file(path)
        ok = act == exp
        n_ok += int(ok)
        tag = "OK  " if ok else "FAIL"
        print(f"{tag} {act}  {label}")
    print(f"SEALED_SUMMARY: {n_ok}/{len(items)} matched")

    # Independent cross-check of AUDIT_TABLE.csv and AUDIT_SAMPLE.csv
    res = json.load(open(os.path.join(WORK, "analysis/out/RESULTS.json"), encoding="utf-8"))
    as_path = os.path.join(WORK, "analysis/out/AUDIT_SAMPLE.csv")

    states = collections.Counter()
    s1_states = collections.Counter()
    excl = collections.Counter()
    raw_outside = 0
    raw_inverted = 0
    at_by_key = {}
    with open(LARGE_AUDIT_TABLE, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            key = (row["nctId"], int(row["outcome_index_i"]), int(row["analysis_index_j"]))
            at_by_key[key] = row
            states[row["primary_state"]] += 1
            if row["s1_truncation_state"]:
                s1_states[row["s1_truncation_state"]] += 1
            if row["exclusion_first_reason"]:
                excl[row["exclusion_first_reason"]] += 1
            pe = Decimal(row["paramValue_raw"].strip().replace(",", ""))
            lo = Decimal(row["ciLowerLimit_raw"].strip().replace(",", ""))
            hi = Decimal(row["ciUpperLimit_raw"].strip().replace(",", ""))
            if lo > hi:
                raw_inverted += 1
            if pe < lo or pe > hi:
                raw_outside += 1

    print("\n=== AUDIT_TABLE.csv CROSS-CHECK ===")
    print("rows:", len(at_by_key))
    print("primary_states:", dict(states))
    print("s1_states:", dict(s1_states))
    print("exclusions_first_reason:", dict(excl))
    print("raw_inverted (lo > hi):", raw_inverted)
    print("raw_outside (pe < lo or pe > hi):", raw_outside)

    as_counts = collections.Counter()
    as_ok = True
    as_by_st = collections.defaultdict(list)
    with open(as_path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            st = row["stratum"]
            as_counts[st] += 1
            key = (row["nctId"], int(row["outcome_index_i"]), int(row["analysis_index_j"]))
            h_exp = hashlib.sha256(
                f"M39-v2-audit-20261128|{key[0]}|{key[1]}|{key[2]}".encode("utf-8")
            ).hexdigest()
            if row["audit_sha256"] != h_exp or at_by_key[key]["primary_state"] != st:
                as_ok = False
            as_by_st[st].append(row["audit_sha256"])
    as_sorted = all(hs == sorted(hs) for hs in as_by_st.values())

    print("\n=== AUDIT_SAMPLE.csv CROSS-CHECK ===")
    print("strata:", dict(as_counts), "hashes_and_strata_match:", as_ok, "sorted_ok:", as_sorted)

    matches_results = (
        len(at_by_key) == res["primary"]["L"]
        and states["A"] == res["primary"]["D_A"]
        and states["B"] == res["primary"]["D_B"]
        and states["C"] == res["primary"]["C"]
        and states["U"] == res["primary"]["U"]
        and states["EXCLUDED"] == res["primary"]["excluded_postseal_total"]
        and s1_states["A"] == res["sensitivities"]["S1_display_truncation"]["D_A"]
        and s1_states["B"] == res["sensitivities"]["S1_display_truncation"]["D_B"]
        and s1_states["C"] == res["sensitivities"]["S1_display_truncation"]["C"]
        and s1_states["U"] == res["sensitivities"]["S1_display_truncation"]["U"]
    )
    print("matches_RESULTS_json:", matches_results)
    return 0 if (n_ok == len(items) and as_ok and as_sorted and matches_results) else 1


if __name__ == "__main__":
    sys.exit(main())
