# -*- coding: utf-8 -*-
"""Release verification for p36-release.

Checks:
a) Unmodified sealed code/test files in preseal/ match prereg_seal.json;
   mismatches must be only the files listed in README Release changes.
b) results/AUDIT_TABLE.csv SHA-256 equals the receipt value.
c) No author-identifying strings or machine paths in the release tree.
d) pytest analysis/tests validation -q -p no:cacheprovider result.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys

WORK = os.path.dirname(os.path.abspath(__file__))
SEAL = os.path.join(WORK, "plan", "prereg_seal.json")
EXPECTED_AUDIT_SHA = "6a8ebf97806dae10925ac06aa6832c9abf574cb937c743a51b262d3944570615"

RELEASE_CHANGED_SEALED = {
    "preseal/acquire_bulk_r2.py",
    "preseal/acquire_pages.py",
    "preseal/acquire_pages_v3.py",
    "preseal/build_manifest.py",
    "preseal/build_manifest_bulk.py",
    "preseal/build_report.py",
    "preseal/fetch_schema.py",
    "preseal/preseal_counts.py",
}

FORBIDDEN_PATTERNS = [
    # Drive-letter paths (D:/, G:\\ ...); (?<!ttp) avoids matching the "s:/" in "https://".
    re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]"),
    re.compile(r"55093"),                        # local username
    re.compile(r"xyjk", re.IGNORECASE),
    re.compile(r"uc72e"),                        # OSF registration id
    re.compile(r"ORCID", re.IGNORECASE),
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),      # email addresses
]


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def iter_release_files():
    for root, dirs, files in os.walk(WORK):
        dirs[:] = [d for d in dirs if d not in {"__pycache__", ".pytest_cache", ".git"}]
        for name in files:
            if name.endswith(".pyc"):
                continue
            yield os.path.join(root, name)


def check_seal(seal: dict) -> int:
    print("=== (a) sealed file hash check ===")
    items = []
    for section in ("code_sha256", "tests_sha256"):
        for rel, expected in seal[section].items():
            items.append((rel, expected))
    n_match = 0
    mismatches = []
    missing = []
    for rel, expected in items:
        path = os.path.join(WORK, rel.replace("/", os.sep))
        if not os.path.exists(path):
            missing.append(rel)
            continue
        actual = sha256_file(path)
        if actual == expected:
            n_match += 1
        else:
            mismatches.append(rel)
    print(f"sealed code/test entries: {len(items)}, matched: {n_match}")
    if missing:
        print("MISSING:", missing)
    unexpected = sorted(set(mismatches) - RELEASE_CHANGED_SEALED)
    changed_but_listed = sorted(set(mismatches) & RELEASE_CHANGED_SEALED)
    print("mismatched (expected release-edited):", changed_but_listed)
    print("mismatched (unexpected):", unexpected)
    ok = not missing and not unexpected
    print("seal check:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def check_audit_table() -> int:
    print("\n=== (b) results/AUDIT_TABLE.csv hash ===")
    path = os.path.join(WORK, "results", "AUDIT_TABLE.csv")
    actual = sha256_file(path)
    ok = actual == EXPECTED_AUDIT_SHA
    print("sha256:", actual)
    print("expected:", EXPECTED_AUDIT_SHA)
    print("audit table:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def check_forbidden() -> int:
    print("\n=== (c) forbidden-pattern scan ===")
    hits = []
    for path in iter_release_files():
        rel = os.path.relpath(path, WORK)
        if rel == os.path.basename(__file__):
            continue  # the scanner's own pattern literals are not findings
        try:
            with open(path, "r", encoding="utf-8", errors="strict") as f:
                for lineno, line in enumerate(f, 1):
                    for pat in FORBIDDEN_PATTERNS:
                        if pat.search(line):
                            hits.append((rel, lineno, pat.pattern))
                            break
        except (UnicodeDecodeError, OSError):
            continue
    print("forbidden hits:", len(hits))
    for h in hits[:50]:
        print(" ", h)
    print("scan:", "PASS" if not hits else "FAIL")
    return 0 if not hits else 1


def check_pytest() -> int:
    print("\n=== (d) pytest analysis/tests validation ===")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider",
         os.path.join("analysis", "tests"), "validation", "-q"],
        cwd=WORK, capture_output=True, text=True, timeout=600,
    )
    print(proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "(no stdout)")
    print("exit code:", proc.returncode)
    return 0 if proc.returncode == 0 else 1


def main() -> int:
    seal = json.load(open(SEAL, encoding="utf-8"))
    rc = 0
    rc |= check_seal(seal)
    rc |= check_audit_table()
    rc |= check_forbidden()
    rc |= check_pytest()
    print("\nOVERALL:", "PASS" if rc == 0 else "CHECK OUTPUT ABOVE")
    return rc


if __name__ == "__main__":
    sys.exit(main())
