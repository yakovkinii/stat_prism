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

# Plain container for a fitted CFA, independent of the backend that produced it (currently semopy,
# see cfa_semopy). Attribute names mirror the fields the result display and numeric tests read.


class CFAResultStruct:
    def __init__(
        self,
        loadings,
        phi,
        uniq,
        fit_indices,
        converged,
        message,
        std_loadings=None,
        std_resid=None,
        loading_se=None,
        second_order_loadings=None,
    ):
        self.loadings_ = loadings
        self.phi_ = phi
        self.uniq_ = uniq
        self.fit_indices_ = fit_indices
        self.converged_ = converged
        self.message_ = message
        self.std_loadings_ = std_loadings
        self.std_resid_ = std_resid
        self.loading_se_ = loading_se  # raw-scale asymptotic SE per loading (NaN if not free)
        # Optional 2nd-order model: list of (first_order_factor_name, loading_str) on the general
        # factor. None when no second-order factor was requested (semopy backend only).
        self.second_order_loadings_ = second_order_loadings
