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
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from src.common.constant import ColumnType
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.controls import flat_button
from src.pyside_ext.elements.utility.primitive_elements import QLabelClickable, QWidgetClickable
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig
from src.side_area_panel.modules.dp_calculate_scale.dp_calculate_scale_result import (
    CalculateScaleStudyConfig,
    scale_configs,
    scale_items,
    scale_label,
)

_ITEM_TYPES = (ColumnType.NUMERIC, ColumnType.ORDINAL)


class IISPWACScaleList(ItemInSidePanelWithAutoConfig):
    """The scales of a Calculate Scale step; the controls below the list edit the highlighted one. With
    a single scale only the "Add another scale" button shows. What the clicks do is up to the panel."""

    def __init__(self):
        super().__init__()
        self.value = None  # config field `scales`
        self._broken = []
        self.handler_select = None
        self.handler_delete = None
        self.handler_add = None

    def post_init(self, name, parent_widget):
        self.name = name
        self.widget = QWidget(parent_widget)
        self.layout = QVBoxLayout(self.widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(6)
        self.rows = QWidget(self.widget)
        self.rows_layout = QVBoxLayout(self.rows)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(2)
        self.layout.addWidget(self.rows)
        self.add_button = flat_button("Add another scale", self.widget)
        self.add_button.clicked.connect(lambda: self.handler_add())
        self.layout.addWidget(self.add_button)

    def set_handlers(self, on_select, on_delete, on_add):
        self.handler_select, self.handler_delete, self.handler_add = on_select, on_delete, on_add

    def get_kwargs(self):
        return {self.name: self.value}

    def configure(self, **kwargs):
        self.value = kwargs[self.name]
        config = CalculateScaleStudyConfig(**{key: value for key, value in kwargs.items() if key != "result_id"})
        scales = scale_configs(config)
        active = self.value["active"] if self.value else 0
        data = DATA_MANAGER.get_data_from_data_label(
            data_label=config.data_source or "Auto", current_result_id=kwargs["result_id"]
        )
        usable = {c.column_name for c in data.get_all_columns_as_column_types() if c.column_type in _ITEM_TYPES}

        while self.rows_layout.count():
            widget = self.rows_layout.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        self._broken = []
        for index, scale in enumerate(scales):
            broken = [column for column in scale_items(scale) if column not in usable]
            if index != active:  # the column selector reports those of the scale it shows
                self._broken += broken
            if len(scales) > 1:
                self.rows_layout.addWidget(self._build_row(index, scale, index == active, broken))
        self.rows.setVisible(len(scales) > 1)
        self.add_button.setVisible(bool(scale_items(scales[active])))  # not while the current one is blank

    def _build_row(self, index, scale, is_active, broken):
        row = QWidgetClickable(self.rows)
        row.setFixedHeight(28)
        row.setCursor(Qt.CursorShape.PointingHandCursor)
        set_stylesheet(
            row,
            css(
                background=Style.Color.Selection if is_active else Style.Color.BackgroundEdit,
                border=f"1px solid {Style.Color.Highlight if is_active else Style.Color.BorderElevated}",
                border_radius="5px",
            ),
        )
        row.clicked.connect(lambda: self.handler_select(index))
        layout = QHBoxLayout(row)
        layout.setContentsMargins(8, 0, 6, 0)
        layout.setSpacing(6)
        text = scale_label(scale, index)
        count = len(scale_items(scale))
        name = QLabel(text, row)
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        name.setToolTip(f"No longer available: {', '.join(broken)}" if broken else text)
        color = Style.Color.Danger if broken else Style.Color.Text if scale.name else Style.Color.SecondaryText
        set_stylesheet(name, css(color=color, background="transparent", border="none"))
        layout.addWidget(name, 1)
        items = QLabel(f"{count} item{'s' if count != 1 else ''}", row)
        set_stylesheet(
            items,
            css(
                color=Style.Color.SecondaryText,
                font_size=Style.FontSize.smallest,
                background="transparent",
                border="none",
            ),
        )
        layout.addWidget(items)
        delete = QLabelClickable(row)
        delete.setPixmap(qta.icon("mdi6.trash-can-outline", color=Style.Color.SecondaryText.value).pixmap(16, 16))
        delete.setToolTip("Delete this scale")
        set_stylesheet(delete, css(background="transparent", border="none"))
        delete.clicked.connect(lambda: self.handler_delete(index))
        layout.addWidget(delete)
        return row

    def broken_columns(self):
        return list(self._broken)

    def set_alert(self):
        pass

    def clear_alert(self):
        pass
