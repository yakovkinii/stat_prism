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


from PySide6.QtWidgets import QCheckBox

from src.common.decorators import log_method_noarg
from src.pyside_ext.controls import style_frame
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig


class IISPWACCheckBox(ItemInSidePanelWithAutoConfig):
    def __init__(self, label_text: str, default_state: bool, visible_when=None):
        super().__init__()
        self.label_text = label_text
        self.default_state = default_state
        # Optional predicate(kwargs) -> bool. When supplied, the checkbox is shown only
        # while it returns True and hidden (not grayed) otherwise.
        self.visible_when = visible_when
        self.handler_state_changed = None

    def post_init(self, name, parent_widget):
        self.name = name

        self.widget = QCheckBox(parent_widget)
        self.widget.setText(self.label_text)

        set_stylesheet(
            self.widget,
            css(
                font_family=Style.FontFamily.Interface,
                font_size=Style.FontSize.regular,
            ),
            css(
                "#id::indicator",
                width=Style.General.checkbox_size_css,
                height=Style.General.checkbox_size_css,
            ),
            css(
                "#id::indicator:checked",
                image="url(:/mat/resources/checked.png)",
            ),
            css(
                "#id::indicator:unchecked",
                image="url(:/mat/resources/unchecked.png)",
            ),
            css(
                "#id::indicator:checked:disabled",
                image="url(:/mat/resources/checked_disabled.png)",
            ),
            css(
                "#id::indicator:unchecked:disabled",
                image="url(:/mat/resources/unchecked_disabled.png)",
            ),
        )
        self.widget.stateChanged.connect(self.on_state_changed)
        self.clear_alert()

    def get_kwargs(self):
        return {self.name: self.widget.isChecked()}

    def configure(self, **kwargs):
        state = kwargs[self.name]
        if state is None:
            state = self.default_state

        self.widget.setChecked(state)

        if self.visible_when is not None:
            self.widget.setVisible(bool(self.visible_when(kwargs)))

    @log_method_noarg
    def set_alert(self):
        style_frame(self.widget, alert=True)

    @log_method_noarg
    def clear_alert(self):
        set_stylesheet(self.widget, css(border="none"))

    @log_method_noarg
    def on_state_changed(self):
        if self.handler_state_changed:
            self.handler_state_changed()
        self.on_recalculate()

    def set_handler_state_changed(self, handler):
        self.handler_state_changed = handler
