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
import re

import pandas as pd

from src.common.constant import ColumnType
from src.common.decorators import log_function
from src.data.data import DataColumn
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.utility import unique_name
from src.side_area_panel.modules.dp_group.dp_group_result import GroupValuesResult
from src.side_area_panel.modules.dp_group.dp_group_ui import Elements


def _parse_floats(text):
    return [float(token) for token in re.split(r"[,;\s]+", (text or "").strip()) if token != ""]


def _auto_labels(thresholds, lower_inclusive):
    """Auto labels for the bins. `lower_inclusive` True means bins are right-closed (a, b]
    (a split point falls in the lower group); False means left-closed [a, b) (higher group).
    Worded rather than symbolic (no <, >, or en-dash) so the labels stay readable in the
    plain-text data viewer and don't break HTML rendering when the grouped column is later
    used as a category in a result table. "or less"/"or more" mark the inclusive end, and
    "25 to under 45" / "over 25 to 45" say which group a border value is in."""
    borders = [f"{value:.15g}" for value in thresholds]
    if lower_inclusive:
        first, last = f"{borders[0]} or less", f"over {borders[-1]}"
    else:
        first, last = f"under {borders[0]}", f"{borders[-1]} or more"
    labels = [first]
    for low, high in zip(borders[:-1], borders[1:]):
        labels.append(f"over {low} to {high}" if lower_inclusive else f"{low} to under {high}")
    labels.append(last)
    return labels


@log_function
def dp_group_main(elements: Elements, result: GroupValuesResult, update):
    cfg = result.config
    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    new_data = data.copy()
    result.data = new_data
    result.error_message = ""
    result.notes = []
    result.group_labels = []

    selected = cfg.column_selector[0] if cfg.column_selector else None
    if not selected:
        elements.column_selector.set_alert(0)
        result.set_incomplete("Select a column to group.")
        return result
    column_name = selected[0]

    try:
        parsed = _parse_floats(cfg.thresholds)
    except ValueError:
        elements.thresholds.set_alert()
        result.error_message = "Enter valid numeric thresholds."
        return result
    # pd.cut needs strictly increasing edges: keep only finite split points, sorted and
    # de-duplicated. Duplicates / NaN / inf would otherwise raise mid-computation and
    # surface as a generic error.
    thresholds = sorted({t for t in parsed if math.isfinite(t)})
    if not thresholds:
        result.set_incomplete("Enter at least one split threshold.")
        return result  # no usable split points -> no grouping

    # "Lower group" -> a split point joins the lower bin (right-closed (a, b]); the default
    # "Higher group" -> it joins the higher bin (left-closed [a, b)).
    lower_inclusive = cfg.split_side == "Lower group"

    expected = len(thresholds) + 1
    names = [n.strip() for n in re.split(r"[,;]", cfg.names) if n.strip()] if (cfg.names or "").strip() else []
    labels = names if len(names) == expected else _auto_labels(thresholds, lower_inclusive)
    if names and len(names) != expected:
        result.set_note(f"{expected} groups but {len(names)} names: automatic names are used.")

    edges = [-math.inf] + thresholds + [math.inf]
    numeric = pd.to_numeric(new_data[column_name].data_series, errors="coerce")
    if numeric.notna().sum() == 0:
        # Nothing numeric to split (e.g. a text-labelled column) -> flag instead of
        # producing an all-blank column.
        elements.column_selector.set_alert(0)
        result.error_message = "Selected column has no numeric values to split."
        return result
    binned = pd.cut(numeric, bins=edges, labels=labels, right=lower_inclusive, ordered=False).astype(object)

    base = (cfg.new_name or "").strip() or f"{column_name} (group)"
    binned.name = unique_name(base, set(new_data.column_names()))

    new_col = DataColumn.initialize_from_series(binned)
    new_col.column_type = ColumnType.ORDINAL
    new_col.order = {label: i + 1 for i, label in enumerate(labels)}
    new_col.automatically_update_order()
    # A grouped column is a derivative of its source, so it inherits the source's colour tag.
    new_col.color = new_data[column_name].color

    new_data.add_column_after(column_name, new_col)
    result.group_labels = [str(label) for label in labels]
    result.data = new_data
    return result
