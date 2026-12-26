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


def factor_directions(loadings) -> np.ndarray:
    """+1 or -1 for every factor (column): the direction in which it should be reported. The direction of
    a factor is arbitrary; here most of the loading is positive. When positive and negative loadings
    balance out (as many reverse-worded items as others), the first item that belongs to the factor
    is positive."""
    loadings = np.asarray(loadings, dtype=float)
    size = np.abs(loadings)
    total = loadings.sum(axis=0)
    own = size >= 0.5 * size.max(axis=0)
    first = loadings[own.argmax(axis=0), np.arange(loadings.shape[1])]
    balanced = np.abs(total) < 0.1 * size.sum(axis=0)
    return np.where(np.where(balanced, first, total) < 0, -1.0, 1.0)
