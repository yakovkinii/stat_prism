"""Opening, saving and recovering projects; reading data files."""

import json
import subprocess
import sys
import zipfile

import pandas as pd
import pytest
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QWidget

from src.savefile import autosave, json_store
from src.savefile.autosave import AutoSaveManager
from src.savefile.versioning import IncompatibleProjectError
from src.side_area_panel.iispwac.iispwac_column_editor import IISPWACColumnEditor
from src.side_area_panel.modules.common.result.base_result import BaseResult
from src.side_area_panel.modules.common.result.plot_result import Heatmap, PlotV2
from src.side_area_panel.modules.raw_data import raw_data_ui
from src.side_area_panel.modules.raw_data.raw_data_ui import _read_delimited, _read_stats_file, _tidy_stats_df
from src.side_area_panel.modules.registry_injector import inject_classes_to_module_registry
from src.side_area_panel.panels.home_initial import HomeInitial


class Window(QObject):
    current_file_path = None


@pytest.fixture
def copies(monkeypatch, tmp_path):
    """Two running copies of the program with a snapshot each."""
    monkeypatch.setattr(autosave, "user_data_dir", lambda: tmp_path)
    monkeypatch.setattr(autosave, "write_raw_files", lambda *_: True)
    windows = [Window(), Window()]
    managers = [AutoSaveManager(window) for window in windows]
    for number, manager in enumerate(managers):
        manager._write_disk({"project": number}, write_raw=True)
    yield windows, managers
    for manager in managers:
        manager.stop()
        manager.clear_files()


def _project(directory):
    return json.loads((directory / "project.json").read_text(encoding="utf-8"))


def test_running_copies_do_not_share_a_snapshot(copies):
    _, (first, second) = copies
    assert _project(first.directory()) == {"project": 0} and _project(second.directory()) == {"project": 1}
    # A running copy is no crashed session, and closing one leaves the other's snapshot.
    assert first.crashed_session() is None
    second.clear_files()
    assert first.has_snapshot() and not second.has_snapshot()


def test_session_of_a_crashed_copy_is_offered(copies):
    _, (first, _) = copies
    folder = autosave.autosave_root() / "session-crashed"
    folder.mkdir()
    (folder / "project.json").write_text("{}", encoding="utf-8")
    code = (
        "import os, sys; from PySide6.QtCore import QLockFile; lock = QLockFile(sys.argv[1]); "
        "lock.setStaleLockTime(0); assert lock.tryLock(0); os._exit(1)"
    )
    subprocess.run([sys.executable, "-c", code, str(folder / "lock")], check=False)
    assert (folder / "lock").exists()
    assert first.crashed_session() == folder
    first.discard_session(folder)
    assert not folder.exists() and first.crashed_session() is None


def test_snapshot_of_the_previous_version_is_found(copies):
    _, (first, second) = copies
    root = autosave.autosave_root()
    (root / "project.json").write_text("{}", encoding="utf-8")
    assert first.crashed_session() == root
    first.discard_session(root)
    assert first.crashed_session() is None and first.has_snapshot() and second.has_snapshot()


def test_recovery_saves_to_the_latest_file(copies):
    (window, _), (first, _) = copies
    window.current_file_path = "new name.sp"
    first.source_path_changed()
    meta = json.loads((first.directory() / "meta.json").read_text(encoding="utf-8"))
    assert meta["source_path"] == "new name.sp" and meta["storage"] == "json"


def test_failed_save_keeps_the_earlier_file(monkeypatch, tmp_path):
    path = tmp_path / "project.sp"
    path.write_bytes(b"earlier")

    def fail(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(json_store, "write_project_bundle", fail)
    with pytest.raises(OSError):
        json_store.save_project_json(str(path), None, {}, {})
    assert path.read_bytes() == b"earlier" and [p.name for p in tmp_path.iterdir()] == ["project.sp"]


META = json.dumps({"version": "1.4.0", "storage": "json"})


@pytest.mark.parametrize(
    "members",
    [
        None,
        {"meta.json": "{"},
        {"meta.json": META},
        {"meta.json": META, "project.json": "[]"},
        {"meta.json": META, "project.json": '{"raw_data_result_id": 1, "results": [{"id": 1}, {"id": 2}]}'},
        {"meta.json": META, "project.json": "{}", "raw_columns.json": "[]", "raw.parquet": "no"},
    ],
)
def test_damaged_project_is_refused(members, tmp_path):
    path = tmp_path / "damaged.sp"
    if members is None:
        path.write_text("no zip")
    else:
        with zipfile.ZipFile(path, "w") as archive:
            for name, content in members.items():
                archive.writestr(name, content)
    panel = HomeInitial.__new__(HomeInitial)
    with pytest.raises(IncompatibleProjectError):
        panel._read_project(str(path), str(tmp_path))


def test_look_of_a_plot_that_is_switched_off_is_kept():
    result = BaseResult(1)
    changed, plot = (PlotV2([Heatmap(pd.DataFrame([[1.0, 0.5], [0.5, 1.0]]), None, "r")]) for _ in range(2))
    changed.items[0].config.left_align_labels.set_current_value(True)
    result._saved_element_settings = {"heatmap": json_store._serialize_element_settings(changed)}
    result.update_and_add_element(plot, "heatmap")
    assert plot.items[0].config.left_align_labels.get_current_value() is True


@pytest.mark.parametrize("is_old", [True, False])
def test_what_older_projects_leave_unsaid(is_old, tmp_path):
    inject_classes_to_module_registry()
    entry = {"id": 1, "module": "DESCRIPTIVE", "config": {"bin_reference": ""}, "element_settings": {"plot": {}}}
    project = {"raw_data_result_id": 1, "results": [entry], **({} if is_old else {"marks_classic_plots": True})}
    (tmp_path / "project.json").write_text(json.dumps(project), encoding="utf-8")
    result = json_store.load_project_json(str(tmp_path), "1.4.0")[0][1]
    assert result.config.bin_reference == (0.0 if is_old else "")
    assert result._saved_element_settings == {"plot": {"is_classic": True} if is_old else {}}


def test_semicolons_are_named_as_the_problem(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text("a;b\n1;2\n3;4\n", encoding="utf-8")
    with pytest.raises(ValueError, match="semicolons"):
        _read_delimited(str(path), ",")
    path.write_text("comment\nno; yes\nfine\n", encoding="utf-8")
    assert _read_delimited(str(path), ",")["comment"].tolist() == ["no; yes", "fine"]


def test_partly_labelled_codes_stay_whole_numbers():
    frame = _tidy_stats_df(pd.DataFrame({"q": pd.Categorical(["Never", 2.0, 3.0, None, "Always"])}))
    assert [str(value) for value in frame["q"].dropna()] == ["Never", "2", "3", "Always"]


def test_sas_file_is_read(monkeypatch):
    read = {}

    def read_sas7bdat(filename_path, metadataonly=False, catalog_file=None):
        read["path"] = filename_path
        return pd.DataFrame({"age": [20.0]}), None

    monkeypatch.setattr(raw_data_ui.pyreadstat, "read_sas7bdat", read_sas7bdat)
    assert _read_stats_file("data.sas7bdat")["age"].tolist() == [20] and read["path"] == "data.sas7bdat"


def test_recoding_survives_values_that_are_filtered_out():
    host = QWidget()
    editor = IISPWACColumnEditor.__new__(IISPWACColumnEditor)
    column = type("Column", (), {"color": None, "column_name": "q", "column_type": type("T", (), {"value": "Ordinal"})})
    saved = {"type": "Ordinal", "mapping": [["no", "0"], ["yes", "1"]], "order": ["0", "1"]}
    spec = editor._spec_from(saved, column, ["yes", "maybe"])
    assert spec["mapping"] == [["no", "0"], ["yes", "1"]] and spec["order"] == ["0", "1", "maybe"]
    editor.unique_values, editor.specs, editor._after_change = {"q": ["yes", "maybe"]}, {"q": spec}, lambda: None
    editor._apply_mapping(["q"], {"maybe": "2"})
    assert ["no", "0"] in spec["mapping"] and ["maybe", "2"] in spec["mapping"]
    host.deleteLater()
