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


from PySide6.QtWidgets import QPushButton

from src.common.constant import ColumnType
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.elements.column_selector import Field
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfigHolder
from src.side_area_panel.iispwac.iispwac_checkbox import IISPWACCheckBox
from src.side_area_panel.iispwac.iispwac_column_selector import IISPWACColumnSelector
from src.side_area_panel.iispwac.iispwac_combobox import IISPWACComboBox
from src.side_area_panel.iispwac.iispwac_cross_loading_list import IISPWACCrossLoadingList
from src.side_area_panel.iispwac.iispwac_data_source import IISPWACDataSource
from src.side_area_panel.iispwac.iispwac_residual_correlation_list import IISPWACResidualCorrelationList
from src.side_area_panel.iispwac.iispwac_spacer import IISPWACSpacer
from src.side_area_panel.iispwac.iispwac_spin import IISPWACSpin
from src.side_area_panel.iispwac.iispwac_text_edit import IISPWACLongTextEdit
from src.side_area_panel.modules.base.base import BaseModulePanel
from src.side_area_panel.modules.common.prose import PROSE_LABEL, PROSE_LEVELS
from src.side_area_panel.modules.common.result.registry import RESULTS, get_unique_result_id
from src.side_area_panel.modules.confirmatory_factor_analysis.cfa_semopy import OBJECTIVES
from src.side_area_panel.modules.dp_calculate_scale.dp_calculate_scale_result import combine_scales
from src.side_area_panel.modules.registry import ModuleRegistry


def _make_factor_fields(n_factors: int):
    return [
        Field(
            name=f"Factor {i + 1} variables:",
            column_type=ColumnType.ORDINAL,
            reasonable_number_of_columns=3,
        )
        for i in range(n_factors)
    ]


class Elements(ItemInSidePanelWithAutoConfigHolder):
    data_source = IISPWACDataSource()
    n_factors = IISPWACSpin(label_text="Number of factors:", min_value=1, max_value=20, default_value=2)
    column_selector = IISPWACColumnSelector(fields=_make_factor_fields(2))
    factor_names = IISPWACLongTextEdit(label_text="Factor names (comma-separated, optional):")
    estimator = IISPWACComboBox(label_text="Estimator:", items=OBJECTIVES)
    allow_factor_correlation = IISPWACCheckBox(
        label_text="Allow factor correlation (oblique)",
        default_state=True,
    )
    second_order = IISPWACCheckBox(
        label_text="Second-order factor (≥3 factors)",
        default_state=False,
    )
    verbal_indicators = IISPWACCheckBox(
        label_text="Verbal indicators in tables",
        default_state=False,
    )
    modification_hints = IISPWACCheckBox(label_text="Modification hints (cross-loadings)", default_state=False)
    correlated_residuals = IISPWACCheckBox(label_text="Modification hints (correlated residuals)", default_state=False)
    cross_loadings = IISPWACCrossLoadingList()
    residual_correlations = IISPWACResidualCorrelationList()
    interpretation = IISPWACComboBox(label_text=PROSE_LABEL, items=PROSE_LEVELS)
    number_columns = IISPWACCheckBox(label_text="Number variables in tables", default_state=False)
    plots = IISPWACCheckBox(label_text="Plots", default_state=False)
    spacer = IISPWACSpacer()


class ConfirmatoryFactorAnalysis(BaseModulePanel):
    def setup_ui(self):
        self.init_elements(Elements)
        self.set_label("Confirmatory Factor Analysis")
        self.elements_.n_factors.set_handler_value_changed(self._sync_factor_fields)
        # At the very end: spin off a Calculate Scale step with one scale per factor, that factor's items
        # pre-selected. Pressing it always adds a fresh step (existing ones are not tracked).
        self.make_scales_button = QPushButton("Create a scale from each factor", self.widget_for_elements)
        self.make_scales_button.clicked.connect(self._create_scales)
        self.widget_for_elements_layout.addWidget(self.make_scales_button)

    def _create_scales(self):
        # Read the live factor assignments (one list of items per factor).
        kwargs = self.elements_.get_kwargs()
        structure = kwargs.get("column_selector") or []
        data = DATA_MANAGER.get_data_from_data_label(
            data_label=kwargs.get("data_source") or "Auto",
            current_result_id=self.result_id,
        )
        module = ModuleRegistry.CALCULATE_SCALE.value
        items = []
        names = [name.strip() for name in (kwargs.get("factor_names") or "").split(",")]
        reversed_items = RESULTS[self.result_id].reversed_items
        for i, factor_vars in enumerate(structure):
            questions = [
                column
                for column in (factor_vars or [])
                if column in data.column_names()
                and data[column].column_type in (ColumnType.NUMERIC, ColumnType.ORDINAL)
            ]
            if questions:
                # Field 0 = Questions, field 1 = Invert first (the items that load negatively).
                inverted = [column for column in questions if i < len(reversed_items) and column in reversed_items[i]]
                item = {"column_selector": [[c for c in questions if c not in inverted], inverted]}
                if i < len(names) and names[i]:
                    item["name"] = names[i]
                items.append(item)
        if not items:
            return
        result_id = get_unique_result_id()
        RESULTS[result_id] = module.result_class(
            unique_id=result_id,
            settings_panel_index=module.settings_stacked_widget_index,
            config=combine_scales(items, 0, "Auto"),
        )
        RESULTS[result_id].data = DATA_MANAGER.get_data_from_data_label(data_label="Auto", current_result_id=result_id)
        DATA_MANAGER.add_data_to_chain(result_id=result_id)
        self.root_class.main_area_panel.add_data_processing(result_id=result_id, expanded=True)
        module.ui_instance.configure(result_id=result_id)
        module.ui_instance.recalculate()
        self.root_class.main_area_panel.activate_result(result_id, None)

    def _sync_factor_fields(self):
        n = self.elements_.n_factors.spin_box.value()
        if len(self.elements_.column_selector.fields) != n:
            self.elements_.column_selector.change_fields(_make_factor_fields(n))

    def configure(self, result_id: int):
        n = RESULTS[result_id].config.n_factors or self.elements_.n_factors.default_value
        if len(self.elements_.column_selector.fields) != n:
            self.elements_.column_selector.change_fields(_make_factor_fields(n))
        super().configure(result_id)
