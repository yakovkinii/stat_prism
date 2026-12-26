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
from scipy.stats import linregress
from statsmodels.stats.multitest import multipletests

from src.common.constant import TIMES
from src.common.decorators import log_function
from src.common.translations import t
from src.data.data import OrdinalCastError
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.column_numbering import ColumnNumbering
from src.side_area_panel.modules.common.mathematics.correlation.correlation import (
    calculate_correlations,
    calculate_cross_correlations,
    calculate_partial_correlations,
    calculate_partial_cross_correlations,
)
from src.side_area_panel.modules.common.prose import prose_enabled
from src.side_area_panel.modules.common.result.plot_result import Band, Heatmap, Line, PlotV2, Scatter
from src.side_area_panel.modules.common.utility import (
    format_r_apa,
    ordinal_cast_error_message,
    ordinal_numeric_cast_warning,
    smart_comma_join,
)
from src.side_area_panel.modules.correlation.correlation_result import (
    CORRELATION_TYPE_MAP,
    CorrelationResult,
    CorrelationType,
)
from src.side_area_panel.modules.correlation.report import get_cross_report, get_report
from src.side_area_panel.modules.correlation.table import get_table_compact, get_table_cross, get_table_full
from src.side_area_panel.modules.descriptive.plot import ordinal_axis_tick_labels


def _fail(result: CorrelationResult, message: str) -> CorrelationResult:
    """Show a validation message to the user and log it, then stop."""
    logging.warning("Correlation: %s", message)
    result.set_error(message)
    return result


# A Fisher-z confidence interval is statistically defensible only for Pearson and (via the
# Bonett-Wright standard error) Spearman; other coefficients show no CI.
_CI_KINDS = (CorrelationType.PEARSON, CorrelationType.SPEARMAN)

# Optional multiple-comparison correction over all pairwise p-values in the matrix. Off by default.
_P_ADJUST_METHODS = {"Holm": "holm", "FDR (BH)": "fdr_bh"}


def _adjust_p_matrix(p_matrix, method_label):
    """Return a copy of the p-value matrix (lower triangle, or two sets of variables) with every pairwise
    p-value jointly corrected for multiple comparisons (Holm or Benjamini-Hochberg FDR). Returns the
    matrix unchanged when no correction is selected. The pairs in the matrix are treated as one family; a
    pair that two overlapping sets contain twice counts once."""
    method = _P_ADJUST_METHODS.get(method_label)
    if method is None:
        return p_matrix
    adjusted = p_matrix.copy()
    cells = {}  # pair of variables -> its cells
    pvals = {}
    for i, row in enumerate(p_matrix.index):
        for j, column in enumerate(p_matrix.columns):
            value = p_matrix.iloc[i, j]
            if row != column and pd.notna(value):
                pair = frozenset((row, column))
                cells.setdefault(pair, []).append((i, j))
                pvals[pair] = float(value)
    if pvals:
        corrected = multipletests(list(pvals.values()), method=method)[1]
        for pair, value in zip(pvals, corrected):
            for i, j in cells[pair]:
                adjusted.iloc[i, j] = value
    return adjusted


def _note_p_adjustment(html_table, method_label):
    if method_label in _P_ADJUST_METHODS:
        note = t("correlation.note.p_adjust", method=method_label)
        html_table.table_note = (html_table.table_note or "") + " " + note


def _ci_string(r, df, kind: CorrelationType):
    """95% CI for a correlation via the Fisher z transform, as a display string
    '[lo, hi]'. Returns None when a CI is not defensible (unsupported kind, missing r/df,
    or too few df). df == n - 2 (already reduced by any control variables), so the
    Fisher SE 1/sqrt(n - 3) is 1/sqrt(df - 1). For Spearman the SE carries the Bonett-Wright
    factor sqrt(1 + r^2 / 2) rather than a flat approximation."""
    if kind not in _CI_KINDS or r is None or pd.isna(r) or df is None or pd.isna(df):
        return None
    df = float(df)
    if df <= 1:
        return None
    r_clipped = max(min(float(r), 0.999), -0.999)
    z = np.arctanh(r_clipped)
    factor = np.sqrt(1.0 + r_clipped**2 / 2.0) if kind == CorrelationType.SPEARMAN else 1.0
    se = factor / np.sqrt(df - 1)
    lo, hi = np.tanh(z - 1.96 * se), np.tanh(z + 1.96 * se)
    return f"[{format_r_apa(lo)}, {format_r_apa(hi)}]"


def _build_ci_matrix(correlation_matrix, df_matrix, kind: CorrelationType):
    """A matrix of CI display strings (or None) aligned to `correlation_matrix`."""
    ci = correlation_matrix.copy().astype(object)
    for row in correlation_matrix.index:
        for col in correlation_matrix.columns:
            ci.loc[row, col] = _ci_string(correlation_matrix.loc[row, col], df_matrix.loc[row, col], kind)
    return ci


def to_full_matrix(df: pd.DataFrame) -> pd.DataFrame:
    full_matrix = df.copy()
    for i, col1 in enumerate(df.columns):
        for j, col2 in enumerate(df.columns):
            if i > j:
                full_matrix.loc[col2, col1] = df.loc[col1, col2]
            elif i == j:
                full_matrix.loc[col1, col2] = 1

    full_matrix = full_matrix.astype(float)
    return full_matrix


def _pairwise_plot(df, name1, name2, data):
    """Scatter of (name1, name2) with an OLS regression line and its standard-error band. An ordinal
    axis is relabelled from its plotted values to the face-value categories, so the plot never shows
    order codes (for a rank estimator `df` holds codes; for Pearson it already holds the numeric face
    values, where the relabel is an identity or a no-op)."""
    df = df[[name1, name2]].dropna()  # the pairs that the coefficient is computed from
    scatter = Scatter(x=df[name1], y=df[name2], label=t("correlation.plot.points"))
    titles = {
        "title": t("correlation.plot.scatter_tab", a=name1[:16], b=name2[:16]),
        "plot_title": t("correlation.plot.scatter_title", a=name1, b=name2),
        "x_axis_title": name1,
        "y_axis_title": name2,
        "x_axis_tick_labels": ordinal_axis_tick_labels(data, name1, df[name1]),
        "y_axis_tick_labels": ordinal_axis_tick_labels(data, name2, df[name2]),
    }
    if df[name1].nunique() < 2:
        return PlotV2(items=[scatter], **titles)  # no regression line through a single x value

    regression = linregress(df[name1], df[name2])
    slope, intercept = regression.slope, regression.intercept
    std_err, intercept_std_err = regression.stderr, regression.intercept_stderr

    x_min, x_max = df[name1].min(), df[name1].max()
    x_min, x_max = x_min - 0.1 * (x_max - x_min), x_max + 0.1 * (x_max - x_min)
    x_pred = np.linspace(x_min, x_max, 100)
    y_pred = intercept + slope * x_pred

    conf_dynamic = std_err * abs(x_pred - df[name1].mean())
    conf_interval = np.sqrt(intercept_std_err**2 + conf_dynamic**2)

    plot_line = Line(x=x_pred[1:-1], y=y_pred[1:-1], label=t("correlation.plot.regression_line"))
    plot_band = Band(
        x=x_pred,
        y1=y_pred - conf_interval,
        y2=y_pred + conf_interval,
        label=t("correlation.plot.band"),
    )
    return PlotV2(
        items=[scatter, plot_band, plot_line],
        **titles,
    )


def _get_correlation_df(result, data, columns, kind):
    """Numeric dataframe for a correlation of `columns`. Pearson treats ordinals as an interval scale
    (their face values, erroring on non-numeric categories) and warns that it did so; the rank /
    latent estimators (Spearman, Kendall, polychoric, phi, tetrachoric) use the order codes and are
    true ordinal (no warning). Raises OrdinalCastError for the caller to convert to a failure."""
    if kind == CorrelationType.PEARSON:
        df, cast = data.get_numeric_face_dataframe(columns)
        if cast:
            result.set_warning(ordinal_numeric_cast_warning(cast))
        return df
    return data.get_dataframe(columns=columns, map_ordinal=True)


def _constant_column_warning(df, columns, html_table):
    """Note any selected column with no variance: its correlations are undefined (r is
    NaN), so the cells show a dash by design -- spell that out so it doesn't read as a bug."""
    constant = [col for col in columns if pd.to_numeric(df[col], errors="coerce").dropna().nunique() <= 1]
    if constant:
        msg = t("correlation.warning.constant_column", columns=smart_comma_join(constant))
        logging.warning(msg)
        html_table.add_text(msg)


@log_function
def recalculate_correlation_study(elements, result: CorrelationResult, update) -> CorrelationResult:
    """Validate inputs, compute the correlation matrix for the chosen coefficient, and
    build the table + verbal report (+ optional heatmap and pairwise plots). When a Second
    variable set is given, a rectangular two-set (cross) matrix is produced instead.
    Unexpected exceptions are handled centrally by the panel's recalculate()."""
    cfg = result.config
    result.result_elements = []
    result.warnings = []

    selected_columns = list(cfg.column_selector[0] or [])
    control_columns = cfg.column_selector[1] or []
    second_set = list(cfg.column_selector[2] or [])
    is_cross = len(second_set) > 0

    if is_cross:
        if len(selected_columns) < 1 or len(second_set) < 1:
            result.set_placeholder(t("correlation.error.cross_min"))
            return result
    elif len(selected_columns) < 2:
        result.set_placeholder(t("correlation.error.min_variables"))
        return result

    control_columns = [c for c in (control_columns or []) if c not in selected_columns and c not in second_set]
    is_partial = len(control_columns) > 0

    kind = CORRELATION_TYPE_MAP[cfg.correlation_type]
    if is_partial and kind not in (CorrelationType.PEARSON, CorrelationType.SPEARMAN):
        return _fail(result, t("correlation.partial.method_error"))

    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )

    update(5)
    if is_cross:
        return _run_cross(result, cfg, data, selected_columns, second_set, control_columns, kind, is_partial, update)

    try:
        df = _get_correlation_df(result, data, list(selected_columns) + list(control_columns), kind)
    except OrdinalCastError as error:
        return _fail(result, ordinal_cast_error_message(error.column_name))

    columns = list(selected_columns)

    if is_partial:
        correlation_matrix, p_matrix, df_matrix = calculate_partial_correlations(df, columns, control_columns, kind)
    else:
        correlation_matrix, p_matrix, df_matrix = calculate_correlations(df[columns], kind)
    p_matrix = _adjust_p_matrix(p_matrix, cfg.p_adjust)
    update(45)

    ci_matrix = _build_ci_matrix(correlation_matrix, df_matrix, kind) if cfg.confidence_intervals else None
    numbering = ColumnNumbering(columns, enabled=bool(cfg.number_columns))

    if cfg.compact:
        html_table = get_table_compact(columns, correlation_matrix, p_matrix, kind=kind, numbering=numbering)
    else:
        html_table = get_table_full(
            columns, correlation_matrix, p_matrix, df_matrix, kind=kind, ci_matrix=ci_matrix, numbering=numbering
        )
    html_table.add_numeric_supplement(
        {"kind": "correlation", "correlation_matrix": correlation_matrix, "p_matrix": p_matrix}
    )
    _note_p_adjustment(html_table, cfg.p_adjust)

    # Verbal report (optional; prefixed with a note when these are partial correlations)
    if prose_enabled(cfg.interpretation):
        verbal = get_report(
            columns,
            correlation_matrix,
            p_matrix,
            df_matrix,
            detail=cfg.interpretation,
            kind=kind,
            ci_matrix=ci_matrix,
        )
        if is_partial:
            verbal = t("correlation.partial.note", controls=", ".join(control_columns)) + verbal
        html_table.add_text(verbal)

    _constant_column_warning(df, columns, html_table)

    result.title_context = ", ".join(col[:16] for col in columns)
    result.update_and_add_element(html_table, "correlation table")
    update(60)

    if cfg.generate_heatmap:
        heatmap_plot = PlotV2(
            items=[
                Heatmap(
                    df=to_full_matrix(correlation_matrix),
                    p=to_full_matrix(p_matrix),
                    label="Correlations",
                )
            ],
            title=t("correlation.plot.matrix_title"),
            plot_title=t("correlation.plot.matrix_title"),
            x_axis_title="",
            y_axis_title="",
        )
        result.update_and_add_element(heatmap_plot, "correlation heatmap")

    # Raw pairwise scatter/regression plots would contradict the partialled-out matrix,
    # so they are only drawn for ordinary (non-partial) correlations.
    if cfg.generate_plots and not is_partial:
        # p_matrix only fills the lower triangle; symmetrize it so the upper-triangle (i < j)
        # lookup below returns the real p-value instead of NaN (NaN > 0.05 is False, which had
        # silently disabled the "only significant" filter).
        p_full = to_full_matrix(p_matrix)
        for i, name1 in enumerate(columns):
            for j, name2 in enumerate(columns):
                if i >= j:
                    continue
                if cfg.report_only_significant and p_full.loc[name1, name2] > 0.05:
                    continue
                result.update_and_add_element(
                    _pairwise_plot(df, name1, name2, data), f"correlation plot {name1} | {name2}"
                )
            update(60 + 35 * (i + 1) / len(columns))

    update(100)
    return result


def _run_cross(result, cfg, data, rows, cols, control_columns, kind, is_partial, update):
    """Rectangular two-set (cross) correlation: every variable in the first set against every
    variable in the second set, as a full rows×cols matrix."""
    all_columns = list(dict.fromkeys(list(rows) + list(cols) + list(control_columns)))
    try:
        df = _get_correlation_df(result, data, all_columns, kind)
    except OrdinalCastError as error:
        return _fail(result, ordinal_cast_error_message(error.column_name))

    if is_partial:
        correlation_matrix, p_matrix, df_matrix = calculate_partial_cross_correlations(
            df, rows, cols, control_columns, kind
        )
    else:
        correlation_matrix, p_matrix, df_matrix = calculate_cross_correlations(df, rows, cols, kind)
    p_matrix = _adjust_p_matrix(p_matrix, cfg.p_adjust)
    update(45)

    ci_matrix = _build_ci_matrix(correlation_matrix, df_matrix, kind) if cfg.confidence_intervals else None
    numbering = ColumnNumbering(list(rows) + list(cols), enabled=bool(cfg.number_columns))

    html_table = get_table_cross(
        rows,
        cols,
        correlation_matrix,
        p_matrix,
        df_matrix,
        kind,
        compact=cfg.compact,
        ci_matrix=ci_matrix,
        numbering=numbering,
    )
    html_table.add_numeric_supplement(
        {"kind": "correlation", "correlation_matrix": correlation_matrix, "p_matrix": p_matrix}
    )
    _note_p_adjustment(html_table, cfg.p_adjust)

    if prose_enabled(cfg.interpretation):
        verbal = get_cross_report(
            rows,
            cols,
            correlation_matrix,
            p_matrix,
            df_matrix,
            detail=cfg.interpretation,
            kind=kind,
            ci_matrix=ci_matrix,
        )
        if is_partial:
            verbal = t("correlation.partial.note", controls=", ".join(control_columns)) + verbal
        html_table.add_text(verbal)

    _constant_column_warning(df, list(rows) + list(cols), html_table)

    result.title_context = ", ".join(c[:16] for c in rows) + f" {TIMES} " + ", ".join(c[:16] for c in cols)
    result.update_and_add_element(html_table, "correlation table")
    update(60)

    if cfg.generate_heatmap:
        # Rectangular matrix -> pass directly (no square-completion).
        heatmap_plot = PlotV2(
            items=[
                Heatmap(
                    df=correlation_matrix.astype(float),
                    p=p_matrix.astype(float),
                    label="Correlations",
                )
            ],
            title=t("correlation.plot.matrix_title"),
            plot_title=t("correlation.plot.matrix_title"),
            x_axis_title="",
            y_axis_title="",
        )
        result.update_and_add_element(heatmap_plot, "correlation heatmap")

    if cfg.generate_plots and not is_partial:
        for step, name1 in enumerate(rows):
            for name2 in cols:
                if name1 == name2:
                    continue
                if cfg.report_only_significant and p_matrix.loc[name1, name2] > 0.05:
                    continue
                result.update_and_add_element(
                    _pairwise_plot(df, name1, name2, data), f"correlation plot {name1} | {name2}"
                )
            update(60 + 35 * (step + 1) / len(rows))

    update(100)
    return result
