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


import pandas as pd

from src.common.constant import MDASH
from src.common.translations import t


def significance_verbal(p) -> str:
    """Significant / not significant at alpha = .05 (difference & association tests)."""
    if pd.isna(p):
        return MDASH
    return t("verbal.significant") if p < 0.05 else t("verbal.not_significant")


def assumption_met_verbal(p) -> str:
    """Yes / No for assumption checks where p > .05 means the assumption holds (e.g.
    normality, homogeneity of variance)."""
    if pd.isna(p):
        return MDASH
    return t("verbal.yes") if p > 0.05 else t("verbal.no")
