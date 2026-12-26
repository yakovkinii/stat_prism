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


from src.common.decorators import log_function
from src.common.rename_rules import evaluate_names, pattern_error
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.utility import list_error
from src.side_area_panel.modules.dp_rename.dp_rename_result import RenameResult
from src.side_area_panel.modules.dp_rename.dp_rename_ui import Elements

# "remove_prefix" / "remove_suffix" -> wording for the error message.
_FIELD_WORDS = {"remove_prefix": "remove-prefix", "remove_suffix": "remove-suffix"}


@log_function
def dp_rename_main(elements: Elements, result: RenameResult, update):
    cfg = result.config
    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    new_data = data.copy()
    # Default to a pass-through so downstream stays valid while inputs are incomplete or invalid.
    result.data = new_data
    result.error_message = ""

    selected = cfg.column_selector[0] if cfg.column_selector else None
    if not selected:
        elements.column_selector.set_alert(0)
        result.set_incomplete("Select at least one column.")
        return result

    valid = [c for c in selected if c in new_data.column_names()]
    if not valid:
        elements.column_selector.set_alert(0)
        result.error_message = "Selected column(s) not available."
        return result

    spec = cfg.rename_spec
    bad_pattern = pattern_error(spec)
    if bad_pattern:
        field, message = bad_pattern
        elements.rename_spec.set_alert(field)
        result.error_message = f"Invalid {_FIELD_WORDS.get(field, field)} pattern: {message}"
        return result

    # The new names must be non-blank, unique among themselves, and must not collide with a column
    # that was not selected (the kept columns). Any clash makes the whole step a no-op. The same
    # check drives the red rows in the side-panel preview (evaluate_names is shared).
    valid_set = set(valid)
    kept = [c for c in new_data.column_names() if c not in valid_set]
    new_names, bad = evaluate_names(valid, kept, spec)
    clashing = [old_name for old_name, is_bad in zip(valid, bad) if is_bad]
    if clashing:
        # No selector alert here: the offending names are reddened per-column in the preview list.
        result.error_message = list_error(
            "Rename would create blank, duplicate, or clashing names for:",
            clashing,
            "Nothing was changed.",
        )
        return result

    # Capture the column objects by their current names before any rename, so renaming one never
    # disturbs the lookup of another (e.g. when two columns swap names).
    columns = [new_data[old_name] for old_name in valid]
    for column, new_name in zip(columns, new_names):
        if column.column_name != new_name:
            column.rename(new_name)

    # Color tag: only override when the picker carries an explicit value ("" clears the tag, a hex
    # string sets it); an unset picker (None) leaves each column's existing color alone.
    if cfg.color is not None:
        for column in columns:
            column.color = cfg.color or None

    new_data.update_lookups()
    result.data = new_data
    return result
