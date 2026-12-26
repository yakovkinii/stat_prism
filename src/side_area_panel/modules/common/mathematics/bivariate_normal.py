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
from scipy.special import ndtr, owens_t


def bivariate_normal_cdf(h, k, rho: float) -> np.ndarray:
    """P(X <= h, Y <= k) for standard normal X and Y with correlation ``rho`` (|rho| < 1), for whole
    arrays of limits at once. Infinite limits are allowed. Exact up to rounding: Owen's (1956)
    T-function identity, which is far faster than one numerical integration per point."""
    h, k = np.broadcast_arrays(np.asarray(h, dtype=float) + 0.0, np.asarray(k, dtype=float) + 0.0)
    scale = np.sqrt(1.0 - rho * rho)
    with np.errstate(divide="ignore", invalid="ignore"):
        value = (
            0.5 * (ndtr(h) + ndtr(k))
            - owens_t(h, (k - rho * h) / (h * scale))
            - owens_t(k, (h - rho * k) / (k * scale))
        )
    opposite_sides = (h * k < 0) | ((h * k == 0) & (h + k < 0))
    value = np.where(opposite_sides, value - 0.5, value)
    value = np.where((h == 0) & (k == 0), 0.25 + np.arcsin(rho) / (2 * np.pi), value)
    value = np.where(np.isposinf(h), ndtr(k), value)
    value = np.where(np.isposinf(k), ndtr(h), value)
    value = np.where(np.isneginf(h) | np.isneginf(k), 0.0, value)
    return np.clip(value, 0.0, 1.0)


def grid_cell_probabilities(row_thresholds, column_thresholds, rho: float) -> np.ndarray:
    """Probability of every cell of the grid that the two sets of thresholds (from -inf to inf) cut."""
    corners = bivariate_normal_cdf(np.asarray(row_thresholds)[:, None], np.asarray(column_thresholds)[None, :], rho)
    return np.diff(np.diff(corners, axis=0), axis=1)
