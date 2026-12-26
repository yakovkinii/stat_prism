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

"""Project-file (.sp) versioning.

Versioning is ``a.b.c``: bumping ``a`` or ``b`` is a *breaking* change to the save format, while
``c`` is compatible. So a file is openable by this build when its ``(a, b)`` is not newer than the
build's ``(a, b)``:

* file ``(a, b)`` > app ``(a, b)``  -> refuse (saved by a newer, incompatible version);
* file ``(a, b)`` < app ``(a, b)``  -> migrate the JSON project dict up one ``b`` at a time;
* equal                              -> load directly.

Migrations therefore have one link per ``b`` bump. They operate on the plain JSON project dict (not
pickles), so they stay small and are quarantined here rather than spread through the app.
"""

import logging
import math
import re

from src.about import version as APP_VERSION


class IncompatibleProjectError(Exception):
    """A project file cannot be opened by this version of StatPrism (it was saved by a newer one)."""


def parse_version(text):
    """``"1.2.8"`` -> ``(1, 2, 8)``, tolerant of missing/short/garbage input."""
    nums = []
    for part in str(text or "0.0.0").split(".")[:3]:
        try:
            nums.append(int(part))
        except ValueError:
            nums.append(0)
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


APP_A, APP_B, APP_C = parse_version(APP_VERSION)


def check_openable(meta):
    """Raise :class:`IncompatibleProjectError` if the project was saved by a newer breaking version
    (a newer ``a`` or ``b``); otherwise return the parsed ``(a, b, c)`` of the file."""
    file_version = parse_version((meta or {}).get("version"))
    if file_version[:2] > (APP_A, APP_B):
        fa, fb, fc = file_version
        raise IncompatibleProjectError(
            f"This project was saved with StatPrism {fa}.{fb}.{fc}, which is newer than this version "
            f"({APP_VERSION}). Please update StatPrism to open it."
        )
    return file_version


def _migrate_reorder_to_arrange(project_dict):
    """1.3.0 removed the deprecated Reorder Columns module. Convert any such saved step into an
    Arrange Columns step so the project still loads. The old block-move can't be mapped to a full
    column order exactly, so it becomes a pass-through (empty order) -- the study stays in the chain,
    in natural order, for the user to redo if needed."""
    for entry in project_dict.get("results", []):
        if entry.get("module") == "REORDER_COLUMNS":
            entry["module"] = "ARRANGE_COLUMNS"
            old_config = entry.get("config") or {}
            entry["config"] = {"data_source": old_config.get("data_source") or "Auto", "order": []}
    return project_dict


def _migrate_outliers_merge(project_dict):
    """1.4.0 folded the separate Grouped Outliers and ND Outliers modules into the single Outliers
    module, selected by a ``scope`` setting. Rewrite old steps so they load unchanged: grouped ->
    scope "Within groups" (its config already carries the grouping column as the second selector
    field), ND -> scope "Multivariate". Plain Outliers steps gain scope "Per column"."""
    for entry in project_dict.get("results", []):
        module = entry.get("module")
        if module not in ("OUTLIERS", "GROUPED_OUTLIERS", "TWO_D_OUTLIERS"):
            continue
        config = entry.get("config") or {}
        if module == "GROUPED_OUTLIERS":
            config["scope"] = "Within groups"
        elif module == "TWO_D_OUTLIERS":
            config["scope"] = "Multivariate"
        else:
            config.setdefault("scope", "Per column")
        entry["module"] = "OUTLIERS"
        entry["config"] = config
    return project_dict


def _migrate_flipped_label(project_dict):
    """1.4.0 says "inverted" where Calculate Scale used to say "flipped". The word is part of the names of
    the columns it rewrites, which later steps refer to, so an older project keeps the old one."""
    for entry in project_dict.get("results", []):
        if entry.get("module") == "CALCULATE_SCALE":
            entry["config"] = {**(entry.get("config") or {}), "inverted_label": "flipped"}
    return project_dict


def _migrate_bootstrap_columns(project_dict):
    """Before 1.4.0 the bootstrapped columns were picked in a selector (columns, drivers, reference); now each
    column's entry says whether it is included and what it correlates with. The order is the one the
    values were drawn in: the reference, the drivers, the other columns."""
    for entry in project_dict.get("results", []):
        config = entry.get("config") or {}
        if entry.get("module") != "BOOTSTRAP" or "column_selector" not in config:
            continue
        columns, drivers, reference = ([*(config["column_selector"] or []), [], [], []])[:3]
        columns, drivers, reference = columns or [], drivers or [], (reference or [])[:1]
        specs = {spec["column"]: spec for spec in config.get("column_configs") or []}
        converted = []
        for name in dict.fromkeys([*reference, *drivers, *columns]):
            spec = {**specs.get(name, {}), "column": name, "include": True}
            if name in reference:
                spec["target"] = None
            elif name in drivers:
                spec["target"] = reference[0] if reference else None
            elif spec.get("target") not in [*reference, *drivers]:
                spec["target"] = None
            converted.append(spec)
        config = {key: value for key, value in config.items() if key != "column_selector"}
        entry["config"] = {**config, "column_configs": converted}
    return project_dict


def _migrate_removal_default(project_dict):
    """Before 1.4.0 Response Quality and Outliers removed every flagged respondent except the unticked ones; now it
    removes only the ticked ones. An older step keeps its behavior, so its results do not change."""
    for entry in project_dict.get("results", []):
        if entry.get("module") in ("RESPONSE_QUALITY", "OUTLIERS"):
            entry["config"] = {**(entry.get("config") or {}), "remove_by_default": True}
    return project_dict


def _migrate_group_names(project_dict):
    """1.4.0 names a group between two borders "25 to under 45" instead of "25 to 45". Later steps refer
    to the group names, so an older project keeps them, written out as names given by the user. The same
    goes for large borders, which 1.4.0 writes in full."""
    for entry in project_dict.get("results", []):
        if entry.get("module") != "GROUP_VALUES":
            continue
        config = entry.get("config") or {}
        try:
            numbers = [float(token) for token in re.split(r"[,;\s]+", config.get("thresholds") or "") if token]
        except ValueError:
            continue  # the step had an error and made no groups
        borders = sorted({number for number in numbers if math.isfinite(number)})
        names = [name for name in re.split(r"[,;]", config.get("names") or "") if name.strip()]
        same_numbers = all(f"{border:g}" == f"{border:.15g}" for border in borders)  # was 1e+06 for 1000000
        if not borders or len(names) == len(borders) + 1 or (len(borders) == 1 and same_numbers):
            continue
        lower = config.get("split_side") == "Lower group"
        first, last = ("{:g} or less", "over {:g}") if lower else ("under {:g}", "{:g} or more")
        names = [first.format(borders[0])]
        names += [f"{low:g} to {high:g}" for low, high in zip(borders[:-1], borders[1:])]
        entry["config"] = {**config, "names": ", ".join(names + [last.format(borders[-1])])}
    return project_dict


# Before 1.4.0 the changed settings of a plot were stored by position: first the settings of the figure,
# then those of each plotted series (bars, line, ...) in turn. These are the orders those files used.
_FIGURE_SETTINGS_BY_POSITION = (
    "plot_title",
    "x_axis_title",
    "y_axis_title",
    "tilt_x_axis_labels",
    "plot_size",
    "plot_aspect",
    "axis_title_font_size",
    "tick_label_font_size",
    "legend_font_size",
    "frame_thickness",
    "margin",
    "frame_color",
    "text_color",
    "background_color",
    "background_alpha",
    "axis_layout",
    "box_frame",
    "gridlines",
    "x_tick_step",
    "x_tick_reference",
    "y_tick_step",
    "y_tick_reference",
    "x_min",
    "x_max",
    "y_min",
    "y_max",
    "numbered_x_labels",
)
_SERIES_SETTINGS_1_3_4 = {
    "Band": ("color", "fill_alpha"),
    "Bar": ("color", "fill_alpha", "width_scale"),
    "Box": ("color", "fill_alpha", "jitter_x", "jitter_y"),
    "ContingencyPlot": ("numbered_labels",),
    "Dendrogram": (),
    "FactorDiagram": (
        "row_spacing",
        "column_gap",
        "arrow_color",
        "label_font_size",
        "node_font_size",
        "proportional_arrows",
        "curve_strength",
    ),
    "Heatmap": (
        "colormap",
        "symmetric_color_scale",
        "only_significant",
        "numbered_labels",
        "alpha",
        "font_size",
        "trim_labels",
        "colorbar_width",
    ),
    "Line": ("color", "line_alpha", "line_width"),
    "MediationDiagram": ("arrow_color", "label_font_size", "node_font_size", "spread"),
    "Pie": (
        "colormap",
        "show_percent",
        "show_counts",
        "shadow",
        "hatch",
        "label_font_size",
        "donut_hole",
        "gap",
        "outline_width",
        "shadow_size",
        "legend_spacing",
    ),
    "RosePlot": (
        "colormap",
        "show_values",
        "decimals",
        "value_distance",
        "angular_gap",
        "trim_labels",
        "shade_groups",
        "shade_color",
        "shade_alpha",
    ),
    "Scatter": ("color", "fill_alpha", "line_alpha", "point_size", "jitter_x", "jitter_y"),
}
_SERIES_SETTINGS_1_3_0 = {
    **_SERIES_SETTINGS_1_3_4,
    "MediationDiagram": ("arrow_color", "label_font_size", "spread"),
    "Pie": (
        "colormap",
        "show_percent",
        "show_counts",
        "numbered_labels",
        "radial_labels",
        "label_font_size",
        "donut_hole",
        "pct_distance",
        "label_distance",
        "label_color",
    ),
}
_SERIES_BY_POSITION = {"1.3.0": _SERIES_SETTINGS_1_3_0, "1.3.4": _SERIES_SETTINGS_1_3_4}
_POSITIONAL_SERIES_KEY = "series_by_position"


def series_names(series_class_names) -> list:
    """The names under which the series of a plot store their settings: the kind of series and its place
    among the series of that kind, so that bars keep theirs when a curve is added between them."""
    seen, names = {}, []
    for class_name in series_class_names:
        names.append(f"{class_name}.{seen.get(class_name, 0)}")
        seen[class_name] = seen.get(class_name, 0) + 1
    return names


def _name_plot_settings(project_dict, layout):
    for entry in project_dict.get("results", []):
        for name, values in (entry.get("element_settings") or {}).items():
            named, series = {}, {}
            for key, value in values.items():
                if not key.isdigit():
                    named[key] = value
                elif int(key) < len(_FIGURE_SETTINGS_BY_POSITION):
                    named[_FIGURE_SETTINGS_BY_POSITION[int(key)]] = value
                else:
                    series[str(int(key) - len(_FIGURE_SETTINGS_BY_POSITION))] = value
            if series:
                named[_POSITIONAL_SERIES_KEY] = {"layout": layout, "values": series}
            entry["element_settings"][name] = named
    return project_dict


def _migrate_plot_settings_1_3_0(project_dict):
    """Files older than 1.3.4 use an earlier order of the pie and mediation diagram settings."""
    return _name_plot_settings(project_dict, "1.3.0")


def _migrate_plot_settings_1_3_4(project_dict):
    """1.4.0 stores plot settings by name, so that settings can be added and rearranged."""
    return _name_plot_settings(project_dict, "1.3.4")


def name_series_settings(values, series_class_names):
    """Finish the by-name conversion for the settings of the series. The project file does not say which
    series a plot has, so this step has to wait until the plot is rebuilt."""
    values = dict(values)
    positional = values.pop(_POSITIONAL_SERIES_KEY, None)
    if positional is not None:
        layout = _SERIES_BY_POSITION[positional["layout"]]
        names = [
            f"{name}.{setting_name}"
            for name, class_name in zip(series_names(series_class_names), series_class_names)
            for setting_name in layout[class_name]
        ]
        for position, value in positional["values"].items():
            if int(position) < len(names):
                values[names[int(position)]] = value
    return values


# Ordered converters on the JSON project dict, one per version that changed the save shape -- patch
# (``c``) bumps included, not only breaking (``b``) ones. Each is ``(version_it_upgrades_TO, fn)``,
# a pure ``project_dict -> project_dict``. On load, every converter whose target is above the file's
# version and not above this build's is applied in version order.
_MIGRATIONS = [
    ("1.3.0", _migrate_reorder_to_arrange),
    ("1.3.4", _migrate_plot_settings_1_3_0),
    ("1.4.0", _migrate_plot_settings_1_3_4),
    ("1.4.0", _migrate_outliers_merge),
    ("1.4.0", _migrate_flipped_label),
    ("1.4.0", _migrate_removal_default),  # after the outlier modules are merged
    ("1.4.0", _migrate_group_names),
    ("1.4.0", _migrate_bootstrap_columns),
]


def needs_migration(file_version) -> bool:
    """True when opening a file at ``file_version`` would run at least one registered converter, i.e.
    the project dict is rewritten on load. This is the signal to offer a *converted* Save As (under a
    new name) so the original old-version file is never overwritten by a later plain Save -- migration
    can be lossy or breaking."""
    file_v = parse_version(file_version)
    app_v = (APP_A, APP_B, APP_C)
    return any(file_v < parse_version(target) <= app_v for target, _ in _MIGRATIONS)


def migrate_project(project_dict, file_version):
    """Bring a loaded JSON project dict up to this build's version by applying every registered
    converter whose target version is above the file's and at most this build's, in order."""
    file_v = parse_version(file_version)
    app_v = (APP_A, APP_B, APP_C)
    # Compared with the file's own version throughout: one version can have several converters.
    for target, migrate in sorted(_MIGRATIONS, key=lambda entry: parse_version(entry[0])):
        if file_v < parse_version(target) <= app_v:
            logging.info("Migrating project %s -> %s", file_version, target)
            project_dict = migrate(project_dict)
    return project_dict
