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
import pingouin as pg
from scikit_posthocs import posthoc_dunn, posthoc_tamhane, posthoc_tukey_hsd
from scipy import stats

from src.common.constant import MDASH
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
    format_p_apa_prose,
    format_r_apa,
    format_statistic_apa,
    format_value_apa,
    ordinal_cast_error_message,
    ordinal_numeric_cast_warning,
    smart_comma_join,
)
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
def recalculate_mean_comparison_anova(
    data: Data,
    result: MeanComparisonResult,
    update,
) -> MeanComparisonResult:
    cfg = result.config
    selected_columns = cfg.column_selector[0]
    grouping_column = cfg.column_selector[1][0]
    # Apply filters and grouping-missing policy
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
                result.update_and_add_element(normality_table, "anova normality_table")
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
                result.update_and_add_element(normality_table, "anova normality_table")
    elif cfg.method == MeanComparisonMethod.AUTO.value:
        normal_columns, non_normal_columns, normality_table = process_normality_check(
            df=df,
            selected_columns=numeric_columns,
            grouping_column=grouping_column,
            verbal_indicators=cfg.verbal_indicators,
            numbering=numbering,
        )
        if (len(numeric_columns) > 0) and (cfg.assumption_checks != AssumptionChecksInGrouping.NEVER.value):
            result.update_and_add_element(normality_table, "anova normality_table")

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
                result.update_and_add_element(homogeneity_table, "anova homogeneity_table")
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
                result.update_and_add_element(homogeneity_table, "anova homogeneity_table")
    elif cfg.method == MeanComparisonMethod.AUTO.value:
        homogeneous_columns, non_homogeneous_columns, homogeneity_table = process_homogeneity_check(
            df=df,
            selected_columns=(
                normal_columns if cfg.assumption_checks != AssumptionChecksInGrouping.NEVER.value else numeric_columns
            ),
            grouping_column=grouping_column,
            verbal_indicators=cfg.verbal_indicators,
            numbering=numbering,
        )
        if (len(normal_columns) > 0) and (cfg.assumption_checks != AssumptionChecksInGrouping.NEVER.value):
            result.update_and_add_element(homogeneity_table, "anova homogeneity_table")
        # The table may cover every numeric column; those that are not normal have their own test.
        homogeneous_columns = [col for col in homogeneous_columns if col in normal_columns]
        non_homogeneous_columns = [col for col in non_homogeneous_columns if col in normal_columns]

    if len(non_numeric_columns + non_normal_columns) > 0:
        items = process_non_normal_anova(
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
        )
        for i, item in enumerate(items):
            result.update_and_add_element(item, f"anova non_normal_{i}")

    if len(non_homogeneous_columns) > 0:
        items = process_non_homogeneous_anova(
            df=df,
            data=data,
            columns=non_homogeneous_columns,
            grouping_column=grouping_column,
            effect_size=cfg.effect_size,
            verbal_indicators=cfg.verbal_indicators,
            numbering=numbering,
            prose_detail=cfg.interpretation,
        )
        for i, item in enumerate(items):
            result.update_and_add_element(item, f"anova non_homogeneous_{i}")

    if len(homogeneous_columns) > 0:
        items = process_homogeneous_anova(
            df=df,
            data=data,
            columns=homogeneous_columns,
            grouping_column=grouping_column,
            effect_size=cfg.effect_size,
            verbal_indicators=cfg.verbal_indicators,
            numbering=numbering,
            prose_detail=cfg.interpretation,
        )
        for i, item in enumerate(items):
            result.update_and_add_element(item, f"anova homogeneous_{i}")

    if not cfg.plots:
        return result
    plot_columns = selected_columns
    if cfg.plot_significant_only:
        plot_columns = _significant_anova_columns(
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
        "anova",
        bin_width=cfg.bin_width,
        bin_reference=cfg.bin_reference,
        data=data,
        with_means=cfg.plot_means,
    )
    return result


def _kruskal(groups):
    """Kruskal-Wallis H and p; undefined (scipy raises) when every value is the same."""
    if pd.concat(groups).nunique() < 2:
        return np.nan, np.nan
    return stats.kruskal(*groups)


def _significant_anova_columns(
    df,
    rank_df,
    data,
    grouping_column,
    non_normal_columns,
    non_homogeneous_columns,
    homogeneous_columns,
):
    significant = []
    ordered = ordered_groups(data, grouping_column, rank_df)
    for col in non_normal_columns:
        groups = [rank_df.loc[rank_df[grouping_column] == name, col].dropna() for name in ordered]
        if _kruskal(groups)[1] < 0.05:
            significant.append(col)

    for col in non_homogeneous_columns:
        if _has_constant_group(df, col, grouping_column):
            continue
        welch_result = pg.welch_anova(data=df, dv=col, between=grouping_column)
        if welch_result["p-unc"].values[0] < 0.05:
            significant.append(col)

    groups = ordered_groups(data, grouping_column, df)
    for col in homogeneous_columns:
        group_data = [df.loc[df[grouping_column] == name, col].dropna() for name in groups]
        if stats.f_oneway(*group_data).pvalue < 0.05:
            significant.append(col)
    return significant


def _has_constant_group(df, column, grouping_column) -> bool:
    """Whether a group has no variance: Welch's test divides by the variance of every group."""
    return bool((df.groupby(grouping_column)[column].nunique() < 2).any())


def _posthoc_text(test_name, column, group_names, significant, p_values) -> str:
    """The sentence under a post-hoc table: the pairs of groups that differ, or that none do."""
    if not significant:
        return t("ttest.posthoc_none", name=test_name, col=column)
    pairs = [
        t("ttest.group_pair", a=group_names[i], b=group_names[j], p=format_p_apa_prose(p_values.iloc[i, j]))
        for i, j in significant
    ]
    return t("ttest.posthoc_sentence", name=test_name, col=column, groups=smart_comma_join(pairs))


def _posthoc_table_note(numbering, column):
    note = t("common.column_note", name=numbering.label(column))
    return numbering.append_to_note(note)


def process_non_normal_anova(
    df: pd.DataFrame,
    data: Data,
    non_numeric_columns,
    non_normal_columns,
    grouping_column,
    effect_size,
    verbal_indicators=False,
    numbering=None,
    prose_detail=ProseDetail.NONE.value,
):
    show_sig = 1 if verbal_indicators else 0
    numbering = numbering if numbering is not None else ColumnNumbering([], False)
    table = HTMLTableV2(table_caption=t("ttest.caption.kruskal"))

    group_names = ordered_groups(data, grouping_column, df)

    table.add_single_row_apa(
        Row(
            [Cell()] * (4 + show_sig)
            + [Cell(name, center=True, col_span=2, border_bottom=True) for name in group_names]
        )
    )

    table.add_title_row_apa(
        Row(
            [Cell(), Cell(t("ttest.col.kruskal_h"), center=True), Cell(t("common.p_value"), center=True)]
            + [Cell(t("verbal.col_significant"), center=True)] * show_sig
            + [Cell("df", center=True)]
            + [Cell(t("common.median"), center=True), Cell("IQR", center=True)] * len(group_names)
        )
    )

    columns = non_numeric_columns + non_normal_columns

    accepted_columns = []
    rejected_columns = []
    significant_columns = []
    supplement_rows = []

    for col in columns:
        groups = [df.loc[df[grouping_column] == name, col].dropna() for name in group_names]

        h_stat, p_val = _kruskal(groups)
        supplement_rows.append({"variable": col, "h": float(h_stat), "p": float(p_val), "df": float(len(groups) - 1)})

        median_iqr = [median_iqr_display(data, col, group) for group in groups]

        if np.isnan(p_val):
            pass  # no variation: undefined, neither significant nor not (the study says so)
        elif p_val > 0.05:
            accepted_columns.append(TestResult(variable=col, letter="H", statistic=h_stat, p=p_val))
        else:
            rejected_columns.append(TestResult(variable=col, letter="H", statistic=h_stat, p=p_val))
            significant_columns.append(col)

        table.add_single_row_apa(
            Row(
                [
                    Cell(numbering.label(col), push_to_left=True),
                    Cell(format_statistic_apa(h_stat), center=True),
                    Cell(format_p_apa(p_val), center=True),
                ]
                + [Cell(significance_verbal(p_val), center=True)] * show_sig
                + [Cell(str(len(groups) - 1), center=True)]
                + [
                    _
                    for median_value, iqr_value in median_iqr
                    for _ in (
                        Cell(median_value, center=True),
                        Cell(iqr_value, center=True),
                    )
                ]
            )
        )

    # Prose report is optional; its detail level is set by the "Verbal report" dropdown.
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
    table.add_numeric_supplement({"kind": "kruskal", "rows": supplement_rows})
    if not effect_size:
        return (table,)

    post_hoc_items = []

    for col in significant_columns:
        significant = []
        post_hoc_table = HTMLTableV2(table_caption=t("ttest.caption.dunn"))
        post_hoc_table.add_single_row_apa(
            Row([Cell()] + [Cell(t("common.p_value"), col_span=len(group_names), center=True, border_bottom=True)])
        )
        post_hoc_table.add_title_row_apa(Row([Cell()] + [Cell(name, center=True) for name in group_names]))
        df_val = df[[col, grouping_column]].dropna(subset=[col])
        # Holm-adjust the pairwise p-values, matching the paired module's parametric post-hoc and
        # the family-wise control the parametric between-groups post-hocs (Tukey/Tamhane) have.
        posthoc_results = posthoc_dunn(df_val, val_col=col, group_col=grouping_column, p_adjust="holm")
        posthoc_results = posthoc_results.reindex(index=group_names, columns=group_names)
        post_hoc_table.add_numeric_supplement(
            {
                "kind": "posthoc_dunn",
                "pairs": {
                    f"{group_names[i]}__{group_names[j]}": float(posthoc_results.iloc[i, j])
                    for i in range(len(group_names))
                    for j in range(i)
                },
            }
        )
        for i, group_name in enumerate(group_names):
            row = [Cell(group_name, push_to_left=True)]
            for j in range(i + 1):
                if i == j:
                    row.append(Cell(MDASH, center=True))
                else:
                    row.append(Cell(format_p_apa(posthoc_results.iloc[i, j]), center=True))
                    if posthoc_results.iloc[i, j] < 0.05:
                        significant.append((i, j))
            post_hoc_table.add_single_row_apa(Row(row))
        prose_enabled(prose_detail) and post_hoc_table.add_text(
            _posthoc_text(t("ttest.posthoc.dunn"), col, group_names, significant, posthoc_results)
        )
        post_hoc_table.table_note = _posthoc_table_note(numbering, col) + t("ttest.posthoc.holm_note")
        post_hoc_items.append(post_hoc_table)

    return table, *post_hoc_items


def process_non_homogeneous_anova(
    df: pd.DataFrame,
    data: Data,
    columns,
    grouping_column,
    effect_size,
    verbal_indicators=False,
    numbering=None,
    prose_detail=ProseDetail.NONE.value,
):
    show_sig = 1 if verbal_indicators else 0
    show_eff = 1 if effect_size else 0
    show_eff_verbal = 1 if (effect_size and verbal_indicators) else 0
    numbering = numbering if numbering is not None else ColumnNumbering([], False)
    table = HTMLTableV2(table_caption=t("ttest.caption.welch_anova"))

    group_names = ordered_groups(data, grouping_column, df)

    table.add_single_row_apa(
        Row(
            [Cell()]
            + [Cell(), Cell(), Cell(), Cell()]
            + [Cell()] * show_sig
            + [Cell(name, center=True, col_span=2, border_bottom=True) for name in group_names]
            + [Cell()] * show_eff
            + [Cell()] * show_eff_verbal
        )
    )

    table.add_title_row_apa(
        Row(
            [
                Cell(),
                Cell(t("ttest.col.welch_f"), center=True),
                Cell(t("common.p_value"), center=True),
            ]
            + [Cell(t("verbal.col_significant"), center=True)] * show_sig
            + [
                Cell("df1", center=True),
                Cell("df2", center=True),
                *[Cell(t("common.mean"), center=True), Cell("SD", center=True)] * len(group_names),
            ]
            + [Cell("&eta;&sup2;", center=True)] * show_eff
            + [Cell(t("effect.col.magnitude"), center=True)] * show_eff_verbal
        )
    )

    accepted_columns = []
    rejected_columns = []
    significant_columns = []
    undefined = []
    supplement_rows = []

    for col in columns:
        group_data = [df[df[grouping_column] == name][col].dropna() for name in group_names]
        welch_result = pg.welch_anova(data=df, dv=col, between=grouping_column)

        f_stat = welch_result["F"].values[0]
        p_val = welch_result["p-unc"].values[0]
        df_between = welch_result["ddof1"].values[0]
        df_within = f"{welch_result['ddof2'].values[0]:.1f}"
        # pingouin reports partial eta-squared (np2) for the Welch ANOVA.
        eta_sq = welch_result["np2"].values[0] if "np2" in welch_result.columns else np.nan
        if _has_constant_group(df, col, grouping_column):  # pingouin reports F = 0, p = 1 then
            undefined.append(col)
            f_stat, p_val, df_within, eta_sq = np.nan, np.nan, MDASH, np.nan
        supplement_rows.append(
            {
                "variable": col,
                "f": float(f_stat),
                "p": float(p_val),
                "df_between": float(df_between),
                "df_within": float(welch_result["ddof2"].values[0]),
                "partial_eta2": float(eta_sq),
            }
        )

        _eta_word = _eta_squared_magnitude(eta_sq) if np.isfinite(eta_sq) else ""
        _eta_eff = float(eta_sq) if np.isfinite(eta_sq) else None
        if np.isnan(p_val):
            pass  # no variation: undefined, neither significant nor not (the study says so)
        elif p_val > 0.05:
            accepted_columns.append(
                TestResult(
                    variable=col,
                    letter="F",
                    statistic=f_stat,
                    p=p_val,
                    df=df_between,
                    df2=df_within,
                    effect=_eta_eff,
                    effect_word=_eta_word,
                )
            )
        else:
            rejected_columns.append(
                TestResult(
                    variable=col,
                    letter="F",
                    statistic=f_stat,
                    p=p_val,
                    df=df_between,
                    df2=df_within,
                    effect=_eta_eff,
                    effect_word=_eta_word,
                )
            )
            significant_columns.append(col)

        group_means = [group.mean() for group in group_data]
        group_stds = [group.std() for group in group_data]
        decimals = decimals_for_spread(*group_stds)

        table.add_single_row_apa(
            Row(
                [
                    Cell(numbering.label(col), push_to_left=True),
                    Cell(format_statistic_apa(f_stat), center=True),
                    Cell(format_p_apa(p_val), center=True),
                    *([Cell(significance_verbal(p_val), center=True)] * show_sig),
                    Cell(f"{df_between}", center=True),
                    Cell(f"{df_within}", center=True),
                    *[
                        _
                        for mean, std in zip(group_means, group_stds)
                        for _ in (
                            Cell(format_value_apa(mean, decimals), center=True),
                            Cell(format_value_apa(std, decimals), center=True),
                        )
                    ],
                    *([Cell(format_r_apa(eta_sq), center=True)] * show_eff),
                    *([Cell(_eta_squared_magnitude(eta_sq), center=True)] * show_eff_verbal),
                ]
            )
        )

    # Prose report is optional; its detail level is set by the "Verbal report" dropdown.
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

    names = smart_comma_join([t("common.quoted", name=name) for name in undefined])
    table.table_note = numbering.append_to_note(t("ttest.welch.undefined", columns=names) if undefined else "")
    table.add_numeric_supplement({"kind": "anova_welch", "rows": supplement_rows})
    if not effect_size:
        return (table,)

    post_hoc_items = []

    for col in significant_columns:
        significant = []
        post_hoc_table = HTMLTableV2(table_caption=t("ttest.caption.tamhane"))
        post_hoc_table.add_single_row_apa(
            Row([Cell()] + [Cell(t("common.p_value"), col_span=len(group_names), center=True, border_bottom=True)])
        )
        post_hoc_table.add_title_row_apa(Row([Cell()] + [Cell(name, center=True) for name in group_names]))
        df_val = df[[col, grouping_column]].dropna(subset=[col])
        posthoc_results = posthoc_tamhane(df_val, val_col=col, group_col=grouping_column)
        posthoc_results = posthoc_results.reindex(index=group_names, columns=group_names)
        post_hoc_table.add_numeric_supplement(
            {
                "kind": "posthoc_tamhane",
                "pairs": {
                    f"{group_names[i]}__{group_names[j]}": float(posthoc_results.iloc[i, j])
                    for i in range(len(group_names))
                    for j in range(i)
                },
            }
        )

        for i, group_name in enumerate(group_names):
            row = [Cell(group_name, push_to_left=True)]
            for j in range(i + 1):
                if i == j:
                    row.append(Cell(MDASH, center=True))
                else:
                    row.append(Cell(format_p_apa(posthoc_results.iloc[i, j]), center=True))
                    if posthoc_results.iloc[i, j] < 0.05:
                        significant.append((i, j))
            post_hoc_table.add_single_row_apa(Row(row))

        prose_enabled(prose_detail) and post_hoc_table.add_text(
            _posthoc_text(t("ttest.posthoc.tamhane"), col, group_names, significant, posthoc_results)
        )
        post_hoc_table.table_note = _posthoc_table_note(numbering, col)
        post_hoc_items.append(post_hoc_table)

    return table, *post_hoc_items


def process_homogeneous_anova(
    df: pd.DataFrame,
    data: Data,
    columns,
    grouping_column,
    effect_size,
    verbal_indicators=False,
    numbering=None,
    prose_detail=ProseDetail.NONE.value,
):
    show_sig = 1 if verbal_indicators else 0
    show_eff = 1 if effect_size else 0
    show_eff_verbal = 1 if (effect_size and verbal_indicators) else 0
    numbering = numbering if numbering is not None else ColumnNumbering([], False)
    table = HTMLTableV2(table_caption=t("ttest.caption.one_way_anova"))

    group_names = ordered_groups(data, grouping_column, df)

    # Adding header with group names and overall layout
    table.add_single_row_apa(
        Row(
            [Cell()]
            + [Cell(), Cell(), Cell(), Cell()]
            + [Cell()] * show_sig
            + [Cell(name, center=True, col_span=2, border_bottom=True) for name in group_names]
            + [Cell()] * show_eff
            + [Cell()] * show_eff
            + [Cell()] * show_eff_verbal
        )
    )

    table.add_title_row_apa(
        Row(
            [
                Cell(),
                Cell(t("ttest.col.f_statistic"), center=True),
                Cell(t("common.p_value"), center=True),
            ]
            + [Cell(t("verbal.col_significant"), center=True)] * show_sig
            + [
                Cell("df1", center=True),
                Cell("df2", center=True),
                *[Cell(t("common.mean"), center=True), Cell("SD", center=True)] * len(group_names),
            ]
            + [Cell("&eta;&sup2;", center=True)] * show_eff
            + [Cell("&omega;&sup2;", center=True)] * show_eff
            + [Cell(t("effect.col.magnitude"), center=True)] * show_eff_verbal
        )
    )
    accepted_columns = []
    rejected_columns = []
    significant_columns = []
    supplement_rows = []

    for col in columns:
        group_data = [df[df[grouping_column] == name][col].dropna() for name in group_names]
        f_stat, p_val = stats.f_oneway(*group_data)

        # Degrees of freedom calculation
        n_groups = len(group_names)
        n_total = sum([len(group) for group in group_data])
        df_between = n_groups - 1
        df_within = n_total - n_groups

        # Eta-squared from the F ratio: eta2 = (df_b * F) / (df_b * F + df_w). Omega-squared is the
        # less upward-biased alternative: omega2 = df_b*(F - 1) / (df_b*(F - 1) + N). It can go
        # slightly negative when F < 1; that is reported as-is rather than floored.
        eta_sq = (
            (df_between * f_stat) / (df_between * f_stat + df_within)
            if np.isfinite(f_stat) and (df_between * f_stat + df_within) > 0
            else np.nan
        )
        omega_sq = (
            (df_between * (f_stat - 1)) / (df_between * (f_stat - 1) + n_total)
            if np.isfinite(f_stat) and (df_between * (f_stat - 1) + n_total) != 0
            else np.nan
        )
        supplement_rows.append(
            {
                "variable": col,
                "f": float(f_stat),
                "p": float(p_val),
                "df_between": float(df_between),
                "df_within": float(df_within),
                "eta2": float(eta_sq),
                "omega2": float(omega_sq),
            }
        )

        _eta_word = _eta_squared_magnitude(eta_sq) if np.isfinite(eta_sq) else ""
        _eta_eff = float(eta_sq) if np.isfinite(eta_sq) else None
        if np.isnan(p_val):
            pass  # no variation: undefined, neither significant nor not (the study says so)
        elif p_val > 0.05:
            accepted_columns.append(
                TestResult(
                    variable=col,
                    letter="F",
                    statistic=f_stat,
                    p=p_val,
                    df=df_between,
                    df2=df_within,
                    effect=_eta_eff,
                    effect_word=_eta_word,
                )
            )
        else:
            rejected_columns.append(
                TestResult(
                    variable=col,
                    letter="F",
                    statistic=f_stat,
                    p=p_val,
                    df=df_between,
                    df2=df_within,
                    effect=_eta_eff,
                    effect_word=_eta_word,
                )
            )
            significant_columns.append(col)

        group_means = [group.mean() for group in group_data]
        group_stds = [group.std() for group in group_data]
        decimals = decimals_for_spread(*group_stds)

        # Adding the rows with calculated values
        table.add_single_row_apa(
            Row(
                [
                    Cell(numbering.label(col), push_to_left=True),
                    Cell(format_statistic_apa(f_stat), center=True),
                    Cell(format_p_apa(p_val), center=True),
                    *([Cell(significance_verbal(p_val), center=True)] * show_sig),
                    Cell(f"{df_between}", center=True),
                    Cell(f"{df_within}", center=True),
                    *[
                        _
                        for mean, std in zip(group_means, group_stds)
                        for _ in (
                            Cell(format_value_apa(mean, decimals), center=True),
                            Cell(format_value_apa(std, decimals), center=True),
                        )
                    ],
                    *([Cell(format_r_apa(eta_sq), center=True)] * show_eff),
                    *([Cell(format_r_apa(omega_sq), center=True)] * show_eff),
                    *([Cell(_eta_squared_magnitude(eta_sq), center=True)] * show_eff_verbal),
                ]
            )
        )

    # Prose report is optional; its detail level is set by the "Verbal report" dropdown.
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
    table.add_numeric_supplement({"kind": "anova_oneway", "rows": supplement_rows})
    if not effect_size:
        return (table,)

    post_hoc_items = []

    for col in significant_columns:
        significant = []
        posthoc_table = HTMLTableV2(table_caption=t("ttest.caption.tukey"))
        posthoc_table.add_single_row_apa(
            Row([Cell()] + [Cell(t("common.p_value"), col_span=len(group_names), center=True, border_bottom=True)])
        )
        posthoc_table.add_title_row_apa(Row([Cell()] + [Cell(name, center=True) for name in group_names]))
        df_val = df[[col, grouping_column]].dropna(subset=[col])
        posthoc_results = posthoc_tukey_hsd(df_val, val_col=col, group_col=grouping_column)
        posthoc_results = posthoc_results.reindex(index=group_names, columns=group_names)
        posthoc_table.add_numeric_supplement(
            {
                "kind": "posthoc_tukey",
                "pairs": {
                    f"{group_names[i]}__{group_names[j]}": float(posthoc_results.iloc[i, j])
                    for i in range(len(group_names))
                    for j in range(i)
                },
            }
        )

        for i, group_name in enumerate(group_names):
            row = [Cell(group_name, push_to_left=True)]
            for j in range(i + 1):
                if i == j:
                    row.append(Cell(MDASH, center=True))
                else:
                    row.append(Cell(format_p_apa(posthoc_results.iloc[i, j]), center=True))
                    if posthoc_results.iloc[i, j] < 0.05:
                        significant.append((i, j))
            posthoc_table.add_single_row_apa(Row(row))
        prose_enabled(prose_detail) and posthoc_table.add_text(
            _posthoc_text(t("ttest.posthoc.tukey"), col, group_names, significant, posthoc_results)
        )
        posthoc_table.table_note = _posthoc_table_note(numbering, col)
        post_hoc_items.append(posthoc_table)

    return table, *post_hoc_items


def _eta_squared_magnitude(eta_sq) -> str:
    """Eta-squared bands: .01 small, .06 medium, .14 large (Cohen)."""
    if eta_sq is None or np.isnan(eta_sq):
        return "—"
    if eta_sq < 0.01:
        return t("effect.magnitude.negligible")
    if eta_sq < 0.06:
        return t("effect.magnitude.small")
    if eta_sq < 0.14:
        return t("effect.magnitude.medium")
    return t("effect.magnitude.large")
