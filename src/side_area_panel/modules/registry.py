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


class ModuleType(Enum):
    RAW_DATA = "RAW_DATA"
    DATA_PROCESSING = "DATA_PROCESSING"
    DATA_ANALYSIS = "DATA_ANALYSIS"


@attrs.define
class ModuleRegistryItem:
    display_name: str
    ui_class: any = None
    result_class: any = None
    config_class: any = None
    main_function: any = None
    ui_instance: any = None
    settings_stacked_widget_index: int = None
    icon_path: str = None
    module_type: ModuleType = ModuleType.DATA_ANALYSIS
    # Retired modules (creatable=False) stay fully registered so old projects that contain them still
    # load, edit and recompute, but they are hidden from the "create study" menus so new projects
    # cannot add them. Set False when a module is replaced by a successor (e.g. Bootstrap -> Monte Carlo).
    creatable: bool = True
    group: int = None


class ModuleRegistry(Enum):
    # Order matters: it is the order of the buttons in the "add study" menus. (Projects store the name of a
    # module, not its place here.) `group` puts modules with a related purpose under one color in the menu.
    RAW_DATA = ModuleRegistryItem(
        display_name="Raw Data",
        icon_path="msc.database",
        module_type=ModuleType.RAW_DATA,
    )

    # --- Data processing -------------------------------------------------------------
    # Columns as they are: their properties and order.
    PREPROCESS = ModuleRegistryItem(
        display_name="Column Properties",
        icon_path="mdi6.table-edit",
        module_type=ModuleType.DATA_PROCESSING,
        group=0,
    )

    ARRANGE_COLUMNS = ModuleRegistryItem(
        display_name="Reorder Columns",
        icon_path="mdi6.sort",
        module_type=ModuleType.DATA_PROCESSING,
        group=0,
    )

    # Which respondents there are.
    MANUAL_ENTRY = ModuleRegistryItem(
        display_name="Add Rows (manual)",
        icon_path="mdi6.table-row-plus-after",
        module_type=ModuleType.DATA_PROCESSING,
        group=1,
    )

    MONTE_CARLO = ModuleRegistryItem(
        display_name="Monte Carlo",
        icon_path="mdi6.dice-multiple-outline",
        module_type=ModuleType.DATA_PROCESSING,
        group=1,
    )

    FILTER = ModuleRegistryItem(
        display_name="Filter",
        icon_path="mdi6.filter-outline",
        module_type=ModuleType.DATA_PROCESSING,
        group=1,
    )

    RANDOM_SUBSAMPLES = ModuleRegistryItem(
        display_name="Random Sub-samples",
        icon_path="mdi6.dice-multiple-outline",
        module_type=ModuleType.DATA_PROCESSING,
        group=1,
    )

    # New columns made from the answers.
    CALCULATE_SCALE = ModuleRegistryItem(
        display_name="Calculate Scale",
        icon_path="mdi6.scale-balance",
        module_type=ModuleType.DATA_PROCESSING,
        group=2,
    )

    ONE_HOT = ModuleRegistryItem(
        display_name="One-Hot Encoding",
        icon_path="mdi6.matrix",
        module_type=ModuleType.DATA_PROCESSING,
        group=2,
    )

    SPLIT_MULTISELECT = ModuleRegistryItem(
        display_name="Split Multi-Select",
        icon_path="mdi6.matrix",
        module_type=ModuleType.DATA_PROCESSING,
        group=2,
    )

    GROUP_VALUES = ModuleRegistryItem(
        display_name="Group Values",
        icon_path="mdi6.calculator",
        module_type=ModuleType.DATA_PROCESSING,
        group=2,
    )

    # Problems in the data.
    RESPONSE_QUALITY = ModuleRegistryItem(
        display_name="Response Quality",
        icon_path="mdi6.chart-scatter-plot",
        module_type=ModuleType.DATA_PROCESSING,
        group=3,
    )

    OUTLIERS = ModuleRegistryItem(
        display_name="Outliers",
        icon_path="mdi6.chart-scatter-plot",
        module_type=ModuleType.DATA_PROCESSING,
        group=3,
    )

    IMPUTE = ModuleRegistryItem(
        display_name="Impute Missing",
        icon_path="mdi6.bandage",
        module_type=ModuleType.DATA_PROCESSING,
        group=3,
    )

    # Special columns.
    FORMULA = ModuleRegistryItem(
        display_name="Formula Column",
        icon_path="mdi6.calculator",
        module_type=ModuleType.DATA_PROCESSING,
        group=4,
    )

    SELECT_ID = ModuleRegistryItem(
        display_name="Select ID Column",
        icon_path="mdi6.key-variant",
        module_type=ModuleType.DATA_PROCESSING,
        group=4,
    )

    # Retired in 1.4.0, for old projects only: Column Properties covers the first three, Monte Carlo replaces
    # Bootstrap.
    TRANSFORM = ModuleRegistryItem(
        display_name="Transform Column(s)",
        icon_path="mdi6.table-edit",
        module_type=ModuleType.DATA_PROCESSING,
        creatable=False,
    )

    RENAME = ModuleRegistryItem(
        display_name="Rename Column(s)",
        icon_path="mdi6.table-edit",
        module_type=ModuleType.DATA_PROCESSING,
        creatable=False,
    )

    INVERT_SCALE = ModuleRegistryItem(
        display_name="Invert Scale",
        icon_path="mdi6.scale-balance",
        module_type=ModuleType.DATA_PROCESSING,
        creatable=False,
    )

    BOOTSTRAP = ModuleRegistryItem(
        display_name="Bootstrap Sensitivity",
        icon_path="mdi6.dice-multiple-outline",
        module_type=ModuleType.DATA_PROCESSING,
        creatable=False,
    )

    # --- Data analysis ---------------------------------------------------------------
    # Describe the answers.
    DESCRIPTIVE = ModuleRegistryItem(
        display_name="Descriptive Statistics",
        icon_path="ph.note",
        group=0,
    )

    MULTIPLE_RESPONSE = ModuleRegistryItem(
        display_name="Multiple Response",
        icon_path="mdi6.format-list-checks",
        group=0,
    )

    ROSE_PLOT = ModuleRegistryItem(
        display_name="Rose Plot",
        icon_path="mdi6.radar",
        group=0,
    )

    # Compare groups or conditions.
    MEAN_COMPARISON = ModuleRegistryItem(
        display_name="T-test/ANOVA",
        icon_path="ph.scales",
        group=1,
    )

    PAIRED = ModuleRegistryItem(
        display_name="Paired T-test/ANOVA",
        icon_path="ph.scales",
        group=1,
    )

    # Relationships between variables.
    CONTINGENCY = ModuleRegistryItem(
        display_name="Contingency Table",
        icon_path="msc.link",
        group=2,
    )

    CORRELATION = ModuleRegistryItem(
        display_name="Correlation",
        icon_path="msc.link",
        group=2,
    )

    REGRESSION = ModuleRegistryItem(
        display_name="Regression",
        icon_path="mdi6.chart-bell-curve-cumulative",
        group=2,
    )

    # Scales and latent structure.
    RELIABILITY = ModuleRegistryItem(
        display_name="Reliability",
        icon_path="mdi6.check-decagram",
        group=3,
    )

    FACTOR_ANALYSIS = ModuleRegistryItem(
        display_name="Exploratory Factor Analysis",
        icon_path="mdi6.chart-bubble",
        group=3,
    )

    CFA = ModuleRegistryItem(
        display_name="Confirmatory Factor Analysis",
        icon_path="mdi6.chart-bubble",
        group=3,
    )

    SEM = ModuleRegistryItem(
        display_name="Structural Equation Model",
        icon_path="mdi6.chart-bubble",
        group=3,
    )

    CLUSTER_ANALYSIS = ModuleRegistryItem(
        display_name="Cluster Analysis",
        icon_path="mdi6.scatter-plot-outline",
        group=3,
    )

    # Study planning.
    POWER_ANALYSIS = ModuleRegistryItem(
        display_name="Power Analysis",
        icon_path="mdi6.calculator-variant-outline",
        group=4,
    )

    @property
    def display_name(self):
        return self.value.display_name

    @property
    def ui_class(self):
        return self.value.ui_class

    @property
    def result_class(self):
        return self.value.result_class

    @property
    def ui_instance(self):
        return self.value.ui_instance

    @property
    def main_function(self):
        return self.value.main_function

    @property
    def settings_stacked_widget_index(self):
        return self.value.settings_stacked_widget_index
