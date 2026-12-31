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


from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfigHolder
from src.side_area_panel.iispwac.iispwac_column_editor import IISPWACColumnEditor
from src.side_area_panel.iispwac.iispwac_data_source import IISPWACDataSource
from src.side_area_panel.modules.base.base import BaseModulePanel


class Elements(ItemInSidePanelWithAutoConfigHolder):
    data_source = IISPWACDataSource()
    columns = IISPWACColumnEditor()


class Preprocess(BaseModulePanel):
    def setup_ui(self):
        self.init_elements(Elements)
        self.set_label("Column Properties")
        self.elements_.columns.set_handler_column_picked(self._show_column_in_table)

    def _show_column_in_table(self, column_name):
        """Follow the column being edited in the step's data table."""
        card = self.root_class.main_area_panel.data_processing_objects[self.result_id]
        card.inline_table.scroll_to_column(column_name)
