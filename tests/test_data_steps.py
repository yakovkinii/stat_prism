"""Data steps must not change, drop or misread values without saying so."""

import numpy as np
import pandas as pd
import pytest

from src.common.constant import ColumnType
from src.data.data import Data
from src.data.data_manager import DATA_MANAGER, DataManager
from src.savefile.versioning import _migrate_group_names
from src.side_area_panel.modules.base.base import _SILENT_ELEMENTS
from src.side_area_panel.modules.common.cleaning_logic import (
    CHECK_LONGSTRING,
    CHECK_LOWVAR,
    CHECK_MISSING,
    detect_response_quality,
)
from src.side_area_panel.modules.common.outlier_logic import detect_nd_outliers, plain_number
from src.side_area_panel.modules.dp_bootstrap.dp_bootstrap_main import dp_bootstrap_main
from src.side_area_panel.modules.dp_bootstrap.dp_bootstrap_result import BootstrapResult, BootstrapStudyConfig
from src.side_area_panel.modules.dp_formula.dp_formula_main import dp_formula_main
from src.side_area_panel.modules.dp_formula.dp_formula_result import FormulaResult, FormulaStudyConfig
from src.side_area_panel.modules.dp_group.dp_group_main import _auto_labels
from src.side_area_panel.modules.dp_impute.dp_impute_main import dp_impute_main
from src.side_area_panel.modules.dp_impute.dp_impute_result import ImputeResult, ImputeStudyConfig
from src.side_area_panel.modules.dp_preprocess.dp_preprocess_main import dp_preprocess_main
from src.side_area_panel.modules.dp_preprocess.dp_preprocess_result import PreprocessResult, PreprocessStudyConfig
from src.side_area_panel.modules.dp_split_multiselect.dp_split_multiselect_result import split_separator
from src.side_area_panel.modules.raw_data.raw_data_ui import _read_delimited

TEXT, ORDINAL, NUMERIC = ColumnType.NOMINAL, ColumnType.ORDINAL, ColumnType.NUMERIC


def make(columns, kind=None, orders=None):
    data = Data.initialize_from_dataframe(pd.DataFrame(columns))
    for column in data.columns:
        if kind is not None:
            column.column_type, column.is_numeric = kind, kind == NUMERIC
        column.order = dict((orders or {}).get(column.column_name, {}))
    ids = pd.DataFrame({"ID": range(1, len(next(iter(columns.values()))) + 1)})
    id_column = Data.initialize_from_dataframe(ids)["ID"]
    id_column.column_type = ColumnType.ID
    data.add_column_first(id_column)
    return data


@pytest.fixture
def run(monkeypatch):
    def run_step(main, result, data):
        monkeypatch.setattr(DATA_MANAGER, "get_data_from_data_label", lambda *args, **kwargs: data.copy())
        return main(_SILENT_ELEMENTS, result, lambda value: None)

    return run_step


def preprocess(run, data, *specs):
    return run(dp_preprocess_main, PreprocessResult(2, 0, PreprocessStudyConfig("Auto", list(specs))), data)


def impute(run, data, **config):
    return run(dp_impute_main, ImputeResult(2, 0, ImputeStudyConfig(column_selector=[["q"]], **config)), data)


# ---------------------------------------------------------------- import
def test_csv_with_a_separator_after_the_last_value(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("age,sex,q1\n21,1,5,\n30,2,4,\n", encoding="utf-8")
    assert _read_delimited(path, ",").to_dict("list") == {"age": [21, 30], "sex": [1, 2], "q1": [5, 4]}
    path.write_text("a;b\n1,5;2\n2,5;3\n", encoding="utf-8")
    with pytest.raises(pd.errors.ParserError):
        _read_delimited(path, ",")


def test_none_is_an_answer(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("social,income\nNone,NA\nFacebook,5\n", encoding="utf-8")
    frame = _read_delimited(path, ",")
    assert frame["social"].tolist() == ["None", "Facebook"] and np.isnan(frame["income"][0])


def test_code_numbers_too_long_for_an_integer_are_kept():
    assert make({"code": [9999999999999999999, 1]})["code"].data_series.tolist() == ["9999999999999999999", "1"]


# ---------------------------------------------------------------- categories
def test_a_blank_cell_is_not_a_category():
    data = make({"q": ["1", "2", "10", " ", "3"]}, ORDINAL)
    codes = data.get_series(column="q", map_ordinal=True)
    assert codes.tolist()[:3] == [1, 2, 4] and np.isnan(codes.iloc[3])


def test_a_category_recoded_to_missing_has_no_rank(run):
    data = make({"q": ["x", "z", "1", "2", "3"]}, ORDINAL, {"q": {"3": 1, "2": 2, "1": 3, "x": 4, "z": 5}})
    spec = {"original": "q", "type": ORDINAL.value, "mapping": [["x", ""], ["z", None]]}
    codes = preprocess(run, data, spec).data.get_series(column="q", map_ordinal=True)
    assert np.isnan(codes.iloc[0]) and np.isnan(codes.iloc[1]) and codes.tolist()[2:] == [3, 2, 1]


def test_order_after_swapping_two_answers(run):
    data = make({"q": ["low", "high", "mid"]})
    spec = {
        "original": "q",
        "type": ORDINAL.value,
        "mapping": [["low", "high"], ["high", "low"]],
        "order": ["low", "mid", "high"],
    }
    assert preprocess(run, data, spec).data["q"].order == {"low": 1, "mid": 2, "high": 3}


def test_renaming_to_a_name_in_use_keeps_both_columns(run):
    data = make({"a": [1, 2], "b": [4, 5]})
    result = preprocess(run, data, {"original": "a", "type": NUMERIC.value, "new_name": "b"})
    assert result.data.column_names() == ["ID", "b (2)", "b"] and result.data["b"].data_series.tolist() == [4, 5]


def test_swapping_two_names(run):
    data = make({"a": [1, 2], "b": [4, 5]})
    specs = [{"original": x, "type": NUMERIC.value, "new_name": y} for x, y in ("ab", "ba")]
    result = preprocess(run, data, *specs)
    assert result.data["b"].data_series.tolist() == [1, 2] and result.data["a"].data_series.tolist() == [4, 5]


def test_infinite_values_do_not_stop_preprocess(run):
    result = preprocess(run, make({"a": [1.0, np.inf]}), {"original": "a", "type": NUMERIC.value, "new_name": "z"})
    assert result.data["z"].data_series.tolist() == [1.0, np.inf]


def test_changes_for_a_column_that_is_gone_are_reported(run):
    assert "q3" in preprocess(run, make({"a": [1, 2]}), {"original": "q3", "type": NUMERIC.value}).error_message
    config = BootstrapStudyConfig(n_rows=5, column_configs=[{"column": "q3", "include": True}])
    assert "q3" in run(dp_bootstrap_main, BootstrapResult(2, 0, config), make({"a": [1, 2]})).error_message


# ---------------------------------------------------------------- impute, formula, groups
def test_impute_never_erases_answers(run):
    result = impute(run, make({"q": ["12", "15", "n/a ", ""]}), method="Mean")
    assert result.data["q"].data_series.tolist() == ["12", "15", "n/a ", ""] and result.notes


def test_impute_with_a_constant(run):
    numbers = make({"q": [1.0, 2.0, np.nan]})
    assert impute(run, numbers, method="Constant value", constant_value="2,5").data["q"].data_series.iloc[2] == 2.5
    wrong = impute(run, numbers, method="Constant value", constant_value="unknown")
    assert wrong.error_message and np.isnan(wrong.data["q"].data_series.iloc[2])
    ordinal = make({"q": ["low", "high", ""]}, ORDINAL, {"q": {"low": 1, "high": 2}})
    filled = impute(run, ordinal, method="Constant value", constant_value="mid").data
    assert filled.get_series(column="q", map_ordinal=True).tolist() == [1, 2, 3]


def test_formula_says_when_it_joined_text(run):
    config = FormulaStudyConfig(new_name="s", formula="a + b")
    assert run(dp_formula_main, FormulaResult(2, 0, config), make({"a": ["3"], "b": ["4"]})).notes
    assert not run(dp_formula_main, FormulaResult(2, 0, config), make({"a": [3], "b": [4]})).notes


def test_formula_notes_rows_without_a_result(run):
    config = FormulaStudyConfig(new_name="s", formula="a / b")
    divided = run(dp_formula_main, FormulaResult(2, 0, config), make({"a": [1.0, 2.0], "b": [0.0, 4.0]}))
    assert np.isnan(divided.data["s"].data_series.iloc[0]) and "division by zero: 1" in divided.notes[0]
    config = FormulaStudyConfig(new_name="s", formula="a > 30")
    compared = run(dp_formula_main, FormulaResult(2, 0, config), make({"a": [25.0, 40.0, np.nan]}))
    assert "missing answer" in compared.notes[0]


def test_impute_keeps_all_digits(run):
    filled = impute(run, make({"q": ["1234567", "1234569", "", "1234571"]}, TEXT), method="Median")
    assert filled.data["q"].data_series.iloc[2] == "1234569"


@pytest.mark.parametrize("entered, used", [(None, ","), ("", ","), (" ", " "), ("; ", ";"), ("|", "|")])
def test_separator(entered, used):
    assert split_separator(entered) == used


def test_plain_number():
    assert [plain_number(v) for v in (99000.0, 53987.5, 1501987.2, 3.14159, 0.5, -12.0)] == [
        "99000",
        "53988",
        "1501987",
        "3.142",
        "0.5",
        "-12",
    ]


def test_group_names_with_large_borders():
    assert _auto_labels([1000000.0, 1000001.0], False)[1] == "1000000 to under 1000001"
    entry = {"module": "GROUP_VALUES", "config": {"thresholds": "1000000"}}
    _migrate_group_names({"results": [entry]})
    assert entry["config"]["names"] == "under 1e+06, 1e+06 or more"
    entry = {"module": "GROUP_VALUES", "config": {"thresholds": "30"}}
    _migrate_group_names({"results": [entry]})
    assert "names" not in entry["config"]


# ---------------------------------------------------------------- respondents
def test_straightliner_is_found_in_ordinal_items():
    rng = np.random.default_rng(0)
    columns = {f"q{i}": [3, *rng.integers(2 if i in (3, 6) else 1, 6, 39)] for i in range(10)}
    for kind in (NUMERIC, ORDINAL):
        columns_ = {k: [str(v) if kind == ORDINAL else int(v) for v in values] for k, values in columns.items()}
        data = make(columns_, kind)
        for check in (CHECK_LONGSTRING, CHECK_LOWVAR):
            assert detect_response_quality(data, check, list(columns), 80)[1].startswith("10 of 10")


def test_blank_text_answers_are_missing():
    data = make({f"q{i}": ["yes" if i % 2 else "no", ""] for i in range(4)})
    names = [f"q{i}" for i in range(4)]
    assert list(detect_response_quality(data, CHECK_MISSING, names, 100)) == [2]
    assert not detect_response_quality(data, CHECK_LONGSTRING, names, 80)


def test_share_of_items_is_not_missed_by_rounding():
    data = make({f"q{i}": [np.nan if i < 7 else 1.0, 1.0] for i in range(25)})
    assert list(detect_response_quality(data, CHECK_MISSING, [f"q{i}" for i in range(25)], 28)) == [1]


def test_a_total_does_not_change_the_multivariate_outliers():
    rng = np.random.default_rng(4)
    frame = pd.DataFrame(rng.normal(size=(300, 3)), columns=list("abc"))
    frame["total"] = frame.sum(axis=1)
    data = make(frame.to_dict("list"))
    items = detect_nd_outliers(data, list("abc"))
    assert items and list(items) == list(detect_nd_outliers(data, ["a", "b", "c", "total"]))


# ---------------------------------------------------------------- data sources
def test_a_step_cannot_use_a_later_one():
    manager = DataManager()
    manager.data_chain = [1, 2, 3]
    assert manager.get_all_available_data_labels(2) == ["Auto", "Data1"]
    assert manager.get_all_available_data_labels(9) == ["Auto", "Data1", "Data2", "Data3"]
    with pytest.raises(ValueError):
        manager.get_data_from_data_label("Data3", 2)
