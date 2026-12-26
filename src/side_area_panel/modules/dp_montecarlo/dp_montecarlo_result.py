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
    "<b>Monte Carlo (archetype simulation)</b><br>"
    "Generates a synthetic population by forward simulation from a small table of archetypes, rather "
    "than resampling observed cases. The input is one row per archetype; one column labels the "
    "archetypes (the <i>name</i> column) and the numeric columns give each archetype's answer "
    "profile. One archetype is the <b>neutral</b> baseline; the others are the <b>factors</b>."
    "<br><br>"
    "<b>Gaps.</b> Each factor's effect is its gap vector = its answer row minus the neutral row, taken "
    "over the numeric columns. The &plusmn;2 / &plusmn;1 strong/mild structure is read straight off the "
    "table; nothing extra is configured."
    "<br><br>"
    "<b>Composition.</b> Every simulated respondent gets a random high / not-high profile over the "
    "factors. Profiles are drawn so each factor is high with probability one half and the pairwise "
    "correlations among the high-indicators match the correlation matrix you enter: a latent normal "
    "with correlation sin(&pi;&rho;/2) is thresholded at its median (the dichotomized-Gaussian / "
    "arcsin law). This reproduces two properties for free \u2014 a profile and its exact opposite are "
    "equally likely, and the all-high / all-low extremes are over-represented relative to independent "
    "factors."
    "<br><br>"
    "<b>Answers.</b> A respondent's answer on each question is "
    "neutral + the summed gaps of the factors they are high on + Gaussian noise with a single "
    "SD (&sigma;), then clipped to the answer scale inferred from the archetype table and, when all "
    "archetype answers are whole numbers, rounded. "
    "The name column and any non-numeric columns are dropped from the output; the ID column is "
    "renumbered. Use a fixed random seed for reproducible populations."
)


@attrs.define
class MonteCarloStudyConfig:
    data_source = attrs.field(default=None)
    n_rows = attrs.field(default=None)
    noise = attrs.field(default=None)
    seed = attrs.field(default=None)
    archetypes = attrs.field(default=None)  # {name_column, neutral, correlations:[{a,b,rho}]}


class MonteCarloResult(BaseResult):
    def __init__(self, unique_id, settings_panel_index, config: MonteCarloStudyConfig):
        super().__init__(unique_id)
        self.unique_id: int = unique_id
        self.title = "Monte Carlo"
        self.title_context = ""
        self.settings_panel_index = settings_panel_index
        self.config_class = MonteCarloStudyConfig
        self.config: MonteCarloStudyConfig = config
        self.needs_update: bool = False
        self.description = ""
        self.methodology = _METHODOLOGY
        # Lines describing requested vs realized factor correlations, filled by the main function.
        self.realized_lines = []
        self.update_description()

        self.data = Data([])

    def update_description(self):
        cfg = self.config
        spec = cfg.archetypes if isinstance(cfg.archetypes, dict) else {}
        neutral = spec.get("neutral")
        n_factors = len([e for e in (spec.get("correlations") or []) if isinstance(e, dict)])
        lines = [
            f"Rows to generate: {cfg.n_rows if cfg.n_rows is not None else 0}",
            f"Noise \u03c3: {cfg.noise if cfg.noise is not None else 0}",
            f"Seed: {cfg.seed if cfg.seed is not None else 0}",
            f"Neutral: {neutral if neutral else '(none)'}",
            f"Correlations set: {n_factors}",
        ]
        lines.extend(getattr(self, "realized_lines", []) or [])
        self.description = "<br>".join(lines)
