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
from graphlib import CycleError, TopologicalSorter

import numpy as np
import pandas as pd
import pingouin as pg
from scikit_posthocs import posthoc_nemenyi_friedman
from scipy import stats

from src.common.constant import MDASH, ColumnType
from src.common.decorators import log_function
from src.common.translations import t
from src.data.data import OrdinalCastError, infer_ordinal_order, is_empty_value, sorted_numeric_or_alpha
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.column_numbering import ColumnNumbering
from src.side_area_panel.modules.common.normality import is_normal, shapiro_wilk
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
)
from src.side_area_panel.modules.common.verbal.compact import ReportItem, summarize
from src.side_area_panel.modules.common.verbal.effect_size import cohen_d_magnitude, correlation_magnitude
from src.side_area_panel.modules.common.verbal.significance import assumption_met_verbal, significance_verbal
from src.side_area_panel.modules.common.verbal.test import TestResult
from src.side_area_panel.modules.descriptive.plot import create_box_plot, ordinal_axis_tick_labels
from src.side_area_panel.modules.mean_comparison.preprocessing import median_iqr_display
from src.side_area_panel.modules.paired.constant import PairedAssumptionChecks, PairedMethod
from src.side_area_panel.modules.paired.paired_result import PairedResult
from src.side_area_panel.modules.paired.paired_ui import Elements

# Smallest number of complete cases the tests can run on.
_MIN_CASES = 3
# Subject / condition / value column names used internally for the long-format frame.
_SUBJECT = "__subject__"
_CONDITION = "__condition__"
_VALUE = "__value__"


def _fail(result: PairedResult, message: str) -> PairedResult:
    """Show a validation message to the user and log it, then stop."""
    logging.warning("Paired T-test/ANOVA: %s", message)
    result.set_error(message)
    return result


@log_function
def recalculate_paired_study(elements: Elements, result: PairedResult, update) -> PairedResult:
    """Validate the inputs, then route to the paired family (two conditions) or the
    repeated-measures family (three or more conditions), parametric or non-parametric.
    Unexpected exceptions are handled centrally by the panel's recalculate()."""
    cfg = result.config
    result.result_elements = []
    result.warnings = []

    conditions = cfg.column_selector[0]
    if len(conditions) < 2:
        result.set_placeholder(t("paired.error.min_conditions"))
        return result

    if cfg.method == PairedMethod.AUTO.value and cfg.assumption_checks == PairedAssumptionChecks.NEVER.value:
        return _fail(result, t("paired.error.auto_no_assumptions"))

    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    # Complete cases only (drop a respondent missing any condition). The codes frame drives the
    # nonparametric (fully-ordinal) family; the completeness mask is taken from it so both families
    # agree on which respondents are kept.
    codes_full = data.get_dataframe(columns=conditions, map_ordinal=True)
    if cfg.method != PairedMethod.PARAMETRIC.value and any(
        data[col].column_type == ColumnType.ORDINAL for col in conditions
    ):
        order = _shared_order(data, conditions)
        if order is None:
            return _fail(result, t("paired.error.order_conflict"))
        data = data.copy()
        for col in conditions:
            data[col].order = dict(order)
        codes_full = data.get_dataframe(columns=conditions).apply(lambda series: series.map(order))
    complete_mask = codes_full.notna().all(axis=1)
    codes_wide = codes_full[complete_mask].reset_index(drop=True)
    if len(codes_wide) < _MIN_CASES:
        return _fail(result, t("paired.error.insufficient", n=len(codes_wide)))

    result.title_context = ", ".join(col[:16] for col in conditions)
    update(10)

    two_conditions = len(conditions) == 2
    has_ordinal = any(data[col].column_type == ColumnType.ORDINAL for col in conditions)
    # Which family: the user's explicit choice wins. The parametric family does not support ordinals,
    # so a forced parametric run treats them numerically via their face values; the nonparametric
    # family is fully ordinal. AUTO prefers the fully-ordinal family whenever an ordinal is present
    # (an ordinal is only cast when the user explicitly asks for the parametric family).
    parametric = _resolve_parametric(cfg, codes_wide, conditions, two_conditions, has_ordinal)

    if parametric:
        # Parametric family: ordinals are treated as numeric via their face values (error on a
        # non-numeric category, warn that they were cast). Same complete cases as the codes frame.
        try:
            face_full, cast = data.get_numeric_face_dataframe(conditions)
        except OrdinalCastError as error:
            return _fail(result, ordinal_cast_error_message(error.column_name))
        wide = face_full[complete_mask].reset_index(drop=True)
        if cast:
            result.set_warning(ordinal_numeric_cast_warning(cast))
    else:
        wide = codes_wide

    if two_conditions:
        difference = wide[conditions[0]] - wide[conditions[1]]
        if (difference == 0).all():
            return _fail(result, t("paired.error.identical"))
        if parametric and np.isclose(difference, difference.iloc[0], rtol=1e-12, atol=0).all():
            return _fail(result, t("paired.error.same_change"))

    elif all((wide[col] == wide[conditions[0]]).all() for col in conditions[1:]):
        return _fail(result, t("paired.error.identical"))
    elif parametric and _same_change(wide):
        return _fail(result, t("paired.error.same_change"))

    numbering = ColumnNumbering(list(conditions), enabled=bool(getattr(cfg, "number_columns", False)))

    result.update_and_add_element(
        _descriptives_table(data, wide, conditions, numbering, parametric),
        "paired descriptives",
    )

    # Assumptions (normality + sphericity) are only meaningful for the parametric family. The
    # non-parametric family is rank-based (and, for ordinals, would otherwise run Shapiro/Mauchly on
    # the order codes), so its assumptions table is skipped regardless of the checkbox.
    if parametric and cfg.assumption_checks != PairedAssumptionChecks.NEVER.value:
        result.update_and_add_element(
            _normality_table(wide, conditions, two_conditions, cfg.verbal_indicators, numbering),
            "paired normality",
        )
    update(40)

    if two_conditions:
        if parametric:
            _paired_t_test(result, wide, conditions, cfg)
        else:
            _wilcoxon_test(result, wide, conditions, cfg)
    else:
        if parametric:
            _rm_anova(result, wide, conditions, cfg)
        else:
            _friedman(result, wide, conditions, cfg)
    update(70)

    if cfg.plots:
        # The parametric frame already holds numeric face values (plain numeric axis); only the codes
        # frame needs its axis ticks relabelled from order codes back to the categories.
        if not cfg.plot_significant_only or _paired_plot_is_significant(wide, conditions, parametric, two_conditions):
            tick_labels = None if parametric else _shared_ordinal_axis_tick_labels(data, wide, conditions)
            _add_plots(result, wide, conditions, tick_labels)

    update(100)
    return result


def _shared_order(data, conditions):
    """One rank per answer, the same in all conditions, as ``{value: rank}``. The order of a single column
    may lack the answers nobody gave there, so its own ranks are not comparable with the others'. None
    when the orders contradict each other or leave the order of two answers open."""

    def key(value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return str(value)

    prescribed = [data[col].order for col in conditions if data[col].order]
    values = [value for col in conditions for value in data[col].data_series.unique() if not is_empty_value(value)]
    values = list(dict.fromkeys([value for order in prescribed for value in order] + values))
    if not prescribed:
        ranked = list(dict.fromkeys(key(value) for value in sorted_numeric_or_alpha(values)))
    else:
        after = {key(value): set() for value in values}
        for order in prescribed:
            keys = [key(value) for value in sorted(order, key=order.get)]
            for lower, upper in zip(keys[:-1], keys[1:]):
                after[upper].add(lower)
        sorter = TopologicalSorter(after)
        try:
            sorter.prepare()
        except CycleError:
            return None
        ranked, certain = [], True
        while sorter.is_active():
            ready = sorter.get_ready()
            certain = certain and len(ready) == 1
            ranked.extend(ready)
            sorter.done(*ready)
        if not certain:  # answers missing from the prescribed orders; numbers still show where they belong
            position = {value: index for index, value in enumerate(ranked)}
            if not all(isinstance(value, float) for value in ranked):
                return None
            for direction in (1, -1):
                candidate = sorted(position, key=lambda value: direction * value)
                place = {value: index for index, value in enumerate(candidate)}
                if all(place[lower] < place[upper] for upper, lowers in after.items() for lower in lowers):
                    ranked = candidate
                    break
            else:
                return None
    rank = {value: index for index, value in enumerate(ranked, start=1)}
    return {value: rank[key(value)] for value in values}


def _same_change(wide) -> bool:
    """Whether every respondent changes by the same amount from condition to condition (no error variance)."""
    changes = wide.sub(wide.iloc[:, 0], axis=0)
    return bool(np.isclose(changes, changes.iloc[0], rtol=1e-12, atol=1e-12).all())


def _mauchly(wide: pd.DataFrame) -> tuple:
    """(W, p) of Mauchly's test of sphericity, NaN when it is undefined: too few respondents for the
    number of conditions, or conditions that differ by a constant. (pingouin drops the variances near
    zero there, which gives a W or a p above 1.)"""
    n, k = wide.shape
    d = k - 1
    covariance = np.cov(wide.to_numpy(dtype=float), rowvar=False)
    centered = covariance - covariance.mean(axis=0) - covariance.mean(axis=1)[:, None] + covariance.mean()
    variances = np.linalg.eigvalsh(centered)[1:]
    if n <= d or variances[0] <= variances[-1] * 1e-10:
        return np.nan, np.nan
    log_w = np.log(variances).sum() - d * np.log(variances.mean())
    f = 1 - (2 * d**2 + d + 2) / (6 * d * (n - 1))
    w2 = (d + 2) * (d - 1) * (d - 2) * (2 * d**3 + 6 * d**2 + 3 * k + 2) / (288 * ((n - 1) * d * f) ** 2)
    chi2, df = -(n - 1) * f * log_w, d * (d + 1) / 2 - 1
    p = stats.chi2.sf(chi2, df)
    return np.exp(log_w), min(p + w2 * (stats.chi2.sf(chi2, df + 4) - p), 1.0)


def _corrected_anova(aov, p_sphericity) -> tuple:
    """(p, df1, df2, corrected) of a repeated-measures ANOVA: Greenhouse-Geisser corrected when Mauchly's
    test shows that sphericity is violated, or cannot be done."""
    row = aov.iloc[0]
    if not p_sphericity >= 0.05:
        eps = row["eps"]
        return row["p-GG-corr"], f"{row['ddof1'] * eps:.2f}", f"{row['ddof2'] * eps:.2f}", True
    return row["p-unc"], str(row["ddof1"]), str(row["ddof2"]), False


def _resolve_parametric(cfg, codes_wide, conditions, two_conditions, has_ordinal) -> bool:
    """Whether to use the parametric family. The user's explicit choice wins. AUTO prefers the
    fully-ordinal (nonparametric) family whenever an ordinal condition is present, and otherwise
    decides numeric normality by Shapiro-Wilk (on the paired differences for two conditions, per
    condition for three or more). ``codes_wide`` holds the raw numeric values in the AUTO/all-numeric
    case, so it is the right frame for that check."""
    if cfg.method == PairedMethod.PARAMETRIC.value:
        return True
    if cfg.method == PairedMethod.NON_PARAMETRIC.value:
        return False
    # AUTO: an ordinal is only treated numerically when the user explicitly asks for the parametric
    # family, so prefer the fully-ordinal family here.
    if has_ordinal:
        return False
    if two_conditions:
        diff = codes_wide[conditions[0]] - codes_wide[conditions[1]]
        return is_normal(diff)
    return all(is_normal(codes_wide[col]) for col in conditions)


def _to_long(wide: pd.DataFrame, conditions) -> pd.DataFrame:
    """Tidy long format (subject, condition, value) for the pingouin within-subject tests."""
    frame = wide[conditions].copy()
    frame[_SUBJECT] = frame.index
    return frame.melt(id_vars=_SUBJECT, value_vars=list(conditions), var_name=_CONDITION, value_name=_VALUE)


def _paired_plot_is_significant(wide: pd.DataFrame, conditions, parametric: bool, two_conditions: bool) -> bool:
    if two_conditions:
        if parametric:
            return stats.ttest_rel(wide[conditions[0]], wide[conditions[1]]).pvalue < 0.05
        return pg.wilcoxon(wide[conditions[0]], wide[conditions[1]])["p-val"].values[0] < 0.05
    if parametric:
        long = _to_long(wide, conditions)
        aov = pg.rm_anova(data=long, dv=_VALUE, within=_CONDITION, subject=_SUBJECT, correction=True, detailed=False)
        return _corrected_anova(aov, _mauchly(wide[conditions])[1])[0] < 0.05
    return stats.friedmanchisquare(*[wide[col] for col in conditions]).pvalue < 0.05


def _descriptives_table(data, wide: pd.DataFrame, conditions, numbering=None, parametric=False) -> HTMLTableV2:
    numbering = numbering if numbering is not None else ColumnNumbering([], False)
    table = HTMLTableV2(table_caption=t("paired.caption.descriptives"))
    table.add_title_row_apa(
        Row(
            [
                Cell(t("paired.col.condition")),
                Cell(t("paired.col.n"), center=True),
                Cell(t("common.mean"), center=True),
                Cell("SD", center=True),
                Cell(t("common.median"), center=True),
                Cell("IQR", center=True),
            ]
        )
    )
    supplement_rows = []
    for col in conditions:
        series = wide[col]
        is_ordinal = data[col].column_type == ColumnType.ORDINAL
        if parametric or not is_ordinal:
            # Numeric treatment (ordinals cast to their face values for the parametric family): every
            # cell is the ordinary arithmetic statistic.
            raw_mean = series.mean()
            raw_sd = series.std()
            raw_median = series.median()
            raw_iqr = series.quantile(0.75) - series.quantile(0.25)
            decimals = decimals_for_spread(raw_sd)
            mean, sd, median, iqr = (
                format_value_apa(value, decimals) for value in (raw_mean, raw_sd, raw_median, raw_iqr)
            )
        else:
            # Nonparametric (fully-ordinal) family: mean / SD are undefined on an ordinal scale (dash);
            # median / IQR map the order codes back to the face-value scale via the shared helper.
            raw_mean = raw_sd = raw_median = raw_iqr = None
            mean = MDASH
            sd = MDASH
            median, iqr = median_iqr_display(data, col, series)
        supplement_rows.append(
            {
                "condition": col,
                "n": len(series),
                "mean": raw_mean,
                "sd": raw_sd,
                "median": raw_median,
                "iqr": raw_iqr,
            }
        )
        table.add_single_row_apa(
            Row(
                [
                    Cell(numbering.label(col), push_to_left=True),
                    Cell(str(len(series)), center=True),
                    Cell(mean, center=True),
                    Cell(sd, center=True),
                    Cell(median, center=True),
                    Cell(iqr, center=True),
                ]
            )
        )
    table.table_note = numbering.append_to_note(table.table_note or "")
    table.add_numeric_supplement({"kind": "paired_descriptives", "rows": supplement_rows})
    return table


def _normality_table(wide: pd.DataFrame, conditions, two_conditions, verbal_indicators, numbering=None) -> HTMLTableV2:
    show_verbal = 1 if verbal_indicators else 0
    numbering = numbering if numbering is not None else ColumnNumbering([], False)
    table = HTMLTableV2(table_caption=t("paired.caption.normality"))
    table.add_title_row_apa(
        Row(
            [
                Cell(),
                Cell("W", center=True),
                Cell(t("common.p_value"), center=True),
            ]
            + [Cell(t("paired.col.normal"), center=True)] * show_verbal
        )
    )

    if two_conditions:
        diff = wide[conditions[0]] - wide[conditions[1]]
        w_stat, p_val = shapiro_wilk(diff)
        table.add_single_row_apa(
            Row(
                [
                    Cell(t("paired.row.differences"), push_to_left=True),
                    Cell(format_r_apa(w_stat, 3), center=True),
                    Cell(format_p_apa(p_val), center=True),
                ]
                + [Cell(t("verbal.yes") if p_val > 0.05 else t("verbal.no"), center=True)] * show_verbal
            )
        )
        table.add_numeric_supplement(
            {"kind": "paired_normality", "differences": {"w": float(w_stat), "p": float(p_val)}}
        )
        return table

    condition_rows = []
    for col in conditions:
        w_stat, p_val = shapiro_wilk(wide[col])
        condition_rows.append({"condition": col, "w": float(w_stat), "p": float(p_val)})
        table.add_single_row_apa(
            Row(
                [
                    Cell(numbering.label(col), push_to_left=True),
                    Cell(format_r_apa(w_stat, 3), center=True),
                    Cell(format_p_apa(p_val), center=True),
                ]
                + [Cell(t("verbal.yes") if p_val > 0.05 else t("verbal.no"), center=True)] * show_verbal
            )
        )

    # Sphericity (Mauchly) -- relevant only with 3+ conditions.
    mauchly_w, mauchly_p = _mauchly(wide[conditions])
    table.add_single_row_apa(
        Row(
            [
                Cell(t("paired.row.sphericity"), push_to_left=True),
                Cell(format_r_apa(mauchly_w, 3), center=True),
                Cell(format_p_apa(mauchly_p), center=True),
            ]
            + [Cell(assumption_met_verbal(mauchly_p), center=True)] * show_verbal
        )
    )
    table.table_note = numbering.append_to_note(table.table_note or "")
    table.add_numeric_supplement(
        {
            "kind": "paired_normality",
            "conditions": condition_rows,
            "sphericity": {"w": float(mauchly_w), "p": float(mauchly_p)},
        }
    )
    return table


def _result_table(
    caption, headers, values, test_result: TestResult, test_name, p_val, prose_detail=ProseDetail.NONE.value
) -> HTMLTableV2:
    """A single-row omnibus table: a header row, one statistics row, and the verbal summary (one test
    is one sentence, so it is the same at every report level)."""
    table = HTMLTableV2(table_caption=caption)
    table.add_title_row_apa(Row([Cell(label, center=True) for label in headers]))
    table.add_single_row_apa(Row([Cell(value, center=True) for value in values]))
    if prose_enabled(prose_detail):
        table.add_text(
            t(
                "paired.verbal.result",
                test=test_name,
                conclusion=significance_verbal(p_val),
                stats=str(test_result),
            )
        )
    return table


def _paired_t_test(result, wide, conditions, cfg):
    show_verbal = 1 if (cfg.effect_size and cfg.verbal_indicators) else 0
    a, b = conditions[0], conditions[1]
    diff = wide[a] - wide[b]
    t_res = stats.ttest_rel(wide[a], wide[b])
    t_stat, p_val, df = t_res.statistic, t_res.pvalue, len(wide) - 1
    cohen_dz = diff.mean() / diff.std()

    headers = ["t", "df", t("common.p_value")]
    values = [format_statistic_apa(t_stat), str(df), format_p_apa(p_val)]
    headers += [t("verbal.col_significant")] * (1 if cfg.verbal_indicators else 0)
    values += [significance_verbal(p_val)] * (1 if cfg.verbal_indicators else 0)
    headers += ["d<sub>z</sub>"] * (1 if cfg.effect_size else 0)
    values += [format_statistic_apa(cohen_dz)] * (1 if cfg.effect_size else 0)
    headers += [t("effect.col.magnitude")] * show_verbal
    values += [cohen_d_magnitude(cohen_dz)] * show_verbal

    if cfg.effect_size:
        test_result = TestResult(
            variable="", letter=["t", "d<sub>z</sub>"], statistic=[t_stat, cohen_dz], p=p_val, df=df
        )
    else:
        test_result = TestResult(variable="", letter="t", statistic=t_stat, p=p_val, df=df)

    table = _result_table(
        t("paired.caption.paired_t"),
        headers,
        values,
        test_result,
        t("paired.test.paired_t"),
        p_val,
        prose_detail=cfg.interpretation,
    )
    table.add_numeric_supplement(
        {
            "kind": "paired_t",
            "t": float(t_stat),
            "p": float(p_val),
            "df": int(df),
            "cohen_dz": float(cohen_dz),
        }
    )
    result.update_and_add_element(table, "paired omnibus")


def _wilcoxon_test(result, wide, conditions, cfg):
    show_verbal = 1 if (cfg.effect_size and cfg.verbal_indicators) else 0
    a, b = conditions[0], conditions[1]
    res = pg.wilcoxon(wide[a], wide[b])
    w_stat = res["W-val"].values[0]
    p_val = res["p-val"].values[0]
    rbc = res["RBC"].values[0]

    headers = ["W", t("common.p_value")]
    values = [format_statistic_apa(w_stat), format_p_apa(p_val)]
    headers += [t("verbal.col_significant")] * (1 if cfg.verbal_indicators else 0)
    values += [significance_verbal(p_val)] * (1 if cfg.verbal_indicators else 0)
    headers += ["r<sub>rb</sub>"] * (1 if cfg.effect_size else 0)
    values += [format_r_apa(rbc)] * (1 if cfg.effect_size else 0)
    headers += [t("effect.col.magnitude")] * show_verbal
    values += [correlation_magnitude(rbc)] * show_verbal

    if cfg.effect_size:
        test_result = TestResult(
            variable="", letter=["W", "r<sub>rb</sub>"], statistic=[w_stat, format_r_apa(rbc)], p=p_val
        )
    else:
        test_result = TestResult(variable="", letter="W", statistic=w_stat, p=p_val)

    table = _result_table(
        t("paired.caption.wilcoxon"),
        headers,
        values,
        test_result,
        t("paired.test.wilcoxon"),
        p_val,
        prose_detail=cfg.interpretation,
    )
    table.add_numeric_supplement({"kind": "wilcoxon", "w": float(w_stat), "p": float(p_val), "rbc": float(rbc)})
    result.update_and_add_element(table, "paired omnibus")


def _rm_anova(result, wide, conditions, cfg):
    show_verbal = 1 if (cfg.effect_size and cfg.verbal_indicators) else 0
    long = _to_long(wide, conditions)
    aov = pg.rm_anova(data=long, dv=_VALUE, within=_CONDITION, subject=_SUBJECT, correction=True, detailed=False)
    f_stat = aov["F"].values[0]
    mauchly_p = _mauchly(wide[conditions])[1]
    p_val, df1, df2, corrected = _corrected_anova(aov, mauchly_p)
    ng2 = aov["ng2"].values[0]
    p_gg = aov["p-GG-corr"].values[0]
    eps = aov["eps"].values[0]

    headers = ["F", "df1", "df2", t("common.p_value")]
    values = [format_statistic_apa(f_stat), df1, df2, format_p_apa(p_val)]
    headers += [t("verbal.col_significant")] * (1 if cfg.verbal_indicators else 0)
    values += [significance_verbal(p_val)] * (1 if cfg.verbal_indicators else 0)
    headers += ["&eta;&sup2;<sub>G</sub>"] * (1 if cfg.effect_size else 0)
    values += [format_r_apa(ng2)] * (1 if cfg.effect_size else 0)
    headers += [t("effect.col.magnitude")] * show_verbal
    values += [_eta_squared_magnitude(ng2)] * show_verbal

    if cfg.effect_size:
        test_result = TestResult(
            variable="",
            letter=["F", "&eta;&sup2;<sub>G</sub>"],
            statistic=[f_stat, format_r_apa(ng2)],
            p=p_val,
            df=df1,
            df2=df2,
        )
    else:
        test_result = TestResult(variable="", letter="F", statistic=f_stat, p=p_val, df=df1, df2=df2)

    table = _result_table(
        t("paired.caption.rm_anova"),
        headers,
        values,
        test_result,
        t("paired.test.rm_anova"),
        p_val,
        prose_detail=cfg.interpretation,
    )
    if np.isnan(mauchly_p):
        table.table_note = t("paired.note.gg_untested", eps=format_r_apa(eps))
    elif corrected:
        table.table_note = t("paired.note.gg_applied", p=format_p_apa_prose(mauchly_p), eps=format_r_apa(eps))
    else:
        table.table_note = t("paired.note.gg", p=format_p_apa_prose(p_gg), eps=format_r_apa(eps))
    table.add_numeric_supplement(
        {
            "kind": "rm_anova",
            "f": float(f_stat),
            "df1": float(aov["ddof1"].values[0]),
            "df2": float(aov["ddof2"].values[0]),
            "p": float(aov["p-unc"].values[0]),
            "ng2": float(ng2),
            "p_gg": float(p_gg),
            "eps": float(eps),
        }
    )
    result.update_and_add_element(table, "paired omnibus")

    if cfg.effect_size and p_val < 0.05:
        pairwise = pg.pairwise_tests(
            data=long, dv=_VALUE, within=_CONDITION, subject=_SUBJECT, padjust="holm", parametric=True
        )
        pair_p = {frozenset((row["A"], row["B"])): row["p-corr"] for _, row in pairwise.iterrows()}
        posthoc = _posthoc_table(
            conditions,
            lambda i, j: pair_p[frozenset((conditions[i], conditions[j]))],
            t("paired.caption.posthoc_param"),
            t("paired.posthoc.pairwise_t"),
            ColumnNumbering(list(conditions), enabled=bool(getattr(cfg, "number_columns", False))),
            prose_detail=cfg.interpretation,
        )
        posthoc.add_numeric_supplement(
            {
                "kind": "paired_posthoc_param",
                "pairs": {
                    f"{conditions[i]}__{conditions[j]}": float(pair_p[frozenset((conditions[i], conditions[j]))])
                    for i in range(len(conditions))
                    for j in range(i)
                },
            }
        )
        result.update_and_add_element(posthoc, "paired posthoc")


def _friedman(result, wide, conditions, cfg):
    show_verbal = 1 if (cfg.effect_size and cfg.verbal_indicators) else 0
    chi2, p_val = stats.friedmanchisquare(*[wide[col] for col in conditions])
    df = len(conditions) - 1
    kendall_w = chi2 / (len(wide) * (len(conditions) - 1))

    headers = ["&chi;&sup2;", "df", t("common.p_value")]
    values = [format_statistic_apa(chi2), str(df), format_p_apa(p_val)]
    headers += [t("verbal.col_significant")] * (1 if cfg.verbal_indicators else 0)
    values += [significance_verbal(p_val)] * (1 if cfg.verbal_indicators else 0)
    headers += ["W"] * (1 if cfg.effect_size else 0)
    values += [format_r_apa(kendall_w)] * (1 if cfg.effect_size else 0)
    headers += [t("effect.col.magnitude")] * show_verbal
    values += [_kendall_w_magnitude(kendall_w)] * show_verbal

    if cfg.effect_size:
        test_result = TestResult(
            variable="", letter=["&chi;&sup2;", "W"], statistic=[chi2, format_r_apa(kendall_w)], p=p_val, df=df
        )
    else:
        test_result = TestResult(variable="", letter="&chi;&sup2;", statistic=chi2, p=p_val, df=df)

    table = _result_table(
        t("paired.caption.friedman"),
        headers,
        values,
        test_result,
        t("paired.test.friedman"),
        p_val,
        prose_detail=cfg.interpretation,
    )
    table.add_numeric_supplement(
        {
            "kind": "friedman",
            "chi2": float(chi2),
            "df": int(df),
            "p": float(p_val),
            "kendall_w": float(kendall_w),
        }
    )
    result.update_and_add_element(table, "paired omnibus")

    if cfg.effect_size and p_val < 0.05:
        matrix = posthoc_nemenyi_friedman(wide[list(conditions)].to_numpy())
        posthoc = _posthoc_table(
            conditions,
            lambda i, j: matrix.iloc[i, j],
            t("paired.caption.posthoc_nonparam"),
            t("paired.posthoc.nemenyi"),
            ColumnNumbering(list(conditions), enabled=bool(getattr(cfg, "number_columns", False))),
            prose_detail=cfg.interpretation,
        )
        posthoc.add_numeric_supplement(
            {
                "kind": "paired_posthoc_nonparam",
                "pairs": {
                    f"{conditions[i]}__{conditions[j]}": float(matrix.iloc[i, j])
                    for i in range(len(conditions))
                    for j in range(i)
                },
            }
        )
        result.update_and_add_element(posthoc, "paired posthoc")


def _posthoc_table(
    conditions, get_p, caption, test_name, numbering=None, prose_detail=ProseDetail.NONE.value
) -> HTMLTableV2:
    """Lower-triangular matrix of pairwise p-values, plus a sentence listing the
    significant pairs (mirrors the t-test/ANOVA post-hoc tables)."""
    numbering = numbering if numbering is not None else ColumnNumbering([], False)
    table = HTMLTableV2(table_caption=caption)
    table.add_single_row_apa(
        Row([Cell()] + [Cell(t("common.p_value"), col_span=len(conditions), center=True, border_bottom=True)])
    )
    table.add_title_row_apa(Row([Cell()] + [Cell(numbering.label(name), center=True) for name in conditions]))

    items = []
    for i, name in enumerate(conditions):
        row = [Cell(numbering.label(name), push_to_left=True)]
        for j in range(i + 1):
            if i == j:
                row.append(Cell(MDASH, center=True))
            else:
                p_val = get_p(i, j)
                pair = [t("common.quoted", name=conditions[k]) for k in (i, j)]
                row.append(Cell(format_p_apa(p_val), center=True))
                items.append(
                    ReportItem(
                        label="&ndash;".join(pair),
                        significant=p_val < 0.05,
                        apa=format_p_apa_prose(p_val),
                        magnitude=1.0 - min(max(float(p_val), 0.0), 1.0),
                        notable=p_val < 0.05,
                    )
                )
        table.add_single_row_apa(Row(row))

    prose = summarize(items, prose_detail, noun="pairs")
    if prose:
        table.add_text(prose)
    note = t("common.column_numbering.legend", items=", ".join(numbering.label(name) for name in conditions))
    table.table_note = numbering.append_to_note(note)
    return table


def _add_plots(result, wide, conditions, y_axis_tick_labels):
    box_plot = create_box_plot(
        groups=[wide[col] for col in conditions],
        group_names=list(conditions),
        column=t("paired.plot.value_axis"),
        grouping_column=t("paired.plot.condition_axis"),
        y_axis_tick_labels=y_axis_tick_labels,
    )
    result.update_and_add_element(box_plot, "paired box_plot")


def _shared_ordinal_axis_tick_labels(data, wide, conditions):
    if not all(data[col].column_type == ColumnType.ORDINAL for col in conditions):
        return None
    # The box plot shares one value axis, so it can only be relabelled when every condition maps to the
    # same ordinal scale (its prescribed order, or the order inferred when none is stored).
    first_order = infer_ordinal_order(data[conditions[0]])
    if not first_order:
        return None
    if any(infer_ordinal_order(data[col]) != first_order for col in conditions[1:]):
        return None
    return ordinal_axis_tick_labels(
        data, conditions[0], pd.concat([wide[col] for col in conditions], ignore_index=True)
    )


def _eta_squared_magnitude(eta_sq) -> str:
    """Eta-squared bands: .01 small, .06 medium, .14 large (Cohen)."""
    if eta_sq < 0.01:
        return t("effect.magnitude.negligible")
    if eta_sq < 0.06:
        return t("effect.magnitude.small")
    if eta_sq < 0.14:
        return t("effect.magnitude.medium")
    return t("effect.magnitude.large")


def _kendall_w_magnitude(w) -> str:
    """Kendall's W agreement bands: .1 small, .3 moderate, .5 large."""
    if w < 0.1:
        return t("effect.magnitude.negligible")
    if w < 0.3:
        return t("effect.magnitude.small")
    if w < 0.5:
        return t("effect.magnitude.medium")
    return t("effect.magnitude.large")
