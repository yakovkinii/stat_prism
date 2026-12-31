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

from src.common.constant import ColumnType
from src.common.decorators import log_function
from src.data.data import DataColumn
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.utility import apply_normalization, list_error, smart_comma_join, unique_name
from src.side_area_panel.modules.dp_calculate_scale.dp_calculate_scale_result import (
    CalculateScaleResult,
    scale_configs,
    scale_label,
)
from src.side_area_panel.modules.dp_calculate_scale.dp_calculate_scale_ui import Elements

_ITEM_TYPES = (ColumnType.NUMERIC, ColumnType.ORDINAL)


def _face_value_numeric(data, column_name):
    """Numeric item values for Calculate Scale.

    Ordinal columns are deliberately parsed from their displayed values, not from their internal
    order codes. Empty strings / missing values become NaN and are handled by the missing-value
    policy; non-empty, non-numeric labels are reported as invalid input.
    """
    series = data[column_name].data_series
    numeric = pd.to_numeric(series, errors="coerce")
    non_empty = series.notna() & (series.astype(str).str.strip() != "")
    if bool((numeric.isna() & non_empty).any()):
        return numeric, False
    return numeric, True


def _restore_flipped_face_dtype(column, flipped):
    """Store a flipped source column on its face-value scale, preserving ordinal columns as ordinal."""
    if column.column_dtype == "str":
        return flipped.map(lambda v: v if pd.isna(v) else str(int(v) if float(v).is_integer() else v)), "str"
    if column.column_dtype == "int" and flipped.notna().all() and bool((flipped == flipped.round()).all()):
        return flipped.astype("int64"), "int"
    return flipped, "float"


def _set_inverted(column, values):
    """Reverse-keying an ordinal changes its displayed face values but does not make the question numeric.
    With no prescribed order, downstream ordinal analysis infers the new order from those face values."""
    column.data_series, column.column_dtype = _restore_flipped_face_dtype(column, values)
    column.order = {}
    column.automatically_update_order()
    column.inverted = not column.inverted


# The suffixes of 1.4.0 and older, where a question was inverted only once in a step.
_OLD_SUFFIXES = (" (inverted)", " (flipped)")


class _ScaleProblem(Exception):
    """Why one scale cannot be calculated. `incomplete`: an input is only still missing; `field`: the
    column field to outline in the panel, or the name of another control."""

    def __init__(self, message, field, incomplete=False):
        super().__init__(message)
        self.message = message
        self.field = field
        self.incomplete = incomplete


class _Output:
    """The step's output data, shared by its scales: columns keep being found by the name they came in
    with, whatever another scale has renamed them to."""

    def __init__(self, data, first_inversion_wins=False):
        self.source = data
        self.first_inversion_wins = first_inversion_wins
        self.data = data.copy()
        self.names = {name: name for name in data.column_names()}  # input name -> current name
        self.saved = {}  # (input name, suffix) -> (reference, scale) of the inverted columns written so far
        self.replaced = set()  # input names of the columns that now hold their inverted values
        self.conflicts = {}  # input name -> the scales that invert it differently, and how
        self.to_delete = []

    def column(self, name):
        return self.data[self.names[name]]

    def rename(self, name, wanted):
        current = self.names[name]
        if wanted != current:
            self.names[name] = unique_name(wanted, set(self.data.column_names()) - {current})
            self.data.rename_column(current, self.names[name])

    def claim_inverted(self, name, suffix, reference, scale, keep_original):
        """Whether the inverted column still has to be written. Another scale may have saved the same one
        already; if that was with another reference, the two would need different names."""
        if self.first_inversion_wins and not keep_original and suffix in _OLD_SUFFIXES:
            return self.saved.setdefault((name, None), scale) == scale
        first = self.saved.setdefault((name, suffix), (reference, scale))
        if first[0] != reference:
            self.conflicts.setdefault(name, [first]).append((reference, scale))
        return first == (reference, scale)

    def add_inverted_copy(self, name, suffix, values):
        copy = self.source[name].copy()
        copy.color = self.column(name).color
        _set_inverted(copy, values)
        copy.rename(unique_name(self.names[name] + suffix, set(self.data.column_names())))
        self.data.add_column_after(self.names[name], copy)


@log_function
def dp_calculate_scale_main(elements: Elements, result: CalculateScaleResult, update):
    cfg = result.config
    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    result.error_message = ""
    result.warnings = []
    result.notes = []

    # Every scale is computed from the incoming data, so the scales do not affect each other. One that
    # cannot be calculated (yet) is left out; the others are still added.
    output = _Output(data, bool((cfg.scales or {}).get("first_inversion_wins")))
    scales = scale_configs(cfg)
    active = cfg.scales["active"] if cfg.scales else 0
    problems = []
    kept = {column for scale in scales if scale.save_inverted and scale.keep_original for column in _inverted_in(scale)}
    for index, scale in enumerate(scales):
        label = scale_label(scale, index)
        prefix = f"{label}: " if len(scales) > 1 else ""
        try:
            _add_scale(result, data, output, scale, prefix, label, kept)
        except _ScaleProblem as problem:
            problems.append((prefix + problem.message, problem.incomplete))
            if index == active and isinstance(problem.field, str):
                getattr(elements, problem.field).set_alert()
            elif index == active:
                elements.column_selector.set_alert(problem.field)
    if output.conflicts:
        # Which values belong under the shared name is for the user to say, so the step does nothing.
        result.warnings, result.notes = [], []
        result.error_message = list_error(
            "The inverted questions cannot be saved, because these scales use different references for the same "
            "question and suffix:",
            [
                f"{name}: " + ", ".join(f"{scale} ({reference:g})" for reference, scale in uses)
                for name, uses in output.conflicts.items()
            ],
            "Give the scales different suffixes or the same reference, or turn off Save inverted.",
        )
        shown = scale_label(scales[active], active)
        if any(scale == shown for uses in output.conflicts.values() for _, scale in uses):
            elements.inverted_suffix.set_alert()
        result.data = data.copy()
        return result
    for name in dict.fromkeys(output.to_delete):
        output.data.remove_column(output.names[name])

    # What is wrong comes first; only when nothing is, the step just waits for the rest of its inputs.
    errors = [message for message, incomplete in problems if not incomplete]
    if errors:
        result.error_message = "\n\n".join(errors)
    elif problems:
        result.set_incomplete("\n\n".join(message for message, _ in problems))
    result.data = output.data.copy()
    return result


def _inverted_in(cfg) -> list:
    """The questions a scale inverts first."""
    selector = cfg.column_selector or []
    return list((selector[1] if len(selector) > 1 else None) or [])


def _add_scale(result, data, output, cfg, prefix, label, kept):
    """Calculate one scale from the incoming `data` and write it, with what it does to its items, to
    `output`. `kept`: the questions that stay as they are when their inverted values are saved. Raises
    _ScaleProblem before changing anything."""
    selector = cfg.column_selector or []
    question_columns = (selector[0] if selector else None) or []
    # Optional reverse-keyed items (second selector field); flipped first, then pooled in.
    flipped_columns = _inverted_in(cfg)
    all_item_columns = list(question_columns) + list(flipped_columns)
    if not all_item_columns:
        raise _ScaleProblem("Select at least one item column.", 0, incomplete=True)

    available = set(data.column_names())
    if any(c not in available or data[c].column_type not in _ITEM_TYPES for c in all_item_columns):
        raise _ScaleProblem("Calculate Scale accepts numeric or ordinal item columns only.", 0)

    item_values = {}
    invalid_values = []
    for column in all_item_columns:
        item_values[column], valid = _face_value_numeric(data, column)
        if not valid:
            invalid_values.append(column)
    if invalid_values:
        raise _ScaleProblem(list_error("Ordinal item values must be parseable as numbers:", invalid_values), 0)

    # Reverse-keying is an inversion done on face values, so it is only well-defined for an ordinal with
    # no prescribed order (its face values are already validated numeric above); refuse a flipped
    # ordinal that carries a custom order.
    bad_flip = [c for c in flipped_columns if data[c].column_type == ColumnType.ORDINAL and data[c].order]
    if bad_flip:
        raise _ScaleProblem(
            "Cannot invert ordinal column(s) with an assigned category order: "
            + smart_comma_join([str(c) for c in bad_flip])
            + ". Set them to Numeric in Column Properties first.",
            1,
        )

    scale_name = (cfg.name or "").strip()
    if scale_name == "":
        raise _ScaleProblem("Enter a name for the scale.", "name", incomplete=True)
    if scale_name in output.data.column_names():
        # A new column cannot reuse an existing name.
        raise _ScaleProblem(f"A column named '{scale_name}' already exists.", "name")

    action = cfg.questions_action or "Keep"
    saves_inverted = bool(flipped_columns) and cfg.save_inverted and action != "Delete"
    suffix = cfg.inverted_suffix or ""
    if saves_inverted and cfg.keep_original and not suffix.strip():
        raise _ScaleProblem("Enter a suffix, to tell the inverted questions from the original ones.", "inverted_suffix")

    # The easy mistake when items were already inverted upstream (e.g. in Column Properties).
    already_inverted = [c for c in flipped_columns if data[c].inverted]
    if already_inverted:
        result.set_warning(
            prefix
            + list_error("Already inverted; inverting again restores the original direction of:", already_inverted)
        )

    # Reference for reverse-scoring: manual override, else (max + min) over the pooled values
    # of the reverse-keyed columns (same rule as the Invert Scale module).
    flip_reference = cfg.flip_reference
    if flipped_columns and flip_reference is None:
        pooled = pd.concat([item_values[column] for column in flipped_columns], ignore_index=True)
        if not pooled.dropna().empty:
            flip_reference = pooled.max() + pooled.min()

    def _flip(series):
        return flip_reference - series if flip_reference is not None else series

    # A mistyped manual reference moves the inverted items off the scale of the others.
    if flipped_columns and cfg.flip_reference is not None:
        answers = pd.concat([item_values[column] for column in all_item_columns], ignore_index=True)
        inverted = pd.concat([_flip(item_values[column]) for column in flipped_columns], ignore_index=True)
        if inverted.min() < answers.min() or inverted.max() > answers.max():
            result.set_note(
                f"{prefix}With the reference {flip_reference:g}, the inverted answers run from {inverted.min():g} to "
                f"{inverted.max():g}, while the answers themselves run from {answers.min():g} to "
                f"{answers.max():g}. Check the reference: it is usually the lowest plus the highest possible answer."
            )

    # Build an aligned numeric frame of all items (raw questions + reverse-scored columns).
    item_series = [item_values[column] for column in question_columns]
    item_series += [_flip(item_values[column]) for column in flipped_columns]
    items = pd.concat(item_series, axis=1)

    # Missing-value policy:
    #  * "Skip respondent": any missing item -> no scale value for that row.
    #  * "Allow up to max %": aggregate over the present items for rows whose share
    #    of missing items is within the threshold; other rows get no scale value.
    n_items = items.shape[1]
    missing_fraction = items.isna().sum(axis=1) / n_items
    missing_mode = cfg.missing_values or "Skip respondent"
    threshold = cfg.missing_threshold if cfg.missing_threshold is not None else 0
    if missing_mode == "Skip respondent":
        allow = missing_fraction == 0
    else:
        allow = (missing_fraction * 100).round(9) <= threshold

    method = cfg.method or "Sum"
    if method == "Sum":
        aggregated = items.sum(axis=1, min_count=1)  # NaN when no items present
    elif method == "Mean":
        aggregated = items.mean(axis=1)  # skips missing items
    else:
        raise ValueError(f"Unknown aggregation method: {method}")
    scale_series = aggregated.where(allow)

    if cfg.scale and cfg.scale != "None":
        scale_series = apply_normalization(scale_series, cfg.scale)

    scale_series.name = scale_name
    new_column = DataColumn.initialize_from_series(scale_series)
    # A blank (transparent) color means "no color tag" for the new column; keep it untagged.
    if cfg.color:
        new_column.color = cfg.color

    # Insert the scale after the right-most of its item columns (by position in the data), so it
    # lands after all of them rather than in the middle when reverse-scored items sit earlier.
    names = data.column_names()
    last_item = max(all_item_columns, key=names.index)
    output.data.add_column_after(output.names[last_item], new_column)

    # The inverted questions to save: in place of the original ones, or as new columns beside them.
    to_save, replaced = [], set()
    if saves_inverted and flip_reference is not None:
        to_save = [
            c for c in flipped_columns if output.claim_inverted(c, suffix, flip_reference, label, cfg.keep_original)
        ]
        replaced = {column for column in to_save if column not in kept and column not in output.replaced}
        output.replaced |= replaced
        for column in replaced:
            _set_inverted(output.column(column), _flip(item_values[column]))

    # Decide what happens to the item columns the scale was built from.
    if cfg.color and action != "Delete":  # a blank (transparent) color leaves the items' tags unchanged
        for column in all_item_columns:
            output.column(column).color = cfg.color
    if action == "Delete":
        output.to_delete += all_item_columns  # once all scales are done: another one may use them too
    elif action == "Auto-rename":
        # Auto-rename already gives a fresh "<scale> Q{i}" name, so a replaced question gets no suffix.
        for i, column in enumerate(all_item_columns, start=1):
            output.rename(column, f"{scale_name} Q{i}")
    elif action == "Keep":
        for column in flipped_columns:
            # Say in the name that a replaced column is inverted -- unless this only turned an already
            # inverted one back. (Projects older than 1.4.0 keep the names their later steps refer to.)
            if column in replaced and (output.column(column).inverted or suffix == " (flipped)"):
                output.rename(column, column + suffix)
    else:
        raise ValueError(f"Unknown questions action: {action}")
    for column in to_save:
        if column not in replaced:
            output.add_inverted_copy(column, suffix, _flip(item_values[column]))
