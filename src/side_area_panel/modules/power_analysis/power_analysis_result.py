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

from src.common.translations import t
from src.pyside_ext.markup import HTML
from src.pyside_ext.styling import Style
from src.side_area_panel.modules.common.result.html_result import HTMLTableV2
from src.side_area_panel.modules.common.result.registry import BaseResult

# Test families and what the analysis can solve for. These drive both the UI dropdowns
# and the routing in the main function, so keep the two in sync.
TEST_TYPES = [
    "Two-sample t-test",
    "Paired / one-sample t-test",
    "One-way ANOVA",
    "Correlation",
]
SOLVE_FOR = ["Sample size", "Power", "Effect size"]
TAILS = ["Two-sided", "One-sided"]

# The translation key of every choice, for showing it in the results.
CHOICE_KEYS = {
    "Two-sample t-test": "power.test.two_sample",
    "Paired / one-sample t-test": "power.test.paired",
    "One-way ANOVA": "power.test.anova",
    "Correlation": "power.test.correlation",
    "Sample size": "power.solve.sample_size",
    "Power": "power.solve.power",
    "Effect size": "power.solve.effect_size",
    "Two-sided": "power.tails.two",
    "One-sided": "power.tails.one",
}

# The effect-size symbol shown for each test family.
EFFECT_SYMBOL = {
    "Two-sample t-test": "d",
    "Paired / one-sample t-test": "d",
    "One-way ANOVA": "f",
    "Correlation": "r",
}


@attrs.define
class PowerAnalysisStudyConfig:
    test_type = attrs.field(default=None)
    solve_for = attrs.field(default=None)
    alpha = attrs.field(default="0.05")
    power = attrs.field(default="0.80")
    effect_size = attrs.field(default="0.5")
    sample_size = attrs.field(default="30")
    n_groups = attrs.field(default="3")
    tails = attrs.field(default=None)


class PowerAnalysisResult(BaseResult):
    def __init__(self, unique_id, settings_panel_index, config: PowerAnalysisStudyConfig):
        super().__init__(unique_id)
        self.unique_id: int = unique_id

        self.title = "Power Analysis"
        self.title_context = ""
        self.settings_panel_index = settings_panel_index
        self.config_class = PowerAnalysisStudyConfig
        self.config: PowerAnalysisStudyConfig = config

        self.needs_update: bool = False
        self.update_description()
        self.set_placeholder()

    def set_placeholder(self, additional_info_html: str = None):
        if additional_info_html is None:
            additional_info_html = t("common.configure_hint_refresh")
        self.result_elements = [
            HTMLTableV2(
                texts=[
                    (
                        self.format_additional_info_html(additional_info_html)
                        + self.format_description_html(self.description)
                    )
                ]
            )
        ]

    def update_description(self):
        self.description = (
            t("power.description") + HTML.hr() + HTML.div(t("power.fine_print"), font_size=Style.FontSize.smaller)
        )
