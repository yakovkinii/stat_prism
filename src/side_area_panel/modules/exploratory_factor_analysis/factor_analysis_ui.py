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


from PySide6.QtWidgets import QLabel, QPushButton

from src.common.constant import ColumnType
from src.pyside_ext.elements.column_selector import Field
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfigHolder
from src.side_area_panel.iispwac.iispwac_checkbox import IISPWACCheckBox
from src.side_area_panel.iispwac.iispwac_column_selector import IISPWACColumnSelector
from src.side_area_panel.iispwac.iispwac_combobox import IISPWACComboBox
from src.side_area_panel.iispwac.iispwac_data_source import IISPWACDataSource
from src.side_area_panel.iispwac.iispwac_spacer import IISPWACSpacer
from src.side_area_panel.iispwac.iispwac_spin import IISPWACSpin
from src.side_area_panel.iispwac.iispwac_text_edit import IISPWACLongTextEdit
from src.side_area_panel.modules.base.base import BaseModulePanel
from src.side_area_panel.modules.common.prose import PROSE_LABEL, PROSE_LEVELS
from src.side_area_panel.modules.common.result.registry import RESULTS, get_unique_result_id
from src.side_area_panel.modules.confirmatory_factor_analysis.cfa_semopy import OBJECTIVE_ML, OBJECTIVE_ULS
from src.side_area_panel.modules.exploratory_factor_analysis.exploratory_factor_analysis_result import (
    CORRELATION_METHODS,
    ExtractionMethod,
    RotationType,
)
from src.side_area_panel.modules.registry import ModuleRegistry


class Elements(ItemInSidePanelWithAutoConfigHolder):
    data_source = IISPWACDataSource()
    column_selector = IISPWACColumnSelector(
        fields=[
            Field(
                name="Variables:",
                column_type=ColumnType.ORDINAL,
                reasonable_number_of_columns=8,
            ),
        ],
    )
    correlation_method = IISPWACComboBox(label_text="Correlation:", items=CORRELATION_METHODS)
    method = IISPWACComboBox(label_text="Method:", items=ExtractionMethod.get_values())
    rotation = IISPWACComboBox(label_text="Rotation:", items=RotationType.get_values())
    # How the number of factors is chosen: one of the two data-driven suggestions, or a manual
    # count. The manual spin is shown only in Manual mode.
    factor_count_mode = IISPWACComboBox(
        label_text="Factors from:", items=["Manual", "Kaiser-Guttman", "Parallel analysis"]
    )
    n_factors = IISPWACSpin(
        label_text="Number of factors:",
        min_value=1,
        max_value=100,
        default_value=2,
        visible_when=lambda kw: kw.get("factor_count_mode") in (None, "Manual"),
    )
    factor_names = IISPWACLongTextEdit(label_text="Factor names (comma-separated, optional):")
    kaiser_normalization = IISPWACCheckBox(
        label_text="Kaiser normalization",
        default_state=True,
        visible_when=lambda kw: kw.get("rotation") in (RotationType.VARIMAX.value, RotationType.PROMAX.value),
    )
    verbal_indicators = IISPWACCheckBox(label_text="Verbal indicators in tables", default_state=False)
    show_item_msa = IISPWACCheckBox(label_text="Show per-item MSA", default_state=False)
    show_eigenvalues = IISPWACCheckBox(label_text="Show eigenvalues table", default_state=False)
    sort_by_factor_loadings = IISPWACCheckBox(label_text="Sort by factor loadings", default_state=False)
    number_columns = IISPWACCheckBox(label_text="Number variables in tables", default_state=False)
    interpretation = IISPWACComboBox(label_text=PROSE_LABEL, items=PROSE_LEVELS)
    plots = IISPWACCheckBox(label_text="Plots", default_state=False)
    spacer = IISPWACSpacer()


class FactorAnalysis(BaseModulePanel):
    def setup_ui(self):
        self.init_elements(Elements)
        self.set_label("Exploratory Factor Analysis")
        # At the end: spin off a CFA pre-configured from this EFA's solution (same items and factor
        # count; items assigned to the factor they load highest on; factor correlation if oblique).
        self.make_cfa_button = QPushButton("Create a CFA from this solution", self.widget_for_elements)
        self.make_cfa_button.clicked.connect(self._create_cfa)
        self.widget_for_elements_layout.addWidget(self.make_cfa_button)
        # Why the button is off, when the solution cannot be turned into a CFA.
        self.cfa_hint = QLabel(self.widget_for_elements)
        self.cfa_hint.setWordWrap(True)
        set_stylesheet(self.cfa_hint, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText))
        self.widget_for_elements_layout.addWidget(self.cfa_hint)

    def configure(self, result_id: int):
        super().configure(result_id)
        structure = self._cfa_structure()
        short = [str(i + 1) for i, items in enumerate(structure) if len(items) < 2]
        self.make_cfa_button.setEnabled(bool(structure) and not short)
        self.cfa_hint.setVisible(bool(short))
        if short:
            which = f"Factor {short[0]} has" if len(short) == 1 else f"Factors {', '.join(short)} have"
            self.cfa_hint.setText(
                f"{which} fewer than two items that load on it most strongly, and a CFA needs at least two "
                "per factor. Try another rotation or fewer factors."
            )

    def _cfa_structure(self):
        """The items of each factor (every item goes to the factor it loads on most strongly); empty
        while there is no solution."""
        result = RESULTS[self.result_id]
        loadings = getattr(result, "efa_loadings", None)
        if not loadings:
            return []
        structure = [[] for _ in loadings[0]]
        for row, name in zip(loadings, result.efa_columns):
            best = max(range(len(row)), key=lambda j: abs(row[j]))
            structure[best].append(name)
        return structure

    def _create_cfa(self):
        result = RESULTS[self.result_id]
        efa_config = result.config
        structure = self._cfa_structure()

        module = ModuleRegistry.CFA.value
        config = module.config_class()
        config.data_source = getattr(efa_config, "data_source", None) or "Auto"
        config.n_factors = len(structure)
        config.column_selector = structure
        config.factor_names = getattr(efa_config, "factor_names", None)
        config.allow_factor_correlation = bool(getattr(result, "efa_is_oblique", False))
        config.second_order = False
        config.plots = bool(getattr(efa_config, "plots", False))
        # Polychoric EFA -> the polychoric (ULS) estimator in the CFA; Pearson EFA -> ML.
        config.estimator = (
            OBJECTIVE_ULS if getattr(efa_config, "correlation_method", None) == "Polychoric" else OBJECTIVE_ML
        )

        result_id = get_unique_result_id()
        RESULTS[result_id] = module.result_class(
            unique_id=result_id,
            settings_panel_index=module.settings_stacked_widget_index,
            config=config,
        )
        self.root_class.main_area_panel.add_data_analysis(result_id, collapse_tables=True)
        module.ui_instance.configure(result_id)
        module.ui_instance.recalculate()
        # Properly select the new CFA: show its settings panel (not the EFA one) and focus its card.
        self.root_class.main_area_panel.activate_result(result_id, None)
