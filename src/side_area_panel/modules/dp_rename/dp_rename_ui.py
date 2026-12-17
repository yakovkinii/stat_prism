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


from src.common.constant import ColumnType
from src.pyside_ext.elements.column_selector import Field
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfigHolder
from src.side_area_panel.iispwac.iispwac_color_picker import IISPWACColorPicker
from src.side_area_panel.iispwac.iispwac_column_selector import IISPWACColumnSelector
from src.side_area_panel.iispwac.iispwac_data_source import IISPWACDataSource
from src.side_area_panel.iispwac.iispwac_rename_editor import IISPWACRenameEditor
from src.side_area_panel.iispwac.iispwac_rename_preview import IISPWACRenamePreview
from src.side_area_panel.modules.base.base import BaseModulePanel


class Elements(ItemInSidePanelWithAutoConfigHolder):
    data_source = IISPWACDataSource()
    column_selector = IISPWACColumnSelector(
        fields=[
            Field(
                name="Column(s):",
                column_type=ColumnType.NOMINAL,
                reasonable_number_of_columns=12,
                minimum_columns=1,
            ),
        ],
    )
    rename_spec = IISPWACRenameEditor()
    color = IISPWACColorPicker(label_text="Color tag:", default_from_columns=True)
    # Declared last so it renders at the bottom of the panel, below the selector and the settings.
    preview = IISPWACRenamePreview()


class Rename(BaseModulePanel):
    def setup_ui(self):
        self.init_elements(Elements)
        self.set_label("Rename Column(s)")
