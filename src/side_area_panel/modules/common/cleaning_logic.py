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

from src.data.data import is_empty_value
from src.side_area_panel.modules.common.removal import ids_for_mask

CHECK_DUPLICATES = "Duplicate entries"
CHECK_LONGSTRING = "Long string"
CHECK_MISSING = "High missingness"
CHECK_LOWVAR = "Low variability"

# Long string leads the list so it is the default check (the most common careless-response screen).
CHECKS = [CHECK_LONGSTRING, CHECK_DUPLICATES, CHECK_MISSING, CHECK_LOWVAR]

_SENTINEL = object()


def _answer(value):
    """An answer as it is compared between questions: 3, 3.0 and "3" are the same, a blank is missing. Not the
    order codes of ordinal columns: those can differ between questions for the same answer."""
    if is_empty_value(value):
        return np.nan
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return number if math.isfinite(number) else str(value)


def _items_needed(min_pct, n_items):
    """The smallest number of items that is at least min_pct% of them."""
    return math.ceil(round(min_pct / 100 * n_items, 9))


def _frame(data, columns):
    cols = [c for c in (columns or []) if c in data.column_names()]
    if not cols:
        return None
    return pd.concat([data[c].data_series.map(_answer) for c in cols], axis=1)


def _longest_run(values) -> int:
    """Longest run of identical *consecutive* answers; missing values break runs."""
    best = current = 0
    prev = _SENTINEL
    for value in values:
        if pd.isna(value):
            prev = _SENTINEL
            current = 0
            continue
        if value == prev:
            current += 1
        else:
            prev = value
            current = 1
        if current > best:
            best = current
    return best


def _flagged(data, mask, reasons) -> dict:
    """{respondent ID: why they were flagged} for the rows where ``mask`` is True."""
    return dict(zip(ids_for_mask(data, mask), reasons[mask]))


def detect_duplicates(data, columns) -> dict:
    """Rows that repeat an earlier row across the selected columns (first kept)."""
    frame = _frame(data, columns)
    if frame is None:
        return {}
    pattern = frame.groupby(list(frame.columns), dropna=False, sort=False).ngroup()
    first_ids = data.get_id_series().groupby(pattern).transform("first")
    return _flagged(data, frame.duplicated(keep="first"), "same answers as " + first_ids.astype(str))


def detect_longstring(data, columns, min_pct) -> dict:
    """Respondents whose longest identical consecutive run covers >= min_pct% of items."""
    frame = _frame(data, columns)
    if frame is None or frame.shape[1] < 2:
        return {}
    n_items = frame.shape[1]
    need = max(2, _items_needed(min_pct, n_items))
    runs = frame.apply(lambda row: _longest_run(row.tolist()), axis=1)
    return _flagged(data, runs >= need, runs.map(lambda run: f"{run} of {n_items} identical in a row"))


def detect_low_variability(data, columns, min_pct) -> dict:
    """Respondents whose single most-common answer covers >= min_pct% of items (little
    variation across questions), regardless of order."""
    frame = _frame(data, columns)
    if frame is None or frame.shape[1] < 2:
        return {}
    n_items = frame.shape[1]
    need = max(2, _items_needed(min_pct, n_items))

    def modal_count(row):
        present = row.dropna()
        if present.empty:
            return 0
        return int(present.value_counts().iloc[0])

    counts = frame.apply(modal_count, axis=1)
    return _flagged(data, counts >= need, counts.map(lambda count: f"{count} of {n_items} answers the same"))


def detect_high_missing(data, columns, min_pct) -> dict:
    """Respondents who left >= min_pct% of the selected items blank."""
    frame = _frame(data, columns)
    if frame is None:
        return {}
    n_items = frame.shape[1]
    need = max(1, _items_needed(min_pct, n_items))
    missing = frame.isna().sum(axis=1)
    return _flagged(data, missing >= need, missing.map(lambda count: f"{count} of {n_items} blank"))


def detect_response_quality(data, check, columns, min_pct) -> dict:
    """{respondent ID: reason} for the respondents the check flags, in data order."""
    if check == CHECK_DUPLICATES:
        return detect_duplicates(data, columns)
    if check == CHECK_LONGSTRING:
        return detect_longstring(data, columns, min_pct)
    if check == CHECK_MISSING:
        return detect_high_missing(data, columns, min_pct)
    if check == CHECK_LOWVAR:
        return detect_low_variability(data, columns, min_pct)
    return {}
