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


from PySide6.QtWidgets import QLabel, QLineEdit

from src.pyside_ext.controls import style_field
from src.pyside_ext.elements.utility.layout_helpers import add_widget
from src.pyside_ext.layout import VBoxLayout
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig


class IISPWACLongTextEdit(ItemInSidePanelWithAutoConfig):
    def __init__(self, label_text: str, visible_when=None, label_for=None):
        super().__init__()
        # Optional function(kwargs) -> str for a label that depends on the other settings.
        self.label_for = label_for
        self.label_text = label_text
        # Optional predicate(kwargs) -> bool. When supplied, the edit (with its label) is
        # shown only while it returns True and hidden (not grayed) otherwise.
        self.visible_when = visible_when
        self.handler_editing_finished = None

    def post_init(self, name, parent_widget):
        self.name = name
        self.widget, self.layout = add_widget(
            parent=parent_widget,
            inner_layout_class=VBoxLayout,
        )
        self.layout.setContentsMargins(2, 2, 2, 2),
        self.layout.setSpacing(5),
        self.label, _ = add_widget(
            widget=QLabel(self.label_text, self.widget),
            outer_layout=self.layout,
        )

        self.edit, _ = add_widget(
            widget=QLineEdit(self.widget),
            outer_layout=self.layout,
        )
        self.clear_alert()
        self.edit.editingFinished.connect(self.on_editing_finished)

    def get_kwargs(self):
        return {self.name: self.edit.text()}

    def configure(self, **kwargs):
        text = kwargs[self.name]
        self.edit.setText(text if text is not None else "")
        self.edit.setCursorPosition(0)  # a long text shows its beginning
        if self.visible_when is not None:
            self.widget.setVisible(bool(self.visible_when(kwargs)))
        if self.label_for is not None:
            self.label.setText(self.label_for(kwargs))

    def set_alert(self):
        style_field(self.edit, alert=True)

    def clear_alert(self):
        style_field(self.edit)

    def on_editing_finished(self):
        if self.handler_editing_finished is not None:
            self.handler_editing_finished(self)
        self.on_recalculate()

    def set_handler_editing_finished(self, handler):
        self.handler_editing_finished = handler
