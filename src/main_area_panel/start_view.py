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

import os

import qtawesome as qta
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from src.common.config import read_recent_files, write_recent_files
from src.pyside_ext.controls import flat_button
from src.pyside_ext.elements.utility.primitive_elements import QWidgetClickable
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet

_WIDTH = 620


class StartView(QWidget):
    """What the main area shows before there is any data: a place to drop a file, and the recent files."""

    def __init__(self, parent, on_browse, on_open):
        super().__init__(parent)
        self._on_open = on_open
        outer = QHBoxLayout(self)
        outer.setContentsMargins(20, 70, 20, 20)
        column = QWidget(self)
        column.setMaximumWidth(_WIDTH)
        column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        outer.addStretch(1)
        outer.addWidget(column, 100)
        outer.addStretch(1)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(28)

        self.drop_zone = QWidgetClickable(column)
        self.drop_zone.setCursor(Qt.CursorShape.PointingHandCursor)
        self.drop_zone.clicked.connect(on_browse)
        zone = QVBoxLayout(self.drop_zone)
        zone.setContentsMargins(20, 34, 20, 34)
        zone.setSpacing(8)
        icon = QLabel(self.drop_zone)
        icon.setPixmap(qta.icon("mdi6.tray-arrow-down", color=Style.Color.Highlight.value).pixmap(40, 40))
        for widget, style in (
            (icon, {}),
            (
                QLabel("Drop a file here, or click to choose one", self.drop_zone),
                dict(color=Style.Color.Text, font_size=Style.FontSize.larger),
            ),
            (
                QLabel("Excel, CSV, SPSS, Stata, SAS, jamovi, or a StatPrism project", self.drop_zone),
                dict(color=Style.Color.SecondaryText, font_size=Style.FontSize.smaller),
            ),
        ):
            widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
            set_stylesheet(widget, css(background="transparent", border="none", **style))
            zone.addWidget(widget)
        layout.addWidget(self.drop_zone)
        self.set_drop_active(False)

        self.recent = QWidget(column)
        self.recent_layout = QVBoxLayout(self.recent)
        self.recent_layout.setContentsMargins(0, 0, 0, 0)
        self.recent_layout.setSpacing(2)
        header = QHBoxLayout()
        title = QLabel("Recent files", self.recent)
        set_stylesheet(title, css(color=Style.Color.SecondaryText, font_size=Style.FontSize.smaller))
        header.addWidget(title)
        header.addStretch(1)
        clear = flat_button("Clear list", self.recent, tooltip="Forget these files (the files themselves stay)")
        clear.clicked.connect(self._clear_recent)
        header.addWidget(clear)
        self.recent_layout.addLayout(header)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(2)
        self.recent_layout.addLayout(self.rows)
        layout.addWidget(self.recent)

    def showEvent(self, event):
        super().showEvent(event)
        self._fill_recent()

    def set_drop_active(self, active):
        """Highlight the drop zone while a file is dragged over the window."""
        color = Style.Color.Highlight if active else Style.Color.BorderElevated
        set_stylesheet(
            self.drop_zone,
            css(background=Style.Color.BackgroundEdit, border=f"2px dashed {color}", border_radius="10px"),
            css("#id:hover", border_color=Style.Color.Highlight),
        )

    def _clear_recent(self):
        write_recent_files([])
        self._fill_recent()

    def _fill_recent(self):
        while self.rows.count():
            widget = self.rows.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        paths = read_recent_files()
        self.recent.setVisible(bool(paths))
        for path in paths:
            self.rows.addWidget(self._build_row(path))

    def _build_row(self, path):
        row = QWidgetClickable(self.recent)
        row.setCursor(Qt.CursorShape.PointingHandCursor)
        row.setToolTip(path)
        row.clicked.connect(lambda: self._on_open(path))
        set_stylesheet(row, css(border="none", border_radius="6px"), css("#id:hover", background=Style.Color.Selection))
        layout = QHBoxLayout(row)
        layout.setContentsMargins(8, 7, 8, 7)
        layout.setSpacing(10)
        icon = QLabel(row)
        icon_name = "mdi6.chart-box-outline" if path.lower().endswith(".sp") else "mdi6.table-large"
        icon.setPixmap(qta.icon(icon_name, color=Style.Color.SecondaryText.value).pixmap(18, 18))
        layout.addWidget(icon)
        name = QLabel(os.path.basename(path), row)
        name.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(name)
        folder = QLabel(row)
        folder.setTextFormat(Qt.TextFormat.PlainText)
        folder.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        folder.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        room = _WIDTH - 70 - name.sizeHint().width()
        folder.setText(folder.fontMetrics().elidedText(os.path.dirname(path), Qt.TextElideMode.ElideMiddle, room))
        for label, color in ((icon, None), (name, Style.Color.Text), (folder, Style.Color.SecondaryText)):
            style = {"color": color} if color else {}
            set_stylesheet(label, css(background="transparent", border="none", **style))
        layout.addWidget(folder, 1)
        return row
