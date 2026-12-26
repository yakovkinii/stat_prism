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


import qtawesome as qta
from PySide6.QtCore import QEvent, QObject, QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QCheckBox, QLabel, QPushButton, QStyle

from src.common.constant import is_light_color
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet

# The one look for small controls in the settings panel and its popups: flat, 1px border, the same
# corner radius and height, so a button, a field and a combo box in one row line up.
CONTROL_HEIGHT = 26


def primary_text_color():
    return Style.Color.TextOnLight if is_light_color(Style.Color.Highlight.value) else "white"


def style_flat_button(button, primary=False, active=False):
    """Flat push button. `primary` is the filled accent button (one per dialog); `active` marks a
    button whose setting is in use (accent border + bold)."""
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        base = dict(
            color=primary_text_color(),
            background_color=Style.Color.Highlight,
            border=f"1px solid {Style.Color.Highlight}",
            font_weight="bold",
        )
        hover_border = Style.Color.Text
    else:
        base = dict(
            color=Style.Color.Text,
            background_color=Style.Color.BackgroundEdit,
            border=f"1px solid {Style.Color.Highlight if active else Style.Color.BorderElevated}",
            font_weight="bold" if active else "normal",
        )
        hover_border = Style.Color.Highlight
    set_stylesheet(
        button,
        css(border_radius=Style.General.border_radius_small, padding="2px 8px", **base),
        css("#id:hover", border_color=hover_border),
        css("#id:focus", border_color=hover_border),
        css(
            "#id:disabled",
            color=Style.Color.BorderElevated,
            background_color="transparent",
            border_color=Style.Color.BorderElevated,
        ),
    )


def flat_button(text, parent=None, primary=False, active=False, tooltip=""):
    button = QPushButton(text, parent)
    button.setFixedHeight(CONTROL_HEIGHT)
    if tooltip:
        button.setToolTip(tooltip)
    style_flat_button(button, primary=primary, active=active)
    return button


def style_field(field, alert=False):
    """Text or number field with an explicit border (the native one loses edges at fractional display
    scales). For number fields without arrow buttons only: styling makes Qt drop the arrows."""
    field.setFixedHeight(CONTROL_HEIGHT)
    set_stylesheet(
        field,
        css(
            color=Style.Color.Text,
            background_color=Style.Color.BackgroundEdit,
            border="1px solid red" if alert else f"1px solid {Style.Color.BorderElevated}",
            border_radius=Style.General.border_radius_small,
            padding="0px 6px",
        ),
        css("#id:focus", border_color="red" if alert else Style.Color.Highlight),
        css("#id:disabled", color=Style.Color.SecondaryText, background_color="transparent"),
    )


class _Elided:
    """Shows as much of the text as fits, ending in an ellipsis when it is cut. `text()` is the full text."""

    _full_text = ""

    def setText(self, text):
        self._full_text = text
        self._fit()

    def text(self):
        return self._full_text

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self._fit()

    def _fit(self):
        shown = self.fontMetrics().elidedText(self._full_text, Qt.TextElideMode.ElideRight, self._text_room())
        super().setText(self._displayed(shown))

    def _displayed(self, text):
        return text


class ElidedLabel(_Elided, QLabel):
    """One-line label for a long name in a narrow row. `padding` is the horizontal padding of its style."""

    def __init__(self, text, parent=None, padding=0):
        super().__init__(parent)
        self._padding = padding
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setText(text)

    def _text_room(self):
        return max(0, self.width() - 2 * self._padding)


class ElidedCheckBox(_Elided, QCheckBox):
    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(1)  # may be narrower than its text
        self.setText(text)

    def _text_room(self):
        style = self.style()
        box = style.pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth, None, self)
        gap = style.pixelMetric(QStyle.PixelMetric.PM_CheckBoxLabelSpacing, None, self)
        return max(0, self.width() - box - gap - 4)

    def _displayed(self, text):
        return text.replace("&", "&&")


def fit_check_box_text(check_box, names, separator, suffix, width):
    """Label "name<separator>name<suffix>" that shortens only the names, so that the part after a long name
    (which factor, how strong) stays visible. The full text is in the tooltip."""
    check_box.setToolTip(separator.join(names) + suffix)
    metrics = check_box.fontMetrics()
    room = width - metrics.horizontalAdvance(separator * (len(names) - 1) + suffix)
    short = [metrics.elidedText(name, Qt.TextElideMode.ElideRight, room // len(names)) for name in names]
    check_box.setText((separator.join(short) + suffix).replace("&", "&&"))


def style_frame(frame, alert=False):
    """The rounded outline around a group of controls; red when its input needs attention."""
    set_stylesheet(
        frame,
        css(border="1px solid red" if alert else f"1px solid {Style.Color.BorderElevated}", border_radius="6px"),
    )


def style_list(list_widget, alert=False):
    """List of columns: rounded, with a selection that stays visible over the columns' color tags."""
    set_stylesheet(
        list_widget,
        css(
            background_color=Style.Color.BackgroundEdit,
            border="1px solid red" if alert else f"1px solid {Style.Color.BorderElevated}",
            border_radius="6px",
            padding="2px",
            outline="none",
        ),
        css("#id::item:selected", background_color=Style.Color.Highlight, color=primary_text_color()),
    )


def style_color_swatch(button, color, emphasized=False):
    """A color-tag button: filled with the color, or a palette glyph when there is none. `emphasized`
    marks a color set here rather than inherited."""
    has_color = isinstance(color, str) and bool(color)
    button.setFixedSize(34, CONTROL_HEIGHT)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    set_stylesheet(
        button,
        css(
            background_color=color if has_color else Style.Color.BackgroundEdit,
            border=f"2px solid {Style.Color.Highlight}" if emphasized else f"1px solid {Style.Color.BorderElevated}",
            border_radius=Style.General.border_radius_small,
            padding="0",
        ),
        css("#id:hover", border_color=Style.Color.Highlight),
    )
    button.setIcon(QIcon() if has_color else qta.icon("mdi6.palette-outline", color=Style.Color.SecondaryText.value))
    button.setIconSize(QSize(16, 16))


def style_combo(combo, alert=False):
    """Combo box matching the flat buttons and fields. The arrow is painted by NoScrollComboBox,
    because styling a QComboBox border makes Qt drop the native one."""
    set_stylesheet(
        combo,
        css(
            color=Style.Color.Text,
            background_color=Style.Color.BackgroundEdit,
            border="1px solid red" if alert else f"1px solid {Style.Color.BorderElevated}",
            border_radius=Style.General.border_radius_small,
            padding="1px 4px 1px 6px",  # the drop-down area below is reserved on top of this
        ),
        css("#id:hover", border_color="red" if alert else Style.Color.Highlight),
        css("#id::drop-down", border="none", width="20px"),
        css("#id::down-arrow", image="none"),
    )


def popup_close_button(parent, on_click):
    """The round close button of a centered viewer popup, so it is obvious how to dismiss it (clicking
    outside the content, or Escape, also closes). The caller positions it."""
    button = QPushButton(parent)
    button.setIcon(qta.icon("mdi6.close", color=Style.Color.Text.value))
    button.setIconSize(QSize(18, 18))
    button.setFixedSize(32, 32)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.setToolTip("Close (Esc)")
    set_stylesheet(
        button,
        css(
            background_color=Style.Color.BackgroundPanel,
            border=f"1px solid {Style.Color.BorderElevated}",
            border_radius="16px",
        ),
        css("#id:hover", border_color=Style.Color.Highlight),
    )
    button.clicked.connect(lambda _=False: on_click())
    return button


class ResizeWatcher(QObject):
    """Calls back when the widget it is installed on (`installEventFilter`) is resized."""

    def __init__(self, parent, on_resize):
        super().__init__(parent)
        self._on_resize = on_resize

    def eventFilter(self, _watched, event):
        if event.type() == QEvent.Type.Resize:
            self._on_resize()
        return False


def scroll_sideways(bar, event):
    """Move a horizontal scroll bar with a mouse wheel, or with a trackpad in the direction of the fingers."""
    delta = event.pixelDelta() if not event.pixelDelta().isNull() else event.angleDelta()
    bar.setValue(bar.value() - (delta.x() if abs(delta.x()) > abs(delta.y()) else delta.y()))
    event.accept()


class EscapeClosesMixin:
    """For full-window popup overlays: claim Escape ahead of the main window's global Escape shortcut
    (which deselects the study and leaves the panel), so it reaches the popup's own keyPressEvent."""

    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape:
            event.accept()
            return True
        return super().event(event)
