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
from src.data.data import infer_ordinal_order
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.outlier_logic import plain_number
from src.side_area_panel.modules.common.utility import list_error
from src.side_area_panel.modules.dp_impute.dp_impute_result import ImputeResult
from src.side_area_panel.modules.dp_impute.dp_impute_ui import Elements


def _missing_mask(series: pd.Series) -> pd.Series:
    """True where the cell is missing or blank -- captures both NaN and empty strings ""."""
    return series.isna() | (series.astype(str).str.strip() == "")


@log_function
def dp_impute_main(elements: Elements, result: ImputeResult, update):
    cfg = result.config
    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    new_data = data.copy()
    # Default to a pass-through so downstream stays valid while inputs are incomplete.
    result.data = new_data
    result.filled_count = 0
    result.removed_count = 0
    result.error_message = ""
    result.warnings = []
    result.notes = []

    selected = cfg.column_selector[0] if cfg.column_selector else None
    if not selected:
        elements.column_selector.set_alert(0)
        result.set_incomplete("Select at least one column.")
        return result

    method = cfg.method or "Mean"

    if method == "Mean":
        ordinal_selected = [c for c in selected if new_data[c].column_type == ColumnType.ORDINAL]
        if ordinal_selected:
            elements.column_selector.set_alert(0)
            result.error_message = list_error("Mean imputation does not accept ordinal columns:", ordinal_selected)
            return result

    if method == "Remove rows":
        # Drop every row missing any selected column.
        keep = pd.Series(True, index=new_data[selected[0]].data_series.index)
        for column_name in selected:
            keep = keep & ~_missing_mask(new_data[column_name].data_series)
        result.removed_count = int((~keep).sum())
        for column in new_data.columns:
            column.data_series = column.data_series[keep]
        result.data = new_data
        return result

    filled = 0
    not_numeric = []
    for column_name in selected:
        column = new_data[column_name]
        series = column.data_series
        missing = _missing_mask(series)
        n_missing = int(missing.sum())
        if n_missing == 0:
            continue

        is_ordinal = column.column_type == ColumnType.ORDINAL
        if method == "Median" and is_ordinal:
            # Median is an order statistic -> a real category. Take it on the order codes and fill with
            # that face-value category (works for non-numeric labels too); no numeric cast, no warning.
            codes = series.map(infer_ordinal_order(column)).dropna()
            if codes.empty:
                continue
            fill_value = new_data.to_face_value(column_name, codes.quantile(0.5, interpolation="nearest"))
            column.data_series = series.where(~missing, fill_value)
        elif method in ("Mean", "Median"):
            # Mean is numeric-only (ordinals were rejected above). Median on numeric columns is
            # arithmetic; ordinal median uses the order-statistic branch above.
            numeric = pd.to_numeric(series, errors="coerce")
            if bool((numeric.isna() & ~missing).any()) or bool(missing.all()):
                not_numeric.append(column_name)
                continue
            fill_value = numeric.mean() if method == "Mean" else numeric.median()
            if column.is_numeric:
                column.data_series = numeric.where(~missing, fill_value)
            else:
                column.data_series = series.where(~missing, plain_number(fill_value, digits=6))
        elif method == "Mode":
            present = series[~missing]
            if present.empty:
                continue
            fill_value = present.mode().iloc[0]
            column.data_series = series.where(~missing, fill_value)
        elif method == "Constant value":
            constant = cfg.constant_value
            if constant in (None, ""):
                elements.constant_value.set_alert()
                result.set_incomplete("Enter a constant value to fill with.")
                return result
            fill_value = constant
            if column.is_numeric:
                try:
                    fill_value = float(str(constant).replace(",", "."))
                except ValueError:
                    fill_value = np.nan
                if not np.isfinite(fill_value):
                    not_numeric.append(column_name)
                    continue
            column.data_series = series.where(~missing, fill_value)
        else:
            continue

        column.automatically_update_order()  # the filled-in value may be a new category
        filled += n_missing

    result.filled_count = filled
    if not_numeric and method == "Constant value":
        elements.constant_value.set_alert()
        result.error_message = list_error(
            f"'{cfg.constant_value}' is not a number, so nothing was filled in:", not_numeric
        )
    elif not_numeric:
        result.set_note(list_error(f"{method} needs numbers, so nothing was filled in:", not_numeric))
    result.data = new_data
    return result
