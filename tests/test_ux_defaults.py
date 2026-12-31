"""Calculate Scale with several scales, the removal defaults, group names, p-values, older projects."""

import types

import pandas as pd
import pytest

from src.common.constant import ID_COLUMN_NAME, ColumnType
from src.common.ui_theme import WORD_JOINER, result_html_for_screen
from src.data.data import Data, DataColumn
from src.data.data_manager import DATA_MANAGER
from src.savefile.versioning import migrate_project
from src.side_area_panel.iispwac.iispwac_schema_editor import _infer
from src.side_area_panel.modules.base.base import _SILENT_ELEMENTS
from src.side_area_panel.modules.common.cleaning_logic import (
    CHECK_DUPLICATES,
    CHECK_LONGSTRING,
    CHECK_LOWVAR,
    CHECK_MISSING,
    detect_response_quality,
)
from src.side_area_panel.modules.common.outlier_logic import detect_grouped_outliers, detect_univariate_outliers
from src.side_area_panel.modules.common.prose import ProseDetail
from src.side_area_panel.modules.common.utility import format_p_apa, format_p_apa_prose, format_r_apa
from src.side_area_panel.modules.common.verbal.compact import ReportItem, summarize
from src.side_area_panel.modules.correlation.correlation_result import CorrelationType
from src.side_area_panel.modules.correlation.report import get_report
from src.side_area_panel.modules.dp_calculate_scale.dp_calculate_scale_main import dp_calculate_scale_main
from src.side_area_panel.modules.dp_calculate_scale.dp_calculate_scale_result import (
    SCALE_FIELDS,
    CalculateScaleResult,
    CalculateScaleStudyConfig,
    combine_scales,
    scale_configs,
)
from src.side_area_panel.modules.dp_group.dp_group_main import dp_group_main
from src.side_area_panel.modules.dp_group.dp_group_result import GroupValuesResult, GroupValuesStudyConfig
from src.side_area_panel.modules.dp_impute.dp_impute_main import dp_impute_main
from src.side_area_panel.modules.dp_impute.dp_impute_result import ImputeResult, ImputeStudyConfig
from src.side_area_panel.modules.dp_outliers.dp_outliers_main import dp_outliers_main
from src.side_area_panel.modules.dp_outliers.dp_outliers_result import OutliersResult, OutliersStudyConfig
from src.side_area_panel.modules.dp_response_quality.dp_response_quality_main import dp_response_quality_main
from src.side_area_panel.modules.dp_response_quality.dp_response_quality_result import (
    ResponseQualityResult,
    ResponseQualityStudyConfig,
)
from src.side_area_panel.modules.general_sem.general_sem_main import _fit_prose
from src.side_area_panel.modules.power_analysis.power_analysis_main import recalculate_power_analysis_study
from src.side_area_panel.modules.power_analysis.power_analysis_result import (
    PowerAnalysisResult,
    PowerAnalysisStudyConfig,
)
from src.side_area_panel.modules.registry import ModuleRegistry
from src.side_area_panel.modules.registry_injector import inject_classes_to_module_registry
from src.side_area_panel.modules.regression.regression_main import _coefficient_pair, _odds_ratio_text
from src.side_area_panel.modules.reliability.reliability_main import _is_higher

FRAME = pd.DataFrame(
    {
        "a": [0, 1, 2, 4, 4],
        "b": [0, 1, 2, 4, 4],
        "c": [4, 1, 0, 4, 4],
        "d": [1.0, None, 3.0, 4.0, 4.0],
    }
)


def numeric_data(frame):
    data = Data.initialize_from_dataframe(frame)
    for column in data.columns:
        column.column_type = ColumnType.NUMERIC
    ids = DataColumn.initialize_from_series(pd.Series(range(1, len(frame) + 1), name=ID_COLUMN_NAME))
    ids.column_type = ColumnType.ID
    data.add_column_first(ids)
    return data


@pytest.fixture(autouse=True)
def source_data(monkeypatch):
    data = numeric_data(FRAME.copy())
    monkeypatch.setattr(DATA_MANAGER, "get_data_from_data_label", lambda data_label, current_result_id: data.copy())
    return data


def calculate(config):
    result = CalculateScaleResult(1, 0, config)
    result = dp_calculate_scale_main(_SILENT_ELEMENTS, result, lambda value: None)
    result.update_description()
    return result


def scale(name, questions, inverted=(), **settings):
    return {"name": name, "column_selector": [list(questions), list(inverted)], **settings}


def values(result, column):
    return result.data[column].data_series.tolist()


@pytest.mark.parametrize("active", [0, 1, 2])
def test_scales_do_not_affect_each_other(active):
    items = [
        scale("AB", ["a", "b"], ["c"]),
        scale("C", ["c", "a"], questions_action="Delete"),
        scale("Again", ["a"], ["c"], method="Mean"),
    ]
    result = calculate(combine_scales(items, active, "Auto"))
    assert result.error_message == ""
    assert values(result, "AB") == [0, 5, 8, 8, 8]
    assert values(result, "C") == [4, 2, 2, 8, 8]
    assert values(result, "Again") == [0, 2, 3, 2, 2]
    names = result.data.column_names()
    assert "a" not in names and "c" not in names  # deleted by the scale C; AB saved its inverted copy
    assert values(result, "c (inverted)") == [0, 3, 4, 0, 0]
    assert result.title == "Scales: AB, C, Again"


def test_column_shared_by_two_scales_is_inverted_once():
    items = [scale("One", ["a"], ["c"]), scale("Two", ["b"], ["c"])]
    result = calculate(combine_scales(items, 0, "Auto"))
    assert values(result, "c (inverted)") == [0, 3, 4, 0, 0]
    assert result.data["c (inverted)"].inverted
    assert result.data.column_names().count("c") == 1 and "c (inverted) (2)" not in result.data.column_names()


def test_saving_inverted_questions():
    saved = calculate(CalculateScaleStudyConfig(**scale("S", ["a"], ["c"], inverted_suffix="_r"))).data
    assert saved.column_names().index("c_r") == saved.column_names().index("c") + 1
    assert (saved["c"].inverted, saved["c_r"].inverted) == (False, True)
    replaced = calculate(CalculateScaleStudyConfig(**scale("S", ["a"], ["c"], keep_original=False))).data
    assert "c (inverted)" in replaced.column_names() and "c" not in replaced.column_names()
    none = calculate(CalculateScaleStudyConfig(**scale("S", ["a"], ["c"], save_inverted=False)))
    assert none.data.column_names() == [ID_COLUMN_NAME, "a", "b", "c", "S", "d"]
    named = calculate(CalculateScaleStudyConfig(**scale("S", ["a"], ["c"], questions_action="Auto-rename"))).data
    assert {"S Q1", "S Q2", "S Q2 (inverted)"} <= set(named.column_names())
    assert (
        "suffix" in calculate(CalculateScaleStudyConfig(**scale("S", ["a"], ["c"], inverted_suffix=" "))).error_message
    )


@pytest.mark.parametrize("keep", [True, False])
def test_same_question_inverted_with_different_references(keep):
    def two(**second):
        first = scale("One", ["a"], ["c"], flip_reference=4, keep_original=keep)
        return calculate(combine_scales([first, scale("Two", ["b"], ["c"], keep_original=keep, **second)], 0, "Auto"))

    clash = two(flip_reference=5)
    assert "c: One (4), Two (5)" in clash.error_message
    assert clash.data.column_names() == [ID_COLUMN_NAME, "a", "b", "c", "d"]  # nothing was done
    assert two(flip_reference=4).error_message == ""
    assert two(flip_reference=5, save_inverted=False).error_message == ""
    apart = two(flip_reference=5, inverted_suffix="_5")
    assert apart.error_message == "" and ("c" in apart.data.column_names()) == keep
    assert values(apart, "c (inverted)") == [0, 3, 4, 0, 0] and [v for v in values(apart, _find(apart, "_5"))] == [
        1,
        4,
        5,
        1,
        1,
    ]


def _find(result, suffix):
    return next(name for name in result.data.column_names() if name.endswith(suffix))


def test_project_of_1_4_0_still_replaces_inverted_questions():
    old = {"replace_flipped": True, "inverted_label": "inverted"}
    step = {"items": [{}, scale("Two", ["a"], ["b"])], "active": 0}  # as made by a factor analysis
    result = calculate(CalculateScaleStudyConfig(**scale("One", ["a"], ["c"]), **old, scales=step))
    assert {"b (inverted)", "c (inverted)"} < set(result.data.column_names())
    assert not {"b", "c"} & set(result.data.column_names())
    off = calculate(
        CalculateScaleStudyConfig(**scale("S", ["a"], ["c"]), inverted_label="flipped", replace_flipped=False)
    )
    assert off.data.column_names() == [ID_COLUMN_NAME, "a", "b", "c", "S", "d"]


def test_project_of_1_4_0_keeps_the_first_inversion_of_a_question():
    old = {"replace_flipped": True, "inverted_label": "flipped"}
    step = {"items": [{}, scale("Two", ["b"], ["c"], flip_reference=6, inverted_label="inverted")], "active": 0}
    config = CalculateScaleStudyConfig(**scale("One", ["a"], ["c"]), **old, scales=step)
    items = [{field: getattr(one, field) for field in SCALE_FIELDS} for one in scale_configs(config)]
    for saved in (config, combine_scales(items, 1, "Auto", first_inversion_wins=True)):
        result = calculate(saved)
        assert result.error_message == ""
        assert result.data.column_names() == [ID_COLUMN_NAME, "a", "b", "c (flipped)", "Two", "One", "d"]
        assert values(result, "c (flipped)") == [0, 3, 4, 0, 0]
    items[1]["inverted_suffix"] = "_6"  # asked for by the user since
    assert "_6" in "".join(calculate(combine_scales(items, 0, "Auto", True)).data.column_names())


def test_unfinished_scale_keeps_the_others():
    result = calculate(combine_scales([scale("AB", ["a", "b"]), {}], 1, "Auto"))
    assert result.incomplete and "Scale 2 (unnamed)" in result.error_message
    assert values(result, "AB") == [0, 2, 4, 8, 8]


def test_real_problem_is_an_error():
    result = calculate(combine_scales([scale("a", ["a"]), {}], 0, "Auto"))
    assert not result.incomplete and "already exists" in result.error_message


def test_reference_off_the_scale_is_noted():
    assert calculate(CalculateScaleStudyConfig(**scale("S", ["a"], ["c"], flip_reference=4))).notes == []
    assert "-8 to -4" in calculate(CalculateScaleStudyConfig(**scale("S", ["a"], ["c"], flip_reference=-4))).notes[0]


def test_title_typed_by_the_user_stays():
    result = calculate(CalculateScaleStudyConfig(**scale("S", ["a"])))
    assert result.title == "Scale: S"
    result.title = "Mine"
    result.config.name = "T"
    result.update_description()
    assert result.title == "Mine"


def test_reasons():
    data = DATA_MANAGER.get_data_from_data_label(data_label="Auto", current_result_id=1)
    columns = ["a", "b", "c", "d"]
    ids = data.get_id_series().tolist()
    assert detect_response_quality(data, CHECK_DUPLICATES, columns, 50) == {ids[4]: f"same answers as {ids[3]}"}
    assert detect_response_quality(data, CHECK_LONGSTRING, columns, 75) == {
        ids[1]: "3 of 4 identical in a row",
        ids[3]: "4 of 4 identical in a row",
        ids[4]: "4 of 4 identical in a row",
    }
    assert detect_response_quality(data, CHECK_MISSING, columns, 25) == {ids[1]: "1 of 4 blank"}
    assert detect_response_quality(data, CHECK_LOWVAR, columns, 100)[ids[3]] == "4 of 4 answers the same"


def quality(config):
    return dp_response_quality_main(_SILENT_ELEMENTS, ResponseQualityResult(1, 0, config), lambda value: None)


def test_nobody_is_removed_until_ticked():
    settings = types.SimpleNamespace(column_selector=[["a", "b", "c", "d"]], check=CHECK_LONGSTRING, threshold=75)
    result = quality(ResponseQualityStudyConfig(**vars(settings)))
    assert (result.flagged_count, result.removed_count, result.data.n_rows()) == (3, 0, 5)
    ticked = DATA_MANAGER.get_data_from_data_label(data_label="Auto", current_result_id=1).get_id_series().tolist()[3]
    assert quality(ResponseQualityStudyConfig(**vars(settings), remove_list=[ticked])).removed_ids == [ticked]


def test_older_project_still_removes_all_but_the_unticked():
    ids = DATA_MANAGER.get_data_from_data_label(data_label="Auto", current_result_id=1).get_id_series().tolist()
    old = {
        "column_selector": [["a", "b", "c", "d"]],
        "check": CHECK_LONGSTRING,
        "threshold": 75,
        "remove_list": [ids[1]],
    }
    project = migrate_project({"results": [{"module": "RESPONSE_QUALITY", "config": old}]}, "1.3.9")
    result = quality(ResponseQualityStudyConfig(**project["results"][0]["config"]))
    assert result.removed_ids == [ids[3], ids[4]]


def outliers(config):
    return dp_outliers_main(_SILENT_ELEMENTS, OutliersResult(1, 0, config), lambda value: None)


def test_outliers_are_only_suggested():
    data = numeric_data(pd.DataFrame({"x": [1.0, 2, 3, 2, 1, 2, 3, 99], "g": list("aaaabbbb")}))
    ids = data.get_id_series().tolist()
    assert detect_univariate_outliers(data, ["x"], "IQR") == {ids[7]: "99 (above 4.875)"}
    assert detect_univariate_outliers(data, ["x"], "Z-score") == {}
    assert list(detect_grouped_outliers(data, ["x"], "g", "IQR")) == [ids[7]]


def test_outliers_default_and_older_projects(monkeypatch):
    data = numeric_data(pd.DataFrame({"x": [1.0, 2, 3, 2, 1, 2, 3, 99]}))
    monkeypatch.setattr(DATA_MANAGER, "get_data_from_data_label", lambda **kwargs: data)
    config = {"column_selector": [["x"]], "method": "IQR"}
    result = outliers(OutliersStudyConfig(**config))
    assert (result.flagged_count, result.removed_count) == (1, 0)
    for module in ("OUTLIERS", "GROUPED_OUTLIERS", "TWO_D_OUTLIERS"):
        project = migrate_project({"results": [{"module": module, "config": dict(config)}]}, "1.3.9")
        assert project["results"][0]["config"]["remove_by_default"] is True
    old = migrate_project({"results": [{"module": "OUTLIERS", "config": config}]}, "1.3.9")["results"][0]["config"]
    assert outliers(OutliersStudyConfig(**old)).removed_count == 1


@pytest.mark.parametrize(
    "side, new, old",
    [
        ("Higher group", ["under 2", "2 to under 4", "4 or more"], "under 2, 2 to 4, 4 or more"),
        ("Lower group", ["2 or less", "over 2 to 4", "over 4"], "2 or less, 2 to 4, over 4"),
    ],
)
def test_group_names(monkeypatch, side, new, old):
    data = numeric_data(pd.DataFrame({"x": [1.0, 2, 3, 4, 5]}))
    monkeypatch.setattr(DATA_MANAGER, "get_data_from_data_label", lambda **kwargs: data)
    config = {"column_selector": [["x"]], "thresholds": "4, 2", "split_side": side}

    def groups(settings):
        result = dp_group_main(_SILENT_ELEMENTS, GroupValuesResult(1, 0, settings), lambda value: None)
        return result.data["x (group)"].data_series.tolist(), result.group_labels

    low, middle, high = new
    expected = [low, middle, middle, high, high] if side == "Higher group" else [low, low, middle, middle, high]
    assert groups(GroupValuesStudyConfig(**config)) == (expected, new)
    migrated = migrate_project({"results": [{"module": "GROUP_VALUES", "config": config}]}, "1.3.9")["results"][0]
    assert migrated["config"]["names"] == old
    assert groups(GroupValuesStudyConfig(**migrated["config"]))[1] == old.split(", ")


def test_p_values():
    assert [format_p_apa(p) for p in (0.0004, 0.0049, 0.0312, 0.2)] == [
        "&lt;&nbsp;.001",
        "&lt;&nbsp;.01",
        "&lt;&nbsp;.05",
        ".200",
    ]
    assert format_p_apa(0.2, add_equals=True) == "= .200"
    assert [format_p_apa_prose(p) for p in (0.0312, 0.2)] == ["p &lt; .05", "p = .200"]


@pytest.mark.parametrize("module", list(ModuleRegistry), ids=lambda module: module.name)
def test_every_study_can_be_created_and_loaded(module):
    inject_classes_to_module_registry()
    item = module.value
    result = item.result_class(unique_id=1, settings_panel_index=0, config=item.config_class())
    result.update_description()


def test_mean_of_a_text_column_is_noted(monkeypatch):
    data = numeric_data(pd.DataFrame({"text": ["x", None, "y"], "number": [1.0, None, 3.0]}))
    monkeypatch.setattr(DATA_MANAGER, "get_data_from_data_label", lambda data_label, current_result_id: data.copy())
    config = ImputeStudyConfig(column_selector=[["text", "number"]], method="Mean")
    result = dp_impute_main(_SILENT_ELEMENTS, ImputeResult(1, 0, config), lambda value: None)
    assert result.filled_count == 1 and not result.error_message
    assert len(result.notes) == 1 and "text" in result.notes[0] and "number" not in result.notes[0].split(":")[1]


@pytest.mark.parametrize("value, text", [(0.031, ".03"), (-0.3, "-.30"), (0.0, ".00"), (1.0, "1.00"), (10.25, "10.25")])
def test_no_leading_zero(value, text):
    assert format_r_apa(value) == text


@pytest.mark.parametrize(
    "values, column_type, mode, choices",
    [
        (["no", "yes", "no"], ColumnType.NOMINAL, "choice", ["no", "yes"]),
        (["no", None, "yes"], ColumnType.NOMINAL, "free", []),
        ([str(i) + "x" for i in range(10)], ColumnType.NOMINAL, "free", []),
        ([], ColumnType.NOMINAL, "free", []),
        ([1, 2, 2], ColumnType.NUMERIC, "int", []),
        ([1.5, 2.0], ColumnType.NUMERIC, "float", []),
    ],
)
def test_add_rows_offers_choices_at_once(values, column_type, mode, choices):
    column = DataColumn.initialize_from_series(pd.Series(values, name="q", dtype=None if values else str))
    column.column_type = column_type
    assert _infer(column) == {"name": "q", "mode": mode, "values": choices}


def test_add_rows_keeps_the_order_of_ordinal_answers():
    column = DataColumn.initialize_from_series(pd.Series(["often", "never", "rarely"], name="q"))
    column.column_type = ColumnType.ORDINAL
    column.order = {"never": 1, "rarely": 2, "often": 3}
    assert _infer(column)["values"] == ["never", "rarely", "often"]


@pytest.mark.parametrize("noun", ["correlations", "comparisons", "pairs", "predictors"])
@pytest.mark.parametrize("detail", [level for level in ProseDetail if level != ProseDetail.NONE])
def test_one_result_is_not_all_or_none(noun, detail):
    for significant in (True, False):
        text = summarize([ReportItem("X", significant, "p = .5")], detail, noun=noun)
        assert "X (p = .5)" in text and ("not" in text) != significant
        assert not any(word in text for word in ("All", "No ", "most", "strongest", "found"))


def test_exceptions_are_named_once():
    items = [ReportItem(name, name != "D", f"p{name}") for name in "ABCD"]
    text = summarize(items, ProseDetail.FULL, noun="predictors")
    assert text.count("D (pD)") == 1 and "remaining" not in text


@pytest.mark.parametrize("p, text", [(0.03, "very weak"), (0.4, "not significant")])
def test_two_variables_at_the_key_level(p, text):
    names = ["a", "b"]
    r, ps, df = (pd.DataFrame([[1, v], [v, 1]], index=names, columns=names) for v in (0.08, p, 600))
    assert text in get_report(names, r, ps, df, ProseDetail.KEY, CorrelationType.PEARSON)


def test_anova_sample_size_is_per_group():
    from_groups = run_power(test_type="One-way ANOVA", solve_for="Power", sample_size="30", n_groups="3")
    assert from_groups["n_total"] == 90 and from_groups["n_per_group"] == 30
    needed = run_power(test_type="One-way ANOVA", solve_for="Sample size", power="0.8", n_groups="4")
    assert needed["n_total"] == 4 * needed["n_per_group"]


def run_power(**settings):
    config = PowerAnalysisStudyConfig(alpha="0.05", effect_size="0.25", tails="Two-sided", **settings)
    result = PowerAnalysisResult(1, 0, config)
    recalculate_power_analysis_study(None, result, lambda _: None)
    return result.numeric_supplements()[0]


def test_screen_text_keeps_numbers_without_a_leading_zero_together():
    screen = result_html_for_screen("<td>p &lt; .001, r = -.23, d = 0.45, [.12, .34]</td>")
    joined = "." + WORD_JOINER
    expected = f"<td>p &lt; {joined}001, r = -{joined}23, d = 0.45, [{joined}12, {joined}34]</td>"
    assert screen == expected.replace(" &lt; ", "&nbsp;&lt;&nbsp;").replace(" = ", "&nbsp;=&nbsp;")


def test_sem_wording_does_not_claim_cutoffs_that_are_missed():
    fit = pd.Series({"CFI": 0.970, "TLI": 0.953, "RMSEA": 0.076})
    assert "not all meet the stricter cut-offs" in _fit_prose(fit, ProseDetail.FULL.value)
    assert "worth interpreting" in _fit_prose(fit.replace(0.076, 0.050), ProseDetail.FULL.value)
    assert "falls short" in _fit_prose(fit.replace(0.076, 0.120), ProseDetail.FULL.value)


def test_key_findings_name_the_strongest_result_when_none_is_large():
    items = [
        ReportItem("A and B", True, "r = -.33", 0.33),
        ReportItem("A and C", False, "r = .01", 0.01),
    ]
    assert "A and B" in summarize(items, ProseDetail.KEY.value, noun="correlations")


def test_reliability_improves_only_when_the_reported_value_is_higher():
    assert not _is_higher(0.8799, 0.8761)
    assert _is_higher(0.891, 0.876)
    assert not _is_higher(float("nan"), 0.876)


@pytest.mark.parametrize(
    "b, se, text",
    [
        (1.234, 0.2, ("1.23", "0.20")),
        (0.0123, 0.0034, ("0.012", "0.003")),
        (-0.0004, 0.0002, ("-0.0004", "0.0002")),
        (0.0, 0.5, ("0.00", "0.50")),
        (1e-9, 0.1, ("0.0000", "0.1000")),
    ],
)
def test_small_coefficients_get_more_decimals(b, se, text):
    assert _coefficient_pair(b, se) == text


@pytest.mark.parametrize("b, text", [(0.0001, "1.0001"), (-7.0, "0.001"), (1.0, "2.72"), (0.0, "1.00")])
def test_odds_ratios_get_more_decimals(b, text):
    assert _odds_ratio_text(b) == text


def test_one_remaining_result():
    items = [ReportItem("A", True, "pA"), ReportItem("C", False, "pC")]
    assert "C (pC) was not statistically significant" in summarize(items, ProseDetail.FULL, noun="predictors")
