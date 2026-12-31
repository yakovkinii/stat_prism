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
from scipy.stats import norm

from src.common.decorators import log_function
from src.common.translations import t
from src.data.data import OrdinalCastError
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.iispwac.iispwac_path_builder import resolve_factor_labels
from src.side_area_panel.modules.common.column_numbering import ColumnNumbering
from src.side_area_panel.modules.common.prose import ProseDetail, prose_at_least, prose_enabled
from src.side_area_panel.modules.common.result.html_result import Cell, HTMLTableV2, Row
from src.side_area_panel.modules.common.result.plot_result import (
    FactorDiagram,
    FactorDiagramConfig,
    Heatmap,
    PlotV2,
    factor_diagram_font_defaults,
)
from src.side_area_panel.modules.common.utility import (
    format_p_apa,
    format_p_apa_prose,
    format_r_apa,
    format_statistic_apa,
    get_stars,
    ordinal_cast_error_message,
    ordinal_numeric_cast_warning,
    smart_comma_join,
)
from src.side_area_panel.modules.confirmatory_factor_analysis.cfa_semopy import (
    OBJECTIVE_DWLS,
    OBJECTIVE_ML,
    OBJECTIVE_ULS,
    CFASemopyEstimator,
)
from src.side_area_panel.modules.confirmatory_factor_analysis.confirmatory_factor_analysis_result import (
    CFAResult,
    CFAStudyConfig,
)

# Residual-correlation level at which a cross-loading is hinted (see _add_modification_hints).
_MOD_HINT_THRESHOLD = 0.10
# Only the strongest modification suggestions are worth acting on; show at most this many.
_MAX_SUGGESTIONS = 6
# Estimator value (stored on the config) -> translation-key suffix for its spelled-out name.
_ESTIMATOR_KEY = {OBJECTIVE_ML: "ml", OBJECTIVE_DWLS: "dwls", OBJECTIVE_ULS: "uls"}


def _fail(result: CFAResult, message: str) -> CFAResult:
    """Show a validation message to the user and log it, then stop."""
    logging.warning("CFA: %s", message)
    result.set_error(message)
    return result


def _fit_cfa(cfg, structure, values, columns):
    """Estimate the CFA with the semopy backend (ML or DWLS, plus the optional second-order factor)."""
    estimator = CFASemopyEstimator(
        structure=structure,
        allow_factor_correlation=cfg.allow_factor_correlation,
        objective=getattr(cfg, "estimator", None) or OBJECTIVE_ML,
        second_order=bool(getattr(cfg, "second_order", False)),
        residual_correlations=getattr(cfg, "residual_correlations", None),
    )
    return estimator.fit(values, var_names=columns)


def _is_nan(value) -> bool:
    return value is None or (isinstance(value, float) and not np.isfinite(value))


def _supp_float(value):
    """Supplement-friendly float: None for a missing/NaN value, else a plain float."""
    return None if _is_nan(value) else float(value)


def _fmt(value, decimals: int = 2) -> str:
    return "—" if _is_nan(value) else format_statistic_apa(value, decimals)


def _fmt_df(value) -> str:
    """Degrees of freedom: shown as an integer for the usual (ML) case, but the Satorra-Bentler
    (DWLS) rescaling makes df fractional, so keep one decimal when it is not whole."""
    if _is_nan(value):
        return "—"
    if abs(value - round(value)) < 1e-6:
        return str(int(round(value)))
    return f"{value:.1f}"


def _interpretation_key(name: str, value) -> str:
    """Fit-index quality label key (or None for raw statistics like χ²/df)."""
    if _is_nan(value):
        return None
    if name == "RMSEA":
        if value < 0.05:
            return "good"
        if value < 0.08:
            return "acceptable"
        if value < 0.10:
            return "mediocre"
        return "poor"
    if name in ("CFI", "TLI"):
        if value >= 0.95:
            return "excellent"
        if value >= 0.90:
            return "acceptable"
        return "poor"
    if name == "SRMR":
        return "good" if value <= 0.08 else "poor"
    if name == "p":  # exact-fit chi-square test
        return "good" if value >= 0.05 else "poor"
    return None


def _label(name: str, value) -> str:
    key = _interpretation_key(name, value)
    return t(f"cfa.fit.{key}") if key else "—"


def _fit_verdict(fit: dict) -> str:
    """One-word global-fit verdict (good / adequate / poor) from the approximate-fit indices."""
    good = {"good", "acceptable", "excellent"}
    labels = [_interpretation_key(name, fit[name]) for name in ("RMSEA", "CFI", "TLI", "SRMR")]
    labels = [label for label in labels if label]
    if not labels:
        return "adequate"
    n_good = sum(1 for label in labels if label in good)
    if n_good == len(labels):
        return "good"
    if n_good * 2 >= len(labels):
        return "adequate"
    return "poor"


def _fit_prose(fit: dict, converged: bool, detail, estimator: str) -> str:
    """Layered fit description: a one-line verdict at every level, the exact-fit test and the full
    index line from *Significant only* up, and the estimator from *Full*."""
    parts = []
    if not converged:
        parts.append(t("cfa.report.not_converged"))
    cfi, rmsea = fit["CFI"], fit["RMSEA"]
    if fit["df"] == 0:
        parts.append(t("cfa.report.just_identified"))
    elif not _is_nan(cfi) and not _is_nan(rmsea):
        parts.append(
            t(
                "cfa.report.headline",
                verdict=t(f"cfa.verdict.{_fit_verdict(fit)}"),
                cfi=format_r_apa(cfi, 3),
                rmsea=format_r_apa(rmsea, 3),
            )
        )
    else:
        parts.append(t("cfa.report.headline_plain"))
    if prose_at_least(detail, ProseDetail.SIGNIFICANT) and fit["df"] != 0:
        chi2, df, p = fit["Chi-square"], fit["df"], fit["p-value"]
        if not _is_nan(p):
            key = "cfa.report.chi2_good" if p >= 0.05 else "cfa.report.chi2_poor"
            parts.append(t(key, df=_fmt_df(df), chi2=_fmt(chi2), p=format_p_apa_prose(p)))
        parts.append(
            t(
                "cfa.report.indices",
                rmsea=format_r_apa(fit["RMSEA"], 3),
                rmsea_label=_label("RMSEA", fit["RMSEA"]),
                cfi=format_r_apa(fit["CFI"], 3),
                cfi_label=_label("CFI", fit["CFI"]),
                tli=format_r_apa(fit["TLI"], 3),
                tli_label=_label("TLI", fit["TLI"]),
                srmr=format_r_apa(fit["SRMR"], 3),
                srmr_label=_label("SRMR", fit["SRMR"]),
            )
        )
    if prose_at_least(detail, ProseDetail.FULL):
        parts.append(t("cfa.report.estimator", estimator=t(f"cfa.estimator.{_ESTIMATOR_KEY.get(estimator, 'ml')}")))
    return "".join(parts)


def _structure_prose(cfg, base_structure, phi, n_factors: int, detail, has_second_order: bool) -> str:
    """Describe the factor structure, layered by level: whether the structure is clean or has
    cross-loadings (*Key findings* up), the model spec and inter-factor correlation (*Significant
    only* up), and how evenly the factors are filled plus any applied modifications (*Full*)."""
    parts = []
    # Mirror recalculate_cfa_study's defensive read of cross_loadings: entries may be malformed.
    cross_items = []
    for pair in cfg.cross_loadings or []:
        try:
            cross_items.append(str(pair[0]))
        except (TypeError, IndexError):
            continue
    cross_items = list(dict.fromkeys(cross_items))
    if prose_at_least(detail, ProseDetail.SIGNIFICANT):
        n_items = len({var for factor_vars in base_structure for var in factor_vars})
        parts.append(t("verbal.structure.spec", k=n_factors, n=n_items))
    if prose_at_least(detail, ProseDetail.KEY) and (cross_items or n_factors > 1):
        parts.append(
            t("verbal.structure.cross", items=smart_comma_join([t("common.quoted", name=item) for item in cross_items]))
            if cross_items
            else t("verbal.structure.simple")
        )
    oblique = cfg.allow_factor_correlation and n_factors > 1 and phi is not None
    if prose_at_least(detail, ProseDetail.SIGNIFICANT) and oblique:
        off_diagonal = [
            abs(phi[i, j]) for i in range(n_factors) for j in range(i + 1, n_factors) if not _is_nan(phi[i, j])
        ]
        if off_diagonal:
            parts.append(t("cfa.report.phi", r=format_r_apa(max(off_diagonal))))
    if prose_at_least(detail, ProseDetail.FULL):
        counts = [len(factor_vars) for factor_vars in base_structure]
        if len(counts) > 1:  # "evenly filled" is only meaningful with more than one factor
            key = "verbal.structure.even" if max(counts) - min(counts) <= 1 else "verbal.structure.uneven"
            parts.append(t(key, counts=", ".join(str(c) for c in counts)))
        if cfg.residual_correlations:
            parts.append(t("cfa.report.residuals_applied", n=len(cfg.residual_correlations)))
        if getattr(cfg, "second_order", False):
            parts.append(t("cfa.report.second_order" if has_second_order else "cfa.report.second_order_needs"))
    return "".join(parts)


@log_function
def recalculate_cfa_study(elements, result: CFAResult, update) -> CFAResult:
    """Validate the user's factor structure, fit the CFA by ML, and report fit indices,
    standardised loadings (+ heatmap) and, for oblique models, factor correlations.
    Unexpected exceptions are handled centrally by the panel's recalculate()."""
    cfg: CFAStudyConfig = result.config
    result.result_elements = []
    result.reversed_items = []

    structure = cfg.column_selector or []
    if not any(structure):
        result.set_placeholder(t("cfa.error.min_per_factor"))
        return result
    # Identification: every factor needs at least two assigned variables.
    if not structure or any(len(factor_vars) < 2 for factor_vars in structure):
        return _fail(result, t("cfa.error.min_per_factor"))

    n_factors = len(structure)
    # Apply the cross-loadings the user ticked in "Apply cross-loadings": add each item to the
    # extra factor so it loads on both. Work on a copy so the base structure is untouched.
    structure = [list(factor_vars) for factor_vars in structure]
    for pair in cfg.cross_loadings or []:
        try:
            item, fi = pair[0], int(pair[1])
        except (TypeError, ValueError, IndexError):
            continue
        if 0 <= fi < n_factors and item not in structure[fi]:
            structure[fi].append(item)

    all_vars = [var for factor_vars in structure for var in factor_vars]
    unique_vars = list(dict.fromkeys(all_vars))  # a variable may cross-load on >1 factor

    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    result.warnings = []
    # The polychoric ULS estimator is the true-ordinal one: it works on the ordinal order codes.
    # ML and DWLS treat the items numerically, so ordinals are used via their face values (error on a
    # non-numeric category, warn that they were cast).
    is_ordinal_estimator = (getattr(cfg, "estimator", None) or OBJECTIVE_ML) == OBJECTIVE_ULS
    if is_ordinal_estimator:
        df = data.get_dataframe(columns=unique_vars, map_ordinal=True)
    else:
        try:
            df, cast = data.get_numeric_face_dataframe(unique_vars)
        except OrdinalCastError as error:
            return _fail(result, ordinal_cast_error_message(error.column_name))
        if cast:
            result.set_warning(ordinal_numeric_cast_warning(cast))
    df = df.select_dtypes(include=[np.number]).astype(float).dropna(axis=0)
    if df.shape[1] < 2 or any(len([v for v in fv if v in df.columns]) < 2 for fv in structure):
        return _fail(result, t("cfa.error.min_per_factor"))

    constant = [column for column in df.columns if df[column].nunique() < 2]
    if len(df) and constant:
        return _fail(result, t("efa.error.constant", columns=", ".join(constant)))

    verbal = bool(cfg.verbal_indicators)
    columns = list(df.columns)
    factor_names = resolve_factor_labels(cfg.factor_names, n_factors)
    numbering = ColumnNumbering(columns, enabled=bool(cfg.number_columns))

    update(15)
    try:
        cfa_result = _fit_cfa(cfg, structure, df.values, columns)
    except Exception as e:  # surfaced as a clean validation message
        return _fail(result, t("cfa.error.fit_failed", error=str(e)))
    update(75)

    loadings = cfa_result.std_loadings_
    result.reversed_items = [
        [item for item in items if item in columns and loadings[columns.index(item), fi] < 0]
        for fi, items in enumerate(structure)
    ]
    phi = cfa_result.phi_
    fit = dict(cfa_result.fit_indices_)
    if fit["df"] < 0:
        return _fail(result, t("cfa.error.not_identified"))
    if fit["df"] == 0:  # perfect by construction, so there is nothing to judge
        fit.update({"p-value": np.nan, "RMSEA": np.nan, "CFI": np.nan, "TLI": np.nan, "SRMR": np.nan})

    # ----- Model fit indices table + prose -----
    fit_table = HTMLTableV2(table_caption=t("cfa.caption.fit"))
    fit_header = [Cell(t("cfa.col.index")), Cell(t("cfa.col.value"), center=True)]
    if verbal:
        fit_header.append(Cell(t("cfa.col.interpretation"), center=True))
    fit_table.add_title_row_apa(Row(fit_header))

    rows = [
        ("χ²", _fmt(fit["Chi-square"]), None),
        ("df", _fmt_df(fit["df"]), None),
        (t("common.p_value"), format_p_apa(fit["p-value"]), _interpretation_key("p", fit["p-value"])),
        ("RMSEA", format_r_apa(fit["RMSEA"], 3), _interpretation_key("RMSEA", fit["RMSEA"])),
        ("CFI", format_r_apa(fit["CFI"], 3), _interpretation_key("CFI", fit["CFI"])),
        ("TLI", format_r_apa(fit["TLI"], 3), _interpretation_key("TLI", fit["TLI"])),
        ("SRMR", format_r_apa(fit["SRMR"], 3), _interpretation_key("SRMR", fit["SRMR"])),
    ]
    for label, value_str, interp_key in rows:
        cells = [Cell(label, push_to_left=True), Cell(value_str, center=True)]
        if verbal:
            cells.append(Cell(t(f"cfa.fit.{interp_key}") if interp_key else "—", center=True))
        fit_table.add_single_row_apa(Row(cells))
    estimator_value = getattr(cfg, "estimator", None) or OBJECTIVE_ML
    prose_enabled(cfg.interpretation) and fit_table.add_text(
        _fit_prose(fit, cfa_result.converged_, cfg.interpretation, estimator_value)
    )
    fit_table.add_numeric_supplement(
        {
            "kind": "cfa_fit",
            "chi2": _supp_float(fit["Chi-square"]),
            "df": _supp_float(fit["df"]),
            "p": _supp_float(fit["p-value"]),
            "rmsea": _supp_float(fit["RMSEA"]),
            "cfi": _supp_float(fit["CFI"]),
            "tli": _supp_float(fit["TLI"]),
            "srmr": _supp_float(fit["SRMR"]),
        }
    )
    result.update_and_add_element(fit_table, "cfa fit")

    # ----- Standardized factor loadings table (with significance stars when verbal) -----
    raw_loadings = cfa_result.loadings_
    loading_se = cfa_result.loading_se_
    load_table = HTMLTableV2(table_caption=t("cfa.caption.loadings"))
    load_table.add_title_row_apa(
        Row([Cell(t("cfa.col.variable"))] + [Cell(name, center=True) for name in factor_names])
    )
    any_stars = False
    for idx, var in enumerate(columns):
        cells = [Cell(numbering.label(var), push_to_left=True)]
        for j in range(n_factors):
            if var not in structure[j]:  # not part of the model: fixed to zero, not estimated
                cells.append(Cell("—", center=True))
                continue
            text = format_r_apa(loadings[idx, j])
            if verbal and loading_se is not None:
                se = loading_se[idx, j]
                if not _is_nan(se) and se > 0:
                    z = raw_loadings[idx, j] / se
                    stars = get_stars(2.0 * norm.sf(abs(z)))
                    text += stars
                    any_stars = any_stars or bool(stars)
            cells.append(Cell(text, center=True))
        load_table.add_single_row_apa(Row(cells))
    if verbal and any_stars:
        load_table.add_text(t("cfa.loadings_sig_note"))
    if prose_enabled(cfg.interpretation):
        structure_text = _structure_prose(
            cfg,
            cfg.column_selector or [],
            phi,
            n_factors,
            cfg.interpretation,
            has_second_order=bool(cfa_result.second_order_loadings_),
        )
        structure_text and load_table.add_text(structure_text)
    load_table.table_note = numbering.append_to_note(load_table.table_note or "")
    load_table.add_numeric_supplement(
        {
            "kind": "cfa_loadings",
            "columns": [str(c) for c in columns],
            "factors": list(factor_names),
            "std_loadings": [[_supp_float(loadings[i, j]) for j in range(n_factors)] for i in range(len(columns))],
        }
    )
    result.update_and_add_element(load_table, "cfa loadings")

    # ----- Loadings heatmap + factor-structure path diagram -----
    if cfg.plots:
        loadings_df = pd.DataFrame(loadings, index=columns, columns=factor_names)
        for fi, items in enumerate(structure):  # a dash and no color where nothing is estimated
            loadings_df.iloc[~loadings_df.index.isin(items), fi] = np.nan
        result.update_and_add_element(
            PlotV2(
                items=[Heatmap(df=loadings_df, p=None, label=t("cfa.plot.loadings"))],
                title=t("cfa.plot.loadings"),
                plot_title=t("cfa.plot.loadings"),
                x_axis_title=t("cfa.plot.factors"),
                y_axis_title=t("cfa.plot.variables"),
            ),
            "cfa loadings heatmap",
        )

        # Path diagram: each factor node with arrows (standardized loadings) to its indicators,
        # plus curved links for the factor correlations (oblique models).
        var_index = {var: i for i, var in enumerate(columns)}
        diagram_factors = [
            (
                factor_names[fi],
                [
                    (str(var), format_r_apa(loadings[var_index[var], fi]), float(loadings[var_index[var], fi]))
                    for var in structure[fi]
                    if var in var_index
                ],
            )
            for fi in range(n_factors)
        ]
        correlations = []
        if cfg.allow_factor_correlation and n_factors > 1:
            correlations = [
                (factor_names[i], factor_names[j], format_r_apa(phi[i, j]))
                for i in range(n_factors)
                for j in range(i + 1, n_factors)
            ]
        # Extra edges: applied cross-loadings (item -> a second factor) and freed residual
        # correlations (item <-> item), so the diagram shows the full fitted model, not just the
        # primary structure.
        cross_loadings = []
        for cross_item, fi in cfg.cross_loadings or []:
            if cross_item in var_index and 0 <= fi < n_factors:
                value = float(loadings[var_index[cross_item], fi])
                cross_loadings.append((factor_names[fi], str(cross_item), format_r_apa(value), value))
        residual_correlations = []
        for res_a, res_b in cfg.residual_correlations or []:
            if res_a in var_index and res_b in var_index:
                residual_correlations.append((str(res_a), str(res_b), "", 0.0))
        node_fs, edge_fs = factor_diagram_font_defaults(len(columns))
        result.update_and_add_element(
            PlotV2(
                items=[
                    FactorDiagram(
                        factors=diagram_factors,
                        correlations=correlations,
                        cross_loadings=cross_loadings,
                        residual_correlations=residual_correlations,
                        label=t("cfa.plot.structure"),
                        config=FactorDiagramConfig(node_font_size=node_fs, label_font_size=edge_fs),
                    )
                ],
                plot_title=t("cfa.plot.structure"),
                x_axis_title="",
                y_axis_title="",
            ),
            "cfa factor diagram",
        )

    # ----- Factor correlations (oblique only) -----
    if cfg.allow_factor_correlation and n_factors > 1:
        phi_table = HTMLTableV2(table_caption=t("cfa.caption.phi"))
        phi_table.add_title_row_apa(Row([Cell()] + [Cell(name, center=True) for name in factor_names]))
        for i in range(n_factors):
            phi_table.add_single_row_apa(
                Row(
                    [Cell(factor_names[i], push_to_left=True)]
                    + [Cell(format_r_apa(phi[i, j]), center=True) for j in range(n_factors)]
                )
            )
        phi_table.add_numeric_supplement(
            {
                "kind": "cfa_phi",
                "factors": list(factor_names),
                "phi": [[_supp_float(phi[i, j]) for j in range(n_factors)] for i in range(n_factors)],
            }
        )
        result.update_and_add_element(phi_table, "cfa phi")

    # ----- Second-order factor loadings (semopy backend) -----
    if getattr(cfg, "second_order", False) and cfa_result.second_order_loadings_:
        so_table = HTMLTableV2(table_caption=t("cfa.caption.second_order"))
        so_table.add_title_row_apa(Row([Cell(t("cfa.col.first_order")), Cell(t("cfa.col.loading"), center=True)]))
        second_order_loadings = [
            (factor_names[int(token[1:]) - 1], loading) for token, loading in cfa_result.second_order_loadings_
        ]
        for factor_name, loading in second_order_loadings:
            so_table.add_single_row_apa(
                Row([Cell(factor_name, push_to_left=True), Cell(format_r_apa(loading), center=True)])
            )
        so_table.add_numeric_supplement(
            {
                "kind": "cfa_second_order",
                "loadings": {str(name): _supp_float(loading) for name, loading in cfa_result.second_order_loadings_},
            }
        )
        result.update_and_add_element(so_table, "cfa second order")

    # Residual-based cross-loading suggestions. Always computed and stored on the result so the
    # "Apply cross-loadings" control can offer them; also shown as a scored table when the
    # Modification hints option is on. Only the top few are worth acting on, so keep the top
    # _MAX_SUGGESTIONS (and record the full count so the control can say e.g. "(54)").
    all_cross_loadings = _cross_loading_suggestions(cfa_result.std_resid_, structure, columns, _MOD_HINT_THRESHOLD)
    result.suggested_cross_loadings_total = len(all_cross_loadings)
    result.suggested_cross_loadings = all_cross_loadings[:_MAX_SUGGESTIONS]
    # Item-pair residual suggestions, stored so the "Apply correlated residuals" control can offer
    # them; already-applied pairs are dropped so they are not re-suggested.
    applied_residuals = {frozenset((str(a), str(b))) for a, b in (getattr(cfg, "residual_correlations", None) or [])}
    all_residual_correlations = [
        (a, b, score)
        for a, b, score in _correlated_residual_suggestions(cfa_result.std_resid_, columns, _MOD_HINT_THRESHOLD)
        if frozenset((str(a), str(b))) not in applied_residuals
    ]
    result.suggested_residual_correlations_total = len(all_residual_correlations)
    result.suggested_residual_correlations = all_residual_correlations[:_MAX_SUGGESTIONS]
    if cfg.modification_hints:
        _render_modification_hints(result, result.suggested_cross_loadings, factor_names, numbering, len(structure))

    if getattr(cfg, "correlated_residuals", False):
        _render_correlated_residual_hints(result, result.suggested_residual_correlations, numbering)

    result.title_context = f"{n_factors} factors"
    update(100)
    return result


def _cross_loading_suggestions(std_resid, structure, columns, threshold):
    """For every item, score each factor it does *not* already load on by the mean |standardized
    residual| with that factor's indicators; a large score hints a cross-loading would improve
    fit. Returns ``[(item, factor_index, score), …]`` worst-first, excluding factors the item
    already loads on (so already-applied cross-loadings are not re-suggested).

    Residual-based approximation, not the exact Lagrange-multiplier modification index (the
    backend does not expose it)."""
    if std_resid is None or len(structure) < 2:
        return []
    resid = np.asarray(std_resid, dtype=float)
    var_index = {var: i for i, var in enumerate(columns)}
    factor_items = {fi: [var_index[v] for v in fvars if v in var_index] for fi, fvars in enumerate(structure)}
    loads_on = {}
    for fi, fvars in enumerate(structure):
        for v in fvars:
            if v in var_index:
                loads_on.setdefault(var_index[v], set()).add(fi)

    suggestions = []
    for i, var in enumerate(columns):
        for fi, items in factor_items.items():
            if fi in loads_on.get(i, set()):
                continue  # item already loads on this factor
            others = [k for k in items if k != i]
            if not others:
                continue
            score = float(np.nanmean([abs(resid[i, k]) for k in others]))
            if np.isfinite(score) and score >= threshold:
                suggestions.append((var, fi, score))
    suggestions.sort(key=lambda s: s[2], reverse=True)
    return suggestions


def _correlated_residual_suggestions(std_resid, columns, threshold):
    """Item pairs whose standardized residual covariance is large: the model under-reproduces
    their observed covariance, so letting the two items' measurement errors correlate may improve
    fit. Returns ``[(item_a, item_b, score), …]`` worst-first.

    Residual-based approximation, not the exact Lagrange-multiplier modification index (the
    backend does not expose it)."""
    if std_resid is None or len(columns) < 2:
        return []
    resid = np.asarray(std_resid, dtype=float)
    suggestions = []
    for i in range(len(columns)):
        for j in range(i + 1, len(columns)):
            score = abs(float(resid[i, j]))
            if np.isfinite(score) and score >= threshold:
                suggestions.append((columns[i], columns[j], score))
    suggestions.sort(key=lambda s: s[2], reverse=True)
    return suggestions


def _render_correlated_residual_hints(result, suggestions, numbering):
    """Scored item-pair table for possible correlated residuals. Always emits an element (with a
    note when there is nothing to suggest) so the option is never silently inert."""
    table = HTMLTableV2(table_caption=t("cfa.caption.resid_hints"), table_note=t("cfa.resid_hints_note"))
    if not suggestions:
        table.add_text(t("cfa.resid_hints_none", threshold=f"{_MOD_HINT_THRESHOLD:.2f}"))
        result.update_and_add_element(table, "cfa residual hints")
        return
    table.add_title_row_apa(
        Row(
            [
                Cell(t("cfa.col.item_a")),
                Cell(t("cfa.col.item_b")),
                Cell(t("cfa.col.resid_pair"), center=True),
            ]
        )
    )
    for var_a, var_b, score in suggestions[:15]:
        table.add_single_row_apa(
            Row(
                [
                    Cell(numbering.label(var_a), push_to_left=True),
                    Cell(numbering.label(var_b), push_to_left=True),
                    Cell(format_r_apa(score), center=True),
                ]
            )
        )
    table.table_note = numbering.append_to_note(table.table_note or "")
    result.update_and_add_element(table, "cfa residual hints")


def _render_modification_hints(result, suggestions, factor_names, numbering, n_factors):
    """Scored cross-loading table. Always emits an element (with a note when there is nothing to
    suggest) so the option is never silently inert."""
    table = HTMLTableV2(table_caption=t("cfa.caption.mod_hints"), table_note=t("cfa.mod_hints_note"))
    if n_factors < 2:
        table.add_text(t("cfa.mod_hints_need_factors"))
        result.update_and_add_element(table, "cfa modification hints")
        return
    if not suggestions:
        table.add_text(t("cfa.mod_hints_none", threshold=f"{_MOD_HINT_THRESHOLD:.2f}"))
        result.update_and_add_element(table, "cfa modification hints")
        return
    table.add_title_row_apa(
        Row(
            [
                Cell(t("cfa.col.variable")),
                Cell(t("cfa.col.suggested_factor"), center=True),
                Cell(t("cfa.col.resid_score"), center=True),
            ]
        )
    )
    for var, fi, score in suggestions[:15]:
        table.add_single_row_apa(
            Row(
                [
                    Cell(numbering.label(var), push_to_left=True),
                    Cell(factor_names[fi], center=True),
                    Cell(format_r_apa(score), center=True),
                ]
            )
        )
    table.table_note = numbering.append_to_note(table.table_note or "")
    result.update_and_add_element(table, "cfa modification hints")
