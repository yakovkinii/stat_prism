"""Statistics that are undefined, or defined only on a shared scale, are not reported as ordinary results."""

import html
import importlib
import re

import numpy as np
import pandas as pd
import pingouin as pg
import pytest

from src.common.constant import MDASH, ColumnType
from src.common.languages import LANGUAGE, Languages
from src.data.data import Data
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.normality import is_normal, process_normality_check, shapiro_wilk
from src.side_area_panel.modules.common.prose import ProseDetail
from src.side_area_panel.modules.common.verbal.effect_size import correlation_magnitude
from src.side_area_panel.modules.mean_comparison.anova import _posthoc_text

ORDINAL = ColumnType.ORDINAL
PARAMETRIC = "Parametric (paired t / RM-ANOVA)"
RNG = np.random.default_rng(0)
STUDIES = {  # study: (folder, result class, settings class, function)
    "paired": ("paired", "PairedResult", "PairedStudyConfig", "recalculate_paired_study"),
    "groups": (
        "mean_comparison",
        "MeanComparisonResult",
        "MeanComparisonStudyConfig",
        "recalculate_mean_comparison_study",
    ),
    "regression": ("regression", "RegressionResult", "RegressionStudyConfig", "recalculate_regression_study"),
    "contingency": ("contingency", "ContingencyResult", "ContingencyStudyConfig", "recalculate_contingency_study"),
    "correlation": ("correlation", "CorrelationResult", "CorrelationStudyConfig", "recalculate_correlation_study"),
    "cfa": ("confirmatory_factor_analysis", "CFAResult", "CFAStudyConfig", "recalculate_cfa_study"),
    "sem": ("general_sem", "GeneralSEMResult", "GeneralSEMStudyConfig", "recalculate_general_sem_study"),
    "efa": (
        "exploratory_factor_analysis",
        "FactorAnalysisResult",
        "FactorAnalysisStudyConfig",
        "recalculate_factor_analysis_study",
    ),
    "cluster": (
        "cluster_analysis",
        "ClusterAnalysisResult",
        "ClusterAnalysisConfig",
        "recalculate_cluster_analysis_study",
    ),
    "power": ("power_analysis", "PowerAnalysisResult", "PowerAnalysisStudyConfig", "recalculate_power_analysis_study"),
    "reliability": ("reliability", "ReliabilityResult", "ReliabilityStudyConfig", "recalculate_reliability_study"),
}


@pytest.fixture
def study(monkeypatch):
    def run(name, frame=None, types=None, orders=None, **config):
        folder, result_class, config_class, function = STUDIES[name]
        module = f"src.side_area_panel.modules.{folder}.{folder}"
        results = importlib.import_module(module + "_result")
        if frame is not None:
            data = Data.initialize_from_dataframe(pd.DataFrame(frame))
            for column in data.columns:
                column.column_type = (types or {}).get(column.column_name, column.column_type)
                column.order = dict((orders or {}).get(column.column_name, {}))
            monkeypatch.setattr(DATA_MANAGER, "get_data_from_data_label", lambda *args, **kwargs: data)
        config = {"interpretation": ProseDetail.FULL.value, "verbal_indicators": True, "effect_size": True, **config}
        settings = getattr(results, config_class)
        known = {field: value for field, value in config.items() if hasattr(settings, field)}
        result = getattr(results, result_class)(1, 0, settings(**known))
        result = getattr(importlib.import_module(module + "_main"), function)(None, result, lambda value: None)
        return html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"</?su[bp]>", "", result.get_html())))

    LANGUAGE.set_language(Languages("en"))
    yield run
    LANGUAGE.set_language(Languages("en"))


# ---------------------------------------------------------------- repeated measures
def paired(study, frame, method="Detect automatically", kind=ORDINAL, **options):
    settings = {"column_selector": [list(frame)], "method": method, "assumption_checks": "Yes"}
    return study("paired", frame, {name: kind for name in frame}, **{**settings, **options})


def test_ordinal_conditions_share_one_scale(study):
    before = np.tile([1, 2, 3, 4, 5], 8)
    after = np.clip(before + RNG.integers(0, 3, 40), 3, 5)
    third = np.clip(before + RNG.integers(0, 2, 40), 2, 5)
    frame = {"a": before.astype(str), "b": after.astype(str), "c": third.astype(str)}
    effect = pg.wilcoxon(before, after)["RBC"].iloc[0]
    assert effect < 0
    two = paired(study, {name: frame[name] for name in "ab"})
    assert f"rrb = {effect:.2f}".replace("-0.", "-.") in two
    chi2 = pg.friedman(pd.DataFrame({"a": before, "b": after, "c": third}), method="chisq")["Q"].iloc[0]
    assert f"= {chi2:.2f}" in paired(study, frame)


def test_prescribed_orders_of_the_conditions_are_combined(study):
    frame = {"a": ["low", "mid"] * 10, "b": ["mid", "high"] * 10}
    orders = {"a": {"low": 1, "mid": 2}, "b": {"mid": 1, "high": 2}}
    assert "cannot be compared" not in paired(study, frame, orders=orders)
    contradicting = {"a": {"low": 1, "mid": 2, "high": 3}, "b": {"high": 1, "mid": 2, "low": 3}}
    assert "cannot be compared" in paired(study, frame, orders=contradicting)
    reversed_numbers = {"a": ["5", "4"] * 10, "b": ["4", "3"] * 10}
    orders = {"a": {"5": 1, "4": 2}, "b": {"4": 1, "3": 2}}
    assert "cannot be compared" not in paired(study, reversed_numbers, orders=orders)


def test_repeated_measures_without_error_variance(study):
    a = RNG.normal(size=12)
    same = paired(study, {"a": a, "b": a, "c": a}, PARAMETRIC, ColumnType.NUMERIC)
    shifted = paired(study, {"a": a, "b": a + 1, "c": a + 2}, PARAMETRIC, ColumnType.NUMERIC)
    assert "identical" in same and "same in every row" in shifted
    assert "identical" in paired(study, {name: ["1", "2"] * 6 for name in "abc"})


def test_violated_sphericity_is_corrected(study):
    subject = np.random.default_rng(3).normal(size=14)
    noise = np.random.default_rng(4).normal(size=(3, 14)) * np.array([[0.1], [0.1], [3.0]])
    frame = {"a": subject + noise[0], "b": subject + noise[1] + 0.05, "c": subject + noise[2] + 1.6}
    text = paired(study, frame, PARAMETRIC, ColumnType.NUMERIC)
    assert "so the df and p are Greenhouse" in text and "F(2, 26)" not in text


# ---------------------------------------------------------------- groups
def groups(study, frame, method="Detect automatically"):
    names = [name for name in frame if name != "g"]
    return study(
        "groups",
        frame,
        column_selector=[names, ["g"]],
        method=method,
        assumption_checks="Yes",
        grouping_missing="Skip missing",
    )


def test_a_column_gets_one_test(study):
    skewed = np.exp(np.random.default_rng(1).normal(size=60) * 1.5) + np.repeat([0, 3], 30)
    text = groups(study, {"skewed": skewed, "g": ["x"] * 30 + ["y"] * 30})
    assert "U = " in text and "t(" not in text
    assert "\u201cskewed\u201d is not normally distributed" in text.replace("  ", " ")


def test_welch_with_a_constant_group(study):
    text = groups(
        study,
        {"v": [3] * 6 + [1, 2, 3, 4, 5, 6] + [2, 3, 4, 5, 6, 8], "g": list("aaaaaabbbbbbcccccc")},
        "Parametric inhomogeneous (Welch's)",
    )
    assert "= 1.000" not in text and "cannot be calculated for “v”" in text


def test_post_hoc_without_a_significant_pair():
    assert "no significant difference between any two groups" in _posthoc_text("Tukey", "v", ["a", "b"], [], None)


# ---------------------------------------------------------------- regression
def regression(study, frame, model, **options):
    predictors = [name for name in frame if name != "y"]
    return study("regression", frame, column_selector=[["y"], predictors, [], []], model_type=model, **options)


def test_separated_outcome_groups(study):
    x = np.arange(20)
    label = np.where(x > 9, "yes", "no")
    for frame in ({"y": label, "x": x}, {"y": label, "x": x, "z": RNG.normal(size=20)}):
        assert "cannot be estimated" in regression(study, frame, "Logistic (binary)")
    quasi = {"y": ["yes"] * 20 + ["yes", "no"] * 10, "x": [1] * 20 + [0] * 20}
    assert "cannot be estimated" in regression(study, quasi, "Logistic (binary)")
    noisy = np.where(np.arange(200) / 40 + RNG.normal(size=200) > 2.5, "yes", "no")
    for scale in (1, 1000):  # the units do not matter
        assert "z = " in regression(study, {"y": noisy, "x": np.arange(200) / scale}, "Logistic (binary)")


def test_a_missing_outcome_is_not_a_category(study):
    x = RNG.normal(size=60)
    binary = np.where(x + RNG.normal(size=60) > 0, "yes", "no").astype(object)
    binary[:3] = ""
    assert "z = " in regression(study, {"y": binary, "x": x}, "Logistic (binary)")


def test_moderate_collinearity_is_not_called_low(study):
    x = RNG.normal(size=100)
    frame = {"y": RNG.normal(size=100), "x": x, "z": x + RNG.normal(size=100) * 0.42}
    text = regression(study, frame, "Linear (OLS)", diagnostics=True)
    assert "Moderate multicollinearity" in text and "below 5" not in text


# ---------------------------------------------------------------- tables
def test_exact_mcnemar_has_no_chi_square(study):
    counts = {("a", "a"): 20, ("a", "b"): 15, ("b", "a"): 3, ("b", "b"): 22}
    rows = [pair for pair, count in counts.items() for _ in range(count)]
    frame = {"x": [row[0] for row in rows], "y": [row[1] for row in rows]}
    text = study("contingency", frame, column_selector=[["x"], ["y"]], mcnemar=True)
    assert "exact test, p < .01" in text and "= 3.00" not in text


def test_correlation_with_a_constant(study):
    frame = {"a": [1.0] * 10, "b": np.arange(10.0)}
    text = study("correlation", frame, column_selector=[["a", "b"], [], []], correlation_type="Pearson")
    assert "could not be calculated" in text and "not significant" not in text


# ---------------------------------------------------------------- factor models
def items(n=300):
    correlation = [[1, 0.4, 0.3], [0.4, 1, 0.5], [0.3, 0.5, 1]]
    factors = RNG.multivariate_normal([0] * 3, correlation, n)
    return {f"q{i}": 0.7 * factors[:, i // 4] + RNG.normal(size=n) * 0.71 for i in range(12)}


def test_second_order_model(study):
    frame, options = items(), {"allow_factor_correlation": True, "second_order": True}
    factors = [[f"q{i}" for i in range(j, j + 4)] for j in (0, 4, 8)]
    text = study("cfa", frame, column_selector=factors, **options)
    assert "is .00" not in text and "A second-order factor accounts" in text
    text = study("cfa", frame, column_selector=factors[:2], **options)
    assert "needs at least three factors" in text and "A second-order factor accounts" not in text


@pytest.mark.parametrize("model", ["cfa", "sem"])
def test_models_whose_fit_cannot_be_tested(study, model):
    frame = items()
    text = study(model, frame, column_selector=[["q0", "q1", "q2"]], n_factors=1, paths=[])
    assert "its fit cannot be tested" in text and "poor" not in text and "inf" not in text and "\u221e" not in text
    text = study(model, frame, column_selector=[["q0", "q1"]], n_factors=1, paths=[])
    assert "more parameters than the data can determine" in text


def test_efa_with_a_duplicated_item(study):
    frame = {name: values for name, values in list(items().items())[:6]}
    frame["copy"] = frame["q0"]
    options = {"correlation_method": "Pearson", "method": "Minimum Residual (MINRES)", "n_factors": 2}
    text = study("efa", frame, column_selector=[list(frame)], **options)
    assert "unacceptable" not in text
    assert "cannot be assessed" in text or "could not be extracted" in text


# ---------------------------------------------------------------- other
def test_only_clusters_that_exist_are_reported(study):
    frame = {"ID": range(6), **{name: [1.0, 1.0, 1.0, 5.0, 5.0, 5.0] for name in "abc"}}
    for method in ("Hierarchical", "KMeans"):
        text = study("cluster", frame, column_selector=[list("abc")], method=method, n_clusters=4, linkage="Single")
        assert "A 2-cluster solution" in text and "Only 2 of the 4" in text


def test_smallest_anova_sample_for_a_very_large_effect(study):
    text = study("power", test_type="One-way ANOVA", solve_for="Sample size", effect_size="3", n_groups="3")
    assert " 6 " in text and " 30 " not in text


def test_reliability_names_its_correlation(study):
    frame = {name: values for name, values in list(items().items())[:4]}
    ordinal = {name: pd.cut(values, 5, labels=False).astype(str) for name, values in frame.items()}
    text = study(
        "reliability",
        ordinal,
        {name: ORDINAL for name in ordinal},
        column_selector=[list(ordinal)],
        correlation_type="Kendall tau c",
    )
    assert "Pearson" not in text and "Kendall" in text


def test_magnitude_words_in_ukrainian():
    LANGUAGE.set_language(Languages("ua"))
    try:
        assert correlation_magnitude(0.9) == "\u0441\u0438\u043b\u044c\u043d\u0430"
    finally:
        LANGUAGE.set_language(Languages("en"))


def test_identical_answers_are_not_normally_distributed():
    values = pd.Series([3.0] * 10)
    assert not is_normal(values) and all(np.isnan(shapiro_wilk(values)))
    df = pd.DataFrame({"score": [3.0] * 10 + list(np.linspace(1, 9, 10)), "group": ["a"] * 10 + ["b"] * 10})
    normal, not_normal, table = process_normality_check(df, ["score"], "group", verbal_indicators=True)
    assert (normal, not_normal) == ([], ["score"])
    assert MDASH in table.get_html()
