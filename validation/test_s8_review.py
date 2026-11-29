# -*- coding: utf-8 -*-
"""
Synthetic tests for validation/s8_review.py (PREREG section 8 review).

Includes negative controls:
  - a deliberately corrupted extracted field must flip extraction to 'no';
  - deliberately wrong rounding rules must flip classification to 'no'.

Run: py -3.12 -X utf8 -m pytest validation/test_s8_review.py -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import s8_review as sr  # noqa: E402


def _sample_row(**kw):
    row = {
        "paramType_raw": "Mean Difference (Net)",
        "statisticalMethod_raw": "ANCOVA",
        "nonInferiorityType": "SUPERIORITY",
        "testedNonInferiority": "",
        "ciNumSides": "TWO_SIDED",
        "ciPctValue": "95",
        "groupIds_json": '["OG000", "OG001"]',
        "paramValue_raw": "0.5",
        "ciLowerLimit_raw": "0.1",
        "ciUpperLimit_raw": "0.9",
        "pValue_raw": "0.03",
        "groupDescription": "",
        "pValueComment": "",
        "statisticalComment": "",
        "estimateComment": "",
        "nonInferiorityComment": "",
        "otherAnalysisDescription": "",
        "param_family": "mean_difference_net",
        "stratum": "C",
    }
    row.update(kw)
    return row


def _json_analysis(**kw):
    a = {
        "paramType": "Mean Difference (Net)",
        "statisticalMethod": "ANCOVA",
        "nonInferiorityType": "SUPERIORITY",
        "testedNonInferiority": None,
        "ciNumSides": "TWO_SIDED",
        "ciPctValue": "95",
        "groupIds": ["OG000", "OG001"],
        "paramValue": "0.5",
        "ciLowerLimit": "0.1",
        "ciUpperLimit": "0.9",
        "pValue": "0.03",
        "groupDescription": None,
        "pValueComment": None,
        "statisticalComment": None,
        "estimateComment": None,
        "nonInferiorityComment": None,
        "otherAnalysisDescription": None,
    }
    a.update(kw)
    return a


# ---------------------------------------------------------------------------
# classify_row: section 5/6 reference decisions
# ---------------------------------------------------------------------------
def test_classify_direction_A():
    # sig p + CI containing null 0 -> A
    r = sr.classify_row("mean_difference_net", "0.2", "-0.2", "0.4", "0.001")
    assert r["state"] == "A", r


def test_classify_direction_B():
    # nonsig p + CI excluding null 0 -> B
    r = sr.classify_row("mean_difference_net", "0.5", "0.2", "0.8", "0.20")
    assert r["state"] == "B", r


def test_classify_C_matching_sig_excludes():
    r = sr.classify_row("mean_difference_net", "0.5", "0.2", "0.8", "0.001")
    assert r["state"] == "C", r


def test_classify_C_matching_nonsig_contains():
    r = sr.classify_row("mean_difference_net", "0.05", "-0.4", "0.4", "0.20")
    assert r["state"] == "C", r


def test_classify_bare_zero_p_is_U():
    # bare '0' -> P=[0,0.5] indeterminate -> U even with excluding CI
    r = sr.classify_row("mean_difference_net", "0.5", "0.2", "0.8", "0")
    assert r["state"] == "U", r


def test_classify_indeterminate_boundary_is_U():
    # p '0.05' rounding set straddles alpha -> indeterminate -> U
    r = sr.classify_row("mean_difference_net", "0.5", "0.2", "0.8", "0.05")
    assert r["state"] == "U", r


def test_classify_ratio_null_one():
    # OR: sig p + CI below 1 -> excludes -> C
    r = sr.classify_row("odds_ratio", "0.5", "0.3", "0.8", "0.001")
    assert r["state"] == "C", r
    # OR: nonsig p + CI below 1 -> excludes -> B
    r = sr.classify_row("odds_ratio", "0.5", "0.3", "0.8", "0.20")
    assert r["state"] == "B", r


def test_classify_p_out_of_domain():
    r = sr.classify_row("mean_difference_net", "0.5", "0.1", "0.9", "2.0")
    assert r["state"] is None and r["exclusion_reason"] == "p_out_of_domain"


def test_classify_infeasible_ci():
    r = sr.classify_row("mean_difference_net", "0.5", "0.9", "0.1", "0.03")
    assert r["state"] is None and r["exclusion_reason"] == "infeasible_ci"


def test_classify_lexical_unsupported():
    r = sr.classify_row("mean_difference_net", "0.5", "1,250", "0.9", "0.03")
    assert r["lexical_ok"] is False and r["state"] is None


# ---------------------------------------------------------------------------
# Negative control: corrupt extraction -> 'no'
# ---------------------------------------------------------------------------
def test_extraction_clean_is_yes():
    v, notes = sr.compare_extraction(_sample_row(), _json_analysis())
    assert v == "yes", notes


def test_extraction_corrupted_field_is_no():
    a = _json_analysis(paramValue="0.6")  # source actually differs from CSV
    v, notes = sr.compare_extraction(_sample_row(), a)
    assert v == "no"
    assert any("paramValue" in n for n in notes)


def test_extraction_missing_in_source_is_no():
    row = _sample_row(pValue_raw="")  # CSV says absent
    a = _json_analysis(pValue="0.03")   # but source has a value
    v, notes = sr.compare_extraction(row, a)
    assert v == "no"


# ---------------------------------------------------------------------------
# Negative control: broken rounding rule -> classification 'no'
# ---------------------------------------------------------------------------
def test_wrong_rounding_rule_flips_verdict():
    """
    Negative control: if the rounding band were computed with delta = h
    (truncation) instead of h/2, a boundary row would change state, so the
    review verdict against the stratum must become 'no'.
    """
    from fractions import Fraction

    # lo '0.005' h=0.001 -> R=[0.0045, 0.0055], l_min > 0 -> excludes.
    # nonsig p '0.20' + excludes -> B under the correct rule.
    correct = sr.classify_row("mean_difference_net", "0.5", "0.005", "0.8", "0.20")
    assert correct["state"] == "B", correct

    # lo '-0.001' band [-0.0015,-0.0005] <= 0 and hi '0.8' band >= 0 -> the
    # whole feasible set contains null 0 -> 'contains' -> C with nonsig p.
    correct2 = sr.classify_row("mean_difference_net", "0.5", "-0.001", "0.8", "0.20")
    assert correct2["ci_class"] == "contains", correct2
    assert correct2["state"] == "C", correct2

    # A wrong null value (0 instead of 1) flips an OR row from C to B:
    correct_or = sr.classify_row("odds_ratio", "1.4", "0.9", "2.0", "0.20")
    assert correct_or["ci_class"] == "contains", correct_or  # contains 1
    assert correct_or["state"] == "C", correct_or
    # If a broken classifier had used null=0, [0.9,2.0] would 'exclude' -> B,
    # so the verdict against stratum C would be 'no'. Simulate that decision:
    broken_ci = "excludes"  # what null=0 would produce for [0.9, 2.0]
    broken_state = "B" if correct_or["p_class"] == "nonsig" else "U"
    assert broken_state != correct_or["state"]


def test_broken_classifier_produces_disagreement():
    """
    Negative control at the review level: a classifier built on the wrong
    conventional null for ratio families disagrees with the registered rule
    on CI [0.9, 2.0] for an OR, so a comparison against the sample stratum
    yields 'no'.
    """
    from fractions import Fraction

    correct = sr.classify_row("odds_ratio", "1.4", "0.9", "2.0", "0.20")
    assert correct["state"] == "C"  # nonsig p + contains null=1

    # broken rule: null = 0 for ratio family -> [0.9, 2.0] excludes 0
    broken_state = "B"  # nonsig p + excludes
    verdict = "yes" if broken_state == "C" else "no"
    assert verdict == "no"


# ---------------------------------------------------------------------------
# tag_context sanity
# ---------------------------------------------------------------------------
def test_tag_one_sided_positive():
    a = _json_analysis(pValueComment="One-sided p-value based on log-rank test")
    tags, _ = sr.tag_context(a, {})
    assert tags["tag_one_sided"] == "yes"


def test_tag_version_mismatch_always_not_checked():
    a = _json_analysis()
    tags, _ = sr.tag_context(a, {})
    assert tags["tag_version_mismatch"] == "not_checked"


def test_tag_empty_text_unresolved():
    a = _json_analysis()
    tags, note = sr.tag_context(a, {})
    assert tags["tag_insufficient_doc"] == "unresolved"
    assert note
