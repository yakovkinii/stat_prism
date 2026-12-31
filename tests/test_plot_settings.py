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
import statsmodels.api as sm
from matplotlib.text import Text

import src.side_area_panel.modules.common.result.registry  # noqa: F401 -- first, as in the app: it imports in a loop
from src.common.constant import ID_COLUMN_NAME, ColumnType
from src.common.theme import THEME, Themes, plot_theme
from src.data.data import Data
from src.savefile.json_store import _serialize_element_settings, reapply_element_settings
from src.savefile.versioning import _FIGURE_SETTINGS_BY_POSITION, _SERIES_SETTINGS_1_3_4, migrate_project
from src.side_area_panel.modules.common.result.base_result import BaseResult
from src.side_area_panel.modules.common.result.plot_result import (
    FONTS,
    LEGEND_POSITIONS,
    Band,
    Bar,
    Box,
    ContingencyPlot,
    Dendrogram,
    FactorDiagram,
    Heatmap,
    Line,
    MeanPoints,
    MediationDiagram,
    Pie,
    PlotV2,
    RosePlot,
    Scatter,
    reference_line,
)
from src.side_area_panel.modules.correlation.correlation_main import _pairwise_plot
from src.side_area_panel.modules.descriptive.plot import (
    group_bar_heights,
    histogram_bins,
    make_box_plot,
    make_frequency_bar_plot,
)
from src.side_area_panel.modules.mean_comparison.group_plots import add_group_distribution_plots, create_means_plot
from src.side_area_panel.modules.regression.regression_main import _build_plot
from src.side_area_panel.panels import result_item_settings_classes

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


@pytest.mark.parametrize(
    "columns, rotation",
    [([1, 2, 3], 0), (["Strongly disagree", "Disagree", "Strongly agree", "Neither of these"], 90)],
)
def test_names_of_a_contingency_plot_are_turned_when_they_do_not_fit(columns, rotation):
    table = pd.DataFrame([[10] * len(columns)] * 2, columns=columns)
    plot = PlotV2(items=[ContingencyPlot(table, "table")])
    assert plot.tilt_x_axis_labels.get_current_value() == rotation


@pytest.mark.parametrize("items, is_visible", [(3, True), (12, False)])
def test_row_spacing_is_offered_only_when_it_has_an_effect(items, is_visible):
    factors = [("F", [(f"q{i}", ".5", 0.5) for i in range(items)])]
    diagram = FactorDiagram(factors)
    PlotV2(items=[diagram])
    assert diagram.config.row_spacing.is_visible() == is_visible


def test_title_size_is_offered_when_there_is_a_title():
    plot = PlotV2(items=[one_of_each()["Heatmap"]])
    assert not plot.axis_title_font_size.is_visible() and not plot.axis_layout.is_visible()
    plot.x_axis_title.set_current_value("Factor")
    assert plot.axis_title_font_size.is_visible() and plot.axis_layout.is_visible()


# ----- labels -----
def tick_texts(axis):
    return [label.get_text() for label in axis.get_ticklabels()]


def test_labels_can_be_renamed_and_keep_their_names_after_recalculation():
    long_name = "Talking to people I do not know well makes me anxious"
    df = pd.DataFrame(np.eye(3), index=[long_name, "b", "c"], columns=[long_name, "b", "c"])
    plot, recalculated = (PlotV2([Heatmap(df, None, "r")]) for _ in range(2))
    assert plot.named_values() == [long_name, "b", "c"]
    plot.value_names.rename({long_name: "Strangers make me anxious", "b": "B"})
    recalculated.load_settings_from(plot)
    ax = recalculated.create_figure()[1]
    assert tick_texts(ax.xaxis) == tick_texts(ax.yaxis) == ["Strangers make me anxious", "B", "c"]
    plot.value_names.rename({"b": ""})
    assert plot.value_names.get_current_value() == {long_name: "Strangers make me anxious"}


def test_renaming_in_other_plots_keeps_their_other_names(monkeypatch):
    plot, other = (PlotV2([Heatmap(pd.DataFrame(np.eye(2), list("fm"), list("fm")), None, "r")]) for _ in range(2))
    plot.value_names.rename({"f": "F."})
    other.value_names.rename({"m": "Men", "f": "Fem"})
    plot.value_names.find_others = lambda values: [(other, other.value_names)]
    plot.value_names.on_changed = lambda plots: None
    plot.value_names.button = None
    for changed, expected in (({"f": "Female"}, {"f": "Female", "m": "Men"}), ({"f": ""}, {"m": "Men"})):
        monkeypatch.setattr(
            result_item_settings_classes, "show_names_popup", lambda *args, **options: args[3](changed, True)
        )
        plot.value_names._open()
        assert other.value_names.get_current_value() == expected


def test_every_plot_with_names_shows_the_new_ones():
    names = {"a": "Alpha", "F": "Factor", "0": "Zero", "x": "Predictor"}
    for class_name, item in one_of_each().items():
        plot = PlotV2(items=[item])
        renamed = [name for name in plot.named_values() if name in names]
        assert plot.value_names.is_visible() == bool(plot.named_values())
        plot.value_names.set_current_value(names)
        fig, _ = plot.create_figure()
        shown = "|".join(text.get_text() for text in fig.findobj(matplotlib.text.Text))
        assert all(names[name] in shown for name in renamed), class_name


def test_renamed_group_is_in_the_legend_and_in_the_numbering_key():
    plot = PlotV2([Bar(X, X, 0.3, "1", legend_string="1")], x_axis_items=["1", "2", "3"], numbered_x_labels=True)
    plot.value_names.rename({"1": "Men"})
    assert plot.create_figure()[1].get_legend().get_texts()[0].get_text() == "Men"
    assert plot.display_title().endswith("1 = Men; 2 = 2; 3 = 3")


# ----- fonts and legend -----
@pytest.mark.parametrize("font", FONTS)
def test_font_applies_to_every_text(font, tmp_path):
    plot = group_plot(x_axis_title="Title", font=font)
    ax = plot.create_figure()[1]
    families = {text.get_fontfamily()[0] for text in [ax.xaxis.label, *ax.get_xticklabels()]}
    assert families == ({"Times New Roman", "sans-serif"} if font == "Default" else {font})
    plot.save_image(tmp_path / "plot.png")


def test_journal_style_sets_one_font_and_other_styles_take_it_back():
    plot = group_plot()
    plot.apply_theme(Themes.JOURNAL)
    assert plot.font.get_current_value() == "Arial"
    plot.apply_theme(Themes.STRICT)
    assert plot.font.get_current_value() == "Default"


@pytest.mark.parametrize("position", LEGEND_POSITIONS)
@pytest.mark.parametrize("axis_layout", ["Centered", "Flat Y"])
def test_legend_position(position, axis_layout):
    items = [Bar(X + i / 9, X, 0.1, f"g{i}", legend_string=f"A rather long group name {i}") for i in range(4)]
    plot = PlotV2(items, y_axis_title="Count", legend_position=position, axis_layout=axis_layout)
    fig, ax = plot.create_figure()
    fig.canvas.draw()
    legend = ax.get_legend()
    assert (legend is None) == (position == "None")
    assert plot.legend_font_size.is_visible() == (position != "None")
    if position in ("Above", "Right"):
        assert not legend.get_window_extent().overlaps(ax.get_window_extent())
        assert not legend.get_window_extent().overlaps(ax.yaxis.label.get_window_extent())


# ----- numbers in plots -----
def test_numbers_on_bars():
    df = pd.DataFrame({"g": ["m"] * 4 + ["w"] * 2, "answer": ["Yes", "Yes", "Yes", "No", "Yes", "No"]})
    single, grouped = make_frequency_bar_plot(df, "answer"), make_frequency_bar_plot(df, "answer", "g", ["m", "w"])
    assert single.bar_numbers.is_visible() and not group_plot().bar_numbers.is_visible()
    for plot in (single, grouped):
        assert not plot.create_figure()[1].texts
        plot.bar_numbers.set_current_value("Both")
    fig, ax = single.create_figure()
    assert [text.get_text() for text in ax.texts] == ["4\n(67%)", "2\n(33%)"]
    fig.canvas.draw()
    assert all(text.get_window_extent().y1 <= ax.get_window_extent().y1 for text in ax.texts)
    assert [text.get_text() for text in grouped.create_figure()[1].texts] == [
        "3\n(75%)",
        "1\n(25%)",
        "1\n(50%)",
        "1\n(50%)",
    ]


def test_percents_in_a_contingency_plot_are_hidden_where_they_do_not_fit():
    plot = PlotV2([ContingencyPlot(pd.DataFrame([[99, 40], [1, 60]], index=["r1", "r2"], columns=["c1", "c2"]), "c")])
    plot.items[0].config.show_percents.set_current_value(True)
    texts = plot.create_figure()[1].texts
    assert {text.get_text(): text.get_visible() for text in texts} == {
        "99%": True, "1%": False, "40%": True, "60%": True,
    }  # fmt: skip


def test_lower_half_of_a_heatmap():
    names = ["a", "b", "c", "d"]
    values = pd.DataFrame(np.arange(16).reshape(4, 4) / 20, index=names, columns=names)
    heatmap = Heatmap(values, None, "r")
    plot = PlotV2([heatmap])
    assert heatmap.config.lower_half_only.is_visible() and len(plot.create_figure()[1].texts) == 16
    assert plot.box_frame.is_visible()
    heatmap.config.lower_half_only.set_current_value(True)
    ax = plot.create_figure()[1]
    assert not plot.box_frame.is_visible()  # there is no frame around an empty corner
    assert tick_texts(ax.xaxis) == ["a", "b", "c"] and tick_texts(ax.yaxis) == ["b", "c", "d"]
    assert [text.get_text() for text in ax.texts] == [".20", ".40", ".45", ".60", ".65", ".70"]
    assert ax.images[0].get_clim() == (-0.75, 0.75)  # the colors mean the same as in the full heatmap
    heatmap.config.numbered_labels.set_current_value(True)
    assert tick_texts(plot.create_figure()[1].yaxis) == ["2", "3", "4"]


def test_lower_half_is_offered_for_correlations_only():
    loadings = Heatmap(pd.DataFrame(np.eye(3), index=list("abc"), columns=["F1", "F2", "F3"]), None, "loadings")
    PlotV2([loadings])
    assert not loadings.config.lower_half_only.is_visible()


# ----- axis steps and the look of 1.4.0 -----
@pytest.mark.parametrize("highest, step", [(34, 5), (43, 10), (22, 5), (0.012, 0.002)])
def test_axis_steps_are_round(highest, step):
    plot = PlotV2([Line(X, X, "l")], y_min="0", y_max=str(highest))
    assert np.allclose(np.diff(plot.create_figure()[1].get_yticks()), step)


def test_counts_have_no_fractional_ticks():
    ax = PlotV2([Bar(X, np.array([1, 2, 1]), 0.5, "n")], x_axis_items=["a", "b", "c"]).create_figure()[1]
    assert list(ax.get_yticks()) == [0, 1, 2]


def with_reference():
    return PlotV2([Scatter(X, X, "points"), reference_line(X, X * 0 + 1, "reference", 1)], y_min="0", y_max="36")


def test_plots_of_older_projects_keep_their_look():
    result = BaseResult(1)
    result.has_classic_plots = True
    old = with_reference()
    result.update_and_add_element(old, "plot")
    assert reapply_element_settings(result)
    recalculated, reopened, new = with_reference(), with_reference(), with_reference()
    recalculated.load_settings_from(old)
    reopened.apply_stored_settings(_serialize_element_settings(recalculated))
    for plot in (old, recalculated, reopened):
        config = plot.items[1].config
        assert config.color.get_current_value() == THEME.current.palette[1]
        assert config.line_style.get_current_value() == "Solid" and not config.line_style.is_modified()
        assert plot.create_figure()[1].get_yticks()[1] == 7
    assert new.items[1].config.line_style.get_current_value() == "Dash"
    assert new.create_figure()[1].get_yticks()[1] == 5


def test_names_below_a_contingency_plot_of_an_older_project_stay_upright():
    plot = PlotV2([ContingencyPlot(pd.DataFrame([[1, 2], [3, 4]], index=["r1", "r2"], columns=["c1", "c2"]), "c")])
    assert plot.tilt_x_axis_labels.get_current_value() == 0
    plot.use_classic_look()
    assert plot.tilt_x_axis_labels.get_current_value() == 90 and not plot.tilt_x_axis_labels.is_modified()


def test_dashed_line_without_a_width_is_drawn(tmp_path):
    plot = with_reference()
    plot.items[1].config.line_width.set_current_value(0)
    plot.save_image(tmp_path / "plot.png")


def test_band_of_the_regression_line_is_its_standard_error():
    rng = np.random.default_rng(3)
    x = rng.normal(40, 5, 60)
    df = pd.DataFrame({"x": x, "y": 0.3 * x + rng.normal(0, 3, 60)})
    plot = _pairwise_plot(df, "x", "y", Data.initialize_from_dataframe(df))
    band = next(item for item in plot.items if isinstance(item, Band))
    assert (band.x.min(), band.x.max()) == (x.min(), x.max())
    model = sm.OLS(df["y"], sm.add_constant(df["x"])).fit()
    expected = model.get_prediction(sm.add_constant(band.x)).se_mean
    assert np.allclose((band.y2 - band.y1) / 2, expected)


# ----- histograms -----
def test_histogram_starts_at_the_lowest_value():
    scores = pd.Series(range(69))
    edges, is_centered = histogram_bins(scores, None)
    assert edges[0] == -0.5 and edges[-1] >= 68.5 and not is_centered
    assert np.histogram(scores, bins=edges)[0].sum() == len(scores)


def test_histogram_bars_cover_equally_many_whole_numbers():
    edges, _ = histogram_bins(pd.Series(list(range(11)) * 20), None)
    assert list(np.histogram(list(range(11)) * 20, bins=edges)[0]) == [40, 40, 40, 40, 40, 20]
    assert list(histogram_bins(pd.Series([0.0, 0.5, 1.0, 5.0]), None)[0]) == [0, 1, 2, 3, 4, 5]


def test_histogram_of_answers_has_a_bar_on_each():
    edges, is_centered = histogram_bins(pd.Series([1, 2, 3, 4, 5]), None)
    assert list(edges) == [0.5, 1.5, 2.5, 3.5, 4.5, 5.5] and is_centered


def test_histogram_keeps_a_chosen_reference():
    edges, is_centered = histogram_bins(pd.Series(range(69)), None, 0.0)  # what a project of 1.4.0 has saved
    assert list(edges[:2]) == [-5, 5] and is_centered


@pytest.mark.parametrize("bin_width", [None, 0.1, 0.7])
def test_grouped_histogram_counts_everybody(bin_width):
    values = pd.Series(np.random.default_rng(1).normal(size=300))
    edges, is_centered = histogram_bins(values, bin_width)
    heights = group_bar_heights(values, edges, 0.03, is_centered)
    assert np.isclose((heights * np.diff(edges)).sum(), 1)
    assert np.histogram(values, bins=edges)[0].sum() == 300


def count_and_histogram_bars():
    counts = PlotV2([Bar(X, X, 0.8, "counts", percents=X)], x_axis_items=["a", "b", "c"])
    return counts, PlotV2([Bar(X, X, 0.8, "histogram")])


def fill(plot):
    return plot.items[0].config.fill_alpha.get_current_value()


def test_bars_of_counts_are_stronger_than_those_of_a_histogram():
    counts, histogram = count_and_histogram_bars()
    assert (fill(counts), fill(histogram)) == (102, 50)
    assert not counts.items[0].config.fill_alpha.is_modified()
    for plot in (counts, histogram):
        plot.apply_theme(Themes.JOURNAL)
        assert fill(plot) == plot_theme(Themes.JOURNAL).bar_fill_alpha
        plot.apply_theme(Themes.DEFAULT)
    assert (fill(counts), fill(histogram)) == (102, 50)


def test_style_copied_between_counts_and_a_histogram_keeps_their_fill():
    counts, histogram = count_and_histogram_bars()
    histogram.apply_theme(Themes.DEFAULT)
    counts.copy_style_from(histogram)
    assert fill(counts) == 102
    histogram.items[0].config.fill_alpha.set_current_value(200)
    counts.copy_style_from(histogram)
    assert fill(counts) == 200


def test_bars_of_counts_of_older_projects_stay_light():
    counts, _ = count_and_histogram_bars()
    counts.use_classic_look()
    assert fill(counts) == 50 and not counts.items[0].config.fill_alpha.is_modified()
    counts.apply_theme(Themes.STRICT)
    counts.apply_theme(Themes.DEFAULT)
    assert fill(counts) == 50


def test_group_means_have_their_confidence_interval():
    values = np.array([3.0, 5.0, 4.0, 8.0, 7.0, 9.0])
    item = MeanPoints(0, values, "a")
    low, high = sm.stats.DescrStatsW(values).tconfint_mean()
    assert item.mean() - item.half_interval() == pytest.approx(low)
    assert item.mean() + item.half_interval() == pytest.approx(high)
    assert MeanPoints(0, [3.0], "one respondent").half_interval() == 0


def test_respondents_behind_the_means_are_spread_by_their_sliders():
    groups = [pd.Series([1.0, 2.0, 4.0]), pd.Series([2.0, 2.0, 5.0])]
    plot = create_means_plot(groups, ["a", "b"], "score", "group")

    def points():
        return np.vstack([points.get_offsets() for points in plot.create_figure()[1].collections[::2]])

    assert np.ptp(points()[:3, 0]) > 0
    for item in plot.items:
        item.config.jitter_x.set_current_value(0)
        item.config.jitter_y.set_current_value(0)
    assert points().tolist() == [[0, 1], [0, 2], [0, 4], [1, 2], [1, 2], [1, 5]]
    low, high = plot.create_figure()[1].get_xlim()
    assert low <= -0.5 and high >= 1.5


@pytest.mark.parametrize("with_means", [False, True])
def test_means_are_drawn_for_numbers_only_and_when_asked_for(with_means):
    df = pd.DataFrame({"group": ["a", "b"] * 10, "score": np.arange(20.0), "answer": ["low", "high"] * 10})
    data = Data.initialize_from_dataframe(df)
    data["answer"].column_type = ColumnType.ORDINAL
    result = BaseResult(1)
    add_group_distribution_plots(
        result, df, ["score", "answer"], ["score"], "group", lambda value: None, "t_test", data=data,
        with_means=with_means,
    )  # fmt: skip
    means = [plot for plot in result.result_elements if isinstance(plot.items[0], MeanPoints)]
    assert [plot.y_axis_title.get_current_value() for plot in means] == (["score"] if with_means else [])


def test_mediation_plot_with_any_column_name():
    df = pd.DataFrame(np.random.default_rng(3).normal(size=(30, 3)), columns=["x", "self", "y"])
    model = sm.OLS(df["y"], sm.add_constant(df[["x", "self"]])).fit()
    assert len(_build_plot(df, model, "y", ["x"], None, "self", 0.0).items) == 5


def test_bands_of_the_mediation_plot_are_the_standard_errors_of_their_lines():
    rng = np.random.default_rng(3)
    df = pd.DataFrame({"x": rng.normal(20, 10, 80)})
    df["m"] = 0.4 * df["x"] + rng.normal(size=80)
    df["y"] = 0.2 * df["x"] + 0.5 * df["m"] + rng.normal(0, 3, 80)
    model = sm.OLS(df["y"], sm.add_constant(df[["x", "m"]])).fit()
    plot = _build_plot(df, model, "y", ["x"], None, "m", 0.0)
    direct_band, direct, total_band, total = plot.items[1:]
    grid = np.linspace(df["x"].min(), df["x"].max(), 100)
    by_x = np.column_stack([np.ones(100), grid])
    at_mean = np.column_stack([by_x, np.full(100, df["m"].mean())])
    simple = sm.OLS(df["y"], sm.add_constant(df[["x"]])).fit()
    for band, line, fit, points in ((direct_band, direct, model, at_mean), (total_band, total, simple, by_x)):
        expected = np.sqrt(np.einsum("ij,jk,ik->i", points, fit.cov_params().values, points))
        assert np.allclose(line.y, points @ fit.params.values)
        assert np.allclose(np.asarray(band.y2) - line.y, expected)
        assert np.allclose(line.y - np.asarray(band.y1), expected)
    # The total effect: the mediator follows its own regression on the predictor.
    mediator = sm.OLS(df["m"], sm.add_constant(df[["x"]])).fit()
    assert np.allclose(total.y, np.column_stack([by_x, by_x @ mediator.params.values]) @ model.params.values)


def outlier_plot(is_spread, dpi=None):
    values = [*range(40, 61)] * 8 + [95] * 30 + [5, 5.1, 5.2]
    frame = pd.DataFrame({"x": np.array(values, dtype=float), ID_COLUMN_NAME: range(1, len(values) + 1)})
    plot = make_box_plot(frame, "x", None, None, mark_outliers=True)
    plot.spread_outlier_labels.set_current_value(is_spread)
    fig, ax = plot.create_figure()
    if dpi:
        fig.set_dpi(dpi)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    return ax, {text.get_text(): Text.get_window_extent(text, renderer) for text in ax.texts}


@pytest.mark.parametrize("dpi", [None, 300])
def test_spread_outlier_numbers_do_not_overlap(dpi):
    ax, boxes = outlier_plot(True, dpi)
    assert len(boxes) == 33
    assert all(ax.bbox.y0 - 2 <= box.y0 and box.y1 <= ax.bbox.y1 + 2 for box in boxes.values())
    boxes = list(boxes.values())
    assert not any(a.overlaps(b) for i, a in enumerate(boxes) for b in boxes[:i])
    boxes = list(outlier_plot(False)[1].values())
    assert any(a.overlaps(b) for i, a in enumerate(boxes) for b in boxes[:i])


def test_spreading_outlier_numbers_is_offered_when_there_are_some():
    frame = pd.DataFrame({"x": [1.0, 2, 3, 4, 99], ID_COLUMN_NAME: range(5)})
    for mark_outliers in (True, False):
        plot = make_box_plot(frame, "x", None, None, mark_outliers=mark_outliers)
        assert plot.spread_outlier_labels.is_visible() == mark_outliers
        assert not plot.spread_outlier_labels.get_current_value()


def line_styles(plot):
    return [item.config.line_style.get_current_value() for item in plot.items if isinstance(item, Line)]


def test_grayscale_lines_differ_in_style():
    def build():
        lines = [Line(X, X * i, f"{i}", legend_string=f"{i}") for i in range(5)]
        return PlotV2([*lines, reference_line(X, X, "reference", 1)])

    plot, different = build(), ["Solid", "Dash", "Dot", "Dash-dot", "Solid", "Dash"]
    assert line_styles(plot) == ["Solid"] * 5 + ["Dash"]
    plot.apply_theme(Themes.GRAYSCALE)
    assert line_styles(plot) == different
    other = build()
    other.copy_style_from(plot)
    assert line_styles(other) == different
    plot.items[1].config.line_style.set_current_value("Solid")
    recalculated, reopened = build(), build()
    recalculated.load_settings_from(plot)
    reopened.apply_stored_settings(_serialize_element_settings(plot))
    assert line_styles(recalculated) == line_styles(reopened) == ["Solid", "Solid", *different[2:]]
    plot.apply_theme(Themes.DEFAULT)
    assert line_styles(plot) == ["Solid"] * 5 + ["Dash"]


def test_grayscale_project_of_an_older_version_keeps_solid_lines(monkeypatch):
    monkeypatch.setattr(type(THEME), "current", property(lambda self: plot_theme(Themes.GRAYSCALE)))
    plot = PlotV2([Line(X, X * i, f"{i}") for i in range(3)])
    assert line_styles(plot) == ["Solid", "Dash", "Dot"]
    assert not plot.items[1].config.line_style.is_modified()
    plot.use_classic_look()
    assert line_styles(plot) == ["Solid"] * 3


def test_a_plot_is_drawn_again_only_when_it_has_changed(monkeypatch):
    drawn = []
    create_figure = PlotV2.create_figure
    monkeypatch.setattr(PlotV2, "create_figure", lambda self: drawn.append(1) or create_figure(self))
    plot = group_plot()
    first = plot.render_qimage()
    assert plot.render_qimage() == first and len(drawn) == 1
    for name, setting in plot.named_settings().items():
        if isinstance(setting, result_item_settings_classes.SliderResultItemSetting):
            is_highest = setting.get_current_value() == setting.max_value
            setting.set_current_value(setting.min_value if is_highest else setting.max_value)
            before = len(drawn)
            plot.render_qimage()
            assert len(drawn) == before + 1, name
            setting.restore_default_value()
    assert plot.render_qimage() == first
    plot.use_classic_look()
    before = len(drawn)
    plot.render_qimage()
    assert len(drawn) == before + 1
    assert len(plot._drawn) == 4
