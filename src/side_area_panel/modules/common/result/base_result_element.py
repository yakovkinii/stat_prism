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

from src.savefile.versioning import name_series_settings


class BaseResultElement:
    # Raw numeric data behind this element, attached where the element is populated so a benchmark
    # can drive the real recalculate_*_study() and read the exact numbers that went into the table
    # (keyed by a "kind" tag) instead of re-deriving them. Transient: the GUI recompute wrapper calls
    # BaseResult.drop_numeric_supplement() once the result has rendered, and HTMLTableV2.__getstate__
    # drops it so it is never serialized.
    numeric_supplement = None

    # Whether the element keeps the look it had in version 1.4.0 (see PlotV2.use_classic_look).
    is_classic = False

    def use_classic_look(self):
        """Called for the elements of a project that was saved before version 1.4.1."""

    def get_html(self):
        return ...

    def named_settings(self) -> dict:
        """The settings the user can change, by the name they are stored under in a project file."""
        return {}

    def apply_stored_settings(self, values: dict):
        """Give the element the settings a project file has for it."""
        if values.get("is_classic"):
            self.use_classic_look()
        settings = self.named_settings()
        for name, value in name_series_settings(values, self.series_class_names()).items():
            if name in settings:  # a setting that no longer exists is dropped
                settings[name].set_current_value(value)

    def series_class_names(self) -> list:
        """What a plot is made of, e.g. ["Line", "Bar"]. Needed to read plot settings of old projects."""
        return []

    def settings_sections(self) -> list:
        """The settings panel's content: (section title, rows) pairs."""
        return []

    def add_numeric_supplement(self, supplement):
        """Attach a dict of the raw numbers behind this element (tagged with a "kind")."""
        self.numeric_supplement = supplement

    def drop_numeric_supplement(self):
        self.numeric_supplement = None
