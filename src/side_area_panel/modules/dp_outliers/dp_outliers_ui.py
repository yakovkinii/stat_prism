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
from src.side_area_panel.iispwac.iispwac_remove_list import IISPWACRemoveList
from src.side_area_panel.iispwac.iispwac_stored_value import IISPWACStoredValue
from src.side_area_panel.modules.base.base import BaseModulePanel
from src.side_area_panel.modules.common.outlier_logic import (
    detect_grouped_outliers,
    detect_nd_outliers,
    detect_univariate_outliers,
)
from src.side_area_panel.modules.common.result.registry import RESULTS
from src.side_area_panel.modules.dp_outliers.dp_outliers_result import (
    SCOPE_MULTIVARIATE,
    SCOPE_PER_COLUMN,
    SCOPE_WITHIN_GROUPS,
    SCOPES,
)

_COLUMNS_FIELD_PER_COLUMN = Field(
    name="Columns:",
    column_type=ColumnType.ORDINAL,
    reasonable_number_of_columns=8,
    allow_only_single_column=False,
    minimum_columns=1,
)
_COLUMNS_FIELD_MULTIVARIATE = Field(
    name="Columns:",
    column_type=ColumnType.ORDINAL,
    reasonable_number_of_columns=8,
    allow_only_single_column=False,
    minimum_columns=2,
)
_GROUPING_FIELD = Field(
    name="Grouping Column:",
    column_type=ColumnType.NOMINAL,
    reasonable_number_of_columns=1,
    allow_only_single_column=True,
    minimum_columns=1,
)


def _fields_for_scope(scope):
    """The column-selector fields each scope needs: a single column list, with a grouping column
    added for Within groups, and a two-column minimum for Multivariate."""
    if scope == SCOPE_WITHIN_GROUPS:
        return [_COLUMNS_FIELD_PER_COLUMN, _GROUPING_FIELD]
    if scope == SCOPE_MULTIVARIATE:
        return [_COLUMNS_FIELD_MULTIVARIATE]
    return [_COLUMNS_FIELD_PER_COLUMN]


def _detect(data, params):
    """Candidate outlier positions for the remove-list checkboxes, dispatched on scope."""
    scope = params.get("scope") or SCOPE_PER_COLUMN
    selector = params.get("column_selector") or []
    columns = (selector[0] if len(selector) > 0 else []) or []
    method = params.get("method") or "IQR"
    if scope == SCOPE_WITHIN_GROUPS:
        grouping = (selector[1] if len(selector) > 1 else []) or []
        grouping_column = grouping[0] if grouping else None
        return detect_grouped_outliers(data, columns, grouping_column, method)
    if scope == SCOPE_MULTIVARIATE:
        if len(columns) < 2:
            return []
        return detect_nd_outliers(data, columns)
    return detect_univariate_outliers(data, columns, method)


class Elements(ItemInSidePanelWithAutoConfigHolder):
    data_source = IISPWACDataSource()

    scope = IISPWACComboBox(label_text="Scope:", items=SCOPES)

    column_selector = IISPWACColumnSelector(fields=_fields_for_scope(SCOPE_PER_COLUMN))

    # IQR / Z-score applies to the per-column and within-group scopes; the multivariate scope uses
    # the Mahalanobis criterion, so the method control is hidden there.
    method = IISPWACComboBox(
        label_text="Method:",
        items=["IQR", "Z-score"],
        visible_when=lambda kwargs: (kwargs.get("scope") or SCOPE_PER_COLUMN) != SCOPE_MULTIVARIATE,
    )
    # Outliers are only suggestions: none is removed until ticked. (Projects older than 1.4.0 removed
    # all of them unless unticked, and keep doing so.)
    remove_by_default = IISPWACStoredValue(default=False)
    remove_list = IISPWACRemoveList(detector=_detect)
    enabled = IISPWACCheckBox(label_text="Enable", default_state=True)


class Outliers(BaseModulePanel):
    def setup_ui(self):
        self.init_elements(Elements)
        self.set_label("Outliers")
        # The enable/disable control is the toggle on the result card.
        self.elements_.enabled.widget.setVisible(False)
        # Switching scope rebuilds the column-selector fields (adds/removes the grouping column,
        # changes the minimum-column count).
        self.elements_.scope.set_handler_current_index_changed(self._sync_scope_fields)

    def _sync_scope_fields(self):
        scope = self.elements_.scope.combo_box.currentText()
        self._apply_scope_fields(scope)

    def _apply_scope_fields(self, scope):
        wanted = _fields_for_scope(scope)
        current = self.elements_.column_selector.fields
        if [f.name for f in current] != [f.name for f in wanted] or [f.minimum_columns for f in current] != [
            f.minimum_columns for f in wanted
        ]:
            self.elements_.column_selector.change_fields(wanted)

    def configure(self, result_id: int):
        scope = RESULTS[result_id].config.scope or SCOPE_PER_COLUMN
        self._apply_scope_fields(scope)
        super().configure(result_id)
