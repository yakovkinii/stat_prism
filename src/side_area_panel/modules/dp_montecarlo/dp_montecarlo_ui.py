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


from src.common.constant import SIGMA
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfigHolder
from src.side_area_panel.iispwac.iispwac_archetype_matrix import IISPWACArchetypeMatrix
from src.side_area_panel.iispwac.iispwac_data_source import IISPWACDataSource
from src.side_area_panel.iispwac.iispwac_float_spin import IISPWACFloatSpin
from src.side_area_panel.iispwac.iispwac_spacer import IISPWACSpacer
from src.side_area_panel.iispwac.iispwac_spin import IISPWACSpin
from src.side_area_panel.modules.base.base import BaseModulePanel


class Elements(ItemInSidePanelWithAutoConfigHolder):
    data_source = IISPWACDataSource()
    n_rows = IISPWACSpin(label_text="Rows to generate:", min_value=0, max_value=1000000, default_value=1000)
    noise = IISPWACFloatSpin(label_text=f"Noise {SIGMA}:", min_value=0.0, max_value=100.0, default_value=1.0, step=0.1)
    seed = IISPWACSpin(label_text="Random seed:", min_value=0, max_value=1000000, default_value=0)
    spacer = IISPWACSpacer()
    # The archetype specification: label column, neutral baseline, and the factor correlation matrix.
    archetypes = IISPWACArchetypeMatrix()


class MonteCarlo(BaseModulePanel):
    recalculate_on_create = True  # so that the card says at once what is still needed

    def setup_ui(self):
        self.init_elements(Elements)
        self.set_label("Monte Carlo")
