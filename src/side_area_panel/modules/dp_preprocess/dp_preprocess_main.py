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
import pandas as pd

from src.common.constant import ColumnType
from src.common.decorators import log_function
from src.data.data import category_display_value, is_empty_value
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.utility import apply_normalization, list_error, unique_name
from src.side_area_panel.modules.dp_preprocess.dp_preprocess_result import PreprocessResult
from src.side_area_panel.modules.dp_preprocess.dp_preprocess_ui import Elements


def _normalized_mapping(spec):
    return {category_display_value(source): target for source, target in (spec.get("mapping") or [])}


def _mapped_value(value, mapping):
    return mapping.get(category_display_value(value), value)


def _remap_prescribed_order(order, mapping):
    if not order:
        return {}
    remapped = {}
    for raw, _rank in sorted(order.items(), key=lambda item: item[1]):
        value = _mapped_value(raw, mapping)
        if is_empty_value(value):
            continue  # recoded to missing: no longer a category
        value = str(value)
        if value not in remapped:
            remapped[value] = len(remapped) + 1
    return remapped


def _inverted_values(series, reference):
    """Reverse-scored numbers (reference - x)."""
    return reference - pd.to_numeric(series, errors="coerce")


def _invert_reference(column, invert, columns_by_original):
    """The reference for reverse-scoring one column: the manual one, else (max + min) over the values
    of every column inverted together with it (``pool``) -- so an item where nobody picked the extreme
    answer is still reversed on the scale's real range. None when there are no numbers to go by."""
    if invert.get("reference") is not None:
        return invert["reference"]
    pool = [columns_by_original[name] for name in (invert.get("pool") or []) if name in columns_by_original]
    numbers = [pd.to_numeric(c.data_series, errors="coerce") for c in [column, *pool]]
    values = pd.concat(numbers, ignore_index=True).dropna()
    return None if values.empty else values.max() + values.min()


def _set_numeric(col, values):
    """Store numeric values as whole numbers when they all are (and none is missing), else decimals."""
    is_whole = np.isfinite(values).all() and (values == values.round()).all() and (values.abs() < 2**63).all()
    if bool(is_whole):
        col.data_series, col.column_dtype = values.astype("int64"), "int"
    else:
        col.data_series, col.column_dtype = values, "float"


def _cast_failure_line(name, series, failed):
    """ "<column>: 12 values, e.g. '22 years', '21 y'" -- enough to see what needs recoding."""
    examples = ", ".join(f"'{v}'" for v in list(dict.fromkeys(series[failed].astype(str)))[:3])
    count = int(failed.sum())
    return f"{name}: {count} value{'s' if count != 1 else ''}, e.g. {examples}"


@log_function
def dp_preprocess_main(elements: Elements, result: PreprocessResult, update):
    cfg = result.config
    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    new_data = data.copy()
    result.error_message = ""

    specs = {s["original"]: s for s in (cfg.columns or []) if isinstance(s, dict) and "original" in s}

    # Columns flagged for removal (never remove every column -> that would empty the data).
    remove_names = {name for name, s in specs.items() if s.get("remove")}
    if remove_names and len(remove_names) >= len(new_data.column_names()):
        remove_names = set()

    cast_failed = {}  # original name -> message line: Numeric cast left unparseable values missing
    not_inverted = []  # names whose values cannot be reversed
    log_lost = []  # names where Log dropped values <= 0

    # Pass 1, per column: values, type, order, name, color.
    names = new_data.column_names()
    renamed = {name for name, s in specs.items() if (s.get("new_name") or "").strip() not in ("", name)}
    assigned = {name for name in names if name not in renamed and name not in remove_names}
    columns_by_original = {}
    for col in list(new_data.columns):
        original = col.column_name
        if original in remove_names:
            new_data.remove_column(original)
            continue
        columns_by_original[original] = col
        spec = specs.get(original)
        if spec is None:
            continue

        # 1. Value mapping (keys are the original values; unmapped values pass through).
        mapping = _normalized_mapping(spec)
        if mapping:
            col.data_series = col.data_series.map(lambda v: _mapped_value(v, mapping))

        # 2. Target type: cast the values now (after mapping), not just at analysis time.
        #    nominal / ordinal -> string labels; numeric -> int when possible, else float.
        try:
            ctype = ColumnType(spec.get("type"))
        except ValueError:
            ctype = col.column_type
        col.column_type = ctype
        col.is_numeric = ctype == ColumnType.NUMERIC
        if ctype == ColumnType.NUMERIC:
            coerced = pd.to_numeric(col.data_series, errors="coerce")
            # Flag non-empty values that could not be parsed (they became missing).
            non_empty = col.data_series.notna() & (col.data_series.astype(str).str.strip() != "")
            failed = coerced.isna() & non_empty
            if bool(failed.any()):
                cast_failed[original] = _cast_failure_line(original, col.data_series, failed)
            _set_numeric(col, coerced)
        else:
            # Keep NaN as NaN; everything else becomes a string label.
            col.data_series = col.data_series.apply(lambda v: v if pd.isna(v) else str(v))
            col.column_dtype = "str"

        # 3. Ordering (ordinal / nominal). Only (re)build the order when the user gave an explicit one
        #    (listing the values as they are after the recoding, stringified to match the labels).
        #    Otherwise keep the column's existing/upstream order.
        if ctype in (ColumnType.ORDINAL, ColumnType.NOMINAL):
            if spec.get("order"):
                col.order = {}
                for raw in spec["order"]:
                    value = str(raw)
                    if value not in col.order and not is_empty_value(raw):
                        col.order[value] = len(col.order) + 1
            elif mapping or col.order:
                col.order = _remap_prescribed_order(col.order, mapping)
            col.automatically_update_order()
        else:
            col.order = {}

        # 4. Rename (kept unique).
        target = (spec.get("new_name") or "").strip() or original
        if target != original:
            target = unique_name(target, assigned)
            col.rename(target)
        assigned.add(target)

        # 5. Color tag (data-viewer header / column-selector background). Only override when the
        #    spec carries an explicit "color" key; without one the upstream tag is left as-is (the
        #    "no change" default). An explicit None clears the tag.
        if "color" in spec:
            col.color = spec["color"]
    new_data.update_lookups()

    # Pass 2, once every column has its final values: invert, then normalize. References are resolved
    # before any column is inverted, since columns inverted together share one.
    references = {
        original: _invert_reference(col, specs[original]["invert"], columns_by_original)
        for original, col in columns_by_original.items()
        if specs.get(original, {}).get("invert")
    }
    for original, col in columns_by_original.items():
        spec = specs.get(original)
        if spec is None:
            continue
        outputs = [col]
        # The marker says which way the column runs: set by hand for data inverted before the import, and
        # turned over by an inversion here (inverting an inverted column restores its direction).
        if spec.get("mark_inverted") is not None:
            col.inverted = bool(spec["mark_inverted"])
        invert = spec.get("invert")
        if invert:
            # Numeric columns only. Reversing an ordinal's category order would be ignored by every study
            # that reads its labels as numbers (sums, Cronbach's alpha), so it is not offered.
            reference = references[original]
            if col.column_type != ColumnType.NUMERIC or reference is None:
                not_inverted.append(col.column_name)
            else:
                target = col
                if invert.get("mode") == "add":
                    target = col.copy()
                    name = f"{invert.get('prefix') or ''}{col.column_name}{invert.get('suffix') or ''}"
                    target.rename(unique_name(name, assigned))
                    assigned.add(target.column_name)
                    new_data.add_column_after(col.column_name, target)
                    outputs.append(target)
                _set_numeric(target, _inverted_values(col.data_series, reference))
                target.inverted = not col.inverted

        method = spec.get("normalize")
        if method and col.column_type == ColumnType.NUMERIC:
            for output in outputs:
                values = pd.to_numeric(output.data_series, errors="coerce").astype(float)
                normalized = apply_normalization(values, method)
                if bool((normalized.isna() & values.notna()).any()):
                    log_lost.append(output.column_name)
                _set_numeric(output, normalized)

    new_data.update_lookups()
    messages = []
    gone = [name for name in specs if name not in names]
    if gone:
        messages.append(
            list_error(
                "Changes were set for columns that are no longer in the data:",
                gone,
                "If they were renamed in an earlier step, set the changes again for the new names.",
            )
        )
    if cast_failed:
        elements.columns.set_alert(cast_failed)
        messages.append(
            list_error(
                "Some values are not numbers and were set to missing:",
                cast_failed.values(),
                "Recode them, or keep the column as text.",
            )
        )
    if not_inverted:
        messages.append(
            list_error(
                "Not inverted (only numeric columns can be):",
                not_inverted,
                "Recode the answers to numbers and set the type to Numeric.",
            )
        )
    if log_lost:
        messages.append(list_error("Log is undefined for values of 0 or less; they were set to missing:", log_lost))
    result.error_message = "\n\n".join(messages)

    result.data = new_data
    return result
