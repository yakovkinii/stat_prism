"""Nothing the user entered or computed is lost or changed on the way."""

import types

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
from scipy.stats import chi2

from src.common.constant import ColumnType
from src.data.data import Data, DataColumn
from src.data.data_manager import DATA_MANAGER
from src.savefile.json_store import adopt_computed_result, analysis_inputs
from src.savefile.versioning import migrate_project
from src.side_area_panel.modules.base.base import _SILENT_ELEMENTS
from src.side_area_panel.modules.common.prose import ProseDetail
from src.side_area_panel.modules.common.result.html_result import HTMLTableV2
from src.side_area_panel.modules.common.result.plot_result import Line, Scatter
from src.side_area_panel.modules.common.utility import unique_values
from src.side_area_panel.modules.correlation.correlation_main import _adjust_p_matrix
from src.side_area_panel.modules.dp_bootstrap.dp_bootstrap_main import _rebuild_series, dp_bootstrap_main
from src.side_area_panel.modules.dp_bootstrap.dp_bootstrap_result import BootstrapResult, BootstrapStudyConfig
from src.side_area_panel.modules.dp_manual_entry.dp_manual_entry_main import dp_manual_entry_main
from src.side_area_panel.modules.dp_manual_entry.dp_manual_entry_result import ManualEntryResult, ManualEntryStudyConfig
from src.side_area_panel.modules.dp_montecarlo.dp_montecarlo_main import dp_montecarlo_main
from src.side_area_panel.modules.dp_montecarlo.dp_montecarlo_result import MonteCarloResult, MonteCarloStudyConfig
from src.side_area_panel.modules.regression.regression_main import recalculate_regression_study
from src.side_area_panel.modules.regression.regression_result import RegressionResult, RegressionStudyConfig


def use(monkeypatch, frame, **types):
    data = Data.initialize_from_dataframe(frame)
    for name, column_type in types.items():
        data[name].column_type = column_type
    monkeypatch.setattr(DATA_MANAGER, "get_data_from_data_label", lambda data_label, current_result_id: data.copy())
    return data


def run(main, result):
    return main(_SILENT_ELEMENTS, result, lambda value: None)


def test_decimals_are_not_cut_from_a_whole_number_column():
    column = DataColumn.initialize_from_series(pd.Series([1, 2], name="a"))
    _rebuild_series(column, [1, 2, 2.5])
    assert list(column.data_series) == [1, 2, 2.5] and column.column_dtype == "float"
    column = DataColumn.initialize_from_series(pd.Series([1, 2], name="a"))
    _rebuild_series(column, [1, 2, 3.0])
    assert column.data_series.dtype.kind == "i" and column.column_dtype == "int"


def test_added_rows(monkeypatch):
    use(monkeypatch, pd.DataFrame({"a": [1, 2], "b": ["x", "y"]}), a=ColumnType.NUMERIC)
    rows = [{"a": "1,5", "b": "z"}, {"a": "many", "b": "x", "old name": "3"}, {"a": "nan"}, {"old name": ""}]
    result = run(dp_manual_entry_main, ManualEntryResult(1, 0, ManualEntryStudyConfig(rows=rows, schema=[])))
    added = result.data["a"].data_series.tolist()[2:]
    assert added[0] == 1.5 and all(np.isnan(added[1:]))
    not_numbers, unknown = result.warnings
    assert "a: many" in not_numbers and "a: nan" in not_numbers and "1,5" not in not_numbers
    assert unknown.endswith("- old name")


def test_empty_columns_take_the_type_of_their_entry_field(monkeypatch):
    use(monkeypatch, pd.DataFrame({name: pd.Series([], dtype="object") for name in ("name", "q1", "q2")}))
    schema = [{"name": "name", "mode": "free"}, {"name": "q1", "mode": "int"}, {"name": "q2", "mode": "float"}]
    rows = [{"name": "N", "q1": "3", "q2": "2,5"}, {"name": "A", "q1": "5"}]
    result = run(dp_manual_entry_main, ManualEntryResult(1, 0, ManualEntryStudyConfig(rows=rows, schema=schema)))
    added = result.data
    assert [added[name].column_type for name in ("name", "q1", "q2")] == [
        ColumnType.NOMINAL,
        ColumnType.NUMERIC,
        ColumnType.NUMERIC,
    ]
    assert added["q1"].data_series.tolist() == [3, 5] and added["q2"].data_series.tolist()[0] == 2.5
    # A text column with data stays text, whatever the entry field.
    use(monkeypatch, pd.DataFrame({"q1": ["often"]}))
    config = ManualEntryStudyConfig(rows=[{"q1": "3"}], schema=[{"name": "q1", "mode": "int"}])
    added = run(dp_manual_entry_main, ManualEntryResult(1, 0, config)).data
    assert added["q1"].column_type == ColumnType.NOMINAL and added["q1"].data_series.tolist() == ["often", "3"]


@pytest.mark.parametrize(
    "names, answers, incomplete, note",
    [
        (["N", "A", "B"], [2, 4, 3], "", ""),
        (["N", "A", "A"], [2, 4, 3], "- A", ""),
        (["N", "A", "B"], [np.nan, 4, 3], "- q1", ""),
        (["N", "A", "B"], [2, 4, np.nan], "", "- B: q1"),
        ([f"person {i}" for i in range(30)], range(30), "30 different values", ""),
    ],
)
def test_archetype_table_is_checked(monkeypatch, names, answers, incomplete, note):
    frame = pd.DataFrame({"name": names, "q1": list(answers), "q2": range(len(names))})
    use(monkeypatch, frame, q1=ColumnType.NUMERIC, q2=ColumnType.NUMERIC)
    archetypes = {"name_column": "name", "neutral": names[0], "correlations": []}
    config = MonteCarloStudyConfig(n_rows=50, seed=1, noise=1.0, archetypes=archetypes)
    result = run(dp_montecarlo_main, MonteCarloResult(1, 0, config))
    assert incomplete in result.error_message and bool(incomplete) == bool(result.error_message)
    assert note in "".join(result.notes) and bool(note) == bool(result.notes)
    assert (result.data.n_rows() == 50) == (not incomplete)


def test_bootstrap_of_an_older_project(monkeypatch):
    frame = pd.DataFrame({name: np.random.default_rng(i).integers(1, 6, 60) for i, name in enumerate("abcd")})
    use(monkeypatch, frame, **{name: ColumnType.NUMERIC for name in "abcd"})
    config = {
        "data_source": "Auto",
        "n_rows": 5,
        "seed": 3,
        "column_selector": [["a"], ["c"], ["d"]],
        "column_configs": [
            {"column": "a", "target": "c", "coefficient": "0.5"},
            {"column": "c", "target": None, "coefficient": "0.4"},
        ],
    }
    project = migrate_project({"results": [{"module": "BOOTSTRAP", "config": config}]}, "1.3.9")
    config = project["results"][0]["config"]
    assert [(s["column"], s["include"], s["target"]) for s in config["column_configs"]] == [
        ("d", True, None),
        ("c", True, "d"),
        ("a", True, "c"),
    ]
    result = run(dp_bootstrap_main, BootstrapResult(1, 0, BootstrapStudyConfig(**config)))
    added = result.data.get_dataframe(columns=list("abcd")).tail(5)
    assert added[["a", "c", "d"]].notna().all().all() and added["b"].isna().all()


@pytest.mark.parametrize("neutral", [0, 1])
def test_simulated_answers_use_the_whole_scale(monkeypatch, neutral):
    frame = pd.DataFrame({"name": ["N", "A"], "q1": [neutral, 4], "q2": [neutral, 3]})
    use(monkeypatch, frame, q1=ColumnType.NUMERIC, q2=ColumnType.NUMERIC)
    config = MonteCarloStudyConfig(
        n_rows=500, seed=1, noise=1.0, archetypes={"name_column": "name", "neutral": "N", "correlations": []}
    )
    result = run(dp_montecarlo_main, MonteCarloResult(1, 0, config))
    answers = result.data["q1"].data_series
    assert answers.min() == neutral and answers.max() == 4


def test_two_sets_of_variables_are_corrected_as_one_family():
    p = pd.DataFrame([[0.01, 0.04], [np.nan, 0.01]], index=["a", "b"], columns=["b", "c"])
    p.loc["b", "b"] = np.nan
    adjusted = _adjust_p_matrix(p, "Holm")
    assert adjusted.loc["a", "b"] == pytest.approx(0.03) and adjusted.loc["a", "c"] == pytest.approx(0.04)
    twice = pd.DataFrame([[np.nan, 0.02], [0.02, np.nan]], index=["a", "b"], columns=["a", "b"])
    assert _adjust_p_matrix(twice, "Holm").loc["a", "b"] == pytest.approx(0.02)  # the same pair, not two tests


def test_moderation_plot_uses_the_original_scale(monkeypatch):
    rng = np.random.default_rng(0)
    frame = pd.DataFrame({"x": rng.normal(50, 5, 80), "m": rng.normal(10, 2, 80)})
    frame["y"] = frame["x"] + frame["m"] + rng.normal(0, 1, 80)
    use(monkeypatch, frame, **{name: ColumnType.NUMERIC for name in "xmy"})
    config = RegressionStudyConfig(column_selector=[["y"], ["x"], ["m"], []], plots=True)
    result = run(recalculate_regression_study, RegressionResult(1, 0, config))
    items = [item for element in result.result_elements for item in getattr(element, "items", [])]
    drawn = [item for item in items if isinstance(item, (Line, Scatter))]
    assert len(drawn) == 4
    for item in drawn:
        assert min(item.x) == pytest.approx(frame["x"].min()) and max(item.x) == pytest.approx(frame["x"].max())


def test_influential_observations_are_all_counted(monkeypatch):
    rng = np.random.default_rng(1)
    frame = pd.DataFrame({"x": rng.standard_t(2, 600)})
    frame["y"] = frame["x"] + rng.standard_t(2, 600)
    use(monkeypatch, frame, x=ColumnType.NUMERIC, y=ColumnType.NUMERIC)
    config = RegressionStudyConfig(
        column_selector=[["y"], ["x"], [], []], diagnostics=True, interpretation=ProseDetail.FULL.value
    )
    result = run(recalculate_regression_study, RegressionResult(1, 0, config))
    model = sm.OLS(frame["y"], sm.add_constant(frame[["x"]])).fit()
    influence = model.get_influence()
    mahalanobis2 = ((frame["x"] - frame["x"].mean()) / frame["x"].std()) ** 2
    flagged = (
        (influence.cooks_distance[0] > 4 / 600)
        | (influence.hat_matrix_diag > 4 / 600)
        | (abs(influence.resid_studentized_internal) > 3)
        | (mahalanobis2 > chi2.ppf(0.999, 1))
    )
    assert flagged.sum() > 20
    text = "".join(str(getattr(element, "texts", "")) for element in result.result_elements)
    assert f"observations: {flagged.sum()} of 600" in text and "lists the 20 with" in text


def test_unique_values():
    assert unique_values(["a", "b", "a", "c"]) == ["a", "b", "c"]
    assert unique_values([2, 1, 2.0, 1]) == [2, 1]
    assert len(unique_values([np.nan, None, float("nan"), 1])) == 2


def test_undo_shows_the_earlier_result_and_notices_different_inputs():
    def study(columns):
        result = RegressionResult(3, 0, RegressionStudyConfig(column_selector=columns))
        result._saved_element_settings = {}  # set for every study read from a snapshot
        return result

    chain = types.SimpleNamespace(raw_data_result_id=1, data_chain=[1, 2])
    step = ManualEntryResult(2, 0, ManualEntryStudyConfig(rows=[]))
    computed = study([["a"], ["b"]])
    table = HTMLTableV2(table_caption="Default")
    computed.update_and_add_element(table, "table")
    computed.computed_from = analysis_inputs(chain, {2: step, 3: computed}, 3)
    table.table_caption.set_current_value("Edited later")

    shown = adopt_computed_result(study([["a"], ["b"]]), computed)
    assert shown.result_elements[-1] is table and table.table_caption.get_current_value() == "Default"
    assert shown.computed_from == analysis_inputs(chain, {2: step, 3: shown}, 3)
    changed_step = ManualEntryResult(2, 0, ManualEntryStudyConfig(rows=[{"a": "1"}]))
    assert shown.computed_from != analysis_inputs(chain, {2: changed_step, 3: shown}, 3)
    shown = adopt_computed_result(study([["a"], ["c"]]), computed)
    assert shown.computed_from != analysis_inputs(chain, {2: step, 3: shown}, 3)
