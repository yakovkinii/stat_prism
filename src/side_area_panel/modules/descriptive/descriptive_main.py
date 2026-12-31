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
from scipy import stats
from statsmodels.stats.diagnostic import lilliefors

from src.common.constant import ColumnType
from src.common.decorators import log_function
from src.common.translations import t
from src.data.data import OrdinalCastError, category_display_series
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.column_numbering import ColumnNumbering
from src.side_area_panel.modules.common.prose import prose_enabled
from src.side_area_panel.modules.common.result.plot_result import PIE_COLORMAPS, PiePlotConfig
from src.side_area_panel.modules.common.utility import format_value_apa, smart_comma_join
from src.side_area_panel.modules.descriptive.descriptive_result import DescriptiveResult
from src.side_area_panel.modules.descriptive.plot import (
    MAX_HISTOGRAM_BARS,
    _outliers,
    histogram_bar_count,
    make_box_plot,
    make_distribution_plot,
    make_frequency_bar_plot,
    make_pie_plot,
    make_qq_plot,
    ordinal_axis_tick_labels,
)
from src.side_area_panel.modules.descriptive.table import (
    get_frequency_table,
    get_grouped_frequency_table,
    get_normality_table,
    get_numeric_summary_table,
)

_KS = "Kolmogorov-Smirnov"
_AD = "Anderson-Darling"

# Statistic symbol shown in the normality table per test.
_NORMALITY_LETTER = {_KS: "D", _AD: "A<sup>2</sup>", "Shapiro-Wilk": "W"}


def _pie_config_from_cfg(cfg):
    colormap = cfg.pie_colormap if isinstance(cfg.pie_colormap, str) and cfg.pie_colormap in PIE_COLORMAPS else "Auto"
    try:
        hole = float(cfg.pie_donut_hole)
    except (TypeError, ValueError):
        hole = 0.42
    try:
        gap = float(cfg.pie_gap)
    except (TypeError, ValueError):
        gap = 0.08
    try:
        outline_width = float(cfg.pie_outline_width)
    except (TypeError, ValueError):
        outline_width = 1.5
    try:
        shadow_size = float(cfg.pie_shadow_size)
    except (TypeError, ValueError):
        shadow_size = 0.01
    try:
        legend_spacing = float(cfg.pie_legend_spacing)
    except (TypeError, ValueError):
        legend_spacing = 0.75
    return PiePlotConfig(
        show_percent=cfg.pie_show_percent if cfg.pie_show_percent is not None else True,
        show_counts=cfg.pie_show_counts if cfg.pie_show_counts is not None else False,
        donut_hole=max(0.0, min(0.8, hole)),
        gap=max(0.0, min(0.16, gap)),
        outline_width=max(0.0, min(5.0, outline_width)),
        shadow=cfg.pie_shadow if cfg.pie_shadow is not None else True,
        shadow_size=max(0.005, min(0.08, shadow_size)),
        hatch=cfg.pie_hatch if cfg.pie_hatch is not None else True,
        legend_spacing=max(0.1, min(2.0, legend_spacing)),
        colormap=colormap,
    )


def _anderson_darling_normal_p(data):
    """Anderson-Darling test for normality. scipy returns only the A² statistic and fixed
    critical values, so the p-value uses Stephens' (1986) approximation on the
    sample-size-adjusted statistic A²* = A²(1 + 0.75/n + 2.25/n²)."""
    res = stats.anderson(data, dist="norm")
    a2 = float(res.statistic)
    n = len(data)
    a2s = a2 * (1 + 0.75 / n + 2.25 / n**2)
    if a2s < 0.2:
        p = 1 - np.exp(-13.436 + 101.14 * a2s - 223.73 * a2s**2)
    elif a2s < 0.34:
        p = 1 - np.exp(-8.318 + 42.796 * a2s - 59.938 * a2s**2)
    elif a2s < 0.6:
        p = np.exp(0.9177 - 4.279 * a2s - 1.38 * a2s**2)
    elif a2s < 10:
        p = np.exp(1.2937 - 5.709 * a2s + 0.0186 * a2s**2)
    else:
        p = 0.0
    return a2, float(min(max(p, 0.0), 1.0))


def _fail(result: DescriptiveResult, message: str) -> DescriptiveResult:
    """Show a validation message to the user and log it, then stop."""
    logging.warning("Descriptive: %s", message)
    result.set_error(message)
    return result


def _parse_positive_float(text):
    """Parse a user-entered number; blank / 0 / invalid -> None (i.e. automatic)."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _parse_float_or_none(text):
    """Parse a user-entered number; blank / invalid -> None (0 and negatives allowed)."""
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _numeric_stats(data, col, group, series, face_series=None) -> dict:
    clean = series.dropna()
    n = int(clean.count())
    is_ordinal = data[col].column_type == ColumnType.ORDINAL
    # Arithmetic statistics (mean / SD / SE / skew / kurtosis) require adding/dividing the values.
    # A plain numeric column uses its own values; a *castable* ordinal (numeric face values supplied)
    # uses those face values, flagged with an asterisk; a non-castable ordinal has no arithmetic mean
    # (dash). Order statistics (min / max / median / quartiles) always stay on the ordinal ranks and
    # are shown as face labels, so an ordinal never gains a mean-based "continuous" median here.
    face_cast = is_ordinal and face_series is not None
    if face_cast:
        arith = face_series.dropna()
    elif is_ordinal:
        arith = None
    else:
        arith = clean
    arith_n = 0 if arith is None else int(arith.count())

    def order_stat(reduce):
        # Order statistics (min / max) are valid on an ordinal scale; show the user-facing category
        # (its label even when not numeric), never the internal order code.
        if not n:
            return np.nan
        value = reduce(clean)
        return data.to_face_value(col, value) if is_ordinal else value

    def quantile_stat(p):
        # Median / quartiles. For ordinals use a non-interpolating quantile so the result is always a
        # real category (never an averaged "2.5"), then show it as its face label; numeric columns
        # keep the standard linear interpolation.
        if not n:
            return np.nan
        value = clean.quantile(p, interpolation="nearest" if is_ordinal else "linear")
        return data.to_face_value(col, value) if is_ordinal else value

    return {
        "variable": col,
        "group": group,
        "N": n,
        "missing": int(series.isnull().sum()),
        "mean": arith.mean() if arith is not None and arith_n else np.nan,
        "std": arith.std() if arith is not None and arith_n > 1 else np.nan,
        "se": arith.std() / np.sqrt(arith_n) if arith is not None and arith_n > 1 else np.nan,
        "median": quantile_stat(0.5),
        "q1": quantile_stat(0.25),
        "q3": quantile_stat(0.75),
        "skew": arith.skew() if arith is not None and arith_n > 2 else np.nan,
        "kurtosis": arith.kurtosis() if arith is not None and arith_n > 3 else np.nan,
        "min": order_stat(lambda s: s.min()),
        "max": order_stat(lambda s: s.max()),
        "face_cast": face_cast,
    }


def _normality_stats(col, group, series, test) -> dict:
    data = series.dropna()
    n = int(data.count())
    statistic, p_value = np.nan, np.nan
    if n >= 3 and data.nunique() > 1:
        try:
            if test == _KS:
                # Lilliefors: the KS statistic with the correct null distribution for a normal
                # whose mean/SD are estimated from the data. Plain kstest against N(mean, sd)
                # assumes the parameters are known and gives an invalid (too large) p-value.
                if data.std() > 0:
                    statistic, p_value = lilliefors(data, dist="norm", pvalmethod="approx")
            elif test == _AD:
                statistic, p_value = _anderson_darling_normal_p(data)
            else:  # Shapiro-Wilk
                statistic, p_value = stats.shapiro(data)
        except Exception as e:  # pragma: no cover - defensive
            logging.warning("Normality test failed for %s: %s", col, e)
    return {"variable": col, "group": group, "norm_stat": statistic, "norm_p": p_value}


@log_function
def recalculate_descriptive_study(elements, result: DescriptiveResult, update) -> DescriptiveResult:
    """Validate inputs, then build the requested summary tables and plots. Unexpected
    exceptions are handled centrally by the panel's recalculate()."""
    cfg = result.config
    result.result_elements = []

    selected_columns = cfg.column_selector[0]
    if not selected_columns:
        result.set_placeholder(t("descriptive.error.no_variables"))
        return result

    grouping = cfg.column_selector[1]
    grouping_column = grouping[0] if grouping else None

    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    columns = list(selected_columns)
    if grouping_column:
        columns.append(grouping_column)

    # Ordinal columns are mapped to numeric codes so they get quantitative treatment
    # (summary / distribution / box / Q-Q) -- e.g. Likert scales; nominal stay as labels.
    df = data.get_dataframe(columns=columns, map_ordinal=True, include_id_column=True)
    if grouping_column:
        # The grouping column only labels/splits groups. Use normalized display labels so group
        # comparisons are string-only and missing/blank cells collapse to the same mdash label.
        df[grouping_column] = category_display_series(data[grouping_column].data_series.reindex(df.index))
    update(5)

    numeric_columns = [
        col for col in selected_columns if data[col].column_type in (ColumnType.NUMERIC, ColumnType.ORDINAL)
    ]
    pure_numeric_columns = [col for col in selected_columns if data[col].column_type == ColumnType.NUMERIC]
    # Castable ordinals (every face value numeric) are treated as numeric for the arithmetic and
    # normality statistics, using their FACE values (never the internal order codes); the asterisk +
    # note flag that. Non-castable ordinals keep the dash / excluded behaviour. ``face_series_map``
    # holds the numeric face series for each castable ordinal, aligned to ``df``.
    face_series_map = {}
    for col in numeric_columns:
        if data[col].column_type != ColumnType.ORDINAL:
            continue
        try:
            face_df, _ = data.get_numeric_face_dataframe([col])
            face_series_map[col] = face_df[col].reindex(df.index)
        except OrdinalCastError:
            continue
    categorical_columns = [col for col in selected_columns if col not in numeric_columns]
    for col in categorical_columns:
        df[col] = category_display_series(df[col])
    groupby_values = (
        data.ordered_category_labels(
            grouping_column, list(data[grouping_column].data_series.reindex(df.index).unique())
        )
        if grouping_column
        else None
    )
    numbering = ColumnNumbering(numeric_columns, enabled=bool(cfg.number_columns))

    # ----- Numeric summary table -----
    if numeric_columns:
        rows = []
        for col in numeric_columns:
            face = face_series_map.get(col)
            if grouping_column is None:
                rows.append(_numeric_stats(data, col, None, df[col], face))
            else:
                for groupby_value in groupby_values:
                    subframe = df.loc[df[grouping_column] == groupby_value]
                    face_sub = face.loc[subframe.index] if face is not None else None
                    rows.append(_numeric_stats(data, col, groupby_value, subframe[col], face_sub))
        summary = get_numeric_summary_table(
            rows,
            caption=t("descriptive.table.caption"),
            extended=bool(cfg.extended_stats),
            groupby_column=grouping_column,
            numbering=numbering,
        )
        summary.add_numeric_supplement({"kind": "numeric_summary", "rows": rows})

        # Outlier report, placed directly beneath the main summary table. Each sentence
        # names both the variable and (when grouping is set) the group; finally every
        # outlier's ID is listed comma-separated for easy copying.
        outlier_sentences = []
        all_ids = []
        for col in numeric_columns:
            if grouping_column is None:
                groups_iter = [(None, df)]
            else:
                groups_iter = [(gv, df.loc[df[grouping_column] == gv]) for gv in groupby_values]
            for group_value, subframe in groups_iter:
                outliers = _outliers(subframe, col)
                if not outliers:
                    continue
                target = col if group_value is None else f"{col} ({group_value})"
                items = [f"#{lab} ({format_value_apa(val, 2)})" for val, lab in outliers]
                listed = smart_comma_join(list(dict.fromkeys(items)))  # without repeats, in the order of the rows
                outlier_sentences.append(t("descriptive.outliers.line", target=target, n=len(outliers), items=listed))
                all_ids.extend(lab for val, lab in outliers)
        if outlier_sentences and prose_enabled(cfg.interpretation):
            text = "".join(outlier_sentences)
            if all_ids:
                # The same ID can be an outlier on several variables/groups -- de-duplicate
                # (order-preserving) so each is listed once.
                unique_ids = list(dict.fromkeys(all_ids))
                text += t("descriptive.outliers.id_list", ids=", ".join(unique_ids))
            summary.add_text(text)

        result.update_and_add_element(summary, "descriptive summary")

    # ----- Normality table + verbal report -----
    # Normality is a numeric-only procedure: plain numeric columns and *castable* ordinals (tested on
    # their face values) are included; a non-castable ordinal is excluded (never Shapiro-tested on its
    # order codes, which would be meaningless).
    normality_columns = [
        col for col in numeric_columns if data[col].column_type == ColumnType.NUMERIC or col in face_series_map
    ]
    if cfg.show_normality and normality_columns:
        test = cfg.normality_test or "Shapiro-Wilk"
        letter = _NORMALITY_LETTER.get(test, "W")
        norm_rows = []
        for col in normality_columns:
            face = face_series_map.get(col)
            if grouping_column is None:
                row = _normality_stats(col, None, face if face is not None else df[col], test)
                row["face_cast"] = face is not None
                norm_rows.append(row)
            else:
                for groupby_value in groupby_values:
                    subframe = df.loc[df[grouping_column] == groupby_value]
                    series = face.loc[subframe.index] if face is not None else subframe[col]
                    row = _normality_stats(col, groupby_value, series, test)
                    row["face_cast"] = face is not None
                    norm_rows.append(row)
        normality = get_normality_table(
            norm_rows,
            caption=t("descriptive.normality.caption", test=test),
            test_name=test,
            statistic_letter=letter,
            groupby_column=grouping_column,
            show_normal_column=bool(cfg.verbal_indicators),
            prose_detail=cfg.interpretation,
            numbering=numbering,
        )
        normality.add_numeric_supplement({"kind": "normality", "rows": norm_rows})
        result.update_and_add_element(normality, "descriptive normality")

    # ----- Categorical frequency tables (split by group when grouping is set) -----
    if cfg.frequency_table:
        for col in categorical_columns:
            # Order categories by the column's defined order (ordinality / custom order)
            # rather than alphabetically.
            def _ordered(vc):
                return vc.reindex(data.ordered_category_labels(col, list(vc.index)))

            if grouping_column is None:
                value_counts = df[col].value_counts()
                if value_counts.empty:
                    continue
                freq = get_frequency_table(
                    caption=t("descriptive.freq.caption", col=col),
                    value_counts=_ordered(value_counts),
                )
            else:
                group_counts = [
                    (gv, _ordered(df.loc[df[grouping_column] == gv, col].value_counts())) for gv in groupby_values
                ]
                if all(vc.empty for _, vc in group_counts):
                    continue
                freq = get_grouped_frequency_table(
                    caption=t("descriptive.freq.caption", col=col),
                    groupby_column=grouping_column,
                    col=col,
                    group_counts=group_counts,
                    verbal=prose_enabled(cfg.interpretation),
                )
            result.update_and_add_element(freq, f"descriptive freq {col}")

    # ----- Ordinal frequency tables (optional) -----
    # Ordinal columns get quantitative treatment above, but can also have a nominal-style frequency
    # table -- built from the original labels (df holds numeric codes for ordinal) with the rows in
    # the column's defined ordinal order. Off by default.
    if cfg.frequency_table_ordinal:
        ordinal_columns = [col for col in selected_columns if data[col].column_type == ColumnType.ORDINAL]
        for col in ordinal_columns:
            labels = category_display_series(data[col].data_series.reindex(df.index))

            def _ordered_labels(vc, column=col):
                return vc.reindex(data.ordered_category_labels(column, list(vc.index)))

            if grouping_column is None:
                value_counts = labels.value_counts()
                if value_counts.empty:
                    continue
                freq = get_frequency_table(
                    caption=t("descriptive.freq.caption", col=col),
                    value_counts=_ordered_labels(value_counts),
                )
            else:
                group_counts = [
                    (gv, _ordered_labels(labels[df[grouping_column] == gv].value_counts())) for gv in groupby_values
                ]
                if all(vc.empty for _, vc in group_counts):
                    continue
                freq = get_grouped_frequency_table(
                    caption=t("descriptive.freq.caption", col=col),
                    groupby_column=grouping_column,
                    col=col,
                    group_counts=group_counts,
                    verbal=prose_enabled(cfg.interpretation),
                )
            result.update_and_add_element(freq, f"descriptive freq ordinal {col}")

    # ----- Numeric frequency tables (optional) -----
    # Plain numeric columns normally get quantitative summaries; when requested, also treat exact
    # observed numeric values as categories for frequency tables and category plots.
    if cfg.frequency_table_numeric:
        for col in pure_numeric_columns:
            if grouping_column is None:
                value_counts = df[col].dropna().value_counts().sort_index()
                if value_counts.empty:
                    continue
                freq = get_frequency_table(
                    caption=t("descriptive.freq.caption", col=col),
                    value_counts=value_counts,
                )
            else:
                categories = sorted(df[col].dropna().unique())
                group_counts = []
                for gv in groupby_values:
                    counts = (
                        df.loc[df[grouping_column] == gv, col].dropna().value_counts().reindex(categories, fill_value=0)
                    )
                    group_counts.append((gv, counts))
                if all(vc.empty for _, vc in group_counts):
                    continue
                freq = get_grouped_frequency_table(
                    caption=t("descriptive.freq.caption", col=col),
                    groupby_column=grouping_column,
                    col=col,
                    group_counts=group_counts,
                    verbal=prose_enabled(cfg.interpretation),
                )
            result.update_and_add_element(freq, f"descriptive freq numeric {col}")

    # ----- Plots -----
    update(30)
    bin_width = _parse_positive_float(cfg.bin_width)
    bin_reference = _parse_float_or_none(cfg.bin_reference)
    kde_smoothing = _parse_positive_float(cfg.kde_smoothing)

    for idx, col in enumerate(selected_columns):
        if col in numeric_columns:
            axis_tick_labels = ordinal_axis_tick_labels(data, col, df[col])
            bars = histogram_bar_count(df[col], bin_width) if cfg.show_distribution else 0
            if bars > MAX_HISTOGRAM_BARS:
                result.set_warning(t("common.too_many_bars", column=col, bars=bars))
            elif cfg.show_distribution:
                plot = make_distribution_plot(
                    df,
                    col,
                    grouping_column,
                    groupby_values,
                    bin_width,
                    bin_reference,
                    kde_smoothing,
                    bool(cfg.show_kde),
                    x_axis_tick_labels=axis_tick_labels,
                )
                if plot is not None:
                    result.update_and_add_element(plot, f"descriptive distribution {col}")
            if cfg.show_box:
                plot = make_box_plot(
                    df,
                    col,
                    grouping_column,
                    groupby_values,
                    mark_outliers=bool(cfg.mark_outliers),
                    y_axis_tick_labels=axis_tick_labels,
                )
                if plot is not None:
                    result.update_and_add_element(plot, f"descriptive box {col}")
            if cfg.show_qq:
                plot = make_qq_plot(df[col], col, y_axis_tick_labels=axis_tick_labels)
                if plot is not None:
                    result.update_and_add_element(plot, f"descriptive qq {col}")
            if data[col].column_type == ColumnType.NUMERIC and cfg.frequency_table_numeric:
                category_order = sorted(df[col].dropna().unique())
                if cfg.show_frequency_bars:
                    plot = make_frequency_bar_plot(df, col, grouping_column, groupby_values, category_order)
                    if plot is not None:
                        result.update_and_add_element(plot, f"descriptive frequency {col}")
                if cfg.show_pie:
                    plot = make_pie_plot(df[col].dropna(), col, category_order, pie_config=_pie_config_from_cfg(cfg))
                    if plot is not None:
                        result.update_and_add_element(plot, f"descriptive pie {col}")
            # Ordinal variables also get frequency bars and a pie -- both built from the original
            # labels (df holds numeric codes here), with categories in the column's defined ordinal
            # order. (Plain numeric columns get neither.)
            if data[col].column_type == ColumnType.ORDINAL and (cfg.show_frequency_bars or cfg.show_pie):
                label_series = category_display_series(data[col].data_series.reindex(df.index))
                category_order = data.ordered_category_labels(
                    col, list(data[col].data_series.reindex(df.index).unique())
                )
                if cfg.show_frequency_bars:
                    freq_df = df.copy()
                    freq_df[col] = label_series
                    plot = make_frequency_bar_plot(freq_df, col, grouping_column, groupby_values, category_order)
                    if plot is not None:
                        result.update_and_add_element(plot, f"descriptive frequency {col}")
                if cfg.show_pie:
                    plot = make_pie_plot(label_series, col, category_order, pie_config=_pie_config_from_cfg(cfg))
                    if plot is not None:
                        result.update_and_add_element(plot, f"descriptive pie {col}")
        else:
            category_order = data.ordered_category_labels(col, list(df[col].unique()))
            if cfg.show_frequency_bars:
                plot = make_frequency_bar_plot(df, col, grouping_column, groupby_values, category_order)
                if plot is not None:
                    result.update_and_add_element(plot, f"descriptive frequency {col}")
            if cfg.show_pie:
                plot = make_pie_plot(df[col], col, category_order, pie_config=_pie_config_from_cfg(cfg))
                if plot is not None:
                    result.update_and_add_element(plot, f"descriptive pie {col}")
        update(30 + 65 * (idx + 1) / len(selected_columns))

    result.title_context = ", ".join(col[:16] for col in selected_columns)
    if grouping_column:
        result.title_context += "\n" + grouping_column[:16]
    update(100)
    return result
