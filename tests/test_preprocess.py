"""Preprocess took over the retired Transform Column(s), Invert Scale and Rename Column(s) studies: same numbers, and no
silent loss of data on the edges they guarded."""

import numpy as np
import pandas as pd
import pytest

import src.side_area_panel.modules.common.result.registry  # noqa: F401  (import order: registers results)
from src.common.rename_rules import evaluate_names
from src.data.data import Data
from src.data.data_manager import DATA_MANAGER
from src.savefile.versioning import migrate_project
from src.side_area_panel.modules.base.base import _SILENT_ELEMENTS
from src.side_area_panel.modules.dp_calculate_scale.dp_calculate_scale_main import dp_calculate_scale_main
from src.side_area_panel.modules.dp_calculate_scale.dp_calculate_scale_result import (
    CalculateScaleResult,
    CalculateScaleStudyConfig,
)
from src.side_area_panel.modules.dp_invert_scale.dp_invert_scale_main import dp_invert_scale_main
from src.side_area_panel.modules.dp_invert_scale.dp_invert_scale_result import InvertScaleResult, InvertScaleStudyConfig
from src.side_area_panel.modules.dp_preprocess.dp_preprocess_main import dp_preprocess_main
from src.side_area_panel.modules.dp_preprocess.dp_preprocess_result import PreprocessResult, PreprocessStudyConfig
from src.side_area_panel.modules.dp_rename.dp_rename_main import dp_rename_main
from src.side_area_panel.modules.dp_rename.dp_rename_result import RenameResult, RenameStudyConfig
from src.side_area_panel.modules.dp_transform.dp_transform_main import dp_transform_main
from src.side_area_panel.modules.dp_transform.dp_transform_result import TransformResult, TransformStudyConfig

LIKERT = {"never": "1", "rarely": "2", "often": "3", "always": "4"}


def _frame():
    # q2 never has the extreme answer 5: inverted together with q1 it must still use 1 + 5.
    return pd.DataFrame(
        {
            "q1": [1, 2, 3, 4, 5],
            "q2": [1, 2, 3, 4, 4],
            "text": ["never", "rarely", "", "often", "always"],
            "mixed": ["19", "22 years", "20", "", "21"],
        }
    )


@pytest.fixture
def run(monkeypatch):
    def _run(main, result_class, config):
        monkeypatch.setattr(
            DATA_MANAGER, "get_data_from_data_label", lambda *a, **k: Data.initialize_from_dataframe(_frame())
        )
        return main(_SILENT_ELEMENTS, result_class(unique_id=1, settings_panel_index=0, config=config), None)

    return _run


@pytest.fixture
def preprocess(run):
    def _preprocess(*specs):
        columns = [{"new_name": "", "order": None, "mapping": None, "remove": False, **spec} for spec in specs]
        return run(dp_preprocess_main, PreprocessResult, PreprocessStudyConfig(data_source="Auto", columns=columns))

    return _preprocess


def _values(result, column):
    return result.data[column].data_series.tolist()


def _invert(pool, mode="replace", reference=None):
    return {"mode": mode, "prefix": "inv_", "reference": reference, "pool": pool}


@pytest.mark.parametrize("reference", [None, 7])
def test_invert_matches_invert_scale(run, preprocess, reference):
    old = run(
        dp_invert_scale_main,
        InvertScaleResult,
        InvertScaleStudyConfig(
            data_source="Auto", column_selector=[["q1", "q2"]], reference=reference, replace_in_place=True
        ),
    )
    new = preprocess(
        *(
            {"original": q, "type": "Numeric", "invert": _invert(["q1", "q2"], reference=reference)}
            for q in ("q1", "q2")
        )
    )
    assert new.error_message == ""
    for q in ("q1", "q2"):
        assert _values(new, q) == _values(old, q)


@pytest.mark.parametrize("method", ["Z-score", "Stanine", "Center", "Min-max", "Log", "Rank"])
def test_normalize_matches_transform(run, preprocess, method):
    old = run(
        dp_transform_main,
        TransformResult,
        TransformStudyConfig(
            data_source="Auto",
            column_selector=[["q1"]],
            transform_spec={"columns": ["q1"], "new_name": "q1", "type": "Numeric", "normalize": method},
        ),
    )
    new = preprocess({"original": "q1", "type": "Numeric", "normalize": method})
    np.testing.assert_allclose(_values(new, "q1"), _values(old, "q1"))


def test_recode_then_invert_adds_column_after_original(preprocess):
    result = preprocess(
        {
            "original": "text",
            "type": "Numeric",
            "mapping": [list(p) for p in LIKERT.items()],
            "invert": _invert(["text"], mode="add"),
        }
    )
    names = result.data.column_names()
    assert names[names.index("text") + 1] == "inv_text"
    np.testing.assert_array_equal(_values(result, "text"), [1, 2, np.nan, 3, 4])
    np.testing.assert_array_equal(_values(result, "inv_text"), [4, 3, np.nan, 2, 1])


def test_new_inverted_column_can_use_a_suffix(preprocess):
    result = preprocess(
        {
            "original": "q1",
            "type": "Numeric",
            "invert": {"mode": "add", "prefix": "", "suffix": "_r", "reference": None, "pool": ["q1"]},
        }
    )
    assert "q1_r" in result.data.column_names()


def test_inverted_marker_follows_the_direction(preprocess):
    marked = {"original": "q1", "type": "Numeric", "mark_inverted": True}
    copy = preprocess({"original": "q1", "type": "Numeric", "invert": _invert(["q1"], mode="add")}).data
    assert (copy["q1"].inverted, copy["inv_q1"].inverted) == (False, True)
    only_marked = preprocess(marked)
    assert only_marked.data["q1"].inverted and _values(only_marked, "q1") == [1, 2, 3, 4, 5]
    assert not preprocess({**marked, "invert": _invert(["q1"])}).data["q1"].inverted  # inverted twice


def test_calculate_scale_marks_and_names_inverted_items(run):
    def scale(**config):
        return run(
            dp_calculate_scale_main,
            CalculateScaleResult,
            CalculateScaleStudyConfig(data_source="Auto", column_selector=[["q1"], ["q2"]], name="S", **config),
        ).data

    new, old = scale(), scale(inverted_label="flipped")
    assert new["q2 (inverted)"].inverted and not new["q1"].inverted and not new["q2"].inverted
    assert "q2 (flipped)" in old.column_names()


def test_calculate_scale_does_not_call_a_restored_item_inverted(monkeypatch):
    data = Data.initialize_from_dataframe(_frame())
    data["q2"].inverted = True
    monkeypatch.setattr(DATA_MANAGER, "get_data_from_data_label", lambda *a, **k: data.copy())
    result = dp_calculate_scale_main(
        _SILENT_ELEMENTS,
        CalculateScaleResult(
            1,
            0,
            CalculateScaleStudyConfig(
                data_source="Auto", column_selector=[["q1"], ["q2"]], name="S", keep_original=False
            ),
        ),
        None,
    )
    assert "q2" in result.data.column_names() and not result.data["q2"].inverted
    assert "q2" in result.warnings[0]


def test_older_projects_keep_their_flipped_column_names():
    project = {"results": [{"module": "CALCULATE_SCALE", "config": {"name": "S"}}]}
    assert migrate_project(project, "1.3.9")["results"][0]["config"]["inverted_label"] == "flipped"


@pytest.mark.parametrize("kind", ["Ordinal", "Nominal"])
def test_text_is_never_blanked_by_invert(preprocess, kind):
    result = preprocess({"original": "text", "type": kind, "invert": _invert(["text"], reference=5)})
    assert _values(result, "text") == _frame()["text"].tolist()
    assert "Not inverted" in result.error_message


def test_failed_cast_is_reported_with_examples(preprocess):
    result = preprocess({"original": "mixed", "type": "Numeric"})
    np.testing.assert_array_equal(_values(result, "mixed"), [19, np.nan, 20, np.nan, 21])
    assert "mixed: 1 value, e.g. '22 years'" in result.error_message


def test_bulk_rename_gives_the_names_of_the_retired_study(run, preprocess):
    rule = {
        "remove_prefix": {"on": True, "pattern": "q"},
        "remove_suffix": {"on": False, "pattern": ""},
        "add_prefix": "Item ##: ",
        "add_suffix": "",
    }
    old = run(
        dp_rename_main,
        RenameResult,
        RenameStudyConfig(data_source="Auto", column_selector=[["q1", "q2"]], rename_spec=rule),
    )
    new_names, bad = evaluate_names(["q1", "q2"], ["text", "mixed"], rule)
    new = preprocess(*({"original": q, "type": "Numeric", "new_name": n} for q, n in zip(("q1", "q2"), new_names)))
    assert not any(bad) and new_names == ["Item 01: 1", "Item 02: 2"]
    assert new.data.column_names() == old.data.column_names()
