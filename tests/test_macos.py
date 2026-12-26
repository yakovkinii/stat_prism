"""What differs on macOS, checked as far as another system allows."""

from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QMessageBox, QScrollBar, QWidget

from src.pyside_ext import save_dialog
from src.pyside_ext.controls import scroll_sideways
from src.pyside_ext.markup import HTML


@pytest.mark.parametrize(
    "answer, expected", [(QMessageBox.StandardButton.Yes, "old.sp"), (QMessageBox.StandardButton.No, "other.sp")]
)
def test_a_name_without_extension_does_not_replace_a_file_silently(tmp_path, monkeypatch, answer, expected):
    (tmp_path / "old.sp").write_text("old")
    names = iter([str(tmp_path / "old"), str(tmp_path / "other")])
    questions = []
    monkeypatch.setattr(save_dialog.QFileDialog, "getSaveFileName", lambda *args: (next(names), ""))
    monkeypatch.setattr(save_dialog.QMessageBox, "question", lambda *args: questions.append(args[2]) or answer)
    path = save_dialog.ask_save_path(QWidget(), "Save", "", "StatPrism project (*.sp)", ".sp")
    assert Path(path).name == expected
    assert questions == ["old.sp already exists. Do you want to replace it?"]


@pytest.mark.parametrize(
    "pixels, angle, moved",
    [((0, 0), (0, -120), 120), ((-30, 4), (-60, 8), 30), ((3, -20), (6, -40), 20), ((0, 0), (-120, 0), 120)],
)
def test_wheel_and_trackpad_scroll_sideways(pixels, angle, moved):
    bar = QScrollBar(Qt.Orientation.Horizontal)
    bar.setRange(0, 1000)
    bar.setValue(500)
    event = QWheelEvent(
        QPointF(),
        QPointF(),
        QPoint(*pixels),
        QPoint(*angle),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    scroll_sideways(bar, event)
    assert bar.value() == 500 + moved


def test_copied_results_declare_their_encoding():
    assert "charset=utf-8" in HTML.page("<b>Стать</b>")
