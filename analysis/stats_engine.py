# -*- coding: utf-8 -*-
"""
Clustered proportion estimator, logit confidence intervals, decision rules,
and equal-NCT-weight estimator (Sensitivity 5) for M39 (PREREG.md §6–§7).

Uses exact Fraction arithmetic for point estimates and cluster variances to avoid
floating-point cancellation, and scipy.stats.t.ppf for t_{G-1, 0.975}.
"""
from __future__ import annotations

import math
from fractions import Fraction
from typing import Any, Dict, List, Mapping, Optional, Tuple

from scipy.stats import norm, t as student_t

THRESHOLD_DELTA = 0.01
MIN_EVENT_CLUSTERS = 20
MIN_NONEVENT_CLUSTERS = 20


def expit(x: float) -> float:
    if x >= 0.0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def logit(p: float) -> float:
    return math.log(p / (1.0 - p))


def _critical_value(df: int, use_normal: bool = False) -> float:
    if use_normal:
        return float(norm.ppf(0.975))
    return float(student_t.ppf(0.975, df=df))


def threshold_decision(ci_95: Optional[List[float]], delta: float = THRESHOLD_DELTA) -> str:
    """PREREG §6 prespecified threshold decision rule relative to delta = 0.01."""
    if ci_95 is None:
        return "uncertain"
    lo, hi = ci_95
    if lo > delta:
        return "supports"
    if hi < delta:
        return "does_not_support"
    return "uncertain"


def compute_clustered_proportion(
    cluster_counts: Mapping[Any, Tuple[int, int]],
    *,
    apply_small_sample_correction: bool = True,
    use_normal_quantile: bool = False,
    delta: float = THRESHOLD_DELTA,
) -> Dict[str, Any]:
    """
    Compute PREREG §6 intercept-only linear probability model q_hat = D / N
    and cluster variance V_hat = [G/(G-1)] * sum_g (d_g - q_hat * n_g)^2 / N^2.

    cluster_counts: mapping cluster_id -> (d_g, n_g) where n_g >= 1 and 0 <= d_g <= n_g.

    The boolean kwargs `apply_small_sample_correction` and `use_normal_quantile`
    default to the preregistered §6 specification (True, False) and exist solely
    to support intentional negative-control ablation tests.
    """
    items = [(d_g, n_g) for d_g, n_g in cluster_counts.values() if n_g > 0]
    G = len(items)
    N = sum(n_g for _, n_g in items)
    D = sum(d_g for d_g, _ in items)

    if N == 0:
        return {
            "estimable": False,
            "N": 0,
            "D": 0,
            "G": 0,
            "clusters_with_event": 0,
            "clusters_with_nonevent": 0,
            "q_hat": None,
            "v_hat": None,
            "se": None,
            "t_critical": None,
            "df": None,
            "ci_available": False,
            "ci_95": None,
            "ci_width": None,
            "ci_unavailable_reasons": ["N_is_zero"],
            "threshold_decision": "uncertain",
        }

    q_frac = Fraction(D, N)
    q_hat = float(q_frac)
    clusters_with_event = sum(1 for d_g, _ in items if d_g > 0)
    clusters_with_nonevent = sum(1 for d_g, n_g in items if (n_g - d_g) > 0)

    if G < 2:
        return {
            "estimable": True,
            "N": N,
            "D": D,
            "G": G,
            "clusters_with_event": clusters_with_event,
            "clusters_with_nonevent": clusters_with_nonevent,
            "q_hat": q_hat,
            "v_hat": None,
            "se": None,
            "t_critical": None,
            "df": None,
            "ci_available": False,
            "ci_95": None,
            "ci_width": None,
            "ci_unavailable_reasons": ["insufficient_clusters_G_lt_2"],
            "threshold_decision": "uncertain",
        }

    # Exact rational variance:
    # V_hat = factor * sum_g (N * d_g - D * n_g)^2 / N^4
    sum_sq = sum((N * d_g - D * n_g) ** 2 for d_g, n_g in items)
    factor = Fraction(G, G - 1) if apply_small_sample_correction else Fraction(1, 1)
    v_frac = factor * Fraction(sum_sq, N ** 4)
    v_hat = float(v_frac)

    if v_hat < 0.0 or not math.isfinite(v_hat):
        raise RuntimeError(f"Implementation failure: invalid variance V_hat={v_hat}")

    se = math.sqrt(v_hat)

    unavailable_reasons: List[str] = []
    if clusters_with_event < MIN_EVENT_CLUSTERS:
        unavailable_reasons.append(f"flagged_clusters_lt_{MIN_EVENT_CLUSTERS}")
    if clusters_with_nonevent < MIN_NONEVENT_CLUSTERS:
        unavailable_reasons.append(f"nonflagged_clusters_lt_{MIN_NONEVENT_CLUSTERS}")
    if D == 0 or D == N:
        unavailable_reasons.append("boundary_proportion")
    if v_frac == 0:
        unavailable_reasons.append("zero_variance")

    if unavailable_reasons:
        return {
            "estimable": True,
            "N": N,
            "D": D,
            "G": G,
            "clusters_with_event": clusters_with_event,
            "clusters_with_nonevent": clusters_with_nonevent,
            "q_hat": q_hat,
            "v_hat": v_hat,
            "se": se,
            "t_critical": None,
            "df": G - 1,
            "ci_available": False,
            "ci_95": None,
            "ci_width": None,
            "ci_unavailable_reasons": unavailable_reasons,
            "threshold_decision": "uncertain",
        }

    t_crit = _critical_value(G - 1, use_normal=use_normal_quantile)
    lq = logit(q_hat)
    se_logit = se / (q_hat * (1.0 - q_hat))
    ci_lo = expit(lq - t_crit * se_logit)
    ci_hi = expit(lq + t_crit * se_logit)
    ci_95 = [ci_lo, ci_hi]

    return {
        "estimable": True,
        "N": N,
        "D": D,
        "G": G,
        "clusters_with_event": clusters_with_event,
        "clusters_with_nonevent": clusters_with_nonevent,
        "q_hat": q_hat,
        "v_hat": v_hat,
        "se": se,
        "t_critical": t_crit,
        "df": G - 1,
        "ci_available": True,
        "ci_95": ci_95,
        "ci_width": ci_hi - ci_lo,
        "ci_unavailable_reasons": [],
        "threshold_decision": threshold_decision(ci_95, delta=delta),
    }


def compute_equal_nct_weighted(
    nct_counts: Mapping[str, Tuple[int, int, int]],
    *,
    use_normal_quantile: bool = False,
    delta: float = THRESHOLD_DELTA,
) -> Dict[str, Any]:
    """
    Sensitivity 5 (PREREG §7): Equal NCT weighting.
    nct_counts: mapping nctId -> (d_g, u_g, n_g) where n_g >= 1.
    q_T = mean_g(d_g / n_g)
    V_T = sum_g(r_g - q_T)^2 / [G * (G - 1)]
    Compatible range = [mean_g(d_g / n_g), mean_g((d_g + u_g) / n_g)]
    """
    items = [(d_g, u_g, n_g) for d_g, u_g, n_g in nct_counts.values() if n_g > 0]
    G = len(items)
    N = sum(n_g for _, _, n_g in items)
    D = sum(d_g for d_g, _, _ in items)
    U = sum(u_g for _, u_g, _ in items)

    if N == 0 or G == 0:
        return {
            "estimable": False,
            "N": 0,
            "G": 0,
            "D": 0,
            "U": 0,
            "C": 0,
            "clusters_with_event": 0,
            "clusters_with_nonevent": 0,
            "q_T": None,
            "compatible_range": None,
            "v_hat": None,
            "se": None,
            "t_critical": None,
            "df": None,
            "ci_available": False,
            "ci_95": None,
            "ci_width": None,
            "ci_unavailable_reasons": ["N_is_zero"],
            "threshold_decision": "uncertain",
        }

    r_vals = [Fraction(d_g, n_g) for d_g, _, n_g in items]
    w_vals = [Fraction(d_g + u_g, n_g) for d_g, u_g, n_g in items]
    q_T_frac = sum(r_vals, Fraction(0)) / G
    upper_compat_frac = sum(w_vals, Fraction(0)) / G
    q_T = float(q_T_frac)
    compat_range = [q_T, float(upper_compat_frac)]

    clusters_with_event = sum(1 for d_g, _, _ in items if d_g > 0)
    clusters_with_nonevent = sum(1 for d_g, _, n_g in items if (n_g - d_g) > 0)

    if G < 2:
        return {
            "estimable": True,
            "N": N,
            "G": G,
            "D": D,
            "U": U,
            "C": N - D - U,
            "clusters_with_event": clusters_with_event,
            "clusters_with_nonevent": clusters_with_nonevent,
            "q_T": q_T,
            "compatible_range": compat_range,
            "v_hat": None,
            "se": None,
            "t_critical": None,
            "df": None,
            "ci_available": False,
            "ci_95": None,
            "ci_width": None,
            "ci_unavailable_reasons": ["insufficient_clusters_G_lt_2"],
            "threshold_decision": "uncertain",
        }

    sum_sq = sum((r - q_T_frac) ** 2 for r in r_vals)
    v_frac = sum_sq / Fraction(G * (G - 1), 1)
    v_hat = float(v_frac)
    if v_hat < 0.0 or not math.isfinite(v_hat):
        raise RuntimeError(f"Implementation failure: invalid S5 variance V_T={v_hat}")
    se = math.sqrt(v_hat)

    unavailable_reasons: List[str] = []
    if clusters_with_event < MIN_EVENT_CLUSTERS:
        unavailable_reasons.append(f"flagged_clusters_lt_{MIN_EVENT_CLUSTERS}")
    if clusters_with_nonevent < MIN_NONEVENT_CLUSTERS:
        unavailable_reasons.append(f"nonflagged_clusters_lt_{MIN_NONEVENT_CLUSTERS}")
    if q_T_frac <= 0 or q_T_frac >= 1:
        unavailable_reasons.append("boundary_proportion")
    if v_frac == 0:
        unavailable_reasons.append("zero_variance")

    if unavailable_reasons:
        return {
            "estimable": True,
            "N": N,
            "G": G,
            "D": D,
            "U": U,
            "C": N - D - U,
            "clusters_with_event": clusters_with_event,
            "clusters_with_nonevent": clusters_with_nonevent,
            "q_T": q_T,
            "compatible_range": compat_range,
            "v_hat": v_hat,
            "se": se,
            "t_critical": None,
            "df": G - 1,
            "ci_available": False,
            "ci_95": None,
            "ci_width": None,
            "ci_unavailable_reasons": unavailable_reasons,
            "threshold_decision": "uncertain",
        }

    t_crit = _critical_value(G - 1, use_normal=use_normal_quantile)
    lq = logit(q_T)
    se_logit = se / (q_T * (1.0 - q_T))
    ci_lo = expit(lq - t_crit * se_logit)
    ci_hi = expit(lq + t_crit * se_logit)
    ci_95 = [ci_lo, ci_hi]

    return {
        "estimable": True,
        "N": N,
        "G": G,
        "D": D,
        "U": U,
        "C": N - D - U,
        "clusters_with_event": clusters_with_event,
        "clusters_with_nonevent": clusters_with_nonevent,
        "q_T": q_T,
        "compatible_range": compat_range,
        "v_hat": v_hat,
        "se": se,
        "t_critical": t_crit,
        "df": G - 1,
        "ci_available": True,
        "ci_95": ci_95,
        "ci_width": ci_hi - ci_lo,
        "ci_unavailable_reasons": [],
        "threshold_decision": threshold_decision(ci_95, delta=delta),
    }
