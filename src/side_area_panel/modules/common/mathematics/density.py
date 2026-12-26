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
from scipy.stats import gaussian_kde


def density_curve(values, x, smoothing=None) -> np.ndarray:
    """Gaussian kernel density of `values` at the points `x`, the same as scipy's gaussian_kde. Equal
    values are added up once, so a scale with a few distinct scores is fast at any sample size."""
    kde = gaussian_kde(values)
    if smoothing:
        kde.set_bandwidth(kde.factor * smoothing)
    unique, counts = np.unique(np.asarray(values, dtype=float), return_counts=True)
    variance = float(kde.covariance[0, 0])
    kernels = np.exp(-((np.asarray(x, dtype=float)[:, None] - unique) ** 2) / (2.0 * variance))
    return kernels @ counts / (counts.sum() * np.sqrt(2.0 * np.pi * variance))
