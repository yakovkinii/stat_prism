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


import logging

import numpy as np

# Shared by Reliability, EFA and CFA so the one non-positive-definite situation a pairwise ordinal
# estimator can produce is handled identically everywhere. A polychoric/tetrachoric matrix built
# pair by pair (each pair on its own complete observations) is not guaranteed positive-definite;
# feeding a non-PD matrix to alpha/omega, to KMO/Bartlett/extraction, or to a CFA ULS fit yields
# improper solutions. This lifts tiny/negative eigenvalues the way psych::cor.smooth does.

_EIGEN_TOL = 1e-12


def smooth_to_positive_definite(values) -> np.ndarray:
    """Return a positive-definite correlation matrix close to ``values`` (a square, symmetric,
    unit-diagonal float array) when the input is near-singular or non-positive-definite, following
    psych::cor.smooth: lift tiny/negative eigenvalues, rescale the adjusted eigenvalues back to the
    matrix dimension, reconstruct, and renormalize to unit diagonal. An already positive-definite
    matrix is returned unchanged (as a float copy). Smoothing that fails numerically also returns
    the symmetrized input, so the caller always gets a usable matrix."""
    values = np.array(values, dtype=float, copy=True)
    values = (values + values.T) / 2
    np.fill_diagonal(values, 1.0)

    try:
        eigenvalues, eigenvectors = np.linalg.eigh(values)
    except np.linalg.LinAlgError:
        logging.warning("cor.smooth: eigendecomposition failed; leaving the matrix unsmoothed")
        return values
    if np.all(eigenvalues >= _EIGEN_TOL):
        return values

    adjusted = np.maximum(eigenvalues, 100 * _EIGEN_TOL)
    eigen_sum = float(np.sum(adjusted))
    if eigen_sum <= 0 or not np.isfinite(eigen_sum):
        logging.warning("cor.smooth: smoothing failed; leaving the matrix unsmoothed")
        return values
    adjusted = adjusted * (values.shape[0] / eigen_sum)

    smoothed = eigenvectors @ np.diag(adjusted) @ eigenvectors.T
    scale = np.sqrt(np.diag(smoothed))
    if np.any(scale <= 0) or np.any(~np.isfinite(scale)):
        logging.warning("cor.smooth: smoothing failed; leaving the matrix unsmoothed")
        return values
    smoothed = smoothed / np.outer(scale, scale)
    smoothed = (smoothed + smoothed.T) / 2
    np.fill_diagonal(smoothed, 1.0)
    logging.info("cor.smooth: smoothed a non-positive-definite ordinal correlation matrix")
    return smoothed
