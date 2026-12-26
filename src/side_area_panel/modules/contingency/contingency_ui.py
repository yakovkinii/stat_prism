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
from src.side_area_panel.iispwac.iispwac_checkbox import IISPWACCheckBox
from src.side_area_panel.iispwac.iispwac_column_selector import IISPWACColumnSelector
from src.side_area_panel.iispwac.iispwac_combobox import IISPWACComboBox
from src.side_area_panel.iispwac.iispwac_data_source import IISPWACDataSource
from src.side_area_panel.iispwac.iispwac_spacer import IISPWACSpacer
from src.side_area_panel.modules.base.base import BaseModulePanel
from src.side_area_panel.modules.common.prose import PROSE_LABEL, PROSE_LEVELS
from src.side_area_panel.modules.contingency.constant import PCT_MODES


class Elements(ItemInSidePanelWithAutoConfigHolder):
    data_source = IISPWACDataSource()
    column_selector = IISPWACColumnSelector(
        fields=[
            Field(
                name="Variable 1:",
                column_type=ColumnType.NOMINAL,
                reasonable_number_of_columns=1,
                allow_only_single_column=True,
                minimum_columns=1,
            ),
            Field(
                name="Variable 2:",
                column_type=ColumnType.NOMINAL,
                reasonable_number_of_columns=1,
                allow_only_single_column=True,
                minimum_columns=1,
            ),
        ],
    )
    spacer = IISPWACSpacer()
    continuity_correction = IISPWACCheckBox(
        label_text="Continuity correction",
        default_state=True,
    )
    effect_size = IISPWACCheckBox(
        label_text="Effect size",
        default_state=True,
    )
    percentages = IISPWACComboBox(
        label_text="Percentages:",
        items=PCT_MODES,
    )
    post_hoc = IISPWACCheckBox(
        label_text="Post-hoc residuals",
        default_state=False,
    )
    bonferroni_residuals = IISPWACCheckBox(
        label_text="Bonferroni-adjust residual flags",
        default_state=False,
        visible_when=lambda kwargs: bool(kwargs.get("post_hoc")),
    )
    verbal_indicators = IISPWACCheckBox(
        label_text="Verbal indicators in tables",
        default_state=False,
    )
    interpretation = IISPWACComboBox(label_text=PROSE_LABEL, items=PROSE_LEVELS)
    mcnemar = IISPWACCheckBox(
        label_text="Paired data (symmetry test)",
        default_state=False,
    )
    plots = IISPWACCheckBox(
        label_text="Plots",
        default_state=False,
    )


class Contingency(BaseModulePanel):
    def setup_ui(self):
        self.init_elements(Elements)
        self.set_label("Contingency Table")
