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
from factor_analyzer import FactorAnalyzer

from src.common.decorators import log_function
from src.common.translations import t
from src.data.data import OrdinalCastError
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.column_numbering import ColumnNumbering
from src.side_area_panel.modules.common.mathematics.correlation.correlation import calculate_correlations
from src.side_area_panel.modules.common.mathematics.correlation.matrix_smoothing import smooth_to_positive_definite
from src.side_area_panel.modules.common.prose import ProseDetail, prose_at_least, prose_enabled
from src.side_area_panel.modules.common.result.html_result import Cell, HTMLTableV2, Row
from src.side_area_panel.modules.common.utility import (
    format_r_apa,
    ordinal_cast_error_message,
    ordinal_numeric_cast_warning,
    smart_comma_join,
)
from src.side_area_panel.modules.correlation.correlation_result import CORRELATION_TYPE_MAP, CorrelationType
from src.side_area_panel.modules.reliability.reliability_result import (
    ReliabilityItemStat,
    ReliabilityNumericResult,
    ReliabilityResult,
    ReliabilityStudyConfig,
)

# Reliability shares the correlation module's estimators (matching its naming/results).
_PANDAS_CORR = {
    CorrelationType.PEARSON: "pearson",
    CorrelationType.SPEARMAN: "spearman",
    CorrelationType.KENDALL: "kendall",
}
# Types that need dichotomous items (estimated from 2x2 tables).
_BINARY_TYPES = (CorrelationType.PHI, CorrelationType.TETRACHORIC)
_SMOOTH_TYPES = (CorrelationType.TETRACHORIC, CorrelationType.POLYCHORIC)
# Classic cut-off below which an item is said to correlate weakly with the rest of the scale.
_WEAK_ITEM_REST = 0.30
# Inter-item correlation type -> its spelled-out name key (shared with the correlation module), so
# the verbose report can state which coefficient the reliability estimate was built on.
_CORR_NAME_KEY = {
    CorrelationType.PEARSON: "correlation.name.pearson",
    CorrelationType.SPEARMAN: "correlation.name.spearman",
    CorrelationType.KENDALL: "correlation.name.kendall",
    CorrelationType.KENDALL_C: "correlation.name.kendall_c",
    CorrelationType.PHI: "correlation.name.phi",
    CorrelationType.TETRACHORIC: "correlation.name.tetrachoric",
    CorrelationType.POLYCHORIC: "correlation.name.polychoric",
}


def _fail(result: ReliabilityResult, message: str) -> ReliabilityResult:
    """Show a validation message to the user and log it, then stop."""
    logging.warning("Reliability: %s", message)
    result.set_error(message)
    return result


def cronbach_alpha(corr_matrix: np.ndarray) -> float:
    """Standardised Cronbach's alpha from an item correlation matrix."""
    k = corr_matrix.shape[0]
    if k < 2:
        return float("nan")
    trace = np.trace(corr_matrix)
    matrix_sum = np.sum(corr_matrix)
    if matrix_sum == 0:
        return float("nan")
    return (k / (k - 1)) * (1 - (trace / matrix_sum))


def _full_correlation_matrix(df: pd.DataFrame, kind: CorrelationType) -> pd.DataFrame:
    """Symmetric item correlation matrix (diagonal 1) using the correlation module's
    estimators, so reliability matches the Correlation analysis. `calculate_correlations`
    fills one triangle; we mirror it and set the diagonal to 1."""
    lower, _, _ = calculate_correlations(df, kind)
    arr = lower.to_numpy(dtype=float)
    arr = np.where(np.isnan(arr), arr.T, arr)  # mirror the filled triangle
    np.fill_diagonal(arr, 1.0)
    return pd.DataFrame(arr, index=df.columns, columns=df.columns)


def _smooth_correlation_matrix(corr_matrix: pd.DataFrame) -> pd.DataFrame:
    """Positive-definite smoothing of a pairwise ordinal correlation matrix, via the shared helper
    (so Reliability, EFA and CFA all treat a non-positive-definite matrix the same way)."""
    smoothed = smooth_to_positive_definite(corr_matrix.values)
    return pd.DataFrame(smoothed, index=corr_matrix.index, columns=corr_matrix.columns)


def mcdonald_omega(corr_matrix: np.ndarray) -> float:
    """McDonald's omega-total from a single common-factor solution fitted to the item
    correlation matrix: omega = (Sum loadings)^2 / [(Sum loadings)^2 + Sum residual
    variances]. Analytic (one factor extraction), no bootstrap."""
    try:
        fa = FactorAnalyzer(n_factors=1, rotation=None, is_corr_matrix=True)
        fa.fit(corr_matrix)
        loadings = fa.loadings_[:, 0]
        residual = fa.get_uniquenesses()
        sum_loadings = float(np.sum(loadings))
        denominator = sum_loadings**2 + float(np.sum(residual))
        return (sum_loadings**2) / denominator if denominator > 0 else float("nan")
    except Exception as e:  # pragma: no cover - defensive
        logging.warning("Reliability: omega computation failed: %s", e)
        return float("nan")


def _is_higher(deleted: float, full: float) -> bool:
    """Whether the coefficient without the item is higher as reported, with two decimals."""
    return round(deleted, 2) > round(full, 2)  # never true for NaN


def _improves_text(deleted: float, full: float) -> str:
    """Yes/No verdict for whether dropping an item raises a reliability coefficient (— if either
    value is undefined)."""
    if np.isnan(deleted) or np.isnan(full):
        return "—"
    return t("verbal.yes") if _is_higher(deleted, full) else t("verbal.no")


def _alpha_level_key(alpha: float) -> str:
    if np.isnan(alpha):
        return "unacceptable"
    if alpha > 0.9:
        return "excellent"
    if alpha > 0.8:
        return "good"
    if alpha > 0.7:
        return "acceptable"
    if alpha > 0.6:
        return "questionable"
    if alpha > 0.5:
        return "poor"
    return "unacceptable"


def compute_reliability(config: ReliabilityStudyConfig, df) -> ReliabilityNumericResult:
    """Estimate every reliability number from the selected item dataframe -- headless, no Qt, no
    HTML. `df` holds only the chosen items (ordinals already mapped). All quantities derive from
    one item correlation matrix, so they stay consistent across every correlation type (incl.
    polychoric): item-rest r = (sum of the item's off-diagonal correlations) / sqrt(variance of
    the rest-sum), with all item variances = 1. Returns a result whose `error` is set (and whose
    numbers are absent) when the inputs don't support the chosen estimator."""
    correlation_type = CORRELATION_TYPE_MAP[config.correlation_type]

    # Listwise deletion: drop any row with a missing item so every coefficient (alpha, omega,
    # item-rest, alpha-if-deleted) rests on the same complete-case sample. Pairwise deletion
    # (pandas .corr default) would let different cells use different respondents and could make the
    # item correlation matrix non-positive-definite. n_cases is reported so precision is judgeable.
    df = df.dropna()
    n_cases = len(df)
    if n_cases < 3:
        return ReliabilityNumericResult(error=t("reliability.error.min_cases", n=n_cases))
    constant = [column for column in df.columns if df[column].nunique() < 2]
    if constant:
        return ReliabilityNumericResult(error=t("reliability.error.constant", columns=", ".join(constant)))

    if correlation_type in _PANDAS_CORR:
        correlation_matrix = df.corr(method=_PANDAS_CORR[correlation_type])
    else:
        # Phi/Tetrachoric require dichotomous items; rescale them to 0..1 first. Polychoric
        # and Kendall tau-c work on the ordinal items directly.
        if correlation_type in _BINARY_TYPES:
            if not all(df[col].nunique() <= 2 for col in df.columns):
                return ReliabilityNumericResult(error=t("reliability.msg.binary_required"))
            for col in df.columns:
                df[col] = df[col] - df[col].min()
                if df[col].max() != 0:
                    df[col] = df[col] / df[col].max()
        correlation_matrix = _full_correlation_matrix(df, correlation_type)
        if correlation_type in _SMOOTH_TYPES:
            correlation_matrix = _smooth_correlation_matrix(correlation_matrix)

    corr_values = np.asarray(correlation_matrix.values, dtype=float)
    alpha = cronbach_alpha(corr_values)
    include_omega = bool(config.mcdonald_omega)
    omega = mcdonald_omega(corr_values) if include_omega else float("nan")

    total_sum = corr_values.sum()
    row_sums = corr_values.sum(axis=1)
    items = []
    for i, name in enumerate(df.columns):
        off_diagonal = row_sums[i] - corr_values[i, i]
        rest_variance = total_sum - 2 * row_sums[i] + corr_values[i, i]
        item_rest = off_diagonal / np.sqrt(rest_variance) if rest_variance > 0 else float("nan")
        sub = np.delete(np.delete(corr_values, i, axis=0), i, axis=1)
        items.append(
            ReliabilityItemStat(
                name=str(name),
                item_rest=float(item_rest),
                alpha_deleted=float(cronbach_alpha(sub)),
                omega_deleted=float(mcdonald_omega(sub)) if include_omega and len(sub) > 1 else float("nan"),
            )
        )

    scale_name = (config.scale_name or "").strip() or t("reliability.scale_default")
    return ReliabilityNumericResult(
        scale_name=scale_name,
        n_items=len(df.columns),
        n_cases=n_cases,
        alpha=float(alpha),
        omega=float(omega),
        items=items,
    )


@log_function
def recalculate_reliability_study(elements, result: ReliabilityResult, update) -> ReliabilityResult:
    """Validate the inputs, compute the numeric reliability result (Cronbach's alpha, optional
    omega, per-item stats) via compute_reliability, then build the result tables directly from it.
    The numeric result is kept on `result.numeric` for headless numeric tests, so the rendered
    tables and the tested numbers share one source. Unexpected exceptions are handled centrally by
    the panel's recalculate()."""
    config: ReliabilityStudyConfig = result.config
    result.result_elements = []
    result.warnings = []

    items = config.column_selector[0] if config.column_selector else None
    if not items or len(items) < 2:
        result.set_placeholder(t("reliability.error.min_items"))
        return result

    data = DATA_MANAGER.get_data_from_data_label(
        data_label=config.data_source,
        current_result_id=result.unique_id,
    )
    correlation_type = CORRELATION_TYPE_MAP[config.correlation_type]
    if correlation_type == CorrelationType.PEARSON:
        # Pearson treats items as an interval scale: use the ordinal FACE values (not order codes),
        # erroring on non-numeric categories and warning that ordinals were cast.
        try:
            df, cast = data.get_numeric_face_dataframe(items)
        except OrdinalCastError as error:
            return _fail(result, ordinal_cast_error_message(error.column_name))
        if cast:
            result.set_warning(ordinal_numeric_cast_warning(cast))
    else:
        # Spearman / Kendall (ranks) and polychoric / phi / tetrachoric (latent / 2x2) are true
        # ordinal estimators: feed the order codes; only coefficients are shown, never the codes.
        df = data.get_dataframe(columns=items, map_ordinal=True)
    update(15)

    numeric = compute_reliability(config, df)
    result.numeric = numeric
    if numeric.error:
        return _fail(result, numeric.error)
    update(50)

    # Immediate transpiling: build the result tables directly from the numeric result here, rather
    # than through a separate transpile step, so the rendered cells and the computed numbers share
    # one source and cannot drift.
    show_verbal = 1 if config.verbal_indicators else 0
    show_omega = bool(config.mcdonald_omega)
    alpha = numeric.alpha
    omega = numeric.omega
    level_word = t(f"reliability.interpret.{_alpha_level_key(alpha)}")
    level_word_nom = t(f"reliability.interpret_nom.{_alpha_level_key(alpha)}")
    numbering = ColumnNumbering([item.name for item in numeric.items], enabled=bool(config.number_columns))

    # ----- Reliability coefficients table (alpha, optional omega) + verbal report -----
    coef_table = HTMLTableV2(table_caption=t("reliability.caption.coefficients"))
    header = [Cell(t("reliability.col.coefficient")), Cell(t("reliability.col.value"), center=True)]
    if show_verbal:
        header.append(Cell(t("reliability.col.interpretation"), center=True))
    coef_table.add_title_row_apa(Row(header))

    n_row = [Cell(t("reliability.row.n"), push_to_left=True), Cell(str(numeric.n_cases), center=True)]
    if show_verbal:
        n_row.append(Cell("", center=True))
    coef_table.add_single_row_apa(Row(n_row))

    alpha_row = [Cell(t("reliability.caption.cronbach"), push_to_left=True), Cell(format_r_apa(alpha), center=True)]
    if show_verbal:
        alpha_row.append(Cell(level_word_nom.capitalize(), center=True))
    coef_table.add_single_row_apa(Row(alpha_row))

    report = t(
        "reliability.report.main",
        scale=numeric.scale_name,
        n=numeric.n_items,
        level=level_word,
        alpha=format_r_apa(alpha),
    )

    if show_omega:
        omega_level_nom = t(f"reliability.interpret_nom.{_alpha_level_key(omega)}")
        omega_row = [Cell(t("reliability.row.omega"), push_to_left=True), Cell(format_r_apa(omega), center=True)]
        if show_verbal:
            omega_row.append(Cell(omega_level_nom.capitalize() if not np.isnan(omega) else "—", center=True))
        coef_table.add_single_row_apa(Row(omega_row))
        # The omega coefficient is a second scale-level number: keep it out of the one-line
        # Headline, add it from "Key findings" up.
        if not np.isnan(omega) and prose_at_least(config.interpretation, ProseDetail.KEY):
            report += t("reliability.report.omega", omega=format_r_apa(omega), level=omega_level_nom)

    # Methods note (verbose only): name the inter-item coefficient the estimate was built on, since
    # it changes the numbers (e.g. polychoric vs Pearson &alpha;).
    if prose_at_least(config.interpretation, ProseDetail.FULL):
        corr_name = t(_CORR_NAME_KEY.get(correlation_type, "correlation.name.pearson"))
        report += t("reliability.report.method", corr=corr_name)

    # The interpretation column stays on "Verbal indicators"; the written report follows the
    # "Verbal report" dropdown (any enabled level prints the scale-level summary).
    if prose_enabled(config.interpretation):
        coef_table.add_text(report)
    coef_table.add_numeric_supplement(
        {
            "kind": "reliability_scale",
            "scale_name": numeric.scale_name,
            "n_items": numeric.n_items,
            "n_cases": numeric.n_cases,
            "alpha": numeric.alpha,
            "omega": numeric.omega,
        }
    )
    result.update_and_add_element(coef_table, "reliability alpha")

    # ----- If item removed table -----
    item_table = HTMLTableV2(table_caption=t("reliability.caption.item_deleted"))
    header_cells = [
        Cell(t("reliability.col.item"), push_to_left=True),
        Cell(t("reliability.col.item_total"), center=True),
        Cell(t("reliability.col.alpha_deleted"), center=True),
    ]
    if show_omega:
        header_cells.append(Cell(t("reliability.col.omega_deleted"), center=True))
    if show_verbal:
        if show_omega:
            # A separate "would removing this item raise it?" verdict for each coefficient.
            header_cells.append(Cell(t("reliability.col.alpha_improves"), center=True))
            header_cells.append(Cell(t("reliability.col.omega_improves"), center=True))
        else:
            header_cells.append(Cell(t("reliability.col.improves"), center=True))
    item_table.add_title_row_apa(Row(header_cells))

    improves = []
    for item in numeric.items:
        if _is_higher(item.alpha_deleted, alpha):
            improves.append(item.name)
        row_cells = [
            Cell(numbering.label(item.name), push_to_left=True),
            Cell(format_r_apa(item.item_rest), center=True),
            Cell(format_r_apa(item.alpha_deleted), center=True),
        ]
        if show_omega:
            row_cells.append(Cell(format_r_apa(item.omega_deleted), center=True))
        if show_verbal:
            if show_omega:
                row_cells.append(Cell(_improves_text(item.alpha_deleted, alpha), center=True))
                row_cells.append(Cell(_improves_text(item.omega_deleted, omega), center=True))
            else:
                row_cells.append(Cell(_improves_text(item.alpha_deleted, alpha), center=True))
        item_table.add_single_row_apa(Row(row_cells))

    # Item-level discussion is reserved for the extended levels: the one-line scale verdict above
    # already carries the headline, so the "if item removed" table stays silent at Headline. From
    # "Key findings" up we name items whose removal would raise the coefficient (the actionable
    # finding); only "Full" also reassures when none would and flags items that correlate weakly
    # with the scale total.
    if prose_at_least(config.interpretation, ProseDetail.KEY):
        if improves:
            improve_names = smart_comma_join([t("common.quoted", name=name) for name in improves])
            item_table.add_text(t("reliability.report.item_improve", items=improve_names))
        elif prose_at_least(config.interpretation, ProseDetail.FULL) and len(numeric.items) > 2:
            item_table.add_text(t("reliability.report.item_none"))
        # As reported, with two decimals.
        negative = [item.name for item in numeric.items if round(item.item_rest, 2) < 0]
        if negative:
            negative_names = smart_comma_join([t("common.quoted", name=name) for name in negative])
            key = "reliability.report.item_negative_one" if len(negative) == 1 else "reliability.report.item_negative"
            item_table.add_text(t(key, items=negative_names))
        if prose_at_least(config.interpretation, ProseDetail.FULL):
            weak = [item.name for item in numeric.items if 0 <= round(item.item_rest, 2) < _WEAK_ITEM_REST]
            if weak:
                weak_names = smart_comma_join([t("common.quoted", name=name) for name in weak])
                key = "reliability.report.item_weak_one" if len(weak) == 1 else "reliability.report.item_weak"
                item_table.add_text(t(key, items=weak_names))
    item_table.table_note = numbering.append_to_note(item_table.table_note or "")
    item_table.add_numeric_supplement({"kind": "reliability_items", "items": numeric.items})
    # The "if item removed" table is optional (off by default).
    if config.item_deleted_table:
        result.update_and_add_element(item_table, "reliability item_deleted")

    provided_name = (config.scale_name or "").strip()
    result.title_context = provided_name if provided_name else ", ".join(str(i)[:16] for i in items)
    update(100)
    return result
