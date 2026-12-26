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


from typing import List

from PySide6.QtWidgets import QLabel

from src.common.decorators import log_method_noarg
from src.pyside_ext.controls import CONTROL_HEIGHT, style_combo
from src.pyside_ext.elements.utility.layout_helpers import add_widget
from src.pyside_ext.elements.utility.primitive_elements import NoScrollComboBox
from src.pyside_ext.layout import HBoxLayout
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig


class IISPWACComboBox(ItemInSidePanelWithAutoConfig):
    def __init__(self, label_text: str, items: List[str], visible_when=None):
        super().__init__()
        self.label_text = label_text
        self.items = items
        # Optional predicate(kwargs) -> bool. When supplied, the combo box (with its label)
        # is shown only while it returns True and hidden (not grayed) otherwise.
        self.visible_when = visible_when
        self.handler_current_index_changed = None

    def post_init(self, name, parent_widget):
        self.name = name

        self.widget, self.layout = add_widget(
            parent=parent_widget,
            inner_layout_class=HBoxLayout,
        )
        self.layout.setContentsMargins(2, 2, 2, 2),
        self.layout.setSpacing(5),

        self.label, _ = add_widget(
            widget=QLabel(self.label_text, self.widget),
            outer_layout=self.layout,
        )

        self.combo_box, _ = add_widget(
            widget=NoScrollComboBox(self.widget),
            outer_layout=self.layout,
        )
        self.combo_box.setFixedHeight(CONTROL_HEIGHT)

        self.combo_box.addItems(self.items)

        self.combo_box.currentIndexChanged.connect(self.on_index_changed)
        self.clear_alert()

    def get_kwargs(self):
        return {self.name: self.combo_box.currentText()}

    def configure(self, **kwargs):
        selected_text = kwargs[self.name]
        if selected_text is None:
            selected_text = self.items[0]

        index = self.combo_box.findText(selected_text)
        self.combo_box.setCurrentIndex(index)

        if self.visible_when is not None:
            self.widget.setVisible(bool(self.visible_when(kwargs)))

    @log_method_noarg
    def set_alert(self):
        style_combo(self.combo_box, alert=True)

    @log_method_noarg
    def clear_alert(self):
        style_combo(self.combo_box)

    @log_method_noarg
    def on_index_changed(self):
        if self.handler_current_index_changed:
            self.handler_current_index_changed()
        self.on_recalculate()

    def set_handler_current_index_changed(self, handler):
        self.handler_current_index_changed = handler
