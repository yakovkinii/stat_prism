"""Validate the robust (ULSMV) standard errors of the ordinal CFA against lavaan 0.6-17.

The reference values are lavaan `estimator="ULSMV", std.lv=TRUE` standardizedSolution loading SEs for
the deterministic dataset generated below (the same integer codes were fed to lavaan). StatPrism uses
semopy for the ULS fit, so loadings and their SEs match lavaan to the precision of the two engines'
polychoric estimates (a fraction of a percent); the 2% tolerance is conservative headroom.
"""

import numpy as np

import src.side_area_panel.modules.common.result.registry  # noqa: F401  (primes the import graph)
from src.side_area_panel.modules.confirmatory_factor_analysis.cfa_semopy import (  # noqa: E402
    OBJECTIVE_ULS,
    CFASemopyEstimator,
)

# lavaan ULSMV standardizedSolution for the dataset in _ordinal_data() (F1 =~ v1+v2+v3, F2 =~ v4+v5+v6).
LAVAAN_LOADINGS = [0.744079, 0.646704, 0.683256, 0.724529, 0.680593, 0.736495]
LAVAAN_SE = [0.042660, 0.041652, 0.039047, 0.039490, 0.039935, 0.037164]
_FACTOR_OF = [0, 0, 0, 1, 1, 1]


def _ordinal_data() -> np.ndarray:
    rng = np.random.default_rng(12345)
    n = 600
    f1 = rng.normal(size=n)
    f2 = rng.normal(size=n)
    loadings = [0.75, 0.65, 0.7, 0.8, 0.6, 0.7]
    factors = [f1, f1, f1, f2, f2, f2]
    thresholds = np.array([-0.8, 0.0, 0.9])
    columns = []
    for factor, load in zip(factors, loadings):
        z = load * factor + np.sqrt(1 - load**2) * rng.normal(size=n)
        columns.append(np.digitize(z, thresholds) + 1)
    return np.column_stack(columns).astype(float)


def _fit():
    est = CFASemopyEstimator(
        structure=[["v0", "v1", "v2"], ["v3", "v4", "v5"]],
        objective=OBJECTIVE_ULS,
    )
    return est.fit(_ordinal_data(), var_names=["v0", "v1", "v2", "v3", "v4", "v5"])


def test_uls_loadings_match_lavaan():
    res = _fit()
    loadings = np.array([abs(res.std_loadings_[i, _FACTOR_OF[i]]) for i in range(6)])
    assert np.allclose(loadings, LAVAAN_LOADINGS, rtol=0.02)


def test_uls_robust_loading_se_matches_lavaan():
    # loading_se_ is on the raw loading scale (so raw loading / SE is the z statistic). The z
    # statistic is scale-invariant, so compare StatPrism's z = raw_loading / SE against lavaan's
    # z = standardized_loading / standardized_SE. A correct robust SE makes the two agree.
    res = _fit()
    raw = np.array([res.loadings_[i, _FACTOR_OF[i]] for i in range(6)])
    se = np.array([res.loading_se_[i, _FACTOR_OF[i]] for i in range(6)])
    assert np.all(np.isfinite(se)) and np.all(se > 0)
    statprism_z = np.abs(raw / se)
    lavaan_z = np.abs(np.array(LAVAAN_LOADINGS) / np.array(LAVAAN_SE))
    assert np.allclose(statprism_z, lavaan_z, rtol=0.02)
