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


from typing import Dict, List

from src.common.translations import t
from src.common.ui_theme import PRINT_DANGER
from src.pyside_ext.markup import HTML, escape_stray_less_than
from src.pyside_ext.styling import Style
from src.side_area_panel.modules.common.result.base_result_element import BaseResultElement
from src.side_area_panel.modules.common.result.html_result import HTMLTableV2


class BaseResult:
    def __init__(self, unique_id):
        # Unique integer id, not for display
        self.unique_id: int = unique_id
        # Result elements, each takes one tab
        self.result_elements: List[BaseResultElement] = []
        # Display title (result selector)
        self.title: str = ...
        # Display title context (result display)
        self.title_context: str = ...
        # Settings panel index for activating the result
        self.settings_panel_index: int = ...
        self.config = ...
        # Non-rendered numeric result (NumericResult), set by studies migrated to the
        # compute -> transpile split; None for studies that still build HTML directly.
        self.numeric = None
        self.needs_update: bool = False
        # The inputs (json_store.analysis_inputs) the shown output of an analysis was computed from.
        self.computed_from = None
        # Per-analysis inline filters (Filter configs owned by this study, not chain members).
        # Analyses populate this; other result types leave it empty. See modules.common.inline_filter.
        self.inline_filters: list = []
        # For keeping the user settings
        self.old_result_elements: Dict[str, BaseResultElement] = dict()
        # What the project file has for the elements, by name; those switched off are not above yet.
        self._saved_element_settings: Dict[str, dict] = {}
        # Read from a project that was saved before 1.4.1: its plots keep the look they had.
        self.has_classic_plots = False

        self.description = ""
        # Validation / status message for data-processing cards. Shown (red) in the card's
        # short summary when a step can't compute (e.g. no column selected); "" when fine.
        self.error_message = ""
        # True when error_message only names an input still to be filled in: a gray "Not set up yet"
        # on the card instead of a red "Error". Reset by the module panel before each computation.
        self.incomplete = False
        # Non-fatal warnings (e.g. an ordinal column was treated as numeric). Shown as a note above the
        # tables of an analysis and as a compact orange icon on a DP card. Reset like `incomplete`.
        self.warnings: List[str] = []
        # Harmless, common remarks (a neutral "Note" on a DP card, e.g. ordinal items summed as numbers).
        self.notes: List[str] = []

        self.header = ""

    def set_incomplete(self, message: str):
        """A data-processing step still waiting for an input (nothing is wrong yet)."""
        self.error_message = message
        self.incomplete = True

    def set_warning(self, message: str):
        if message not in self.warnings:
            self.warnings.append(message)

    def set_note(self, message: str):
        if message not in self.notes:
            self.notes.append(message)

    def init_header(self, title):
        self.header = HTML.div(HTML.bold(title), font_size=Style.FontSize.regular)

    def add_header_info(self, text):
        self.header += HTML.div(text, font_size=Style.FontSize.smaller)

    def update_and_add_element(self, element: BaseResultElement, name: str):
        if name in self.old_result_elements:
            element.load_settings_from(self.old_result_elements[name])
        elif name in self._saved_element_settings:  # a plot that was switched off when the project was saved
            element.apply_stored_settings(self._saved_element_settings[name])
        self.result_elements.append(element)
        self.old_result_elements[name] = element

    def drop_numeric_supplement(self):
        """Clear the transient numeric supplements the modules attach to their elements. Called by the
        GUI recompute wrapper once the result has rendered, so the raw numbers do not linger."""
        for element in self.result_elements:
            element.drop_numeric_supplement()

    def numeric_supplements(self) -> List:
        """Every element's numeric supplement, in element order, skipping those without one -- the
        benchmarks read these after driving recalculate_*_study()."""
        return [
            element.numeric_supplement
            for element in self.result_elements
            if getattr(element, "numeric_supplement", None) is not None
        ]

    @staticmethod
    def format_additional_info_html(text) -> str:
        return HTML.div(HTML.bold(text), font_size=Style.FontSize.smaller) + HTML.hr()

    @staticmethod
    def format_description_html(text):
        return HTML.div(text)

    def set_placeholder(self, additional_info_html: str = None):
        # Only the short hint is shown on the empty screen; the full description &
        # methodology fine-print live behind the info (i) button so they don't clutter
        # the default view.
        if additional_info_html is None:
            additional_info_html = t("common.configure_hint")
        self.result_elements = [
            HTMLTableV2(texts=[HTML.div(HTML.bold(additional_info_html), font_size=Style.FontSize.smaller)])
        ]

    def set_error(self, message: str):
        """Show only the error / validation message (muted dark red). The description &
        methodology stay behind the info (i) button, same as the configure placeholder."""
        error_html = HTML.div(
            HTML.bold(message),
            color=PRINT_DANGER,
            font_size=Style.FontSize.smaller,
        )
        self.result_elements = [HTMLTableV2(texts=[error_html])]

    def configure(self, *args, **kwargs):
        pass

    def update_description(self):
        pass

    def rename_column(self, old_name, new_name):
        pass

    def get_html(self):
        htmls = [self.notes_html(), self.header, *(element.get_html() for element in self.result_elements)]
        return escape_stray_less_than("<br>".join(filter(None, htmls)))

    def notes_html(self) -> str:
        """What the user should know about an analysis (e.g. ordinal columns treated as numbers), shown
        above its tables and copied and exported with them; empty when there is nothing to say."""
        messages = [*self.warnings, *self.notes]
        if not messages:
            return ""
        return escape_stray_less_than(f"<i>{t('common.note')}.</i> " + "<br>".join(messages))
