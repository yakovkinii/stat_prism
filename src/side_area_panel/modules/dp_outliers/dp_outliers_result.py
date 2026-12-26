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

# Scope values (also stored in save files; keep stable or add a migration).
SCOPE_PER_COLUMN = "Per column"
SCOPE_WITHIN_GROUPS = "Within groups"
SCOPE_MULTIVARIATE = "Multivariate"
SCOPES = [SCOPE_PER_COLUMN, SCOPE_WITHIN_GROUPS, SCOPE_MULTIVARIATE]

_METHODOLOGY = (
    "<b>Outliers</b><br>"
    "Flags rows whose values are outliers and lists them under <b>Remove:</b> with the reason; nobody "
    "is removed until you tick them. Previewing the data shows the removed rows "
    "in red. Toggle the step off (card button) to keep all rows. The <b>Scope</b> sets how a value "
    "is judged:<br>"
    "&bull; <b>Per column</b> &mdash; a row is flagged if it is an outlier on <i>any</i> selected "
    "column. <b>IQR</b>: outside Q1 &minus; 1.5&times;IQR .. Q3 + 1.5&times;IQR. "
    "<b>Z-score</b>: |z| &gt; 3.<br>"
    "&bull; <b>Within groups</b> &mdash; the same IQR / Z-score threshold, but computed "
    "<i>within each subgroup</i> of the grouping column, so every value is judged against its own "
    "group's distribution.<br>"
    "&bull; <b>Multivariate</b> &mdash; flags joint (N-dimensional) outliers across two or more "
    "columns using the <b>Mahalanobis distance</b> from the joint centre, with a chi-square cutoff "
    "(df = number of independent columns) at 95% confidence. This accounts for the correlations between the "
    "columns, unlike per-column thresholds."
)


@attrs.define
class OutliersStudyConfig:
    data_source = attrs.field(default=None)
    scope = attrs.field(default=None)
    column_selector = attrs.field(default=None)
    method = attrs.field(default=None)
    # Whether flagged respondents are removed unless listed (True), or only when listed (False).
    remove_by_default = attrs.field(default=False)
    remove_list = attrs.field(default=None)  # the IDs treated the other way than the default
    enabled = attrs.field(default=True)


class OutliersResult(BaseResult):
    def __init__(self, unique_id, settings_panel_index, config: OutliersStudyConfig):
        super().__init__(unique_id)
        self.unique_id: int = unique_id
        self.title = "Outliers"
        self.title_context = ""
        self.settings_panel_index = settings_panel_index
        self.config_class = OutliersStudyConfig
        self.config: OutliersStudyConfig = config
        self.needs_update: bool = False
        self.toggleable: bool = True
        self.flagged_count: int = 0
        self.removed_count: int = 0
        self.removed_ids: list = []
        self.description = ""
        self.methodology = _METHODOLOGY
        self.update_description()

        self.data = Data([])
        # For the data-preview popup: the unfiltered data plus the removed row positions,
        # so removed rows can be shown in red (as in Filter).
        self.full_data = Data([])
        self.removed_positions = []

    def update_description(self):
        cfg = self.config
        scope = cfg.scope or SCOPE_PER_COLUMN
        selected = cfg.column_selector[0] if cfg.column_selector else []
        parts = [
            f"Scope: {scope}",
            f"Columns: {len(selected)}",
        ]
        if scope == SCOPE_WITHIN_GROUPS:
            grouping = cfg.column_selector[1] if cfg.column_selector and len(cfg.column_selector) > 1 else []
            grouping_column = grouping[0] if grouping else "none"
            parts.append(f"Grouping: {grouping_column}")
        if scope == SCOPE_MULTIVARIATE:
            parts.append("Criterion: Mahalanobis distance (95%)")
        else:
            suffix = " (within each group)" if scope == SCOPE_WITHIN_GROUPS else ""
            parts.append(f"Method: {cfg.method or 'IQR'}{suffix}")
        if cfg.enabled:
            parts.append(f"Flagged: {self.flagged_count}")
            parts.append(f"Removed: {self.removed_count}")
            if self.removed_ids:
                shown = ", ".join(str(i) for i in self.removed_ids[:20])
                if len(self.removed_ids) > 20:
                    shown += ", \u2026"
                parts.append(f"Removed IDs: {shown}")
        else:
            parts.append("Status: disabled")
        self.description = "<br>".join(parts)
