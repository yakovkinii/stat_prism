"""Interface parts that once crashed the program, lost an edit or showed a wrong value."""

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from src.main_area_panel.result_display.elements.result_label import EditableTitle
from src.side_area_panel.iispwac import iispwac_schema_editor
from src.side_area_panel.iispwac.iispwac_float_spin import IISPWACFloatSpin
from src.side_area_panel.iispwac.iispwac_schema_editor import IISPWACSchemaEditor
from src.side_area_panel.modules.common.result.base_result import BaseResult
from src.side_area_panel.modules.common.result.registry import RESULTS
from src.side_area_panel.modules.descriptive.descriptive_ui import Elements as DescriptiveElements
from src.side_area_panel.modules.mean_comparison.mean_comparison_ui import Elements as MeanComparisonElements
from src.side_area_panel.panels.result_item_settings_classes import SliderResultItemSetting


@pytest.fixture
def window():
    widget = QWidget()
    QVBoxLayout(widget)
    widget.show()
    yield widget
    widget.close()


def _delete_now(widget):
    widget.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_deleting_a_slider_keeps_the_style_of_the_app(window):
    # The slider's own style took ownership of the shared one, so the next widget crashed the program.
    for _ in range(3):
        page = QWidget(window)
        window.layout().addWidget(page)
        setting = SliderResultItemSetting("Size", 14, 6, 40, 1)
        setting.inject(parent_widget=page, handler=lambda message: None, element_id="0")
        setting.setup()
        page.show()
        QApplication.processEvents()
        _delete_now(page)
        del setting
        assert QApplication.style().objectName() is not None
        window.repaint()


@pytest.fixture
def title(window):
    renamed = []
    RESULTS[901] = BaseResult.__new__(BaseResult)
    RESULTS[901].title = "Correlation"
    field = EditableTitle(window, 901, on_rename=lambda: renamed.append(True))
    window.layout().addWidget(field)
    window.activateWindow()
    field.setFocus()
    QApplication.processEvents()
    yield field, renamed
    RESULTS.pop(901)


def test_renaming_a_study_is_a_change(title):
    field, renamed = title
    field.setText("Mood and sleep")
    QTest.keyClick(field, Qt.Key.Key_Return)
    assert RESULTS[901].title == "Mood and sleep" and renamed == [True]


def test_leaving_a_title_as_it_is_is_no_change(title):
    field, renamed = title
    QTest.keyClick(field, Qt.Key.Key_Return)
    assert RESULTS[901].title == "Correlation" and renamed == []


def test_escape_cancels_a_rename(title):
    field, renamed = title
    field.setText("Mood and sleep")
    override = QKeyEvent(QEvent.Type.ShortcutOverride, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    override.ignore()
    QApplication.sendEvent(field, override)
    assert override.isAccepted()  # otherwise the window's shortcut leaves the study and keeps the new name
    QTest.keyClick(field, Qt.Key.Key_Escape)
    assert RESULTS[901].title == "Correlation" and field.text() == "Correlation" and renamed == []


def test_column_setup_follows_an_undo(window, monkeypatch):
    class NoData:
        @staticmethod
        def get_data_from_data_label(**kwargs):
            raise KeyError

    monkeypatch.setattr(iispwac_schema_editor, "DATA_MANAGER", NoData)
    editor = IISPWACSchemaEditor()
    editor.post_init("schema", window)
    stored = [{"name": "sex", "mode": "choice", "values": ["f", "m"]}]
    editor.configure(result_id=1, schema=stored)
    monkeypatch.setattr(editor, "_changed", lambda: None)
    editor.cards[0]["type_combo"].setCurrentText("Integer")  # an edit in the panel ...
    assert editor.get_kwargs()["schema"][0]["mode"] == "int"
    editor.configure(result_id=1, schema=stored)  # ... that is undone
    assert editor.cards[0]["type_combo"].currentText() == "Text (choice)"
    combo = editor.cards[0]["type_combo"]
    editor.configure(result_id=1, schema=stored)
    assert editor.cards[0]["type_combo"] is combo  # nothing changed, so nothing is rebuilt


@pytest.mark.parametrize("elements", [DescriptiveElements, MeanComparisonElements])
def test_number_fields_can_show_their_defaults(elements, window):
    fields = [value for value in vars(elements).values() if isinstance(value, IISPWACFloatSpin)]
    assert fields
    for field in fields:
        assert round(field.default_value, field.decimals) == field.default_value, field.label_text
