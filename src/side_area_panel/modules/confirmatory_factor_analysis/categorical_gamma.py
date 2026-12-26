#  Copyright (C) 2023-2026  StatPrism Team
#  Balashevych O. K., Petrova N. V., Yakovkin I. I.
#
#  This file is part of StatPrism.
#
#  StatPrism is free software: you can redistribute it and/or modify it under
#  the terms of the GNU General Public License as published by the Free Software
#  Foundation, either version 3 of the License, or (at your option) any later
#  version.
#
#  StatPrism is distributed in the hope that it will be useful, but WITHOUT ANY
#  WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR
#  A PARTICULAR PURPOSE.  See the GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License along with
#  StatPrism.  If not, see <https://www.gnu.org/licenses/>.


import numpy as np
from scipy.optimize import minimize_scalar
from scipy.stats import norm

from src.side_area_panel.modules.common.mathematics.bivariate_normal import (
    bivariate_normal_cdf,
    grid_cell_probabilities,
)

# Asymptotic covariance matrix (Gamma) of the sample polychoric correlations for ordinal data,
# reproducing lavaan's `muthen1984` / WLSMV weight so that robust (mean-and-variance-adjusted) fit
# statistics can be formed for the ULS-on-polychoric CFA. The per-case univariate threshold scores
# and the per-case bivariate correlation scores (with their threshold derivatives) are stacked into
# a two-stage M-estimator sandwich Gamma = Binv @ (S'S) @ Binv', with the block-lower-triangular
# bread Binv whose correlation block is the empirical score cross-product -- the exact construction
# lavaan uses. Validated against lavaan 0.6-17 to ~1e-7.

_PDF = norm.pdf
_CDF = norm.cdf


def _dbinorm(x, y, rho):
    """Bivariate standard-normal density; zero where either coordinate is +-inf."""
    s = 1.0 - rho * rho
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.exp(-(x * x - 2 * rho * x * y + y * y) / (2 * s)) / (2 * np.pi * np.sqrt(s))
    return np.where(np.isfinite(x) & np.isfinite(y), out, 0.0)


def _thresholds(codes_col, ncat):
    counts = np.array([np.sum(codes_col == c) for c in range(1, ncat + 1)], dtype=float)
    cum = np.cumsum(counts) / counts.sum()
    return norm.ppf(cum[:-1])


def _polychoric_rho(ci, cj, xg, yg, nci, ncj):
    table = np.zeros((nci, ncj))
    for a in range(nci):
        for b in range(ncj):
            table[a, b] = np.sum((ci == a + 1) & (cj == b + 1))

    observed = table > 0

    def negll(rho):
        probabilities = grid_cell_probabilities(xg, yg, rho)[observed]
        return -float(np.sum(table[observed] * np.log(np.maximum(probabilities, 1e-12))))

    return float(minimize_scalar(negll, bounds=(-0.999, 0.999), method="bounded", options={"xatol": 1e-9}).x)


def _recode(column):
    """Map an ordinal column's observed values to contiguous 1..k codes, returning (codes, k)."""
    levels = np.unique(column)
    lookup = {value: rank + 1 for rank, value in enumerate(levels)}
    codes = np.array([lookup[value] for value in column], dtype=int)
    return codes, len(levels)


def correlation_gamma(data):
    """Asymptotic covariance matrix of the sample polychoric correlations, in the pairwise upper-
    triangle order (0,1), (0,2), ..., (1,2), ... that matches ``numpy.triu_indices(p, 1)``. ``data``
    is an N x p integer/ordinal array. Returns the p*(p-1)/2 square Gamma matrix (already scaled to
    the asymptotic covariance, i.e. N times lavaan's WLS.W correlation block)."""
    data = np.asarray(data)
    n, p = data.shape
    codes = np.empty((n, p), dtype=int)
    ncats = np.empty(p, dtype=int)
    for i in range(p):
        codes[:, i], ncats[i] = _recode(data[:, i])

    th = [_thresholds(codes[:, i], ncats[i]) for i in range(p)]
    grid = [np.concatenate([[-np.inf], th[i], [np.inf]]) for i in range(p)]
    nthv = [ncats[i] - 1 for i in range(p)]
    th_start = np.concatenate([[0], np.cumsum(nthv)[:-1]]).astype(int)
    nth = int(np.sum(nthv))
    pairs = [(i, j) for i in range(p) for j in range(i + 1, p)]
    pstar = len(pairs)
    m = nth + pstar

    sc = np.zeros((n, m))
    # ----- univariate threshold scores -----
    for i in range(p):
        g = grid[i]
        col = codes[:, i]
        pcat = np.clip([_CDF(g[c + 1]) - _CDF(g[c]) for c in range(ncats[i])], 1e-12, None)
        pi_case = pcat[col - 1]
        for a in range(1, ncats[i]):
            column = np.zeros(n)
            column[col == a] = _PDF(g[a]) / pi_case[col == a]
            column[col == a + 1] = -_PDF(g[a]) / pi_case[col == a + 1]
            sc[:, th_start[i] + (a - 1)] = column

    # ----- bivariate correlation scores + A21 cross blocks -----
    a21 = np.zeros((pstar, nth))
    a22 = np.zeros(pstar)
    for idx, (i, j) in enumerate(pairs):
        gi, gj = grid[i], grid[j]
        ci, cj = codes[:, i], codes[:, j]
        rho = _polychoric_rho(ci, cj, gi, gj, ncats[i], ncats[j])
        r = np.sqrt(1.0 - rho * rho)
        z1i, z2i = gi[ci], gi[ci - 1]
        z1j, z2j = gj[cj], gj[cj - 1]
        lik = np.clip(
            bivariate_normal_cdf(z1i, z1j, rho)
            - bivariate_normal_cdf(z2i, z1j, rho)
            - bivariate_normal_cdf(z1i, z2j, rho)
            + bivariate_normal_cdf(z2i, z2j, rho),
            1e-12,
            None,
        )
        dx_rho = (
            _dbinorm(z1i, z1j, rho) - _dbinorm(z2i, z1j, rho) - _dbinorm(z1i, z2j, rho) + _dbinorm(z2i, z2j, rho)
        ) / lik
        sc[:, nth + idx] = dx_rho
        a22[idx] = np.sum(dx_rho * dx_rho)

        with np.errstate(invalid="ignore", divide="ignore"):
            y1z1 = _PDF(z1i) * (_CDF((z1j - rho * z1i) / r) - _CDF((z2j - rho * z1i) / r))
            y1z2 = _PDF(z2i) * (_CDF((z1j - rho * z2i) / r) - _CDF((z2j - rho * z2i) / r))
            y2z1 = _PDF(z1j) * (_CDF((z1i - rho * z1j) / r) - _CDF((z2i - rho * z1j) / r))
            y2z2 = _PDF(z2j) * (_CDF((z1i - rho * z2j) / r) - _CDF((z2i - rho * z2j) / r))
        y1z1 = np.where(np.isfinite(z1i), y1z1, 0.0)
        y1z2 = np.where(np.isfinite(z2i), y1z2, 0.0)
        y2z1 = np.where(np.isfinite(z1j), y2z1, 0.0)
        y2z2 = np.where(np.isfinite(z2j), y2z2, 0.0)
        for a in range(1, ncats[i]):
            dth = np.zeros(n)
            dth[ci == a] = y1z1[ci == a] / lik[ci == a]
            dth[ci == a + 1] = -y1z2[ci == a + 1] / lik[ci == a + 1]
            a21[idx, th_start[i] + (a - 1)] = np.sum(dx_rho * dth)
        for a in range(1, ncats[j]):
            dth = np.zeros(n)
            dth[cj == a] = y2z1[cj == a] / lik[cj == a]
            dth[cj == a + 1] = -y2z2[cj == a + 1] / lik[cj == a + 1]
            a21[idx, th_start[j] + (a - 1)] = np.sum(dx_rho * dth)

    inner = sc.T @ sc
    a11 = np.zeros((nth, nth))
    for i in range(p):
        block = slice(th_start[i], th_start[i] + nthv[i])
        a11[block, block] = inner[block, block]
    a11_inv = np.linalg.inv(a11)
    a22_inv = np.diag(1.0 / a22)
    a21_inv = -a22_inv @ a21 @ a11_inv
    b_inv = np.block([[a11_inv, np.zeros((nth, pstar))], [a21_inv, a22_inv]])
    wls_w = b_inv @ inner @ b_inv.T
    return n * wls_w[nth:, nth:]
