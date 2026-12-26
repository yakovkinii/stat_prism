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

# Adds respondents by hand on top of the upstream data's schema. One question is shown at a time:
# a categorical column (or its prescribed allowed set) and an integer column offer their values as
# buttons -- one click records the answer and moves to the next question; a decimal column takes a
# typed value. A pop-out shows every question side-by-side. The ID column is filled automatically.
_METHODOLOGY = (
    "<b>Add rows (manual entry)</b><br>"
    "Appends hand-entered respondents to the data coming in. A built-in <i>schema</i> (the per-column "
    "settings at the bottom of this step) chooses how each column's value is collected: a fixed set "
    "of <b>buttons</b> (one click records the answer and advances), suggested buttons plus an "
    "&ldquo;other&rdquo; field, a plain text field, or a number pad. The schema steers the entry UI "
    "only &mdash; it never changes the values or the type of a column that has data, so existing rows "
    "that predate the schema are kept. A column that is still empty becomes numeric when a number pad "
    "is chosen for it. The ID column is filled with fresh unique identifiers, unentered fields become "
    "blank/NA, and the original rows are never changed."
)


@attrs.define
class ManualEntryStudyConfig:
    data_source = attrs.field(default=None)
    rows = attrs.field(default=None)  # list of {column_name: entered_value} dicts, in entry order
    schema = attrs.field(default=None)  # list of {name, mode, values} per-column entry specs


class ManualEntryResult(BaseResult):
    def __init__(self, unique_id, settings_panel_index, config: ManualEntryStudyConfig):
        super().__init__(unique_id)
        self.unique_id: int = unique_id
        self.title = "Add Rows (manual)"
        self.title_context = ""
        self.settings_panel_index = settings_panel_index
        self.config_class = ManualEntryStudyConfig
        self.config: ManualEntryStudyConfig = config
        self.needs_update: bool = False
        self.description = ""
        self.methodology = _METHODOLOGY
        self.update_description()
        self.data = Data([])

    def update_description(self):
        rows = self.config.rows or []
        self.description = f"Rows added by hand: {len(rows)}"
