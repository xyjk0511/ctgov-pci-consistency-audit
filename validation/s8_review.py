# -*- coding: utf-8 -*-
"""
M39 PREREG Section 8 post-seal fixed-sample review (200 objects).

Independent minimal re-implementation of the Section 5/6 rounding-set
classification. Does NOT import analysis/ classification functions: the
rounding-band and decision logic below is written directly from PREREG.md
sections 4-6 so the review does not self-verify through the same code.

Read-only against the frozen bulk ZIP; writes only under validation/.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import zipfile
from collections import Counter
from decimal import Decimal
from fractions import Fraction

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FROZEN_ZIP = os.environ.get(
    "M39_FROZEN_ZIP",
    os.path.join(REPO_ROOT, "data", "bulk_r2", "ctgov_studies_r2.json.zip"),
)
AUDIT_SAMPLE_CSV = os.path.join(REPO_ROOT, "analysis", "out", "AUDIT_SAMPLE.csv")
OUT_CSV = os.path.join(REPO_ROOT, "validation", "S8_REVIEW_FORM.csv")
OUT_MD = os.path.join(REPO_ROOT, "validation", "S8_SUMMARY.md")

ALPHA = Fraction(5, 100)

# ---------------------------------------------------------------------------
# Frozen lexical grammar (PREREG section 5), re-declared from the spec text.
# ---------------------------------------------------------------------------
_U = r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)"
_G = r"(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+\.[0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3}){2,})"
NUM = r"[+-]?(?:" + _U + r"|" + _G + r")(?:[eE][+-]?[0-9]+)?"
PV = r"(?:(?:[pP]\s*)?(?:<=|>=|=|<|>)\s*)?" + NUM

NUM_RE = re.compile(r"\A" + NUM + r"\Z")
PV_RE = re.compile(r"\A" + PV + r"\Z")
_PV_SPLIT = re.compile(r"\A(?:(?:[pP]\s*)?(<=|>=|=|<|>)\s*)?(" + NUM + r")\Z")
_CLEAN_NUM = re.compile(r"\A([+-]?)([0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE]([+-]?[0-9]+))?\Z")

_UNAVAILABLE = {
    "na", "n/a", "not applicable", "not available",
    "not estimable", "not calculated", "ne", "-", "--",
}

FAMILY_NULL = {
    "mean_difference_final": Fraction(0),
    "mean_difference_net": Fraction(0),
    "ls_mean_difference": Fraction(0),
    "risk_difference": Fraction(0),
    "odds_ratio": Fraction(1),
    "hazard_ratio": Fraction(1),
    "risk_ratio": Fraction(1),
}
RATIO_FAMILIES = frozenset({"odds_ratio", "hazard_ratio", "risk_ratio"})

TAG_COLUMNS = [
    "tag_one_sided",
    "tag_diff_test_ci",
    "tag_diff_comparison",
    "tag_multiplicity",
    "tag_nonstandard_null",
    "tag_insufficient_doc",
    "tag_version_mismatch",
]


# ---------------------------------------------------------------------------
# Lexical helpers
# ---------------------------------------------------------------------------
def parse_num(raw):
    """Return (value: Fraction, unit_place h: Fraction) for a NUM token."""
    s = raw.strip()
    if not NUM_RE.match(s):
        raise ValueError("unsupported NUM: %r" % (raw,))
    clean = s.replace(",", "")
    m = _CLEAN_NUM.match(clean)
    if not m:
        raise ValueError("clean parse fail: %r" % (raw,))
    mant = m.group(2)
    exp = int(m.group(3)) if m.group(3) else 0
    frac_digits = len(mant.split(".", 1)[1]) if "." in mant else 0
    h_exp = exp - frac_digits
    if abs(h_exp) > 10000:
        raise ValueError("exponent out of range: %r" % (raw,))
    h = Fraction(10 ** h_exp, 1) if h_exp >= 0 else Fraction(1, 10 ** (-h_exp))
    return Fraction(Decimal(clean)), h


def _band(v, h):
    half = h / 2
    return v - half, v + half


def parse_pvalue(raw):
    s = raw.strip().replace("\u2264", "<=").replace("\u2265", ">=")
    m = _PV_SPLIT.match(s)
    if not m:
        raise ValueError("unsupported PV: %r" % (raw,))
    comp = m.group(1)
    val, h = parse_num(m.group(2))
    return comp, val, h


# ---------------------------------------------------------------------------
# Independent section 5/6 classification
# ---------------------------------------------------------------------------
def classify_row(family, param_raw, lo_raw, hi_raw, p_raw):
    """
    Independent rounding-set classification written from PREREG sections 5-6.
    Returns dict with keys: state ('A','B','C','U' or None), p_class,
    ci_class, exclusion_reason, lexical_ok.
    """
    res = {"state": None, "p_class": None, "ci_class": None,
           "exclusion_reason": None, "lexical_ok": True}

    for tok, is_p in ((param_raw, False), (lo_raw, False), (hi_raw, False), (p_raw, True)):
        s = tok.strip() if isinstance(tok, str) else ""
        if is_p:
            s2 = s.replace("\u2264", "<=").replace("\u2265", ">=")
            ok = PV_RE.match(s2)
        else:
            ok = NUM_RE.match(s)
        if not ok:
            res["lexical_ok"] = False
            res["exclusion_reason"] = "lexical_unsupported"
            return res

    comp, p_val, p_h = parse_pvalue(p_raw)
    v_param, h_param = parse_num(param_raw)
    v_lo, h_lo = parse_num(lo_raw)
    v_hi, h_hi = parse_num(hi_raw)

    # admissible p set with [0,1] domain validation, open/closed kept
    if comp in (None, "="):
        blo, bhi = _band(p_val, p_h)
        p_lo, p_lo_c, p_hi, p_hi_c = blo, True, bhi, True
        if p_lo < 0:
            p_lo, p_lo_c = Fraction(0), True
        if p_hi > 1:
            p_hi, p_hi_c = Fraction(1), True
    elif comp == "<":
        p_lo, p_lo_c, p_hi, p_hi_c = Fraction(0), True, p_val, False
    elif comp == "<=":
        p_lo, p_lo_c, p_hi, p_hi_c = Fraction(0), True, p_val, True
    elif comp == ">":
        p_lo, p_lo_c, p_hi, p_hi_c = p_val, False, Fraction(1), True
    else:  # >=
        p_lo, p_lo_c, p_hi, p_hi_c = p_val, True, Fraction(1), True

    if not (Fraction(0) <= p_val <= Fraction(1)):
        res["exclusion_reason"] = "p_out_of_domain"
        return res

    empty = p_lo > p_hi or (p_lo == p_hi and not (p_lo_c and p_hi_c))
    if empty:
        res["exclusion_reason"] = "empty_p_set"
        return res

    is_ratio = family in RATIO_FAMILIES
    if is_ratio and (v_param < 0 or v_lo < 0 or v_hi < 0):
        res["exclusion_reason"] = "ratio_out_of_domain"
        return res

    l_min, l_max = _band(v_lo, h_lo)
    u_min, u_max = _band(v_hi, h_hi)
    if is_ratio:
        l_min = max(Fraction(0), l_min)
        u_min = max(Fraction(0), u_min)

    null = FAMILY_NULL[family]

    # feasible set F empty iff l_min > u_max (do not reorder endpoints)
    if l_min > u_max:
        res["exclusion_reason"] = "infeasible_ci"
        return res

    # p classification against alpha = 0.05
    if p_hi < ALPHA or (p_hi == ALPHA and not p_hi_c):
        p_class = "sig"
    elif p_lo >= ALPHA:
        p_class = "nonsig"
    else:
        p_class = "indeterminate"

    # CI classification against conventional null
    if l_min > null or u_max < null:
        ci_class = "excludes"
    elif min(l_max, u_max) <= null and max(u_min, l_min) >= null:
        ci_class = "contains"
    else:
        ci_class = "indeterminate"

    res["p_class"] = p_class
    res["ci_class"] = ci_class

    if p_class == "sig" and ci_class == "contains":
        state = "A"
    elif p_class == "nonsig" and ci_class == "excludes":
        state = "B"
    elif (p_class == "sig" and ci_class == "excludes") or (
            p_class == "nonsig" and ci_class == "contains"):
        state = "C"
    else:
        state = "U"
    res["state"] = state
    return res


# ---------------------------------------------------------------------------
# Extraction comparison
# ---------------------------------------------------------------------------
COMPARE_FIELDS = [
    ("paramType_raw", "paramType", False),
    ("statisticalMethod_raw", "statisticalMethod", False),
    ("nonInferiorityType", "nonInferiorityType", False),
    ("testedNonInferiority", "testedNonInferiority", False),
    ("ciNumSides", "ciNumSides", False),
    ("ciPctValue", "ciPctValue", False),
    ("groupIds_json", "groupIds", True),
    ("paramValue_raw", "paramValue", False),
    ("ciLowerLimit_raw", "ciLowerLimit", False),
    ("ciUpperLimit_raw", "ciUpperLimit", False),
    ("pValue_raw", "pValue", False),
    ("groupDescription", "groupDescription", False),
    ("pValueComment", "pValueComment", False),
    ("statisticalComment", "statisticalComment", False),
    ("estimateComment", "estimateComment", False),
    ("nonInferiorityComment", "nonInferiorityComment", False),
    ("otherAnalysisDescription", "otherAnalysisDescription", False),
]


def compare_extraction(row, analysis):
    """Return (verdict, mismatch_notes). verdict is yes/no/unresolved."""
    mism = []
    for col, key, is_list in COMPARE_FIELDS:
        csv_val = row[col]
        json_val = analysis.get(key)
        if is_list:
            exp = json.dumps(json_val, ensure_ascii=False) if json_val is not None else None
            got = csv_val if csv_val != "" else None
            if exp != got:
                mism.append("groupIds: csv=%r json=%r" % (got, exp))
            continue
        exp = json_val
        if isinstance(exp, bool):
            exp_s = "True" if exp else "False"
        elif exp is None:
            exp_s = None
        else:
            exp_s = str(exp)
        got = csv_val if csv_val != "" else None
        if exp_s is None and got is None:
            continue
        if exp_s == got:
            continue
        mism.append("%s: csv=%r json=%r" % (key, got, exp_s))
    if mism:
        return "no", mism
    return "yes", []


# ---------------------------------------------------------------------------
# Context tags (heuristic, frozen-record text only)
# ---------------------------------------------------------------------------
_ONE_SIDED_RE = re.compile(
    r"\b(?:one|1)[\s-]*(?:sided|tailed)\b|single[\s-]*sided", re.I)
_MULT_RE = re.compile(
    r"bonferroni|holm|hochberg|sidak|tukey|dunnett|scheff|benjamini|"
    r"false discovery|\bfdr\b|multiplicit|multiple (?:comparison|testing|endpoint)s?|"
    r"adjust(?:ed|ment|ing)? for multiple|gatekeep|hierarchical test|"
    r"fixed sequence|closed test|correction for multiple", re.I)
_DIFF_TESTCI_RE = re.compile(
    r"one[\s-]*sided.{0,40}(?:two[\s-]*sided|confidence interval)|"
    r"exact (?:confidence|ci)|wilson score|clopper[\s-]*pearson|"
    r"mid[\s-]*p\b|profile likelihood confidence|bootstrap (?:confidence|ci)|"
    r"different (?:test|method).{0,30}confidence|"
    r"confidence interval.{0,40}(?:wald|score|likelihood|bootstrap)|"
    r"(?:wald|score|likelihood|bootstrap).{0,40}confidence interval", re.I)
_DIFF_COMP_RE = re.compile(
    r"per[\s-]*protocol|intent[\s-]*to[\s-]*treat|\bitt\b|"
    r"modified itt|\bmfas\b|full analysis set|safety population|"
    r"evaluable|completer|as[\s-]*treated|subgroup|sub[\s-]*population|"
    r"stratif|adjusted for|covariat|ancova|mmrm|mixed[\s-]*effect|"
    r"propensity|matching|imputation|last observation|\blocb?\b|"
    r"baseline.{0,20}covariate", re.I)
_NONSTD_NULL_RE = re.compile(
    r"non[\s-]*inferiority|equivalence|margin|minimally clinically important|"
    r"mcid|delta of|superiority margin|predefined margin", re.I)


def tag_context(analysis, groups_by_id):
    texts = []
    for k in ("groupDescription", "pValueComment", "statisticalComment",
              "estimateComment", "nonInferiorityComment", "otherAnalysisDescription"):
        v = analysis.get(k)
        if isinstance(v, str) and v.strip():
            texts.append(v)
    for gid in (analysis.get("groupIds") or []):
        g = groups_by_id.get(gid)
        if g:
            for kk in ("title", "description"):
                v = g.get(kk)
                if isinstance(v, str) and v.strip():
                    texts.append(v)
    blob = "\n".join(texts)
    tags = {c: "no" for c in TAG_COLUMNS}
    tags["tag_version_mismatch"] = "not_checked"
    if not blob.strip():
        for c in ("tag_one_sided", "tag_diff_test_ci", "tag_diff_comparison",
                  "tag_multiplicity", "tag_nonstandard_null"):
            tags[c] = "unresolved"
        tags["tag_insufficient_doc"] = "unresolved"
        return tags, "no comment/groupDescription text in frozen record"
    tags["tag_one_sided"] = "yes" if _ONE_SIDED_RE.search(blob) else "unresolved"
    tags["tag_diff_test_ci"] = "yes" if _DIFF_TESTCI_RE.search(blob) else "unresolved"
    tags["tag_diff_comparison"] = "yes" if _DIFF_COMP_RE.search(blob) else "unresolved"
    tags["tag_multiplicity"] = "yes" if _MULT_RE.search(blob) else "unresolved"
    tags["tag_nonstandard_null"] = "yes" if _NONSTD_NULL_RE.search(blob) else "unresolved"
    tags["tag_insufficient_doc"] = "no"
    return tags, None


# ---------------------------------------------------------------------------
# Frozen source access (streaming: per-file zip member read only)
# ---------------------------------------------------------------------------
def load_analysis(zf, nct, i, j):
    name = "%s/%s.json" % (nct[-2:], nct)
    with zf.open(name) as f:
        data = json.loads(f.read().decode("utf-8"))
    try:
        outcome = data["resultsSection"]["outcomeMeasuresModule"]["outcomeMeasures"][i]
        analysis = outcome["analyses"][j]
    except (KeyError, IndexError, TypeError) as e:
        return None, None, "index error: %r" % (e,)
    groups_by_id = {g.get("id"): g for g in (outcome.get("groups") or [])}
    return analysis, groups_by_id, None


def run_review(sample_path=AUDIT_SAMPLE_CSV, zip_path=FROZEN_ZIP):
    rows = list(csv.DictReader(open(sample_path, encoding="utf-8-sig")))
    out_rows = []
    zf = zipfile.ZipFile(zip_path)
    for row in rows:
        nct = row["nctId"]
        i = int(row["outcome_index_i"])
        j = int(row["analysis_index_j"])
        analysis, groups_by_id, err = load_analysis(zf, nct, i, j)
        note_parts = []
        cls_detail = None
        if err:
            ext_v = "unresolved"
            cls_v = "unresolved"
            note_parts.append(err)
            tags = {c: "unresolved" for c in TAG_COLUMNS}
            tags["tag_version_mismatch"] = "not_checked"
        else:
            ext_v, ext_notes = compare_extraction(row, analysis)
            cls_detail = classify_row(
                row["param_family"], row["paramValue_raw"],
                row["ciLowerLimit_raw"], row["ciUpperLimit_raw"],
                row["pValue_raw"])
            if cls_detail["exclusion_reason"]:
                cls_v = "unresolved"
                note_parts.append(
                    "independent re-class excluded (%s) but stratum=%s"
                    % (cls_detail["exclusion_reason"], row["stratum"]))
            elif cls_detail["state"] == row["stratum"]:
                cls_v = "yes"
            else:
                cls_v = "no"
                note_parts.append(
                    "independent re-class=%s (p_class=%s, ci_class=%s) vs stratum=%s"
                    % (cls_detail["state"], cls_detail["p_class"],
                       cls_detail["ci_class"], row["stratum"]))
            if ext_v == "no":
                note_parts.append("field mismatch: " + "; ".join(ext_notes[:3]))
            tags, tag_note = tag_context(analysis, groups_by_id)
            if tag_note:
                note_parts.append(tag_note)
        if note_parts:
            basis = "; ".join(note_parts)
        else:
            basis = ("fields match analyses[%d]; p_class=%s, ci_class=%s -> %s"
                     % (j, cls_detail["p_class"], cls_detail["ci_class"],
                        row["stratum"]))
        words = basis.split()
        if len(words) > 40:
            basis = " ".join(words[:40])
        rec = {
            "stratum": row["stratum"],
            "rank_in_stratum": row["rank_in_stratum"],
            "audit_sha256": row["audit_sha256"],
            "nctId": nct,
            "outcome_index_i": row["outcome_index_i"],
            "analysis_index_j": row["analysis_index_j"],
            "extraction_matches_source": ext_v,
            "classification_follows_rule": cls_v,
        }
        rec.update(tags)
        rec["basis"] = basis
        out_rows.append(rec)
    zf.close()
    return out_rows


def write_outputs(out_rows, out_csv=OUT_CSV, out_md=OUT_MD):
    fields = ["stratum", "rank_in_stratum", "audit_sha256", "nctId",
              "outcome_index_i", "analysis_index_j",
              "extraction_matches_source", "classification_follows_rule"] + \
        TAG_COLUMNS + ["basis"]
    with open(out_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(out_rows)

    lines = []
    lines.append("# M39 section 8 post-seal fixed-sample review - summary\n")
    lines.append(
        "Scope: fixed validation sample of 200 objects (strata A/B/C/U, 50 each) "
        "from `analysis/out/AUDIT_SAMPLE.csv`, compared against the frozen bulk ZIP "
        "`%s` only. No network access; `public-record version mismatch` is "
        "`not_checked` for every row.\n" % os.path.basename(FROZEN_ZIP))
    lines.append(
        "**This is an AI-assisted single-reviewer check, not independent dual "
        "human adjudication; the concordance counts below are not a 'true "
        "statistical error confirmation rate' (PREREG section 8).**\n")

    total = len(out_rows)
    for st in ("A", "B", "C", "U"):
        sub = [r for r in out_rows if r["stratum"] == st]
        lines.append("## Stratum %s (n=%d)" % (st, len(sub)))
        for col, label in (("extraction_matches_source", "extraction matches source"),
                           ("classification_follows_rule", "classification follows rule")):
            c = Counter(r[col] for r in sub)
            lines.append(
                "- %s: yes=%d, no=%d, unresolved=%d"
                % (label, c.get("yes", 0), c.get("no", 0), c.get("unresolved", 0)))
        tag_bits = []
        for tc in TAG_COLUMNS:
            c = Counter(r[tc] for r in sub)
            tag_bits.append(
                "%s: yes=%d/no=%d/unresolved=%d/not_checked=%d"
                % (tc.replace("tag_", ""), c.get("yes", 0), c.get("no", 0),
                   c.get("unresolved", 0), c.get("not_checked", 0)))
        lines.append("- context tags: " + "; ".join(tag_bits))
        lines.append("")

    lines.append("## Overall")
    for col in ("extraction_matches_source", "classification_follows_rule"):
        c = Counter(r[col] for r in out_rows)
        lines.append("- %s: yes=%d, no=%d, unresolved=%d / %d"
                     % (col, c.get("yes", 0), c.get("no", 0),
                        c.get("unresolved", 0), total))
    disag = [r for r in out_rows if r["extraction_matches_source"] == "no"
             or r["classification_follows_rule"] == "no"]
    if disag:
        lines.append("\n## Rows judged 'no'")
        for r in disag:
            lines.append(
                "- %s i=%s j=%s stratum=%s: extraction=%s, classification=%s. %s"
                % (r["nctId"], r["outcome_index_i"], r["analysis_index_j"],
                   r["stratum"], r["extraction_matches_source"],
                   r["classification_follows_rule"], r["basis"]))
    unr = [r for r in out_rows
           if "unresolved" in (r["extraction_matches_source"],
                               r["classification_follows_rule"])]
    if unr:
        lines.append("\n## Rows with an unresolved verdict")
        for r in unr:
            lines.append(
                "- %s i=%s j=%s stratum=%s: %s"
                % (r["nctId"], r["outcome_index_i"], r["analysis_index_j"],
                   r["stratum"], r["basis"]))

    with open(out_md, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def main():
    out_rows = run_review()
    write_outputs(out_rows)
    print("wrote %s (%d rows) and %s" % (OUT_CSV, len(out_rows), OUT_MD))
    c_ext = Counter(r["extraction_matches_source"] for r in out_rows)
    c_cls = Counter(r["classification_follows_rule"] for r in out_rows)
    print("extraction:", dict(c_ext), "classification:", dict(c_cls))


if __name__ == "__main__":
    main()
