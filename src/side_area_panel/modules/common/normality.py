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
from scipy import stats

from src.common.translations import t
from src.side_area_panel.modules.common.column_numbering import ColumnNumbering
from src.side_area_panel.modules.common.result.html_result import Cell, HTMLTableV2, Row
from src.side_area_panel.modules.common.utility import format_p_apa, format_r_apa
from src.side_area_panel.modules.common.verbal.test import TestResult, describe_single_test_multiple_variables


def shapiro_wilk(values):
    """(W, p) of the Shapiro-Wilk test; both missing when all values are the same: such values are not
    normally distributed, though scipy reports W = 1 and p = 1 for them."""
    if values.nunique() < 2:
        return np.nan, np.nan
    w_stat, p_val = stats.shapiro(values)
    return float(w_stat), float(p_val)


def is_normal(values) -> bool:
    return shapiro_wilk(values)[1] > 0.05


def process_normality_check(
    df: pd.DataFrame,
    selected_columns,
    grouping_column,
    verbal_indicators=False,
    numbering=None,
):
    show_verbal = 1 if verbal_indicators else 0
    numbering = numbering if numbering is not None else ColumnNumbering([], False)
    table = HTMLTableV2(table_caption=t("ttest.caption.shapiro"))
    table.add_title_row_apa(
        Row(
            [
                Cell(),
                Cell(grouping_column, center=True),
                Cell(t("ttest.col.shapiro_w"), center=True),
                Cell(t("common.p_value"), center=True),
            ]
            + [Cell(t("descriptive.normality.col_normal"), center=True)] * show_verbal
        )
    )

    non_normal_columns = []
    normal_columns = []

    non_normal_columns_classes = []
    normal_columns_classes = []

    supplement_rows = []
    for index, col in enumerate(selected_columns):
        all_normal = True
        for i, (group_name, group) in enumerate(df.groupby(grouping_column, sort=False)):
            w_stat, p_val = shapiro_wilk(group[col].dropna())
            normal = p_val > 0.05  # False when it is missing
            supplement_rows.append({"variable": col, "group": str(group_name), "w": w_stat, "p": p_val})
            table.add_single_row_apa(
                Row(
                    [
                        Cell(numbering.label(col), push_to_left=True) if i == 0 else Cell(),
                        Cell(str(group_name), center=True),
                        Cell(format_r_apa(w_stat, 3), center=True),
                        Cell(format_p_apa(p_val), center=True),
                    ]
                    + [Cell(t("verbal.yes") if normal else t("verbal.no"), center=True)] * show_verbal
                )
            )
            if not normal:
                all_normal = False

        if all_normal:
            normal_columns.append(col)
            normal_columns_classes.append(TestResult(variable=col, letter=[], statistic=[]))
        else:
            non_normal_columns.append(col)
            non_normal_columns_classes.append(TestResult(variable=col, letter=[], statistic=[]))

    verbal_indicators and table.add_text(
        describe_single_test_multiple_variables(
            test_name=t("ttest.test.shapiro"),
            test_check=t("ttest.check.normality"),
            yes_columns=normal_columns_classes,
            no_columns=non_normal_columns_classes,
            yes_property="ttest.prop.normal",
            no_property="ttest.prop.not_normal",
        )
    )
    table.table_note = numbering.append_to_note(table.table_note or "")
    table.add_numeric_supplement({"kind": "normality_check", "rows": supplement_rows})

    return normal_columns, non_normal_columns, table
