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

from src.common.constant import ColumnType
from src.common.decorators import log_function
from src.data.data import apply_entry_mode
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.utility import list_error
from src.side_area_panel.modules.dp_bootstrap.dp_bootstrap_main import _na_for, _new_id_values, _rebuild_series
from src.side_area_panel.modules.dp_manual_entry.dp_manual_entry_result import ManualEntryResult


def _is_blank(value) -> bool:
    return value is None or str(value).strip() == ""


def _coerce(value, column, not_numbers):
    """Turn an entered string into a value consistent with the column's type (blank -> NA). In a numeric
    column a decimal comma is accepted; anything that is not a number becomes NA and is listed in
    ``not_numbers``."""
    if _is_blank(value):
        return _na_for(column)
    if column.column_type == ColumnType.NUMERIC:
        try:
            number = float(str(value).replace(",", "."))
        except ValueError:
            number = np.nan
        if not np.isfinite(number):
            not_numbers.append(f"{column.column_name}: {value}")
            return np.nan
        return int(number) if (column.column_dtype == "int" and float(number).is_integer()) else number
    return str(value)


def _type_empty_columns(data, schema):
    """A column without a single value (as in a dataset created from scratch) has no type of its own yet, so
    it takes the one of its entry field: a number pad collects numbers, not text."""
    modes = {spec.get("name"): spec.get("mode") for spec in schema or [] if isinstance(spec, dict)}
    for column in data.columns:
        mode = modes.get(column.column_name)
        if column.column_type == ColumnType.ID or mode not in ("int", "float"):
            continue
        if all(_is_blank(value) for value in column.data_series.dropna()):
            column.column_type = ColumnType.NUMERIC
            column.column_dtype = mode
            column.is_numeric = True


@log_function
def dp_manual_entry_main(elements, result: ManualEntryResult, update) -> ManualEntryResult:
    cfg = result.config
    data = DATA_MANAGER.get_data_from_data_label(data_label=cfg.data_source, current_result_id=result.unique_id)
    new_data = data.copy()
    rows = cfg.rows or []
    n = len(rows)
    result.warnings = []
    not_numbers = []
    _type_empty_columns(new_data, cfg.schema)

    for column in new_data.columns:
        name = column.column_name
        existing = column.data_series.tolist()
        if column.column_type == ColumnType.ID:
            added = _new_id_values(column.data_series, n, prefix="added_")
        else:
            added = [_coerce(row.get(name), column, not_numbers) for row in rows]
        _rebuild_series(column, existing + list(added))

    if not_numbers:
        result.set_warning(list_error("Answers that are not numbers were left empty:", not_numbers))
    known = set(new_data.column_names())
    entered = dict.fromkeys(name for row in rows for name, value in row.items() if not _is_blank(value))
    unknown = [name for name in entered if name not in known]
    if unknown:
        result.set_warning(list_error("Answers were entered for columns that are no longer in the data:", unknown))

    new_data.update_lookups()
    for column in new_data.columns:
        if column.column_type in (ColumnType.ORDINAL, ColumnType.NOMINAL):
            column.automatically_update_order()

    # Carry the schema forward as column metadata (entry mode only -- never values/dtype/order), so a
    # later Add-Rows step chained on this one inherits the same entry controls instead of re-declaring
    # them. Matched to the column by exact name.
    by_name = {col.column_name: col for col in new_data.columns if col.column_type != ColumnType.ID}
    for spec in cfg.schema or []:
        if isinstance(spec, dict):
            column = by_name.get(spec.get("name") or "")
            if column is not None:
                apply_entry_mode(column, spec.get("mode"), spec.get("values"))

    result.data = new_data
    result.update_description()
    update(100)
    return result
