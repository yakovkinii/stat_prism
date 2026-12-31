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
from typing import Tuple

import numpy as np
import pandas as pd
from factor_analyzer import FactorAnalyzer
from numpy.linalg import inv
from scipy.stats import chi2

from src.common.compute_cache import cached_compute
from src.common.constant import MDASH
from src.common.decorators import log_function
from src.common.qcolor import Colors
from src.common.translations import t
from src.data.data import OrdinalCastError
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.column_numbering import ColumnNumbering
from src.side_area_panel.modules.common.mathematics.correlation.correlation import calculate_correlations
from src.side_area_panel.modules.common.mathematics.correlation.matrix_smoothing import smooth_to_positive_definite
from src.side_area_panel.modules.common.mathematics.factor_direction import factor_directions
from src.side_area_panel.modules.common.prose import ProseDetail, prose_at_least, prose_enabled
from src.side_area_panel.modules.common.result.html_result import Cell, HTMLTableV2, Row
from src.side_area_panel.modules.common.result.plot_result import (
    Heatmap,
    Line,
    LinePlotConfig,
    PlotV2,
    Scatter,
    reference_line,
)
from src.side_area_panel.modules.common.utility import (
    format_p_apa,
    format_p_apa_prose,
    format_r_apa,
    format_statistic_apa,
    format_value_apa,
    indefinite_article,
    ordinal_cast_error_message,
    ordinal_numeric_cast_warning,
    smart_comma_join,
)
from src.side_area_panel.modules.common.verbal.significance import significance_verbal
from src.side_area_panel.modules.correlation.correlation_result import CorrelationType
from src.side_area_panel.modules.exploratory_factor_analysis.exploratory_factor_analysis_result import (
    ExtractionMethod,
    FactorAnalysisResult,
    RotationType,
)

# factor_analyzer rotation strings whose factors are correlated (expose phi_).
_OBLIQUE_ROTATIONS = {"promax", "oblimin", "quartimin", "geomin_obl"}

_ROTATION_MAP = {
    RotationType.VARIMAX: "varimax",
    RotationType.PROMAX: "promax",
    RotationType.OBLIMIN: "oblimin",
    RotationType.QUARTIMIN: "quartimin",
    RotationType.QUARTIMAX: "quartimax",
    RotationType.EQUAMAX: "equamax",
    RotationType.NONE: None,
}
# Principal axis has its own class below: factor_analyzer's "principal" is principal components.
_METHOD_MAP = {
    ExtractionMethod.MINRES: "minres",
    ExtractionMethod.ML: "ml",
}
# Extraction method -> its spelled-out-name key, used by the verbose report's methods note.
_EXTRACTION_KEY = {
    ExtractionMethod.MINRES: "efa.extraction.minres",
    ExtractionMethod.ML: "efa.extraction.ml",
    ExtractionMethod.PRINCIPAL: "efa.extraction.paf",
}
# Loading at or above which an item counts as saliently loading on a factor (|λ| ≈ √.10).
_SALIENT = 0.32


def _rotation_name(rotation_value):
    """The rotation without the "(obl)" mark the dropdown shows."""
    return rotation_value.split(" (")[0]


def _structure_prose(
    loadings, columns, m, rotation_value, is_oblique, phi, extraction, is_polychoric, detail, communalities=None
) -> str:
    """Describe the extracted factor solution, layered by level: the solution size and rotation at
    every level; whether the structure is clean or has cross-loading / unassigned items (*Key
    findings* up); how evenly the factors are filled (*Significant only* up); and the inter-factor
    correlation of an oblique solution plus the extraction/input methods note (*Full*)."""
    if rotation_value and rotation_value != RotationType.NONE.value:
        parts = [t("efa.report.rotation", article=indefinite_article(m), m=m, rotation=_rotation_name(rotation_value))]
    else:
        parts = [t("efa.report.rotation_none", article=indefinite_article(m), m=m)]

    abs_load = np.abs(loadings)
    cross_items, low_items = [], []
    for i, var in enumerate(columns):
        salient = [j for j in range(m) if abs_load[i, j] >= _SALIENT]
        if not salient:
            low_items.append(str(var))
        elif len(salient) >= 2:
            cross_items.append(str(var))
    if prose_at_least(detail, ProseDetail.KEY):
        if cross_items:
            cross_names = smart_comma_join([t("common.quoted", name=item) for item in cross_items])
            parts.append(t("verbal.structure.cross", items=cross_names))
        elif m > 1 and not low_items:
            parts.append(t("verbal.structure.simple"))
        if low_items:
            low_names = smart_comma_join([t("common.quoted", name=item) for item in low_items])
            parts.append(t("verbal.structure.low", items=low_names))
    if prose_at_least(detail, ProseDetail.SIGNIFICANT) and m > 1:
        # Assign each item to its strongest factor and report how full each factor is.
        primary = np.argmax(abs_load, axis=1)
        counts = [int(np.sum(primary == j)) for j in range(m)]
        key = "verbal.structure.even" if max(counts) - min(counts) <= 1 else "verbal.structure.uneven"
        parts.append(t(key, counts=", ".join(str(c) for c in counts)))
    if prose_at_least(detail, ProseDetail.FULL):
        # Heywood case: a communality above 1 (equivalently a negative uniqueness) means an improper
        # solution. Flag it in prose rather than as a banner, naming the offending item(s).
        if communalities is not None:
            heywood = [str(columns[i]) for i in range(len(columns)) if communalities[i] > 1.001]
            if heywood:
                heywood_names = smart_comma_join([t("common.quoted", name=item) for item in heywood])
                parts.append(t("efa.report.heywood", items=heywood_names))
        if is_oblique and phi is not None and m > 1:
            off_diagonal = [abs(phi[i, j]) for i in range(m) for j in range(i + 1, m)]
            if off_diagonal:
                parts.append(t("efa.report.phi", r=format_r_apa(max(off_diagonal))))
        # Methods note: the extraction method, and whether a polychoric matrix fed the extraction.
        if extraction in _EXTRACTION_KEY:
            parts.append(t("efa.report.extraction", method=t(_EXTRACTION_KEY[extraction])))
        if is_polychoric:
            parts.append(t("efa.report.polychoric"))
    return "".join(parts)


def _fail(result: FactorAnalysisResult, message: str) -> FactorAnalysisResult:
    """Show a validation message to the user and log it, then stop."""
    logging.warning("EFA: %s", message)
    result.set_error(message)
    return result


class PrincipalAxisFactorAnalyzer(FactorAnalyzer):
    """Iterated principal axis factoring, like SPSS and psych::fa(fm = "pa"): the diagonal of the
    correlation matrix holds the communalities, which start at the squared multiple correlations and
    are re-estimated from the loadings until they stop changing. Rotation, signs and the order of the
    factors come from factor_analyzer, as for the other extraction methods."""

    MAX_ITERATIONS = 1000
    TOLERANCE = 1e-8

    def _fit_factor_analysis(self, corr_mtx):
        reduced = np.array(corr_mtx, dtype=float)
        communalities = 1.0 - 1.0 / np.diag(np.linalg.pinv(reduced))
        loadings = None
        for _ in range(self.MAX_ITERATIONS):
            np.fill_diagonal(reduced, communalities)
            values, vectors = np.linalg.eigh(reduced)
            leading = np.argsort(values)[::-1][: self.n_factors]
            loadings = vectors[:, leading] * np.sqrt(np.clip(values[leading], 0.0, None))
            previous, communalities = communalities, np.sum(loadings**2, axis=1)
            if np.max(np.abs(communalities - previous)) < self.TOLERANCE:
                break
        return loadings


def _polychoric_matrix(df) -> np.ndarray:
    """Symmetric polychoric (tetrachoric for binary items) correlation matrix, estimated by the
    in-house pairwise routine, mirrored into a full matrix with a unit diagonal, and smoothed to
    positive-definite via the shared helper -- the same construction (and the same smoothing) the
    Reliability and CFA modules use, so a non-positive-definite pairwise matrix does not distort the
    eigenvalues, KMO/Bartlett or the extraction."""
    lower, _, _ = calculate_correlations(df, CorrelationType.POLYCHORIC)
    arr = lower.to_numpy(dtype=float)
    arr = np.where(np.isnan(arr), arr.T, arr)  # mirror the filled lower triangle
    np.fill_diagonal(arr, 1.0)
    return smooth_to_positive_definite(arr)


# From this many respondents on, parallel analysis draws the random correlation matrices directly.
_DIRECT_DRAW_FROM = 3000


def _random_correlation_eigenvalues(rng, n_obs, n_vars) -> np.ndarray:
    """Eigenvalues (largest first) of the correlation matrix of uncorrelated normal data. For a large
    sample its covariance matrix is drawn from its exact distribution (Wishart, by the Bartlett
    decomposition) instead of drawing every single answer, which would take many seconds."""
    if n_obs < max(_DIRECT_DRAW_FROM, n_vars + 2):
        random_corr = np.corrcoef(rng.standard_normal((n_obs, n_vars)), rowvar=False)
    else:
        factor = np.tril(rng.standard_normal((n_vars, n_vars)), -1)
        factor[np.diag_indices(n_vars)] = np.sqrt(rng.chisquare(n_obs - 1 - np.arange(n_vars)))
        factor /= np.linalg.norm(factor, axis=1, keepdims=True)
        random_corr = factor @ factor.T
    return np.sort(np.linalg.eigvalsh(random_corr))[::-1]


@cached_compute
def parallel_analysis_count(observed_eigenvalues, n_obs, n_vars, n_iter=500, percentile=95, seed=0):
    """Horn's parallel analysis: the suggested number of factors is the count of leading observed
    eigenvalues that exceed the given percentile (default 95th) of the eigenvalues obtained from
    random, uncorrelated normal data of the same n x p size. Fixed seed -> reproducible and
    memoized, so it is not recomputed on cosmetic re-renders. Comparison is against random Pearson
    correlation-matrix eigenvalues (the classic Horn reference)."""
    rng = np.random.default_rng(seed)
    random_eigenvalues = np.empty((n_iter, n_vars))
    for i in range(n_iter):
        random_eigenvalues[i] = _random_correlation_eigenvalues(rng, n_obs, n_vars)
    threshold = np.percentile(random_eigenvalues, percentile, axis=0)
    observed = np.sort(np.asarray(observed_eigenvalues, dtype=float))[::-1]
    count = 0
    for k in range(min(len(observed), n_vars)):
        if observed[k] > threshold[k]:
            count += 1
        else:
            break
    return int(count)


def _resolve_factor_names(raw: str, m: int) -> list:
    """Factor labels for the tables/heatmap. Uses the user's comma-separated names where
    given, filling any gap (or a blank entry) with the default ``F1``, ``F2`` … so there is
    always exactly one label per factor. Extra names beyond ``m`` are ignored."""
    provided = [part.strip() for part in (raw or "").split(",")]
    names = []
    for i in range(m):
        custom = provided[i] if i < len(provided) else ""
        names.append(custom if custom else f"F{i + 1}")
    return names


def _kmo_bartlett(R: np.ndarray, n_samples: int) -> Tuple[float, np.ndarray, float, float, int]:
    """Kaiser-Meyer-Olkin sampling adequacy (overall + per-variable MSA) and Bartlett's
    test of sphericity."""
    p = R.shape[0]
    dof = p * (p - 1) // 2
    if np.linalg.matrix_rank(R, hermitian=True) < p:  # redundant variables or too few rows: undefined
        return np.nan, np.full(p, np.nan), np.nan, np.nan, dof
    invR = inv(R)
    partial = -invR / np.sqrt(np.outer(np.diag(invR), np.diag(invR)))
    np.fill_diagonal(partial, 0.0)
    r2 = R**2
    np.fill_diagonal(r2, 0.0)
    p2 = partial**2
    kmo_num = np.sum(r2)
    kmo_den = kmo_num + np.sum(p2)
    kmo_overall = kmo_num / kmo_den if kmo_den != 0 else np.nan
    msa = 1.0 - (np.sum(p2, axis=0) / (np.sum(p2, axis=0) + np.sum(r2, axis=0)))

    # The logarithm directly: the determinant of many variables is too small for a number.
    chi2_stat = -(n_samples - 1 - (2 * p + 5) / 6) * np.linalg.slogdet(R)[1]
    p_value = 1 - chi2.cdf(chi2_stat, dof)
    return kmo_overall, msa, chi2_stat, p_value, dof


def _kmo_label(kmo: float) -> str:
    if np.isnan(kmo):
        return MDASH
    if kmo >= 0.9:
        key = "marvelous"
    elif kmo >= 0.8:
        key = "meritorious"
    elif kmo >= 0.7:
        key = "middling"
    elif kmo >= 0.6:
        key = "mediocre"
    elif kmo >= 0.5:
        key = "miserable"
    else:
        key = "unacceptable"
    return t(f"efa.kmo.{key}")


@log_function
def recalculate_factor_analysis_study(elements, result: FactorAnalysisResult, update) -> FactorAnalysisResult:
    """Validate inputs, then run EFA: sampling-adequacy diagnostics, eigenvalues + scree
    plot, factor loadings (with communalities/uniquenesses) and a loadings heatmap, plus
    factor correlations and a structure matrix for oblique rotations. Unexpected
    exceptions are handled centrally by the panel's recalculate()."""
    cfg = result.config
    result.result_elements = []
    result.warnings = []
    result.efa_loadings = result.efa_columns = None  # until this run has a solution

    # Migrate removed/unknown rotations (e.g. "oblimax", dropped because factor_analyzer and GPArotation
    # disagree on it) to no rotation, so old saves keep opening instead of erroring on RotationType().
    if cfg.rotation not in {rotation.value for rotation in RotationType}:
        cfg.rotation = RotationType.NONE.value

    selected = cfg.column_selector[0] if cfg.column_selector else None
    if not selected or len(selected) < 2:
        result.set_placeholder(t("efa.error.min_variables"))
        return result

    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    # Polychoric extraction is a true-ordinal estimator (uses the order codes, no warning); every
    # other correlation treats the items numerically, so ordinals are used via their face values
    # (error on non-numeric categories, warn that they were cast).
    is_polychoric = (cfg.correlation_method or "Pearson") == "Polychoric"
    if is_polychoric:
        df = data.get_dataframe(columns=selected, map_ordinal=True)
    else:
        try:
            df, cast = data.get_numeric_face_dataframe(selected)
        except OrdinalCastError as error:
            return _fail(result, ordinal_cast_error_message(error.column_name))
        if cast:
            result.set_warning(ordinal_numeric_cast_warning(cast))
    df = df.select_dtypes(include=[np.number]).astype(float).dropna(axis=0)
    n_rows, n_cols = df.shape
    if n_rows < 5 or n_cols < 2:
        return _fail(result, t("efa.error.insufficient"))
    constant = [column for column in df.columns if df[column].nunique() < 2]
    if constant:
        return _fail(result, t("efa.error.constant", columns=", ".join(constant)))

    x = df.values
    columns = list(df.columns)
    numbering = ColumnNumbering(columns, enabled=bool(cfg.number_columns))

    # Inter-item correlation drives KMO/Bartlett, the eigenvalues, and (in polychoric mode) the
    # extraction itself. Pearson uses the raw data; Polychoric feeds the in-house matrix.
    if is_polychoric:
        correlation = _polychoric_matrix(df)
        if not np.all(np.isfinite(correlation)):
            return _fail(result, t("efa.error.polychoric_failed"))
    else:
        correlation = np.corrcoef(x, rowvar=False)

    # ----- Suggested number of factors (Kaiser + parallel analysis) -----
    # Shown first so the retention guidance is up front. Kaiser = eigenvalues > 1 (over-extracts);
    # parallel analysis compares each observed eigenvalue with the 95th percentile of random-data
    # eigenvalues (the modern, less biased criterion). The scree plot below supports the judgement.
    eigenvalues = np.sort(np.linalg.eigh(correlation)[0])[::-1]
    n_kaiser = int(np.sum(eigenvalues > 1))
    n_parallel = parallel_analysis_count(eigenvalues, n_rows, n_cols)

    # Resolve the number of factors to extract from the chosen mode. The two data-driven criteria
    # use the counts just computed (clamped to a valid 1..n_cols range); Manual uses the spin, and
    # over-asking there is a hard error (the user set it explicitly).
    mode = getattr(cfg, "factor_count_mode", "Manual")
    if mode == "Kaiser-Guttman":
        m = max(1, min(n_kaiser, n_cols))
    elif mode == "Parallel analysis":
        m = max(1, min(n_parallel, n_cols))
    else:
        m = cfg.n_factors
        if m > n_cols:
            return _fail(result, t("efa.error.too_many_factors", m=m, n=n_cols))
    if (mode, n_kaiser) == ("Kaiser-Guttman", 0) or (mode, n_parallel) == ("Parallel analysis", 0):
        result.set_note(t("efa.note.no_factors"))
    factor_names = _resolve_factor_names(getattr(cfg, "factor_names", None), m)

    suggest_table = HTMLTableV2(table_caption=t("efa.caption.suggested"))
    suggest_table.add_title_row_apa(Row([Cell(t("efa.col.criterion")), Cell(t("efa.col.suggested"), center=True)]))
    suggest_table.add_single_row_apa(
        Row([Cell(t("efa.row.kaiser"), push_to_left=True), Cell(str(n_kaiser), center=True)])
    )
    suggest_table.add_single_row_apa(
        Row([Cell(t("efa.row.parallel"), push_to_left=True), Cell(str(n_parallel), center=True)])
    )
    if prose_at_least(cfg.interpretation, ProseDetail.KEY):
        key = "efa.report.suggested" if cfg.plots else "efa.report.suggested_no_plot"
        suggest_table.add_text(t(key, kaiser=n_kaiser, parallel=n_parallel))
    result.update_and_add_element(suggest_table, "efa suggested")

    # ----- Sampling adequacy (KMO + Bartlett) -----
    kmo_overall, msa, bart_chi2, bart_p, bart_df = _kmo_bartlett(correlation, n_rows)

    show_verbal = bool(cfg.verbal_indicators)

    def _diag_row(name, value, interpretation, header=False):
        # With verbal indicators on, tack a plain-language cell onto the KMO/Bartlett rows.
        cells = [Cell(name, push_to_left=not header), Cell(value, center=True)]
        return Row(cells + [Cell(interpretation, center=True)]) if show_verbal else Row(cells)

    bart_word = significance_verbal(bart_p)
    diag_table = HTMLTableV2(table_caption=t("efa.caption.kmo"))
    diag_table.add_title_row_apa(
        _diag_row(t("cfa.col.index"), t("cfa.col.value"), t("cfa.col.interpretation"), header=True)
    )
    diag_table.add_single_row_apa(_diag_row(t("efa.row.kmo"), format_r_apa(kmo_overall), _kmo_label(kmo_overall)))
    # Per-item MSA rows are optional (this table gets long with many items) -- off by default.
    if cfg.show_item_msa:
        for name, val in zip(columns, msa):
            diag_table.add_single_row_apa(
                _diag_row(t("efa.row.msa", name=numbering.label(name)), format_r_apa(val), _kmo_label(val))
            )
    diag_table.add_single_row_apa(_diag_row(t("efa.row.bartlett"), format_statistic_apa(bart_chi2), "—"))
    diag_table.add_single_row_apa(_diag_row(t("efa.row.df"), str(bart_df), "—"))
    diag_table.add_single_row_apa(_diag_row(t("common.p_value"), format_p_apa(bart_p), bart_word))
    # Sampling-adequacy prose is an assumption check, so it stays out of the one-line Headline: the
    # KMO verdict appears from "Key findings" up and the fuller Bartlett test from "Significant only".
    diag_parts = []
    is_assessed = np.isfinite(kmo_overall)
    if prose_at_least(cfg.interpretation, ProseDetail.KEY) and not is_assessed:
        diag_parts.append(t("efa.report.kmo_none"))
    elif prose_at_least(cfg.interpretation, ProseDetail.KEY):
        diag_parts.append(t("efa.report.kmo", label=_kmo_label(kmo_overall), kmo=format_r_apa(kmo_overall)))
    if prose_at_least(cfg.interpretation, ProseDetail.SIGNIFICANT) and is_assessed:
        bartlett_key = "efa.report.bartlett_sig" if bart_p < 0.05 else "efa.report.bartlett_ns"
        diag_parts.append(
            t(bartlett_key, df=bart_df, chi2=format_statistic_apa(bart_chi2), p=format_p_apa_prose(bart_p))
        )
    if diag_parts:
        diag_table.add_text("".join(diag_parts))
    diag_table.table_note = numbering.append_to_note(diag_table.table_note or "")
    diag_table.add_numeric_supplement(
        {
            "kind": "efa_diagnostics",
            "kmo": float(kmo_overall),
            "msa": {str(name): float(val) for name, val in zip(columns, msa)},
            "bartlett_chi2": float(bart_chi2),
            "bartlett_df": int(bart_df),
            "bartlett_p": float(bart_p),
        }
    )
    result.update_and_add_element(diag_table, "efa diagnostics")
    update(30)

    # ----- Eigenvalues + scree plot ----- (eigenvalues / n_kaiser computed above for the suggestion table)
    variance_pct = eigenvalues / np.sum(eigenvalues) * 100.0
    cumulative_pct = np.cumsum(variance_pct)

    # The eigenvalues table is optional (long with many items) -- off by default. The eigenvalues
    # themselves are still computed above for the scree plot and the Kaiser count.
    if cfg.show_eigenvalues:
        eig_table = HTMLTableV2(table_caption=t("efa.caption.eigen"))
        eig_table.add_title_row_apa(
            Row(
                [
                    Cell(t("efa.col.component")),
                    Cell(t("efa.col.eigenvalue"), center=True),
                    Cell(t("efa.col.variance_pct"), center=True),
                    Cell(t("efa.col.cumulative"), center=True),
                ]
            )
        )
        for i, (ev, pct, cum) in enumerate(zip(eigenvalues, variance_pct, cumulative_pct), 1):
            eig_table.add_single_row_apa(
                Row(
                    [
                        Cell(str(i)),
                        Cell(format_statistic_apa(ev), center=True),
                        Cell(format_value_apa(pct, 1), center=True),
                        Cell(format_value_apa(cum, 1), center=True),
                    ]
                )
            )
        if prose_at_least(cfg.interpretation, ProseDetail.KEY):
            eig_table.add_text(t("efa.report.kaiser", n=n_kaiser) if n_kaiser > 0 else t("efa.report.kaiser_none"))
        eig_table.add_numeric_supplement(
            {
                "kind": "efa_eigenvalues",
                "eigenvalues": [float(v) for v in eigenvalues],
                "variance_pct": [float(v) for v in variance_pct],
                "cumulative_pct": [float(v) for v in cumulative_pct],
                "n_kaiser": int(n_kaiser),
            }
        )
        result.update_and_add_element(eig_table, "efa eigenvalues")

    if cfg.plots:
        colors = Colors()
        component_axis = np.arange(1, len(eigenvalues) + 1)
        scree_color = colors.get_color_list()
        scree_items = [
            Line(
                x=component_axis,
                y=eigenvalues,
                label=t("efa.col.eigenvalue"),
                legend_string=t("efa.col.eigenvalue"),
                config=LinePlotConfig(color=scree_color),
            ),
            Scatter(x=component_axis, y=eigenvalues, label=t("efa.col.eigenvalue")),
            reference_line(
                np.array([1, len(eigenvalues)]),
                np.array([1.0, 1.0]),
                label=t("efa.plot.kaiser_line"),
                legend_string=t("efa.plot.kaiser_line"),
                classic_color_index=1,
            ),
        ]
        result.update_and_add_element(
            PlotV2(
                items=scree_items,
                title=t("efa.plot.scree"),
                plot_title=t("efa.plot.scree"),
                x_axis_title=t("efa.col.component"),
                y_axis_title=t("efa.col.eigenvalue"),
            ),
            "efa scree",
        )

    # ----- Extraction + rotation -----
    rotation = _ROTATION_MAP[RotationType(cfg.rotation)] if m > 1 else None
    extraction = ExtractionMethod(cfg.method)
    is_principal_axis = extraction == ExtractionMethod.PRINCIPAL
    analyzer_class = PrincipalAxisFactorAnalyzer if is_principal_axis else FactorAnalyzer
    rotation_kwargs = {"normalize": bool(cfg.kaiser_normalization)}
    # In polychoric mode the extraction runs on the pre-computed correlation matrix (n is not
    # needed for the loadings); otherwise factor_analyzer works from the raw data.
    fa = analyzer_class(
        n_factors=m,
        method=_METHOD_MAP.get(extraction, "minres"),
        rotation=rotation,
        use_smc=True,
        is_corr_matrix=is_polychoric,
        rotation_kwargs=rotation_kwargs,
    )
    try:
        fa.fit(correlation if is_polychoric else x)
    except np.linalg.LinAlgError:
        return _fail(result, t("efa.error.singular"))
    update(70)
    directions = factor_directions(fa.loadings_)
    loadings = fa.loadings_ * directions
    is_oblique = rotation in _OBLIQUE_ROTATIONS and getattr(fa, "phi_", None) is not None
    # factor_analyzer sorts the factors of the loadings and the structure matrix by variance but leaves
    # phi_ in the old order. As structure = loadings @ phi, the two matrices give phi in the right order.
    structure = fa.structure_ * directions if is_oblique else loadings
    phi = np.linalg.lstsq(loadings, structure, rcond=None)[0] if is_oblique else np.eye(m)
    np.fill_diagonal(phi, 1.0)  # also for a factor without loadings
    # With correlated factors the squared loadings alone are not the explained variance of an item.
    communalities = np.sum(loadings * structure, axis=1)
    uniquenesses = 1.0 - communalities

    # Stored for the "Create CFA" button: item loadings (items x factors), item names, and whether
    # the rotation is oblique (-> allow factor correlation in the derived CFA).
    result.efa_loadings = loadings.tolist()
    result.efa_columns = list(columns)
    result.efa_is_oblique = bool(is_oblique)

    display_order = list(range(len(columns)))
    if getattr(cfg, "sort_by_factor_loadings", False):
        display_order.sort(key=lambda i: (int(np.argmax(np.abs(loadings[i]))), -float(np.max(np.abs(loadings[i]))), i))

    # ----- Factor loadings table -----
    # Show the rotation in the caption only when one is applied (no "(none)").
    applied_rotation = cfg.rotation if m > 1 else RotationType.NONE.value  # one factor cannot be rotated
    if applied_rotation != RotationType.NONE.value:
        loadings_caption = t("efa.caption.loadings", rotation=_rotation_name(applied_rotation))
    else:
        loadings_caption = t("efa.caption.loadings_plain")
    load_table = HTMLTableV2(table_caption=loadings_caption)
    load_header = (
        [Cell(t("efa.col.variable"))]
        + [Cell(name, center=True) for name in factor_names]
        + [Cell(t("efa.col.communality"), center=True), Cell(t("efa.col.uniqueness"), center=True)]
    )
    load_table.add_title_row_apa(Row(load_header))
    for idx in display_order:
        var = columns[idx]
        row = [Cell(numbering.label(var), push_to_left=True)]
        row += [Cell(format_r_apa(loadings[idx, j]), center=True) for j in range(m)]
        row += [
            Cell(format_r_apa(communalities[idx]), center=True),
            Cell(format_r_apa(uniquenesses[idx]), center=True),
        ]
        load_table.add_single_row_apa(Row(row))
    if prose_enabled(cfg.interpretation):
        structure_text = _structure_prose(
            loadings,
            columns,
            m,
            applied_rotation,
            is_oblique,
            phi,
            ExtractionMethod(cfg.method),
            is_polychoric,
            cfg.interpretation,
            communalities,
        )
        structure_text and load_table.add_text(structure_text)
    load_table.table_note = numbering.append_to_note(load_table.table_note or "")
    # Loadings stored in original variable order (display_order only affects the printed rows), so a
    # trusted psych::fa run can be aligned to it. Sign/column order are canonicalised at comparison.
    load_table.add_numeric_supplement(
        {
            "kind": "efa_loadings",
            "columns": [str(c) for c in columns],
            "loadings": [[float(loadings[i, j]) for j in range(m)] for i in range(len(columns))],
            "communalities": [float(v) for v in communalities],
            "uniquenesses": [float(v) for v in uniquenesses],
        }
    )
    result.update_and_add_element(load_table, "efa loadings")

    # ----- Loadings heatmap -----
    if cfg.plots:
        loadings_df = pd.DataFrame(
            loadings[display_order, :],
            index=[columns[i] for i in display_order],
            columns=factor_names,
        )
        result.update_and_add_element(
            PlotV2(
                items=[Heatmap(df=loadings_df, p=None, label=t("efa.plot.loadings"))],
                title=t("efa.plot.loadings"),
                plot_title=t("efa.plot.loadings"),
                x_axis_title=t("efa.plot.factors"),
                y_axis_title=t("efa.plot.variables"),
            ),
            "efa loadings heatmap",
        )

    # ----- Oblique-only: factor correlations + structure matrix -----
    if is_oblique:
        phi_table = HTMLTableV2(table_caption=t("efa.caption.phi"))
        phi_table.add_title_row_apa(Row([Cell()] + [Cell(name, center=True) for name in factor_names]))
        for i in range(m):
            phi_table.add_single_row_apa(
                Row(
                    [Cell(factor_names[i], push_to_left=True)]
                    + [Cell(format_r_apa(phi[i, j]), center=True) for j in range(m)]
                )
            )
        phi_table.add_numeric_supplement(
            {"kind": "efa_phi", "phi": [[float(phi[i, j]) for j in range(m)] for i in range(m)]}
        )
        result.update_and_add_element(phi_table, "efa phi")

        struct_table = HTMLTableV2(table_caption=t("efa.caption.structure"))
        struct_table.add_title_row_apa(
            Row([Cell(t("efa.col.variable"))] + [Cell(name, center=True) for name in factor_names])
        )
        for idx, var in enumerate(columns):
            struct_table.add_single_row_apa(
                Row(
                    [Cell(numbering.label(var), push_to_left=True)]
                    + [Cell(format_r_apa(structure[idx, j]), center=True) for j in range(m)]
                )
            )
        struct_table.table_note = numbering.append_to_note(struct_table.table_note or "")
        struct_table.add_numeric_supplement(
            {
                "kind": "efa_structure",
                "columns": [str(c) for c in columns],
                "structure": [[float(structure[idx, j]) for j in range(m)] for idx in range(len(columns))],
            }
        )
        result.update_and_add_element(struct_table, "efa structure")

    result.title_context = f"{m} factors, {cfg.rotation}"
    update(100)
    return result
