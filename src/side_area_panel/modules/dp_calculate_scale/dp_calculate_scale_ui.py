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
from src.side_area_panel.iispwac.iispwac_color_picker import IISPWACColorPicker
from src.side_area_panel.iispwac.iispwac_column_selector import IISPWACColumnSelector
from src.side_area_panel.iispwac.iispwac_combobox import IISPWACComboBox
from src.side_area_panel.iispwac.iispwac_data_source import IISPWACDataSource
from src.side_area_panel.iispwac.iispwac_reference import IISPWACReference
from src.side_area_panel.iispwac.iispwac_scale_list import IISPWACScaleList
from src.side_area_panel.iispwac.iispwac_spin import IISPWACSpin
from src.side_area_panel.iispwac.iispwac_text_edit import IISPWACLongTextEdit
from src.side_area_panel.modules.base.base import BaseModulePanel
from src.side_area_panel.modules.common.result.registry import RESULTS
from src.side_area_panel.modules.common.utility import NORMALIZATION_METHODS
from src.side_area_panel.modules.dp_calculate_scale.dp_calculate_scale_result import (
    SCALE_FIELDS,
    combine_scales,
    scale_configs,
)

# Dropdown labels for how to handle respondents with missing items.
MISSING_SKIP = "Skip respondent"
MISSING_THRESHOLD = "Allow up to max %"

# What a newly added scale takes over from the one before it.
_CARRIED_FIELDS = (
    "method",
    "scale",
    "questions_action",
    "missing_values",
    "missing_threshold",
    "save_inverted",
    "keep_original",
    "inverted_suffix",
)


def _can_save_inverted(kwargs):
    """There are questions to invert, and the used questions are not deleted anyway."""
    selected = kwargs.get("column_selector") or []
    return len(selected) > 1 and bool(selected[1]) and kwargs.get("questions_action") != "Delete"


def _saves_inverted(kwargs):
    return _can_save_inverted(kwargs) and bool(kwargs["save_inverted"])


class Elements(ItemInSidePanelWithAutoConfigHolder):
    data_source = IISPWACDataSource()
    scales = IISPWACScaleList()

    column_selector = IISPWACColumnSelector(
        fields=[
            Field(
                name="Questions:",
                column_type=ColumnType.ORDINAL,
                reasonable_number_of_columns=8,
                allow_only_single_column=False,
                minimum_columns=1,
            ),
            # Reverse-keyed items: flipped first (same reference as Invert Scale), then
            # aggregated together with the normal questions above.
            Field(
                name="Invert first:",
                column_type=ColumnType.ORDINAL,
                reasonable_number_of_columns=8,
                allow_only_single_column=False,
            ),
        ],
    )

    # Reference used to flip the reverse-scored items: auto = (max + min) over their pooled
    # values; tick "Manual" (or edit the value) to override. Only relevant when the
    # "Reverse-score first" field has columns.
    flip_reference = IISPWACReference(label_text="Manual reference", field_index=1)
    # Whether the inverted questions go into the data as well, and how.
    save_inverted = IISPWACCheckBox(label_text="Save inverted", default_state=True, visible_when=_can_save_inverted)
    keep_original = IISPWACCheckBox(label_text="Keep original", default_state=True, visible_when=_saves_inverted)
    inverted_suffix = IISPWACLongTextEdit(label_text="Suffix of inverted questions:", visible_when=_saves_inverted)
    name = IISPWACLongTextEdit(
        label_text="Scale name:",
    )
    # One color tag shared by the new scale column and the item columns it was built from.
    color = IISPWACColorPicker(label_text="Color:", default_from_columns=True)
    method = IISPWACComboBox(
        label_text="Method:",
        items=["Sum", "Mean"],
    )
    scale = IISPWACComboBox(
        label_text="Normalization:",
        items=NORMALIZATION_METHODS,
    )
    questions_action = IISPWACComboBox(
        label_text="Source questions:",
        items=["Keep", "Auto-rename", "Delete"],
    )
    # How to treat respondents with missing items:
    #  * "Skip respondent" (default): any missing item -> no scale value for that row.
    #  * "Allow up to max %": aggregate over the present items, as long as the share of missing
    #    items does not exceed the threshold below (0% = complete cases only, 100% = always
    #    aggregate over whatever is present).
    missing_values = IISPWACComboBox(
        label_text="Missing values:",
        items=[MISSING_SKIP, MISSING_THRESHOLD],
    )
    missing_threshold = IISPWACSpin(
        label_text="Max missing %:",
        min_value=0,
        max_value=100,
        default_value=0,
    )


class CalculateScale(BaseModulePanel):
    def setup_ui(self):
        self.elements_ = Elements().complete_init_of_items(
            parent_widget=self.widget_for_elements,
            parent_layout=self.widget_for_elements_layout,
            handler_on_recalculate=self.recalculate,
            stretch=True,
        )
        self.set_label("Calculate Scale")
        # "Max missing %" only applies to the threshold mode; hide it for "Skip respondent".
        self.elements_.missing_values.set_handler_current_index_changed(self._sync_missing_enabled)
        self._sync_missing_enabled()
        self.elements_.scales.set_handlers(self._select_scale, self._delete_scale, self._add_scale)

    def _scale_settings(self):
        """(settings of every scale, index of the one in the panel), including what is typed right now."""
        if RESULTS[self.result_id].config_class(**self.elements_.get_kwargs()) != RESULTS[self.result_id].config:
            self.recalculate()  # a field still being edited: its value must not be lost, nor left uncomputed
        config = RESULTS[self.result_id].config
        items = [{field: getattr(scale, field) for field in SCALE_FIELDS} for scale in scale_configs(config)]
        return items, config.scales["active"] if config.scales else 0

    def _show_scales(self, items, active):
        result = RESULTS[self.result_id]
        first_wins = bool((result.config.scales or {}).get("first_inversion_wins"))
        result.config = combine_scales(items, active, result.config.data_source, first_wins)
        self.elements_.clear_alerts()
        self.configure(self.result_id)

    def _select_scale(self, index):
        items, active = self._scale_settings()
        if index != active:
            self._show_scales(items, index)

    def _add_scale(self):
        items, active = self._scale_settings()
        items.append({field: items[active][field] for field in _CARRIED_FIELDS})
        self._show_scales(items, len(items) - 1)
        self.root_class.mark_dirty()

    def _delete_scale(self, index):
        items, active = self._scale_settings()
        del items[index]
        self._show_scales(items, active - 1 if active > index or active == len(items) else active)
        self.recalculate()

    def _broken_columns_from_config(self, result):
        config = result.config
        broken = []
        for scale in scale_configs(config):
            result.config = scale
            broken += super()._broken_columns_from_config(result)
        result.config = config
        return broken

    def _sync_missing_enabled(self):
        visible = self.elements_.missing_values.combo_box.currentText() != MISSING_SKIP
        self.elements_.missing_threshold.widget.setVisible(visible)
