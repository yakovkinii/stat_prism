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
from src.data.data import OrdinalCastError
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.outlier_logic import (
    detect_grouped_outliers,
    detect_nd_outliers,
    detect_univariate_outliers,
)
from src.side_area_panel.modules.common.removal import clear_removal, finalize_removal
from src.side_area_panel.modules.common.utility import ordinal_cast_error_message
from src.side_area_panel.modules.dp_outliers.dp_outliers_result import (
    SCOPE_MULTIVARIATE,
    SCOPE_PER_COLUMN,
    SCOPE_WITHIN_GROUPS,
    OutliersResult,
)
from src.side_area_panel.modules.dp_outliers.dp_outliers_ui import Elements


@log_function
def dp_outliers_main(elements: Elements, result: OutliersResult, update):
    """Flag outlier rows and remove the ticked ones. Scope selects the rule: per-column IQR/Z-score,
    the same within each subgroup of a grouping column, or a multivariate Mahalanobis cutoff across
    two or more columns."""
    cfg = result.config
    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    result.warnings = []
    result.notes = []

    if not cfg.enabled:
        return clear_removal(result, data)  # disabled -> no-op, stays in chain

    scope = cfg.scope or SCOPE_PER_COLUMN
    selected = cfg.column_selector[0] if cfg.column_selector else None

    if scope == SCOPE_MULTIVARIATE:
        if not selected or len(selected) < 2:
            # Multivariate (Mahalanobis) outliers are undefined for a single column.
            elements.column_selector.set_alert(0)
            return clear_removal(result, data, "Select two or more columns.", incomplete=True)
    elif not selected:
        elements.column_selector.set_alert(0)
        return clear_removal(result, data, "Select at least one column.", incomplete=True)

    grouping = None
    if scope == SCOPE_WITHIN_GROUPS:
        grouping = cfg.column_selector[1] if cfg.column_selector and len(cfg.column_selector) > 1 else None
        if not grouping:
            elements.column_selector.set_alert(1)
            return clear_removal(result, data, "Select a grouping column.", incomplete=True)

    # Outlier detection is numeric: ordinals are used via their face values (error on non-numeric
    # categories, warn that they were cast). The grouping column is only used to split, not cast.
    columns = [c for c in selected if c in data.column_names()]
    try:
        data.get_numeric_face_dataframe(columns)
    except OrdinalCastError as error:
        elements.column_selector.set_alert(0)
        return clear_removal(result, data, ordinal_cast_error_message(error.column_name))

    if scope == SCOPE_WITHIN_GROUPS:
        candidates = detect_grouped_outliers(data, columns, grouping[0], cfg.method or "IQR")
    elif scope == SCOPE_MULTIVARIATE:
        candidates = detect_nd_outliers(data, columns)
    else:
        candidates = detect_univariate_outliers(data, columns, cfg.method or "IQR")
    result.flagged_count = len(candidates)
    exceptions = set(cfg.remove_list or [])
    kept = exceptions if cfg.remove_by_default else [i for i in candidates if i not in exceptions]
    return finalize_removal(result, data, candidates, kept)
