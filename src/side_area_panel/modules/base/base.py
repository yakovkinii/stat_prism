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


import logging
from copy import copy
from typing import TYPE_CHECKING, Union

import qtawesome as qta
from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea, QVBoxLayout

from src.common.constant import SettingsPanelSize
from src.common.decorators import log_method, log_method_noarg
from src.common.messages import Message
from src.common.translations import t
from src.common.ui_constructor import create_tool_button_qta
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.controls import ResizeWatcher
from src.pyside_ext.elements.utility.layout_helpers import add_widget
from src.pyside_ext.layout import HBoxLayout
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfigHolder
from src.side_area_panel.blueprint.registry import PanelRegistry
from src.side_area_panel.modules.common.cancellation import CancelableRun, ComputationCancelled
from src.side_area_panel.modules.common.removal import clear_removal
from src.side_area_panel.modules.common.result.registry import RESULTS

if TYPE_CHECKING:
    from src.ui_main import MainWindowClass


class _SilentElements:
    """Stand-in for a module's Elements during a headless recompute. Main functions only touch
    `elements` to raise alerts (e.g. elements.column_selector.set_alert(0)); this swallows any such
    attribute access or call so those alerts never land on the shared on-screen widgets. Inputs are
    read from result.config, never from elements, so nothing else is needed."""

    def __getattr__(self, _name):
        return self

    def __call__(self, *args, **kwargs):
        return self


_SILENT_ELEMENTS = _SilentElements()


class BaseModulePanel:
    # When True, the module runs once right after it is created (used by modules
    # with no user inputs, e.g. Row ID, that would otherwise never be computed).
    recalculate_on_create = False

    def __init__(
        self,
        parent_widget,
        parent_class,
        root_class,
        stacked_widget_index,
        stretch=True,
    ):
        self.study_index = None
        self.result_id: Union[int, None] = None
        self.configuring = True
        self.stretch = stretch
        self.stacked_widget_index = stacked_widget_index
        self.root_class: MainWindowClass = root_class
        self.parent_class = parent_class
        self.widget = QtWidgets.QWidget(parent_widget)

        self.widget_layout = QVBoxLayout(self.widget)
        self.widget_layout.setContentsMargins(0, 0, 0, 0)
        self.widget_layout.setSpacing(0)
        self.widget.setLayout(self.widget_layout)

        self._navigation_widget, self._navigation_widget_layout = add_widget(
            parent=self.widget,
            outer_layout=self.widget_layout,
            inner_layout_class=HBoxLayout,
            css=css(
                border_bottom=Style.General.border,
                border_color=Style.Color.BorderElevated,
            ),
        )
        self._navigation_widget_layout.setContentsMargins(10, 5, 10, 5)
        self._navigation_widget_layout.setSpacing(5)
        self._cancel_button, _ = add_widget(
            widget=create_tool_button_qta(
                parent=self.widget,
                icon_path="mdi6.arrow-left",
                icon_size=QtCore.QSize(26, 26),
            ),
            outer_layout=self._navigation_widget_layout,
        )
        self._cancel_button.clicked.connect(
            lambda: [
                self.root_class.main_area_panel.update_focus(None, None),
                self.root_class.action_activate_panel_by_index(PanelRegistry.HOME.settings_stacked_widget_index),
            ]
        )
        self._cancel_button.setToolTip("Back")

        self.recalculate_button, _ = add_widget(
            widget=create_tool_button_qta(
                parent=self.widget,
                icon_path="ph.arrows-clockwise",
                icon_size=QtCore.QSize(26, 26),
            ),
            outer_layout=self._navigation_widget_layout,
        )
        self.recalculate_button.clicked.connect(self.recalculate)

        self.delete_button, _ = add_widget(
            widget=create_tool_button_qta(
                parent=self.widget,
                icon_path="mdi6.delete-outline",
                icon_size=QtCore.QSize(26, 26),
            ),
            outer_layout=self._navigation_widget_layout,
        )
        self.delete_button.clicked.connect(self.delete)

        self._label, _ = add_widget(
            parent=self._navigation_widget,
            widget_class=QtWidgets.QLabel,
            outer_layout=self._navigation_widget_layout,
            css=css(
                font_size=Style.FontSize.larger,
                color=Style.Color.Text,
            ),
        )
        self._navigation_widget_layout.addStretch()

        self.widget_for_elements = QtWidgets.QWidget()
        self.widget_for_elements.setFixedWidth(SettingsPanelSize.width)

        self.widget_for_elements_layout = QVBoxLayout(self.widget)
        self.widget_for_elements.setLayout(self.widget_for_elements_layout)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        set_stylesheet(self.scroll_area, css(border="none"))

        self.scroll_area.setWidget(self.widget_for_elements)
        # Follow the viewport, which narrows when the vertical scrollbar appears: at a constant width
        # the scrollbar would cover the right edge of every control.
        self._viewport_watcher = ResizeWatcher(
            self.widget, lambda: self.widget_for_elements.setFixedWidth(self.scroll_area.viewport().width())
        )
        self.scroll_area.viewport().installEventFilter(self._viewport_watcher)

        self.widget_layout.addWidget(self.scroll_area)
        set_stylesheet(self.widget, css("#id>QScrollBar", width=Style.General.scrollbar_width_css))
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.elements = {}  # Deprecated
        self.elements_: ItemInSidePanelWithAutoConfigHolder = ...  # to be renamed after deprecating self.elements
        self.main_function = ...

    @log_method
    def set_label(self, label: str):
        self._label.setText(label)
        self.delete_button.hide()
        self.recalculate_button.hide()

    def init_elements(self, elements_class):
        """Instantiate an iispwac Elements holder, lay it out, and wire its
        recalculate handler. New-pattern modules call this in setup_ui."""
        self.elements_ = elements_class().complete_init_of_items(
            parent_widget=self.widget_for_elements,
            parent_layout=self.widget_for_elements_layout,
            handler_on_recalculate=self.recalculate,
            stretch=True,
        )
        return self.elements_

    @log_method_noarg
    def is_auto_recalculate_enabled(self):
        return True

    @log_method
    def setup(self, stretch=False, label="BaseModulePanel"):
        for element_id, element in self.elements.items():
            try:
                element.inject(parent_widget=self.widget_for_elements, handler=self.handler, element_id=element_id)
            except Exception as e:
                logging.error(f"Error injecting element {element_id}: {e}")
                continue
            element.setup()

        self._label.setText(label)
        self.delete_button.hide()
        self.recalculate_button.hide()

        while self.widget_for_elements_layout.count():
            item = self.widget_for_elements_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for element in self.elements.values():
            self.widget_for_elements_layout.addWidget(element.widget)
        if stretch:
            self.widget_for_elements_layout.addStretch()

    @log_method
    def set_recalculate_button_highlight(self, highlight: bool):
        if highlight:
            self.recalculate_button.setIcon(qta.icon("ph.arrows-clockwise", color=Style.Color.Highlight.value))
        else:
            self.recalculate_button.setIcon(qta.icon("ph.arrows-clockwise", color=Style.Color.Text.value))

    @log_method
    def configure(self, result_id: int):
        self.configuring = True
        self.result_id = result_id
        self.elements_.configure(
            config=RESULTS[result_id].config,
            result_id=result_id,
        )
        self.configuring = False

    @log_method_noarg
    def recalculate(self):
        if self.configuring or self.result_id not in RESULTS:  # the study was deleted or undone meanwhile
            return
        result = RESULTS[self.result_id]
        result.config = result.config_class(**self.elements_.get_kwargs())
        result.incomplete = False
        result.error_message = ""
        result.warnings, result.notes = [], []
        self.elements_.clear_alerts()

        # A column an earlier study renamed/removed (or whose type changed) is shown bold-red in the
        # selector and stops the study here, before it computes on stale inputs.
        broken = self.elements_.broken_columns() if hasattr(self.elements_, "broken_columns") else []
        if broken:
            self._handle_broken_columns(result, broken)
            return

        # An inline filter (analyses only) pointing at a since-removed column also stops the study.
        inline_broken = self._broken_inline_filters(result)
        if inline_broken:
            self._handle_broken_inline_filters(result, inline_broken)
            return

        # Computation runs synchronously on the GUI thread. CancelableRun drives the inline bar and,
        # for a run long enough to matter, a modal Cancel dialog whose setValue pumps events (so the
        # Cancel button works and the bar repaints even on macOS). A study reports progress via the
        # update() callback it is given.
        progress_bar = self.root_class.settings_panel.progress_bar
        # The study clears and refills the stored result as it goes; a cancelled run puts it back.
        before = {
            name: copy(value) if isinstance(value, (list, dict)) else value for name, value in vars(result).items()
        }
        try:
            with CancelableRun(progress_bar, self.widget) as update:
                result = self.main_function(elements=self.elements_, result=result, update=update)
        except ComputationCancelled:
            logging.info("Computation cancelled by user for result %s", self.result_id)
            vars(result).update(before)
            self._mark_card_stale(self.result_id)
            return
        except Exception as e:
            logging.exception("Error during recalculation")
            is_dp = self.result_id in self.root_class.main_area_panel.data_processing_objects
            self._set_failed(result, t("common.calc_error", error=str(e)), is_dp)
        self.recalculate_on_done(result)

    def _mark_card_stale(self, result_id):
        """Flag a study's card as out of date (amber Refresh) -- used after a cancelled run."""
        main_area = self.root_class.main_area_panel
        card = main_area.data_processing_objects.get(result_id) or main_area.data_analysis_objects.get(result_id)
        if card is not None and hasattr(card, "set_stale"):
            card.set_stale(True)

    def _set_broken_columns_result(self, result, broken, is_dp):
        """Populate `result` for a broken-column stop: analyses show an error; data-processing steps
        pass the source data through unchanged (a no-op)."""
        names = ", ".join(dict.fromkeys(broken))
        message = f"These columns are gone or have a type that does not fit here: {names}. Select them again."
        self._set_failed(result, message, is_dp)

    @staticmethod
    def _set_failed(result, message, is_dp):
        """Show why a study has no result. A data-processing step passes its input on unchanged, so that the
        steps after it still have data."""
        if not is_dp:
            result.set_error(message)
            return
        source = getattr(result.config, "data_source", None) or "Auto"
        if source != "Auto" and source not in DATA_MANAGER.get_all_available_data_labels(result.unique_id):
            source = "Auto"
        try:
            result.data = DATA_MANAGER.get_data_from_data_label(data_label=source, current_result_id=result.unique_id)
        except Exception:
            logging.exception("Could not resolve the input of a failed step")
        result.error_message = message
        if hasattr(result, "removed_positions"):  # nothing is removed now
            clear_removal(result, result.data, message)

    def _handle_broken_columns(self, result, broken):
        """Widget (user-edit) path: stop the study, finalize, and keep an amber Refresh for a
        data-processing no-op (the one case a data-processing Refresh is amber)."""
        main_area = self.root_class.main_area_panel
        is_dp = self.result_id in main_area.data_processing_objects
        self._set_broken_columns_result(result, broken, is_dp)
        self.recalculate_on_done(result)
        if is_dp:
            main_area._mark_stale(self.result_id)

    def _broken_columns_from_config(self, result):
        """Selected columns that no longer EXIST, read from the stored config without touching the
        widgets (for headless recompute). Name-only: the type-based check needs the field
        definitions -- which are unreliable off-screen for variable-field modules -- and is
        re-applied when the study is opened."""
        selected = getattr(result.config, "column_selector", None)
        if not selected:
            return []
        source = getattr(result.config, "data_source", None) or "Auto"
        try:
            names = set(
                DATA_MANAGER.get_data_from_data_label(
                    data_label=source, current_result_id=result.unique_id
                ).column_names()
            )
        except Exception:
            return []
        broken = []
        for field_selected in selected:
            for column in field_selected or []:
                if column not in names:
                    broken.append(column)
        return broken

    def _unsuitable_columns_from_config(self, result):
        """Selected columns whose type an earlier step has changed to one the field does not accept (the
        same rule the column selector applies when the study is opened). Skipped for studies whose
        fields depend on their other settings (CFA, SEM), as those widgets show another study."""
        selector = getattr(self.elements_, "column_selector", None)
        selected = getattr(result.config, "column_selector", None)
        if not selected or selector is None or selector.fields_vary or len(selected) != len(selector.fields):
            return []
        data = DATA_MANAGER.get_data_from_data_label(result.config.data_source, current_result_id=result.unique_id)
        return [
            column
            for field, columns in zip(selector.fields, selected)
            for column in columns or []
            if data[column].column_type not in selector._allowed_types_for_field(field)
        ]

    def _broken_inline_filters(self, result):
        """Indices of this analysis's inline filters whose target column is gone (empty otherwise)."""
        filters = getattr(result, "inline_filters", None)
        if not filters:
            return []
        from src.side_area_panel.modules.common.inline_filter import broken_filter_indices

        source = getattr(result.config, "data_source", None) or "Auto"
        DATA_MANAGER._apply_inline = False
        try:
            base = DATA_MANAGER.get_data_from_data_label(data_label=source, current_result_id=result.unique_id)
        except Exception:
            return []
        finally:
            DATA_MANAGER._apply_inline = True
        return broken_filter_indices(base, filters)

    def _set_broken_inline_result(self, result, indices):
        from src.side_area_panel.modules.common.inline_filter import filter_target_column, get_inline_filters

        filters = get_inline_filters(result)
        columns = [filter_target_column(filters[i]) for i in indices if filter_target_column(filters[i])]
        names = ", ".join(dict.fromkeys(columns))
        result.set_error(f"An inline filter refers to a column no longer available: {names}. Fix or remove the filter.")

    def _handle_broken_inline_filters(self, result, indices):
        self._set_broken_inline_result(result, indices)
        self.recalculate_on_done(result)

    def recompute_from_config(self, result_id):
        """Recompute a study from its STORED config, without loading it into (or otherwise touching)
        the shared settings widgets. This is how cascade propagation recomputes downstream studies,
        so the currently-displayed study -- including its validation highlights -- is left alone.
        Main functions read their inputs from result.config and only use `elements` to flag alerts,
        so a silent stand-in is passed for elements here."""
        result = RESULTS[result_id]
        main_area = self.root_class.main_area_panel
        is_dp = result_id in main_area.data_processing_objects

        if None in (getattr(result.config, "data_source", ""), getattr(result.config, "column_selector", "")):
            # Created but not filled in yet: an analysis keeps its placeholder, a step passes its input on.
            if is_dp:
                result.data = DATA_MANAGER.get_data_from_data_label("Auto", current_result_id=result_id)
                self._finalize_recompute(result, result_id)
            return
        result.incomplete = False
        result.error_message = ""
        result.warnings, result.notes = [], []

        broken = self._broken_columns_from_config(result)
        if not broken and not is_dp:
            broken = self._unsuitable_columns_from_config(result)
        if broken:
            self._set_broken_columns_result(result, broken, is_dp)
            self._finalize_recompute(result, result_id)
            if is_dp:
                main_area._mark_stale(result_id)
            return

        inline_broken = self._broken_inline_filters(result)
        if inline_broken:
            self._set_broken_inline_result(result, inline_broken)
            self._finalize_recompute(result, result_id)
            return

        progress_bar = self.root_class.settings_panel.progress_bar
        progress_bar.setRange(0, 100)
        progress_bar.setValue(0)
        progress_bar.show()
        progress_bar.repaint()

        def update(value):
            progress_bar.setValue(int(value))
            progress_bar.repaint()

        try:
            result = self.main_function(elements=_SILENT_ELEMENTS, result=result, update=update)
        except Exception as e:
            logging.exception("Error during recompute")
            self._set_failed(result, t("common.calc_error", error=str(e)), is_dp)
        self._finalize_recompute(result, result_id)
        card = main_area.data_processing_objects.get(result_id) or main_area.data_analysis_objects.get(result_id)
        if card is not None and hasattr(card, "set_stale"):
            card.set_stale(False)

    def _finalize_recompute(self, result, result_id):
        """Store and re-render a recomputed result WITHOUT reconfiguring the settings panel."""
        result.update_description()
        self.root_class.mark_dirty()
        RESULTS[result_id] = result
        self.root_class.main_area_panel.refresh_result(result_id=result_id)

    @log_method
    def recalculate_on_done(self, result):
        focused_id = self.result_id
        main_area = self.root_class.main_area_panel
        # This study just recomputed, so it is up to date -- clear any amber (stale) flag on its
        # card. A broken-column no-op re-sets it afterwards (see _handle_broken_columns).
        card = main_area.data_processing_objects.get(focused_id) or main_area.data_analysis_objects.get(focused_id)
        if card is not None and hasattr(card, "set_stale"):
            card.set_stale(False)
        result.update_description()
        result.drop_numeric_supplement()
        self.root_class.mark_dirty()
        RESULTS[focused_id] = result
        height_before = card.widget.height() if card is not None else 0
        main_area.refresh_result(result_id=focused_id)
        self.configure(result_id=focused_id)
        main_area.reveal_result(focused_id, height_before)
        # Propagate to downstream studies. cascade_update recomputes them headlessly (from their
        # stored config), so it never disturbs this panel's widgets -- no restore needed.
        main_area.cascade_update(focused_id)

    @log_method_noarg
    def delete(self):
        # Removing a step changes the chain, so the main area also refreshes the dependents
        # (recompute if auto-recalculate is on, otherwise mark them stale).
        self.root_class.main_area_panel.delete_result(self.result_id)

    @log_method_noarg
    def copy_for_word(self):
        self.root_class.results_panel.copy_for_word()

    @log_method_noarg
    def activate(self):
        if self.stacked_widget_index:
            self.root_class.action_activate_panel_by_index(self.stacked_widget_index)
        else:
            logging.error(f"{self.stacked_widget_index=}")

    @log_method
    def handler(self, message: Message):
        # Fallback handler. iispwac elements drive recalculation directly (see
        # init_elements); only legacy panels that still use the self.elements dict
        # (e.g. RawData) reach this, and they override it.
        logging.error(f"Handler not implemented for {message=}")
