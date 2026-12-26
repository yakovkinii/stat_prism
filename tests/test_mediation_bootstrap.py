"""Unit tests for the mediation indirect-effect bootstrap CI (not an R benchmark: a bootstrap CI
cannot be matched across RNGs, so this checks reproducibility and that the interval brackets the
known indirect effect for data generated with a strong mediation path)."""

import numpy as np
import pandas as pd

from src.common.compute_cache import clear_compute_cache
from src.side_area_panel.modules.regression.regression_main import bootstrap_indirect_ci


def _mediation_frame(seed: int = 1, n: int = 200) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)
    m = 0.6 * x + rng.normal(size=n)
    y = 0.5 * m + 0.2 * x + rng.normal(size=n)
    return pd.DataFrame({"x": x, "m": m, "y": y})


def test_bootstrap_indirect_ci_is_reproducible():
    clear_compute_cache()
    df = _mediation_frame()
    first = bootstrap_indirect_ci(df, ["x"], "m", "y")
    second = bootstrap_indirect_ci(df, ["x"], "m", "y")
    assert first == second


def _sample_indirect(df) -> float:
    """OLS point estimate of the indirect effect a*b for the single-mediator model."""
    n = len(df)
    ones = np.ones((n, 1))
    x = df[["x"]].to_numpy(dtype=float)
    m = df["m"].to_numpy(dtype=float)
    y = df["y"].to_numpy(dtype=float)
    a = np.linalg.lstsq(np.hstack([ones, x]), m, rcond=None)[0][1]
    b = np.linalg.lstsq(np.hstack([ones, x, m.reshape(-1, 1)]), y, rcond=None)[0][2]
    return float(a * b)


def test_bootstrap_indirect_ci_brackets_sample_estimate():
    clear_compute_cache()
    df = _mediation_frame()
    low, high = bootstrap_indirect_ci(df, ["x"], "m", "y")["x"]
    assert low < high
    assert low <= _sample_indirect(df) <= high
    assert low > 0.0  # a clearly non-zero, positive indirect effect excludes zero


def test_bootstrap_indirect_ci_detects_no_effect():
    clear_compute_cache()
    rng = np.random.default_rng(7)
    n = 200
    x = rng.normal(size=n)
    m = rng.normal(size=n)  # mediator unrelated to x -> no indirect effect
    y = 0.5 * m + rng.normal(size=n)
    df = pd.DataFrame({"x": x, "m": m, "y": y})
    low, high = bootstrap_indirect_ci(df, ["x"], "m", "y")["x"]
    assert low < 0.0 < high  # CI includes zero
