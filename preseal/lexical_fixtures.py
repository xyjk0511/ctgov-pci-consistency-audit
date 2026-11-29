# -*- coding: utf-8 -*-
"""
M39 pre-seal lexical grammar: synthetic fixture validation only.
Imports the FROZEN regexes/normalizers from preseal_counts.py (single source
of truth) and runs the Section 7 fixture cases. Produces pass/fail counts and
per-case verdicts; never touches real data.

Fixes vs R1 (H3/M3):
- imports NUM_RE/PV_RE/norm_label/missing_state/norm_sponsor from
  preseal_counts instead of copying regexes
- REJECT_NUM gains comparator-bearing endpoints (<0.05, <=0.05) per §5
- REJECT_PV gains '1.250,4' per §7
- ACCEPT_NUM uses '.04' (not '.040') and adds '1,250.4' per §5/§7
- unicode comparator variants are pushed through PV_RE, not just str.replace
- norm_missing/normalize_method are actually exercised
- grammar_hash_sha256 is filled from the pattern strings
"""
import re, json, sys, os, hashlib, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import preseal_counts as pc

NUM_RE = pc.NUM_RE
PV_RE = pc.PV_RE
norm_missing = pc.missing_state
normalize_method = pc.norm_label
norm_sponsor = pc.norm_sponsor

# Section 7 fixture requirements (locked expectations):
ACCEPT_NUM = [".04", "1,250.40", "-1,250.40e-2", "0.20", "-0.20", "95",
              "0", "3", "2.5e-3", "1,234,567", "1,250.4"]
REJECT_NUM = ["p .001", ".", "1,250", "1,25", "1.250,4", "1,2345", "abc",
              "", "1.2.3", "--", "NaN", "inf", "1,250,4.5",
              "<0.05", "<=0.05"]                     # endpoints take no comparator
ACCEPT_PV  = ["0.05", "<0.05", "<=0.05", ">=0.05", ">0.001", "=0.03",
              ".04", "<.001", "p < .001", "P=0.02", "p<0.05", "p <= 0.05",
              "0", "1", "2.0", "<0"]
REJECT_PV  = ["p .001", ".", "1,250", "1,25", "1.250,4", "p = ", "p>", "<=",
              "abc", "", "0.05 0.04", "< 0.05 0.03", "p0.05"]

def run():
    fails = []
    for tok in ACCEPT_NUM:
        if not NUM_RE.match(tok):
            fails.append({"case": tok, "grammar": "NUM", "expected": "accept", "got": "reject"})
    for tok in REJECT_NUM:
        if NUM_RE.match(tok):
            fails.append({"case": tok, "grammar": "NUM", "expected": "reject", "got": "accept"})
    for tok in ACCEPT_PV:
        if not PV_RE.match(tok):
            fails.append({"case": tok, "grammar": "PV", "expected": "accept", "got": "reject"})
    for tok in REJECT_PV:
        if PV_RE.match(tok):
            fails.append({"case": tok, "grammar": "PV", "expected": "reject", "got": "accept"})

    # unicode comparator variants go through the real PV grammar
    for variant, expected in [("\u2264" + "0.05", "accept"), ("\u2265" + "0.05", "accept")]:
        t = variant.strip().replace("\u2264", "<=").replace("\u2265", ">=")
        got = "accept" if PV_RE.match(t) else "reject"
        if got != expected:
            fails.append({"case": variant, "grammar": "unicode_norm", "expected": expected, "got": got})

    # missing-state fixtures (absent handled at field_state level)
    for v, expected in [(None, "null"), ("", "blank"), ("   ", "blank"),
                        ("Not  Available", "unavailable"), ("N/A", "unavailable"),
                        ("x", "present"), (123, "non_string")]:
        got = norm_missing(v)
        if got != expected:
            fails.append({"case": repr(v), "grammar": "missing", "expected": expected, "got": got})

    # method normalization fixture
    if normalize_method("  One-Sided   Test ") != "one sided test":
        fails.append({"case": "One-Sided   Test", "grammar": "norm_method",
                      "expected": "one sided test", "got": normalize_method("  One-Sided   Test ")})
    # sponsor normalization preserves hyphens
    if norm_sponsor("Bristol-Myers Squibb") != "bristol-myers squibb":
        fails.append({"case": "Bristol-Myers Squibb", "grammar": "norm_sponsor",
                      "expected": "bristol-myers squibb", "got": norm_sponsor("Bristol-Myers Squibb")})

    grammar_src = (pc.NUM + "|" + pc.PV + "|" + ",".join(sorted(pc.UNAVAILABLE))
                   + "|" + json.dumps(pc.PARAM_DICT, sort_keys=True))
    out = {
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "grammar_hash_sha256": hashlib.sha256(grammar_src.encode("utf-8")).hexdigest(),
        "num_accept": len(ACCEPT_NUM), "num_reject": len(REJECT_NUM),
        "pv_accept": len(ACCEPT_PV), "pv_reject": len(REJECT_PV),
        "failures": fails,
        "verdict": "PASS" if not fails else "FAIL",
    }
    print(json.dumps(out, indent=2))
    return 0 if not fails else 1

if __name__ == "__main__":
    sys.exit(run())
