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


from typing import cast

import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats._morestats import LeveneResult

from src.common.translations import t
from src.side_area_panel.modules.common.column_numbering import ColumnNumbering
from src.side_area_panel.modules.common.result.html_result import Cell, HTMLTableV2, Row
from src.side_area_panel.modules.common.utility import format_p_apa, format_statistic_apa
from src.side_area_panel.modules.common.verbal.significance import assumption_met_verbal
from src.side_area_panel.modules.common.verbal.test import TestResult, describe_single_test_multiple_variables


def process_homogeneity_check(
    df: pd.DataFrame,
    selected_columns,
    grouping_column,
    verbal_indicators=False,
    numbering=None,
):
    show_verbal = 1 if verbal_indicators else 0
    numbering = numbering if numbering is not None else ColumnNumbering([], False)
    table = HTMLTableV2(table_caption=t("ttest.caption.levene"))
    table.add_title_row_apa(
        Row(
            [
                Cell(),
                Cell(t("ttest.col.levene_f"), center=True),
                Cell(t("common.p_value"), center=True),
            ]
            + [Cell(t("verbal.col_equal_var"), center=True)] * show_verbal
        )
    )

    non_homogeneous_columns = []
    homogeneous_columns = []
    non_homogeneous_columns_classes = []
    homogeneous_columns_classes = []

    supplement_rows = []
    for index, col in enumerate(selected_columns):
        levene_result = cast(
            LeveneResult,
            stats.levene(
                *[group[col].dropna() for name, group in df.groupby(grouping_column, sort=False)],
                center="median",
            ),
        )
        supplement_rows.append({"variable": col, "f": levene_result.statistic, "p": levene_result.pvalue})

        table.add_single_row_apa(
            Row(
                [
                    Cell(numbering.label(col), push_to_left=True),
                    Cell(format_statistic_apa(levene_result.statistic), center=True),
                    Cell(format_p_apa(levene_result.pvalue), center=True),
                ]
                + [Cell(assumption_met_verbal(levene_result.pvalue), center=True)] * show_verbal
            )
        )
        if np.isnan(levene_result.pvalue):
            homogeneous_columns.append(col)  # no variation in any group: nothing to report
        elif levene_result.pvalue <= 0.05:
            non_homogeneous_columns.append(col)
            non_homogeneous_columns_classes.append(
                TestResult(
                    variable=col,
                    letter="F",
                    statistic=levene_result.statistic,
                    p=levene_result.pvalue,
                )
            )
        else:
            homogeneous_columns.append(col)
            homogeneous_columns_classes.append(
                TestResult(
                    variable=col,
                    letter="F",
                    statistic=levene_result.statistic,
                    p=levene_result.pvalue,
                )
            )

    verbal_indicators and table.add_text(
        describe_single_test_multiple_variables(
            test_name=t("ttest.test.levene"),
            test_check=t("ttest.check.homogeneity"),
            yes_columns=homogeneous_columns_classes,
            no_columns=non_homogeneous_columns_classes,
            yes_property="ttest.prop.homogeneous",
            no_property="ttest.prop.inhomogeneous",
        )
    )
    table.table_note = numbering.append_to_note(table.table_note or "")
    table.add_numeric_supplement({"kind": "homogeneity_check", "rows": supplement_rows})

    return homogeneous_columns, non_homogeneous_columns, table
