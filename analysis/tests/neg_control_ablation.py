# -*- coding: utf-8 -*-
"""
Intentional-failure negative controls required by task item 5:
1. Deliberately omitting the G/(G-1) factor in cluster variance MUST FAIL exact §6 assertion.
2. Deliberately substituting normal z_{0.975} for t_{G-1, 0.975} MUST FAIL exact §6 CI assertion.

Run explicitly to confirm tests fail when the preregistered formulas are violated.
Do NOT collect in normal passing pytest runs (filename does not start with test_).
"""
from __future__ import annotations

import math
import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from analysis.stats_engine import compute_clustered_proportion


def _fixture_clusters():
    return {f"NCT{g:08d}": (1 if g < 22 else 0, 1 + (g % 3)) for g in range(44)}


def test_negative_control_drop_G_over_G_minus_1_must_fail():
    clusters = _fixture_clusters()
    expected = compute_clustered_proportion(clusters)
    broken = compute_clustered_proportion(clusters, apply_small_sample_correction=False)
    assert math.isclose(broken["v_hat"], expected["v_hat"], rel_tol=1e-9), (
        f"Expected §6 V_hat={expected['v_hat']:.12g}, got broken V_hat (no G/(G-1))={broken['v_hat']:.12g}"
    )


def test_negative_control_normal_quantile_instead_of_t_must_fail():
    clusters = _fixture_clusters()
    expected = compute_clustered_proportion(clusters)
    broken = compute_clustered_proportion(clusters, use_normal_quantile=True)
    assert math.isclose(broken["ci_95"][0], expected["ci_95"][0], rel_tol=1e-9) and math.isclose(
        broken["ci_95"][1], expected["ci_95"][1], rel_tol=1e-9
    ), (
        f"Expected §6 t_{{G-1}} CI={expected['ci_95']}, got broken normal-z CI={broken['ci_95']}"
    )
