"""Interface parts that once crashed the program, lost an edit or showed a wrong value."""

import types

import pytest
from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFrame, QScrollArea, QVBoxLayout, QWidget

from src.main_area_panel.result_display.elements.result_label import EditableTitle
from src.main_area_panel.ui_main_area import MainAreaClass
from src.pyside_ext.elements.utility.primitive_elements import NoScrollComboBox
from src.pyside_ext.frame_resizer import FrameResizer
from src.side_area_panel.iispwac import iispwac_schema_editor
from src.side_area_panel.iispwac.iispwac_float_protected_spin import IISPWACFloatProtectedSpin
from src.side_area_panel.iispwac.iispwac_float_spin import IISPWACFloatSpin
from src.side_area_panel.iispwac.iispwac_manual_rows import IISPWACManualRows
from src.side_area_panel.iispwac.iispwac_schema_editor import IISPWACSchemaEditor
from src.side_area_panel.modules.common.result.base_result import BaseResult
from src.side_area_panel.modules.common.result.registry import RESULTS
from src.side_area_panel.modules.correlation.correlation_ui import Elements as CorrelationElements
from src.side_area_panel.modules.descriptive.descriptive_ui import Elements as DescriptiveElements
from src.side_area_panel.modules.exploratory_factor_analysis.factor_analysis_ui import (
    Elements as FactorAnalysisElements,
)
from src.side_area_panel.modules.mean_comparison.mean_comparison_ui import Elements as MeanComparisonElements
from src.side_area_panel.modules.regression.regression_ui import Elements as RegressionElements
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


def _shown_slider(window, *args, **kwargs):
    setting = SliderResultItemSetting(*args, **kwargs)
    setting.inject(parent_widget=window, handler=lambda message: None, element_id="0")
    setting.setup()
    return setting


@pytest.mark.parametrize(
    "value, options, up, down",
    [
        (600, {"step": 25}, 625, 575),
        (610, {"step": 25}, 625, 600),  # typed by the user, not on a step
        (3000, {"step": 25}, 3000, 2975),
    ],
)
def test_slider_moves_by_one_step(window, value, options, up, down):
    for steps, expected in ((1, up), (-1, down)):
        setting = _shown_slider(window, "Width", value, 200, 3000, by_ratio=True, **options)
        setting._move_by(steps)
        assert setting.get_current_value() == expected and setting.field.text() == str(expected)


def test_slider_step_counts_from_the_value_on_screen(window):
    setting = _shown_slider(window, "Fill opacity", 50, 0, 100, 5, percent_of=255)
    assert setting.field.text() == "20%"  # 19.6
    setting._move_by(1)
    assert setting.field.text() == "25%"


@pytest.mark.parametrize("by_ratio", [False, True])
def test_every_value_has_its_place_on_the_slider(window, by_ratio):
    setting = _shown_slider(window, "Width", 600, 200, 3000, 25, by_ratio=by_ratio)
    for value in range(200, 1001, 25):
        assert setting._value_at(setting._position(value)) == value
    assert (setting._value_at(0), setting._value_at(setting._last_position())) == (200, 3000)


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


@pytest.fixture
def editor(window, monkeypatch):
    class NoData:
        @staticmethod
        def get_data_from_data_label(**kwargs):
            raise KeyError

    monkeypatch.setattr(iispwac_schema_editor, "DATA_MANAGER", NoData)
    editor = IISPWACSchemaEditor()
    editor.post_init("schema", window)
    return editor


def _answer_combo(editor):
    return editor.inspector.findChildren(NoScrollComboBox)[-1]  # an earlier one may still wait for its deletion


def test_column_setup_follows_an_undo(editor):
    stored = [{"name": "sex", "mode": "choice", "values": ["f", "m"]}]
    editor.configure(result_id=1, schema=stored)
    _answer_combo(editor).setCurrentText("Integer")  # an edit in the panel ...
    assert editor.get_kwargs()["schema"][0]["mode"] == "int"
    editor.configure(result_id=1, schema=stored)  # ... that is undone
    combo = _answer_combo(editor)
    assert combo.currentText() == "Text (choice)"
    editor.configure(result_id=1, schema=stored)
    assert _answer_combo(editor) is combo  # nothing changed, so nothing is rebuilt


def test_several_columns_are_set_up_at_once(editor):
    stored = [{"name": name, "mode": "free", "values": []} for name in ("q1", "q2", "q3")]
    stored[2] = {"name": "q3", "mode": "choice", "values": ["no", "yes"]}
    editor.configure(result_id=1, schema=stored)
    editor._on_row_click("q2", Qt.KeyboardModifier.NoModifier)
    editor._on_row_click("q3", Qt.KeyboardModifier.ShiftModifier)
    assert editor.selection == ["q2", "q3"] and _answer_combo(editor).currentIndex() == -1  # they differ
    assert editor.get_kwargs()["schema"] == stored  # selecting changes nothing
    _answer_combo(editor).setCurrentText("Text (choice)")
    assert [spec["values"] for spec in editor.get_kwargs()["schema"]] == [[], [], ["no", "yes"]]
    editor._set_values(["q2", "q3"], "never\n\n often \nnever")
    schema = editor.get_kwargs()["schema"]
    assert schema[0] == stored[0]
    assert [(spec["mode"], spec["values"]) for spec in schema[1:]] == [("choice", ["never", "often"])] * 2


def test_number_fields_can_show_their_defaults(window):
    elements = {**vars(DescriptiveElements), **vars(MeanComparisonElements)}.values()
    fields = [value for value in elements if isinstance(value, (IISPWACFloatSpin, IISPWACFloatProtectedSpin))]
    assert fields
    for field in fields:
        assert round(field.default_value, field.decimals) == field.default_value, field.label_text


@pytest.mark.parametrize(
    "elements, option, config, shown",
    [
        (RegressionElements, "standardized", {"model_type": "Linear (OLS)"}, True),
        (RegressionElements, "standardized", {"model_type": "Logistic (binary)"}, False),
        (RegressionElements, "plots", {"model_type": "Logistic (binary)"}, True),
        (RegressionElements, "plots", {"model_type": "Multinomial (logistic)"}, False),
        (FactorAnalysisElements, "kaiser_normalization", {"rotation": "promax (obl)"}, True),
        (FactorAnalysisElements, "kaiser_normalization", {"rotation": "oblimin (obl)"}, False),
        (CorrelationElements, "confidence_intervals", {"correlation_type": "Spearman"}, True),
        (CorrelationElements, "confidence_intervals", {"correlation_type": "Kendall"}, False),
        (CorrelationElements, "confidence_intervals", {"compact": True, "interpretation": "None"}, False),
        (MeanComparisonElements, "confidence_intervals", {"effect_size": False}, False),
    ],
)
def test_options_without_effect_are_hidden(elements, option, config, shown):
    assert bool(getattr(elements, option).visible_when(config)) == shown


def test_column_setup_can_be_copied(editor):
    first = {"name": "city", "mode": "hints", "values": ["Kyiv", "Lviv"]}
    others = [{"name": name, "mode": "free", "values": []} for name in ("town", "village")]
    editor.configure(result_id=1, schema=[first, *others])
    editor._copy_settings("city")
    editor.selection = ["town", "village"]
    editor._paste_settings()
    assert editor.get_kwargs()["schema"] == [first, {**first, "name": "town"}, {**first, "name": "village"}]
    editor.specs["town"]["values"].append("Odesa")  # the copies are independent
    assert editor.specs["city"]["values"] == editor.specs["village"]["values"] == ["Kyiv", "Lviv"]


def test_hints_are_the_listed_ones_then_earlier_answers():
    rows = IISPWACManualRows()
    rows.col_modes, rows.col_choices, rows.col_seen = {"city": "hints"}, {"city": ["Kyiv"]}, {"city": ["Lviv", "Kyiv"]}
    rows.rows = [{"city": "Odesa"}, {"city": ""}, {}, {"city": "Lviv"}]
    assert rows._entry_plan("city") == ("hints", ["Kyiv", "Lviv", "Odesa"], False)


def test_resizing_a_popup(window):
    window.resize(900, 700)
    frame = QFrame(window)
    start = QRect(400, 200, 300, 200)
    frame.setGeometry(start)
    resizer = FrameResizer(frame, lambda: None)
    resizer.drag(start, QPoint(-100, 50), -1, 1)  # the lower left corner; the opposite one stays
    assert frame.geometry() == QRect(300, 200, 400, 250)
    resizer.drag(start, QPoint(2000, 2000), -1, 0)
    assert frame.geometry().right() == start.right() and 0 < frame.width() < start.width()
    resizer.drag(start, QPoint(5000, 5000), 1, 1)
    assert window.rect().contains(frame.geometry())


def test_list_stays_in_place_when_it_is_empty_for_a_moment(window):
    area, content = QScrollArea(window), QWidget()
    window.layout().addWidget(area)
    content.resize(100, 5000)
    area.setWidget(content)
    QApplication.processEvents()
    MainAreaClass.restore_scroll_position(types.SimpleNamespace(widget=area), 2000)
    for height in (10, 5000):
        content.resize(100, height)
        QApplication.processEvents()
    assert area.verticalScrollBar().value() == 2000
    area.verticalScrollBar().setValue(300)
    QApplication.processEvents()
    assert area.verticalScrollBar().value() == 300
