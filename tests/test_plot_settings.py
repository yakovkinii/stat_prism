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

"""Plot settings: the by-name project format, files that stored them by position, and style presets."""

import matplotlib.image
import numpy as np
import pandas as pd
import pytest

import src.side_area_panel.modules.common.result.registry  # noqa: F401 -- first, as in the app: it imports in a loop
from src.common.theme import THEME, Themes, plot_theme
from src.savefile.json_store import _serialize_element_settings
from src.savefile.versioning import _FIGURE_SETTINGS_BY_POSITION, _SERIES_SETTINGS_1_3_4, migrate_project
from src.side_area_panel.modules.common.result.plot_result import (
    Band,
    Bar,
    Box,
    ContingencyPlot,
    Dendrogram,
    FactorDiagram,
    Heatmap,
    Line,
    MediationDiagram,
    Pie,
    PlotV2,
    RosePlot,
    Scatter,
)

X = np.array([1.0, 2.0, 3.0])


def group_plot(groups=2, **kwargs):
    items = []
    for i in range(groups):
        color = THEME.current.palette[i]
        bar, line = Bar(X + i / 3, X, 0.3, f"{i}"), Line(X, X + i, f"{i}")
        for item in (bar, line):
            item.config.color.set_current_value(color)
            item.config.color.set_default_value(color)
        items += [bar, line]
    return PlotV2(items=items, **kwargs)


def one_of_each():
    df = pd.DataFrame(np.eye(3), index=list("abc"), columns=list("abc"))
    return {
        "Band": Band(X, X, X + 1, "band"),
        "Bar": Bar(X, X, 0.5, "bar"),
        "Box": Box.from_data(np.arange(9.0), 0, "box", (1, 2, 3)),
        "ContingencyPlot": ContingencyPlot(pd.DataFrame([[3, 4], [5, 6]]), "table"),
        "Dendrogram": Dendrogram(np.array([[0.0, 1.0, 1.0, 2.0]]), "tree"),
        "FactorDiagram": FactorDiagram([("F", [("a", ".5", 0.5), ("b", ".6", 0.6)])]),
        "Heatmap": Heatmap(df, None, "map"),
        "Line": Line(X, X, "line"),
        "MediationDiagram": MediationDiagram("x", "m", "y", ".1", ".2", ".3", ".02"),
        "Pie": Pie(["a", "b"], [1, 2], "pie"),
        "RosePlot": RosePlot([1, 2, 3], ["a", "b", "c"], 0, 4),
        "Scatter": Scatter(X, X, "points"),
    }


def migrated(values, version):
    project = {"results": [{"module": "CORRELATION", "element_settings": {"plot": values}}]}
    return migrate_project(project, version)["results"][0]["element_settings"]["plot"]


def changed(plot):
    return {name: s.get_current_value() for name, s in plot.named_settings().items() if s.is_modified()}


def test_settings_survive_save_and_load():
    plot, reopened = group_plot(), group_plot()
    plot.plot_size.set_current_value(850)
    plot.named_settings()["Bar.1.color"].set_current_value((9, 8, 7))
    reopened.apply_stored_settings(_serialize_element_settings(plot))
    assert changed(reopened) == {"plot_size": 850, "Bar.1.color": (9, 8, 7)}


def test_old_layout_names_every_setting_that_exists_now():
    assert set(_FIGURE_SETTINGS_BY_POSITION) <= set(PlotV2(items=[]).named_settings())
    items = one_of_each()
    assert set(items) == set(_SERIES_SETTINGS_1_3_4)
    for class_name, item in items.items():
        assert set(_SERIES_SETTINGS_1_3_4[class_name]) <= set(item.config.named_settings())


def test_file_with_positions_is_read():
    # Figure settings 4 (width) and 11 (frame color); series of 3 (Bar) + 3 (Line) settings each.
    values = {"4": 900, "11": [1, 2, 3], "27": [4, 5, 6], "32": 7, "33": [7, 8, 9]}
    plot = group_plot()
    plot.apply_stored_settings(migrated(values, "1.3.9"))
    assert changed(plot) == {
        "plot_size": 900,
        "frame_color": (1, 2, 3),
        "Bar.0.color": (4, 5, 6),
        "Line.0.line_width": 7,
        "Bar.1.color": (7, 8, 9),
    }


@pytest.mark.parametrize("version, expected", [("1.3.3", {}), ("1.3.4", {"Pie.0.shadow": False})])
def test_pie_settings_changed_order_in_1_3_4(version, expected):
    # Position 3 of a pie was "numbered labels" (gone since) before it became "shadow".
    plot = PlotV2(items=[Pie(["a", "b"], [1, 2], "pie")])
    plot.apply_stored_settings(migrated({"30": False}, version))
    assert changed(plot) == expected


def test_table_caption_is_kept_by_migration():
    assert migrated({"caption": "My table"}, "1.3.0") == {"caption": "My table"}


def test_new_settings_are_stored():
    plot, reopened = group_plot(), group_plot()
    plot.apply_theme(Themes.GRAYSCALE)
    reopened.apply_stored_settings(_serialize_element_settings(plot))
    assert changed(reopened) == changed(plot) and reopened.palette.get_current_value() == "Grayscale"


def test_project_theme_as_preset_restores_defaults():
    plot = group_plot()
    plot.apply_theme(Themes.STRICT)
    assert changed(plot)
    plot.apply_theme(Themes(THEME.name()))
    assert changed(plot) == {}


def test_preset_keeps_colors_set_by_the_module():
    reference = Line(X, X, "reference")
    reference.config.color.set_current_value((128, 1, 1))
    reference.config.color.set_default_value((128, 1, 1))
    plot = PlotV2(items=[Bar(X, X, 0.5, "bar"), reference])
    plot.apply_theme(Themes.GRAYSCALE)
    assert reference.config.color.get_current_value() == (128, 1, 1)
    assert plot.items[0].config.color.get_current_value() == plot_theme(Themes.GRAYSCALE).palette[0]


def test_copied_style_leaves_content_alone():
    source, target = group_plot(2, plot_title="A"), group_plot(3, plot_title="B")
    source.apply_theme(Themes.GRAYSCALE)
    source.plot_size.set_current_value(900)
    source.x_min.set_current_value("5")
    source.plot_title.set_current_value("Changed")
    source.items[2].config.fill_alpha.set_current_value(77)
    target.x_max.set_current_value("9")
    target.copy_style_from(source)
    gray = plot_theme(Themes.GRAYSCALE)
    assert target.plot_title.get_current_value() == "B"
    assert (target.x_min.get_current_value(), target.x_max.get_current_value()) == ("", "9")
    assert target.plot_size.get_current_value() == 900
    assert [item.config.color.get_current_value() for item in target.items[::2]] == gray.palette[:3]
    # The third group follows the source's last one.
    assert [item.config.fill_alpha.get_current_value() for item in target.items[::2]] == [200, 77, 77]


def test_copied_style_keeps_label_size_that_depends_on_the_plot():
    many = PlotV2(items=[Bar(X, X, 0.5, "bar")], x_axis_items=[str(i) for i in range(30)])
    size = many.tick_label_font_size.get_current_value()
    many.copy_style_from(group_plot())
    assert many.tick_label_font_size.get_current_value() == size


@pytest.mark.parametrize("theme", list(Themes))
def test_every_plot_can_be_drawn_and_saved_in_every_style(theme, tmp_path):
    for class_name, item in one_of_each().items():
        plot = PlotV2(items=[item])
        plot.apply_theme(theme)
        assert plot.settings_sections()
        path = tmp_path / f"{class_name}.png"
        plot.save_image(str(path), 60)
        assert path.stat().st_size > 1000, class_name


def test_svg_and_resolution(tmp_path):
    plot = group_plot()
    plot.save_image(str(tmp_path / "a.svg"), 300)
    assert "<svg" in (tmp_path / "a.svg").read_text(encoding="utf-8")
    widths = []
    for dpi in (300, 600):
        plot.save_image(str(tmp_path / "a.png"), dpi)
        widths.append(matplotlib.image.imread(str(tmp_path / "a.png")).shape[1])
    assert widths[1] == pytest.approx(2 * widths[0], abs=4)


@pytest.mark.parametrize("trim", [True, False])
def test_left_aligned_row_labels_start_together_and_end_before_the_heatmap(trim):
    names = ["1. I like parties.", "2. Talking to people I do not know well makes me anxious.", "3. Yes"]
    heatmap = Heatmap(pd.DataFrame(np.eye(3, 2), index=names, columns=["F1", "F2"]), None, "Loadings")
    heatmap.config.trim_labels.set_current_value(trim)

    def extents():
        fig, ax = PlotV2([heatmap]).create_figure()
        fig.canvas.draw()
        boxes = [label.get_window_extent() for label in ax.get_yticklabels()]
        return [box.x0 for box in boxes], [box.x1 for box in boxes], ax.get_window_extent().x0

    starts, _, _ = extents()
    assert max(starts) - min(starts) > 5  # right-aligned by default
    heatmap.config.left_align_labels.set_current_value(True)
    starts, ends, axis = extents()
    assert max(starts) - min(starts) < 1.5 and max(ends) < axis


def bars(names, **kwargs):
    return PlotV2([Bar(np.arange(len(names)), np.arange(1, len(names) + 1), 0.7, "n")], x_axis_items=names, **kwargs)


def test_slanted_labels_end_at_their_own_bar():
    fig, ax = bars(["Never at all", "Sometimes", "Fairly often", "Very often", "Always"]).create_figure()
    fig.canvas.draw()
    pitch = np.diff(ax.transData.transform([(0, 0), (1, 0)])[:, 0])[0]
    for i, label in enumerate(ax.get_xticklabels()):
        assert label.get_window_extent().x1 < ax.transData.transform((i, 0))[0] + pitch / 2


def test_dollar_signs_in_names_are_text(tmp_path):
    bars(["$x_$", "$5 to $10"], x_axis_title="$x_$").save_image(tmp_path / "plot.png")


def test_axis_title_longer_than_its_axis_is_not_cut_off(tmp_path):
    widths = []
    for title in ("Short", "A very long title " * 8):
        plot = bars(["a", "b"])
        plot.x_axis_title.set_current_value(title)
        plot.save_image(tmp_path / "plot.png", dpi=100)
        widths.append(matplotlib.image.imread(tmp_path / "plot.png").shape[1])
    assert widths[1] > widths[0] * 1.5


@pytest.mark.parametrize("step", ["1e-7", "nan", "inf", "-1"])
def test_unusable_axis_values_are_ignored(step):
    plot = group_plot()
    plot.y_tick_step.set_current_value(step)
    plot.y_min.set_current_value("nan")
    assert 2 <= len(plot.create_figure()[1].get_yticks()) <= 20


def test_step_of_a_reversed_axis():
    plot = group_plot()
    for setting, value in ((plot.y_min, "4"), (plot.y_max, "0"), (plot.y_tick_step, "2")):
        setting.set_current_value(value)
    assert list(plot.create_figure()[1].get_yticks()) == [0, 2, 4]


def test_names_that_start_with_an_underscore_are_in_the_legend():
    plot = PlotV2([Bar(X, X, 0.3, "a", legend_string="_none"), Bar(X, X, 0.3, "b", legend_string="b")])
    legend = plot.create_figure()[1].get_legend()
    assert [text.get_text().strip() for text in legend.get_texts()] == ["_none", "b"]


def test_bars_keep_their_look_when_a_curve_is_added():
    with_curve, without = group_plot(), PlotV2([Bar(X + i / 3, X, 0.3, f"{i}") for i in range(2)])
    without.items[1].config.color.set_current_value((1, 2, 3))
    with_curve.load_settings_from(without)
    assert with_curve.items[2].config.color.get_current_value() == (1, 2, 3)


def test_series_added_after_a_preset_follows_the_preset():
    old, new, expected = group_plot(2), group_plot(3), group_plot(3)
    old.apply_theme(Themes.GRAYSCALE)
    new.load_settings_from(old)
    expected.apply_theme(Themes.GRAYSCALE)
    assert changed(new) == changed(expected)


def test_arrow_of_a_structural_path_ends_outside_the_box():
    loadings = [("i", ".7", 0.7)]
    factors = [("Stress", loadings), ("Fatigue", [("j", ".6", 0.6)])]
    diagram = FactorDiagram(factors, regressions=[("Stress", "Fatigue", ".5")])
    fig, ax = PlotV2([diagram]).create_figure()
    fig.canvas.draw()
    box = next(text for text in ax.texts if text.get_text() == "Fatigue").get_bbox_patch().get_window_extent()
    tips = [ax.transData.transform(text.xy) for text in ax.texts if hasattr(text, "arrow_patch")]
    assert len(tips) == 3
    path_tip = min(tips, key=lambda tip: tip[0])
    assert not box.contains(*path_tip) and box.padded(6).contains(*path_tip)


def test_numbered_contingency_plot_explains_its_numbers():
    plot = PlotV2([ContingencyPlot(pd.DataFrame([[1, 2], [3, 4]], index=["r1", "r2"], columns=["c1", "c2"]), "c")])
    plot.items[0].config.numbered_labels.set_current_value(True)
    assert plot.display_title().endswith("1 = c1; 2 = c2   |   rows: 1 = r1; 2 = r2")
