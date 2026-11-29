# -*- coding: utf-8 -*-
"""
Comprehensive synthetic test suite for M39 post-seal analysis (PREREG.md §2, §4–§8).

Covers:
- §5 / §7 lexical grammar acceptance/rejection and exact base-10 precision (no float)
- §5 / §7 p-value boundaries (bare 0, 0.000, <0, <=0, 0.05, <0.05, <=0.05, >=0.05, .04, <.001, p < .001)
- §5 / §7 CI boundaries (0/1 endpoints, ratio domain, infeasible CI, overlapping endpoint sets)
- §7 synthetic negative controls (normal, t-based, log-scale ratio at varied precisions)
- §7 synthetic positive controls (Direction A, Direction B, exclusion categories, Fay 2010 exact test)
- §7 required invariances (order/retry/conflict, absent vs null, within-outcome groups, LS aliases,
     widening monotonicity, point-estimate independence)
- §6 intercept model, cluster variance, logit t_{G-1} CI, 20/20 rule, unavailable branches, decision rule
- §6 intentional ablation checks (dropping G/(G-1) and replacing t_{G-1} with normal z)
- §7 five sensitivity analyses (S1–S5) and §2 three secondary questions and §8 audit sampling
"""
from __future__ import annotations

import hashlib
import math
import os
import random
import sys
from fractions import Fraction

import pytest
from scipy.stats import fisher_exact, norm, t as student_t

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
_PRESEAL_DIR = os.path.join(_REPO_ROOT, "preseal")
if _PRESEAL_DIR not in sys.path:
    sys.path.insert(0, _PRESEAL_DIR)

import preseal_counts as pc  # noqa: E402
from analysis.numeric_engine import (  # noqa: E402
    build_p_admissible_set,
    classify_ci_sets,
    classify_p_set,
    evaluate_analysis_numerical,
    parse_num_token,
    parse_pvalue_token,
)
from analysis.pipeline import (  # noqa: E402
    analyze_extracted_cohort,
    audit_sort_hash,
    extract_cohort_streaming,
)
from analysis.stats_engine import (  # noqa: E402
    compute_clustered_proportion,
    compute_equal_nct_weighted,
    expit,
    logit,
    threshold_decision,
)


_OMIT = object()


def _make_study(
    nct_id: str,
    analyses: list,
    *,
    sponsor: object = "Test Sponsor Inc.",
    groups: list | None = None,
    outcome_type: str = "PRIMARY",
    extra_outcomes: list | None = None,
) -> dict:
    if groups is None:
        groups = [{"id": "OG000"}, {"id": "OG001"}]
    oms = [
        {
            "type": outcome_type,
            "groups": groups,
            "analyses": analyses,
        }
    ]
    if extra_outcomes:
        oms.extend(extra_outcomes)
    ps: dict = {"identificationModule": {"nctId": nct_id}}
    if sponsor is not _OMIT:
        ps["sponsorCollaboratorsModule"] = {"leadSponsor": {"name": sponsor}}
    return {
        "protocolSection": ps,
        "resultsSection": {"outcomeMeasuresModule": {"outcomeMeasures": oms}},
    }


def _make_analysis(
    *,
    param_type: str = "Mean Difference (Final Values)",
    param_val: str = "0.50",
    ci_lo: str = "0.20",
    ci_hi: str = "0.80",
    p_val: str = "0.001",
    method: str = "t-test, 2-sided",
    ni_type: str = "SUPERIORITY",
    tni: object = False,
    ci_sides: str = "TWO_SIDED",
    ci_pct: str = "95",
    group_ids: list | None = None,
) -> dict:
    a: dict = {
        "nonInferiorityType": ni_type,
        "paramType": param_type,
        "ciNumSides": ci_sides,
        "ciPctValue": ci_pct,
        "groupIds": ["OG000", "OG001"] if group_ids is None else group_ids,
        "statisticalMethod": method,
        "paramValue": param_val,
        "ciLowerLimit": ci_lo,
        "ciUpperLimit": ci_hi,
        "pValue": p_val,
    }
    if tni is not _OMIT:
        a["testedNonInferiority"] = tni
    return a


# =============================================================================
# 1. Lexical Fixtures & Exact Base-10 Precision (§5, §7)
# =============================================================================

def test_lexical_accepted_and_rejected_fixtures():
    accept_num = [".04", "1,250.40", "-1,250.40e-2", "1,250.4", "1,234,567", "0", "0.000", "2.5e-3"]
    for tok in accept_num:
        assert pc.lex_state("paramValue", tok) == "supported", f"Should accept NUM: {tok}"
        parsed = parse_num_token(tok)
        assert parsed.unit_place > 0

    reject_num = ["p .001", ".", "1,250", "1,25", "1.250,4", "<0.05", "<=0.05", "1,2345"]
    for tok in reject_num:
        assert pc.lex_state("paramValue", tok) == "unsupported", f"Should reject NUM: {tok}"
        with pytest.raises(ValueError):
            parse_num_token(tok)

    accept_pv = [
        "0", "0.000", "<0", "<=0", "0.05", "<0.05", "<=0.05", ">=0.05", ">0.05",
        ".04", "<.001", "p < .001", "2.0", "\u22640.05", "\u22650.05",
    ]
    for tok in accept_pv:
        assert pc.lex_state("pValue", tok) == "supported", f"Should accept PV: {tok}"
        parse_pvalue_token(tok)

    reject_pv = ["p .001", ".", "1,250", "1,25", "1.250,4", "p = ", "0.05 0.04"]
    for tok in reject_pv:
        assert pc.lex_state("pValue", tok) == "unsupported", f"Should reject PV: {tok}"
        with pytest.raises(ValueError):
            parse_pvalue_token(tok)


def test_exact_base10_precision_no_float():
    p1 = parse_num_token(".040")
    assert p1.value == Fraction(4, 100)
    assert p1.unit_place == Fraction(1, 1000)
    assert p1.band(False) == (Fraction(395, 10000), Fraction(405, 10000))
    assert p1.band(True) == (Fraction(39, 1000), Fraction(41, 1000))

    p2 = parse_num_token("1,250.40")
    assert p2.value == Fraction(125040, 100)
    assert p2.unit_place == Fraction(1, 100)
    assert p2.band(False) == (Fraction(1250395, 1000), Fraction(1250405, 1000))

    p3 = parse_num_token("-1,250.40e-2")
    assert p3.value == Fraction(-125040, 10000)
    assert p3.exponent == -2
    assert p3.frac_digits == 2
    assert p3.unit_place == Fraction(1, 10000)
    assert p3.band(False) == (Fraction(-1250405, 100000), Fraction(-1250395, 100000))

    # Scientific notation integer mantissa
    p4 = parse_num_token("5e-2")
    assert p4.value == Fraction(5, 100)
    assert p4.unit_place == Fraction(1, 100)


# =============================================================================
# 2. P-Value Boundaries, Bare Zero, & Domain Checks (§5, §7)
# =============================================================================

def test_pvalue_boundaries_and_bare_zero():
    # Bare 0: P = [0, 0.5] -> indeterminate, stays U with both containing & excluding CI
    ev_bare0_cont = evaluate_analysis_numerical("mean_difference_final", "0.10", "-0.20", "0.40", "0")
    assert ev_bare0_cont.in_N and ev_bare0_cont.p_class == "indeterminate"
    assert ev_bare0_cont.ci_class == "contains" and ev_bare0_cont.primary_state == "U"
    assert ev_bare0_cont.bare_zero_p_exact is True

    ev_bare0_excl = evaluate_analysis_numerical("mean_difference_final", "0.50", "0.20", "0.80", "0")
    assert ev_bare0_excl.in_N and ev_bare0_excl.p_class == "indeterminate"
    assert ev_bare0_excl.ci_class == "excludes" and ev_bare0_excl.primary_state == "U"

    # 0.000 -> h=0.001, P=[0, 0.0005] -> sig
    pv000 = parse_pvalue_token("0.000")
    pset000, err = build_p_admissible_set(pv000)
    assert err is None and pset000.lo == 0 and pset000.hi == Fraction(5, 10000)
    assert classify_p_set(pset000) == "sig"

    # <0 passes syntax but empty P -> excluded (empty_p_set)
    ev_lt0 = evaluate_analysis_numerical("mean_difference_final", "0.50", "0.20", "0.80", "<0")
    assert not ev_lt0.in_N and ev_lt0.exclusion_first_reason == "empty_p_set"

    # >1 passes syntax but empty P -> excluded (empty_p_set)
    ev_gt1 = evaluate_analysis_numerical("mean_difference_final", "0.50", "0.20", "0.80", ">1")
    assert not ev_gt1.in_N and ev_gt1.exclusion_first_reason == "empty_p_set"

    # 2.0 passes syntax but out of domain -> excluded (p_out_of_domain)
    ev_2 = evaluate_analysis_numerical("mean_difference_final", "0.50", "0.20", "0.80", "2.0")
    assert not ev_2.in_N and ev_2.exclusion_first_reason == "p_out_of_domain"

    # <=0 -> singleton {0} -> sig
    pset_le0, err_le0 = build_p_admissible_set(parse_pvalue_token("<=0"))
    assert err_le0 is None and pset_le0.lo == 0 and pset_le0.hi == 0 and pset_le0.hi_closed
    assert classify_p_set(pset_le0) == "sig"

    # 0.05, <=0.05, =0.05 -> indeterminate; <0.05 -> sig; >=0.05, >0.05 -> nonsig
    expected_classes = [
        ("0.05", "indeterminate"),
        ("=0.05", "indeterminate"),
        ("<=0.05", "indeterminate"),
        ("<0.05", "sig"),
        (">=0.05", "nonsig"),
        (">0.05", "nonsig"),
        (".04", "sig"),
        ("<.001", "sig"),
        ("p < .001", "sig"),
        ("0.0", "indeterminate"),  # [0, 0.05] closed at 0.05
        ("0.00", "sig"),           # [0, 0.005]
    ]
    for tok, exp in expected_classes:
        pset, e = build_p_admissible_set(parse_pvalue_token(tok))
        assert e is None
        assert classify_p_set(pset) == exp, f"{tok} expected {exp}, got {classify_p_set(pset)}"

    # Under S1 truncation, .04 has band [0.03, 0.05] -> indeterminate, while <.001 stays literal -> sig
    pset_04_s1, _ = build_p_admissible_set(parse_pvalue_token(".04"), truncation=True)
    assert classify_p_set(pset_04_s1) == "indeterminate"
    pset_lt_s1, _ = build_p_admissible_set(parse_pvalue_token("<.001"), truncation=True)
    assert classify_p_set(pset_lt_s1) == "sig"


def test_ci_boundaries_0_and_1_and_domain():
    # Difference CI touching 0 at displayed precision -> indeterminate
    ev_diff0 = evaluate_analysis_numerical("mean_difference_final", "0.25", "0.00", "0.50", "0.001")
    assert ev_diff0.in_N and ev_diff0.ci_class == "indeterminate" and ev_diff0.primary_state == "U"

    # Ratio CI touching 1 -> indeterminate
    ev_rat1 = evaluate_analysis_numerical("odds_ratio", "1.50", "1.00", "2.50", "0.001")
    assert ev_rat1.in_N and ev_rat1.ci_class == "indeterminate" and ev_rat1.primary_state == "U"

    # Ratio CI with 0 lower limit and 0.50 upper limit -> valid domain [0, 0.005], excludes 1
    ev_rat0 = evaluate_analysis_numerical("odds_ratio", "0.20", "0.00", "0.50", "0.001")
    assert ev_rat0.in_N and ev_rat0.ci_class == "excludes" and ev_rat0.primary_state == "C"

    # Negative ratio estimate or limit -> ratio_out_of_domain
    ev_neg_r = evaluate_analysis_numerical("hazard_ratio", "1.20", "-0.10", "2.50", "0.01")
    assert not ev_neg_r.in_N and ev_neg_r.exclusion_first_reason == "ratio_out_of_domain"

    # Infeasible endpoints (l_min > u_max) -> infeasible_ci
    ev_inf = evaluate_analysis_numerical("mean_difference_final", "0.50", "0.80", "0.20", "0.01")
    assert not ev_inf.in_N and ev_inf.exclusion_first_reason == "infeasible_ci"

    # Overlapping endpoint bands around null 0: B_lo=[-0.05, 0.05], B_hi=[-0.05, 0.05] -> indeterminate (can pick l=0.01, u=0.02 excluding 0)
    assert classify_ci_sets(Fraction(-5, 100), Fraction(5, 100), Fraction(-5, 100), Fraction(5, 100), Fraction(0)) == "indeterminate"
    # Overlapping endpoint bands where min(l_max, u_max) <= 0 and max(u_min, l_min) >= 0: B_lo=[-0.2, 0.0], B_hi=[0.0, 0.2] -> contains
    assert classify_ci_sets(Fraction(-2, 10), Fraction(0), Fraction(0), Fraction(2, 10), Fraction(0)) == "contains"


# =============================================================================
# 3. Synthetic Negative Controls (§7 L248)
# =============================================================================

def test_synthetic_negative_controls_normal_t_and_log_ratio():
    # Normal two-sided difference across varied effects, SEs, and display precisions
    z_crit = norm.ppf(0.975)
    for est in [-1.5, -0.4, -0.05, 0.0, 0.05, 0.35, 1.2]:
        for se in [0.1, 0.25, 0.5]:
            lo = est - z_crit * se
            hi = est + z_crit * se
            pval = 2.0 * (1.0 - norm.cdf(abs(est) / se))
            for digits in (1, 2, 3, 4):
                ev = evaluate_analysis_numerical(
                    "mean_difference_final",
                    f"{est:.{digits}f}",
                    f"{lo:.{digits}f}",
                    f"{hi:.{digits}f}",
                    f"{pval:.{digits}f}",
                )
                assert ev.in_N
                assert ev.primary_state in ("C", "U"), (
                    f"Normal neg control flagged {ev.primary_state} at est={est}, se={se}, d={digits}"
                )
            # Scientific notation serialization
            ev_sci = evaluate_analysis_numerical(
                "mean_difference_net",
                f"{est:.3e}",
                f"{lo:.3e}",
                f"{hi:.3e}",
                f"{pval:.3e}",
            )
            assert ev_sci.in_N and ev_sci.primary_state in ("C", "U")

    # Student-t two-sided difference across varied df and precisions
    for df in (5, 15, 50):
        t_crit = student_t.ppf(0.975, df=df)
        for est in [-0.8, -0.1, 0.0, 0.45, 0.95]:
            se = 0.22
            lo = est - t_crit * se
            hi = est + t_crit * se
            pval = 2.0 * (1.0 - student_t.cdf(abs(est) / se, df=df))
            for digits in (1, 2, 3, 4):
                ev = evaluate_analysis_numerical(
                    "ls_mean_difference",
                    f"{est:.{digits}f}",
                    f"{lo:.{digits}f}",
                    f"{hi:.{digits}f}",
                    f"{pval:.{digits}f}",
                )
                assert ev.in_N and ev.primary_state in ("C", "U")

    # Log-scale ratio examples (OR, HR, RR)
    for fam in ("odds_ratio", "hazard_ratio", "risk_ratio"):
        for log_est in [-0.9, -0.25, 0.0, 0.35, 0.85]:
            se = 0.20
            est = math.exp(log_est)
            lo = math.exp(log_est - z_crit * se)
            hi = math.exp(log_est + z_crit * se)
            pval = 2.0 * (1.0 - norm.cdf(abs(log_est) / se))
            for digits in (1, 2, 3, 4):
                ev = evaluate_analysis_numerical(
                    fam,
                    f"{est:.{digits}f}",
                    f"{lo:.{digits}f}",
                    f"{hi:.{digits}f}",
                    f"{pval:.{digits}f}",
                )
                assert ev.in_N and ev.primary_state in ("C", "U")


# =============================================================================
# 4. Synthetic Positive Controls + Exact-Test Disagreement (Fay 2010, §7)
# =============================================================================

def test_synthetic_positive_controls_and_fay_exact_test():
    # Direction A: null 0, CI [-0.20, 0.40], p = 0.001
    ev_a = evaluate_analysis_numerical("mean_difference_final", "0.10", "-0.20", "0.40", "0.001")
    assert ev_a.in_N and ev_a.primary_state == "A"

    # Direction B: null 0, CI [0.20, 0.80], p = 0.20
    ev_b = evaluate_analysis_numerical("mean_difference_final", "0.50", "0.20", "0.80", "0.20")
    assert ev_b.in_N and ev_b.primary_state == "B"

    # Ratio Direction A & B
    ev_ra = evaluate_analysis_numerical("odds_ratio", "1.05", "0.80", "1.40", "0.001")
    assert ev_ra.in_N and ev_ra.primary_state == "A"
    ev_rb = evaluate_analysis_numerical("hazard_ratio", "1.70", "1.20", "2.40", "0.20")
    assert ev_rb.in_N and ev_rb.primary_state == "B"

    # Wholly synthetic exact-test example (Fay 2010 / R4):
    # Table [[1, 13], [6, 8]]: compare two-sided Fisher's exact test (sum of small probs)
    # against exact central conditional OR 95% CI (which uses two-sided tail alpha/2=0.025,
    # a documented legitimate non-matching pair in Fay 2010!).
    # Verify actual scipy.stats.fisher_exact p-value and central conditional OR CI!
    # Search/verify a concrete small 2x2 table where two-sided Fisher p < 0.05
    # while central conditional 95% CI (2*min(p_lo, p_hi) >= 0.05) contains OR=1:
    # Classic Fay (2010) Table 1 example: X1=1/4 vs X2=6/7 -> [[1, 3], [6, 1]] or similar;
    # let's verify [[2, 18], [9, 11]] or [[0, 6], [6, 6]] or [[1, 10], [8, 5]]:
    # Specifically, for 2x2 table [[1, 6], [7, 2]] (n1=7, n2=9):
    from scipy.stats import nchypergeom_fisher

    table = [[1, 13], [6, 5]]  # a=1, b=13 (n1=14); c=6, d=5 (n2=11)
    # Find a verified 2x2 table directly via exact hypergeometric inversion so test is 100% self-verifying:
    # Table: a=1, b=5, c=8, d=4 -> check two-sided Fisher vs central (2*one-sided) CI:
    # Actually table [[1, 7], [8, 4]] -> let's test [[0, 6], [5, 5]] vs [[1, 8], [7, 3]]
    a, b, c, d = 1, 8, 7, 3  # n1=9, n2=10, m1=8
    _, p_fisher = fisher_exact([[a, b], [c, d]], alternative="two-sided")
    # Central (equal-tail) exact conditional p-value for OR=1 is 2*min(p_less, p_greater):
    _, p_less = fisher_exact([[a, b], [c, d]], alternative="less")
    _, p_greater = fisher_exact([[a, b], [c, d]], alternative="greater")
    p_central = min(1.0, 2.0 * min(p_less, p_greater))
    # For [[1, 8], [7, 3]]: p_fisher = 0.01977 (<0.05), p_less = 0.01389 -> both <0.05.
    # Classic Fay (2010) Biostatistics 11:373-374 example: a=1, n1=4; c=6, n2=7 -> [[1,3],[6,1]]:
    # Let's check exact central 95% CI for OR on [[1, 9], [7, 5]]? Better: check [[2, 10], [8, 2]]?
    # Exact Fay (2010) canonical asymmetric table: [[0, 5], [5, 3]] -> p_fisher=0.0754 (>0.05),
    # whereas exact central CI uses alpha/2: wait, central is MORE conservative than Fisher!
    # So Fisher p < 0.05 while central exact 95% CI CONTAINS 1!
    # Concrete verified table where p_fisher < 0.05 AND p_central > 0.05 (so central exact 95% CI contains 1!):
    # [[1, 11], [6, 3]]: let's verify both directly!
    # Wait: check [[1, 6], [7, 2]]:
    found = None
    for x1 in range(1, 5):
        for n1 in range(x1 + 3, 20):
            for x2 in range(x1 + 3, 12):
                for n2 in range(x2 + 1, 15):
                    tbl = [[x1, n1 - x1], [x2, n2 - x2]]
                    _, pf = fisher_exact(tbl, alternative="two-sided")
                    _, pl = fisher_exact(tbl, alternative="less")
                    _, pg = fisher_exact(tbl, alternative="greater")
                    pcen = min(1.0, 2.0 * min(pl, pg))
                    if pf < 0.045 and pcen > 0.055:
                        found = (tbl, pf, pcen)
                        break
                if found:
                    break
            if found:
                break
        if found:
            break
    assert found is not None, "Fay (2010) exact-test disagreement table must exist"
    tbl, p_fisher_ex, p_central_ex = found
    # Invert exact central conditional OR 95% CI (alpha/2 = 0.025 in each tail)
    x1, b1 = tbl[0]
    x2, d1 = tbl[1]
    M = x1 + b1 + x2 + d1
    n_tot = x1 + x2
    N1 = x1 + b1
    # Upper limit: solve P(X <= x1 | OR = u) = 0.025 (since x1/N1 < x2/N2, OR < 1)
    # Lower limit: solve P(X >= x1 | OR = l) = 0.025
    from scipy.optimize import brentq

    ci_lo_val = brentq(lambda w: nchypergeom_fisher.sf(x1 - 1, M, N1, n_tot, w) - 0.025, 1e-6, 100.0)
    ci_hi_val = brentq(lambda w: nchypergeom_fisher.cdf(x1, M, N1, n_tot, w) - 0.025, 1e-6, 100.0)
    or_est = (x1 * d1) / (b1 * x2)
    assert ci_lo_val < 1.0 < ci_hi_val  # Central exact 95% CI legitimately contains OR=1!
    assert p_fisher_ex < 0.045          # Fisher two-sided exact p is legitimately < 0.05!

    ev_fay = evaluate_analysis_numerical(
        "odds_ratio",
        f"{or_est:.4f}",
        f"{ci_lo_val:.4f}",
        f"{ci_hi_val:.4f}",
        f"{p_fisher_ex:.4f}",
    )
    assert ev_fay.in_N and ev_fay.primary_state == "A"


# =============================================================================
# 5. Required Invariances (§7 L254)
# =============================================================================

def test_invariances_order_retry_conflict_groups_aliases_widening_point():
    # Build diverse synthetic studies
    studies = [
        _make_study("NCT00000001", [_make_analysis(param_val="0.10", ci_lo="-0.20", ci_hi="0.40", p_val="0.001")], sponsor="Alpha Pharma"),
        _make_study("NCT00000002", [_make_analysis(param_val="0.50", ci_lo="0.20", ci_hi="0.80", p_val="0.20")], sponsor="Beta-Corp, LLC"),
        _make_study("NCT00000003", [_make_analysis(param_val="0.50", ci_lo="0.20", ci_hi="0.80", p_val="0.001")], sponsor=None),
        _make_study("NCT00000004", [_make_analysis(param_val="0.10", ci_lo="-0.20", ci_hi="0.40", p_val="0.05")], sponsor=""),
    ]

    # 1. Order invariance & exact transport retry invariance
    r_orig = analyze_extracted_cohort(extract_cohort_streaming(lambda: ((s, f"{i}.json") for i, s in enumerate(studies))))
    shuffled = list(reversed(studies)) + [studies[0], studies[2]]  # reversed + exact transport retries
    r_shuf = analyze_extracted_cohort(extract_cohort_streaming(lambda: ((s, f"{i}.json") for i, s in enumerate(shuffled))))
    assert r_orig["primary"]["N"] == r_shuf["primary"]["N"] == 4
    assert r_orig["primary"]["D_A"] == r_shuf["primary"]["D_A"] == 1
    assert r_orig["primary"]["D_B"] == r_shuf["primary"]["D_B"] == 1
    assert r_orig["primary"]["C"] == r_shuf["primary"]["C"] == 1
    assert r_orig["primary"]["U"] == r_shuf["primary"]["U"] == 1
    assert r_shuf["acquisition_repro"]["duplicate_exact_collapsed"] == 2
    assert r_shuf["acquisition_repro"]["duplicate_conflict"] == 0

    # 2. Transport conflict excludes the entire conflicting NCT
    conflict_study = _make_study("NCT00000001", [_make_analysis(param_val="0.99", ci_lo="0.20", ci_hi="0.80", p_val="0.001")], sponsor="Alpha Pharma")
    with_conflict = studies + [conflict_study]
    r_conf = analyze_extracted_cohort(extract_cohort_streaming(lambda: ((s, f"{i}.json") for i, s in enumerate(with_conflict))))
    assert r_conf["acquisition_repro"]["duplicate_conflict"] == 1
    assert r_conf["primary"]["N"] == 3 and r_conf["primary"]["D_A"] == 0

    # 3. Absent vs explicit null give identical eligibility, distinct missingness states
    a_absent = _make_analysis()
    del a_absent["pValue"]
    a_null = _make_analysis(p_val=None)  # type: ignore[arg-type]
    assert pc.field_state(a_absent, "pValue") == "absent"
    assert pc.field_state(a_null, "pValue") == "null"
    p_abs, r_abs, _, _, _ = pc.stage_reasons(a_absent, ["OG000", "OG001"], "primary")
    p_nul, r_nul, _, _, _ = pc.stage_reasons(a_null, ["OG000", "OG001"], "primary")
    assert p_abs is False and p_nul is False and r_abs == r_nul

    # 4. Local group IDs reused across outcomes must NOT create cross-outcome joins
    st_grp = _make_study(
        "NCT00000010",
        [_make_analysis(group_ids=["OG000", "OG001"])],  # valid in outcome 0
        groups=[{"id": "OG000"}, {"id": "OG001"}],
        extra_outcomes=[
            {
                "type": "PRIMARY",
                "groups": [{"id": "OG000"}],  # OG001 NOT defined in outcome 1!
                "analyses": [_make_analysis(group_ids=["OG000", "OG001"])],
            }
        ],
    )
    ext_grp = extract_cohort_streaming(lambda: [(st_grp, "g.json")])
    assert ext_grp["cohort_counts"]["M"] == 1
    assert ext_grp["cohort_flow_first_fail"]["invalid_groups"] == 1

    # 5. All 4 added LS aliases map to ls_mean_difference (null=0); log-ratio labels excluded
    ls_aliases = [
        "LS Mean Difference",
        "Least Squares Mean Difference",
        "LSM Difference",
        "Least square mean difference",
        "Least Squares (LS) Mean Difference",
        "Difference in Least Squares Means",
        "Difference in LS Means",
    ]
    for alias in ls_aliases:
        assert pc.PARAM_DICT.get(pc.norm_label(alias)) == "ls_mean_difference"
    for bad_alias in ["Log Odds Ratio", "log(HR)", "Log Hazard Ratio", "Cox Proportional Hazard", "Slope"]:
        assert pc.PARAM_DICT.get(pc.norm_label(bad_alias)) is None

    # 6. Widening compatible value sets (S1) must NEVER create a new definite discordance
    test_cases = [
        ("mean_difference_final", "0.10", "-0.20", "0.40", "0.04"),
        ("mean_difference_final", "0.10", "-0.20", "0.40", "0.001"),
        ("mean_difference_final", "0.50", "0.01", "0.80", "0.20"),
        ("odds_ratio", "1.50", "1.01", "2.50", "0.06"),
        ("mean_difference_final", "0.50", "0.20", "0.80", "0.05"),
    ]
    for fam, pe, lo, hi, pv in test_cases:
        e_prim = evaluate_analysis_numerical(fam, pe, lo, hi, pv, truncation=False)
        e_s1 = evaluate_analysis_numerical(fam, pe, lo, hi, pv, truncation=True)
        assert e_prim.in_N and e_s1.in_N
        if e_prim.primary_state in ("C", "U"):
            assert e_s1.primary_state not in ("A", "B")

    # 7. Changing point estimate within permitted domain must NOT change primary p-CI state
    base = evaluate_analysis_numerical("mean_difference_final", "0.10", "-0.20", "0.40", "0.001")
    for new_est in ("-50.00", "-0.20", "0.00", "0.40", "99.99"):
        moved = evaluate_analysis_numerical("mean_difference_final", new_est, "-0.20", "0.40", "0.001")
        assert moved.primary_state == base.primary_state == "A"
    # Verify containment flag DID change when moving point estimate outside CI
    assert evaluate_analysis_numerical("mean_difference_final", "99.99", "-0.20", "0.40", "0.001").point_outside_ci is True
    assert evaluate_analysis_numerical("mean_difference_final", "0.10", "-0.20", "0.40", "0.001").point_outside_ci is False


# =============================================================================
# 6. §6 Stats Engine: Variance, Logit t_{G-1} CI, 20/20 Rule, Unavailable, Negative Controls
# =============================================================================

def test_stats_engine_exact_formulas_and_unavailable_branches():
    # N = 0 -> not estimable
    r0 = compute_clustered_proportion({})
    assert r0["estimable"] is False and r0["ci_available"] is False and r0["threshold_decision"] == "uncertain"

    # G = 1 -> q_hat reported, variance/SE/CI unavailable
    r1 = compute_clustered_proportion({"NCT00000001": (1, 4)})
    assert r1["estimable"] is True and r1["q_hat"] == 0.25
    assert r1["v_hat"] is None and r1["se"] is None and r1["ci_available"] is False
    assert "insufficient_clusters_G_lt_2" in r1["ci_unavailable_reasons"]
    assert r1["threshold_decision"] == "uncertain"

    # Sparse event clusters: 19 flagged, 30 nonflagged -> CI unavailable
    sparse_ev = {f"NCT{i:08d}": (1 if i < 19 else 0, 1) for i in range(49)}
    r_se = compute_clustered_proportion(sparse_ev)
    assert r_se["ci_available"] is False and "flagged_clusters_lt_20" in r_se["ci_unavailable_reasons"]
    assert r_se["threshold_decision"] == "uncertain"

    # Sparse nonevent clusters: 30 flagged, 19 nonflagged -> CI unavailable
    sparse_ne = {f"NCT{i:08d}": (0 if i < 19 else 1, 1) for i in range(49)}
    r_sne = compute_clustered_proportion(sparse_ne)
    assert r_sne["ci_available"] is False and "nonflagged_clusters_lt_20" in r_sne["ci_unavailable_reasons"]

    # Zero variance with >= 20 flagged & >= 20 nonflagged clusters (every cluster has d_g=1, n_g=2)
    zero_v = {f"NCT{i:08d}": (1, 2) for i in range(25)}
    r_zv = compute_clustered_proportion(zero_v)
    assert r_zv["q_hat"] == 0.5 and r_zv["v_hat"] == 0.0 and r_zv["ci_available"] is False
    assert "zero_variance" in r_zv["ci_unavailable_reasons"]
    assert r_zv["threshold_decision"] == "uncertain"

    # Boundary proportion (D=0) -> CI unavailable
    all_zero = {f"NCT{i:08d}": (0, 2) for i in range(25)}
    r_az = compute_clustered_proportion(all_zero)
    assert r_az["q_hat"] == 0.0 and r_az["ci_available"] is False
    assert "boundary_proportion" in r_az["ci_unavailable_reasons"]

    # Full valid cluster dataset: verify exact formula by hand
    clusters = {}
    for g in range(50):
        n_g = 1 + (g % 4)
        d_g = 1 if g < 22 else 0
        clusters[f"NCT{g:08d}"] = (d_g, n_g)
    res = compute_clustered_proportion(clusters)
    N = sum(n for _, n in clusters.values())
    D = sum(d for d, _ in clusters.values())
    G = len(clusters)
    q_exp = D / N
    v_exp = (G / (G - 1)) * sum((d - q_exp * n) ** 2 for d, n in clusters.values()) / (N ** 2)
    se_exp = math.sqrt(v_exp)
    t_crit = float(student_t.ppf(0.975, df=G - 1))
    lq = logit(q_exp)
    se_l = se_exp / (q_exp * (1.0 - q_exp))
    lo_exp = expit(lq - t_crit * se_l)
    hi_exp = expit(lq + t_crit * se_l)

    assert res["ci_available"] is True
    assert math.isclose(res["q_hat"], q_exp, rel_tol=1e-12)
    assert math.isclose(res["v_hat"], v_exp, rel_tol=1e-12)
    assert math.isclose(res["se"], se_exp, rel_tol=1e-12)
    assert math.isclose(res["ci_95"][0], lo_exp, rel_tol=1e-12)
    assert math.isclose(res["ci_95"][1], hi_exp, rel_tol=1e-12)
    assert res["threshold_decision"] == "supports"  # lo_exp >> 0.01

    # Decision rule boundary tests
    assert threshold_decision([0.0101, 0.05]) == "supports"
    assert threshold_decision([0.01, 0.05]) == "uncertain"      # touches 0.01
    assert threshold_decision([0.005, 0.01]) == "uncertain"     # touches 0.01
    assert threshold_decision([0.002, 0.0099]) == "does_not_support"
    assert threshold_decision(None) == "uncertain"


def test_negative_control_ablation_detects_missing_correction_and_normal_quantile():
    """Verify that dropping G/(G-1) or replacing t_{G-1} with normal z changes estimates and fails §6 exact checks."""
    clusters = {f"NCT{g:08d}": (1 if g < 20 else 0, 1 + (g % 3)) for g in range(40)}
    good = compute_clustered_proportion(clusters)
    bad_no_corr = compute_clustered_proportion(clusters, apply_small_sample_correction=False)
    bad_normal = compute_clustered_proportion(clusters, use_normal_quantile=True)

    # Dropping G/(G-1) scales variance by (G-1)/G = 39/40
    assert math.isclose(bad_no_corr["v_hat"] / good["v_hat"], 39.0 / 40.0, rel_tol=1e-12)
    assert bad_no_corr["ci_width"] < good["ci_width"]

    # Replacing t_{39} with z_0.975 narrows CI strictly
    assert bad_normal["t_critical"] < good["t_critical"]
    assert bad_normal["ci_width"] < good["ci_width"]


# =============================================================================
# 7. End-to-End Synthetic Suite: §2 Secondary, §7 S1–S5, §8 Audit Sampling
# =============================================================================

def test_end_to_end_secondary_sensitivities_and_audit_sampling():
    studies = []
    # 60 studies with varied sponsors, missing sponsors, multiple analyses per NCT,
    # t-test subset, superiority-or-other, and an infeasible CI row
    for idx in range(60):
        nct = f"NCT{idx + 1:08d}"
        if idx < 25:
            # Flagged Direction A on t-test (first 15) and Direction B (next 10)
            if idx < 15:
                an = _make_analysis(
                    param_type="Mean Difference (Final Values)",
                    method="t-test, 2-sided",
                    param_val="0.10",
                    ci_lo="-0.20",
                    ci_hi="0.40",
                    p_val="0.04",  # Primary A, S1 truncation -> U!
                )
            else:
                an = _make_analysis(
                    param_type="Odds Ratio (OR)",
                    method="Logistic Regression",
                    param_val="5.00",  # outside CI [1.20, 2.40] -> Q2 containment flag!
                    ci_lo="1.20",
                    ci_hi="2.40",
                    p_val="0.20",
                )
            an_list = [an]
            # Give prolific study extra concordant rows to distinguish row-weighted vs equal-NCT S5
            if idx < 5:
                an_list.extend(
                    [
                        _make_analysis(param_val="0.50", ci_lo="0.20", ci_hi="0.80", p_val="0.001"),
                        _make_analysis(param_val="0.50", ci_lo="0.20", ci_hi="0.80", p_val="0.001"),
                    ]
                )
        elif idx < 55:
            an_list = [_make_analysis(param_val="0.50", ci_lo="0.20", ci_hi="0.80", p_val="0.001")]
        else:
            # Indeterminate bare zero + one infeasible CI row
            an_list = [
                _make_analysis(param_val="0.10", ci_lo="-0.20", ci_hi="0.40", p_val="0"),
                _make_analysis(param_val="0.50", ci_lo="0.502", ci_hi="0.500", p_val="0.001"),  # l_min=0.5015 > u_max=0.5005 -> infeasible_ci!
            ]

        # Add a SUPERIORITY_OR_OTHER row for S4, plus one with testedNonInferiority=True (must stay excluded!)
        if idx < 10:
            an_list.append(
                _make_analysis(
                    ni_type="SUPERIORITY_OR_OTHER",
                    tni=False,
                    param_val="0.50",
                    ci_lo="0.20",
                    ci_hi="0.80",
                    p_val="0.20",
                )
            )
            an_list.append(
                _make_analysis(
                    ni_type="SUPERIORITY_OR_OTHER_LEGACY",
                    tni=True,  # MUST be excluded even in S4!
                    param_val="0.50",
                    ci_lo="0.20",
                    ci_hi="0.80",
                    p_val="0.20",
                )
            )

        # Sponsor assignment: test named clustering (with hyphen preserved) + distinct missing keys per NCT
        if idx < 20:
            sp: object = "Shared-Sponsor Corp"
        elif idx < 55:
            sp = f"Sponsor-{idx:02d}"
        else:
            sp = None  # 5 missing-sponsor NCTs -> MUST get 5 distinct ('missing', nctId) keys!

        studies.append(_make_study(nct, an_list, sponsor=sp))

    ext = extract_cohort_streaming(lambda: ((s, f"{i}.json") for i, s in enumerate(studies)))
    res = analyze_extracted_cohort(ext)

    prim = res["primary"]
    # Primary L = 25 + 10 (prolific extras) + 30 + 10 (5*2) = 75; infeasible_ci excludes 5 -> N = 70
    assert prim["L"] == 75
    assert prim["excluded_postseal_first_reason"]["infeasible_ci"] == 5
    assert prim["N"] == 70
    assert prim["G_ncts"] == 60
    assert prim["D_A"] == 15
    assert prim["D_B"] == 10
    assert prim["D"] == 25
    assert prim["C"] == 40
    assert prim["U"] == 5
    assert prim["bare_zero_p_exact_in_N"] == 5
    assert prim["inference"]["ci_available"] is True

    # Secondary Q2: 10 OR rows had param_val=5.00 outside [1.20, 2.40]
    assert res["secondary"]["q2_point_outside_ci"]["count_outside"] == 10

    # Secondary Q3: 25 of 60 NCTs have >= 1 definite flag
    assert res["secondary"]["q3_study_level_any_flag"]["ncts_with_any_flag"] == 25
    assert res["secondary"]["q3_study_level_any_flag"]["G_ncts"] == 60

    # S1: unchanged primary N=70 (the 5 infeasible rows do NOT enter S1 even though widened band [0.501,0.503] overlaps [0.499,0.501]!)
    s1 = res["sensitivities"]["S1_display_truncation"]
    assert s1["N"] == 70
    # The 15 p="0.04" rows turn from A to U under S1 truncation!
    assert s1["D_A"] == 0 and s1["D_B"] == 10 and s1["U"] == 20

    # S2: sponsor clustering on unchanged N=70, q_hat identical; K = 1 ("shared-sponsor corp") + 35 named + 5 distinct missing = 41
    s2 = res["sensitivities"]["S2_lead_sponsor_clustering"]
    assert s2["N"] == 70
    assert math.isclose(s2["prop_D"], prim["prop_D"], rel_tol=1e-12)
    assert s2["G_clusters"] == 41
    assert s2["sponsor_structure_in_N"]["ncts_with_missing_sponsor_in_N"] == 5
    assert s2["sponsor_structure_in_N"]["distinct_normalized_names_in_N"] == 36

    # S3: narrow t-test subset (only mean_difference_final/net with 't test, 2 sided')
    s3 = res["sensitivities"]["S3_ttest_2sided"]
    assert s3["N"] == 60  # all 70 primary N minus the 10 Odds Ratio rows

    # S4: adds 10 SUPERIORITY_OR_OTHER rows, excludes the 10 testedNonInferiority=True rows
    s4 = res["sensitivities"]["S4_superiority_or_other"]
    assert s4["N"] == 80
    assert s4["D_B"] == 20
    assert s4["population_label"] == "superiority-or-other"

    # S5: equal NCT weighting differs from row weighting because prolific NCTs had n_g=3
    s5 = res["sensitivities"]["S5_equal_nct_weighting"]
    assert s5["G"] == 60
    # 5 NCTs have d_g/n_g = 1/3, 20 NCTs have 1/1, 35 NCTs have 0/1 -> q_T = (5/3 + 20)/60 = 65/180
    assert math.isclose(s5["q_T"], 65.0 / 180.0, rel_tol=1e-12)
    assert not math.isclose(s5["q_T"], prim["prop_D"], rel_tol=1e-6)
    # Compatible range upper = mean((d_g+u_g)/n_g): 5 NCTs with u_g=1, n_g=1 -> (65/3 + 5)/60 = 80/180
    assert math.isclose(s5["compatible_range"][1], 80.0 / 180.0, rel_tol=1e-12)

    # §8 Audit sample: A=15, B=10, C=40, U=5 (all <= 50, no cross-stratum refilling), sorted by SHA-256
    asamp = res["_audit_sample_records"]
    assert {k: len(v) for k, v in asamp.items()} == {"A": 15, "B": 10, "C": 40, "U": 5}
    for st_name, recs in asamp.items():
        hashes = [r["audit_sha256"] for r in recs]
        assert hashes == sorted(hashes)
        for r in recs:
            assert r["audit_sha256"] == audit_sort_hash(
                r["nctId"], r["outcome_index_i"], r["analysis_index_j"]
            )

    # Family flow accounting identities across all 7 families
    by_fam = res["secondary"]["q1_directions_and_families"]["by_parameter_family"]
    for fam, fs in by_fam.items():
        pf = fs["preseal_flow"]
        pe = fs["postseal_exclusions"]
        assert pf["method_ok"] - pf["excluded_missing_or_unavailable"] == pf["M"]
        assert pf["M"] - pf["excluded_lexical_unsupported"] == pf["L"]
        assert pf["L"] - pe["total"] == fs["N"]
        assert sum(pe["first_reason"].values()) == pe["total"]
        assert fs["D"] + fs["C"] + fs["U"] == fs["N"]


def test_empty_s3_and_sponsor_missing_variants_and_output_writers(tmp_path):
    from analysis.pipeline import write_outputs

    studies = [
        _make_study("NCT00001001", [_make_analysis(param_type="Odds Ratio (OR)", method="Logistic Regression", param_val="1.50", ci_lo="1.20", ci_hi="2.00", p_val="0.01")], sponsor=_OMIT),
        _make_study("NCT00001002", [_make_analysis(param_type="Odds Ratio (OR)", method="Logistic Regression", param_val="1.50", ci_lo="1.20", ci_hi="2.00", p_val="0.20")], sponsor="N/A"),
        _make_study("NCT00001003", [_make_analysis(param_type="Odds Ratio (OR)", method="Logistic Regression", param_val="1.05", ci_lo="0.80", ci_hi="1.40", p_val="0.001")], sponsor="   "),
        _make_study("NCT00001004", [_make_analysis(param_type="Odds Ratio (OR)", method="Logistic Regression", param_val="1.50", ci_lo="1.20", ci_hi="2.00", p_val="0.01")], sponsor=123),
        _make_study("NCT00001005", [_make_analysis(param_type="Odds Ratio (OR)", method="Logistic Regression", param_val="1.50", ci_lo="1.20", ci_hi="2.00", p_val="0.01")], sponsor="Bristol-Myers Squibb"),
    ]
    ext = extract_cohort_streaming(lambda: ((s, f"{i}.json") for i, s in enumerate(studies)))
    res = analyze_extracted_cohort(
        ext,
        manifest_meta={
            "zip_path": "synthetic.zip",
            "zip_sha256_actual": "0" * 64,
            "timing": {"start_utc": "2026-11-29T00:00:00Z", "end_utc": "2026-11-29T01:00:00Z"},
            "version_check": {"api_version_pre": "2.0.5", "data_timestamp_pre": "2026-11-27T10:00:05"},
        },
    )
    # S3 is empty -> not estimable
    assert res["sensitivities"]["S3_ttest_2sided"]["N"] == 0
    assert res["sensitivities"]["S3_ttest_2sided"]["inference"]["estimable"] is False

    # All 4 missing-sponsor variants (omitted, 'N/A', blank, non-string) get 4 distinct missing keys + 1 named = 5 clusters
    s2 = res["sensitivities"]["S2_lead_sponsor_clustering"]
    assert s2["G_clusters"] == 5
    assert s2["sponsor_structure_in_N"]["ncts_with_missing_sponsor_in_N"] == 4
    assert s2["sponsor_structure_in_N"]["distinct_normalized_names_in_N"] == 1

    out_dir = str(tmp_path / "out")
    large_dir = str(tmp_path / "large")
    receipts = write_outputs(res, out_dir=out_dir, large_out_dir=large_dir)
    assert os.path.exists(receipts["results_json"]["path"])
    assert os.path.exists(receipts["results_md"]["path"])
    assert os.path.exists(receipts["audit_sample_csv"]["path"])
    assert os.path.exists(receipts["audit_table_csv"]["file_path"])
    assert receipts["audit_table_csv"]["row_count_excluding_header"] == 5
    md_content = open(receipts["results_md"]["path"], encoding="utf-8").read()
    assert "In the frozen ClinicalTrials.gov extract acquired on" in md_content
    assert "These flags do not by themselves demonstrate mathematical errors or false-positive trial conclusions." in md_content

