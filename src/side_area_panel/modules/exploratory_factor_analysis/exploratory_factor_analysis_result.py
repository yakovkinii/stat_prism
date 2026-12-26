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


from enum import Enum

import attrs

from src.common.translations import t
from src.pyside_ext.markup import HTML
from src.pyside_ext.styling import Style
from src.side_area_panel.modules.common.result.registry import BaseResult

# Inter-item correlation used for the analysis. Polychoric (tetrachoric for binary items) suits
# ordinal Likert data; it is estimated in-house and fed to factor_analyzer as a correlation matrix.
CORRELATION_METHODS = ["Pearson", "Polychoric"]


class RotationType(Enum):
    NONE = "none"
    VARIMAX = "varimax"
    PROMAX = "promax (obl)"
    OBLIMIN = "oblimin (obl)"
    QUARTIMIN = "quartimin (obl)"
    QUARTIMAX = "quartimax"
    EQUAMAX = "equamax"

    @staticmethod
    def get_values():
        return [e.value for e in RotationType]


class ExtractionMethod(Enum):
    MINRES = "Minimum Residual (MINRES)"
    ML = "Maximum Likelihood (ML)"
    PRINCIPAL = "Principal Axis (PAF)"

    @staticmethod
    def get_values():
        return [e.value for e in ExtractionMethod]


@attrs.define
class FactorAnalysisStudyConfig:
    data_source = attrs.field(default=None)
    column_selector = attrs.field(default=None)
    correlation_method = attrs.field(default=None)
    method = attrs.field(default=None)
    # Oblique by default: psychological factors usually correlate, and an unrotated solution tends to put
    # every item on the first factor.
    rotation = attrs.field(default=RotationType.OBLIMIN.value)
    n_factors = attrs.field(default=None)
    factor_names = attrs.field(default=None)
    kaiser_normalization = attrs.field(default=None)
    verbal_indicators = attrs.field(default=None)
    show_item_msa = attrs.field(default=None)
    show_eigenvalues = attrs.field(default=None)
    sort_by_factor_loadings = attrs.field(default=False)
    plots = attrs.field(default=None)
    number_columns = attrs.field(default=None)
    interpretation = attrs.field(default=None)
    # Appended (not reordered) so old save tuples still align by position. "Manual" keeps the
    # historical behavior -- the spin value -- for files saved before this field existed.
    factor_count_mode = attrs.field(default="Manual")

    def __getstate__(self):
        return {field.name: getattr(self, field.name) for field in attrs.fields(type(self))}

    def __setstate__(self, state):
        fields = attrs.fields(type(self))
        if isinstance(state, tuple):
            state = dict(zip([field.name for field in fields], state))
        for field in fields:
            object.__setattr__(self, field.name, state.get(field.name, field.default))


class FactorAnalysisResult(BaseResult):
    def __init__(self, unique_id, settings_panel_index, config: FactorAnalysisStudyConfig):
        super().__init__(unique_id)
        self.title = "Exploratory Factor Analysis"
        self.title_context = ""
        self.settings_panel_index = settings_panel_index
        self.config_class = FactorAnalysisStudyConfig
        self.config: FactorAnalysisStudyConfig = config
        self.needs_update: bool = False
        self.update_description()
        self.set_placeholder()

    def update_description(self):
        self.description = (
            t("efa.description")
            + HTML.hr()
            + HTML.div(t("exploratory_factor_analysis.fine_print"), font_size=Style.FontSize.smaller)
        )
