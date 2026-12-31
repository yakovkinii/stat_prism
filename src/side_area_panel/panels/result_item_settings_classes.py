#  Copyright (C) 2023-2026  StatPrism Team
#  Balashevych O. K., Petrova N. V., Yakovkin I. I.
#
#  This file is part of StatPrism.
#
#  StatPrism is free software: you can redistribute it and/or modify it under
#  the terms of the GNU General Public License as published by the Free Software
#  Foundation, either version 3 of the License, or (at your option) any later
#  version.
#
#  StatPrism is distributed in the hope that it will be useful, but WITHOUT ANY
#  WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR
#  A PARTICULAR PURPOSE.  See the GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License along with
#  StatPrism.  If not, see <https://www.gnu.org/licenses/>.

"""The settings of a plot or table and the rows that edit them: a name, a control and, once the value differs
from its default, a small button that restores it. All rows share the same column widths, so they line up."""

import math
from typing import Tuple

import qtawesome as qta
from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProxyStyle,
    QPushButton,
    QSlider,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from src.common.color_scales import COLORBLIND_SAFE, scale_label, scale_preview
from src.common.messages import Message, MessageType
from src.common.qcolor import Colors
from src.pyside_ext.controls import CONTROL_HEIGHT, flat_button, style_color_swatch, style_field
from src.pyside_ext.elements.base import BasePanelElement
from src.pyside_ext.elements.utility.primitive_elements import NoScrollComboBox, QWidgetClickable
from src.pyside_ext.markup import css
from src.pyside_ext.overlay_popup import OverlayPopup, show_color_picker
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.pyside_ext.value_popups import show_names_popup

LABEL_WIDTH = 106
NUMBER_WIDTH = 44
STEP_WIDTH = 14  # narrow, to leave room for the slider
RESET_WIDTH = 18
ROW_SPACING = 6


def row_label(text, parent, width=LABEL_WIDTH):
    label = QLabel(parent)
    label.setFixedWidth(width)
    shown = label.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, width)
    label.setText(shown)
    if shown != text:
        label.setToolTip(text)
    return label


def icon_button(icon, tooltip, parent, size=RESET_WIDTH):
    button = QPushButton(parent)
    button.setFixedSize(size, size)
    button.setIcon(qta.icon(icon, color=Style.Color.SecondaryText.value, color_active=Style.Color.Highlight.value))
    button.setIconSize(QSize(size - 2, size - 2))
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.setToolTip(tooltip)
    set_stylesheet(button, css(background_color="transparent", border="none", padding="0"))
    return button


def _reset_button(parent, on_click):
    button = icon_button("mdi6.restore", "Restore the default", parent)
    policy = button.sizePolicy()
    policy.setRetainSizeWhenHidden(True)  # the controls keep their width when it appears
    button.setSizePolicy(policy)
    button.clicked.connect(lambda _=False: on_click())
    return button


class ItemSetting(BasePanelElement):
    """One value the user can change. `visible_when`, if set, says whether the setting has any effect
    right now; its row is hidden while it has none."""

    def __init__(self, label, current_value):
        super().__init__()
        self.label = label
        self.current_value = current_value
        self.default_value = current_value
        self.visible_when = None
        self._reset = None

    # ----- value -----
    def get_current_value(self):
        return self.current_value

    def set_current_value(self, value):
        self.current_value = value

    def get_default_value(self):
        return self.default_value

    def set_default_value(self, value):
        self.default_value = value

    def restore_default_value(self):
        self.current_value = self.default_value

    def is_modified(self):
        return self.current_value != self.default_value

    def set_up_from_other_instance(self, other: "ItemSetting"):
        self.set_current_value(other.current_value)

    def is_visible(self):
        return self.visible_when is None or bool(self.visible_when())

    # ----- row -----
    def setup(self):
        self.widget = QWidget(self.parent_widget)
        self.layout = QHBoxLayout(self.widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(ROW_SPACING)
        self.widget.setMinimumHeight(CONTROL_HEIGHT)
        self._build_row()
        self._reset = _reset_button(self.widget, self._restore)
        self.layout.addWidget(self._reset)
        self.show_value()

    def _build_row(self):
        self.layout.addWidget(row_label(self.label, self.widget))
        self._build_control()

    def _build_control(self):
        raise NotImplementedError

    def _show_control_value(self):
        raise NotImplementedError

    def show_value(self):
        self._show_control_value()
        self._reset.setVisible(self.is_modified())

    def _restore(self):
        self.restore_default_value()
        self.show_value()
        self._notify()

    def _commit(self, value):
        if value != self.current_value:
            self.set_current_value(value)
            self._notify()
        self.show_value()

    def _notify(self):
        self.handler(Message(MessageType.EDITING_FINISHED, payload=None, caller_id=self.element_id))


class SingleLineTextResultItemSetting(ItemSetting):
    def _build_control(self):
        self.line_edit = QLineEdit(self.widget)
        style_field(self.line_edit)
        self.line_edit.editingFinished.connect(self._edited)
        self.layout.addWidget(self.line_edit, 1)

    def _show_control_value(self):
        text = str(self.current_value)
        if self.line_edit.text() != text:
            self.line_edit.setText(text)
            self.line_edit.setCursorPosition(0)  # a long text shows its start
        self.line_edit.setModified(False)
        self.line_edit.setToolTip(text)

    def _edited(self):
        if self.line_edit.isModified():  # typed by the user, not just left
            self._commit(self.line_edit.text())


class ValueNamesSetting(ItemSetting):
    """Other names for what the plot shows (answers, groups, columns): {own name: new name}. The settings panel
    sets `find_others`, which lists the (plot, setting) pairs of the other plots that show any of the given
    values, and `on_changed`, which redraws those plots besides this one."""

    def __init__(self, current_value, get_values):
        super().__init__("Rename labels...", current_value)
        self.get_values = get_values
        self.find_others = lambda values: []
        self.on_changed = lambda plots: self.handler(
            Message(MessageType.EDITING_FINISHED, payload=None, caller_id=self.element_id)
        )

    def _build_row(self):
        self.button = flat_button(
            self.label, self.widget, tooltip="Give answers, groups or columns another name in this plot"
        )
        self.button.clicked.connect(lambda _=False: self._open())
        self.layout.addWidget(self.button, 1)

    def _show_control_value(self):
        count = sum(value in self.current_value for value in self.get_values())
        self.button.setText(f"Rename labels ({count} renamed)..." if count else self.label)

    def _notify(self):
        self.on_changed([])

    def rename(self, changed):
        """`changed`: {own name: new name}; an empty one restores the own name."""
        names = {**self.current_value, **changed}
        self.set_current_value({value: name for value, name in names.items() if name and name != value})

    def _open(self):
        values = self.get_values()
        others = self.find_others(values)

        def apply(changed, for_others):
            self.rename(changed)
            if for_others:
                # A label without another name here does not undo the one it has there, unless it was just cleared.
                shown = {value: self.current_value[value] for value in values if value in self.current_value}
                shown = {**changed, **shown}
                for _, setting in others:
                    own = setting.get_values()
                    setting.rename({value: name for value, name in shown.items() if value in own})
            self.on_changed([plot for plot, _ in others] if for_others else [])

        noun = "plot" if len(others) == 1 else "plots"
        show_names_popup(
            self.button,
            values,
            self.current_value,
            apply,
            option=f"Also rename them in {len(others)} other {noun}" if others else None,
        )


class DropdownResultItemSetting(ItemSetting):
    def __init__(self, label, current_value, items):
        super().__init__(label, current_value)
        self.items = items

    def _build_control(self):
        self.combo_box = NoScrollComboBox(self.widget)
        self.combo_box.setFixedHeight(CONTROL_HEIGHT)
        self.combo_box.addItems(self.items)
        self.combo_box.activated.connect(lambda index: self._commit(self.items[index]))
        self.layout.addWidget(self.combo_box, 1)

    def _show_control_value(self):
        self.combo_box.setCurrentText(self.current_value)


class PlainCheckboxResultItemSetting(ItemSetting):
    def _build_row(self):
        self.checkbox = QCheckBox(self.label, self.widget)
        self.checkbox.clicked.connect(self._commit)
        self.layout.addWidget(self.checkbox, 1)

    def _show_control_value(self):
        self.checkbox.setChecked(bool(self.current_value))


class _AbsoluteSliderStyle(QProxyStyle):
    # Makes a left-click anywhere on the groove jump the handle straight to the clicked position,
    # instead of Qt's default single page-step jump (which, on the short ranges these sliders use,
    # lurches almost from min to max on one click). Dragging is unaffected.
    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.StyleHint.SH_Slider_AbsoluteSetButtons:
            return Qt.MouseButton.LeftButton.value
        return super().styleHint(hint, option, widget, returnData)


class _SteppedSlider(QSlider):
    """A slider whose arrow keys do what the buttons next to it do."""

    _STEPS = {
        Qt.Key.Key_Left: -1,
        Qt.Key.Key_Down: -1,
        Qt.Key.Key_Right: 1,
        Qt.Key.Key_Up: 1,
        Qt.Key.Key_PageDown: -5,
        Qt.Key.Key_PageUp: 5,
    }

    def __init__(self, parent, on_step):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self._on_step = on_step

    def keyPressEvent(self, event):
        steps = self._STEPS.get(event.key())
        if steps is None:
            super().keyPressEvent(event)
        else:
            self._on_step(steps)

    def wheelEvent(self, event):
        event.ignore()  # scroll the panel instead


class SliderResultItemSetting(ItemSetting):
    """A slider for a rough choice, buttons for one step at a time and a field for an exact value. `min_value`,
    `max_value` and `step` are in the unit shown to the user. With `percent_of`, the value is shown as a percentage
    of that number. With `by_ratio`, equal distances on the slider are equal ratios: a wide range (200 to 3000)
    then leaves enough room for its small values."""

    _RATIO_POSITIONS = 1000

    def __init__(self, label, current_value, min_value, max_value, step, unit="", percent_of=None, by_ratio=False):
        super().__init__(label, current_value)
        self.min_value = min_value
        self.max_value = max_value
        self.step = step
        self.unit = "%" if percent_of is not None else unit
        self.percent_of = percent_of
        self.by_ratio = by_ratio
        step_text = f"{step:g}"
        self.decimals = len(step_text.partition(".")[2])

    def _shown(self):
        value = self.current_value
        return value if self.percent_of is None else value * 100 / self.percent_of

    def _stored(self, shown):
        if self.percent_of is None:
            return round(shown, 6) if self.decimals else int(round(shown))
        value = shown * self.percent_of / 100
        return int(round(value)) if self.percent_of > 1 else round(value, 6)

    def _text(self):
        return f"{self._shown():.{self.decimals}f}{self.unit}"

    # ----- places on the slider -----
    def _last_position(self):
        return self._RATIO_POSITIONS if self.by_ratio else int(round((self.max_value - self.min_value) / self.step))

    def _position(self, shown):
        shown = min(max(shown, self.min_value), self.max_value)
        if self.by_ratio:
            share = math.log(shown / self.min_value) / math.log(self.max_value / self.min_value)
            return int(round(share * self._RATIO_POSITIONS))
        return int(round((shown - self.min_value) / self.step))

    def _value_at(self, position):
        if self.by_ratio:
            value = self.min_value * (self.max_value / self.min_value) ** (position / self._RATIO_POSITIONS)
            position = round((value - self.min_value) / self.step)
        return min(self.min_value + position * self.step, self.max_value)

    def _build_control(self):
        def step_button(icon, tooltip, steps):
            button = icon_button(icon, tooltip, self.widget)
            button.setFixedWidth(STEP_WIDTH)
            button.setAutoRepeat(True)
            button.clicked.connect(lambda _=False: self._move_by(steps))
            return button

        self.slider = _SteppedSlider(self.widget, self._move_by)
        self.slider.setRange(0, self._last_position())
        # A base style of its own: a proxy deletes the style object it is given, here the shared one of the app.
        self._slider_style = _AbsoluteSliderStyle("Fusion")
        self._slider_style.setParent(self.slider)
        self.slider.setStyle(self._slider_style)
        self.slider.valueChanged.connect(lambda position: self._set_shown(self._value_at(position)))
        track = QHBoxLayout()
        track.setSpacing(0)
        track.addWidget(step_button("mdi6.minus", "One step less", -1))
        track.addWidget(self.slider, 1)
        track.addWidget(step_button("mdi6.plus", "One step more", 1))
        self.layout.addLayout(track, 1)

        self.field = QLineEdit(self.widget)
        self.field.setFixedWidth(NUMBER_WIDTH)
        self.field.setAlignment(Qt.AlignmentFlag.AlignRight)
        style_field(self.field)
        self.field.editingFinished.connect(self._field_edited)
        self.layout.addWidget(self.field)

        # The plot is redrawn once the value rests, not on every step of a drag.
        self._debounce = QTimer(self.widget)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(120)
        self._debounce.timeout.connect(self._notify)

    def _show_control_value(self):
        self.slider.blockSignals(True)
        self.slider.setValue(self._position(self._shown()))
        self.slider.blockSignals(False)
        self.field.setText(self._text())

    def _move_by(self, steps):
        """To the next multiple of the step in that direction, counted from the value as the user sees it."""
        place = (round(self._shown(), self.decimals) - self.min_value) / self.step
        place = math.floor(place + 1e-6) if steps > 0 else math.ceil(place - 1e-6)
        shown = self.min_value + (place + steps) * self.step
        self._set_shown(min(max(shown, self.min_value), self.max_value))
        self._show_control_value()

    def _set_shown(self, shown):
        value = self._stored(shown)
        if value == self.current_value:
            return
        self.set_current_value(value)
        self.field.setText(self._text())
        self._reset.setVisible(self.is_modified())
        self._debounce.start()

    def _field_edited(self):
        if not self.field.isModified():
            return
        try:
            shown = float(self.field.text().strip().removesuffix(self.unit).replace(",", "."))
        except ValueError:
            self.show_value()  # not a number: back to the last value
            return
        self._commit(self._stored(min(max(shown, self.min_value), self.max_value)))


def _hex(color) -> str:
    return "#%02x%02x%02x" % tuple(int(c) for c in color)


def plot_palette_rows():
    """Colors offered for plots: lighter, base and darker variants of the plot theme's colors, then neutrals
    from white to black."""
    base_colors = Colors().colors

    def _mix(color, target, share):
        return tuple(int(round(c + (target - c) * share)) for c in color)

    neutrals = [(level,) * 3 for level in (255, 224, 176, 128, 96, 48, 0)]
    rows = [[_mix(c, 255, 0.45) for c in base_colors], base_colors, [_mix(c, 0, 0.35) for c in base_colors], neutrals]
    return [[_hex(color) for color in row] for row in rows]


def color_swatch(parent, get_color, on_choose):
    """Button filled with the current color of a plot part; opens the shared color picker."""
    button = QPushButton(parent)

    def choose(hex_color):
        on_choose(tuple(int(hex_color[i : i + 2], 16) for i in (1, 3, 5)))

    button.clicked.connect(
        lambda _=False: show_color_picker(
            button, choose, near=button, dim=False, current=_hex(get_color()), palette_rows=plot_palette_rows()
        )
    )
    return button


class ColorGridItemSetting(ItemSetting):
    def __init__(self, current_color: Tuple[int, int, int], label: str = "Color"):
        super().__init__(label, tuple(current_color))

    def set_current_value(self, value):
        self.current_value = tuple(value)  # a list when it comes from a project file

    def _build_control(self):
        self.color_button = color_swatch(self.widget, lambda: self.current_value, self._commit)
        self.layout.addWidget(self.color_button)
        self.layout.addStretch(1)

    def _show_control_value(self):
        style_color_swatch(self.color_button, _hex(self.current_value))


def _scale_strip(colors, width, height, ratio):
    """Pixmap of a color scale: equal blocks for a categorical one, a smooth ramp otherwise."""
    pixmap = QPixmap(int(width * ratio), int(height * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    outline = QPainterPath()
    outline.addRoundedRect(QRectF(0, 0, width, height), 3, 3)
    painter.setClipPath(outline)
    if len(colors) > 20:
        gradient = QLinearGradient(0, 0, width, 0)
        for i, color in enumerate(colors):
            gradient.setColorAt(i / (len(colors) - 1), QColor(*color))
        painter.fillRect(QRectF(0, 0, width, height), QBrush(gradient))
    else:
        block = width / len(colors)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for i, color in enumerate(colors):
            painter.fillRect(QRectF(i * block, 0, block + 1, height), QColor(*color))
    painter.end()
    return pixmap


class ColorScaleItemSetting(ItemSetting):
    """A color scale, shown as a strip of its colors. `get_palette` gives the colors "Auto" stands for."""

    def __init__(self, label, current_value, items):
        super().__init__(label, current_value)
        self.items = items
        self.get_palette = lambda: Colors().colors

    def _strip(self, name, width, height):
        return _scale_strip(scale_preview(name, self.get_palette()), width, height, self.widget.devicePixelRatioF())

    def _build_control(self):
        self.button = QPushButton(self.widget)
        self.button.setFixedHeight(CONTROL_HEIGHT)
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setIconSize(QSize(130, 14))
        self.button.clicked.connect(lambda _=False: self._open_popup())
        self.layout.addWidget(self.button, 1)

    def _show_control_value(self):
        self.button.setIcon(self._strip(self.current_value, 130, 14))
        self.button.setToolTip(scale_label(self.current_value))

    def _open_popup(self):
        content = QWidget()
        grid = QGridLayout(content)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setSpacing(0)
        popup = None

        def choose(name):
            popup.close()
            self._commit(name)

        for i, name in enumerate(self.items):
            row = QWidgetClickable(content)
            row.setCursor(Qt.CursorShape.PointingHandCursor)
            set_stylesheet(
                row,
                css(
                    background_color=Style.Color.Selection if name == self.current_value else "transparent",
                    border="none",
                    border_radius=Style.General.border_radius_small,
                ),
                css("#id:hover", background_color=Style.Color.Selection),
            )
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(8, 5, 8, 5)
            row_layout.setSpacing(10)
            strip = QLabel(row)
            strip.setPixmap(self._strip(name, 110, 14))
            row_layout.addWidget(strip)
            row_layout.addWidget(QLabel(scale_label(name), row), 1)
            if name in COLORBLIND_SAFE:
                eye = QLabel(row)
                eye.setPixmap(qta.icon("mdi6.eye-check-outline", color=Style.Color.SecondaryText.value).pixmap(16, 16))
                eye.setToolTip("Colorblind-safe")
                row_layout.addWidget(eye)
            row.clicked.connect(lambda n=name: choose(n))
            grid.addWidget(row, i, 0)
        note = QHBoxLayout()
        note.setContentsMargins(8, 6, 8, 2)
        note.setSpacing(5)
        note_icon = QLabel(content)
        note_icon.setPixmap(qta.icon("mdi6.eye-check-outline", color=Style.Color.SecondaryText.value).pixmap(16, 16))
        note_text = QLabel("Colorblind-safe", content)
        set_stylesheet(note_text, css(color=Style.Color.SecondaryText))
        note.addWidget(note_icon)
        note.addWidget(note_text, 1)
        grid.addLayout(note, len(self.items), 0)
        popup = OverlayPopup(self.button, content, near=self.button, dim=False, below=True, resizable=False)


def finite_number(text):
    """The number in `text`, or None if it holds none ("nan" and "inf" are not places on an axis)."""
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _is_number_or_blank(text) -> bool:
    return not text or finite_number(text) is not None


class XYRow(BasePanelElement):
    """The same setting of both axes side by side. A blank field means automatic, which the gray hint says.
    An axis without the setting (named categories instead of numbers) gets no field."""

    def __init__(self, label, x_setting, y_setting, hint, header=False):
        super().__init__()
        self.label = label
        self.settings = (x_setting, y_setting)
        self.hint = hint
        self.header = header

    def is_visible(self):
        return any(setting.is_visible() for setting in self.settings)

    def setup(self):
        self.widget = QWidget(self.parent_widget)
        self.layout = QGridLayout(self.widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setHorizontalSpacing(ROW_SPACING)
        self.layout.setVerticalSpacing(2)
        self.layout.addWidget(row_label(self.label, self.widget), 1, 0)
        self._fields = []
        for column, (axis, setting) in enumerate(zip("XY", self.settings), start=1):
            self.layout.setColumnStretch(column, 1)
            if not setting.is_visible():
                continue
            if self.header:
                heading = QLabel(axis, self.widget)
                heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
                set_stylesheet(heading, css(color=Style.Color.SecondaryText))
                self.layout.addWidget(heading, 0, column)
            field = QLineEdit(self.widget)
            field.setPlaceholderText(self.hint)
            style_field(field)
            field.editingFinished.connect(lambda f=field, s=setting: self._edited(f, s))
            self.layout.addWidget(field, 1, column)
            self._fields.append((field, setting))
        self._reset = _reset_button(self.widget, self._restore)
        self.layout.addWidget(self._reset, 1, 3)
        self.show_value()

    def show_value(self):
        for field, setting in self._fields:
            field.setText(str(setting.get_current_value()))
        self._reset.setVisible(any(setting.is_modified() for _, setting in self._fields))

    def _edited(self, field, setting):
        if not field.isModified():
            return
        text = field.text().strip().replace(",", ".")
        if _is_number_or_blank(text) and text != setting.get_current_value():
            setting.set_current_value(text)
            self._notify()
        self.show_value()

    def _restore(self):
        for _, setting in self._fields:
            setting.restore_default_value()
        self.show_value()
        self._notify()

    def _notify(self):
        self.handler(Message(MessageType.EDITING_FINISHED, payload=None, caller_id=self.element_id))


class SeriesRow(BasePanelElement):
    """Everything about one group of a plot: its color next to its name, and the rest (fill, line, ...) below,
    opened by a click. The parts of a group (bars and their line) share the color as long as it is the same."""

    def __init__(self, label, configs, is_open=False):
        super().__init__()
        self.label = label
        self.colors = [config.color for config in configs]
        self.details = [s for config in configs for s in config.shown_settings if s is not config.color]
        self.is_open = is_open

    def is_visible(self):
        return True

    def setup(self):
        self.widget = QWidget(self.parent_widget)
        self.layout = QVBoxLayout(self.widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(4)

        head = QWidgetClickable(self.widget)
        head.setCursor(Qt.CursorShape.PointingHandCursor)
        head.clicked.connect(self._toggle)
        head_layout = QHBoxLayout(head)
        head_layout.setContentsMargins(0, 0, 0, 0)
        head_layout.setSpacing(ROW_SPACING)
        self._swatches = []
        shared = len({setting.get_current_value() for setting in self.colors}) == 1
        for group in [self.colors] if shared else [[setting] for setting in self.colors]:
            swatch = color_swatch(
                head, lambda g=group: g[0].get_current_value(), lambda color, g=group: self._set_color(g, color)
            )
            head_layout.addWidget(swatch)
            self._swatches.append((swatch, group))
        name = QLabel(head)
        room = 215 - 40 * len(self._swatches)
        name.setText(name.fontMetrics().elidedText(self.label, Qt.TextElideMode.ElideRight, room))
        name.setToolTip(self.label)
        head_layout.addWidget(name, 1)
        self._chevron = QLabel(head)
        head_layout.addWidget(self._chevron)
        self._reset = _reset_button(head, self._restore_colors)
        head_layout.addWidget(self._reset)
        self.layout.addWidget(head)

        self._body = QWidget(self.widget)
        body_layout = QVBoxLayout(self._body)
        body_layout.setContentsMargins(0, 0, 0, 6)
        body_layout.setSpacing(4)
        for setting in self.details:
            setting.inject(self._body, self.handler, self.element_id)
            setting.setup()
            body_layout.addWidget(setting.widget)
        self.layout.addWidget(self._body)
        self._show_open()
        self.show_value()

    def show_value(self):
        for swatch, group in self._swatches:
            style_color_swatch(swatch, _hex(group[0].get_current_value()))
        self._reset.setVisible(any(setting.is_modified() for setting in self.colors))

    def _toggle(self):
        self.is_open = not self.is_open
        self._show_open()

    def _show_open(self):
        self._body.setVisible(self.is_open)
        icon = "mdi6.chevron-down" if self.is_open else "mdi6.chevron-right"
        self._chevron.setPixmap(qta.icon(icon, color=Style.Color.SecondaryText.value).pixmap(16, 16))

    def _set_color(self, group, color):
        for setting in group:
            setting.set_current_value(color)
        self._changed()

    def _restore_colors(self):
        for setting in self.colors:
            setting.restore_default_value()
        self._changed()

    def _changed(self):
        self.show_value()
        self.handler(Message(MessageType.EDITING_FINISHED, payload=None, caller_id=self.element_id))
