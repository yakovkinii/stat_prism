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

_METHODOLOGY = (
    "<b>Column Properties</b><br>"
    "Per-column cleanup before analysis. Select one column or several and edit them together; "
    "the source data is never changed. For each column, in this order:"
    "<ol>"
    "<li><b>Recode</b>: replace values (e.g. &lsquo;Yes&rsquo;/&lsquo;No&rsquo; with 1/0), merge "
    "categories, or turn values into missing.</li>"
    "<li><b>Type</b>: Nominal and Ordinal are stored as text labels, Numeric as numbers. A value that is "
    "not a number becomes missing and is reported.</li>"
    "<li><b>Order</b>: the order of the categories in tables, plots and ordinal analyses. Unless set, it "
    "is numeric when all labels are numbers, else alphabetical.</li>"
    "<li><b>Name</b> and <b>color</b> tag. Click a name to edit it, or select several columns and use "
    "<b>Rename</b>: strip or add text at the start or end, or number them (Q1, Q2, ...).</li>"
    "<li><b>Invert</b> (reverse-score; numeric columns): x becomes (reference &minus; x), in place or "
    "as a new column. The "
    "automatic reference is max + min of the observed values, shared by the columns inverted together. "
    "Set it by hand when an extreme answer never occurs (6 for a 1&ndash;5 scale). An inverted column "
    "gets a <b>star</b> on its type icon in every list and table; use <b>Mark as inverted</b> for "
    "one that was already inverted before the import.</li>"
    "<li><b>Normalize</b> (numeric columns): Z-score, Stanine, Center, Min-max, Log or Rank.</li>"
    "</ol>"
    "Columns can also be <b>deleted</b> from the output."
)


@attrs.define
class PreprocessStudyConfig:
    data_source = attrs.field(default=None)
    columns = attrs.field(default=None)


class PreprocessResult(BaseResult):
    def __init__(self, unique_id, settings_panel_index, config: PreprocessStudyConfig):
        super().__init__(unique_id)
        self.unique_id: int = unique_id
        self.title = "Column Properties"
        self.title_context = ""
        self.settings_panel_index = settings_panel_index
        self.config_class = PreprocessStudyConfig
        self.config: PreprocessStudyConfig = config
        self.needs_update: bool = False
        self.description = ""
        self.methodology = _METHODOLOGY
        self.update_description()

        self.data = Data([])

    def update_description(self):
        # Only edited columns are stored (untouched ones are dropped), so this counts the changes. The
        # words are the ones on the editor's controls.
        specs = self.config.columns or []
        if not specs:
            self.description = "No changes"
            return
        kept = [s for s in specs if not s.get("remove")]
        counts = [
            ("Edited columns", len(specs)),
            ("Renamed", sum(bool((s.get("new_name") or "").strip()) for s in kept)),
            ("Recoded", sum(any(f != t for f, t in (s.get("mapping") or [])) for s in kept)),
            ("Ordered", sum(bool(s.get("order")) for s in kept)),
            ("Inverted", sum(bool(s.get("invert")) for s in kept)),
            ("Marked inverted", sum(s.get("mark_inverted") is True for s in kept)),
            ("Normalized", sum(bool(s.get("normalize")) for s in kept)),
            ("Recolored", sum("color" in s for s in kept)),
            ("Deleted", len(specs) - len(kept)),
        ]
        self.description = "<br>".join(f"{label}: {count}" for label, count in counts if count)
