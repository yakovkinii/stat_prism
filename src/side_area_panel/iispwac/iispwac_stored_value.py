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


from PySide6.QtWidgets import QWidget

from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig


class IISPWACStoredValue(ItemInSidePanelWithAutoConfig):
    """A config value with no control: kept as saved when the study is edited (a panel rebuilds its
    config from its elements, so a field without one would fall back to its default)."""

    def __init__(self, default):
        super().__init__()
        self.default = default
        self.value = default

    def post_init(self, name, parent_widget):
        self.name = name
        self.widget = QWidget(parent_widget)
        self.widget.hide()

    def get_kwargs(self):
        return {self.name: self.value}

    def configure(self, **kwargs):
        value = kwargs.get(self.name)
        self.value = self.default if value is None else value

    def set_alert(self):
        pass

    def clear_alert(self):
        pass
