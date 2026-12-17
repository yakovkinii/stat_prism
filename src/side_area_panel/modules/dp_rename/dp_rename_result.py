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

from src.common.rename_rules import is_identity, normalize_spec
from src.data.data import Data
from src.side_area_panel.modules.common.result.registry import BaseResult

_METHODOLOGY = (
    "<b>Rename column(s)</b><br>"
    "Renames the selected columns in bulk with one shared rule, applied in order: strip a "
    "<b>prefix</b> and/or <b>suffix</b> that match a regular expression (the prefix is matched at "
    "the start of the name, the suffix at the end), then add a <b>prefix</b> and a <b>suffix</b> "
    "(in either, <b>#</b> inserts the column's number and <b>##</b> a zero-padded number, counting "
    "across the selected columns). A single <b>color tag</b> can be applied to "
    "every selected column. If the rule would leave any name blank, duplicated, or clashing with "
    "another column, the whole step makes no change (the source data passes through unchanged) and "
    "the clash is reported."
)


@attrs.define
class RenameStudyConfig:
    data_source = attrs.field(default=None)
    column_selector = attrs.field(default=None)
    rename_spec = attrs.field(default=None)
    color = attrs.field(default=None)


class RenameResult(BaseResult):
    def __init__(self, unique_id, settings_panel_index, config: RenameStudyConfig):
        super().__init__(unique_id)
        self.unique_id: int = unique_id
        self.title = "Rename Column(s)"
        self.title_context = ""
        self.settings_panel_index = settings_panel_index
        self.config_class = RenameStudyConfig
        self.config: RenameStudyConfig = config
        self.needs_update: bool = False
        self.description = ""
        self.methodology = _METHODOLOGY
        self.update_description()

        self.data = Data([])

    def update_description(self):
        cfg = self.config
        selected = cfg.column_selector[0] if cfg.column_selector else []
        spec = normalize_spec(cfg.rename_spec)
        parts = [f"Columns: {len(selected)}"]

        rule = []
        if spec["remove_prefix"]["on"] and spec["remove_prefix"]["pattern"]:
            rule.append("strip prefix")
        if spec["remove_suffix"]["on"] and spec["remove_suffix"]["pattern"]:
            rule.append("strip suffix")
        if spec["add_prefix"]:
            rule.append(f"+prefix '{spec['add_prefix']}'")
        if spec["add_suffix"]:
            rule.append(f"+suffix '{spec['add_suffix']}'")
        if not rule and is_identity(spec):
            rule.append("(no rename)")
        parts.append("Rule: " + ", ".join(rule))

        color = cfg.color
        if isinstance(color, str) and color:
            parts.append(f"Color: {color}")
        self.description = "<br>".join(parts)
