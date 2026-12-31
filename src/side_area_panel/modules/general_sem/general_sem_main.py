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
import math

import numpy as np
import semopy

from src.common.constant import MDASH
from src.common.decorators import log_function
from src.common.translations import t
from src.data.data import OrdinalCastError
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.iispwac.iispwac_path_builder import resolve_factor_labels
from src.side_area_panel.modules.common.prose import ProseDetail, prose_at_least, prose_enabled
from src.side_area_panel.modules.common.result.html_result import Cell, HTMLTableV2, Row
from src.side_area_panel.modules.common.result.plot_result import (
    FactorDiagram,
    FactorDiagramConfig,
    PlotV2,
    factor_diagram_font_defaults,
)
from src.side_area_panel.modules.common.utility import (
    format_p_apa,
    format_r_apa,
    format_statistic_apa,
    get_stars,
    ordinal_cast_error_message,
    ordinal_numeric_cast_warning,
)
from src.side_area_panel.modules.confirmatory_factor_analysis.cfa_semopy import (
    _OBJECTIVE_TO_SEMOPY,
    OBJECTIVE_ML,
    calc_sem_stats,
)
from src.side_area_panel.modules.general_sem.general_sem_result import GeneralSEMResult


def _fail(result: GeneralSEMResult, message: str) -> GeneralSEMResult:
    logging.warning("SEM: %s", message)
    result.set_error(message)
    return result


@log_function
def recalculate_general_sem_study(elements, result: GeneralSEMResult, update) -> GeneralSEMResult:
    """Assemble a semopy model from the click-based measurement + structural specification and
    fit it, reporting fit indices and parameter estimates. semopy is fit on safe aliases so real
    (sentence-length) column names cannot break its parser; names are mapped back for display."""
    cfg = result.config
    result.result_elements = []

    structure = cfg.column_selector or []
    n_factors = len(structure)
    factor_labels = resolve_factor_labels(cfg.factor_names, n_factors)
    paths = cfg.paths or []

    # Observed columns needed = all indicators + any observed variables used as path nodes.
    factor_label_set = set(factor_labels)
    observed_needed = []
    for indicators in structure:
        for col in indicators or []:
            if col not in observed_needed:
                observed_needed.append(col)
    for path in paths:
        for node in (path.get("from"), path.get("to")):
            if node and node not in factor_label_set and node not in observed_needed:
                observed_needed.append(node)

    if not observed_needed:
        result.set_placeholder(t("sem.hint.indicators"))
        return result

    data = DATA_MANAGER.get_data_from_data_label(data_label=cfg.data_source, current_result_id=result.unique_id)
    result.warnings = []
    # SEM's estimators (ML, DWLS) both treat the indicators numerically, so ordinal columns are used
    # via their face values (error on a non-numeric category, warn that they were cast). The
    # polychoric/ordinal estimator is offered in CFA only, so SEM has no order-code path.
    try:
        df, cast = data.get_numeric_face_dataframe(observed_needed)
    except OrdinalCastError as error:
        return _fail(result, ordinal_cast_error_message(error.column_name))
    if cast:
        result.set_warning(ordinal_numeric_cast_warning(cast))
    df = df.select_dtypes(include=[np.number]).astype(float).dropna(axis=0)
    if df.shape[0] < 3 or df.shape[1] < 2:
        return _fail(result, t("sem.error.insufficient"))
    update(20)

    usable = list(df.columns)
    alias = {col: f"v{k}" for k, col in enumerate(usable)}
    factor_token = {factor_labels[i]: f"F{i + 1}" for i in range(n_factors)}

    def token(node):
        if node in factor_token:
            return factor_token[node]
        return alias.get(node)

    # ----- Measurement model (factors with >= 2 usable indicators) -----
    lines = []
    for i, indicators in enumerate(structure):
        cols = [alias[c] for c in (indicators or []) if c in alias]
        if len(cols) >= 2:
            lines.append(f"F{i + 1} =~ " + " + ".join(cols))
    if not lines:
        return _fail(result, t("sem.error.min_per_factor"))

    # ----- Structural paths -----
    # Each row is one from -> to relationship. Regressions to the same outcome are combined into
    # one "to ~ from1 + from2" line; covariances are emitted as "from ~~ to". Two degenerate rows
    # are silently dropped: a self-loop (from == to), and a "factor -> its own indicator"
    # regression, which merely duplicates a loading already in the measurement model above.
    own_indicators = {  # factor label -> set of its assigned indicator columns
        factor_labels[i]: set(indicators or []) for i, indicators in enumerate(structure)
    }
    regressions = {}  # outcome token -> ordered list of predictor tokens
    for path in paths:
        from_node, to_node = path.get("from"), path.get("to")
        if from_node == to_node:  # degenerate self-loop
            continue
        if path.get("type") != "~~" and to_node in own_indicators.get(from_node, set()):
            continue  # duplicate of an existing factor -> indicator loading
        src, dst = token(from_node), token(to_node)
        if not src or not dst:
            continue
        if path.get("type") == "~~":
            lines.append(f"{src} ~~ {dst}")
        else:  # regression
            regressions.setdefault(dst, [])
            if src not in regressions[dst]:
                regressions[dst].append(src)
    for outcome, predictors in regressions.items():
        lines.append(f"{outcome} ~ " + " + ".join(predictors))

    model_desc = "\n".join(lines)
    objective = _OBJECTIVE_TO_SEMOPY.get(cfg.estimator or OBJECTIVE_ML, "MLW")
    try:
        model = semopy.Model(model_desc)
        model.fit(df.rename(columns=alias), obj=objective)
        model.inspect(std_est=True)  # standard errors need an invertible model, checked before use
    except np.linalg.LinAlgError:
        return _fail(result, t("sem.error.singular"))
    except Exception as error:
        return _fail(result, t("sem.error.fit_failed", error=error))
    update(70)

    # Map internal tokens back to the user's factor / column names for display.
    display = {f"F{i + 1}": factor_labels[i] for i in range(n_factors)}
    display.update({a: c for c, a in alias.items()})
    verbal = bool(cfg.verbal_indicators)  # plain-language quality labels / significance stars
    prose = prose_enabled(cfg.interpretation)

    # ----- Fit indices -----
    try:
        stats = calc_sem_stats(model)
    except Exception as error:  # pragma: no cover - defensive
        logging.warning("SEM: calc_sem_stats failed (%s)", error)
        stats = None
    if stats is not None and not stats.empty:
        degrees = _num(stats.iloc[0].get("DoF"))
        if degrees is not None and degrees < 0:
            return _fail(result, t("cfa.error.not_identified"))
        if degrees == 0:  # perfect by construction, so there is nothing to judge
            indices = ["chi2 p-value", "RMSEA", "CFI", "TLI", "NFI", "GFI", "AGFI"]
            stats = stats.assign(**{name: np.nan for name in indices if name in stats.columns})
        fit_table = HTMLTableV2(table_caption=t("cfa.caption.fit"))
        header = [Cell(t("cfa.col.index")), Cell(t("cfa.col.value"), center=True)]
        if verbal:
            header.append(Cell(t("cfa.col.interpretation"), center=True))
        fit_table.add_title_row_apa(Row(header))
        row0 = stats.iloc[0]
        for name in sorted(stats.columns, key=lambda column: _FIT_FIRST.get(column, len(_FIT_FIRST))):
            cells = [Cell(_fit_label(name), push_to_left=True)]
            cells.append(Cell(_fmt_fit(name, row0[name]), center=True))
            if verbal:
                cells.append(Cell(_quality_label(str(name), row0[name]), center=True))
            fit_table.add_single_row_apa(Row(cells))
        if prose:
            fit_table.add_text(_fit_prose(row0, cfg.interpretation))
        fit_table.add_numeric_supplement(
            {
                "kind": "sem_fit",
                "chi2": _num(row0.get("chi2")),
                "df": _num(row0.get("DoF")),
                "p": _num(row0.get("chi2 p-value")),
                "cfi": _num(row0.get("CFI")),
                "tli": _num(row0.get("TLI")),
                "rmsea": _num(row0.get("RMSEA")),
                "gfi": _num(row0.get("GFI")),
                "agfi": _num(row0.get("AGFI")),
                "logl": _num(row0.get("LogLik")),
                "aic": _num(row0.get("AIC")),
                "bic": _num(row0.get("BIC")),
            }
        )
        result.update_and_add_element(fit_table, "sem fit")

    # ----- Parameter estimates -----
    # Split the rows: directed / covariance paths (the interesting structure) go in the main table;
    # variances (x ~~ x) are housekeeping parameters, so they get their own smaller table below.
    insp = _in_model_order(model.inspect(std_est=True), [*factor_token.values(), *alias.values()])
    has_std = "Est. Std" in insp.columns

    def _is_variance(r) -> bool:
        return r["op"] == "~~" and r["lval"] == r["rval"]

    def _row_cells(r, plain_name=False) -> Row:
        lval = display.get(r["lval"], r["lval"])
        rval = display.get(r["rval"], r["rval"])
        label = lval if plain_name else _path_label(lval, r["op"], rval)
        # With verbal indicators on, append significance stars to the standardized estimate (or the
        # raw estimate when there is no standardized column).
        estimate = _fmt(r.get("Estimate"))
        std = format_r_apa(_num(r.get("Est. Std"))) if has_std else None
        if verbal:
            stars = get_stars(_num(r.get("p-value")))
            if std is not None:
                std += stars
            else:
                estimate += stars
        cells = [
            Cell(label, push_to_left=True),
            Cell(estimate, center=True),
            Cell(_fmt(r.get("Std. Err")), center=True),
            Cell(_p(r.get("p-value")), center=True),
        ]
        if has_std:
            cells.append(Cell(std, center=True))
        return Row(cells)

    def _header(first: str) -> Row:
        cols = [Cell(first)]
        cols += [Cell(name, center=True) for name in (t("sem.col.estimate"), t("sem.col.se"), t("common.p_value"))]
        if has_std:
            cols.append(Cell(t("sem.col.std"), center=True))
        return Row(cols)

    param_table = HTMLTableV2(table_caption=t("sem.caption.parameters"))
    param_table.add_title_row_apa(_header(t("sem.col.path")))
    for _, r in insp.iterrows():
        if not _is_variance(r):
            param_table.add_single_row_apa(_row_cells(r))
    if verbal:
        param_table.add_text(t("sem.stars_note"))
    if prose:
        loadings = {(alias[c], f"F{i + 1}") for i, indicators in enumerate(structure) for c in indicators if c in alias}
        param_text = _param_prose(insp, display, loadings, df.shape[0], cfg.interpretation)
        param_text and param_table.add_text(param_text)
    if cfg.plots:
        not_drawn = _paths_not_drawn(insp, display, factor_token, structure)
        if not_drawn:
            param_table.table_note = t("sem.note.not_drawn", paths="; ".join(not_drawn))
    # Standardized loadings (=~) and structural regressions (~), keyed by display names so a trusted
    # lavaan fit can be matched path-for-path. Variances/covariances (~~) are omitted.
    std_params = {}
    for _, r in insp.iterrows():
        # Loadings (=~), regressions (~) and factor/observed covariances (~~ between two different
        # variables); variances (x ~~ x) are housekeeping and excluded.
        is_covariance = r["op"] == "~~" and r["lval"] != r["rval"]
        if r["op"] in ("=~", "~") or is_covariance:
            lval = display.get(r["lval"], r["lval"])
            rval = display.get(r["rval"], r["rval"])
            value = r.get("Est. Std") if has_std else r.get("Estimate")
            std_params[f"{lval}{r['op']}{rval}"] = _num(value)
    param_table.add_numeric_supplement({"kind": "sem_params", "std": std_params})
    result.update_and_add_element(param_table, "sem parameters")

    # ----- Variances (separate, secondary table) -----
    variance_rows = [r for _, r in insp.iterrows() if _is_variance(r)]
    if variance_rows:
        var_table = HTMLTableV2(table_caption=t("sem.caption.variances"))
        var_table.add_title_row_apa(_header(t("sem.col.variance")))
        for r in variance_rows:
            var_table.add_single_row_apa(_row_cells(r, plain_name=True))
        if prose_at_least(cfg.interpretation, ProseDetail.FULL):
            var_table.add_text(t("sem.variances_note"))
        result.update_and_add_element(var_table, "sem variances")

    # ----- Path diagram (measurement loadings + structural paths between factors) -----
    if cfg.plots:
        diagram = _build_path_diagram(insp, display, factor_token, structure, usable, has_std)
        if diagram is not None:
            result.update_and_add_element(
                PlotV2(items=[diagram], plot_title=t("sem.plot.path_diagram"), x_axis_title="", y_axis_title=""),
                "sem path diagram",
            )

    result.title_context = ", ".join(factor_labels[: min(3, n_factors)])
    update(100)
    return result


def _paths_not_drawn(insp, display, factor_token, structure) -> list:
    """Labels of the estimated paths that the path diagram leaves out: every one with an observed
    variable, except a factor's loading on its own indicator."""
    factors = set(factor_token.values())
    own = {(token, column) for token, columns in zip(factor_token.values(), structure) for column in columns}
    labels = []
    for _, r in insp.iterrows():
        op, lval, rval = r["op"], r["lval"], r["rval"]
        if op not in ("=~", "~", "~~") or lval == rval or {lval, rval} <= factors:
            continue
        ends = {(lval, display.get(rval, rval)), (rval, display.get(lval, lval))}
        if op != "~~" and ends & own:
            continue
        labels.append(_path_label(display.get(lval, lval), op, display.get(rval, rval)))
    return labels


def _build_path_diagram(insp, display, factor_token, structure, usable, has_std):
    """Assemble a FactorDiagram from the fitted parameters: factor → indicator loadings (from the
    measurement model), factor ↔ factor covariances, and factor → factor structural regressions.
    Paths involving observed variables that are not a factor's own indicator are omitted from the
    schematic (they still appear in the estimates table). Returns None when there is nothing to
    draw."""
    factor_tokens = set(factor_token.values())  # {"F1", "F2", …}
    est_key = "Est. Std" if has_std else "Estimate"

    # Standardized loading per (factor label, indicator column).
    load = {}
    for _, r in insp.iterrows():
        op, lval, rval = r["op"], r["lval"], r["rval"]
        if op not in ("=~", "~"):
            continue
        if lval in factor_tokens and rval not in factor_tokens:
            f_tok, i_tok = lval, rval
        elif rval in factor_tokens and lval not in factor_tokens:
            f_tok, i_tok = rval, lval
        else:
            continue  # factor→factor regression or observed→observed, not a loading
        val = _num(r.get(est_key))
        if val is not None:
            load[(display.get(f_tok, f_tok), display.get(i_tok, i_tok))] = val

    factor_labels = [display.get(t, t) for t in factor_token.values()]
    diagram_factors = []
    for i, label in enumerate(factor_labels):
        indicators = []
        for col in structure[i] if i < len(structure) else []:
            if col not in usable:
                continue
            val = load.get((label, col))
            if val is None:
                continue
            indicators.append((str(col), format_r_apa(val), float(val)))
        if indicators:
            diagram_factors.append((label, indicators))
    if not diagram_factors:
        return None

    # Factor↔factor covariances (undirected) and factor→factor regressions (directed).
    correlations, regressions = [], []
    for _, r in insp.iterrows():
        op, lval, rval = r["op"], r["lval"], r["rval"]
        if lval not in factor_tokens or rval not in factor_tokens or lval == rval:
            continue
        coef = format_r_apa(_num(r.get(est_key)))
        if op == "~~":
            correlations.append((display.get(lval, lval), display.get(rval, rval), coef))
        elif op == "~":  # semopy: outcome ~ predictor -> arrow predictor → outcome
            regressions.append((display.get(rval, rval), display.get(lval, lval), coef))

    n_rows = sum(len(indicators) for _, indicators in diagram_factors)
    node_fs, edge_fs = factor_diagram_font_defaults(n_rows)
    return FactorDiagram(
        factors=diagram_factors,
        correlations=correlations,
        regressions=regressions,
        label=t("sem.plot.path_diagram"),
        config=FactorDiagramConfig(node_font_size=node_fs, label_font_size=edge_fs),
    )


def _in_model_order(insp, names):
    """The covariances of two variables in the order of the model. semopy keeps the names in sets, so theirs is
    another one each time the program starts: F1 ~~ F2 or F2 ~~ F1."""
    insp = insp.reset_index(drop=True)
    rank = {name: i for i, name in enumerate(names)}
    is_covariance = (insp["op"] == "~~") & (insp["lval"] != insp["rval"])
    rows = []
    for _, row in insp[is_covariance].iterrows():
        row = row.copy()
        row["lval"], row["rval"] = sorted((row["lval"], row["rval"]), key=lambda name: rank.get(name, len(rank)))
        rows.append(row)
    rows.sort(key=lambda row: [rank.get(row[side], len(rank)) for side in ("lval", "rval")])
    for position, row in zip(insp.index[is_covariance], rows):
        insp.loc[position] = row
    return insp


def _path_label(lval, op, rval) -> str:
    """Human-readable label for a semopy parameter row, using arrows instead of the raw
    operators. A variance (``x ~~ x``) is the variable's own variance, so it is labelled as such
    rather than a self-pointing double arrow (its unstandardized estimate is the variance in the
    data's units, which is why it is not 1 — only the standardized column reports 1)."""
    if op == "~~":
        return f"var({lval})" if lval == rval else f"{lval} ↔ {rval}"
    if op == "=~":  # measurement loading: factor → indicator
        return f"{lval} → {rval}"
    if op == "~":  # regression: outcome ← predictor, shown predictor → outcome
        return f"{rval} → {lval}"
    return f"{lval} {op} {rval}"


def _num(value):
    """The value as a number; None when it is missing or cannot be calculated."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _fit_quality(name: str, value) -> str:
    """Plain-language quality label for a semopy fit-index row (empty for raw statistics like
    χ²/DoF/AIC that have no absolute cutoff)."""
    v = _num(value)
    if v is None:
        return "—"
    key = name.strip().lower()
    if key == "rmsea":
        return "good" if v < 0.05 else "acceptable" if v < 0.08 else "mediocre" if v < 0.10 else "poor"
    if key in ("cfi", "tli", "nfi", "gfi", "agfi"):
        return "excellent" if v >= 0.95 else "acceptable" if v >= 0.90 else "poor"
    if "p-value" in key:  # exact-fit χ² test: non-significant favours the model
        return "good" if v >= 0.05 else "poor"
    return "—"


def _fit_prose(row, detail) -> str:
    """Global-fit summary, layered by level: a one-line verdict with the two headline indices at
    every level, and the full index list plus cut-off guidance from *Significant only* up."""

    def get(*names):
        for n in names:
            if n in row.index:
                return _num(row[n])
        return None

    cfi, tli, rmsea = get("CFI"), get("TLI"), get("RMSEA")
    values = [(name, v) for name, v in (("CFI", cfi), ("TLI", tli), ("RMSEA", rmsea)) if v is not None]
    if not values:
        return t("cfa.report.just_identified") if get("DoF") == 0 else t("sem.report.plain")
    if (cfi is None or cfi >= 0.95) and (tli is None or tli >= 0.95) and (rmsea is None or rmsea <= 0.06):
        level = "well"
    elif all(_fit_quality(name, v) in ("good", "acceptable", "excellent") for name, v in values):
        level = "acceptable"
    else:
        level = "partial"
    headline = ", ".join(f"{name} = {_fmt_fit(name, v)}" for name, v in values if name != "TLI")
    text = t(f"sem.report.fit_{level}", indices=headline)
    if prose_at_least(detail, ProseDetail.SIGNIFICANT):
        listed = ", ".join(f"{name} = {_fmt_fit(name, v)} ({_quality_label(name, v)})" for name, v in values)
        text += t("sem.report.indices", indices=listed)
        text += t(f"sem.report.cutoffs_{level}")
    return text


def _tested_p_values(rows) -> list:
    """The p-values of the estimated parameters; a parameter fixed for scaling has none."""
    values = [_num(value) for value in rows["p-value"]] if "p-value" in rows.columns else []
    return [value for value in values if value is not None and not math.isnan(value)]


def _param_prose(insp, display, loadings: set, n_cases: int, detail) -> str:
    """Structural-path summary, layered by level: how many loadings and paths are significant and the
    strongest path from *Key findings* up, the sample/model context from *Significant only* up, and the
    standardized-column note at *Full*. Returns "" when nothing is due at the chosen level."""
    reg = insp[insp["op"] == "~"] if "op" in insp.columns else insp.iloc[0:0]
    # semopy lists a loading as a regression of the item on its factor; ``loadings`` holds those pairs.
    is_loading = np.array([(r["lval"], r["rval"]) in loadings for _, r in reg.iterrows()], dtype=bool)
    loading_p = _tested_p_values(reg[is_loading])
    reg = reg[~is_loading]
    n_paths = len(reg)
    parts = []
    if prose_at_least(detail, ProseDetail.SIGNIFICANT):
        parts.append(t("sem.report.sample", n=n_cases, loadings=int(is_loading.sum()), paths=n_paths))
    if len(loading_p) > 1 and prose_at_least(detail, ProseDetail.KEY):
        parts.append(t("sem.report.loadings", n=sum(p < 0.05 for p in loading_p), total=len(loading_p)))
    if n_paths and prose_at_least(detail, ProseDetail.KEY):
        tested = _tested_p_values(reg)
        n_sig = sum(1 for value in tested if value < 0.05)
        is_standardized = "Est. Std" in reg.columns
        estimates = reg["Est. Std" if is_standardized else "Estimate"].map(_num).astype(float)
        strongest = reg.loc[estimates.abs().idxmax()]
        value = estimates[strongest.name]
        path = _path_label(
            display.get(strongest["lval"], strongest["lval"]), "~", display.get(strongest["rval"], strongest["rval"])
        )
        beta = (
            t("sem.beta_standardized", value=format_r_apa(value))
            if is_standardized
            else t("sem.beta", value=format_statistic_apa(value))
        )
        if n_paths == 1 and tested:
            key = "sem.report.single_significant" if n_sig else "sem.report.single_not_significant"
            parts.append(t(key, path=path, beta=beta))
        else:
            tested and parts.append(t("sem.report.significant", n=n_sig, total=len(tested)))
            parts.append(t("sem.report.strongest", path=path, beta=beta))
    if prose_at_least(detail, ProseDetail.FULL):
        parts.append(t("sem.report.std_column"))
    return "".join(parts)


# The fit statistics in the order, wording and format of the confirmatory factor analysis.
_FIT_FIRST = {"chi2": 0, "DoF": 1, "chi2 p-value": 2, "RMSEA": 3, "CFI": 4, "TLI": 5, "chi2 Baseline": 6}
_FIT_LABELS = {
    "chi2": "&chi;&sup2;",
    "DoF": "df",
    "chi2 p-value": "sem.fit.p_value",
    "chi2 Baseline": "sem.fit.baseline_chi2",
    "DoF Baseline": "sem.fit.baseline_df",
    "LogLik": "sem.fit.loglik",
}


def _fit_label(name) -> str:
    label = _FIT_LABELS.get(name, str(name))
    return t(label) if label.startswith("sem.") else label


def _quality_label(name: str, value) -> str:
    quality = _fit_quality(name, value)
    return quality if quality == MDASH else t(f"cfa.fit.{quality}")


def _fmt_fit(name, value) -> str:
    number = _num(value)
    if number is None:
        return MDASH
    if name == "chi2 p-value":
        return format_p_apa(number)
    if name in ("DoF", "DoF Baseline"):
        return f"{number:g}"
    if name in ("chi2", "chi2 Baseline", "AIC", "BIC", "LogLik"):
        return format_statistic_apa(number)
    return format_r_apa(number, 3)


def _fmt(value) -> str:
    try:
        return format_statistic_apa(float(value))
    except (TypeError, ValueError):
        return "—"


def _p(value) -> str:
    try:
        return format_p_apa(float(value))
    except (TypeError, ValueError):
        return "—"
