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


import base64
import colorsys
import contextlib
import io
import math
import sys
import textwrap
from typing import List, Tuple, Union

import numpy as np
from matplotlib import cbook
from matplotlib import pyplot as plt
from matplotlib.patches import Patch, Rectangle
from matplotlib.ticker import MaxNLocator
from mpl_toolkits.axes_grid1 import make_axes_locatable
from PySide6.QtGui import QImage
from scipy.stats import t as t_distribution

from src.common.color_scales import AUTO_SCALE, OKABE_ITO
from src.common.constant import ELLIPSIS, PROPORTIONAL
from src.common.qcolor import Colors, rgba_tuple_from_rgb_and_a
from src.common.theme import THEME, Themes, plot_theme
from src.pyside_ext.markup import escape_stray_less_than
from src.savefile.versioning import series_names
from src.side_area_panel.modules.common.result.base_result import BaseResultElement
from src.side_area_panel.modules.common.utility import format_r_apa, round_to_one_sig_fig
from src.side_area_panel.panels.result_item_settings_classes import (
    ColorGridItemSetting,
    ColorScaleItemSetting,
    DropdownResultItemSetting,
    ItemSetting,
    PlainCheckboxResultItemSetting,
    SeriesRow,
    SingleLineTextResultItemSetting,
    SliderResultItemSetting,
    ValueNamesSetting,
    XYRow,
    finite_number,
)

# Names and answers are shown as they are: a pair of dollar signs in them is not a formula.
plt.rcParams["text.parse_math"] = False
_LEGEND_FONT = "Arial" if sys.platform == "darwin" else "Segoe UI"

# Axis-title layout presets. Titles can be long, so these control where the x/y
# titles sit and whether the y title is rotated.
#   Centered: classic centered titles, y rotated vertical.
#   Edges:    x title pushed right, y title pushed to the top (still vertical).
#   Flat Y:   x title pushed right, y title horizontal above the axis, pushed left.
AXIS_LAYOUTS = ["Centered", "Edges", "Flat Y"]

# Gridline modes.
GRIDLINES = ["None", "Both", "Horizontal", "Vertical"]

# Fonts that both Windows and macOS have. "Default" uses Times New Roman for the titles only.
DEFAULT_FONT = "Default"
FONTS = [DEFAULT_FONT, "Arial", "Times New Roman", "Georgia", "Verdana"]
_TITLE_FONT = "Times New Roman"

LEGEND_POSITIONS = ["Automatic", "Above", "Right", "None"]

BAR_NUMBERS = ["None", "Counts", "Percents", "Both"]


class ContingencyPlot:
    def __init__(self, contingency_table, label, config=None):
        self.contingency_table = contingency_table
        self.label = label
        self.config = config if config else ContingencyPlotConfig()


class Pie:
    def __init__(self, labels, values, label, config=None):
        self.labels = labels
        self.values = values
        self.label = label
        self.config = config if config else PiePlotConfig()


class RosePlot:
    """A circular bar chart (one polar bar per selected column). ``values`` are the per-column
    aggregates, ``names`` the column names shown in the legend, and ``scale_min``/``scale_max`` set
    the radial axis limits. Each ray is identified by its colour (and an optional rim bead)."""

    def __init__(self, values, names, scale_min, scale_max, label="Rose plot", config=None):
        self.values = values
        self.names = names
        self.scale_min = scale_min
        self.scale_max = scale_max
        self.label = label
        self.config = config if config else RosePlotConfig()


class Scatter:
    def __init__(self, x, y, label, legend_string: str = "", config=None):
        self.x = x
        self.y = y
        self.label = label
        self.legend_string = legend_string
        self.config: ScatterPlotConfig = config if config else ScatterPlotConfig()


class Bar:
    """`percents`: what share of the cases each bar is, for bars that show counts."""

    def __init__(self, x, y, width, label, legend_string: str = "", config=None, percents=None):
        self.x = x
        self.y = y
        self.width = width
        self.label = label
        self.legend_string = legend_string
        self.config = config if config else BarPlotConfig()
        self.percents = percents
        if self.shows_counts():
            self.set_default_fill(THEME.current.count_bar_fill_alpha)

    def shows_counts(self) -> bool:
        return self.percents is not None

    def set_default_fill(self, fill_alpha):
        self.config.fill_alpha.set_default_value(fill_alpha)
        self.config.fill_alpha.restore_default_value()


class Box:
    def __init__(
        self,
        x_value,
        stats,
        label,
        config=None,
        outlier_labels=None,
    ):
        self.x_value = x_value
        self.stats = stats
        self.label = label
        self.config = config if config else BoxPlotConfig()
        # Optional list of (value, text) to annotate each outlier point with.
        self.outlier_labels = outlier_labels

    @staticmethod
    def from_data(data, index, label, color):
        box_plot_config = BoxPlotConfig(color=color)

        stats = cbook.boxplot_stats(
            data,
            labels=[label],
        )

        plot_box = Box(
            x_value=index,
            stats=stats,
            config=box_plot_config,
            label=label,
        )
        return plot_box


class MeanPoints:
    """The mean of a group with its 95% confidence interval, in front of the respondents of the group."""

    def __init__(self, x_value, values, label, config=None):
        self.x_value = x_value
        self.values = np.asarray(values, dtype=float)
        self.label = label
        self.config = config if config else MeanPointsPlotConfig()

    def mean(self) -> float:
        return float(self.values.mean())

    def half_interval(self) -> float:
        """Half the width of the confidence interval of the mean (t distribution); 0 for a single respondent."""
        n = len(self.values)
        if n < 2:
            return 0.0
        return float(t_distribution.ppf(0.975, df=n - 1) * self.values.std(ddof=1) / math.sqrt(n))


class Line:
    def __init__(self, x, y, label, legend_string: str = "", config=None):
        self.x = x
        self.y = y
        self.legend_string = legend_string
        self.label = label
        self.config = config if config else LinePlotConfig()
        self.classic_color_index = None


def reference_line(x, y, label, classic_color_index, legend_string="") -> Line:
    """A gray dashed line to compare the data with. Up to 1.4.0 it looked like data: a solid line in the color
    of the palette at `classic_color_index`."""
    config = LinePlotConfig(color=(128, 128, 128), line_alpha=230, line_width=1.5, line_style="Dash")
    line = Line(x=x, y=y, label=label, legend_string=legend_string, config=config)
    line.classic_color_index = classic_color_index
    return line


class Band:
    def __init__(self, x, y1, y2, label, config=None):
        self.x = x
        self.y1 = y1
        self.y2 = y2
        self.label = label
        self.config = config if config else BandPlotConfig()


_MAX_TICK_LABEL_CHARS = 18
_MAX_AXIS_TITLE_CHARS = 40
_MAX_TICKS = 200  # a smaller step would take minutes to draw and be unreadable


def _ellipsize(text, max_chars=_MAX_TICK_LABEL_CHARS):
    """Trim an over-long label to max_chars with a trailing ellipsis, so long column names/values
    don't overlap or overflow the plot. Applied to non-editable tick labels and to axis titles
    that are still at their default (an edited title is shown in full)."""
    s = str(text)
    return s if len(s) <= max_chars else s[: max_chars - 1] + ELLIPSIS


def _spaced(targets, gap, low, high) -> list:
    """Ascending positions at least `gap` apart, as near to the ascending `targets` as possible and, while there
    is room, between `low` and `high`."""
    blocks = []  # [center, size]; the members of a block are `gap` apart
    for target in targets:
        blocks.append([target, 1])
        while len(blocks) > 1 and blocks[-1][0] - blocks[-2][0] < gap * (blocks[-1][1] + blocks[-2][1]) / 2:
            center, size = blocks.pop()
            blocks[-1][0] = (blocks[-1][0] * blocks[-1][1] + center * size) / (blocks[-1][1] + size)
            blocks[-1][1] += size
    positions = [center + gap * (i - (size - 1) / 2) for center, size in blocks for i in range(size)]
    last = len(positions) - 1
    positions = [min(p, high - gap * (last - i)) for i, p in enumerate(positions)]
    return [max(p, low + gap * i) for i, p in enumerate(positions)]


def _round_step(rough_step) -> float:
    """The nearest step that is easy to read: 1, 2 or 5 times a power of ten."""
    power = 10.0 ** math.floor(math.log10(rough_step))
    digits = rough_step / power
    return power * (1 if digits < 1.5 else 2 if digits < 3.5 else 5 if digits < 7.5 else 10)


def _readable_on(rgba) -> str:
    red, green, blue = rgba[:3]
    return "black" if 0.299 * red + 0.587 * green + 0.114 * blue > 0.55 else "white"


def _legend_text(name) -> str:
    """matplotlib leaves names that start with "_" out of the legend."""
    name = str(name)
    return f" {name}" if name.startswith("_") else name


class Heatmap:
    def __init__(self, df, p, label, config=None):
        self.df = df
        self.p = p
        self.label = label
        self.config = config if config else HeatmapPlotConfig()

    def is_symmetric(self) -> bool:
        return len(self.df) > 2 and list(self.df.index) == list(self.df.columns)

    def is_half(self) -> bool:
        return self.is_symmetric() and self.config.lower_half_only.get_current_value()


def _bar_names_fit(item, plot_width, font_size) -> bool:
    """Whether the names below the bars of a contingency plot fit side by side. The bars are as wide as their
    share of the cases, so the names of rare categories stand close together."""
    counts = item.contingency_table.sum()
    shares = counts / max(counts.sum(), 1)
    centers = (shares.cumsum() - shares / 2) * 0.75 * plot_width  # the rest is for the axis and the side bar
    pixels_per_letter = 0.6 * font_size * plt.rcParams["figure.dpi"] / 72
    widths = np.array([(len(_ellipsize(name)) + 1) * pixels_per_letter for name in counts.index])
    return bool((np.diff(centers.to_numpy(dtype=float)) >= (widths[:-1] + widths[1:]) / 2).all())


def _rows_height(item) -> int:
    """The height in px at which every row of a heatmap or a factor diagram is readable; 0 for the rest."""
    if isinstance(item, Heatmap) and len(item.df.index) > 2 * len(item.df.columns):
        return 20 * len(item.df.index) + 140
    if isinstance(item, FactorDiagram):
        return 26 * sum(len(indicators) for _, indicators in item.factors) + 60
    return 0


class Dendrogram:
    def __init__(self, linkage_matrix, label, config=None):
        self.linkage_matrix = linkage_matrix
        self.label = label
        self.config = config if config else DendrogramPlotConfig()


# Bespoke X -> M -> Y path diagram for a single-predictor mediation. Each *_label names a node;
# a (X->M), b (M->Y), c_direct (X->Y) and indirect (a*b) are pre-formatted coefficient strings
# drawn on the edges.
class MediationDiagram:
    def __init__(self, x_label, m_label, y_label, a, b, c_direct, indirect, label="Mediation", config=None):
        self.x_label = x_label
        self.m_label = m_label
        self.y_label = y_label
        self.a = a
        self.b = b
        self.c_direct = c_direct
        self.indirect = indirect
        self.label = label
        self.config = config if config else PathDiagramConfig()


# Bespoke CFA / SEM measurement-model diagram: each factor is a node with arrows to its
# indicators, labeled with the standardized loading. factors is a list of (name, [(indicator,
# loading_str, loading_value), ...]) -- the numeric value drives the optional proportional arrow
# width; correlations is an optional list of (factor_a, factor_b, r_str) drawn as curved undirected
# links between factor nodes; regressions is an optional list of (from_factor, to_factor, coef_str)
# drawn as curved directed arrows between factor nodes (the SEM structural paths).
class FactorDiagram:
    def __init__(
        self,
        factors,
        correlations=None,
        regressions=None,
        cross_loadings=None,
        residual_correlations=None,
        label="Factor structure",
        config=None,
    ):
        self.factors = factors
        self.correlations = correlations or []
        self.regressions = regressions or []
        # Extra edges beyond each indicator's primary factor: cross_loadings = [(factor, indicator,
        # label, value), ...]; residual_correlations = [(indicator_a, indicator_b, label, value), ...].
        self.cross_loadings = cross_loadings or []
        self.residual_correlations = residual_correlations or []
        self.label = label
        self.config = config if config else FactorDiagramConfig()


MARKER_SHAPE_TO_MATPLOTLIB = {
    "Circle": "o",
    "Square": "s",
    "Diamond": "d",
    "Plus": "+",
    "Cross": "x",
    "Star": "*",
}

LINE_STYLE_TO_MATPLOTLIB = {
    "Solid": "-",
    "Dash": "--",
    "Dot": ":",
    "Dash-dot": "-.",
    "None": "",
}


# The lines and points a user can choose from (the "+" and "x" markers have no fill, so they are not offered).
LINE_STYLES = ["Solid", "Dash", "Dot", "Dash-dot"]
MARKER_SHAPES = ["Circle", "Square", "Diamond", "Star"]


class BasePlotConfig:
    def __init__(self, **kwargs):
        # The settings the user can change, in the order the settings panel shows them.
        self.shown_settings = []

    def named_settings(self):
        return {name: value for name, value in self.__dict__.items() if isinstance(value, ItemSetting)}

    def __getstate__(self):
        state = self.__dict__.copy()
        state.pop("shown_settings", None)

        # Flatten settings to current values; persist their defaults in parallel.
        setting_defaults = {}
        for k, v in list(state.items()):
            if isinstance(v, ItemSetting):
                setting_defaults[k] = v.get_default_value()
                state[k] = v.get_current_value()
        state["_setting_defaults"] = setting_defaults
        return state

    def __setstate__(self, state):
        setting_defaults = state.pop("_setting_defaults", {})
        self.__init__(**state)
        for k, default in setting_defaults.items():
            setting = getattr(self, k, None)
            if setting is not None and hasattr(setting, "set_default_value"):
                setting.set_default_value(default)


class DendrogramPlotConfig(BasePlotConfig):
    # No settings of its own; rendered with the figure's frame color.
    pass


# Controls for the mediation (X -> M -> Y) path diagram: arrow color, edge-label size, and a
# horizontal spread that widens the triangle without moving M's height.
class PathDiagramConfig(BasePlotConfig):
    def __init__(
        self,
        arrow_color: Tuple[int, int, int] = (90, 90, 90),
        label_font_size: int = 11,
        node_font_size: int = 9,
        spread: float = 1.0,
    ):
        super().__init__()
        self.arrow_color = ColorGridItemSetting(current_color=arrow_color, label="Arrow color")
        self.label_font_size = SliderResultItemSetting(
            label="Label size", current_value=label_font_size, min_value=5, max_value=60, step=1, by_ratio=True
        )
        self.node_font_size = SliderResultItemSetting(
            label="Name size", current_value=node_font_size, min_value=4, max_value=60, step=1, by_ratio=True
        )
        self.spread = SliderResultItemSetting(
            label="Horizontal spread", current_value=spread, min_value=0.5, max_value=5.0, step=0.1
        )
        self.shown_settings = [self.arrow_color, self.label_font_size, self.node_font_size, self.spread]


class FactorDiagramConfig(BasePlotConfig):
    def __init__(
        self,
        row_spacing: float = 0.6,
        column_gap: float = 4.0,
        proportional_arrows: bool = False,
        arrow_color: Tuple[int, int, int] = (90, 90, 90),
        label_font_size: int = 11,
        curve_strength: float = 0.2,
        node_font_size: int = 9,
    ):
        super().__init__()
        # Both only move the boxes within the figure, whose size is set by its width and height.
        self.row_spacing = SliderResultItemSetting(
            label="Vertical spacing", current_value=row_spacing, min_value=0.3, max_value=4.0, step=0.1
        )
        self.column_gap = SliderResultItemSetting(
            label="Horizontal distance", current_value=column_gap, min_value=2.0, max_value=12.0, step=0.5
        )
        self.arrow_color = ColorGridItemSetting(current_color=arrow_color, label="Arrow color")
        self.label_font_size = SliderResultItemSetting(
            label="Arrow label size", current_value=label_font_size, min_value=5, max_value=60, step=1, by_ratio=True
        )
        # Font for the factor / indicator (column) name boxes. Its default is set by the caller from
        # the item count (smaller for larger models); the slider overrides.
        self.node_font_size = SliderResultItemSetting(
            label="Name size", current_value=node_font_size, min_value=4, max_value=60, step=1, by_ratio=True
        )
        self.proportional_arrows = PlainCheckboxResultItemSetting(
            label=f"Arrow width {PROPORTIONAL} loading", current_value=proportional_arrows
        )
        # Lateral bulge of the factor-correlation curves (arc3 rad); 0 = straight line.
        self.curve_strength = SliderResultItemSetting(
            label="Correlation curve", current_value=curve_strength, min_value=0.0, max_value=1.0, step=0.05
        )
        self.shown_settings = [
            self.row_spacing,
            self.column_gap,
            self.arrow_color,
            self.label_font_size,
            self.node_font_size,
            self.curve_strength,
            self.proportional_arrows,
        ]


# A factor diagram is laid out in a square of this size; the rows take up at most this height of it.
_DIAGRAM_FRAME = 10.0
_DIAGRAM_ROWS_HEIGHT = 8.8
_ROW_SPACING_UNIT = 2.2  # the distance between two rows when the setting "Vertical spacing" is 1


def factor_diagram_font_defaults(n_indicators):
    """Default (node label, edge label) font sizes for a factor / path diagram, shrinking as the
    model grows so a large diagram stays readable. The plot's font sliders still override these."""
    n = max(int(n_indicators), 10)
    # The largest sizes at which the boxes of neighboring rows still do not touch.
    node = max(5, min(10, round(140 / n)))
    edge = max(5, min(10, round(130 / n)))
    return node, edge


class ContingencyPlotConfig(BasePlotConfig):
    def __init__(self, numbered_labels: bool = False, show_percents: bool = False):
        super().__init__()
        self.numbered_labels = PlainCheckboxResultItemSetting(label="Number the labels", current_value=numbered_labels)
        self.show_percents = PlainCheckboxResultItemSetting(label="Percents in the bars", current_value=show_percents)
        self.shown_settings = [self.show_percents, self.numbered_labels]


# "Auto" keeps the app's own themed categorical palette; the rest are matplotlib colormaps
# sampled across the slices (qualitative maps first, then a couple of sequential ones).
PIE_COLORMAPS = [
    AUTO_SCALE,
    OKABE_ITO,
    "tab10",
    "Set2",
    "Set3",
    "Pastel1",
    "Dark2",
    "viridis",
    "plasma",
    "cividis",
]


def _pie_slice_colors(colormap: str, n: int, palette) -> list:
    """Colors for the n pie slices. "Auto" uses the plot's palette first, then extends with
    matplotlib palettes instead of repeating immediately."""
    if n <= 0:
        return []
    if colormap == "Auto" or colormap not in PIE_COLORMAPS:
        rgb_colors = list(palette)
        if n > len(rgb_colors) and all(r == g == b for r, g, b in rgb_colors):
            rgb_colors = [(int(level),) * 3 for level in np.linspace(30, 220, n)]  # stays a set of grays
        extra = max(0, n - len(rgb_colors))
        # Continue the theme colors with a golden-angle hue sequence. This avoids the
        # adjacent near-duplicates that qualitative colormaps can produce after the theme's
        # first seven colours.
        for i in range(extra):
            hue = (0.08 + i * 0.61803398875) % 1.0
            sat = 0.62 + 0.18 * (i % 3 == 1)
            val = 0.82 - 0.08 * (i % 3 == 2)
            rgb_colors.append(tuple(int(round(c * 255)) for c in colorsys.hsv_to_rgb(hue, sat, val)))
        return [rgba_tuple_from_rgb_and_a(rgb, 255) for rgb in rgb_colors[:n]]
    cmap = plt.get_cmap(colormap)
    positions = [0.5] if n == 1 else np.linspace(0.0, 1.0, n)
    return [(*cmap(float(pos))[:3], 1.0) for pos in positions]


class PiePlotConfig(BasePlotConfig):
    def __init__(
        self,
        show_percent: bool = True,
        show_counts: bool = False,
        label_font_size: int = 11,
        donut_hole: float = 0.42,
        colormap: str = PIE_COLORMAPS[0],
        gap: float = 0.08,
        outline_width: float = 1.5,
        shadow: bool = True,
        shadow_size: float = 0.01,
        hatch: bool = True,
        legend_spacing: float = 0.75,
    ):
        super().__init__()
        self.colormap = ColorScaleItemSetting(label="Colors", current_value=colormap, items=PIE_COLORMAPS)
        self.show_percent = PlainCheckboxResultItemSetting(label="Percents in the legend", current_value=show_percent)
        self.show_counts = PlainCheckboxResultItemSetting(label="Counts in the legend", current_value=show_counts)
        self.shadow = PlainCheckboxResultItemSetting(label="Shadow", current_value=shadow)
        self.hatch = PlainCheckboxResultItemSetting(label="Pattern fill", current_value=hatch)
        self.label_font_size = SliderResultItemSetting(
            label="Legend size", current_value=label_font_size, min_value=6, max_value=60, step=1, by_ratio=True
        )
        self.donut_hole = SliderResultItemSetting(
            label="Donut hole", current_value=donut_hole, min_value=0, max_value=80, step=1, percent_of=1
        )
        self.gap = SliderResultItemSetting(
            label="Slice gap", current_value=gap, min_value=0, max_value=16, step=1, percent_of=1
        )
        self.outline_width = SliderResultItemSetting(
            label="Outline width", current_value=outline_width, min_value=0.0, max_value=5.0, step=0.5
        )
        self.shadow_size = SliderResultItemSetting(
            label="Shadow size", current_value=shadow_size, min_value=0.5, max_value=8, step=0.5, percent_of=1
        )
        self.legend_spacing = SliderResultItemSetting(
            label="Legend spacing", current_value=legend_spacing, min_value=0.1, max_value=2.0, step=0.1
        )
        self.shadow_size.visible_when = self.shadow.get_current_value
        self.shown_settings = [
            self.colormap,
            self.show_percent,
            self.show_counts,
            self.shadow,
            self.hatch,
            self.label_font_size,
            self.donut_hole,
            self.gap,
            self.outline_width,
            self.shadow_size,
            self.legend_spacing,
        ]


# Cyclic colormaps read best on a rose/radar: the hue wraps smoothly around the circle. "hsv" is
# the default the user liked; "Auto" falls back to the theme palette (via the pie helper).
ROSE_COLORMAPS = ["hsv", "twilight", "rainbow", "turbo", "Auto"]


def _rose_colors(colormap: str, n: int, palette) -> list:
    """One color per ray, sampled from the chosen colormap. Cyclic maps are sampled with
    endpoint=False so the first and last rays do not share a colour."""
    if n <= 0:
        return []
    if colormap == "Auto" or colormap not in ROSE_COLORMAPS:
        return _pie_slice_colors(AUTO_SCALE, n, palette)
    cmap = plt.get_cmap(colormap)
    positions = [0.5] if n == 1 else np.linspace(0.0, 1.0, n, endpoint=False)
    return [(*cmap(float(pos))[:3], 1.0) for pos in positions]


ROSE_DECIMALS = ["Off", "0", "1", "2", "3", "4"]


ROSE_SHADE_GROUPS = ["Off", "2", "3", "4", "5", "6", "8", "10"]


class RosePlotConfig(BasePlotConfig):
    def __init__(
        self,
        colormap: str = None,
        show_values: bool = True,
        decimals: str = ROSE_DECIMALS[0],
        value_distance: float = 0.10,
        angular_gap: float = 0.0,
        trim_labels: bool = False,
        shade_groups: str = ROSE_SHADE_GROUPS[0],
        shade_color: Tuple[int, int, int] = (128, 128, 128),
        shade_alpha: int = 40,
    ):
        super().__init__()
        colormap = colormap if colormap is not None else THEME.current.rose_colormap
        self.colormap = ColorScaleItemSetting(label="Colors", current_value=colormap, items=ROSE_COLORMAPS)
        # Print each ray's aggregate value just outside the rim; turn off for a plain rose.
        self.show_values = PlainCheckboxResultItemSetting(label="Show values", current_value=show_values)
        # Round each printed value to this many decimal places; "Off" prints the value in full.
        self.decimals = DropdownResultItemSetting(label="Decimal places", current_value=decimals, items=ROSE_DECIMALS)
        # How far past the rim the value labels sit, as a fraction of the radial span.
        self.value_distance = SliderResultItemSetting(
            label="Value distance", current_value=value_distance, min_value=0, max_value=50, step=5, percent_of=1
        )
        self.angular_gap = SliderResultItemSetting(
            label="Ray gap", current_value=angular_gap, min_value=0, max_value=80, step=5, percent_of=1
        )
        self.trim_labels = PlainCheckboxResultItemSetting(label="Trim long labels", current_value=trim_labels)
        # Shade alternating blocks of N rays (and the matching legend rows) so groups are easy to
        # count. "Off" = no shading; the colour and alpha controls below apply only when it is on.
        self.shade_groups = DropdownResultItemSetting(
            label="Group shading", current_value=shade_groups, items=ROSE_SHADE_GROUPS
        )
        self.shade_color = ColorGridItemSetting(current_color=shade_color, label="Shade color")
        self.shade_alpha = SliderResultItemSetting(
            label="Shade opacity", current_value=shade_alpha, min_value=0, max_value=100, step=5, percent_of=255
        )
        self.decimals.visible_when = self.show_values.get_current_value
        self.value_distance.visible_when = self.show_values.get_current_value
        for setting in (self.shade_color, self.shade_alpha):
            setting.visible_when = lambda: self.shade_groups.get_current_value() != ROSE_SHADE_GROUPS[0]
        self.shown_settings = [
            self.colormap,
            self.show_values,
            self.decimals,
            self.value_distance,
            self.angular_gap,
            self.trim_labels,
            self.shade_groups,
            self.shade_color,
            self.shade_alpha,
        ]


class ScatterPlotConfig(BasePlotConfig):
    def __init__(
        self,
        color: Tuple[int, int, int] = None,
        fill_alpha: int = None,
        line_alpha: int = None,
        marker_shape: str = None,
        point_size: int = None,
        jitter_x: float = 0,
        jitter_y: float = 0,
    ):
        super().__init__()
        theme = THEME.current
        color = color if color is not None else Colors().get_color_list()
        fill_alpha = fill_alpha if fill_alpha is not None else theme.scatter_fill_alpha
        line_alpha = line_alpha if line_alpha is not None else theme.scatter_line_alpha
        marker_shape = marker_shape if marker_shape is not None else theme.marker_shape
        point_size = point_size if point_size is not None else theme.point_size
        self.color: ColorGridItemSetting = ColorGridItemSetting(current_color=color)
        self.fill_alpha: SliderResultItemSetting = SliderResultItemSetting(
            label="Fill opacity", current_value=fill_alpha, min_value=0, max_value=100, step=5, percent_of=255
        )
        self.line_alpha: SliderResultItemSetting = SliderResultItemSetting(
            label="Line opacity", current_value=line_alpha, min_value=0, max_value=100, step=5, percent_of=255
        )
        self.marker_shape = DropdownResultItemSetting(
            label="Point shape", current_value=marker_shape, items=MARKER_SHAPES
        )
        self.point_size: SliderResultItemSetting = SliderResultItemSetting(
            label="Point size", current_value=point_size, min_value=0, max_value=40, step=1
        )
        self.jitter_x: SliderResultItemSetting = SliderResultItemSetting(
            label="Spread points X", current_value=jitter_x, min_value=0, max_value=2, step=0.2
        )
        self.jitter_y: SliderResultItemSetting = SliderResultItemSetting(
            label="Spread points Y", current_value=jitter_y, min_value=0, max_value=2, step=0.2
        )
        self.shown_settings = [
            self.color,
            self.point_size,
            self.marker_shape,
            self.fill_alpha,
            self.line_alpha,
            self.jitter_x,
            self.jitter_y,
        ]


class BarPlotConfig(BasePlotConfig):
    def __init__(self, color: Tuple[int, int, int] = None, fill_alpha: int = None, width_scale: float = None):
        super().__init__()
        theme = THEME.current
        color = color if color is not None else Colors().get_color_list()
        fill_alpha = fill_alpha if fill_alpha is not None else theme.bar_fill_alpha
        width_scale = width_scale if width_scale is not None else 1.0
        self.color: ColorGridItemSetting = ColorGridItemSetting(current_color=color)
        self.fill_alpha: SliderResultItemSetting = SliderResultItemSetting(
            label="Fill opacity", current_value=fill_alpha, min_value=0, max_value=100, step=5, percent_of=255
        )
        self.width_scale: SliderResultItemSetting = SliderResultItemSetting(
            label="Bar width", current_value=width_scale, min_value=10, max_value=150, step=5, percent_of=1
        )
        self.shown_settings = [self.color, self.fill_alpha, self.width_scale]


class BoxPlotConfig(BasePlotConfig):
    def __init__(
        self,
        color: Tuple[int, int, int] = None,
        fill_alpha: int = None,
        jitter_x: float = 0,
        jitter_y: float = 0,
    ):
        super().__init__()
        theme = THEME.current
        color = color if color is not None else Colors().get_color_list()
        fill_alpha = fill_alpha if fill_alpha is not None else theme.box_fill_alpha
        self.color: ColorGridItemSetting = ColorGridItemSetting(current_color=color)
        self.fill_alpha: SliderResultItemSetting = SliderResultItemSetting(
            label="Fill opacity", current_value=fill_alpha, min_value=0, max_value=100, step=5, percent_of=255
        )
        # Jitter spreads overlapping outlier points apart (x within the box, y in data units).
        self.jitter_x: SliderResultItemSetting = SliderResultItemSetting(
            label="Spread outliers X", current_value=jitter_x, min_value=0, max_value=2, step=0.2
        )
        self.jitter_y: SliderResultItemSetting = SliderResultItemSetting(
            label="Spread outliers Y", current_value=jitter_y, min_value=0, max_value=2, step=0.2
        )
        self.shown_settings = [self.color, self.fill_alpha, self.jitter_x, self.jitter_y]


class MeanPointsPlotConfig(BasePlotConfig):
    def __init__(self, color: Tuple[int, int, int] = None):
        super().__init__()
        self.color = ColorGridItemSetting(current_color=color if color is not None else Colors().get_color_list())
        self.mean_size = SliderResultItemSetting(label="Mean size", current_value=7, min_value=0, max_value=40, step=1)
        self.line_width = SliderResultItemSetting(
            label="CI line width", current_value=2, min_value=0, max_value=8, step=0.5
        )
        self.point_size = SliderResultItemSetting(
            label="Point size", current_value=4, min_value=0, max_value=40, step=1
        )
        self.fill_alpha = SliderResultItemSetting(
            label="Point opacity", current_value=51, min_value=0, max_value=100, step=5, percent_of=255
        )
        self.jitter_x = SliderResultItemSetting(
            label="Spread points X", current_value=0.8, min_value=0, max_value=2, step=0.2
        )
        self.jitter_y = SliderResultItemSetting(
            label="Spread points Y", current_value=0.2, min_value=0, max_value=2, step=0.2
        )
        self.shown_settings = [
            self.color, self.mean_size, self.line_width, self.point_size, self.fill_alpha, self.jitter_x,
            self.jitter_y,
        ]  # fmt: skip


class LinePlotConfig(BasePlotConfig):
    def __init__(
        self,
        color: Tuple[int, int, int] = None,
        line_alpha: int = None,
        line_width: int = None,
        line_style: str = None,
    ):
        super().__init__()
        theme = THEME.current
        color = color if color is not None else Colors().get_color_list()
        line_alpha = line_alpha if line_alpha is not None else theme.line_alpha
        line_width = line_width if line_width is not None else theme.line_width
        line_style = line_style if line_style is not None else theme.line_style
        self.color: ColorGridItemSetting = ColorGridItemSetting(current_color=color)
        self.line_alpha: SliderResultItemSetting = SliderResultItemSetting(
            label="Line opacity", current_value=line_alpha, min_value=0, max_value=100, step=5, percent_of=255
        )
        self.line_width: SliderResultItemSetting = SliderResultItemSetting(
            label="Line width", current_value=line_width, min_value=0, max_value=8, step=0.5
        )
        self.line_style = DropdownResultItemSetting(label="Line style", current_value=line_style, items=LINE_STYLES)
        self.shown_settings = [self.color, self.line_width, self.line_style, self.line_alpha]


class BandPlotConfig(BasePlotConfig):
    def __init__(self, color: Tuple[int, int, int] = None, fill_alpha: int = None):
        super().__init__()
        theme = THEME.current
        color = color if color is not None else Colors().get_color_list()
        fill_alpha = fill_alpha if fill_alpha is not None else theme.band_fill_alpha
        self.color: ColorGridItemSetting = ColorGridItemSetting(current_color=color)
        self.fill_alpha: SliderResultItemSetting = SliderResultItemSetting(
            label="Fill opacity", current_value=fill_alpha, min_value=0, max_value=100, step=5, percent_of=255
        )
        self.shown_settings = [self.color, self.fill_alpha]


# Diverging maps first (the default use case: signed correlations/loadings around zero),
# then a couple of sequential options for non-negative matrices.
HEATMAP_COLORMAPS = ["bwr", "RdBu", "coolwarm", "seismic", "PuOr", "viridis", "cividis", "Blues", "Greys"]


class HeatmapPlotConfig(BasePlotConfig):
    def __init__(
        self,
        symmetric_color_scale: bool = True,
        only_significant: bool = False,
        alpha: float = 0.5,
        font_size=10,
        numbered_labels: bool = False,
        trim_labels: bool = True,
        left_align_labels: bool = False,
        colorbar_width: float = 0.15,
        colormap: str = None,
        lower_half_only: bool = False,
    ):
        super().__init__()
        colormap = colormap if colormap is not None else THEME.current.heatmap_colormap
        self.colormap = ColorScaleItemSetting(
            label="Colors",
            current_value=colormap,
            items=HEATMAP_COLORMAPS,
        )
        self.symmetric_color_scale = PlainCheckboxResultItemSetting(
            label="Same range above and below zero",
            current_value=symmetric_color_scale,
        )
        self.only_significant = PlainCheckboxResultItemSetting(
            label="Show significant values only",
            current_value=only_significant,
        )
        # The other half of a correlation matrix says the same.
        self.lower_half_only = PlainCheckboxResultItemSetting(
            label="Show the lower half only",
            current_value=lower_half_only,
        )
        self.numbered_labels = PlainCheckboxResultItemSetting(
            label="Number the labels",
            current_value=numbered_labels,
        )
        self.alpha: SliderResultItemSetting = SliderResultItemSetting(
            label="Color opacity",
            current_value=alpha,
            min_value=0,
            max_value=100,
            step=5,
            percent_of=1,
        )
        self.font_size: SliderResultItemSetting = SliderResultItemSetting(
            label="Number size",
            current_value=font_size,
            min_value=5,
            max_value=60,
            step=1,
            by_ratio=True,
        )
        # Trim long row/column names with an ellipsis.
        self.trim_labels = PlainCheckboxResultItemSetting(
            label="Trim long labels",
            current_value=trim_labels,
        )
        self.left_align_labels = PlainCheckboxResultItemSetting(
            label="Left-align row labels",
            current_value=left_align_labels,
        )
        # Width of the color bar, as a fraction of the plot area.
        self.colorbar_width: SliderResultItemSetting = SliderResultItemSetting(
            label="Color bar width",
            current_value=colorbar_width,
            min_value=2,
            max_value=40,
            step=1,
            percent_of=1,
        )
        # Numbers are never too long.
        self.trim_labels.visible_when = lambda: not self.numbered_labels.get_current_value()
        self.left_align_labels.visible_when = self.trim_labels.visible_when
        self.shown_settings = [
            self.colormap,
            self.symmetric_color_scale,
            self.only_significant,
            self.lower_half_only,
            self.numbered_labels,
            self.trim_labels,
            self.left_align_labels,
            self.alpha,
            self.font_size,
            self.colorbar_width,
        ]


_KEPT_PICTURES = 4

# What belongs to one plot's content rather than its look; copying a style to other plots leaves it alone.
_CONTENT_SETTINGS = {
    "plot_title", "x_axis_title", "y_axis_title", "tilt_x_axis_labels", "numbered_x_labels", "x_min", "x_max", "y_min",
    "y_max", "x_tick_step", "x_tick_reference", "y_tick_step", "y_tick_reference", "only_significant",
    "numbered_labels", "value_names",
}  # fmt: skip

# Theme fields that set a plot setting of the same name, on the figure and on its series.
_FIGURE_THEME_FIELDS = (
    "frame_color", "background_color", "text_color", "background_alpha", "axis_layout", "box_frame", "gridlines",
    "font",
)  # fmt: skip
_SERIES_THEME_FIELDS = {
    "Line": {"line_alpha": "line_alpha", "line_width": "line_width"},  # the style: PlotV2._series_lines
    "Bar": {"fill_alpha": "bar_fill_alpha"},
    "Box": {"fill_alpha": "box_fill_alpha"},
    "Band": {"fill_alpha": "band_fill_alpha"},
    "Scatter": {
        "fill_alpha": "scatter_fill_alpha",
        "line_alpha": "scatter_line_alpha",
        "point_size": "point_size",
        "marker_shape": "marker_shape",
    },
    "Heatmap": {"colormap": "heatmap_colormap"},
    "RosePlot": {"colormap": "rose_colormap"},
}


def _series_theme_fields(item, is_classic) -> dict:
    if isinstance(item, Bar) and item.shows_counts() and not is_classic:
        return {"fill_alpha": "count_bar_fill_alpha"}
    return _SERIES_THEME_FIELDS.get(type(item).__name__, {})


def _copy_setting(source, target):
    """Make `target` look like `source`: the same change from the default, or the default if there is none
    (a default can depend on the plot, e.g. smaller labels when there are many)."""
    if source.is_modified():
        target.set_current_value(source.get_current_value())
    else:
        target.restore_default_value()


class PlotV2(BaseResultElement):
    settings_panel_index = None

    def __init__(
        self,
        items: List[Union[Scatter, Line, Band, Bar, Box, MeanPoints, Heatmap, Dendrogram, ContingencyPlot, Pie]],
        title="Plot Result Element",
        plot_title="Correlation plot",
        x_axis_title="",
        y_axis_title="",
        x_axis_items=None,
        plot_size=None,
        plot_aspect=None,
        x_range: Tuple[float, float] = None,
        y_range: Tuple[float, float] = None,
        tilt_x_axis_labels=None,
        axis_title_font_size=None,
        tick_label_font_size=None,
        legend_font_size=None,
        frame_thickness=None,
        frame_color: Tuple[int, int, int] = None,
        background_color: Tuple[int, int, int] = None,
        text_color: Tuple[int, int, int] = None,
        background_alpha=None,
        axis_layout=None,
        margin=None,
        box_frame=None,
        gridlines=None,
        x_tick_step="",
        x_tick_reference="",
        y_tick_step="",
        y_tick_reference="",
        x_min="",
        x_max="",
        y_min="",
        y_max="",
        numbered_x_labels=False,
        x_axis_tick_labels=None,
        y_axis_tick_labels=None,
        palette=None,
        font=None,
        legend_position=LEGEND_POSITIONS[0],
        bar_numbers=BAR_NUMBERS[0],
        value_names=None,
        spread_outlier_labels=False,
    ):
        super().__init__()
        # Defaults come from the active theme unless explicitly provided (e.g. restored
        # from a saved state). Each setting records the value it is created with as its
        # own default (see _ValueDefaultsMixin), which drives reset and the
        # carry-over-only-if-modified behavior in load_settings_from.
        theme = THEME.current
        plot_size = plot_size if plot_size is not None else theme.plot_size
        if plot_aspect is None:  # many rows (questions) need a taller plot to stay readable
            rows_height = max((_rows_height(item) for item in items or []), default=0)
            plot_aspect = round(min(4.0, max(theme.plot_aspect, rows_height / plot_size)), 1)
        axis_title_font_size = axis_title_font_size if axis_title_font_size is not None else theme.axis_title_font_size
        tick_label_font_size = tick_label_font_size if tick_label_font_size is not None else theme.tick_label_font_size
        legend_font_size = legend_font_size if legend_font_size is not None else theme.legend_font_size
        frame_thickness = frame_thickness if frame_thickness is not None else theme.frame_thickness
        frame_color = frame_color if frame_color is not None else theme.frame_color
        background_color = background_color if background_color is not None else theme.background_color
        text_color = text_color if text_color is not None else theme.text_color
        background_alpha = background_alpha if background_alpha is not None else theme.background_alpha
        axis_layout = axis_layout if axis_layout is not None else theme.axis_layout
        margin = margin if margin is not None else theme.margin
        box_frame = box_frame if box_frame is not None else theme.box_frame
        gridlines = gridlines if gridlines is not None else theme.gridlines
        font = font if font is not None else theme.font

        # The look of the plots of 1.4.0 and earlier, kept in the projects saved with those versions.
        self.is_classic = False
        self.x_range = x_range
        self.y_range = y_range

        self.title: str = title
        self.class_id: str = "PlotV2"
        self.items = items if items else []
        self.x_axis_items = x_axis_items
        self.x_axis_tick_labels = x_axis_tick_labels
        self.y_axis_tick_labels = y_axis_tick_labels
        # Heatmaps have many categorical x labels that overlap horizontally, so default their rotation to
        # 90 degrees (upright), and so do contingency plots whose names do not fit. Other plots default to 0.
        # A saved/user value overrides.
        self._classic_tilt = None  # the default rotation in 1.4.0, where it was another one
        if tilt_x_axis_labels is None:
            if any(isinstance(it, ContingencyPlot) for it in self.items):
                self._classic_tilt = 90
            wide_labels = any(
                isinstance(it, Heatmap)
                or (isinstance(it, ContingencyPlot) and not _bar_names_fit(it, plot_size, tick_label_font_size))
                for it in self.items
            )
            names = x_axis_tick_labels if x_axis_tick_labels is not None else x_axis_items
            names = [str(name) for name in (names if names is not None else [])]
            crowded = len(names) * max(map(len, names), default=0) > 50
            tilt_x_axis_labels = 90 if wide_labels else 45 if crowded else 0
        # Many categories crowd the tick labels (heatmap rows/cols, or a categorical x axis), so
        # shrink the default tick font as the count grows past ~10. A saved/user value still overrides.
        category_counts = [
            max(len(it.df.columns), len(it.df.index) * theme.plot_aspect / plot_aspect)
            for it in self.items
            if isinstance(it, Heatmap)
        ]
        if x_axis_items is not None and len(x_axis_items):
            category_counts.append(len(x_axis_items))
        if x_axis_tick_labels is not None and len(x_axis_tick_labels):
            category_counts.append(len(x_axis_tick_labels))
        if y_axis_tick_labels is not None and len(y_axis_tick_labels):
            category_counts.append(len(y_axis_tick_labels))
        max_categories = max(category_counts) if category_counts else 0
        if max_categories > 10:
            tick_label_font_size = max(6, int(round(tick_label_font_size * 10.0 / max_categories)))
            if any(isinstance(it, Heatmap) for it in self.items):  # the titles stay in proportion to the labels
                axis_title_font_size = max(8, int(round(axis_title_font_size * 10.0 / max_categories)))
        self.plot_title = SingleLineTextResultItemSetting(label="Title", current_value=plot_title)
        self.x_axis_title = SingleLineTextResultItemSetting(label="X title", current_value=x_axis_title)
        self.y_axis_title = SingleLineTextResultItemSetting(label="Y title", current_value=y_axis_title)
        self.tilt_x_axis_labels = SliderResultItemSetting(
            label="Rotate X labels",
            current_value=tilt_x_axis_labels,
            min_value=0,
            max_value=90,
            step=15,
            unit="\N{DEGREE SIGN}",
        )
        # --- Figure-level appearance (applies to every plot type) ---
        self.plot_size = SliderResultItemSetting(
            label="Width, px", current_value=plot_size, min_value=200, max_value=3000, step=25, by_ratio=True
        )
        self.plot_aspect = SliderResultItemSetting(
            label="Height / width", current_value=plot_aspect, min_value=0.2, max_value=4.0, step=0.05, by_ratio=True
        )
        self.axis_title_font_size = SliderResultItemSetting(
            label="Axis title size",
            current_value=axis_title_font_size,
            min_value=6,
            max_value=72,
            step=1,
            by_ratio=True,
        )
        self.tick_label_font_size = SliderResultItemSetting(
            label="Axis label size",
            current_value=tick_label_font_size,
            min_value=6,
            max_value=72,
            step=1,
            by_ratio=True,
        )
        self.legend_font_size = SliderResultItemSetting(
            label="Legend size", current_value=legend_font_size, min_value=6, max_value=72, step=1, by_ratio=True
        )
        self.frame_thickness = SliderResultItemSetting(
            label="Frame width", current_value=frame_thickness, min_value=0, max_value=12, step=0.5
        )
        self.margin = SliderResultItemSetting(
            label="Margin", current_value=margin, min_value=0, max_value=2.0, step=0.05
        )
        self.frame_color = ColorGridItemSetting(current_color=frame_color, label="Frame color")
        self.text_color = ColorGridItemSetting(current_color=text_color, label="Text color")
        self.background_color = ColorGridItemSetting(current_color=background_color, label="Background")
        self.background_alpha = SliderResultItemSetting(
            label="Opacity", current_value=background_alpha, min_value=0, max_value=100, step=5, percent_of=255
        )
        self.axis_layout = DropdownResultItemSetting(
            label="Title position", current_value=axis_layout, items=AXIS_LAYOUTS
        )
        self.box_frame = PlainCheckboxResultItemSetting(label="Frame on all four sides", current_value=box_frame)
        self.gridlines = DropdownResultItemSetting(label="Grid lines", current_value=gridlines, items=GRIDLINES)
        # Per-axis limits and ticks; blank = automatic. "step" sets the spacing between ticks, "reference"
        # anchors one tick on that value. They do nothing on an axis that carries categories.
        self.x_tick_step = SingleLineTextResultItemSetting(label="Step", current_value=x_tick_step)
        self.x_tick_reference = SingleLineTextResultItemSetting(label="Tick at", current_value=x_tick_reference)
        self.y_tick_step = SingleLineTextResultItemSetting(label="Step", current_value=y_tick_step)
        self.y_tick_reference = SingleLineTextResultItemSetting(label="Tick at", current_value=y_tick_reference)
        self.x_min = SingleLineTextResultItemSetting(label="Minimum", current_value=x_min)
        self.x_max = SingleLineTextResultItemSetting(label="Maximum", current_value=x_max)
        self.y_min = SingleLineTextResultItemSetting(label="Minimum", current_value=y_min)
        self.y_max = SingleLineTextResultItemSetting(label="Maximum", current_value=y_max)
        # Replace categorical X labels (category / column / group names) with 1, 2, 3 ... --
        # the same enumerate option the correlation heatmap offers. No effect on numeric axes.
        self.numbered_x_labels = PlainCheckboxResultItemSetting(
            label="Number the X labels", current_value=numbered_x_labels
        )
        self.font = DropdownResultItemSetting(label="Font", current_value=font, items=FONTS)
        self.legend_position = DropdownResultItemSetting(
            label="Legend", current_value=legend_position, items=LEGEND_POSITIONS
        )
        self.spread_outlier_labels = PlainCheckboxResultItemSetting(
            label="Spread outlier labels", current_value=spread_outlier_labels
        )
        self.bar_numbers = DropdownResultItemSetting(
            label="Numbers on bars", current_value=bar_numbers, items=BAR_NUMBERS
        )
        self.value_names = ValueNamesSetting(value_names or {}, self.named_values)
        # The colors that "Auto" scales and contingency plots use; set together with the style preset.
        self.palette = DropdownResultItemSetting(
            label="Palette",
            current_value=palette if palette is not None else THEME.name(),
            items=[theme.value for theme in Themes],
        )

        for item in self.items:
            if hasattr(item.config, "colormap"):
                item.config.colormap.get_palette = self._palette
            if isinstance(item, Heatmap) and len(item.df.columns) > 10 and not item.config.font_size.is_modified():
                number_size = max(4, round(item.config.font_size.get_default_value() * 10 / len(item.df.columns)))
                item.config.font_size.set_default_value(number_size)
                item.config.font_size.restore_default_value()

        self._set_line_styles(theme)
        self._set_relevance()
        self._gc_ignore = []
        self._drawn = {}  # the latest pictures (PNG) by what they were drawn from, see render_qimage

    def _set_relevance(self):
        """Hide the settings that cannot affect this plot, e.g. the axes of a pie chart."""

        def has(*classes):
            return any(isinstance(item, classes) for item in self.items)

        def show_only_if(condition, *settings):
            for setting in settings:
                setting.visible_when = lambda: condition

        has_axes = not has(Pie, RosePlot, MediationDiagram, FactorDiagram)
        numeric = has_axes and not has(Heatmap, ContingencyPlot)
        show_only_if(
            has_axes, self.x_axis_title, self.y_axis_title, self.axis_layout, self.tilt_x_axis_labels, self.box_frame,
            self.gridlines,
        )  # fmt: skip
        show_only_if(has_axes or has(RosePlot), self.axis_title_font_size, self.tick_label_font_size)
        show_only_if(has_axes or has(RosePlot), self.frame_thickness)
        show_only_if(not has(Pie), self.frame_color)
        has_legend = any(getattr(item, "legend_string", "") for item in self.items)
        show_only_if(has_legend, self.legend_position)
        self.legend_font_size.visible_when = lambda: has(RosePlot) or (
            has_legend and self.legend_position.get_current_value() != "None"
        )
        show_only_if(any(getattr(item, "percents", None) is not None for item in self.items), self.bar_numbers)
        show_only_if(any(getattr(item, "outlier_labels", None) for item in self.items), self.spread_outlier_labels)
        show_only_if(bool(self.named_values()), self.value_names)
        show_only_if(self.x_axis_items is not None, self.numbered_x_labels)
        show_only_if(numeric and self.x_axis_items is None, self.x_min, self.x_max)
        show_only_if(numeric, self.y_min, self.y_max)
        show_only_if(
            numeric and self.x_axis_items is None and not self.x_axis_tick_labels,
            self.x_tick_step, self.x_tick_reference,
        )  # fmt: skip
        show_only_if(numeric and not self.y_axis_tick_labels, self.y_tick_step, self.y_tick_reference)
        # A tree has nameless leaves instead of an X axis.
        if has(Dendrogram):
            show_only_if(
                False, self.tilt_x_axis_labels, self.x_min, self.x_max, self.x_tick_step, self.x_tick_reference
            )
        # The look of titles matters once there is one; a rose plot shows its own title in the same font.
        titles = (self.plot_title,) if has(RosePlot) else (self.x_axis_title, self.y_axis_title) if has_axes else ()
        for setting in (self.axis_title_font_size, self.axis_layout) if has_axes else (self.axis_title_font_size,):
            setting.visible_when = lambda: any(title.get_current_value() for title in titles)
        for item in self.items:
            if isinstance(item, Heatmap):
                show_only_if(item.p is not None, item.config.only_significant)
                show_only_if(item.is_symmetric(), item.config.lower_half_only)
                self.box_frame.visible_when = lambda heatmap=item: not heatmap.is_half()
            if isinstance(item, FactorDiagram):
                # The rows of a larger model fill the height of the figure at any spacing.
                rows = sum(len(indicators) for _, indicators in item.factors)
                spacing = item.config.row_spacing
                largest = _DIAGRAM_ROWS_HEIGHT / max(1, rows - 1) / _ROW_SPACING_UNIT
                spacing.max_value = min(spacing.max_value, max(spacing.min_value, math.ceil(largest * 10) / 10))
                show_only_if(rows > 1 and spacing.max_value > spacing.min_value + 0.1, spacing)

    def settings_sections(self):
        """What the settings panel shows. Series drawn for the same group (bars and their line) share a row."""
        groups = {}
        own_sections = []
        for item in self.items:
            if hasattr(item.config, "color"):
                groups.setdefault(item.label, []).append(item.config)
            elif item.config.shown_settings:
                own_sections.append((item.label, item.config.shown_settings))
        sections = []
        if groups:
            rows = [
                SeriesRow(self.value_name(label), configs, is_open=len(groups) == 1)
                for label, configs in groups.items()
            ]
            sections.append(("Colors and lines", rows))
        sections += own_sections
        sections += [
            (
                "Text",
                [
                    self.plot_title, self.x_axis_title, self.y_axis_title, self.value_names, self.axis_layout,
                    self.font, self.axis_title_font_size, self.tick_label_font_size, self.legend_position,
                    self.legend_font_size, self.bar_numbers, self.spread_outlier_labels, self.text_color,
                ],
            ),
            (
                "Axes",
                [
                    XYRow("Minimum", self.x_min, self.y_min, "auto", header=True),
                    XYRow("Maximum", self.x_max, self.y_max, "auto"),
                    XYRow("Step", self.x_tick_step, self.y_tick_step, "auto"),
                    XYRow("Tick at", self.x_tick_reference, self.y_tick_reference, "0"),
                    self.tilt_x_axis_labels, self.numbered_x_labels, self.gridlines,
                ],
            ),
            ("Size", [self.plot_size, self.plot_aspect, self.margin]),
            (
                "Frame and background",
                [
                    self.frame_color, self.frame_thickness, self.box_frame, self.background_color,
                    self.background_alpha,
                ],
            ),
        ]  # fmt: skip
        return sections

    def _series_lines(self) -> list:
        """The lines that show data, not the reference lines, which have a look of their own."""
        return [it for it in self.items if isinstance(it, Line) and getattr(it, "classic_color_index", None) is None]

    def _set_line_styles(self, theme):
        for position, line in enumerate(self._series_lines() if theme.line_styles else []):
            setting = line.config.line_style
            is_modified = setting.is_modified()
            setting.set_default_value(theme.line_style_at(position))
            if not is_modified:
                setting.restore_default_value()

    def series_class_names(self):
        return [type(item).__name__ for item in self.items]

    def _figure_settings(self):
        return {name: value for name, value in self.__dict__.items() if isinstance(value, ItemSetting)}

    def named_settings(self):
        """Every setting by the name it is stored under: those of the figure, then those of each series."""
        settings = self._figure_settings()
        for series, item in zip(series_names(self.series_class_names()), self.items):
            for name, setting in item.config.named_settings().items():
                settings[f"{series}.{name}"] = setting
        return settings

    # ----- names of values -----
    def named_values(self) -> list:
        """Everything the plot shows a name of (answers, groups, columns, factors), as it is in the data."""
        names = []
        if self.x_axis_items is not None:
            names += list(self.x_axis_items)
        for tick_labels in (self.x_axis_tick_labels, self.y_axis_tick_labels):
            names += [label for _, label in tick_labels or []]
        for item in self.items:
            if isinstance(item, Heatmap):
                names += [*item.df.index, *item.df.columns]
            elif isinstance(item, ContingencyPlot):
                names += [*item.contingency_table.columns, *item.contingency_table.index]
            elif isinstance(item, Pie):
                names += item.labels
            elif isinstance(item, RosePlot):
                names += item.names
            elif isinstance(item, MediationDiagram):
                names += [item.x_label, item.m_label, item.y_label]
            elif isinstance(item, FactorDiagram):
                names += [name for name, _ in item.factors]
                names += [indicator for _, indicators in item.factors for indicator, _, _ in indicators]
            elif getattr(item, "legend_string", ""):
                names.append(item.legend_string)
        return list(dict.fromkeys(str(name) for name in names))

    def value_name(self, value, trim=False) -> str:
        """The name the user gave to a value, or its own. Only its own is trimmed."""
        value = str(value)
        return self.value_names.get_current_value().get(value) or (_ellipsize(value) if trim else value)

    # ----- the look of 1.4.0 -----
    def use_classic_look(self):
        """Look as in 1.4.0: reference lines look like data, bars of counts are as light as those of a
        histogram, the names below a contingency plot are upright, the lines of a Grayscale plot are solid, and
        the axis steps are not rounded to 1, 2 or 5."""
        self.is_classic = True
        for line in self._series_lines():
            line.config.line_style.set_default_value(THEME.current.line_style)
            line.config.line_style.restore_default_value()
        if self._classic_tilt is not None:
            self.tilt_x_axis_labels.set_default_value(self._classic_tilt)
            self.tilt_x_axis_labels.restore_default_value()
        for item in self.items:
            if isinstance(item, Bar) and item.shows_counts():
                item.set_default_fill(THEME.current.bar_fill_alpha)
            index = getattr(item, "classic_color_index", None)
            if index is None:
                continue
            classic = LinePlotConfig(color=THEME.current.palette[index]).named_settings()
            for name, setting in item.config.named_settings().items():
                setting.set_default_value(classic[name].get_default_value())
                setting.restore_default_value()

    # ----- fonts -----
    def _title_font(self):
        font = self.font.get_current_value()
        return _TITLE_FONT if font == DEFAULT_FONT else font

    def _drawing_font(self):
        """What the texts without a font of their own are drawn in, while this context is active."""
        font = self.font.get_current_value()
        if font == DEFAULT_FONT:
            return contextlib.nullcontext()
        return plt.rc_context({"font.family": [font, "DejaVu Sans"]})  # the second one has the rare signs

    def _palette(self):
        return plot_theme(Themes(self.palette.get_current_value())).palette

    def apply_theme(self, theme: Themes):
        """Give this plot the look of a style preset. Text sizes stay (presets do not differ in them), and so
        does what the module set itself, such as a gray reference line."""
        new, project = plot_theme(theme), THEME.current
        self.palette.set_current_value(theme.value)
        for name in _FIGURE_THEME_FIELDS:
            getattr(self, name).set_current_value(getattr(new, name))
        for position, line in enumerate(self._series_lines()):
            default = project.line_style if self.is_classic else project.line_style_at(position)
            if line.config.line_style.get_default_value() == default:
                line.config.line_style.set_current_value(new.line_style_at(position))
        for item in self.items:
            for name, field in _series_theme_fields(item, self.is_classic).items():
                setting = getattr(item.config, name)
                if setting.get_default_value() == getattr(project, field):
                    setting.set_current_value(getattr(new, field))
            color = getattr(item.config, "color", None)
            if color is not None and color.get_default_value() in project.palette:
                color.set_current_value(new.palette[project.palette.index(color.get_default_value())])

    def copy_style_from(self, source: "PlotV2"):
        """Take over the look of another plot, but not its titles, axis limits and other content. A series
        follows the source's series of the same kind; with more of them than the source has, the last one."""
        preset = Themes(source.palette.get_current_value())
        self.apply_theme(preset)
        palette, preset_palette = THEME.current.palette, plot_theme(preset).palette
        own_settings = self._figure_settings()
        for name, setting in source._figure_settings().items():
            if name not in _CONTENT_SETTINGS:
                _copy_setting(setting, own_settings[name])
        seen = {}
        source_lines = source._series_lines()
        for item in self.items:
            position = seen[type(item)] = seen.get(type(item), -1) + 1
            sources = [other for other in source.items if type(other) is type(item)]
            if not sources:
                continue
            settings = item.config.named_settings()
            other = sources[min(position, len(sources) - 1)]
            own_fields = _series_theme_fields(item, self.is_classic)
            other_fields = _series_theme_fields(other, source.is_classic)
            for name, setting in other.config.named_settings().items():
                if name in _CONTENT_SETTINGS or (name == "color" and position >= len(sources)):
                    continue
                if name == "color" and settings[name].get_default_value() not in palette:
                    continue
                if name == "color" and setting.get_default_value() in palette:
                    if setting.get_current_value() == preset_palette[palette.index(setting.get_default_value())]:
                        continue  # the source only follows its preset, as this series does by now
                if name == "line_style" and other in source_lines:
                    if setting.get_current_value() == plot_theme(preset).line_style_at(source_lines.index(other)):
                        continue  # the same here
                if own_fields.get(name) != other_fields.get(name):
                    if setting.get_current_value() == getattr(plot_theme(preset), other_fields[name]):
                        continue  # the same here: bars of counts and of a histogram differ in one preset
                _copy_setting(setting, settings[name])

    def __getstate__(self):
        state = self.__dict__.copy()
        state.pop("class_id", None)
        state.pop("_gc_ignore", None)
        state.pop("_drawn", None)
        state["_is_classic"] = state.pop("is_classic")

        # Flatten settings to their current value for pickling, and persist their
        # defaults in parallel so a reloaded project still knows each setting's default.
        setting_defaults = {}
        for k, v in list(state.items()):
            if isinstance(v, ItemSetting):
                setting_defaults[k] = v.get_default_value()
                state[k] = v.get_current_value()
        state["_setting_defaults"] = setting_defaults
        return state

    def __setstate__(self, state):
        setting_defaults = state.pop("_setting_defaults", {})
        is_classic = state.pop("_is_classic", False)
        self.__init__(**state)
        self.is_classic = is_classic
        for k, default in setting_defaults.items():
            setting = getattr(self, k, None)
            if setting is not None and hasattr(setting, "set_default_value"):
                setting.set_default_value(default)

    def load_settings_from(self, plot: "PlotV2"):
        """Carry the user's edits from a previous build onto this freshly-built plot.
        This plot already holds the current theme/module defaults; we only override a
        setting when the cached one was actually changed from its own default. So
        untouched settings adopt the new defaults (e.g. on a theme switch) while the
        user's explicit tweaks are preserved."""
        if plot.is_classic:
            self.use_classic_look()
        settings, old_settings = self.named_settings(), plot.named_settings()
        if plot.palette.is_modified():
            self.apply_theme(Themes(plot.palette.get_current_value()))  # for the series the old plot did not have
            for name in settings.keys() & old_settings.keys():
                settings[name].restore_default_value()
        for name, old_setting in old_settings.items():
            if name in settings and old_setting.is_modified():
                settings[name].set_up_from_other_instance(old_setting)

    def reset_to_defaults(self):
        """Reset every setting to the default it was created with."""
        for setting in self.named_settings().values():
            setting.restore_default_value()

    def _create_rose_figure(self):
        """Render the circular bar (rose) plot on polar axes. Bypasses the cartesian machinery
        below; reuses the shared figure-level settings (size, colours, fonts) so it themes and
        exports like every other plot."""
        item = next(it for it in self.items if isinstance(it, RosePlot))

        face_color = self.background_color.get_current_value()
        bg_alpha = self.background_alpha.get_current_value()
        text_color = rgba_tuple_from_rgb_and_a(self.text_color.get_current_value(), 255)
        face_rgba = rgba_tuple_from_rgb_and_a(face_color, bg_alpha)
        frame_rgba = rgba_tuple_from_rgb_and_a(self.frame_color.get_current_value(), 255)

        fig = plt.figure()
        dpi = fig.get_dpi()
        width = self.plot_size.get_current_value()
        height = width * self.plot_aspect.get_current_value()
        fig.set_size_inches(width / dpi, height / dpi)
        ax = fig.add_subplot(projection="polar")
        fig.patch.set_facecolor(face_rgba)
        ax.set_facecolor(face_rgba)
        ax.set_theta_offset(np.pi / 2)
        ax.set_theta_direction(-1)

        values = np.asarray(item.values, dtype=float)
        n = len(values)
        theta = np.linspace(0.0, 2 * np.pi, n, endpoint=False) if n else np.array([])
        bar_width = (2 * np.pi / n) * (1.0 - item.config.angular_gap.get_current_value()) if n else 1.0
        colors = _rose_colors(item.config.colormap.get_current_value(), n, self._palette())
        heights = np.clip(values - item.scale_min, 0.0, None)
        ax.bar(
            theta,
            heights,
            width=bar_width,
            bottom=item.scale_min,
            color=colors,
            edgecolor=face_rgba,
            linewidth=1.0,
            zorder=0.5,
        )
        tick_fs = self.tick_label_font_size.get_current_value()
        span = item.scale_max - item.scale_min
        show_values = item.config.show_values.get_current_value() and bool(n)
        # Each ray's value is printed just outside the rim. Extend the radial view past that text so
        # it is never clipped; the rings, spokes and frame are drawn manually only out to scale_max,
        # keeping the outer margin clean.
        value_r = item.scale_max + span * item.config.value_distance.get_current_value()
        rmax = (value_r + span * 0.12) if show_values else item.scale_max
        ax.set_ylim(item.scale_min, rmax)

        # Group shading: a faint wedge behind alternating blocks of `group_size` rays, so groups are
        # easy to count. The same blocks are shaded behind the legend rows (below).
        shade_setting = item.config.shade_groups.get_current_value()
        group_size = int(shade_setting) if str(shade_setting).isdigit() else 0
        shade_rgba = rgba_tuple_from_rgb_and_a(
            item.config.shade_color.get_current_value(), item.config.shade_alpha.get_current_value()
        )
        if group_size and n:
            half = np.pi / n
            for g in range(0, n, group_size):
                if (g // group_size) % 2 == 1:
                    arc = np.linspace(theta[g] - half, theta[min(g + group_size - 1, n - 1)] + half, 60)
                    ax.fill_between(arc, item.scale_min, item.scale_max, color=shade_rgba, zorder=0)

        ax.set_xticks(theta)
        ax.set_xticklabels([])
        ax.tick_params(axis="x", length=0)

        locator = MaxNLocator(nbins=5, steps=[1, 2, 2.5, 5, 10])
        ring_values = [
            t
            for t in locator.tick_values(item.scale_min, item.scale_max)
            if item.scale_min < t <= item.scale_max + 1e-9
        ]
        ax.set_yticks(ring_values if ring_values else [item.scale_max])
        ax.set_yticklabels([])
        ax.tick_params(axis="y", length=0)
        ax.grid(False)
        ax.spines["polar"].set_visible(False)

        ring_angles = np.linspace(0.0, 2 * np.pi, 180)
        for ring in ring_values:
            ax.plot(ring_angles, np.full_like(ring_angles, ring), color=frame_rgba, alpha=0.4, linewidth=0.8, zorder=1)
        for angle in theta:
            ax.plot(
                [angle, angle], [item.scale_min, item.scale_max], color=frame_rgba, alpha=0.4, linewidth=0.8, zorder=1
            )
        ax.plot(
            ring_angles,
            np.full_like(ring_angles, item.scale_max),
            color=frame_rgba,
            linewidth=self.frame_thickness.get_current_value(),
            zorder=2,
        )

        # Each ray's aggregate value, printed just outside the rim. "Off" prints the value in full;
        # a chosen count shows exactly that many decimal places (fixed, so 1.3 reads as "1.30").
        if show_values:
            dec = item.config.decimals.get_current_value()
            places = int(dec) if str(dec).isdigit() else None
            for angle, value in zip(theta, values):
                label = f"{value:g}" if places is None else f"{float(value):.{places}f}"
                if "e+" in label:
                    label = f"{float(value):.0f}"
                ax.text(angle, value_r, label, color=text_color, fontsize=tick_fs, ha="center", va="center", zorder=7)

        trim = item.config.trim_labels.get_current_value()
        handles = [
            Patch(
                facecolor=colors[i],
                edgecolor=frame_rgba,
                label=_legend_text(self.value_name(item.names[i], trim)),
            )
            for i in range(n)
        ]
        if handles:
            leg = ax.legend(
                handles=handles,
                fontsize=self.legend_font_size.get_current_value(),
                loc="center left",
                bbox_to_anchor=(1.08, 0.5),
                frameon=True,
            )
            leg.get_frame().set_facecolor(rgba_tuple_from_rgb_and_a(face_color, max(bg_alpha, 200)))
            leg.get_frame().set_edgecolor(frame_rgba)
            for text in leg.get_texts():
                text.set_color(text_color)

        title = self.plot_title.get_current_value()
        if title:
            ax.set_title(title, color=text_color, fontsize=self.axis_title_font_size.get_current_value(), pad=18)

        # Extra pad so the rim beads (drawn outside the axes with clip_on=False) keep a margin.
        fig.tight_layout(pad=1.8)

        # Legend group shading: after tight_layout has finalised the legend's position, shade the
        # same alternating blocks behind the legend rows so they line up with the plot's wedges.
        # Computed here (not before tight_layout, which would move the legend out from under the
        # bands); the legend frame is made transparent so the figure-level bands show through.
        if handles and group_size:
            leg.get_frame().set_facecolor("none")
            fig.canvas.draw()
            renderer = fig.canvas.get_renderer()
            to_fig = fig.transFigure.inverted()
            box = leg.get_window_extent(renderer)
            centers = [sum(t.get_window_extent(renderer).intervaly) / 2.0 for t in leg.get_texts()]
            # Row pitch from all rows; each band spans its group's rows to the midpoints on both sides,
            # so shaded and unshaded blocks tile exactly without gaps or bleed into neighbours.
            pitch = abs(centers[0] - centers[-1]) / max(len(centers) - 1, 1)
            for g in range(0, n, group_size):
                if (g // group_size) % 2 != 1:
                    continue
                grp = centers[g : g + group_size]
                (x0, by0) = to_fig.transform((box.x0, min(grp) - pitch / 2.0))
                (x1, by1) = to_fig.transform((box.x1, max(grp) + pitch / 2.0))
                fig.patches.append(
                    Rectangle(
                        (x0, by0),
                        x1 - x0,
                        by1 - by0,
                        transform=fig.transFigure,
                        facecolor=shade_rgba,
                        edgecolor="none",
                        zorder=0,
                    )
                )
        return fig, ax

    def create_figure(self):
        plt.close("all")
        with self._drawing_font():
            if any(isinstance(it, RosePlot) for it in self.items):
                return self._create_rose_figure()
            return self._create_figure()

    def _create_figure(self):
        fig, ax = plt.subplots()

        face_color = self.background_color.get_current_value()
        bg_alpha = self.background_alpha.get_current_value()
        fig.patch.set_facecolor(rgba_tuple_from_rgb_and_a(face_color, bg_alpha))
        ax.set_facecolor(rgba_tuple_from_rgb_and_a(face_color, bg_alpha))

        dpi = fig.get_dpi()
        width = self.plot_size.get_current_value()
        height = width * self.plot_aspect.get_current_value()
        fig.set_size_inches(width / dpi, height / dpi)
        legend = False
        segment_numbers = []
        outlier_labels = []  # (x, y, text) of each box, to be placed when the size of the axes is known

        for item in self.items:
            if isinstance(item, Scatter):
                np.random.seed(0)

                if item.config.jitter_x.get_current_value() == 0:
                    x_data = item.x
                else:
                    amplitude = (item.x.max() - item.x.min()) * 0.1
                    if amplitude == 0:
                        amplitude = (abs(item.x.max()) + 1) * 0.1
                    x_data = (
                        item.x
                        + item.config.jitter_x.get_current_value() * (np.random.rand(len(item.x)) - 0.5) * amplitude
                    )

                if item.config.jitter_y.get_current_value() == 0:
                    y_data = item.y
                else:
                    amplitude = (item.y.max() - item.y.min()) * 0.1
                    if amplitude == 0:
                        amplitude = (abs(item.y.max()) + 1) * 0.1
                    y_data = (
                        item.y
                        + item.config.jitter_y.get_current_value() * (np.random.rand(len(item.y)) - 0.5) * amplitude
                    )

                line_color = rgba_tuple_from_rgb_and_a(
                    item.config.color.get_current_value(), item.config.line_alpha.get_current_value()
                )
                fill_color = rgba_tuple_from_rgb_and_a(
                    item.config.color.get_current_value(), item.config.fill_alpha.get_current_value()
                )

                if item.legend_string != "":
                    legend = True

                ax.scatter(
                    x_data,
                    y_data,
                    s=item.config.point_size.get_current_value() ** 2,
                    marker=MARKER_SHAPE_TO_MATPLOTLIB[item.config.marker_shape.get_current_value()],
                    edgecolors=line_color,
                    facecolors=fill_color,
                    linewidth=2,
                    label=_legend_text(self.value_name(item.legend_string)) if item.legend_string != "" else None,
                )

            if isinstance(item, Line):
                line_width = item.config.line_width.get_current_value()
                line_color = rgba_tuple_from_rgb_and_a(
                    item.config.color.get_current_value(), item.config.line_alpha.get_current_value()
                )

                if item.legend_string != "":
                    legend = True

                ax.plot(
                    item.x,
                    item.y,
                    color=line_color,
                    linewidth=line_width,
                    # matplotlib cannot dash a line without a width.
                    linestyle=LINE_STYLE_TO_MATPLOTLIB[
                        item.config.line_style.get_current_value() if line_width else "None"
                    ],
                    label=_legend_text(self.value_name(item.legend_string)) if item.legend_string != "" else None,
                    solid_capstyle="round",
                )

            if isinstance(item, Bar):
                fill_color = rgba_tuple_from_rgb_and_a(
                    item.config.color.get_current_value(), item.config.fill_alpha.get_current_value()
                )

                if item.legend_string != "":
                    legend = True

                ax.bar(
                    item.x,
                    item.y,
                    width=item.width * item.config.width_scale.get_current_value(),
                    color=fill_color,
                    linewidth=2,
                    label=_legend_text(self.value_name(item.legend_string)) if item.legend_string != "" else None,
                )

            if isinstance(item, Box):
                line_color = rgba_tuple_from_rgb_and_a(item.config.color.get_current_value(), 255)
                fill_color = rgba_tuple_from_rgb_and_a(
                    item.config.color.get_current_value(), item.config.fill_alpha.get_current_value()
                )
                jitter_x = item.config.jitter_x.get_current_value()
                jitter_y = item.config.jitter_y.get_current_value()
                jitter_on = jitter_x > 0 or jitter_y > 0
                ax.bxp(
                    item.stats,
                    positions=[item.x_value],
                    widths=0.6,
                    patch_artist=True,
                    showfliers=not jitter_on,  # jittered fliers are drawn manually below
                    boxprops={
                        "facecolor": fill_color,
                        "edgecolor": line_color,
                        "linewidth": 1,
                    },
                    whiskerprops={
                        "color": line_color,
                        "linewidth": 2,
                        "solid_capstyle": "butt",
                    },
                    flierprops={
                        "color": line_color,
                        "marker": "o",
                        "markersize": 6,
                        "markerfacecolor": fill_color,
                        "markeredgecolor": line_color,
                        "solid_capstyle": "butt",
                    },
                    medianprops={
                        "color": line_color,
                        "linewidth": 3,
                        "solid_capstyle": "butt",
                    },
                    capprops={
                        "color": line_color,
                        "linewidth": 2,
                    },
                )
                # When jitter is on, draw the outlier points ourselves so overlapping ones spread
                # out (x within the box, y in data units); labels follow the jittered positions.
                flier_positions = {}
                if jitter_on:
                    fliers = np.asarray(item.stats[0].get("fliers", []), dtype=float)
                    if len(fliers):
                        rng = np.random.RandomState(0)
                        stat0 = item.stats[0]
                        y_span = abs(float(stat0.get("whishi", 0.0)) - float(stat0.get("whislo", 0.0))) or 1.0
                        x_offsets = jitter_x * (rng.rand(len(fliers)) - 0.5) * 0.5
                        y_offsets = jitter_y * (rng.rand(len(fliers)) - 0.5) * 0.1 * y_span
                        xs = item.x_value + x_offsets
                        ys = fliers + y_offsets
                        ax.scatter(
                            xs,
                            ys,
                            s=36,
                            marker="o",
                            facecolors=fill_color,
                            edgecolors=line_color,
                            linewidths=1,
                            zorder=3,
                        )
                        for k, flier in enumerate(fliers):  # equal values: one point for each label
                            flier_positions.setdefault(round(float(flier), 9), []).append((xs[k], ys[k]))
                if item.outlier_labels:
                    box_labels = []
                    annotation_color = rgba_tuple_from_rgb_and_a(self.text_color.get_current_value(), 255)
                    for value, text in item.outlier_labels:
                        points = flier_positions.get(round(float(value), 9))
                        px, py = points.pop(0) if points else (item.x_value, value)
                        if self.spread_outlier_labels.get_current_value():
                            box_labels.append((px, py, str(text)))
                            continue
                        ax.annotate(
                            str(text),
                            (px, py),
                            textcoords="offset points",
                            xytext=(7, 0),
                            fontsize=self.tick_label_font_size.get_current_value(),
                            color=annotation_color,
                            va="center",
                        )
                    outlier_labels.append(box_labels)

            if isinstance(item, MeanPoints):
                self._draw_mean_points(ax, item)

            if isinstance(item, Band):
                fill_color = rgba_tuple_from_rgb_and_a(
                    item.config.color.get_current_value(), item.config.fill_alpha.get_current_value()
                )

                ax.fill_between(
                    item.x,
                    item.y1,
                    item.y2,
                    color=fill_color,
                    linewidth=0,
                )

            if isinstance(item, Heatmap):
                # Colorbar text follows the tick/frame color; the values in the cells use the darker text color,
                # as they have to stay readable on saturated cells.
                value_color = rgba_tuple_from_rgb_and_a(self.text_color.get_current_value(), 255)
                tick_color = rgba_tuple_from_rgb_and_a(self.frame_color.get_current_value(), 255)
                is_symmetric = item.config.symmetric_color_scale.get_current_value()
                alpha = item.config.alpha.get_current_value()
                if is_symmetric:
                    vmin = -np.nanmax(np.abs(item.df.values))
                    vmax = np.nanmax(np.abs(item.df.values))
                else:
                    vmin = np.nanmin(item.df.values)
                    vmax = np.nanmax(item.df.values)

                data, p, first_row = item.df, item.p, 0
                is_half = item.is_half()
                if is_half:  # without the diagonal, the first row and the last column are empty
                    first_row = 1
                    data = data.iloc[1:, :-1]
                    p = p.iloc[1:, :-1] if p is not None else None

                def _is_shown(row, column):
                    return not is_half or column <= row

                self._gc_ignore.append(
                    ax.imshow(
                        np.ma.masked_array(
                            data.to_numpy(dtype=float),
                            mask=[[not _is_shown(i, j) for j in range(data.shape[1])] for i in range(data.shape[0])],
                        ),
                        cmap=item.config.colormap.get_current_value(),
                        vmin=vmin,
                        vmax=vmax,
                        interpolation="nearest",
                        alpha=alpha,
                        # Square cells, unless they would make a narrow strip out of a few factors.
                        aspect="auto" if len(data.index) > 2 * len(data.columns) else "equal",
                    )
                )
                # add colorbar (its width is a fraction of the plot area, user-controlled)
                ax.images[0].set_clim(vmin, vmax)
                cbar = fig.colorbar(
                    ax.images[0],
                    ax=ax,
                    orientation="vertical",
                    fraction=item.config.colorbar_width.get_current_value(),
                )
                cbar.ax.tick_params(colors=tick_color)
                # The colors are semi-transparent: over the plot's own background they match the cells.
                cbar.ax.set_facecolor(ax.get_facecolor())

                if item.config.numbered_labels.get_current_value():
                    col_labels = [str(i + 1) for i in range(len(data.columns))]
                    row_labels = [str(i + 1 + first_row) for i in range(len(data.index))]
                else:
                    trim = item.config.trim_labels.get_current_value()
                    col_labels = [self.value_name(name, trim) for name in data.columns]
                    row_labels = [self.value_name(name, trim) for name in data.index]
                # Set ticks/labels on the heatmap axes directly: fig.colorbar above made the
                # colorbar the current axes, so plt.xticks/plt.text would target that instead,
                # leaving the main axes on imshow's thinned default ticks (not one per category).
                ax.set_xticks(range(len(data.columns)))
                ax.set_xticklabels(col_labels)
                ax.set_yticks(range(len(data.index)))
                ax.set_yticklabels(row_labels)

                # Adding annotations
                for i in range(len(data.index)):
                    for j in range(len(data.columns)):
                        if _is_shown(i, j) and (
                            p is None or p.iloc[i, j] < 0.05 or not item.config.only_significant.get_current_value()
                        ):
                            text = format_r_apa(data.iloc[i, j])  # + get_stars(item.p.iloc[i, j])

                            self._gc_ignore.append(
                                ax.text(
                                    j,
                                    i,
                                    text,
                                    ha="center",
                                    va="center",
                                    color=value_color,
                                    fontsize=item.config.font_size.get_current_value(),
                                )
                            )

            if isinstance(item, Dendrogram):
                from scipy.cluster.hierarchy import dendrogram as _scipy_dendrogram

                link_color = "#%02x%02x%02x" % tuple(int(c) for c in self.frame_color.get_current_value())
                _scipy_dendrogram(
                    item.linkage_matrix,
                    ax=ax,
                    no_labels=True,
                    color_threshold=0,
                    above_threshold_color=link_color,
                )

            if isinstance(item, ContingencyPlot):
                contingency_table = item.contingency_table
                total_number = contingency_table.sum().sum()
                # Create a 100% stacked bar chart
                data_pct = contingency_table / contingency_table.sum() * 100
                totals_frac = contingency_table.sum(axis=1) / total_number * 100
                bar_widths = contingency_table.sum() / total_number
                positions_non_centered = (bar_widths.cumsum() + bar_widths.cumsum().shift(1, fill_value=0)) / 2
                positions = [bar_width - bar_widths.iloc[0] / 2 for bar_width in positions_non_centered]
                show_percents = item.config.show_percents.get_current_value()
                colors = _pie_slice_colors(AUTO_SCALE, len(data_pct), self._palette())

                # Plot the stacked bar chart accounting for widths of each bar
                for j, col in enumerate(data_pct.columns):
                    bottom = 0
                    for i, row in enumerate(data_pct.index):
                        ax.bar(
                            positions[j],
                            data_pct.iloc[i, j],
                            bottom=bottom,
                            color=colors[i],
                            align="center",
                            edgecolor="white",
                            width=bar_widths[col],
                            label=col if i == 0 else None,  # Only label the first bar
                        )
                        if show_percents:
                            number = ax.text(
                                positions[j],
                                bottom + data_pct.iloc[i, j] / 2,
                                f"{data_pct.iloc[i, j]:.0f}%",
                                ha="center",
                                va="center",
                                color=_readable_on(colors[i]),
                                fontsize=0.85 * self.tick_label_font_size.get_current_value(),
                            )
                            segment_numbers.append((number, bar_widths[col], data_pct.iloc[i, j]))
                        bottom += data_pct.iloc[i, j]
                numbered = item.config.numbered_labels.get_current_value()
                # Set the x-ticks to the positions of the bars
                ax.set_xticks(positions)
                if numbered:
                    ax.set_xticklabels([str(i + 1) for i in range(len(data_pct.columns))])
                else:
                    ax.set_xticklabels([self.value_name(name, trim=True) for name in data_pct.columns])

                ax.set_ylim(0, 100)
                ax.set_xlim(-bar_widths.iloc[0] / 2, positions[-1] + bar_widths.iloc[-1] / 2)

                divider = make_axes_locatable(ax)
                ax2 = divider.append_axes("right", size="5%", pad=0.1)

                ax2.set_anchor("S")
                bottom = 0
                midpoints = []
                for frac, c in zip(totals_frac, colors):
                    ax2.bar(0, frac, bottom=bottom, color=c, edgecolor="white", width=0.1)
                    midpoints.append(bottom + frac / 2)
                    bottom += frac
                # Clean up
                ax2.set_xlim(-0.05, 0.05)
                ax2.set_xticks([])
                ax2.set_ylim(0, 100)
                # place one tick per segment, at its midpoint
                ax2.set_yticks(midpoints)
                if numbered:
                    ax2.set_yticklabels([str(i + 1) for i in range(len(contingency_table.index))])
                else:
                    ax2.set_yticklabels([self.value_name(name, trim=True) for name in contingency_table.index])
                # y ticks on the right
                ax2.yaxis.tick_right()
                ax2.tick_params(
                    axis="y",
                    labelsize=self.tick_label_font_size.get_current_value(),
                    labelcolor=rgba_tuple_from_rgb_and_a(self.text_color.get_current_value(), 255),
                    color=rgba_tuple_from_rgb_and_a(self.frame_color.get_current_value(), 255),
                )
                ax2.spines["left"].set_visible(False)
                ax2.spines["right"].set_color("gray")
                ax2.spines["top"].set_visible(False)
                ax2.spines["bottom"].set_visible(False)

            if isinstance(item, Pie):
                cfg = item.config
                bg = self.background_color.get_current_value()
                slice_colors = _pie_slice_colors(cfg.colormap.get_current_value(), len(item.values), self._palette())
                label_size = cfg.label_font_size.get_current_value()
                show_percent = cfg.show_percent.get_current_value()
                show_counts = cfg.show_counts.get_current_value()
                hole = cfg.donut_hole.get_current_value()
                gap = getattr(cfg, "gap", None)
                gap = gap.get_current_value() if gap is not None else 0.08
                outline_width = getattr(cfg, "outline_width", None)
                outline_width = outline_width.get_current_value() if outline_width is not None else 1.5
                shadow = getattr(cfg, "shadow", None)
                shadow = shadow.get_current_value() if shadow is not None else True
                shadow_size = getattr(cfg, "shadow_size", None)
                shadow_size = shadow_size.get_current_value() if shadow_size is not None else 0.01
                hatch = getattr(cfg, "hatch", None)
                hatch = hatch.get_current_value() if hatch is not None else True
                legend_spacing = getattr(cfg, "legend_spacing", None)
                legend_spacing = legend_spacing.get_current_value() if legend_spacing is not None else 0.75
                total = float(sum(item.values))

                def _legend_label(label, value):
                    parts = []
                    if show_percent:
                        parts.append(f"{value / total * 100:.1f}%" if total > 0 else "0.0%")
                    if show_counts:
                        parts.append(f"({int(value)})")
                    return f"{' '.join(parts)}  {label}" if parts else _legend_text(label)

                pie_labels = [self.value_name(name) for name in item.labels]

                wedge_props = {
                    "edgecolor": rgba_tuple_from_rgb_and_a(bg, 255),
                    "linewidth": outline_width,
                }
                if hole > 0:
                    wedge_props["width"] = 1 - hole
                pie_kwargs = {
                    "labels": None,
                    "colors": slice_colors,
                    "autopct": None,
                    "startangle": 90,
                    "counterclock": False,
                    "explode": [gap] * len(item.values) if gap > 0 else None,
                    "wedgeprops": wedge_props,
                    "shadow": {"ox": -shadow_size, "oy": -shadow_size} if shadow else False,
                }
                hatches = ["/", "\\", ".", "x", "-", "+", "o", "O", "*"]
                if hatch:
                    pie_kwargs["hatch"] = [hatches[i % len(hatches)] for i in range(len(item.values))]
                pie_result = ax.pie(item.values, **pie_kwargs)
                if hatch:
                    for idx, wedge in enumerate(pie_result[0]):
                        wedge.set_hatch(hatches[idx % len(hatches)])
                handles = []
                for idx, color in enumerate(slice_colors):
                    patch = Patch(
                        facecolor=color,
                        edgecolor=rgba_tuple_from_rgb_and_a(bg, 255),
                        linewidth=max(outline_width, 1.5),
                        hatch=hatches[idx % len(hatches)] if hatch else None,
                    )
                    handles.append(patch)
                pie_legend = ax.legend(
                    handles,
                    [_legend_label(label, value) for label, value in zip(pie_labels, item.values)],
                    loc="center left",
                    bbox_to_anchor=(1.0, 0.5),
                    frameon=False,
                    prop={
                        "family": _LEGEND_FONT if self.font.get_current_value() == DEFAULT_FONT else self._title_font(),
                        "size": label_size,
                    },
                    handlelength=1.8,
                    handleheight=1.8,
                    labelspacing=legend_spacing,
                )
                # Draw the legend text in the configured font color (the same text-color setting
                # used for the rest of the plot; defaults to white on the Dark theme).
                pie_legend_color = rgba_tuple_from_rgb_and_a(self.text_color.get_current_value(), 255)
                for text in pie_legend.get_texts():
                    text.set_color(pie_legend_color)
                ax.set_aspect("equal")
                ax.axis("off")  # a pie needs no axes/frame

            if isinstance(item, MediationDiagram):
                self._draw_mediation_diagram(ax, item)

            if isinstance(item, FactorDiagram):
                self._draw_factor_diagram(ax, item)

        # frame (spines + ticks): user-configurable color and thickness
        frame_color = rgba_tuple_from_rgb_and_a(self.frame_color.get_current_value(), 255)
        # Text color (tick labels, axis titles, legend) -- a separate, themed setting so it
        # can be white on the Dark plot theme without recoloring the frame/ticks.
        text_color = rgba_tuple_from_rgb_and_a(self.text_color.get_current_value(), 255)
        frame_thickness = self.frame_thickness.get_current_value()
        ax.tick_params(
            axis="both",
            which="major",
            labelsize=self.tick_label_font_size.get_current_value(),
            color=frame_color,
            labelcolor=text_color,
            width=frame_thickness,
        )
        for side in ("top", "right", "left", "bottom"):
            ax.spines[side].set_color(frame_color)
            ax.spines[side].set_linewidth(frame_thickness)
        # Nothing is drawn in the upper right corner of half a heatmap, so it needs no frame either.
        is_half_heatmap = any(isinstance(item, Heatmap) and item.is_half() for item in self.items)
        if not self.box_frame.get_current_value() or is_half_heatmap:
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)

        # gridlines (behind the data)
        grid_mode = self.gridlines.get_current_value()
        if grid_mode != "None":
            grid_axis = {"Both": "both", "Horizontal": "y", "Vertical": "x"}.get(grid_mode, "both")
            ax.set_axisbelow(True)
            ax.grid(True, axis=grid_axis, color=frame_color, alpha=0.35, linewidth=max(0.5, frame_thickness * 0.6))

        if self.x_axis_items is not None:
            ax.set_xticks(range(len(self.x_axis_items)))
            if self.numbered_x_labels.get_current_value():
                ax.set_xticklabels([str(i + 1) for i in range(len(self.x_axis_items))])
            else:
                ax.set_xticklabels([self.value_name(name, trim=True) for name in self.x_axis_items])
        elif self.x_axis_tick_labels:
            ticks, labels = zip(*self.x_axis_tick_labels)
            ax.set_xticks(ticks)
            ax.set_xticklabels([self.value_name(name, trim=True) for name in labels])

        if self.y_axis_tick_labels:
            ticks, labels = zip(*self.y_axis_tick_labels)
            ax.set_yticks(ticks)
            ax.set_yticklabels([self.value_name(name, trim=True) for name in labels])

        rotation = self.tilt_x_axis_labels.current_value
        ax.tick_params(axis="x", rotation=rotation)
        if 0 < rotation < 90:  # a slanted label ends at its own tick, not under the next one
            for label in ax.get_xticklabels():
                label.set(ha="right", rotation_mode="anchor")

        # axis titles -- placement follows the chosen layout (titles can be long). A title still at
        # its default (usually a column name) is trimmed with an ellipsis; an edited one is kept full.
        x_title = self.x_axis_title.get_current_value()
        y_title = self.y_axis_title.get_current_value()
        if not self.x_axis_title.is_modified():
            x_title = _ellipsize(x_title, _MAX_AXIS_TITLE_CHARS)
        if not self.y_axis_title.is_modified():
            y_title = _ellipsize(y_title, _MAX_AXIS_TITLE_CHARS)
        layout = self.axis_layout.get_current_value()
        if layout == "Edges":
            ax.set_xlabel(x_title, loc="right")
            ax.set_ylabel(y_title, loc="top")
        elif layout == "Flat Y":
            ax.set_xlabel(x_title, loc="right")
            # Horizontal y-title above the axis; precise left/top position is set after
            # tight_layout (so it can align to the left of the y tick labels).
            ax.set_ylabel(y_title, rotation=0, ha="left", va="bottom")
        else:  # Centered
            ax.set_xlabel(x_title)
            ax.set_ylabel(y_title)

        # Axis titles use the configurable text color (defaults to black; white on Dark).
        font_size = self.axis_title_font_size.get_current_value()
        for axis_label in (ax.xaxis.label, ax.yaxis.label):
            axis_label.set_fontsize(font_size)
            axis_label.set_fontname(self._title_font())
            axis_label.set_color(text_color)

        bar_numbers = self._draw_bar_numbers(ax, text_color)

        # set axis ranges
        if self.x_range is not None:
            ax.set_xlim(*self.x_range)
        if self.y_range is not None:
            ax.set_ylim(*self.y_range)

        # user axis limits override the auto / programmatic range; a blank bound is left as-is.
        # Skipped on the x-axis when it carries categorical labels, like the tick fields.
        if self.x_axis_items is None:
            self._apply_axis_limits(ax, "x")
        self._apply_axis_limits(ax, "y")

        # Custom numeric ticks (step + reference). Applied after limits are known. Heatmaps and
        # contingency plots label both axes with categories (one tick per label = step 1) and set
        # those ticks themselves, so the numeric default must not run on them; likewise a
        # categorical x carrying labels.
        categorical_axes = any(isinstance(it, (Heatmap, ContingencyPlot)) for it in self.items)
        if not categorical_axes:
            if self.x_axis_items is None and not self.x_axis_tick_labels:
                self._apply_axis_ticks(ax, "x")
            if not self.y_axis_tick_labels:
                self._apply_axis_ticks(ax, "y")

        if legend and self.legend_position.get_current_value() != "None":
            leg = self._add_legend(ax, has_title_above=layout == "Flat Y" and bool(y_title))
            # Legend follows the background so it stays readable on dark themes.
            leg.get_frame().set_facecolor(rgba_tuple_from_rgb_and_a(face_color, max(bg_alpha, 200)))
            leg.get_frame().set_edgecolor(frame_color)
            for text in leg.get_texts():
                text.set_color(text_color)

        # Path diagrams set their own figure size and draw with the axes off; tight_layout would
        # re-fit the overflowing node labels non-monotonically (it made the horizontal-distance
        # slider jump around), so skip it for them and let bbox_inches="tight" crop at save time.
        is_diagram = any(isinstance(it, (MediationDiagram, FactorDiagram)) for it in self.items)
        if any(
            isinstance(it, Heatmap)
            and it.config.left_align_labels.get_current_value()
            and not it.config.numbered_labels.get_current_value()
            for it in self.items
        ):
            self._left_align_row_labels(fig, ax)
        if not is_diagram:
            fig.tight_layout()
        for box_labels in outlier_labels:
            self._draw_spread_labels(ax, box_labels, text_color)
        self._fit_bar_numbers(ax, bar_numbers)
        self._hide_numbers_that_do_not_fit(ax, segment_numbers)

        if layout == "Flat Y":
            self._place_flat_ylabel(fig, ax)

        return fig, ax

    def _draw_spread_labels(self, ax, labels, color):
        """Outlier numbers that do not cover each other: moved up or down, into more columns when one is not
        enough, and joined to their points by a thin line. In points, so that they fit any resolution."""
        if not labels:
            return
        size = self.tick_label_font_size.get_current_value()
        gap, to_points = 1.2 * size, 72 / ax.figure.get_dpi()
        heights = ax.transData.transform([(x, y) for x, y, _ in labels])[:, 1] * to_points
        low, high = ax.bbox.y0 * to_points + gap / 2, ax.bbox.y1 * to_points - gap / 2
        order = sorted(range(len(labels)), key=lambda i: heights[i])
        n_columns = math.ceil(len(labels) / max(1, int((high - low) / gap) + 1))
        x_offset = 12
        for column in range(n_columns):
            members = order[column::n_columns]
            for i, height in zip(members, _spaced([heights[i] for i in members], gap, low, high)):
                x, y, text = labels[i]
                shift = height - heights[i]
                is_moved = column > 0 or abs(shift) > gap / 4
                ax.annotate(
                    text,
                    (x, y),
                    textcoords="offset points",
                    xytext=(x_offset, shift),
                    fontsize=size,
                    color=color,
                    va="center",
                    arrowprops=(
                        dict(arrowstyle="-", color=color, alpha=0.5, lw=0.6, relpos=(0, 0.5), shrinkA=1, shrinkB=4)
                        if is_moved
                        else None
                    ),
                )
            x_offset += 0.62 * size * max(len(labels[i][2]) for i in members) + 8

    def _add_legend(self, ax, has_title_above):
        size = self.legend_font_size.get_current_value()
        position = self.legend_position.get_current_value()
        if position == "Right":
            return ax.legend(fontsize=size, loc="upper left", bbox_to_anchor=(1.02, 1), borderaxespad=0, frameon=False)
        if position != "Above":
            return ax.legend(fontsize=size)
        bottom = 1.02
        if has_title_above:
            title_height = 1.5 * self.axis_title_font_size.get_current_value() * ax.figure.get_dpi() / 72
            bottom = 1.05 + title_height / ax.bbox.height
        # In one row if it is not wider than the plot, otherwise in as many as it takes.
        for columns in range(len(ax.get_legend_handles_labels()[0]), 0, -1):
            legend = ax.legend(
                fontsize=size,
                loc="lower center",
                bbox_to_anchor=(0.5, bottom),
                borderaxespad=0,
                frameon=False,
                ncol=columns,
            )
            if legend.get_window_extent(ax.figure.canvas.get_renderer()).width <= ax.bbox.width:
                break
        return legend

    # ----- numbers on bars -----
    def _draw_bar_numbers(self, ax, color) -> list:
        """Counts and percents above the bars that have both; returns (text, bar width) pairs."""
        mode = self.bar_numbers.get_current_value()
        bars = [item for item in self.items if isinstance(item, Bar) and item.percents is not None]
        if mode == "None" or not bars:
            return []
        size = 0.85 * self.tick_label_font_size.get_current_value()
        numbers = []
        for item in bars:
            for x, count, percent in zip(item.x, item.y, item.percents):
                if not np.isfinite(count):
                    continue
                count_text, percent_text = f"{count:.0f}", f"{percent:.0f}%"
                text = {"Counts": count_text, "Percents": percent_text}.get(mode, f"{count_text}\n({percent_text})")
                number = ax.annotate(
                    text,
                    (x, count),
                    textcoords="offset points",
                    xytext=(0, 3),
                    ha="center",
                    va="bottom",
                    fontsize=size,
                    color=color,
                    linespacing=1.05,
                )
                numbers.append((number, item.width))
        lines = 2 if mode == "Both" else 1
        room = (1.3 * size * lines + 6) * ax.figure.get_dpi() / 72  # above the highest bar, in px
        highest = max((float(np.nanmax(np.asarray(item.y, dtype=float))) for item in bars), default=0)
        if highest > 0:
            ax.set_ylim(top=highest * ax.bbox.height / max(ax.bbox.height - room, 0.3 * ax.bbox.height))
        return numbers

    @staticmethod
    def _fit_bar_numbers(ax, numbers):
        """Make the numbers small enough to stand side by side, all of one size."""
        if not numbers:
            return
        renderer = ax.figure.canvas.get_renderer()
        pixels = ax.transData.transform([(0, 0), (1, 0)])
        pixels_per_unit = pixels[1][0] - pixels[0][0]
        share = min(
            1.15 * width * pixels_per_unit / number.get_window_extent(renderer).width for number, width in numbers
        )
        if share < 1:
            size = max(5, numbers[0][0].get_fontsize() * share)
            for number, _ in numbers:
                number.set_fontsize(size)

    @staticmethod
    def _hide_numbers_that_do_not_fit(ax, numbers):
        renderer = ax.figure.canvas.get_renderer()
        for number, width, height in numbers:
            corners = ax.transData.transform([(0, 0), (width, height)])
            box = number.get_window_extent(renderer)
            fits = box.width < corners[1][0] - corners[0][0] and box.height < corners[1][1] - corners[0][1]
            number.set_visible(bool(fits))

    @staticmethod
    def _left_align_row_labels(fig, ax):
        """Start all row labels at the same place: as far from the axis as the longest one needs."""
        renderer = fig.canvas.get_renderer()
        labels = ax.get_yticklabels()
        longest = max(label.get_window_extent(renderer).width for label in labels)
        ax.tick_params(axis="y", pad=plt.rcParams["ytick.major.pad"] + longest * 72 / fig.get_dpi())
        for label in labels:
            label.set_horizontalalignment("left")

    def _numbering_caption(self) -> str:
        """Legend text for any active "number the variables" option, e.g. ``1 = Age; 2 = Sex``.
        Covers the categorical x-axis and heatmap rows/columns; returns "" when no
        numbering is switched on."""

        def _mapping(names) -> str:
            return "; ".join(f"{i + 1} = {self.value_name(name)}" for i, name in enumerate(names))

        parts = []
        if self.x_axis_items is not None and self.numbered_x_labels.get_current_value():
            parts.append(_mapping(self.x_axis_items))
        for item in self.items:
            numbered = getattr(getattr(item, "config", None), "numbered_labels", None)
            if numbered is None or not numbered.get_current_value():
                continue
            if isinstance(item, Heatmap):
                cols = list(item.df.columns)
                rows = list(item.df.index)
                parts.append(_mapping(cols))
                if rows != cols:
                    parts.append("rows: " + _mapping(rows))
            elif isinstance(item, ContingencyPlot):
                parts.append(_mapping(item.contingency_table.columns))
                parts.append("rows: " + _mapping(item.contingency_table.index))
        return "   |   ".join(parts)

    def display_title(self) -> str:
        """The plot's title as shown in its header label; when a "number the variables" option is
        on, the number->name mapping is appended (e.g. ``Factor loadings: 1 = Age; 2 = Sex``)."""
        title = self.plot_title.get_current_value()
        mapping = self._numbering_caption()
        if mapping:
            return f"{title}: {mapping}" if title else mapping
        return title

    # ----- Bespoke path diagrams (mediation / factor structure) -----
    def _diagram_colors(self):
        edge = rgba_tuple_from_rgb_and_a(self.frame_color.get_current_value(), 255)
        text = rgba_tuple_from_rgb_and_a(self.text_color.get_current_value(), 255)
        face = rgba_tuple_from_rgb_and_a(self.background_color.get_current_value(), 255)
        return edge, text, face

    def _draw_node(self, ax, xy, label, edge, text, face, font_size, ha="center"):
        """Draw a name in a box; returns the box in display coordinates, for the arrows that end at it."""
        node = ax.text(
            xy[0],
            xy[1],
            label,
            ha=ha,
            va="center",
            color=text,
            fontsize=font_size,
            fontname=self._title_font(),
            bbox=dict(boxstyle="round,pad=0.4", facecolor=face, edgecolor=edge, linewidth=1.2),
            zorder=3,
        )
        points = ax.figure.get_dpi() / 72.0
        return node.get_window_extent(ax.figure.canvas.get_renderer()).padded((0.4 * font_size + 1.5) * points)

    @staticmethod
    def _outside_boxes(ax, x, y, start_box, end_box):
        """The part of a line between the two boxes it connects, so that its arrowhead is not hidden."""
        points = ax.transData.transform(np.column_stack([x, y]))
        outside_start, outside_end = (
            np.flatnonzero([not box.contains(*point) for point in points]) for box in (start_box, end_box)
        )
        if not len(outside_start) or not len(outside_end) or outside_end[-1] - outside_start[0] < 2:
            return x, y  # the boxes overlap
        first, last = outside_start[0], outside_end[-1] + 1
        return x[first:last], y[first:last]

    def _draw_edge(
        self,
        ax,
        start,
        end,
        label,
        edge,
        text,
        face,
        font_size,
        curve=0.0,
        directed=True,
        linewidth=1.6,
        linestyle="-",
        gap=20,
        boxes=None,
    ):
        """`boxes`: those of the two nodes; the line then runs from one to the other instead of leaving `gap`."""
        if curve or boxes:
            # Draw the arc ourselves as a quadratic Bezier in DATA space (control point matches
            # matplotlib's arc3: C = midpoint + rad*(dy, -dx)). Because it lives in data space, the
            # label sits exactly on it -- B(0.5) = 1/4 P0 + 1/2 C + 1/4 P2 -- regardless of the axes aspect.
            dx, dy = end[0] - start[0], end[1] - start[1]
            mx, my = (start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0
            cx, cy = mx + curve * dy, my - curve * dx
            t = np.linspace(0.0, 1.0, 400)
            bx = (1 - t) ** 2 * start[0] + 2 * (1 - t) * t * cx + t**2 * end[0]
            by = (1 - t) ** 2 * start[1] + 2 * (1 - t) * t * cy + t**2 * end[1]
            if boxes:
                bx, by = self._outside_boxes(ax, bx, by, *boxes)
            ax.plot(bx, by, color=edge, linewidth=linewidth, linestyle=linestyle, solid_capstyle="butt", zorder=1)
            if directed:
                ax.annotate(
                    "",
                    xy=(bx[-1], by[-1]),
                    xytext=(bx[-3], by[-3]),
                    arrowprops=dict(arrowstyle="-|>", color=edge, lw=linewidth, shrinkA=0, shrinkB=0),
                    zorder=1,
                )
            label_x = 0.25 * start[0] + 0.5 * cx + 0.25 * end[0]
            label_y = 0.25 * start[1] + 0.5 * cy + 0.25 * end[1]
        else:
            ax.annotate(
                "",
                xy=end,
                xytext=start,
                arrowprops=dict(
                    arrowstyle="-|>" if directed else "-",
                    color=edge,
                    lw=linewidth,
                    linestyle=linestyle,
                    shrinkA=gap,
                    shrinkB=gap,
                ),
                zorder=1,
            )
            label_x, label_y = (start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0

        if label:
            ax.text(
                label_x,
                label_y,
                label,
                ha="center",
                va="center",
                color=text,
                fontsize=font_size,
                fontname=self._title_font(),
                bbox=dict(boxstyle="round,pad=0.15", facecolor=face, edgecolor="none"),
                zorder=2,
            )

    def _draw_mediation_diagram(self, ax, item):
        edge, text, face = self._diagram_colors()
        node_font_size = getattr(item.config, "node_font_size", item.config.label_font_size)
        fs = node_font_size.get_current_value()  # node (name) labels
        label_fs = item.config.label_font_size.get_current_value()  # edge (coefficient) labels
        arrow_color = rgba_tuple_from_rgb_and_a(item.config.arrow_color.get_current_value(), 255)
        s = item.config.spread.get_current_value()  # widens the triangle horizontally
        x_node, m_node, y_node = (0.0, 0.0), (s, 0.9), (2.0 * s, 0.0)
        ax.set_xlim(-0.6, 2.0 * s + 0.6)
        ax.set_ylim(-0.4, 1.6)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.apply_aspect()  # the scale has to be final: the arrows are fitted between the boxes
        x_box, m_box, y_box = (
            self._draw_node(
                ax,
                xy,
                textwrap.fill(self.value_name(name), 18, max_lines=3, placeholder=ELLIPSIS),
                edge,
                text,
                face,
                fs,
            )
            for xy, name in [(x_node, item.x_label), (m_node, item.m_label), (y_node, item.y_label)]
        )
        for start, end, label, boxes in [
            (x_node, m_node, item.a, (x_box, m_box)),
            (m_node, y_node, item.b, (m_box, y_box)),
            (x_node, y_node, item.c_direct, (x_box, y_box)),
        ]:
            self._draw_edge(ax, start, end, label, arrow_color, text, face, label_fs, boxes=boxes)
        if item.indirect:
            ax.text(
                s,
                1.35,
                item.indirect,
                ha="center",
                va="center",
                color=text,
                fontsize=label_fs,
                fontname=self._title_font(),
                zorder=3,
            )

    def _draw_factor_diagram(self, ax, item):
        edge, text, face = self._diagram_colors()
        fs = item.config.node_font_size.get_current_value()
        # Distance from a node's anchor (the edge of its text) to the outside of its box, in points:
        # arrows run from box to box, so each one visibly ends at its own indicator.
        gap = 0.4 * fs + 2
        row_spacing = item.config.row_spacing.get_current_value()
        h_distance = item.config.column_gap.get_current_value()  # indicator column position (data units)
        proportional = item.config.proportional_arrows.get_current_value()
        arrow_color = rgba_tuple_from_rgb_and_a(item.config.arrow_color.get_current_value(), 255)
        label_fs = item.config.label_font_size.get_current_value()
        curve_strength = item.config.curve_strength.get_current_value()

        # Layout inside a FIXED coordinate frame [0, FRAME] x [0, FRAME]. The figure's physical size
        # is set from Plot Size x Aspect below, and the spacing sliders only move items *within* this
        # frame. "Horizontal distance" sets how far the indicator column sits from the factor column;
        # "Vertical spacing" sets the per-row gap, clamped so all rows fit the frame height.
        FRAME = _DIAGRAM_FRAME
        LEFT_LABEL_ROOM = 2.6  # room for factor labels (drawn ha=right)
        RIGHT_LABEL_ROOM = 2.6  # room for indicator labels (drawn ha=left)
        # Figure size is fixed by Plot Size (width, in pixels) and Aspect (height / width). Set before
        # drawing, because the arrows between factors are fitted to their boxes.
        width_in = self.plot_size.get_current_value() / ax.figure.get_dpi()
        ax.figure.set_size_inches(width_in, max(1.0, width_in * self.plot_aspect.get_current_value()))
        ax.set_position([0.0, 0.0, 1.0, 1.0])
        ax.set_xlim(0.0, FRAME)
        ax.set_ylim(0.0, FRAME)
        ax.set_aspect("auto")
        ax.axis("off")
        rows = [(fname, ind, load, value) for fname, inds in item.factors for (ind, load, value) in inds]
        n_ind = max(len(rows), 1)

        factor_x = LEFT_LABEL_ROOM
        max_sep = FRAME - LEFT_LABEL_ROOM - RIGHT_LABEL_ROOM
        indicator_x = factor_x + max(0.15, min(1.0, h_distance / 12.0)) * max_sep

        step = min(row_spacing * _ROW_SPACING_UNIT, _DIAGRAM_ROWS_HEIGHT / (n_ind - 1)) if n_ind > 1 else 0.0
        y_top = (FRAME + step * (n_ind - 1)) / 2.0  # vertically centered block
        y_of = {(fname, ind): (y_top - i * step) for i, (fname, ind, _l, _v) in enumerate(rows)}
        y_by_indicator = {ind: y for (fname, ind), y in y_of.items()}

        factor_pos = {}
        for fname, inds in item.factors:
            ys = [y_of[(fname, ind)] for ind, _l, _v in inds] or [FRAME / 2.0]
            factor_pos[fname] = (factor_x, sum(ys) / len(ys))

        # A link between factors that are not neighbors passes to the left of the boxes between them, each
        # distance in a lane of its own; otherwise its label would be hidden behind a box.
        order = {fname: i for i, (fname, _inds) in enumerate(item.factors)}
        longest_name = max((len(self.value_name(fname)) for fname in order), default=0)
        inches_to_frame = FRAME * ax.figure.get_dpi() / self.plot_size.get_current_value()
        first_lane = min((0.5 * longest_name + 1.5) * fs / 72.0 * inches_to_frame, 1.8) + 0.3
        lane_width = min(0.4, (LEFT_LABEL_ROOM - 0.2 - first_lane) / max(1, len(order) - 3))

        def _link_curve(a, b, curve):
            steps = abs(order[a] - order[b])
            height = abs(factor_pos[a][1] - factor_pos[b][1])
            if steps >= 2 and height:
                curve = max(curve, 2.0 * (first_lane + (steps - 2) * lane_width) / height)
            return curve if order[a] < order[b] else -curve  # always on the left, away from the loadings

        def _edge_width(value):
            if not proportional:
                return 1.6
            return max(0.5, min(5.0, 4.0 * abs(value)))  # ~ proportional to |loading|

        for fname, inds in item.factors:
            for ind, load, value in inds:
                pos = (indicator_x, y_of[(fname, ind)])
                self._draw_edge(
                    ax,
                    factor_pos[fname],
                    pos,
                    load,
                    arrow_color,
                    text,
                    face,
                    label_fs,
                    linewidth=_edge_width(value),
                    gap=gap,
                )
                self._draw_node(ax, pos, self.value_name(ind), edge, text, face, fs, ha="left")
        factor_boxes = {
            fname: self._draw_node(ax, pos, self.value_name(fname), edge, text, face, fs, ha="right")
            for fname, pos in factor_pos.items()
        }
        for a, b, r in item.correlations:
            if a in factor_pos and b in factor_pos:
                self._draw_edge(
                    ax,
                    factor_pos[a],
                    factor_pos[b],
                    r,
                    arrow_color,
                    text,
                    face,
                    label_fs,
                    curve=_link_curve(a, b, curve_strength),
                    directed=False,
                )
        # Cross-loadings: an indicator also loading on another factor (dashed to distinguish from
        # its primary loading). The indicator keeps its primary row position.
        for fname, ind, load, value in getattr(item, "cross_loadings", []):
            if fname in factor_pos and ind in y_by_indicator:
                self._draw_edge(
                    ax,
                    factor_pos[fname],
                    (indicator_x, y_by_indicator[ind]),
                    load,
                    arrow_color,
                    text,
                    face,
                    label_fs,
                    linewidth=_edge_width(value),
                    linestyle="--",
                    gap=gap,
                )
        # Freed residual correlations: undirected curved links between two indicators.
        for a, b, load, value in getattr(item, "residual_correlations", []):
            if a in y_by_indicator and b in y_by_indicator:
                self._draw_edge(
                    ax,
                    (indicator_x, y_by_indicator[a]),
                    (indicator_x, y_by_indicator[b]),
                    load,
                    arrow_color,
                    text,
                    face,
                    label_fs,
                    curve=curve_strength + 0.25,
                    directed=False,
                )
        # SEM structural paths: directed curved arrows between factor nodes. A slightly larger curve
        # than the correlations so the two do not sit exactly on top of one another.
        for src, dst, coef in getattr(item, "regressions", []):
            if src in factor_pos and dst in factor_pos:
                self._draw_edge(
                    ax,
                    factor_pos[src],
                    factor_pos[dst],
                    coef,
                    arrow_color,
                    text,
                    face,
                    label_fs,
                    curve=_link_curve(src, dst, curve_strength + 0.15),
                    boxes=(factor_boxes[src], factor_boxes[dst]),
                )

    def _apply_axis_limits(self, ax, axis):
        """Override the auto-scaled limits on one axis from the user's min / max fields. Each
        bound is independent; a blank or invalid entry leaves that bound untouched."""
        if axis == "x":
            lo, hi = finite_number(self.x_min.get_current_value()), finite_number(self.x_max.get_current_value())
        else:
            lo, hi = finite_number(self.y_min.get_current_value()), finite_number(self.y_max.get_current_value())
        if lo is None and hi is None:
            return
        if axis == "x":
            ax.set_xlim(left=lo, right=hi)
        else:
            ax.set_ylim(bottom=lo, top=hi)

    def _apply_axis_ticks(self, ax, axis):
        """Place evenly-spaced ticks on one axis from the user's step / reference fields. A
        blank step defaults to (max - min) / 5 rounded to 1, 2 or 5 times a power of ten; a blank
        reference defaults to 0. Only called for numeric axes (categorical plots -- heatmap /
        contingency / a labelled x -- are skipped by the caller and keep their own ticks)."""
        if axis == "x":
            step_text = self.x_tick_step.get_current_value()
            ref_text = self.x_tick_reference.get_current_value()
            lo, hi = ax.get_xlim()
        else:
            step_text = self.y_tick_step.get_current_value()
            ref_text = self.y_tick_reference.get_current_value()
            lo, hi = ax.get_ylim()

        lo, hi = sorted((lo, hi))  # the axis is reversed when the minimum is above the maximum
        span = hi - lo
        step = finite_number(step_text) or 0.0
        if step <= 0 or span / step > _MAX_TICKS:
            if span <= 0:
                return
            if self.is_classic:
                step = round_to_one_sig_fig(span / 5.0)
            else:
                step = _round_step(span / 5.0)
                if self._has_whole_values(axis):
                    step = max(step, 1.0)
        if step <= 0:
            return
        reference = finite_number(ref_text) or 0.0

        k_start = int(np.ceil((lo - reference) / step))
        k_end = int(np.floor((hi - reference) / step))
        if k_end < k_start:
            return
        ticks = reference + np.arange(k_start, k_end + 1) * step
        if axis == "x":
            ax.set_xticks(ticks)
        else:
            ax.set_yticks(ticks)

    @staticmethod
    def _draw_mean_points(ax, item):
        config = item.config
        color = config.color.get_current_value()
        rng = np.random.RandomState(0)
        spread_x, spread_y = config.jitter_x.get_current_value(), config.jitter_y.get_current_value()
        # The same units as for the outliers of a box plot.
        x_offsets = spread_x * (rng.rand(len(item.values)) - 0.5) * 0.5
        y_offsets = spread_y * (rng.rand(len(item.values)) - 0.5) * 0.1 * np.ptp(item.values)
        ax.scatter(
            item.x_value + x_offsets,
            item.values + y_offsets,
            s=config.point_size.get_current_value() ** 2,
            color=rgba_tuple_from_rgb_and_a(color, config.fill_alpha.get_current_value()),
            linewidths=0,
            zorder=1,
        )
        line_width = config.line_width.get_current_value()
        ax.errorbar(
            item.x_value,
            item.mean(),
            yerr=item.half_interval(),
            color=rgba_tuple_from_rgb_and_a(color, 255),
            marker="o",
            markersize=config.mean_size.get_current_value(),
            elinewidth=line_width,
            capthick=line_width,
            capsize=9 if line_width else 0,
            zorder=3,
        )
        # Every group takes the same room, however far its points are spread.
        ax.update_datalim([(item.x_value - 0.5, item.mean()), (item.x_value + 0.5, item.mean())])
        ax.autoscale_view()

    def _has_whole_values(self, axis) -> bool:
        """Whether all the points and bars are at whole numbers (counts, number of factors) on this axis."""
        values = [getattr(item, axis) for item in self.items if isinstance(item, (Scatter, Bar))]
        if not values or any(isinstance(item, Box) for item in self.items):
            return False
        values = np.concatenate([np.asarray(part, dtype=float) for part in values])
        values = values[np.isfinite(values)]
        return bool(len(values)) and bool((values == np.round(values)).all())

    @staticmethod
    def _place_flat_ylabel(fig, ax):
        """Position a horizontal (Flat Y) y-title at the top-left, aligned to the left
        edge of the y tick labels and lifted above the top spine so glyphs don't cross
        it. Measured after layout, in axes coordinates."""
        try:
            fig.canvas.draw()
            inv = ax.transAxes.inverted()
            left_edges = [inv.transform((t.get_window_extent().x0, 0))[0] for t in ax.get_yticklabels() if t.get_text()]
            left_x = min(left_edges) if left_edges else -0.05
        except Exception:
            left_x = -0.05
        ax.yaxis.set_label_coords(left_x, 1.05)

    def _write_figure(self, fig, ax, target, **kwargs):
        """Save the figure cropped to its content. matplotlib does not count an axis title that is longer
        than its axis as content and would cut it off."""
        content = fig.get_default_bbox_extra_artists()
        if ax.axison:
            content += [ax.xaxis.label, ax.yaxis.label]
        pad = self.margin.get_current_value()
        with self._drawing_font():
            fig.savefig(target, bbox_inches="tight", bbox_extra_artists=content, pad_inches=pad, **kwargs)

    def get_html(self):
        fig, ax = self.create_figure()

        buf = io.BytesIO()
        self._write_figure(fig, ax, buf, format="png", dpi=150)
        plt.close(fig)
        buf.seek(0)

        png_bytes = buf.getvalue()
        base64_png = base64.b64encode(png_bytes).decode("ascii")
        buf.close()

        _ = self.plot_title.get_current_value()
        # Plot titles are temporarily not rendered (the setting is kept, so rendering can be
        # re-enabled later by restoring the line below).
        title_html = ""
        # title_html = f'<div class="double-spacing font"><b>{title}</b></div><br>\n' if title else ""
        # The number->name mapping (when variables are numbered) travels with the copied plot so
        # a pasted numbered figure stays interpretable.
        mapping = self._numbering_caption()
        caption_html = f'<div class="font">{escape_stray_less_than(mapping)}</div>\n' if mapping else ""
        html = f"""
        {title_html}<img src="data:image/png;base64,{base64_png}"
             alt="Plot Image"
             style="width:400px; height:auto;">
        {caption_html}"""
        return html

    def save_image(self, file_path, dpi=150):
        """Write the plot to a file; the format follows the extension (.png or .svg)."""
        fig, ax = self.create_figure()
        try:
            self._write_figure(fig, ax, file_path, dpi=dpi)
        finally:
            plt.close(fig)

    def render_qimage(self, dpi=150):
        """Render directly to a QImage via a raster (PNG/Agg) buffer. Avoids the slow
        SVG serialize + QSvgRenderer parse round-trip used previously for on-screen
        display. The data of a plot never changes, so with the same settings the picture is the same: undo in
        a project with many plots draws only the changed one."""
        settings = {name: setting.get_current_value() for name, setting in self.named_settings().items()}
        key = (dpi, self.is_classic, repr(settings))
        png = self._drawn.pop(key, None)
        if png is None:
            fig, ax = self.create_figure()
            buf = io.BytesIO()
            self._write_figure(fig, ax, buf, format="png", dpi=dpi)
            plt.close(fig)
            png = buf.getvalue()
        self._drawn[key] = png  # the last one is the latest
        while len(self._drawn) > _KEPT_PICTURES:
            del self._drawn[next(iter(self._drawn))]
        return QImage.fromData(png, "PNG")
