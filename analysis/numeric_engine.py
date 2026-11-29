# -*- coding: utf-8 -*-
"""
Exact base-10 Decimal/Fraction numerical parser and outcome classifier
for M39 (PREREG.md §4–§5, §7).

Never converts reported strings through binary float. Imports frozen regexes
and mappings from preseal/preseal_counts.py without modifying preseal/.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import List, Optional, Tuple

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PRESEAL_DIR = os.path.join(_REPO_ROOT, "preseal")
if _PRESEAL_DIR not in sys.path:
    sys.path.insert(0, _PRESEAL_DIR)

import preseal_counts as pc  # noqa: E402

ALPHA = Fraction(5, 100)
ZERO = Fraction(0)
ONE = Fraction(1)

FAMILY_NULL = {
    "mean_difference_final": ZERO,
    "mean_difference_net": ZERO,
    "ls_mean_difference": ZERO,
    "risk_difference": ZERO,
    "odds_ratio": ONE,
    "hazard_ratio": ONE,
    "risk_ratio": ONE,
}

RATIO_FAMILIES = frozenset({"odds_ratio", "hazard_ratio", "risk_ratio"})

_CLEAN_NUM_RE = re.compile(
    r"\A([+-]?)([0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE]([+-]?[0-9]+))?\Z"
)
_PV_SPLIT_RE = re.compile(
    r"\A(?:(?:[pP]\s*)?(<=|>=|=|<|>)\s*)?(" + pc.NUM + r")\Z"
)


@dataclass(frozen=True)
class ParsedDecimal:
    raw: str
    clean_token: str
    value: Fraction
    exponent: int
    frac_digits: int
    unit_place: Fraction  # h = 10^(e - d)

    def band(self, truncation: bool = False) -> Tuple[Fraction, Fraction]:
        """Return closed [x - half, x + half] (primary) or [x - h, x + h] (S1)."""
        delta = self.unit_place if truncation else (self.unit_place / 2)
        return (self.value - delta, self.value + delta)


@dataclass(frozen=True)
class ParsedPValue:
    raw: str
    normalized: str
    comparator: Optional[str]  # None (bare), '=', '<', '<=', '>', '>='
    number: ParsedDecimal


@dataclass(frozen=True)
class Interval1D:
    lo: Fraction
    lo_closed: bool
    hi: Fraction
    hi_closed: bool

    def is_empty(self) -> bool:
        if self.lo > self.hi:
            return True
        if self.lo == self.hi and not (self.lo_closed and self.hi_closed):
            return True
        return False


@dataclass(frozen=True)
class NumericalEvalResult:
    in_N: bool
    primary_state: str  # 'A', 'B', 'C', 'U', or 'EXCLUDED'
    exclusion_first_reason: Optional[str]
    exclusion_all_reasons: Tuple[str, ...]
    p_class: Optional[str]  # 'sig', 'nonsig', 'indeterminate', or None if excluded
    ci_class: Optional[str]  # 'excludes', 'contains', 'indeterminate', or None if excluded
    point_outside_ci: Optional[bool]  # None if excluded
    bare_zero_p_exact: bool  # raw.strip() == '0'
    bare_zero_p_unit: bool  # bare/eq with value == 0 and h >= 1


def _pow10_fraction(exp: int) -> Fraction:
    if exp >= 0:
        return Fraction(10 ** exp, 1)
    return Fraction(1, 10 ** (-exp))


def parse_num_token(raw: str) -> ParsedDecimal:
    """Parse a lexically valid NUM string into exact Fraction value and unit place h."""
    if not isinstance(raw, str):
        raise ValueError(f"Non-string NUM token: {raw!r}")
    s = raw.strip()
    if not pc.NUM_RE.match(s):
        raise ValueError(f"Lexically unsupported NUM token: {raw!r}")
    s_clean = s.replace(",", "")
    m = _CLEAN_NUM_RE.match(s_clean)
    if not m:
        raise ValueError(f"Internal parse failure for NUM token: {raw!r}")
    mantissa = m.group(2)
    exp = int(m.group(3)) if m.group(3) is not None else 0
    frac_digits = len(mantissa.split(".", 1)[1]) if "." in mantissa else 0
    h_exp = exp - frac_digits
    if abs(h_exp) > 10000 or abs(exp) > 10000:
        raise ValueError(f"Exponent out of safe exact range: {raw!r}")
    dec = Decimal(s_clean)
    val = Fraction(dec)
    h = _pow10_fraction(h_exp)
    return ParsedDecimal(
        raw=raw,
        clean_token=s_clean,
        value=val,
        exponent=exp,
        frac_digits=frac_digits,
        unit_place=h,
    )


def parse_pvalue_token(raw: str) -> ParsedPValue:
    """Parse a lexically valid PV string into comparator + ParsedDecimal."""
    if not isinstance(raw, str):
        raise ValueError(f"Non-string pValue token: {raw!r}")
    norm = raw.strip().replace("\u2264", "<=").replace("\u2265", ">=")
    m = _PV_SPLIT_RE.match(norm)
    if not m:
        raise ValueError(f"Lexically unsupported pValue token: {raw!r}")
    comp = m.group(1)  # None if bare
    num_str = m.group(2)
    num = parse_num_token(num_str)
    return ParsedPValue(raw=raw, normalized=norm, comparator=comp, number=num)


def build_p_admissible_set(
    pv: ParsedPValue, truncation: bool = False
) -> Tuple[Optional[Interval1D], Optional[str]]:
    """
    Validate p-value domain [0, 1] and construct admissible set P (§5).
    Returns (Interval1D, None) on success, or (None, exclusion_reason) on failure.
    """
    val = pv.number.value
    if val < ZERO or val > ONE:
        return None, "p_out_of_domain"

    comp = pv.comparator
    if comp is None or comp == "=":
        lo, hi = pv.number.band(truncation=truncation)
        lo_c = max(ZERO, lo)
        hi_c = min(ONE, hi)
        iv = Interval1D(lo=lo_c, lo_closed=True, hi=hi_c, hi_closed=True)
    elif comp == "<":
        iv = Interval1D(lo=ZERO, lo_closed=True, hi=val, hi_closed=False)
    elif comp == "<=":
        iv = Interval1D(lo=ZERO, lo_closed=True, hi=val, hi_closed=True)
    elif comp == ">":
        iv = Interval1D(lo=val, lo_closed=False, hi=ONE, hi_closed=True)
    elif comp == ">=":
        iv = Interval1D(lo=val, lo_closed=True, hi=ONE, hi_closed=True)
    else:
        raise ValueError(f"Unexpected comparator: {comp!r}")

    if iv.is_empty():
        return None, "empty_p_set"
    return iv, None


def classify_p_set(p_set: Interval1D, alpha: Fraction = ALPHA) -> str:
    """
    Classify admissible P against alpha = 0.05 (§5):
    - 'sig' iff every p in P has p < alpha
    - 'nonsig' iff every p in P has p >= alpha
    - 'indeterminate' otherwise
    """
    if p_set.hi < alpha or (p_set.hi == alpha and not p_set.hi_closed):
        return "sig"
    if p_set.lo >= alpha:
        return "nonsig"
    return "indeterminate"


def classify_ci_sets(
    l_min: Fraction,
    l_max: Fraction,
    u_min: Fraction,
    u_max: Fraction,
    null_val: Fraction,
) -> Optional[str]:
    """
    Classify feasible CI set F = {(l, u): l in [l_min, l_max], u in [u_min, u_max], l <= u}.
    Returns None if F is empty (infeasible CI), else 'excludes', 'contains', or 'indeterminate'.
    """
    if l_min > u_max:
        return None
    if l_min > null_val or u_max < null_val:
        return "excludes"
    if min(l_max, u_max) <= null_val and max(u_min, l_min) >= null_val:
        return "contains"
    return "indeterminate"


def evaluate_analysis_numerical(
    family: str,
    param_raw: str,
    ci_lo_raw: str,
    ci_hi_raw: str,
    p_raw: str,
    truncation: bool = False,
) -> NumericalEvalResult:
    """
    Execute §5 post-seal numerical validation and classification for one L-eligible record.
    Records all exclusion reasons and deterministic first-fail reason in §5 order:
      1. p_out_of_domain
      2. empty_p_set
      3. ratio_out_of_domain
      4. infeasible_ci
    """
    if family not in FAMILY_NULL:
        raise ValueError(f"Unknown parameter family: {family!r}")
    is_ratio = family in RATIO_FAMILIES
    null_val = FAMILY_NULL[family]

    p_est = parse_num_token(param_raw)
    ci_lo = parse_num_token(ci_lo_raw)
    ci_hi = parse_num_token(ci_hi_raw)
    pv = parse_pvalue_token(p_raw)

    bare_zero_exact = pv.raw.strip() == "0"
    bare_zero_unit = (
        (pv.comparator is None or pv.comparator == "=")
        and pv.number.value == ZERO
        and pv.number.unit_place >= ONE
    )

    reasons: List[str] = []

    p_set, p_err = build_p_admissible_set(pv, truncation=truncation)
    if p_err is not None:
        reasons.append(p_err)

    if is_ratio and (p_est.value < ZERO or ci_lo.value < ZERO or ci_hi.value < ZERO):
        reasons.append("ratio_out_of_domain")

    t_min, t_max = p_est.band(truncation=truncation)
    l_min, l_max = ci_lo.band(truncation=truncation)
    u_min, u_max = ci_hi.band(truncation=truncation)

    if is_ratio:
        t_min = max(ZERO, t_min)
        l_min = max(ZERO, l_min)
        u_min = max(ZERO, u_min)

    # Check CI feasibility even if domain failed so all-reasons flow is complete.
    # For ratio_out_of_domain with negative limit, intersect-with-0 is only meaningful
    # when in domain; if l_min > u_max on raw bands (or domain-clipped when in domain), record infeasible_ci.
    if "ratio_out_of_domain" in reasons:
        raw_l_min, _ = ci_lo.band(truncation=truncation)
        _, raw_u_max = ci_hi.band(truncation=truncation)
        if raw_l_min > raw_u_max:
            reasons.append("infeasible_ci")
        ci_class = None
    else:
        ci_class = classify_ci_sets(l_min, l_max, u_min, u_max, null_val)
        if ci_class is None:
            reasons.append("infeasible_ci")

    if reasons:
        return NumericalEvalResult(
            in_N=False,
            primary_state="EXCLUDED",
            exclusion_first_reason=reasons[0],
            exclusion_all_reasons=tuple(reasons),
            p_class=None,
            ci_class=None,
            point_outside_ci=None,
            bare_zero_p_exact=bare_zero_exact,
            bare_zero_p_unit=bare_zero_unit,
        )

    assert p_set is not None and ci_class is not None
    p_class = classify_p_set(p_set)

    if p_class == "sig" and ci_class == "contains":
        state = "A"
    elif p_class == "nonsig" and ci_class == "excludes":
        state = "B"
    elif (p_class == "sig" and ci_class == "excludes") or (
        p_class == "nonsig" and ci_class == "contains"
    ):
        state = "C"
    else:
        state = "U"

    point_outside = (t_max < l_min) or (t_min > u_max)

    return NumericalEvalResult(
        in_N=True,
        primary_state=state,
        exclusion_first_reason=None,
        exclusion_all_reasons=(),
        p_class=p_class,
        ci_class=ci_class,
        point_outside_ci=point_outside,
        bare_zero_p_exact=bare_zero_exact,
        bare_zero_p_unit=bare_zero_unit,
    )
