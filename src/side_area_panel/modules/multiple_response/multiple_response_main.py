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

import numpy as np
import pandas as pd

from src.common.decorators import log_function
from src.common.qcolor import Colors
from src.common.translations import t
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.prose import prose_enabled
from src.side_area_panel.modules.common.result.html_result import Cell, HTMLTableV2, Row
from src.side_area_panel.modules.common.result.plot_result import Bar, BarPlotConfig, PlotV2
from src.side_area_panel.modules.multiple_response.multiple_response_result import MultipleResponseResult


def _fail(result: MultipleResponseResult, message: str) -> MultipleResponseResult:
    logging.warning("Multiple Response: %s", message)
    result.set_error(message)
    return result


def _pct(numerator, denominator):
    return f"{(100.0 * numerator / denominator):.1f}%" if denominator else "—"


@log_function
def recalculate_multiple_response_study(elements, result: MultipleResponseResult, update) -> MultipleResponseResult:
    cfg = result.config
    result.result_elements = []

    columns = list(cfg.column_selector[0]) if cfg.column_selector and cfg.column_selector[0] else []
    if not columns:
        result.set_placeholder(t("multiple_response.hint"))
        return result

    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    columns = [c for c in columns if c in data.column_names()]
    if not columns:
        return _fail(result, t("common.error.columns_unavailable"))

    df = data.get_dataframe(columns=columns)
    # Treat any non-zero, non-missing value as "selected".
    values = {c: pd.to_numeric(df[c], errors="coerce").fillna(0) for c in columns}
    selected = pd.DataFrame({c: (values[c] != 0).astype(int) for c in columns})
    not_indicators = [str(c) for c in columns if not values[c].isin([0, 1]).all()]
    if not_indicators:
        result.set_note(t("multiple_response.note.not_indicators", columns=", ".join(not_indicators)))

    counts = {c: int(selected[c].sum()) for c in columns}
    total_selections = int(sum(counts.values()))
    n_cases = int((selected.sum(axis=1) > 0).sum())  # respondents with >=1 selection

    if total_selections == 0:
        return _fail(result, t("multiple_response.error.none_selected"))

    update(50)

    # ----- Table -----
    table = HTMLTableV2(table_caption=t("multiple_response.caption"))
    table.add_title_row_apa(
        Row(
            [
                Cell(t("multiple_response.col.option")),
                Cell(t("multiple_response.col.selected"), center=True),
                Cell(t("multiple_response.col.pct_responses"), center=True),
                Cell(t("multiple_response.col.pct_cases"), center=True),
            ]
        )
    )
    for c in columns:
        table.add_single_row_apa(
            Row(
                [
                    Cell(str(c), push_to_left=True),
                    Cell(str(counts[c]), center=True),
                    Cell(_pct(counts[c], total_selections), center=True),
                    Cell(_pct(counts[c], n_cases), center=True),
                ]
            )
        )
    table.add_single_row_apa(
        Row(
            [
                Cell(t("multiple_response.row.total"), push_to_left=True),
                Cell(str(total_selections), center=True),
                Cell("100.0%", center=True),
                Cell(_pct(total_selections, n_cases), center=True),
            ]
        )
    )
    if prose_enabled(cfg.interpretation):
        text = t("multiple_response.report", n=n_cases, total=total_selections)
        if total_selections > n_cases:
            text += t("multiple_response.report.over_100")
        table.add_text(text)
    table.add_numeric_supplement(
        {
            "kind": "multiple_response",
            "options": {
                str(c): {
                    "count": counts[c],
                    "pct_responses": 100.0 * counts[c] / total_selections,
                    "pct_cases": 100.0 * counts[c] / n_cases,
                }
                for c in columns
            },
            "total_selections": total_selections,
            "n_cases": n_cases,
        }
    )
    result.update_and_add_element(table, "multiple response table")

    # ----- Bar chart (counts per option) -----
    if cfg.show_chart:
        colors = Colors()
        categories = [str(c) for c in columns]
        plot = PlotV2(
            items=[
                Bar(
                    x=np.arange(len(categories)),
                    y=[counts[c] for c in columns],
                    width=0.8,
                    label=t("multiple_response.col.selected"),
                    config=BarPlotConfig(color=colors.get_color_list()),
                    percents=[100.0 * counts[c] / n_cases for c in columns],
                )
            ],
            title=t("multiple_response.plot.title"),
            plot_title=t("multiple_response.plot.title"),
            x_axis_title="",
            y_axis_title=t("multiple_response.plot.count"),
            x_axis_items=categories,
        )
        result.update_and_add_element(plot, "multiple response chart")

    update(100)
    result.title_context = ", ".join(str(c)[:16] for c in columns[:3])
    return result
