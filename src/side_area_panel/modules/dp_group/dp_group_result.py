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


import attrs

from src.data.data import Data
from src.side_area_panel.modules.common.result.registry import BaseResult

# Where a value exactly on a border lands. Default sends it to the higher group, so the
# bins are left-closed [a, b) -- consistent with the usual histogram convention.
SPLIT_SIDES = ["Higher group", "Lower group"]

_METHODOLOGY = (
    "<b>Group values</b><br>"
    "Bins a numeric column into ordered groups using the borders you provide (e.g. borders 3, 6 give "
    "three groups). <b>A border value goes to</b> controls which group a value exactly on a border "
    "belongs to: <i>Higher group</i> (default) &mdash; under 3, 3 to under 6, 6 or more; "
    "<i>Lower group</i> &mdash; 3 or less, over 3 to 6, over 6. Each group can be given a name; "
    "the result is added as a new column, leaving the original untouched."
)


@attrs.define
class GroupValuesStudyConfig:
    data_source = attrs.field(default=None)
    column_selector = attrs.field(default=None)
    thresholds = attrs.field(default=None)
    names = attrs.field(default=None)
    new_name = attrs.field(default=None)
    split_side = attrs.field(default=None)


class GroupValuesResult(BaseResult):
    def __init__(self, unique_id, settings_panel_index, config: GroupValuesStudyConfig):
        super().__init__(unique_id)
        self.unique_id: int = unique_id
        self.title = "Group Values"
        self.title_context = ""
        self.settings_panel_index = settings_panel_index
        self.config_class = GroupValuesStudyConfig
        self.config: GroupValuesStudyConfig = config
        self.needs_update: bool = False
        self.group_labels: list = []
        self.description = ""
        self.methodology = _METHODOLOGY
        self.update_description()

        self.data = Data([])

    def update_description(self):
        cfg = self.config
        selected = cfg.column_selector[0] if cfg.column_selector else []
        column = selected[0] if selected else "(none)"
        parts = [f"Column: {column}"]
        if cfg.thresholds:
            parts.append(f"Borders: {cfg.thresholds} (to the {(cfg.split_side or SPLIT_SIDES[0]).lower()})")
        if self.group_labels:
            parts.append(f"Groups: {'; '.join(self.group_labels)}")
        self.description = "<br>".join(parts)
