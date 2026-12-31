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


"""The application-wide look: palette, style sheet and native-control drawing, installed once at startup.

Everything not styled by its own widget (scrollbars, sliders, menus, drop-down lists, plain buttons, check boxes,
message boxes, tooltips) gets its look here, so it matches the flat controls in controls.py."""

import sys

import qtawesome as qta
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import QProxyStyle, QStyle

from src.common.ui_theme import IS_DARK_THEME
from src.pyside_ext.controls import primary_text_color
from src.pyside_ext.styling import Style


def _palette(base: QPalette) -> QPalette:
    palette = QPalette(base)
    color = Style.Color
    for role, value in (
        (QPalette.ColorRole.Window, color.BackgroundElevated),
        (QPalette.ColorRole.WindowText, color.Text),
        (QPalette.ColorRole.Button, color.BackgroundElevated),
        (QPalette.ColorRole.ButtonText, color.Text),
        (QPalette.ColorRole.Base, color.BackgroundEdit),
        (QPalette.ColorRole.AlternateBase, color.BackgroundElevated),
        (QPalette.ColorRole.Text, color.Text),
        (QPalette.ColorRole.PlaceholderText, color.SecondaryText),
        (QPalette.ColorRole.ToolTipBase, color.BackgroundElevated),
        (QPalette.ColorRole.ToolTipText, color.Text),
        (QPalette.ColorRole.Highlight, color.Selection),
        (QPalette.ColorRole.HighlightedText, color.Text),
    ):
        palette.setColor(role, QColor(value.value))
    # Disabled-state text, so grayed controls remain legible on the dark chrome.
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(color.SecondaryText.value))
    return palette


def _style_sheet() -> str:
    c = Style.Color
    thumb = "#5a5a5a" if IS_DARK_THEME else "#c4c4c4"
    thumb_hover = "#7a7a7a" if IS_DARK_THEME else "#9a9a9a"
    return f"""
    /* Slim scrollbars without arrow buttons */
    QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; border: none; }}
    QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0; border: none; }}
    QScrollBar::handle {{ background: {thumb}; border-radius: 3px; margin: 3px; }}
    QScrollBar::handle:hover, QScrollBar::handle:pressed {{ background: {thumb_hover}; }}
    QScrollBar::handle:vertical {{ min-height: 36px; }}
    QScrollBar::handle:horizontal {{ min-width: 36px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

    QPushButton {{
        color: {c.Text}; background-color: {c.BackgroundEdit}; border: 1px solid {c.BorderElevated};
        border-radius: 4px; padding: 4px 6px;
    }}
    QPushButton:hover, QPushButton:focus {{ border-color: {c.Highlight}; }}
    QPushButton:pressed {{ background-color: {c.Selection}; }}
    QPushButton:disabled {{ color: {c.SecondaryText}; background-color: transparent; }}
    QMessageBox QPushButton, QInputDialog QPushButton, QProgressDialog QPushButton {{
        min-width: 70px; padding: 4px 10px;
    }}
    QMessageBox QPushButton:default, QInputDialog QPushButton:default {{
        color: {primary_text_color()}; background-color: {c.Highlight}; border-color: {c.Highlight};
    }}

    QPlainTextEdit {{
        color: {c.Text}; background: {c.BackgroundEdit}; border: 1px solid {c.BorderElevated};
        border-radius: 4px; padding: 3px;
    }}
    QPlainTextEdit:focus {{ border-color: {c.Highlight}; }}

    QMenuBar {{ background: transparent; }}
    QMenuBar::item {{ padding: 4px 8px; background: transparent; border-radius: 4px; }}
    QMenuBar::item:selected {{ background: {c.Selection}; }}
    QMenu {{ background: {c.BackgroundEdit}; border: 1px solid {c.BorderElevated}; padding: 4px; }}
    QMenu::item {{ color: {c.Text}; padding: 5px 24px 5px 26px; border-radius: 4px; }}
    QMenu::item:selected {{ background: {c.Selection}; }}
    QMenu::item:disabled {{ color: {c.SecondaryText}; }}
    QMenu::separator {{ height: 1px; background: {c.Border}; margin: 4px 6px; }}
    QMenu::indicator {{ width: 16px; height: 16px; left: 5px; }}
    QMenu::right-arrow {{ width: 10px; height: 10px; right: 6px; }}

    QComboBox {{ combobox-popup: 0; }}
    QComboBox QAbstractItemView {{
        color: {c.Text}; background: {c.BackgroundEdit}; border: 1px solid {c.BorderElevated}; outline: none;
        padding: 3px; selection-background-color: {c.Selection}; selection-color: {c.Text};
    }}
    QComboBox QAbstractItemView::item {{ min-height: 24px; padding: 0 5px; border-radius: 3px; }}
    QComboBox QAbstractItemView::item:hover, QComboBox QAbstractItemView::item:selected {{
        color: {c.Text}; background: {c.Selection};
    }}

    QToolTip {{
        color: {c.Text}; background-color: {c.BackgroundEdit}; border: 1px solid {c.BorderElevated}; padding: 4px;
    }}

    QSlider {{ min-height: 20px; }}
    QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {thumb}; }}
    QSlider::sub-page:horizontal {{ height: 4px; border-radius: 2px; background: {c.Highlight}; }}
    QSlider::handle:horizontal {{
        width: 12px; height: 12px; margin: -5px 0; border-radius: 7px;
        background: {c.BackgroundEdit}; border: 1px solid {c.Highlight};
    }}
    QSlider::handle:horizontal:hover, QSlider::handle:horizontal:pressed {{ background: {c.Highlight}; }}

    QProgressBar {{ background: {c.Border}; border: none; border-radius: 2px; min-height: 4px; max-height: 4px; }}
    QProgressBar::chunk {{ background: {c.Highlight}; border-radius: 2px; }}
    """


class AppStyle(QProxyStyle):
    """Fusion with flat check boxes and radio buttons (in the accent color) and line icons in message
    boxes. A style rather than a style sheet: a sheet can only draw the check mark from an image file."""

    def __init__(self):
        super().__init__("Fusion")
        icons = QStyle.StandardPixmap
        self._icons = {
            icons.SP_MessageBoxWarning: ("mdi6.alert-circle-outline", Style.Color.Warning),
            icons.SP_MessageBoxCritical: ("mdi6.close-circle-outline", Style.Color.Danger),
            icons.SP_MessageBoxInformation: ("mdi6.information-outline", Style.Color.SecondaryText),
            icons.SP_MessageBoxQuestion: ("mdi6.help-circle-outline", Style.Color.SecondaryText),
        }

    def standardIcon(self, icon, option=None, widget=None):
        if icon in self._icons:
            name, color = self._icons[icon]
            return qta.icon(name, color=color.value)
        return super().standardIcon(icon, option, widget)

    def drawPrimitive(self, element, option, painter, widget=None):
        kinds = QStyle.PrimitiveElement
        if element in (kinds.PE_IndicatorCheckBox, kinds.PE_IndicatorItemViewItemCheck):
            self._draw_indicator(option, painter, round_=False)
        elif element == kinds.PE_IndicatorMenuCheckMark:
            self._draw_indicator(option, painter, round_=False)
        elif element == kinds.PE_IndicatorRadioButton:
            self._draw_indicator(option, painter, round_=True)
        else:
            super().drawPrimitive(element, option, painter, widget)

    @staticmethod
    def _draw_indicator(option, painter, round_):
        flags = QStyle.StateFlag
        enabled = bool(option.state & flags.State_Enabled)
        checked, partial = bool(option.state & flags.State_On), bool(option.state & flags.State_NoChange)
        side = min(option.rect.width(), option.rect.height(), 16) - 1
        box = QRectF(0, 0, side, side)
        box.moveCenter(QRectF(option.rect).center())
        filled = (checked or partial) and enabled
        hover = enabled and bool(option.state & flags.State_MouseOver)
        accent, muted = QColor(Style.Color.Highlight.value), QColor(Style.Color.SecondaryText.value)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(accent if filled or hover else muted, 1))
        painter.setBrush(accent if filled else QColor(Style.Color.BackgroundEdit.value))
        painter.drawEllipse(box) if round_ else painter.drawRoundedRect(box, 3, 3)
        mark = QColor(str(primary_text_color())) if filled else muted
        if round_ and checked:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(mark)
            painter.drawEllipse(box.center(), side * 0.22, side * 0.22)
        elif checked or partial:
            painter.setPen(QPen(mark, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            points = ((0.27, 0.5), (0.73, 0.5)) if partial else ((0.24, 0.53), (0.43, 0.71), (0.77, 0.32))
            painter.drawPolyline(QPolygonF([QPointF(box.left() + x * side, box.top() + y * side) for x, y in points]))
        painter.restore()


def apply_app_style(app):
    """Install the look. Must run before any window is created."""
    app.setStyle(AppStyle())
    # Match the native parts (title bar, file dialogs) to the theme where the setter exists (Qt 6.8+);
    # for older Qt the launcher requests it through QT_QPA_PLATFORM.
    try:
        app.styleHints().setColorScheme(Qt.ColorScheme.Dark if IS_DARK_THEME else Qt.ColorScheme.Light)
    except (AttributeError, TypeError):
        pass
    if sys.platform == "darwin":  # its own sizes are meant for 72 points per inch, see launcher.py
        font = app.font()
        font.setPointSize(9)
        app.setFont(font)
    app.setPalette(_palette(app.style().standardPalette()))
    app.setStyleSheet(_style_sheet())
