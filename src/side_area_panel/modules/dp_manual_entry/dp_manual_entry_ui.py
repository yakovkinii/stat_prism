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
from src.side_area_panel.iispwac.iispwac_data_source import IISPWACDataSource
from src.side_area_panel.iispwac.iispwac_manual_rows import IISPWACManualRows
from src.side_area_panel.iispwac.iispwac_schema_editor import IISPWACSchemaEditor
from src.side_area_panel.iispwac.iispwac_spacer import IISPWACSpacer
from src.side_area_panel.modules.base.base import BaseModulePanel


class Elements(ItemInSidePanelWithAutoConfigHolder):
    data_source = IISPWACDataSource()
    # The add-respondent button + the list of respondents added so far.
    rows = IISPWACManualRows()
    spacer_schema = IISPWACSpacer()
    # The schema: per-column control over how the add-respondent step collects each value. It drives
    # the entry UI only (via the sibling `rows` element, which reads these specs); it never changes
    # stored values or dtype.
    schema = IISPWACSchemaEditor()


class ManualEntry(BaseModulePanel):
    # Recalculate once on creation so the schema editor's auto-seeded specs land in the config and the
    # add-respondent controls match them from the first render.
    recalculate_on_create = True

    def setup_ui(self):
        self.init_elements(Elements)
        self.set_label("Add Rows (manual)")
