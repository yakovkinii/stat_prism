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


import math

import numpy as np
import pandas as pd

from src.common.constant import INFINITY, MDASH
from src.common.translations import t


def round_to_one_sig_fig(x):
    """Round to a single significant figure (e.g. 7.4 -> 7, 0.0123 -> 0.01). Zero or a
    non-finite input is returned unchanged."""
    if x == 0 or not np.isfinite(x):
        return x
    return round(x, -int(np.floor(np.log10(abs(x)))))


def unique_name(base: str, existing) -> str:
    """Return `base`, or `base (2)`, `base (3)`, ... until it is not in `existing`."""
    name = base
    i = 2
    while name in existing:
        name = f"{base} ({i})"
        i += 1
    return name


def ordinal_numeric_cast_warning(columns) -> str:
    """The short orange warning shown when a module treated ordinal columns as numeric by casting their
    face values (used by every 'cast + warn' analysis / data-processing study). ``columns`` is the list
    of cast columns the caller declares; the message is kept short and does not enumerate them."""
    return t("ordinal.warning.numeric_cast")


def ordinal_cast_error_message(column) -> str:
    """The error shown when a numeric-only module is given an ordinal with non-numeric categories."""
    return t("ordinal.error.non_numeric", column=str(column))


# Numeric normalizations offered by both Transform Column and Calculate Scale.
NORMALIZATION_METHODS = ["None", "Z-score", "Stanine", "Center", "Min-max", "Log", "Rank"]


def apply_normalization(x: pd.Series, method: str) -> pd.Series:
    """Normalize a numeric series by the named method; an unknown method (incl. 'None') passes
    the series through unchanged."""
    if method == "Z-score":
        std = x.std()
        return (x - x.mean()) / std if std else x - x.mean()
    if method == "Center":
        return x - x.mean()
    if method == "Min-max":
        span = x.max() - x.min()
        return (x - x.min()) / span if span else x - x.min()
    if method == "Log":
        return np.log(x.where(x > 0))
    if method == "Rank":
        return x.rank(method="average")
    if method == "Stanine":
        return to_stanine(x)
    return x


def to_stanine(series: pd.Series) -> pd.Series:
    """Map a numeric series onto the 1-9 stanine scale (mean 5, SD ~2), preserving missing values.
    A true stanine is a *normalized* score: each value's percentile rank is cut at the standard
    stanine bands (4 / 7 / 12 / 17 / 20 / 17 / 12 / 7 / 4 %), which correspond to the normal-curve
    thresholds -- not a linear min-max rescale."""
    valid = series.dropna()
    result = pd.Series(np.nan, index=series.index, dtype=float)
    if valid.empty:
        return result
    if valid.nunique() < 2:
        result.loc[valid.index] = 5.0
        return result
    # Mid-rank percentile position (ties averaged), then the cumulative-proportion cut points of the
    # nine stanine bands.
    percentile = (valid.rank(method="average") - 0.5) / len(valid)
    cuts = [0.04, 0.11, 0.23, 0.40, 0.60, 0.77, 0.89, 0.96]
    result.loc[valid.index] = (np.digitize(percentile.to_numpy(), cuts) + 1).astype(float)
    return result


def unique_values(values) -> list:
    """The distinct values in order of first appearance; all kinds of missing count as one."""
    unique = {}
    for value in values:
        unique.setdefault(None if _is_missing_value(value) else value, value)
    return list(unique.values())


def list_error(lead_in: str, items, trailing: str = "") -> str:
    """Build an error message that lists items one per line, so the detail popup reads as a clean
    list instead of one long comma-run. ``lead_in`` introduces the list (the detail popup renders
    each newline as its own row); ``trailing`` is an optional closing sentence."""
    lines = [lead_in] + [f"- {item}" for item in items]
    if trailing:
        lines.append(trailing)
    return "\n".join(lines)


def indefinite_article(number: int) -> str:
    """ "A" or "An" before a number that is read aloud ("An 8-cluster solution")."""
    return "An" if str(number).startswith("8") or number in (11, 18) else "A"


def smart_comma_join(items):
    if len(items) == 0:
        return ""

    if len(items) == 1:
        return items[0]

    if len(items) == 2:
        return f"{items[0]}{t('common.and')}{items[1]}"  # " and " / " та "

    # 3+: Oxford comma in English (", and "), none before "та" in Ukrainian academic style.
    return ", ".join(items[:-1]) + f"{t('common.and_final')}{items[-1]}"


def _is_missing_value(value):
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _fixed_decimals(value, decimals):
    """Fixed decimals without a minus sign on a value that rounds to zero ("-0.00")."""
    if np.isinf(value):
        return "-" * (value < 0) + INFINITY
    text = f"{round(value, decimals):.{decimals}f}"
    return text if text.strip("-.0") else text.lstrip("-")


def format_value_apa(value, decimals=1):
    if isinstance(value, str):
        return value
    if _is_missing_value(value):
        return MDASH
    return _fixed_decimals(value, decimals)


def decimals_for_spread(*spreads) -> int:
    """Decimals for the mean, SD, median and IQR of one variable: one as usual, more (up to four) when an SD
    below 0.1 would look like 0.0."""
    smallest = min((abs(sd) for sd in spreads if not _is_missing_value(sd) and abs(sd) > 1e-9), default=1.0)
    return 1 if smallest >= 0.1 else min(4, 1 - math.floor(math.log10(smallest)))


def format_statistic_apa(statistic, decimals=2):
    if isinstance(statistic, str):
        return statistic
    if _is_missing_value(statistic):
        return MDASH
    return _fixed_decimals(statistic, decimals)


def format_p_apa(p, decimals=3, add_equals=False):
    """p in the traditional APA form, the same in every table and report: a significant p by its level
    (< .05, < .01, < .001), any other exactly, without the leading zero. (APA 6 and 7 prefer exact
    values throughout.) ``add_equals`` is for sentences: '= .230'."""
    if isinstance(p, str):
        return "= " * add_equals + p
    if _is_missing_value(p):
        return MDASH
    if p < 0.001:
        return "&lt;&nbsp;.001"
    if p < 0.01:
        return "&lt;&nbsp;.01"
    if p < 0.05:
        return "&lt;&nbsp;.05"
    return "= " * add_equals + f"{round(p, decimals):.{decimals}f}".replace("0.", ".")


def format_r_apa(value, decimals=2):
    """A statistic that cannot exceed 1 in absolute value (correlation, proportion, eta squared,
    Cramer's V, fit index ...) in APA form: fixed decimals without the leading zero, e.g. .85, -.30."""
    if isinstance(value, str):
        return value
    if _is_missing_value(value):
        return MDASH
    text = _fixed_decimals(value, decimals)
    if text.lstrip("-").startswith("0."):
        text = text.replace("0.", ".", 1)
    return text


def get_stars(p):
    """Significance stars: *** p<.001, ** p<.01, * p<.05, otherwise empty."""
    if _is_missing_value(p):
        return ""
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return ""


def value_with_stars(value_html: str, p=None) -> str:
    """A value with its significance stars appended in the same cell (no extra column)."""
    return f"{value_html}{get_stars(p) if p is not None else ''}"


def format_p_apa_prose(p, decimals=3):
    """``format_p_apa`` for a sentence: 'p &lt; .05' or 'p = .230'."""
    if isinstance(p, str) or _is_missing_value(p):
        return format_p_apa(p)
    return f"p {format_p_apa(p, decimals, add_equals=True)}".replace("&nbsp;", " ")


def format_apa(r, p, df, letter):
    """Composite stat string: 'letter(df) = .52, p &lt; .01' (df omitted when NaN)."""
    if _is_missing_value(df):
        return f"{letter} = {format_r_apa(r)}, {format_p_apa_prose(p)}"
    return f"{letter}({df}) = {format_r_apa(r)}, {format_p_apa_prose(p)}"
