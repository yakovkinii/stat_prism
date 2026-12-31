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
    "<b>Calculate scale</b><br>"
    "Builds a new scale column from numeric or ordinal item columns by aggregating them &mdash; "
    "<b>Sum</b> or <b>Mean</b> across the items, per row. Ordinal items are read from their "
    "displayed values, which must be parseable as numbers; their internal order codes are not used. "
    "Optionally <b>normalize</b> the result &mdash; Z-score, "
    "Stanine, Center, Min-max, Log or Rank; Stanine is the normalized 1&ndash;9 score (mean 5, SD ~2) "
    "from each value's percentile rank cut at the standard stanine bands, not a linear rescale. The "
    "source questions can be kept, deleted, or auto-renamed (e.g. "
    "&lsquo;Scale Q1&rsquo;&hellip;). <b>Missing values</b> controls respondents with missing "
    "items: <i>Skip respondent</i> (default) gives no scale value when <i>any</i> item is missing; "
    "<i>Allow up to max %</i> aggregates over the present items as long as the share "
    "of missing items is within <b>Max missing %</b> (0% = complete cases only, 100% = aggregate "
    "over whatever is present). Columns placed in <b>Invert first</b> are inverted "
    "(reverse-scored, using the same reference rule as <i>Invert</i> in Column Properties) before being aggregated "
    "with the rest; with <b>Save inverted</b> on, the inverted questions are also added to the data, under "
    "their name with the <b>suffix</b>, in place of the original ones unless <b>Keep original</b> is on. A star "
    "on the type icon marks them, so they are used as they are in e.g. a reliability analysis. "
    "<b>Several scales</b> can be calculated in one step; each is computed from the data that enters "
    "the step, so the scales do not affect each other. Scales that invert the same question with different "
    "references need different suffixes to save it."
)


@attrs.define
class CalculateScaleStudyConfig:
    data_source = attrs.field(default=None)
    column_selector = attrs.field(default=None)
    flip_reference = attrs.field(default=None)
    # Whether the inverted questions are written to the data, under their name + the suffix, and whether the
    # original ones stay beside them.
    save_inverted = attrs.field(default=True)
    keep_original = attrs.field(default=True)
    inverted_suffix = attrs.field(default=" (inverted)")
    name = attrs.field(default=None)
    method = attrs.field(default=None)
    scale = attrs.field(default=None)
    questions_action = attrs.field(default=None)
    missing_values = attrs.field(default=None)
    missing_threshold = attrs.field(default=None)
    color = attrs.field(default=None)
    # Only in projects saved by 1.4.0 or older, where the inverted questions always replaced the original ones.
    replace_flipped = attrs.field(default=None)
    inverted_label = attrs.field(default=None)
    # Several scales in one step: {"items": [settings of each scale], "active": index}. The fields above
    # belong to the active scale (the one open in the panel), whose entry in "items" is only a placeholder.
    # None = a single scale, as in projects older than 1.4.0. "first_inversion_wins" marks a step saved by 1.4.0,
    # where a question inverted by several scales got the values of the first one.
    scales = attrs.field(default=None)

    def __attrs_post_init__(self):
        if self.inverted_label is not None:
            self.save_inverted = self.replace_flipped is not False
            self.keep_original = False
            self.inverted_suffix = f" ({self.inverted_label})"
            if self.scales:  # the other scales of the step, which need not name the label themselves
                items = [{"inverted_label": self.inverted_label, **item} for item in self.scales["items"]]
                self.scales = {**self.scales, "items": items, "first_inversion_wins": True}
            self.replace_flipped = self.inverted_label = None


_NOT_PER_SCALE = ("data_source", "scales", "replace_flipped", "inverted_label")
SCALE_FIELDS = [field.name for field in attrs.fields(CalculateScaleStudyConfig) if field.name not in _NOT_PER_SCALE]


def scale_configs(config) -> list:
    """The settings of every scale of the step, in order, each as a single-scale config."""
    active = attrs.evolve(config, scales=None)
    if not config.scales:
        return [active]
    return [
        active if i == config.scales["active"] else CalculateScaleStudyConfig(data_source=config.data_source, **item)
        for i, item in enumerate(config.scales["items"])
    ]


def combine_scales(items, active, data_source, first_inversion_wins=False) -> CalculateScaleStudyConfig:
    """The step's config for a list of per-scale settings, with scale number `active` open in the panel."""
    scales = None
    if len(items) > 1:
        scales = {"items": [{} if i == active else item for i, item in enumerate(items)], "active": active}
        if first_inversion_wins:
            scales["first_inversion_wins"] = True
    return CalculateScaleStudyConfig(data_source=data_source, scales=scales, **items[active])


def scale_label(config, index) -> str:
    return (config.name or "").strip() or f"Scale {index + 1} (unnamed)"


def scale_items(config) -> list:
    """All item columns of a scale: the questions as they are, then the ones inverted first."""
    return [column for field in (config.column_selector or []) for column in (field or [])]


_DEFAULT_TITLE = "Calculate Scale"


class CalculateScaleResult(BaseResult):
    def __init__(self, unique_id, settings_panel_index, config: CalculateScaleStudyConfig):
        super().__init__(unique_id)
        self.unique_id: int = unique_id
        self.title = _DEFAULT_TITLE
        self._auto_title = _DEFAULT_TITLE  # the title given by the scale names; one typed by the user stays
        self.title_context = ""
        self.settings_panel_index = settings_panel_index
        self.config_class = CalculateScaleStudyConfig
        self.config: CalculateScaleStudyConfig = config
        self.needs_update: bool = False
        self.description = ""
        self.methodology = _METHODOLOGY
        self.update_description()

        self.data = Data([])

    def update_description(self):
        scales = scale_configs(self.config)
        names = [scale.name.strip() for scale in scales if (scale.name or "").strip()]
        title = f"{'Scale' if len(scales) == 1 else 'Scales'}: {', '.join(names)}" if names else _DEFAULT_TITLE
        if self.title in (_DEFAULT_TITLE, self._auto_title):
            self.title = title
        self._auto_title = title

        if len(scales) == 1:
            parts = self._describe(scales[0])
        else:
            parts = [
                f"{scale_label(scale, i)}: {(scale.method or 'Sum').lower()} of {len(scale_items(scale))}"
                for i, scale in enumerate(scales)
            ]
        self.description = "<br>".join(parts)

    @staticmethod
    def _describe(cfg) -> list:
        parts = [f"Method: {cfg.method or 'Sum'}", f"Questions: {len(scale_items(cfg))}"]
        flipped = (cfg.column_selector[1] if cfg.column_selector and len(cfg.column_selector) > 1 else []) or []
        if flipped:
            parts.append(f"Inverted first: {len(flipped)}")
        if cfg.scale and cfg.scale != "None":
            parts.append(f"Normalization: {cfg.scale}")
        missing_mode = cfg.missing_values or "Skip respondent"
        if missing_mode == "Skip respondent":
            parts.append("Missing: skip respondent")
        else:
            parts.append(f"Missing: aggregate up to {cfg.missing_threshold or 0}%")
        action = cfg.questions_action or "Keep"
        if action != "Keep":
            parts.append(f"Used questions: {action.lower()}")
        return parts
