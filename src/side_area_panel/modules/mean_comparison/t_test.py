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

from src.common.decorators import log_function
from src.common.translations import t
from src.data.data import Data, OrdinalCastError
from src.side_area_panel.modules.common.column_numbering import ColumnNumbering
from src.side_area_panel.modules.common.homogeneity import process_homogeneity_check
from src.side_area_panel.modules.common.normality import process_normality_check
from src.side_area_panel.modules.common.prose import ProseDetail, prose_enabled
from src.side_area_panel.modules.common.result.html_result import Cell, HTMLTableV2, Row
from src.side_area_panel.modules.common.utility import (
    decimals_for_spread,
    format_p_apa,
    format_r_apa,
    format_statistic_apa,
    format_value_apa,
    ordinal_cast_error_message,
    ordinal_numeric_cast_warning,
    smart_comma_join,
)
from src.side_area_panel.modules.common.verbal.effect_size import cohen_d_magnitude, correlation_magnitude
from src.side_area_panel.modules.common.verbal.significance import significance_verbal
from src.side_area_panel.modules.common.verbal.test import TestResult, describe_grouped_test
from src.side_area_panel.modules.mean_comparison.constant import AssumptionChecksInGrouping, MeanComparisonMethod
from src.side_area_panel.modules.mean_comparison.group_plots import add_group_distribution_plots
from src.side_area_panel.modules.mean_comparison.mean_comparison_result import MeanComparisonResult
from src.side_area_panel.modules.mean_comparison.preprocessing import (
    median_iqr_display,
    ordered_groups,
    prepare_df_for_mean_comparison,
    split_value_columns,
)


@log_function
def recalculate_mean_comparison_t_test(
    data: Data,
    result: MeanComparisonResult,
    update,
) -> MeanComparisonResult:
    cfg = result.config
    selected_columns = cfg.column_selector[0]

    grouping_column = cfg.column_selector[1][0]
    df = prepare_df_for_mean_comparison(data=data, cfg=cfg)

    try:
        numeric_columns, non_numeric_columns, cast_ordinals = split_value_columns(data, cfg, df)
    except OrdinalCastError as error:
        result.set_error(ordinal_cast_error_message(error.column_name))
        return result
    if cast_ordinals:
        result.set_warning(ordinal_numeric_cast_warning(cast_ordinals))

    numbering = ColumnNumbering(list(selected_columns), enabled=bool(getattr(cfg, "number_columns", False)))

    normal_columns, non_normal_columns = [], []

    if cfg.method in [MeanComparisonMethod.HOMOGENEOUS.value, MeanComparisonMethod.INHOMOGENEOUS.value]:
        normal_columns, non_normal_columns = selected_columns, []
        if cfg.assumption_checks == AssumptionChecksInGrouping.ALWAYS.value:
            _, _, normality_table = process_normality_check(
                df=df,
                selected_columns=numeric_columns,
                grouping_column=grouping_column,
                verbal_indicators=cfg.verbal_indicators,
                numbering=numbering,
            )
            if len(numeric_columns) > 0:
                result.update_and_add_element(
                    normality_table,
                    "t_test normality_table",
                )

    elif cfg.method == MeanComparisonMethod.NON_PARAMETRIC.value:
        normal_columns, non_normal_columns = [], selected_columns
        if cfg.assumption_checks == AssumptionChecksInGrouping.ALWAYS.value:
            _, _, normality_table = process_normality_check(
                df=df,
                selected_columns=numeric_columns,
                grouping_column=grouping_column,
                verbal_indicators=cfg.verbal_indicators,
                numbering=numbering,
            )
            if len(numeric_columns) > 0:
                result.update_and_add_element(
                    normality_table,
                    "t_test normality_table",
                )
    elif cfg.method == MeanComparisonMethod.AUTO.value:
        normal_columns, non_normal_columns, normality_table = process_normality_check(
            df=df,
            selected_columns=numeric_columns,
            grouping_column=grouping_column,
            verbal_indicators=cfg.verbal_indicators,
            numbering=numbering,
        )
        if (len(numeric_columns) > 0) and not (cfg.assumption_checks == AssumptionChecksInGrouping.NEVER.value):
            result.update_and_add_element(
                normality_table,
                "t_test normality_table",
            )

    homogeneous_columns, non_homogeneous_columns = [], []
    if cfg.method == MeanComparisonMethod.HOMOGENEOUS.value:
        homogeneous_columns, non_homogeneous_columns = normal_columns, []
        if cfg.assumption_checks == AssumptionChecksInGrouping.ALWAYS.value:
            _, _, homogeneity_table = process_homogeneity_check(
                df=df,
                selected_columns=numeric_columns,
                grouping_column=grouping_column,
                verbal_indicators=cfg.verbal_indicators,
                numbering=numbering,
            )
            if len(normal_columns) > 0:
                result.update_and_add_element(
                    homogeneity_table,
                    "t_test homogeneity_table",
                )
    elif cfg.method == MeanComparisonMethod.INHOMOGENEOUS.value:
        homogeneous_columns, non_homogeneous_columns = [], normal_columns
        if cfg.assumption_checks == AssumptionChecksInGrouping.ALWAYS.value:
            _, _, homogeneity_table = process_homogeneity_check(
                df=df,
                selected_columns=numeric_columns,
                grouping_column=grouping_column,
                verbal_indicators=cfg.verbal_indicators,
                numbering=numbering,
            )
            if len(normal_columns) > 0:
                result.update_and_add_element(
                    homogeneity_table,
                    "t_test homogeneity_table",
                )
    elif cfg.method == MeanComparisonMethod.AUTO.value:
        homogeneous_columns, non_homogeneous_columns, homogeneity_table = process_homogeneity_check(
            df=df,
            selected_columns=(
                normal_columns
                if (cfg.assumption_checks != AssumptionChecksInGrouping.ALWAYS.value)
                else numeric_columns
            ),
            grouping_column=grouping_column,
            verbal_indicators=cfg.verbal_indicators,
            numbering=numbering,
        )
        if (len(normal_columns) > 0) and not (cfg.assumption_checks == AssumptionChecksInGrouping.NEVER.value):
            result.update_and_add_element(
                homogeneity_table,
                "t_test homogeneity_table",
            )
        # The table may cover every numeric column; those that are not normal have their own test.
        homogeneous_columns = [col for col in homogeneous_columns if col in normal_columns]
        non_homogeneous_columns = [col for col in non_homogeneous_columns if col in normal_columns]
    if len(non_numeric_columns + non_normal_columns) > 0:
        result.update_and_add_element(
            process_non_normal_t_test(
                df=prepare_df_for_mean_comparison(
                    data=data,
                    cfg=cfg,
                    map_ordinal=True,
                ),
                data=data,
                non_numeric_columns=non_numeric_columns,
                non_normal_columns=non_normal_columns,
                grouping_column=grouping_column,
                effect_size=cfg.effect_size,
                verbal_indicators=cfg.verbal_indicators,
                numbering=numbering,
                prose_detail=cfg.interpretation,
            ),
            "t_test non_normal_table",
        )

    if len(non_homogeneous_columns) > 0:
        result.update_and_add_element(
            process_non_homogeneous_t_test(
                data=data,
                df=df,
                columns=non_homogeneous_columns,
                grouping_column=grouping_column,
                effect_size=cfg.effect_size,
                verbal_indicators=cfg.verbal_indicators,
                confidence_intervals=cfg.confidence_intervals,
                numbering=numbering,
                prose_detail=cfg.interpretation,
            ),
            "t_test non_homogeneous_table",
        )

    if len(homogeneous_columns) > 0:
        result.update_and_add_element(
            process_homogeneous_t_test(
                data=data,
                df=df,
                columns=homogeneous_columns,
                grouping_column=grouping_column,
                effect_size=cfg.effect_size,
                verbal_indicators=cfg.verbal_indicators,
                confidence_intervals=cfg.confidence_intervals,
                numbering=numbering,
                prose_detail=cfg.interpretation,
            ),
            "t_test homogeneous_table",
        )
    if not cfg.plots:
        return result
    plot_columns = selected_columns
    if cfg.plot_significant_only:
        plot_columns = _significant_t_test_columns(
            df=df,
            rank_df=prepare_df_for_mean_comparison(
                data=data,
                cfg=cfg,
                map_ordinal=True,
            ),
            data=data,
            grouping_column=grouping_column,
            non_normal_columns=non_numeric_columns + non_normal_columns,
            non_homogeneous_columns=non_homogeneous_columns,
            homogeneous_columns=homogeneous_columns,
        )

    add_group_distribution_plots(
        result,
        df,
        plot_columns,
        numeric_columns,
        grouping_column,
        update,
        "t_test",
        bin_width=cfg.bin_width,
        bin_reference=cfg.bin_reference,
        data=data,
        with_means=cfg.plot_means,
    )
    return result


def _significant_t_test_columns(
    df,
    rank_df,
    data,
    grouping_column,
    non_normal_columns,
    non_homogeneous_columns,
    homogeneous_columns,
):
    significant = []
    ordered = ordered_groups(data, grouping_column, rank_df)[:2]
    for col in non_normal_columns:
        group1 = rank_df.loc[rank_df[grouping_column] == ordered[0], col].dropna()
        group2 = rank_df.loc[rank_df[grouping_column] == ordered[1], col].dropna()
        if stats.mannwhitneyu(group1, group2).pvalue < 0.05:
            significant.append(col)

    groups = list(df[grouping_column].drop_duplicates())[:2]
    for col in non_homogeneous_columns:
        group1 = df.loc[df[grouping_column] == groups[0], col].dropna()
        group2 = df.loc[df[grouping_column] == groups[1], col].dropna()
        if stats.ttest_ind(group1, group2, equal_var=False).pvalue < 0.05:
            significant.append(col)

    for col in homogeneous_columns:
        group1 = df.loc[df[grouping_column] == groups[0], col].dropna()
        group2 = df.loc[df[grouping_column] == groups[1], col].dropna()
        if stats.ttest_ind(group1, group2).pvalue < 0.05:
            significant.append(col)
    return significant


def _cohen_d_ci(cohen_d: float, n1: int, n2: int) -> str:
    """Approximate 95% CI for Cohen's d via its large-sample standard error:
    SE = sqrt((n1+n2)/(n1*n2) + d^2 / (2*(n1+n2)))."""
    total = n1 + n2
    if n1 < 1 or n2 < 1 or total == 0:
        return "—"
    se = ((total) / (n1 * n2) + cohen_d**2 / (2 * total)) ** 0.5
    lo, hi = cohen_d - 1.96 * se, cohen_d + 1.96 * se
    return f"[{format_statistic_apa(lo)}, {format_statistic_apa(hi)}]"


def process_non_normal_t_test(
    df: pd.DataFrame,
    data: Data,
    non_numeric_columns,
    non_normal_columns,
    grouping_column,
    effect_size,
    verbal_indicators=False,
    numbering=None,
    prose_detail=ProseDetail.NONE.value,
) -> HTMLTableV2:
    # The verbal magnitude column only makes sense alongside the numeric effect size; the
    # significance verbal follows the p-value whenever verbal indicators are on.
    show_verbal = 1 if (effect_size and verbal_indicators) else 0
    show_sig = 1 if verbal_indicators else 0
    numbering = numbering if numbering is not None else ColumnNumbering([], False)
    table = HTMLTableV2(table_caption=t("ttest.caption.mann_whitney"))
    # The grouping column carries face-value labels (never order codes), so a group's name is just
    # its value; the two groups are taken in display order.
    group1_value, group2_value = ordered_groups(data, grouping_column, df)[:2]
    group1_mask = df[grouping_column] == group1_value
    group2_mask = df[grouping_column] == group2_value
    group1_name = group1_value
    group2_name = group2_value

    table.add_single_row_apa(
        Row(
            [Cell()]
            + [Cell(), Cell()]
            + [Cell()] * show_sig
            + [Cell(group1_name, center=True, col_span=2, border_bottom=True)]
            + [Cell(group2_name, center=True, col_span=2, border_bottom=True)]
            + [Cell()] * effect_size
            + [Cell()] * show_verbal
        )
    )

    table.add_title_row_apa(
        Row(
            [
                Cell(),
                Cell(t("ttest.col.mann_whitney_u"), center=True),
                Cell(t("common.p_value"), center=True),
            ]
            + [Cell(t("verbal.col_significant"), center=True)] * show_sig
            + [
                Cell(t("common.median"), center=True),
                Cell("IQR", center=True),
            ]
            + [
                Cell(t("common.median"), center=True),
                Cell("IQR", center=True),
            ]
            + [
                Cell("r<sub>rb</sub>", center=True),
            ]
            * effect_size
            + [Cell(t("effect.col.magnitude"), center=True)] * show_verbal
        )
    )

    columns = non_numeric_columns + non_normal_columns

    accepted_columns = []
    rejected_columns = []
    supplement_rows = []

    for col in columns:
        # An empty group (a column with no data in one group) leaves the test undefined; like the
        # Kruskal-Wallis path in anova.py, let the test raise so the study reports the error rather
        # than silently dropping the column.
        group1 = df.loc[group1_mask, col].dropna()
        group2 = df.loc[group2_mask, col].dropna()

        u1_stat, p_val = stats.mannwhitneyu(group1, group2)
        u2_stat = len(group1) * len(group2) - u1_stat
        u_stat = min(u1_stat, u2_stat)
        median_iqr = [median_iqr_display(data, col, group) for group in (group1, group2)]
        # Directional rank-biserial correlation (keeps the sign of the effect): a positive value
        # means group 1 tends to rank higher, matching the sign convention of Cohen's d in the
        # parametric tests. (= 2*U1/(n1*n2) - 1, with U1 scipy's statistic for group 1.)
        rank_biserial_correlation = 2 * u1_stat / (len(group1) * len(group2)) - 1
        supplement_rows.append(
            {
                "variable": col,
                "u": float(u_stat),
                "p": float(p_val),
                "rank_biserial": float(rank_biserial_correlation),
                "median1": float(group1.median()),
                "iqr1": float(group1.quantile(0.75) - group1.quantile(0.25)),
                "median2": float(group2.median()),
                "iqr2": float(group2.quantile(0.75) - group2.quantile(0.25)),
            }
        )

        if effect_size:
            test_result = TestResult(
                variable=col,
                letter=["U", "r<sub>rb</sub>"],
                statistic=[u_stat, format_r_apa(rank_biserial_correlation)],
                p=p_val,
                effect=rank_biserial_correlation,
                effect_word=correlation_magnitude(rank_biserial_correlation),
            )
        else:
            test_result = TestResult(variable=col, letter="U", statistic=u_stat, p=p_val)

        if np.isnan(p_val):
            pass  # no variation: undefined, neither significant nor not (the study says so)
        elif p_val > 0.05:
            accepted_columns.append(test_result)
        else:
            rejected_columns.append(test_result)
        table.add_single_row_apa(
            Row(
                [
                    Cell(numbering.label(col), push_to_left=True),
                    Cell(format_statistic_apa(u_stat), center=True),
                    Cell(format_p_apa(p_val), center=True),
                ]
                + [Cell(significance_verbal(p_val), center=True)] * show_sig
                + [
                    Cell(median_iqr[0][0], center=True),
                    Cell(median_iqr[0][1], center=True),
                ]
                + [
                    Cell(median_iqr[1][0], center=True),
                    Cell(median_iqr[1][1], center=True),
                ]
                + [
                    Cell(format_r_apa(rank_biserial_correlation), center=True),
                ]
                * effect_size
                + [Cell(correlation_magnitude(rank_biserial_correlation), center=True)] * show_verbal
            )
        )

    # Prose report is optional and its detail level is set by the "Verbal report" dropdown;
    # the numeric results stay in the table above regardless.
    prose = describe_grouped_test(
        prose_detail,
        rejected_columns,
        accepted_columns,
        noun="comparisons",
        notable_one_key="meancomp.compact.most_notable_one",
        notable_key="meancomp.compact.most_notable",
    )
    if prose:
        table.add_text(prose)
    table.table_note = numbering.append_to_note(table.table_note or "")
    table.add_numeric_supplement({"kind": "mann_whitney", "rows": supplement_rows})
    return table


def process_homogeneous_t_test(
    data: Data,
    df: pd.DataFrame,
    columns,
    grouping_column,
    effect_size,
    verbal_indicators=False,
    confidence_intervals=False,
    numbering=None,
    prose_detail=ProseDetail.NONE.value,
) -> HTMLTableV2:
    show_verbal = 1 if (effect_size and verbal_indicators) else 0
    show_sig = 1 if verbal_indicators else 0
    show_ci = 1 if (effect_size and confidence_intervals) else 0
    numbering = numbering if numbering is not None else ColumnNumbering([], False)
    table = HTMLTableV2(table_caption=t("ttest.caption.ttest_independent"))

    # Fixed display order (same as the Mann-Whitney path), so "group 1" -- and hence the sign of
    # Cohen's d -- does not depend on the order rows happen to appear in the data.
    group1_name, group2_name = ordered_groups(data, grouping_column, df)[:2]

    table.add_single_row_apa(
        Row(
            [Cell()]
            + [Cell(), Cell(), Cell()]
            + [Cell()] * show_sig
            + [Cell(group1_name, center=True, col_span=2, border_bottom=True)]
            + [Cell(group2_name, center=True, col_span=2, border_bottom=True)]
            + [Cell()] * effect_size
            + [Cell()] * show_ci
            + [Cell()] * show_verbal
        )
    )

    table.add_title_row_apa(
        Row(
            [
                Cell(),
                Cell(t("ttest.col.t_statistic"), center=True),
                Cell(t("common.p_value"), center=True),
            ]
            + [Cell(t("verbal.col_significant"), center=True)] * show_sig
            + [Cell("df", center=True)]
            + [
                Cell(t("common.mean"), center=True),
                Cell("SD", center=True),
                Cell(t("common.mean"), center=True),
                Cell("SD", center=True),
            ]
            + [Cell("Cohen's d", center=True)] * effect_size
            + [Cell(t("common.ci_95"), center=True)] * show_ci
            + [Cell(t("effect.col.magnitude"), center=True)] * show_verbal
        )
    )

    accepted_columns = []
    rejected_columns = []
    ci_items = []
    supplement_rows = []

    for col in columns:
        group1 = df[df[grouping_column] == group1_name][col].dropna()
        group2 = df[df[grouping_column] == group2_name][col].dropna()
        if group1.empty or group2.empty:
            continue
        t_test_result = stats.ttest_ind(group1, group2)
        t_stat, p_val, deg_free = t_test_result.statistic, t_test_result.pvalue, t_test_result.df
        mean, std = [group.mean() for group in [group1, group2]], [group.std() for group in [group1, group2]]
        cohen_s = (
            (std[0] ** 2 * (len(group1) - 1) + std[1] ** 2 * (len(group2) - 1)) / (len(group1) + len(group2) - 2)
        ) ** 0.5
        cohen_d = (mean[0] - mean[1]) / cohen_s
        ci_str = _cohen_d_ci(cohen_d, len(group1), len(group2))
        if show_ci:
            ci_items.append(f"{col} {ci_str}")
        _d_se = (
            (len(group1) + len(group2)) / (len(group1) * len(group2)) + cohen_d**2 / (2 * (len(group1) + len(group2)))
        ) ** 0.5
        supplement_rows.append(
            {
                "variable": col,
                "t": float(t_stat),
                "p": float(p_val),
                "df": float(deg_free),
                "mean1": float(mean[0]),
                "sd1": float(std[0]),
                "mean2": float(mean[1]),
                "sd2": float(std[1]),
                "cohen_d": float(cohen_d),
                "ci_low": float(cohen_d - 1.96 * _d_se),
                "ci_high": float(cohen_d + 1.96 * _d_se),
            }
        )
        if effect_size:
            test_result = TestResult(
                variable=col,
                letter=["t", "Cohen's d"],
                statistic=[t_stat, cohen_d],
                p=p_val,
                df=f"{deg_free:.1f}",
                effect=cohen_d,
                effect_word=cohen_d_magnitude(cohen_d),
            )
        else:
            test_result = TestResult(variable=col, letter="t", statistic=t_stat, p=p_val, df=f"{deg_free:.0f}")

        if np.isnan(p_val):
            pass  # no variation: undefined, neither significant nor not (the study says so)
        elif p_val > 0.05:
            accepted_columns.append(test_result)
        else:
            rejected_columns.append(test_result)
        decimals = decimals_for_spread(*std)
        table.add_single_row_apa(
            Row(
                [
                    Cell(numbering.label(col), push_to_left=True),
                    Cell(format_statistic_apa(t_stat), center=True),
                    Cell(format_p_apa(p_val), center=True),
                ]
                + [Cell(significance_verbal(p_val), center=True)] * show_sig
                + [
                    Cell(f"{deg_free:.0f}", center=True),
                ]
                + [
                    Cell(format_value_apa(mean[0], decimals), center=True),
                    Cell(format_value_apa(std[0], decimals), center=True),
                    Cell(format_value_apa(mean[1], decimals), center=True),
                    Cell(format_value_apa(std[1], decimals), center=True),
                ]
                + [
                    Cell(format_statistic_apa(cohen_d), center=True),
                ]
                * effect_size
                + [Cell(ci_str, center=True)] * show_ci
                + [Cell(cohen_d_magnitude(cohen_d), center=True)] * show_verbal
            )
        )

    # Prose report is optional and its detail level is set by the "Verbal report" dropdown;
    # the numeric results stay in the table above regardless.
    prose = describe_grouped_test(
        prose_detail,
        rejected_columns,
        accepted_columns,
        noun="comparisons",
        notable_one_key="meancomp.compact.most_notable_one",
        notable_key="meancomp.compact.most_notable",
    )
    if prose:
        table.add_text(prose)
    if ci_items and prose_enabled(prose_detail):
        table.add_text(t("ttest.ci_sentence", items=smart_comma_join(ci_items)))
    table.table_note = numbering.append_to_note(table.table_note or "")
    table.add_numeric_supplement({"kind": "ttest_homogeneous", "rows": supplement_rows})
    return table


def process_non_homogeneous_t_test(
    data: Data,
    df: pd.DataFrame,
    columns,
    grouping_column,
    effect_size,
    verbal_indicators=False,
    confidence_intervals=False,
    numbering=None,
    prose_detail=ProseDetail.NONE.value,
) -> HTMLTableV2:
    # inhomogeneous => Welch's t-test
    show_verbal = 1 if (effect_size and verbal_indicators) else 0
    show_sig = 1 if verbal_indicators else 0
    show_ci = 1 if (effect_size and confidence_intervals) else 0
    numbering = numbering if numbering is not None else ColumnNumbering([], False)
    table = HTMLTableV2(table_caption=t("ttest.caption.welch_ttest"))

    # Fixed display order (same as the Mann-Whitney path), so "group 1" -- and hence the sign of
    # Cohen's d -- does not depend on the order rows happen to appear in the data.
    group1_name, group2_name = ordered_groups(data, grouping_column, df)[:2]

    table.add_single_row_apa(
        Row(
            [Cell()]
            + [Cell(), Cell(), Cell()]
            + [Cell()] * show_sig
            + [Cell(group1_name, center=True, col_span=2, border_bottom=True)]
            + [Cell(group2_name, center=True, col_span=2, border_bottom=True)]
            + [Cell()] * effect_size
            + [Cell()] * show_ci
            + [Cell()] * show_verbal
        )
    )

    table.add_title_row_apa(
        Row(
            [
                Cell(),
                Cell(t("ttest.col.t_statistic"), center=True),
                Cell(t("common.p_value"), center=True),
            ]
            + [Cell(t("verbal.col_significant"), center=True)] * show_sig
            + [Cell("df", center=True)]
            + [
                Cell(t("common.mean"), center=True),
                Cell("SD", center=True),
                Cell(t("common.mean"), center=True),
                Cell("SD", center=True),
            ]
            + [Cell("Cohen's d", center=True)] * effect_size
            + [Cell(t("common.ci_95"), center=True)] * show_ci
            + [Cell(t("effect.col.magnitude"), center=True)] * show_verbal
        )
    )

    accepted_columns = []
    rejected_columns = []
    ci_items = []
    supplement_rows = []

    for col in columns:
        group1 = df[df[grouping_column] == group1_name][col].dropna()
        group2 = df[df[grouping_column] == group2_name][col].dropna()
        if group1.empty or group2.empty:
            continue
        t_test_result = stats.ttest_ind(group1, group2, equal_var=False)
        t_stat, p_val, deg_free = t_test_result.statistic, t_test_result.pvalue, t_test_result.df
        mean, std = [group.mean() for group in [group1, group2]], [group.std() for group in [group1, group2]]
        # Welch (unequal variances): standardize by the root-mean of the two
        # group variances rather than the pooled SD, which assumes equal variance.
        cohen_s = ((std[0] ** 2 + std[1] ** 2) / 2) ** 0.5
        cohen_d = (mean[0] - mean[1]) / cohen_s
        ci_str = _cohen_d_ci(cohen_d, len(group1), len(group2))
        if show_ci:
            ci_items.append(f"{col} {ci_str}")
        _d_se = (
            (len(group1) + len(group2)) / (len(group1) * len(group2)) + cohen_d**2 / (2 * (len(group1) + len(group2)))
        ) ** 0.5
        supplement_rows.append(
            {
                "variable": col,
                "t": float(t_stat),
                "p": float(p_val),
                "df": float(deg_free),
                "mean1": float(mean[0]),
                "sd1": float(std[0]),
                "mean2": float(mean[1]),
                "sd2": float(std[1]),
                "cohen_d": float(cohen_d),
                "ci_low": float(cohen_d - 1.96 * _d_se),
                "ci_high": float(cohen_d + 1.96 * _d_se),
            }
        )

        if effect_size:
            test_result = TestResult(
                variable=col,
                letter=["t", "Cohen's d"],
                statistic=[t_stat, cohen_d],
                p=p_val,
                df=f"{deg_free:.1f}",
                effect=cohen_d,
                effect_word=cohen_d_magnitude(cohen_d),
            )
        else:
            test_result = TestResult(variable=col, letter="t", statistic=t_stat, p=p_val, df=f"{deg_free:.0f}")

        if np.isnan(p_val):
            pass  # no variation: undefined, neither significant nor not (the study says so)
        elif p_val > 0.05:
            accepted_columns.append(test_result)
        else:
            rejected_columns.append(test_result)

        decimals = decimals_for_spread(*std)
        table.add_single_row_apa(
            Row(
                [
                    Cell(numbering.label(col), push_to_left=True),
                    Cell(format_statistic_apa(t_stat), center=True),
                    Cell(format_p_apa(p_val), center=True),
                ]
                + [Cell(significance_verbal(p_val), center=True)] * show_sig
                + [
                    Cell(f"{deg_free:.0f}", center=True),
                ]
                + [
                    Cell(format_value_apa(mean[0], decimals), center=True),
                    Cell(format_value_apa(std[0], decimals), center=True),
                    Cell(format_value_apa(mean[1], decimals), center=True),
                    Cell(format_value_apa(std[1], decimals), center=True),
                ]
                + [Cell(format_statistic_apa(cohen_d), center=True)] * effect_size
                + [Cell(ci_str, center=True)] * show_ci
                + [Cell(cohen_d_magnitude(cohen_d), center=True)] * show_verbal
            )
        )

    # Prose report is optional and its detail level is set by the "Verbal report" dropdown;
    # the numeric results stay in the table above regardless.
    prose = describe_grouped_test(
        prose_detail,
        rejected_columns,
        accepted_columns,
        noun="comparisons",
        notable_one_key="meancomp.compact.most_notable_one",
        notable_key="meancomp.compact.most_notable",
    )
    if prose:
        table.add_text(prose)
    if ci_items and prose_enabled(prose_detail):
        table.add_text(t("ttest.ci_sentence", items=smart_comma_join(ci_items)))
    table.table_note = numbering.append_to_note(table.table_note or "")
    table.add_numeric_supplement({"kind": "ttest_welch", "rows": supplement_rows})
    return table
