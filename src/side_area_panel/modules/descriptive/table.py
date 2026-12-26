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


from typing import List

import numpy as np
import pandas as pd

from src.common.translations import t
from src.side_area_panel.modules.common.column_numbering import ColumnNumbering
from src.side_area_panel.modules.common.prose import ProseDetail, prose_detail_from
from src.side_area_panel.modules.common.result.html_result import Cell, HTMLTableV2, Row
from src.side_area_panel.modules.common.utility import format_p_apa, format_p_apa_prose, format_r_apa, format_value_apa

# Extended numeric columns, in display order: (header label, stat-dict key, decimals).
_EXTENDED_COLUMNS = [
    ("SE", "se", 2),
    ("common.median", "median", 2),
    ("Q1", "q1", 2),
    ("Q3", "q3", 2),
    ("common.skew", "skew", 2),
    ("common.kurtosis", "kurtosis", 2),
]


def _numbering(numbering):
    """Use the given numbering, or a disabled pass-through one when None."""
    return numbering if numbering is not None else ColumnNumbering([], False)


def get_numeric_summary_table(
    rows: List[dict],
    caption: str,
    extended: bool = False,
    groupby_column: str = None,
    numbering=None,
) -> HTMLTableV2:
    """Numeric summary. `rows` is a flat list of per-variable (or per-variable-per-group)
    stat dicts. With a groupby_column the variable name is shown once per block."""
    numbering = _numbering(numbering)
    table = HTMLTableV2(table_caption=caption)
    grouped = groupby_column is not None

    header = [Cell()]
    if grouped:
        header.append(Cell(groupby_column, center=True))
    header += [Cell("N", center=True), Cell(t("common.missing"), center=True)]
    header += [Cell(t("common.mean"), center=True), Cell("SD", center=True)]
    if extended:
        header += [
            Cell(t(label) if label.startswith("common.") else label, center=True) for label, _, _ in _EXTENDED_COLUMNS
        ]
    header += [Cell(t("common.min"), center=True), Cell(t("common.max"), center=True)]
    table.add_title_row_apa(Row(header))

    prev_variable = None
    for r in rows:
        label = numbering.label(r["variable"]) if r["variable"] != prev_variable else ""
        if label and r.get("face_cast"):
            label += "*"
        cells = [Cell(label, push_to_left=True)]
        prev_variable = r["variable"]
        if grouped:
            cells.append(Cell(str(r.get("group", "")), center=True))
        cells += [
            Cell(str(int(r["N"])), center=True),
            Cell(str(int(r["missing"])), center=True),
            Cell(format_value_apa(r["mean"], 2), center=True),
            Cell(format_value_apa(r["std"], 2), center=True),
        ]
        if extended:
            cells += [Cell(format_value_apa(r[key], dec), center=True) for _, key, dec in _EXTENDED_COLUMNS]
        cells += [
            Cell(format_value_apa(r["min"], 2), center=True),
            Cell(format_value_apa(r["max"], 2), center=True),
        ]
        table.add_single_row_apa(Row(cells))

    if any(r.get("face_cast") for r in rows):
        table.table_note = (t("descriptive.note.face_values") + " " + (table.table_note or "")).strip()
    table.table_note = numbering.append_to_note(table.table_note or "")
    return table


def _variable_label(variable, group):
    return f"{variable} ({group})" if group is not None else str(variable)


def get_normality_table(
    rows: List[dict],
    caption: str,
    test_name: str,
    statistic_letter: str,
    groupby_column: str = None,
    show_normal_column: bool = True,
    prose_detail=ProseDetail.NONE.value,
    numbering=None,
) -> HTMLTableV2:
    """Normality results: per variable (or per group) the test statistic, p, and (when
    `show_normal_column`) an in-table verbal normal? conclusion. The "Verbal report" dropdown
    (`prose_detail`) controls the plain-language summary that follows the table: *Full*
    describes every variable, *Significant only* / *Key findings* only the non-normal ones.
    `rows` have keys: variable, group, norm_stat, norm_p."""
    numbering = _numbering(numbering)
    table = HTMLTableV2(table_caption=caption)
    grouped = groupby_column is not None

    header = [Cell()]
    if grouped:
        header.append(Cell(groupby_column, center=True))
    header += [
        Cell(statistic_letter, center=True),
        Cell(t("common.p_value"), center=True),
    ]
    if show_normal_column:
        header.append(Cell(t("descriptive.normality.col_normal"), center=True))
    table.add_title_row_apa(Row(header))

    prev_variable = None
    for r in rows:
        is_normal = (r["norm_p"] is not None) and (not np.isnan(r["norm_p"])) and (r["norm_p"] > 0.05)
        normal_text = (
            t("descriptive.normality.yes")
            if is_normal
            else (t("descriptive.normality.no") if not _is_nan(r["norm_p"]) else "—")
        )
        label = numbering.label(r["variable"]) if r["variable"] != prev_variable else ""
        if label and r.get("face_cast"):
            label += "*"
        cells = [Cell(label, push_to_left=True)]
        prev_variable = r["variable"]
        if grouped:
            cells.append(Cell(str(r.get("group", "")), center=True))
        cells += [
            Cell(format_r_apa(r["norm_stat"], 3), center=True),
            Cell(format_p_apa(r["norm_p"]), center=True),
        ]
        if show_normal_column:
            cells.append(Cell(normal_text, center=True))
        table.add_single_row_apa(Row(cells))

    report = _normality_report(rows, test_name, statistic_letter, prose_detail)
    if report:
        table.add_text(report)
    # If any cell is blank (test could not run), explain why rather than leaving it unexplained.
    if any(_is_nan(r["norm_p"]) for r in rows):
        table.add_text(t("descriptive.normality.note_blank"))
    if any(r.get("face_cast") for r in rows):
        table.table_note = (t("descriptive.note.face_values") + " " + (table.table_note or "")).strip()
    table.table_note = numbering.append_to_note(table.table_note or "")
    return table


def _is_nan(value):
    return value is None or (isinstance(value, float) and np.isnan(value))


def _normality_report(rows, test_name, statistic_letter, prose_detail) -> str:
    """Plain-language normality summary. Returns "" when there is nothing to say at the chosen
    detail level. At *Significant only* / *Key findings* only the non-normal variables (the
    notable ones) are described; at *Full* every variable is."""
    detail = prose_detail_from(prose_detail)
    if detail == ProseDetail.NONE:
        return ""
    described = []
    for r in rows:
        if _is_nan(r["norm_p"]):
            continue
        is_normal = r["norm_p"] > 0.05
        # "Notable" here == departs from normality; only those show at the compact levels.
        if detail != ProseDetail.FULL and is_normal:
            continue
        described.append(r)
    if not described:
        return ""
    text = t("descriptive.normality.intro", test=test_name)
    for r in described:
        stats_str = f"{statistic_letter} = {format_r_apa(r['norm_stat'], 3)}, {format_p_apa_prose(r['norm_p'])}"
        key = "descriptive.normality.normal" if r["norm_p"] > 0.05 else "descriptive.normality.not_normal"
        text += t(key, var=_variable_label(r["variable"], r.get("group")), stats=stats_str)
    return text


def get_frequency_table(caption: str, value_counts: pd.Series) -> HTMLTableV2:
    """Frequency table for a categorical variable: each category's count and percentage
    of non-missing observations, plus a total row."""
    table = HTMLTableV2(table_caption=caption)
    total = int(value_counts.sum())

    table.add_title_row_apa(
        Row(
            [
                Cell(t("descriptive.freq.category"), push_to_left=True),
                Cell(t("descriptive.freq.count"), center=True),
                Cell(t("descriptive.freq.percent"), center=True),
            ]
        )
    )
    for category, count in value_counts.items():
        count = int(count)
        pct = (100.0 * count / total) if total else 0.0
        table.add_single_row_apa(
            Row(
                [
                    Cell(str(category), push_to_left=True),
                    Cell(str(count), center=True),
                    Cell(format_value_apa(pct, 1), center=True),
                ]
            )
        )
    table.add_single_row_apa(
        Row(
            [
                Cell(t("descriptive.freq.total"), push_to_left=True),
                Cell(str(total), center=True),
                Cell(format_value_apa(100.0 if total else 0.0, 1), center=True),
            ]
        )
    )
    return table


def get_grouped_frequency_table(caption: str, groupby_column: str, col: str, group_counts, verbal=False) -> HTMLTableV2:
    """Frequency table split by a grouping column. `group_counts` is a list of
    (group_value, value_counts Series). Each block lists that group's category counts and
    within-group percentages; the group label is shown once per block. A verbal summary
    of each group's modal category follows."""
    table = HTMLTableV2(table_caption=caption)
    table.add_title_row_apa(
        Row(
            [
                Cell(groupby_column, push_to_left=True),
                Cell(t("descriptive.freq.category"), push_to_left=True),
                Cell(t("descriptive.freq.count"), center=True),
                Cell(t("descriptive.freq.percent"), center=True),
            ]
        )
    )
    for group_value, value_counts in group_counts:
        group_total = int(value_counts.sum())
        first = True
        for category, count in value_counts.items():
            count = int(count)
            pct = (100.0 * count / group_total) if group_total else 0.0
            table.add_single_row_apa(
                Row(
                    [
                        Cell(str(group_value) if first else "", push_to_left=True),
                        Cell(str(category), push_to_left=True),
                        Cell(str(count), center=True),
                        Cell(format_value_apa(pct, 1), center=True),
                    ]
                )
            )
            first = False

    if verbal:
        table.add_text(_grouped_frequency_report(col, group_counts))
    return table


def _grouped_frequency_report(col, group_counts) -> str:
    """One sentence per group naming its most common category."""
    text = ""
    for group_value, value_counts in group_counts:
        if value_counts.empty:
            continue
        group_total = int(value_counts.sum())
        top_category = value_counts.idxmax()
        top_count = int(value_counts.max())
        pct = (100.0 * top_count / group_total) if group_total else 0.0
        text += t(
            "descriptive.freq.group_line",
            group=group_value,
            col=col,
            category=top_category,
            pct=format_value_apa(pct, 1),
            n=group_total,
        )
    return text
