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
from PySide6 import QtWidgets
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor

from src.common.messages import Message, MessageType
from src.pyside_ext.elements.base import BasePanelElement
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet

_TEXT_TINT = 0.35  # share of the tint in the color of the text


def _tinted_text_color(tint):
    text, tint = QColor(Style.Color.Text.value), QColor(tint)
    channels = zip(text.getRgb()[:3], tint.getRgb()[:3])
    return QColor(*(round(a + (b - a) * _TEXT_TINT) for a, b in channels)).name()


class LargeButton(BasePanelElement):
    def __init__(self, label_text, icon_path, tint=None):
        """`tint` is a color for the icon, and a hint of it for the text."""
        super().__init__()
        self.label = None
        self.widget = None

        self.label_text = label_text
        self.tint = tint
        self.icon_path = icon_path if icon_path is not None else "msc.blank"

    def setup(self):
        self.widget = QtWidgets.QPushButton(self.label_text)
        self.widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.widget.setCursor(Qt.CursorShape.PointingHandCursor)
        set_stylesheet(
            self.widget,
            css(
                font_family=Style.FontFamily.Interface,
                font_size="13pt",  # the longest name fits beside the scrollbar of the menu
                text_align="left",
                color=_tinted_text_color(self.tint) if self.tint else Style.Color.Text,
                background_color=Style.Color.BackgroundEdit,
                border=f"1px solid {Style.Color.BorderElevated}",
                border_radius="6px",
                padding="0px 4px 0px 12px",
            ),
            css("#id:hover", border_color=Style.Color.Highlight),
            css("#id:pressed", background_color=Style.Color.Selection),
            css("#id:disabled", color=Style.Color.SecondaryText, background_color="transparent"),
        )
        self.widget.setText(f"  {self.label_text}")  # gap between icon and text
        self.widget.setIcon(qta.icon(self.icon_path, color=self.tint or Style.Color.Text.value))
        self.widget.setIconSize(QSize(34, 34))
        self.widget.setFixedHeight(62)
        self.widget.clicked.connect(self.clicked)

    def clicked(self):
        message = Message(message_type=MessageType.CLICKED, caller_id=self.element_id, payload=None)
        self.handler(message)
