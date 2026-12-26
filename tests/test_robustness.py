"""Awkward input must give a clear result or a clear message, never a wrong one."""

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from scipy.stats import multivariate_normal

from src.common import ui_theme
from src.common.constant import MDASH
from src.data.data import Data
from src.main_area_panel.ui_main_area import MainAreaClass
from src.pyside_ext.markup import escape_stray_less_than
from src.side_area_panel.modules.base.base import BaseModulePanel
from src.side_area_panel.modules.common.mathematics.bivariate_normal import bivariate_normal_cdf
from src.side_area_panel.modules.common.mathematics.correlation.correlation import calculate_correlations
from src.side_area_panel.modules.common.result.html_result import Cell, HTMLTableV2, Row
from src.side_area_panel.modules.common.result.registry import RESULTS
from src.side_area_panel.modules.common.utility import format_statistic_apa, format_value_apa
from src.side_area_panel.modules.common.verbal.effect_size import cohen_d_magnitude
from src.side_area_panel.modules.common.verbal.significance import significance_verbal
from src.side_area_panel.modules.correlation.correlation_result import CorrelationType
from src.side_area_panel.modules.descriptive.plot import MAX_HISTOGRAM_BARS, histogram_bar_count
from src.side_area_panel.modules.dp_formula.dp_formula_main import formula_problem
from src.side_area_panel.modules.exploratory_factor_analysis.exploratory_factor_analysis_main import (
    PrincipalAxisFactorAnalyzer,
)
from src.side_area_panel.modules.raw_data.raw_data_ui import _read_stats_file

COLUMNS = ["q1", "my column", "mail @", "What's up?"]


@pytest.mark.parametrize("text", ["<18", "A<B", "x<y&raquo;", "a <b and c> d", "5 < 6"])
def test_less_than_in_names_and_answers_is_kept(text):
    assert escape_stray_less_than(f"<td>{text}</td>") == f"<td>{text.replace('<', '&lt;')}</td>"


def test_own_markup_is_left_alone():
    html = '<div style="color: red"><b>r<sub>rb</sub></b><br><img src="data:x" alt="p"></div><!-- c --><hr/>'
    assert escape_stray_less_than(html) == html


@pytest.mark.parametrize(
    "formula",
    ["q1 / 10", "`my column` * 2", "`mail @` + 1", "`What's up?` + q1", "q1 == 'a@b'", "q1.mean()", "log(q1)"],
)
def test_formulas_that_calculate(formula):
    assert formula_problem(formula, COLUMNS) == ""


@pytest.mark.parametrize(
    "formula",
    ["@pd", "q1.to_csv('x')", "q1.values.tofile('x')", "q1.agg('to_csv')", "q1.__class__", "q1 = 5", "q1 +", "`no`"],
)
def test_formulas_that_are_refused(formula):
    assert formula_problem(formula, COLUMNS)


def test_undefined_is_a_dash_not_a_verdict():
    assert significance_verbal(np.nan) == cohen_d_magnitude(np.nan) == MDASH
    assert format_statistic_apa(-0.001) == "0.00"
    assert format_value_apa(-0.6) == "-0.6"


@pytest.mark.parametrize("kind", list(CorrelationType))
def test_correlation_with_nothing_to_correlate(kind):
    frame = pd.DataFrame({"x": [0, 1] * 5, "same": [1] * 10, "empty": [np.nan] * 10})
    correlations, p_values, _ = calculate_correlations(frame, kind)
    assert correlations.isna().all().all() and p_values.isna().all().all()


@pytest.mark.parametrize("missing", ["data_source", "column_selector"])
def test_study_that_was_never_set_up_is_not_computed(monkeypatch, missing):
    config = SimpleNamespace(**{"data_source": "Auto", "column_selector": [["x"]], missing: None})
    panel = SimpleNamespace(
        root_class=SimpleNamespace(main_area_panel=SimpleNamespace(data_processing_objects={})),
        main_function=lambda **kwargs: pytest.fail("computed without settings"),
    )
    monkeypatch.setitem(RESULTS, -1, SimpleNamespace(config=config, data=Data([])))
    BaseModulePanel.recompute_from_config(panel, -1)


def test_tiny_bin_width_is_noticed():
    assert histogram_bar_count(pd.Series([0.0, 5e9]), 1) > MAX_HISTOGRAM_BARS
    assert histogram_bar_count(pd.Series([0.0, 5e9]), None) == 0


@pytest.mark.parametrize("rho", [-0.99, -0.4, 0.0, 0.7, 0.99])
def test_bivariate_normal(rho):
    for h, k in ((0.0, 0.0), (0.0, 1.2), (-1.5, 0.3), (2.0, -2.0)):
        expected = multivariate_normal(cov=[[1, rho], [rho, 1]]).cdf([h, k])
        assert float(bivariate_normal_cdf(h, k, rho)) == pytest.approx(expected, abs=1e-5)


def test_principal_axis_from_a_correlation_matrix():
    loadings = np.array([0.8, 0.7, 0.6, 0.5])
    correlation = np.outer(loadings, loadings)
    np.fill_diagonal(correlation, 1.0)
    analyzer = PrincipalAxisFactorAnalyzer(n_factors=1, rotation=None, is_corr_matrix=True)
    analyzer.fit(correlation)
    assert np.abs(analyzer.loadings_[:, 0]) == pytest.approx(loadings, abs=1e-4)


def test_sas_transport_file(tmp_path):
    pyreadstat = pytest.importorskip("pyreadstat")
    path = str(tmp_path / "data.xpt")
    pyreadstat.write_xport(pd.DataFrame({"age": [20.0, 31.0]}), path, file_format_version=5)
    assert _read_stats_file(path)["age"].tolist() == [20, 31]


def test_report_declares_its_encoding(monkeypatch):
    monkeypatch.setitem(RESULTS, -1, SimpleNamespace(title="Кореляція", result_elements=[]))
    card = SimpleNamespace(preamble_html=lambda: "Filters: age")
    report = MainAreaClass._build_report_html(SimpleNamespace(data_analysis_objects={-1: card}))
    assert "charset=utf-8" in report.split("<body>")[0] and "Кореляція" in report and "Filters: age" in report


def test_copied_tables_do_not_depend_on_the_theme():
    table = HTMLTableV2(rows=[Row([Cell("a")]), Row([Cell("b")])])
    assert "2px solid black" in table.get_html() and ui_theme.DARK["table_rule"] not in table.get_html()


def test_dark_screen_recolors_only_lines_and_errors(monkeypatch):
    monkeypatch.setattr(ui_theme, "ACTIVE_THEME", ui_theme.DARK)
    html = '<td style="border-top: 2px solid black;">solid black</td>'
    assert ui_theme.result_html_for_screen(html) == '<td style="border-top: 2px solid #888888;">solid black</td>'
