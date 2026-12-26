"""Unit tests for Horn's parallel analysis (EFA factor-retention suggestion). Not an R benchmark:
the random-data comparison is RNG-dependent, so this checks reproducibility and that the suggested
count responds correctly to data with a known factor structure."""

import numpy as np
from scipy.stats import gaussian_kde

from src.common.compute_cache import clear_compute_cache
from src.side_area_panel.modules.common.mathematics.density import density_curve
from src.side_area_panel.modules.exploratory_factor_analysis.exploratory_factor_analysis_main import (
    _random_correlation_eigenvalues,
    parallel_analysis_count,
)


def _eigenvalues(data: np.ndarray) -> np.ndarray:
    corr = np.corrcoef(data, rowvar=False)
    return np.sort(np.linalg.eigvalsh(corr))[::-1]


def test_parallel_analysis_is_reproducible():
    clear_compute_cache()
    rng = np.random.default_rng(0)
    data = rng.standard_normal((200, 6))
    eig = _eigenvalues(data)
    first = parallel_analysis_count(eig, 200, 6)
    second = parallel_analysis_count(eig, 200, 6)
    assert first == second


def test_parallel_analysis_zero_for_uncorrelated_data():
    clear_compute_cache()
    rng = np.random.default_rng(2)
    data = rng.standard_normal((300, 6))  # independent columns -> no real factors
    count = parallel_analysis_count(_eigenvalues(data), 300, 6)
    assert count == 0


def test_parallel_analysis_detects_one_factor():
    clear_compute_cache()
    rng = np.random.default_rng(3)
    n = 300
    common = rng.standard_normal(n)
    # Six indicators sharing one strong common factor.
    data = np.column_stack([0.8 * common + 0.6 * rng.standard_normal(n) for _ in range(6)])
    count = parallel_analysis_count(_eigenvalues(data), n, 6)
    assert count >= 1


def test_direct_draw_for_large_samples_has_the_same_distribution():
    rng = np.random.default_rng(1)
    n_obs, n_vars = 4000, 8
    direct = np.array([_random_correlation_eigenvalues(rng, n_obs, n_vars) for _ in range(400)])
    sampled = np.array(
        [
            np.sort(np.linalg.eigvalsh(np.corrcoef(rng.standard_normal((n_obs, n_vars)), rowvar=False)))[::-1]
            for _ in range(400)
        ]
    )
    assert np.allclose(direct.mean(axis=0), sampled.mean(axis=0), atol=0.004)
    assert np.allclose(np.percentile(direct, 95, axis=0), np.percentile(sampled, 95, axis=0), atol=0.008)


def test_density_curve_equals_scipy():
    rng = np.random.default_rng(2)
    x = np.linspace(-1, 8, 50)
    for values in (rng.integers(1, 6, 300), rng.normal(3, 1, 300)):
        assert np.allclose(density_curve(values, x), gaussian_kde(values)(x))
        wide = gaussian_kde(values)
        wide.set_bandwidth(wide.factor * 1.5)
        assert np.allclose(density_curve(values, x, smoothing=1.5), wide(x))
