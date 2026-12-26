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
    "<b>Bootstrap sensitivity</b><br>"
    "Appends synthetic ('bootstrap') rows to the dataset so you can probe how sensitive a "
    "downstream analysis is to extra observations. The original rows are kept unchanged. Tick the "
    "columns to bootstrap; for each, choose the pool of possible values (the existing rows, or a "
    "custom comma-separated list) and how new values are drawn from that pool: "
    "<i>Empirical</i> (resamples the existing values, matching their frequencies), "
    "<i>Uniform</i> (each possible value equally likely), or <i>Normal</i> with a given μ and σ "
    "(ordinal/numeric only; μ and σ default to the column's own mean and SD when left blank). "
    "Columns that are not ticked receive empty/NA values in the new rows, and the ID column "
    "gets fresh unique identifiers. Column names, types and colours are never changed; an "
    "ordinal column's category order is rebuilt only when a custom list introduces new values. "
    "Use a fixed random seed to make the generated rows reproducible."
    "<br><br>"
    "<b>Correlated bootstrapping.</b> Each bootstrapped column may optionally be set to correlate "
    "with another bootstrapped column (one target and one coefficient ρ; leave ρ blank or 0, or "
    "pick &lsquo;(independent)&rsquo;, for no correlation). Targets may chain (A correlates with B, "
    "B with C); the columns are sampled in an order that builds each target before the columns that "
    "depend on it, and a chain that would form a loop has the offending link dropped. Correlation "
    "is induced by a Gaussian-copula / rank-matching scheme: each column's values are drawn from "
    "its own marginal exactly as above, then reordered to follow a latent normal that is blended "
    "toward the target's latent. This preserves each column's marginal distribution while inducing "
    "a <i>rank</i> (Spearman-like) correlation that works across numeric, ordinal and nominal "
    "columns. ρ is read as the target on the <i>realized</i> rank correlation: because snapping to "
    "a few discrete categories shrinks a correlation, the latent blend is calibrated upward so the "
    "achieved value matches ρ. When the columns are too coarse to reach the requested ρ (e.g. a "
    "strong correlation between two two-category columns), the achievable maximum is used instead. "
    "The realized correlations measured on the new rows are reported below (with a warning when one "
    "falls well short of the request)."
)


@attrs.define
class BootstrapStudyConfig:
    data_source = attrs.field(default=None)
    n_rows = attrs.field(default=None)
    seed = attrs.field(default=None)
    column_configs = attrs.field(default=None)  # per-column specs: include, value pool, draw, correlation


class BootstrapResult(BaseResult):
    def __init__(self, unique_id, settings_panel_index, config: BootstrapStudyConfig):
        super().__init__(unique_id)
        self.unique_id: int = unique_id
        self.title = "Bootstrap Sensitivity"
        self.title_context = ""
        self.settings_panel_index = settings_panel_index
        self.config_class = BootstrapStudyConfig
        self.config: BootstrapStudyConfig = config
        self.needs_update: bool = False
        self.description = ""
        self.methodology = _METHODOLOGY
        # Lines describing the realized (achieved) correlations and any infeasibility
        # warnings; populated by the main function after it generates the rows.
        self.realized_lines = []
        self.update_description()

        self.data = Data([])

    def update_description(self):
        cfg = self.config
        configs = cfg.column_configs or []
        included = [s["column"] for s in configs if isinstance(s, dict) and s.get("include") and s.get("column")]
        n_rows = cfg.n_rows if cfg.n_rows is not None else 0
        lines = [
            f"Rows to add: {n_rows}",
            f"Seed: {cfg.seed if cfg.seed is not None else 0}",
            f"Bootstrapped columns: {', '.join(included) if included else '(none)'}",
        ]
        lines.extend(getattr(self, "realized_lines", []) or [])
        self.description = "<br>".join(lines)
