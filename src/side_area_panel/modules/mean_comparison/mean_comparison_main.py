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


import logging

from src.common.constant import ColumnType
from src.common.decorators import log_function
from src.common.translations import t
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.mean_comparison.anova import recalculate_mean_comparison_anova
from src.side_area_panel.modules.mean_comparison.constant import AssumptionChecksInGrouping, MeanComparisonMethod
from src.side_area_panel.modules.mean_comparison.mean_comparison_result import MeanComparisonResult
from src.side_area_panel.modules.mean_comparison.mean_comparison_ui import Elements
from src.side_area_panel.modules.mean_comparison.preprocessing import prepare_df_for_mean_comparison
from src.side_area_panel.modules.mean_comparison.t_test import recalculate_mean_comparison_t_test

# Smallest per-group sample size the tests can run on.
_MIN_GROUP_SIZE = 3


def _fail(result: MeanComparisonResult, message: str) -> MeanComparisonResult:
    """Show a validation message to the user and log it, then stop."""
    logging.warning("T-test/ANOVA: %s", message)
    result.set_error(message)
    return result


def _sparse_columns(data, cfg, df, grouping_column):
    """Value columns with too few answers in some group for the tests that will run on them, and the
    number needed: 3 for the Shapiro-Wilk check, 2 for a parametric test, 1 for a rank test."""
    parametric = cfg.method in (MeanComparisonMethod.HOMOGENEOUS.value, MeanComparisonMethod.INHOMOGENEOUS.value)
    checked = (
        cfg.method == MeanComparisonMethod.AUTO.value
        or cfg.assumption_checks == AssumptionChecksInGrouping.ALWAYS.value
    )
    numeric_types = (ColumnType.NUMERIC, ColumnType.ORDINAL) if parametric else (ColumnType.NUMERIC,)
    sparse, required = [], 0
    for column in cfg.column_selector[0]:
        needed = 2 if parametric else 1
        if checked and data[column].column_type in numeric_types:
            needed = _MIN_GROUP_SIZE
        if df.groupby(grouping_column, sort=False)[column].count().min() < needed:
            sparse.append(column)
            required = max(required, needed)
    return sparse, required


@log_function
def recalculate_mean_comparison_study(elements: Elements, result: MeanComparisonResult, update) -> MeanComparisonResult:
    """Validate the inputs, then route to the t-test family (two groups) or the
    ANOVA family (three or more groups). Unexpected exceptions are handled centrally
    by the panel's recalculate()."""
    cfg = result.config
    result.result_elements = []
    result.warnings = []

    grouping_columns = cfg.column_selector[1]
    if len(grouping_columns) != 1:
        result.set_placeholder(t("ttest.error.one_grouping"))
        return result
    grouping_column = grouping_columns[0]

    if cfg.assumption_checks == AssumptionChecksInGrouping.NEVER.value and (
        cfg.method == MeanComparisonMethod.AUTO.value
    ):
        return _fail(result, t("ttest.error.auto_no_assumptions"))

    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    df = prepare_df_for_mean_comparison(data=data, cfg=cfg)

    groups = list(df[grouping_column].dropna().unique())
    if len(groups) < 2:
        return _fail(result, t("ttest.error.not_enough_groups", groups=", ".join(map(str, groups))))

    group_sizes = df.groupby(grouping_column, sort=False).size()
    if group_sizes.min() < _MIN_GROUP_SIZE:
        return _fail(result, t("ttest.error.insufficient_population", groups=str(group_sizes.to_dict())))

    selected_columns = cfg.column_selector[0]
    sparse, required = _sparse_columns(data, cfg, df, grouping_column)
    if sparse:
        return _fail(result, t("ttest.error.sparse_columns", columns=", ".join(sparse), n=required))
    constant = [column for column in selected_columns if df[column].nunique() < 2]
    if constant:
        result.set_warning(t("ttest.warning.constant", columns=", ".join(constant)))
    result.title_context = ", ".join(col[:16] for col in selected_columns)
    if grouping_column:
        result.title_context += "\n" + str(grouping_column)[:16]

    update(5)
    if len(groups) == 2:
        result = recalculate_mean_comparison_t_test(data, result, update)
    else:
        result = recalculate_mean_comparison_anova(data, result, update)
    update(100)
    return result
