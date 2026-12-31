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
from scipy.optimize import brentq
from scipy.stats import norm
from scipy.stats import t as t_distribution
from statsmodels.stats.power import FTestAnovaPower, TTestIndPower, TTestPower

from src.common.decorators import log_function
from src.common.qcolor import Colors
from src.common.translations import t
from src.side_area_panel.modules.common.result.html_result import Cell, HTMLTableV2, Row
from src.side_area_panel.modules.common.result.plot_result import Line, LinePlotConfig, PlotV2, Scatter, reference_line
from src.side_area_panel.modules.common.utility import format_r_apa, format_value_apa
from src.side_area_panel.modules.power_analysis.power_analysis_result import (
    CHOICE_KEYS,
    EFFECT_SYMBOL,
    SOLVE_FOR,
    TAILS,
    TEST_TYPES,
    PowerAnalysisResult,
)


def _fail(result: PowerAnalysisResult, message: str) -> PowerAnalysisResult:
    """Show a validation message to the user and log it, then stop."""
    logging.warning("Power analysis: %s", message)
    result.set_error(message)
    return result


def _parse_float(text):
    try:
        value = float(str(text).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _parse_pos(text):
    value = _parse_float(text)
    return value if value is not None and value > 0 else None


# ----- Per-test power engines -----------------------------------------------------------
# Each engine exposes power(effect, n, alpha), nobs(effect, alpha, power) and
# effect(n, alpha, power); `n` is per-group for the t-tests/correlation and total N for ANOVA.


def _corr_power(effect, n, alpha, two_sided):
    """Power for a correlation test by Cohen's (1988) Fisher-z method, matching R's pwr.r.test:
    the Fisher z carries the small bias correction r/(2(n-1)), and the critical value comes from the
    t-distribution (df = n-2) converted to a correlation and then to Fisher z -- a more accurate
    approximation than a plain normal critical value."""
    if n <= 3:
        return np.nan
    r = min(abs(effect), 0.999)
    tside = 2 if two_sided else 1
    t_crit = t_distribution.ppf(1 - alpha / tside, df=n - 2)
    r_crit = np.sqrt(t_crit**2 / (t_crit**2 + n - 2))
    zr = np.arctanh(r) + r / (2 * (n - 1))
    zrc = np.arctanh(r_crit)
    return float(norm.cdf((zr - zrc) * np.sqrt(n - 3)))


def _corr_nobs(effect, alpha, power, two_sided):
    # The critical value depends on n, so (like pwr.r.test) solve for n numerically.
    r = abs(effect)
    if r == 0:
        return np.nan
    if _corr_power(r, 4, alpha, two_sided) >= power:  # the smallest sample is enough
        return 4.0
    try:
        return float(brentq(lambda n: _corr_power(r, n, alpha, two_sided) - power, 4 + 1e-10, 1e9))
    except ValueError:
        return np.nan


def _corr_effect(n, alpha, power, two_sided):
    # Invert the power function for r numerically (matching pwr.r.test's uniroot approach).
    if n <= 3:
        return np.nan
    try:
        return float(brentq(lambda r: _corr_power(r, n, alpha, two_sided) - power, 1e-10, 1 - 1e-10))
    except ValueError:
        return np.nan


def _anova_power(effect, n_total, alpha, k) -> float:
    return FTestAnovaPower().power(effect_size=abs(effect), nobs=n_total, alpha=alpha, k_groups=k)


def _anova_effect(n_total, alpha, power, k) -> float:
    """The f that gives ``power``. (The solver of statsmodels gives up on small samples.)"""
    upper = 1.0
    while _anova_power(upper, n_total, alpha, k) < power:
        upper *= 2
        if upper > 1000:
            return np.nan
    if _anova_power(1e-6, n_total, alpha, k) >= power:
        return np.nan
    return float(brentq(lambda f: _anova_power(f, n_total, alpha, k) - power, 1e-6, upper))


def _format_alpha(alpha) -> str:
    """Three decimals, or as many as it takes to show the level that was entered."""
    return format_r_apa(alpha, next((d for d in range(3, 9) if round(alpha, d) == alpha), 9))


def _format_effect(effect, is_corr, decimals=3) -> str:
    return format_r_apa(effect, decimals) if is_corr else format_value_apa(effect, decimals)


@log_function
def recalculate_power_analysis_study(elements, result: PowerAnalysisResult, update) -> PowerAnalysisResult:
    """Solve for sample size, power, or effect size for the chosen test, given the other
    three quantities. Builds a results table and a power-vs-sample-size curve. Unexpected
    exceptions are handled centrally by the panel's recalculate()."""
    cfg = result.config
    result.result_elements = []

    test = cfg.test_type or TEST_TYPES[0]
    solve_for = cfg.solve_for or SOLVE_FOR[0]
    two_sided = (cfg.tails or TAILS[0]) == TAILS[0]
    alt = "two-sided" if two_sided else "larger"
    is_anova = test == "One-way ANOVA"
    is_corr = test == "Correlation"
    symbol = EFFECT_SYMBOL[test]

    alpha = _parse_pos(cfg.alpha)
    if alpha is None or alpha >= 1:
        return _fail(result, t("power.error.alpha"))

    power = _parse_pos(cfg.power)
    effect = _parse_float(cfg.effect_size)
    n = _parse_pos(cfg.sample_size)
    if is_corr and solve_for != "Effect size" and effect is not None and abs(effect) >= 1:
        return _fail(result, t("power.error.correlation"))

    k = None
    if is_anova:
        k_val = _parse_pos(cfg.n_groups)
        k = int(round(k_val)) if k_val is not None else None
        if k is None or k < 2:
            return _fail(result, t("power.error.groups"))

    # The sample size is per group for the two-sample t-test and ANOVA; statsmodels takes the total for ANOVA.
    if solve_for != "Sample size":
        smallest = 4 if is_corr else 2
        if n is None or n < smallest:
            return _fail(result, t("power.error.sample", smallest=smallest))
        if is_anova:
            n *= k

    update(20)

    # --- Solve for the requested quantity ---------------------------------------------
    solved_label = ""
    solved_value = None
    n_per_group = None
    n_total = None
    try:
        if solve_for == "Sample size":
            if power is None or power >= 1:
                return _fail(result, t("power.error.power"))
            if effect is None or effect == 0:
                return _fail(result, t("power.error.effect"))
            if is_corr:
                raw = _corr_nobs(effect, alpha, power, two_sided)
            elif is_anova:
                raw = FTestAnovaPower().solve_power(
                    effect_size=abs(effect), nobs=None, alpha=alpha, power=power, k_groups=k
                )
            elif test == "Two-sample t-test":
                raw = TTestIndPower().solve_power(
                    effect_size=abs(effect), nobs1=None, alpha=alpha, power=power, ratio=1.0, alternative=alt
                )
            else:
                raw = TTestPower().solve_power(
                    effect_size=abs(effect), nobs=None, alpha=alpha, power=power, alternative=alt
                )
            if raw is None or not np.isfinite(raw):
                return _fail(result, t("power.error.unsolvable"))
            if is_anova:
                n_per_group = max(2, int(math.ceil(raw / k)))
                # The solver starts at 10 per group and stays there when a large effect needs fewer.
                while n_per_group > 2 and _anova_power(effect, (n_per_group - 1) * k, alpha, k) >= power:
                    n_per_group -= 1
                n_total = n_per_group * k
                solved_value, solved_label = n_total, t("power.solved.total_n")
            else:
                n_per_group = int(math.ceil(raw))
                n_total = n_per_group * (2 if test == "Two-sample t-test" else 1)
                solved_value = n_per_group
                solved_label = t("power.solved.group_n" if test == "Two-sample t-test" else "power.solved.n")

        elif solve_for == "Power":
            if effect is None or effect == 0:
                return _fail(result, t("power.error.effect"))
            if is_corr:
                solved_value = _corr_power(effect, n, alpha, two_sided)
            elif is_anova:
                solved_value = FTestAnovaPower().power(effect_size=abs(effect), nobs=n, alpha=alpha, k_groups=k)
            elif test == "Two-sample t-test":
                solved_value = TTestIndPower().power(
                    effect_size=abs(effect), nobs1=n, alpha=alpha, ratio=1.0, alternative=alt
                )
            else:
                solved_value = TTestPower().power(effect_size=abs(effect), nobs=n, alpha=alpha, alternative=alt)
            solved_label = t("power.solved.power")
            power = solved_value

        else:  # Effect size
            if power is None or power >= 1:
                return _fail(result, t("power.error.power"))
            if is_corr:
                solved_value = _corr_effect(n, alpha, power, two_sided)
            elif is_anova:
                solved_value = _anova_effect(n, alpha, power, k)
            elif test == "Two-sample t-test":
                solved_value = TTestIndPower().solve_power(
                    effect_size=None, nobs1=n, alpha=alpha, power=power, ratio=1.0, alternative=alt
                )
            else:
                solved_value = TTestPower().solve_power(
                    effect_size=None, nobs=n, alpha=alpha, power=power, alternative=alt
                )
            solved_label = t("power.solved.effect", symbol=symbol)
            effect = solved_value
    except Exception as e:  # statsmodels raises on impossible parameter combos
        logging.warning("Power analysis solver: %s", e)
        return _fail(result, t("power.error.unsolvable"))

    if solved_value is None or not np.isfinite(solved_value):
        return _fail(result, t("power.error.unsolvable"))

    update(60)

    # Resolve the n actually used for display / the curve.
    if solve_for == "Sample size":
        display_n = n_total if is_anova else n_per_group
    else:
        display_n = n
        if is_anova:
            n_total = n
            n_per_group = n / k

    # --- Results table -----------------------------------------------------------------
    table = HTMLTableV2(table_caption=t("power.caption", test=t(CHOICE_KEYS[test])))
    table.add_title_row_apa(Row([Cell(t("power.col.quantity")), Cell(t("power.col.value"), center=True)]))

    def _row(name, value, highlight=False):
        label = Cell(name, push_to_left=True)
        val = Cell(value, center=True)
        table.add_single_row_apa(Row([label, val]))

    _row(t("power.row.test"), t(CHOICE_KEYS[test]))
    _row(t("power.row.solve_for"), t(CHOICE_KEYS[solve_for]))
    if not is_anova:
        _row(t("power.row.tails"), t(CHOICE_KEYS[cfg.tails or TAILS[0]]))
    _row(t("power.row.alpha"), _format_alpha(alpha))
    _row(t("power.row.power"), format_r_apa(power, 3) if power is not None else "—")
    _row(t("power.row.effect", symbol=symbol), _format_effect(effect, is_corr) if effect is not None else "—")
    if is_anova:
        _row(t("power.row.groups"), str(k))
        _row(t("power.row.total_n"), str(int(math.ceil(n_total))) if n_total is not None else "—")
        _row(t("power.row.group_n"), str(int(math.ceil(n_per_group))) if n_per_group is not None else "—")
    else:
        _row(_n_label(test), str(int(math.ceil(display_n))) if display_n is not None else "—")

    # Solved-value highlight row (as prose, so it stands out regardless of theme).
    if solve_for == "Effect size":
        solved_text = f"{solved_label}: {symbol} = {_format_effect(solved_value, is_corr)}"
    elif solve_for == "Power":
        solved_text = f"{solved_label}: {format_r_apa(solved_value, 3)}"
    else:
        solved_text = f"{solved_label}: {int(solved_value)}"
    table.add_text(f"<b>{solved_text}.</b> " + _interpretation(solve_for, solved_value, symbol, is_corr))
    table.add_numeric_supplement(
        {
            "kind": "power_analysis",
            "test": test,
            "solve_for": solve_for,
            "solved_value": float(solved_value),
            "n_total": (float(n_total) if n_total is not None else None),
            "n_per_group": (float(n_per_group) if n_per_group is not None else None),
            "power": (float(power) if power is not None else None),
            "effect": (float(effect) if effect is not None else None),
            "alpha": float(alpha),
        }
    )
    result.update_and_add_element(table, "power table")
    update(75)

    # --- Power-vs-sample-size curve ----------------------------------------------------
    curve = _power_curve(test, effect, alpha, two_sided, k, display_n, power, is_anova, is_corr, alt, symbol)
    if curve is not None:
        result.update_and_add_element(curve, "power curve")

    result.title_context = f"{t(CHOICE_KEYS[test])} — {t(CHOICE_KEYS[solve_for])}"
    update(100)
    return result


def _n_label(test) -> str:
    return t("power.row.group_n" if test == "Two-sample t-test" else "power.row.n")


def _interpretation(solve_for, value, symbol, is_corr) -> str:
    if solve_for == "Sample size":
        return t("power.report.sample_size")
    if solve_for == "Power":
        if value >= 0.8:
            return t("power.report.adequate")
        return t("power.report.underpowered")
    return t("power.report.effect", symbol=symbol, value=_format_effect(value, is_corr))


def _power_curve(test, effect, alpha, two_sided, k, solved_n, target_power, is_anova, is_corr, alt, symbol):
    """Power as a function of sample size at the resolved effect size, with a horizontal
    target-power line and a marker at the resolved n."""
    if effect is None or effect == 0 or solved_n is None or not np.isfinite(solved_n):
        return None

    upper = max(int(solved_n * 2), 40)
    lower = max(4, int(solved_n * 0.1)) if is_corr else 2
    xs = np.unique(np.linspace(lower, upper, 60).astype(int))
    xs = xs[xs > (3 if is_corr else 1)]
    if len(xs) < 2:
        return None

    def power_at(n):
        try:
            if is_corr:
                return _corr_power(effect, n, alpha, two_sided)
            if is_anova:
                return FTestAnovaPower().power(effect_size=abs(effect), nobs=n, alpha=alpha, k_groups=k)
            if test == "Two-sample t-test":
                return TTestIndPower().power(effect_size=abs(effect), nobs1=n, alpha=alpha, ratio=1.0, alternative=alt)
            return TTestPower().power(effect_size=abs(effect), nobs=n, alpha=alpha, alternative=alt)
        except Exception:
            return np.nan

    ys = np.array([power_at(n) for n in xs], dtype=float)

    colors = Colors()
    x_axis = t("power.row.total_n") if is_anova else _n_label(test)
    items = [
        Line(
            x=xs.astype(float),
            y=ys,
            label=t("power.solve.power"),
            legend_string=t("power.solve.power"),
            config=LinePlotConfig(color=colors.get_color_list()),
        ),
        Scatter(x=xs.astype(float), y=ys, label=t("power.solve.power")),
    ]
    if target_power is not None and np.isfinite(target_power):
        items.append(
            reference_line(
                np.array([float(xs.min()), float(xs.max())]),
                np.array([float(target_power), float(target_power)]),
                label=t("power.plot.target", power=format_r_apa(target_power, 2)),
                legend_string=t("power.plot.target", power=format_r_apa(target_power, 2)),
                classic_color_index=1,
            )
        )

    title = t("power.plot.title", symbol=symbol, effect=_format_effect(effect, is_corr, 2))
    return PlotV2(
        items=items,
        title=title,
        plot_title=title,
        x_axis_title=x_axis,
        y_axis_title=t("power.row.power"),
    )
