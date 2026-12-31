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


import copy
import html
import logging
from typing import TYPE_CHECKING

import shiboken6
from PySide6 import QtWidgets
from PySide6.QtCore import QEasingCurve, QMimeData, QPoint, QTimer, QVariantAnimation
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QVBoxLayout

from src.common.config import read_auto_recalculate, read_table_autocollapse, read_table_autoopen
from src.common.decorators import log_method
from src.data.data_manager import DATA_MANAGER
from src.main_area_panel.result_display.data_analysis import DataAnalysisResultDisplay
from src.main_area_panel.result_display.data_processing import DataProcessingResultDisplay
from src.main_area_panel.result_display.export import show_export_error
from src.main_area_panel.result_display.raw_data import RawDataResultDisplay
from src.main_area_panel.start_view import StartView
from src.pyside_ext.elements.utility.layout_helpers import empty_widget
from src.pyside_ext.elements.utility.primitive_elements import QWidgetClickable
from src.pyside_ext.markup import HTML, css
from src.pyside_ext.save_dialog import ask_save_path
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.savefile.json_store import analysis_inputs
from src.side_area_panel.blueprint.registry import PanelRegistry
from src.side_area_panel.modules.common.result.html_result import HTMLTableV2
from src.side_area_panel.modules.common.result.plot_result import PlotV2
from src.side_area_panel.modules.common.result.registry import RESULTS, get_unique_result_id

if TYPE_CHECKING:
    from src.ui_main import MainWindowClass


class MainAreaClass:
    def __init__(self, parent_widget, parent_class, root_class):
        self.root_class: MainWindowClass = root_class
        self.parent_class: MainWindowClass = parent_class
        self.parent_widget = parent_widget

        self.widget = QtWidgets.QScrollArea()
        set_stylesheet(self.widget, css(border="none", background_color=Style.Color.Background)),
        self.widget.setWidgetResizable(True),

        self.widget_in_scroll_area, self.layout = empty_widget(
            widget_class=QWidgetClickable,
            parent=self.parent_widget,
            inner_layout_class=QVBoxLayout,
            setup=lambda w, l: [
                l.setSpacing(2),
                w.clicked.connect(lambda: self.activate_result(None, None)),
            ],
        )
        self.widget.setWidget(self.widget_in_scroll_area)

        set_stylesheet(self.widget_in_scroll_area, css(background_color=Style.Color.Background))

        self.restoring = False  # a project is being rebuilt: its cards are added without scrolling to them
        self._scroll_animation = None

        # Shown until there is any data.
        self.start_view = StartView(
            self.widget_in_scroll_area,
            on_browse=lambda: PanelRegistry.HOME_INITIAL.ui_instance.open_handler(),
            on_open=self.root_class.open_project_path,
        )
        self.layout.addWidget(self.start_view)

        self.raw_data_widget_container, self.raw_data_container_layout = empty_widget(
            widget_class=QWidgetClickable,
            parent=self.widget_in_scroll_area,
            outer_layout=self.layout,
            inner_layout_class=QVBoxLayout,
            setup=lambda w, l: [
                l.setContentsMargins(10, 0, 20, 0),
                l.setSpacing(4),
                w.clicked.connect(lambda: self.activate_result(None, None)),
            ],
        )

        self.data_processing_widget_container, self.data_processing_container_layout = empty_widget(
            widget_class=QWidgetClickable,
            parent=self.widget_in_scroll_area,
            outer_layout=self.layout,
            inner_layout_class=QVBoxLayout,
            setup=lambda w, l: [
                l.setContentsMargins(10, 0, 20, 0),
                l.setSpacing(4),
                w.clicked.connect(lambda: self.activate_result(None, None)),
            ],
        )

        self.data_analysis_widget_container, self.data_analysis_container_layout = empty_widget(
            widget_class=QWidgetClickable,
            parent=self.widget_in_scroll_area,
            outer_layout=self.layout,
            inner_layout_class=QVBoxLayout,
            setup=lambda w, l: [
                l.setContentsMargins(10, 0, 20, 0),
                l.setSpacing(4),
                w.clicked.connect(lambda: self.activate_result(None, None)),
            ],
        )

        self.layout.addStretch()

        self.focused_result_id = None
        self.focused_result_element_id = None
        self._cascading = False
        # When True, a data-processing change recomputes every dependent study immediately.
        # When False (default), dependents are only flagged stale (Refresh turns an alarm
        # color) until the user recalculates. Persisted in statprism.ini; toggled from
        # Settings > Auto-recalculate.
        self.auto_recalculate = read_auto_recalculate(default=False)

        # Inline table-card reveal behavior (Settings > Tables). Live attributes so the menu can
        # change them without a restart; see _auto_reveal / on_card_user_expanded below.
        self.table_autoopen = read_table_autoopen()  # both | raw | none
        self.table_autocollapse = read_table_autocollapse()  # open | auto | none

        self.raw_data_objects = {}
        self.data_processing_objects = {}
        self.data_analysis_objects = {}

    def clear_all(self):
        """Tear down every result card and forget all results / chain state. Used when
        opening a project or starting a new one, so nothing from the previous session
        lingers in the UI or the registries."""
        for objects, layout in (
            (self.data_analysis_objects, self.data_analysis_container_layout),
            (self.data_processing_objects, self.data_processing_container_layout),
            (self.raw_data_objects, self.raw_data_container_layout),
        ):
            for obj in objects.values():
                layout.removeWidget(obj.widget)
                obj.widget.setParent(None)
                obj.widget.deleteLater()
            objects.clear()

        self.focused_result_id = None
        self.focused_result_element_id = None

        RESULTS.clear()
        DATA_MANAGER.reset()
        self.start_view.show()

    def _recompute_result(self, result_id):
        # Recompute from the study's stored config WITHOUT loading it into the shared settings
        # panel, so cascading a change never disturbs the study the user is currently viewing/editing
        # (its widgets and validation highlights stay put).
        panel = self.root_class.settings_panel.panels[RESULTS[result_id].settings_panel_index]
        panel.recompute_from_config(result_id)

    def recalculate_result(self, result_id):
        """Recalculate one study from its card. The settings panel is shared by all studies of a kind, so
        when it was showing another one, it goes back to that one."""
        self.root_class.commit_typing()
        panel_index = RESULTS[result_id].settings_panel_index
        panel = self.root_class.settings_panel.panels[panel_index]
        panel.configure(result_id)
        panel.recalculate()
        shown = self.focused_result_id
        if shown != result_id and shown in RESULTS and RESULTS[shown].settings_panel_index == panel_index:
            panel.configure(shown)

    def cascade_update(self, source_result_id):
        """When a data-processing / raw-data result changes, recompute every downstream
        data-processing study (in chain order) -- those ALWAYS auto-update, so their Refresh
        never stays amber (except a step made a no-op by a broken column reference, which sets
        its own stale flag). Every analysis then either recomputes (Auto-recalculate on) or is
        flagged stale (off). Analysis edits do not propagate (they are leaves)."""
        if self._cascading or source_result_id not in DATA_MANAGER.data_chain:
            return
        self._cascading = True
        try:
            for result_id in self._dependent_dp_ids(source_result_id):
                self._recompute_result(result_id)
            if self.auto_recalculate:
                for result_id in list(self.data_analysis_objects):
                    self._recompute_result(result_id)
        finally:
            self._cascading = False
        if not self.auto_recalculate:
            for result_id in list(self.data_analysis_objects):
                self._mark_stale(result_id)

    def _dependent_dp_ids(self, source_result_id):
        """Downstream data-processing studies, in chain order."""
        chain = list(DATA_MANAGER.data_chain)
        start = chain.index(source_result_id) + 1
        return [rid for rid in chain[start:] if rid in self.data_processing_objects]

    def _dependent_ids(self, source_result_id):
        """Downstream data-processing studies (in chain order) + every analysis study."""
        return self._dependent_dp_ids(source_result_id) + list(self.data_analysis_objects)

    def _recompute_all_data_processing(self):
        """Recompute every data-processing study in chain order (they always auto-update)."""
        self._cascading = True
        try:
            for result_id in list(DATA_MANAGER.data_chain):
                if result_id in self.data_processing_objects:
                    self._recompute_result(result_id)
        finally:
            self._cascading = False

    def _mark_stale(self, result_id):
        """Flag one study as needing recalculation and turn its Refresh button an alarm color."""
        RESULTS[result_id].needs_update = True
        obj = self.data_processing_objects.get(result_id) or self.data_analysis_objects.get(result_id)
        if obj is not None and hasattr(obj, "set_stale"):
            obj.set_stale(True)

    def recompute_all(self):
        """Recompute every data-processing study (chain order) and every analysis."""
        if self._cascading:
            return
        # Deselect the active study first, so a recompute never re-runs against a card whose
        # settings panel is mid-edit (and the focus returns to Home).
        self.activate_result(None, None)
        self._cascading = True
        try:
            for result_id in list(DATA_MANAGER.data_chain):
                if result_id in self.data_processing_objects:
                    self._recompute_result(result_id)
            for result_id in list(self.data_analysis_objects):
                self._recompute_result(result_id)
        finally:
            self._cascading = False
        # Everything is now up to date -- clear any stale (alarm) flags.
        for obj in list(self.data_processing_objects.values()) + list(self.data_analysis_objects.values()):
            if hasattr(obj, "set_stale"):
                obj.set_stale(False)

    def recompute_data_and_check_analyses(self):
        """Used on undo/redo with Auto-recalculate off. Data-processing studies always auto-update, so
        recompute them (their Refresh must never load amber); an analysis whose inputs are not those of
        the result it shows is flagged stale (amber Refresh) and left for the user to recalculate."""
        self._recompute_all_data_processing()
        for result_id, obj in self.data_analysis_objects.items():
            obj.set_stale(RESULTS[result_id].computed_from != analysis_inputs(DATA_MANAGER, RESULTS, result_id))

    def collapse_all(self):
        """Collapse every study card (raw data, data-processing, analysis) to its header."""
        for objects in (self.raw_data_objects, self.data_processing_objects, self.data_analysis_objects):
            for obj in objects.values():
                if hasattr(obj, "set_collapsed"):
                    obj.set_collapsed(True)

    def _collapse_table_cards_except(self, keep):
        """Collapse every raw-data / data-processing table card except `keep` (the one being
        revealed). Analysis cards are left alone -- the setting is about the data-table 'views'."""
        for objects in (self.raw_data_objects, self.data_processing_objects):
            for obj in objects.values():
                if obj is not keep and hasattr(obj, "set_collapsed"):
                    obj.set_collapsed(True)

    def _auto_reveal(self, kind, obj):
        """On creation of a raw-data (`kind='raw'`) or data-processing (`kind='dp'`) card, open its
        table and collapse the others, per the user's Settings > Tables choices."""
        open_raw = self.table_autoopen in ("both", "raw")
        open_here = open_raw if kind == "raw" else (self.table_autoopen == "both")
        if not open_here:
            return
        if self.table_autocollapse in ("open", "auto"):
            self._collapse_table_cards_except(obj)
        obj.set_collapsed(False)

    def on_card_user_expanded(self, obj):
        """A raw/dp table card was expanded by direct user action (the chevron). With the 'collapse
        all when something is opened' setting, this makes the cards behave like an accordion."""
        if self.table_autocollapse == "open":
            self._collapse_table_cards_except(obj)

    def add_raw_data(self, result_id, expanded: bool = False):
        raw_data_object = RawDataResultDisplay(
            parent_widget=self.raw_data_widget_container,
            parent_class=self,
            root_class=self.root_class,
            label_text=RESULTS[result_id].title + f" [Data{result_id}]",
            result_id=result_id,
        )
        self.start_view.hide()
        self.raw_data_objects[result_id] = raw_data_object
        self.raw_data_container_layout.addWidget(raw_data_object.widget)
        # On a fresh import, reveal the data per the user's Settings > Tables choices (open the new
        # card, collapse the others). Loading a saved project passes expanded=False (no reveal).
        if expanded:
            self._auto_reveal("raw", raw_data_object)
        self.root_class.mark_dirty()
        self.scroll_to_result(result_id)

    def add_data_processing(self, result_id, expanded: bool = False):
        data_processing_object = DataProcessingResultDisplay(
            parent_widget=self.data_processing_widget_container,
            parent_class=self,
            root_class=self.root_class,
            label_text=RESULTS[result_id].title + f" [Data{result_id}]",
            result_id=result_id,
        )
        self.data_processing_objects[result_id] = data_processing_object
        self.data_processing_container_layout.addWidget(data_processing_object.widget)
        # A freshly added step reveals per the user's Settings > Tables choices (open it, collapse
        # the others). Loading a saved project passes expanded=False (no reveal).
        if expanded:
            self._auto_reveal("dp", data_processing_object)
        self.root_class.mark_dirty()
        self.scroll_to_result(result_id)

    def move_data_processing(self, result_id, delta):
        """Move a data-processing study up/down in the chain, re-order the cards to
        match, and recompute the processing chain (downstream inputs that became
        invalid are pruned automatically on reconfigure)."""
        if not DATA_MANAGER.move_in_chain(result_id, delta):
            return
        layout = self.data_processing_container_layout
        for chain_id in DATA_MANAGER.data_chain:
            obj = self.data_processing_objects.get(chain_id)
            if obj is not None:
                layout.removeWidget(obj.widget)
                layout.addWidget(obj.widget)
        # Reordering can invalidate explicit "DataN" references (a study could now point at a
        # step that follows it). Reset every study's source to "Auto" so the chain stays valid.
        for res in RESULTS.values():
            if hasattr(res.config, "data_source"):
                res.config.data_source = "Auto"
        self.recompute_all()

    def add_data_analysis(self, result_id, collapse_tables: bool = False):
        """`collapse_tables`: a study the user just added; the data tables above it have served their
        purpose, so they close (per Settings > Tables) and leave the room to the result."""
        data_analysis_object = DataAnalysisResultDisplay(
            parent_widget=self.data_analysis_widget_container,
            parent_class=self,
            root_class=self.root_class,
            label_text=RESULTS[result_id].title,
            result_id=result_id,
        )
        self.data_analysis_objects[result_id] = data_analysis_object
        self.data_analysis_container_layout.addWidget(data_analysis_object.widget)
        if collapse_tables and self.table_autocollapse in ("open", "auto"):
            self._collapse_table_cards_except(None)
        self.root_class.mark_dirty()
        self.scroll_to_result(result_id)

    def _build_report_html(self) -> str:
        """One self-contained HTML document: each data-analysis result (in display order)
        with its tables and plots (plots are inline base64 PNGs, so the file is portable)."""

        parts = []
        for result_id in self.data_analysis_objects:
            result = RESULTS[result_id]
            parts.append(f"<h2>{html.escape(result.title)}</h2>")
            parts.append(self.data_analysis_objects[result_id].preamble_html())
            for element in result.result_elements:
                if isinstance(element, (HTMLTableV2, PlotV2)):
                    parts.append(element.get_html())
                parts.append("<br><br>")
            parts.append("<hr>")
        return HTML.page("".join(parts))

    def copy_all_results(self):
        """Copy every data-analysis result (in display order) to the clipboard as one HTML
        document -- the concatenation of each study's tables and plots."""
        mime_data = QMimeData()
        mime_data.setHtml(self._build_report_html())
        QGuiApplication.clipboard().setMimeData(mime_data)

    def export_report_html(self):
        """Save every data-analysis result as a single self-contained .html file (tables +
        inline plots), openable directly in Word or a browser."""
        file_path = ask_save_path(self.widget, "Export Report (HTML)", "", "HTML files (*.html)", ".html")
        if not file_path:
            return
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(self._build_report_html())
        except Exception as e:
            show_export_error(self.widget, file_path, e)

    def move_data_analysis(self, result_id, delta):
        """Reorder an analysis card up/down. Analyses are leaves (not in the data chain), so
        this is purely the visual order in the analysis column."""
        ids = list(self.data_analysis_objects.keys())
        if result_id not in ids:
            return
        i = ids.index(result_id)
        j = i + delta
        if j < 0 or j >= len(ids):
            return
        ids[i], ids[j] = ids[j], ids[i]
        for rid in ids:
            widget = self.data_analysis_objects[rid].widget
            self.data_analysis_container_layout.removeWidget(widget)
            self.data_analysis_container_layout.addWidget(widget)
        self.data_analysis_objects = {rid: self.data_analysis_objects[rid] for rid in ids}
        self.root_class.mark_dirty()

    def duplicate_data_analysis(self, result_id):
        """Create an independent copy of an analysis study (same type + settings), compute it,
        and focus it."""
        source = RESULTS[result_id]
        new_id = get_unique_result_id()
        RESULTS[new_id] = type(source)(
            unique_id=new_id,
            settings_panel_index=source.settings_panel_index,
            config=copy.deepcopy(source.config),
        )
        # Carry over the analysis's inline filters as an independent copy.
        RESULTS[new_id].inline_filters = copy.deepcopy(getattr(source, "inline_filters", []) or [])
        self.add_data_analysis(new_id, collapse_tables=True)
        panel = self.root_class.settings_panel.panels[source.settings_panel_index]
        panel.configure(new_id)
        panel.recalculate()
        # The look of its plots and tables too.
        for name, element in RESULTS[new_id].old_result_elements.items():
            if name in source.old_result_elements:
                element.load_settings_from(source.old_result_elements[name])
        self.refresh_result(new_id)
        self.activate_result(new_id, None)  # its settings too: another study's may be on screen

    def scroll_to_result(self, result_id):
        """Bring a (just-added) study into view, animating the scroll when possible. Aligns the
        study's bottom edge to the viewport, so a freshly created card is fully in view."""
        obj = self.get_result_object(result_id)
        if obj is None or self.restoring:
            return

        def scroll():
            # The card may be gone by now (failed import, quick delete); touching its widget would
            # crash the application.
            if self.get_result_object(result_id) is obj:
                self._animate_scroll_to(obj.widget, align_bottom=True)

        # Defer one tick so the new card has a real geometry to scroll to.
        QTimer.singleShot(0, scroll)

    def reveal_result(self, result_id, height_before=0):
        """After a recalculation the user asked for: scroll to the top of the study when little of it is
        in view (an empty card that has just been filled grows below the visible area). A study that grew
        past the bottom edge (a plot was switched on) moves up to show what was added. Otherwise a study
        the user is already looking at does not move."""
        obj = self.get_result_object(result_id)
        if obj is None:
            return

        def scroll(last_height=None, checks_left=5):
            if self.get_result_object(result_id) is not obj:  # deleted meanwhile
                return
            height = obj.widget.height()
            if height != last_height and checks_left:  # tables and plots are still being laid out
                QTimer.singleShot(100, lambda: scroll(height, checks_left - 1))
                return
            viewport_height = self.widget.viewport().height()
            top = obj.widget.mapTo(self.widget.viewport(), QPoint(0, 0)).y()
            visible = min(top + height, viewport_height) - max(top, 0)
            grew_out_of_view = height > height_before and top > 0 and top + height > viewport_height
            if visible < min(height, viewport_height // 2) or grew_out_of_view:
                self._animate_scroll_to(obj.widget, align_bottom=grew_out_of_view and height <= viewport_height)

        QTimer.singleShot(50, scroll)

    def scroll_position(self) -> int:
        return self.widget.verticalScrollBar().value()

    def restore_scroll_position(self, value):
        """Return to a scroll position after the cards were rebuilt. While they are laid out, the range shrinks to
        nothing for a moment and grows again, which would leave the list at the top."""
        bar = self.widget.verticalScrollBar()

        def apply(*_):
            bar.setValue(value)

        def stop():
            if shiboken6.isValid(bar):
                bar.rangeChanged.disconnect(apply)

        apply()
        bar.rangeChanged.connect(apply)
        QTimer.singleShot(1000, stop)

    def _animate_scroll_to(self, target_widget, align_bottom=False):
        """The target is measured again at every step: a card that has just been filled may still be
        getting its final height, and the scroll range grows with it."""
        if self._scroll_animation is not None:
            self._scroll_animation.stop()
        bar = self.widget.verticalScrollBar()
        start = bar.value()

        def step(progress):
            # The study was deleted meanwhile. A removed card is detached first and deleted later, and
            # mapTo() crashes the application on a widget that is no longer inside the scroll area.
            if not shiboken6.isValid(target_widget) or not self.widget_in_scroll_area.isAncestorOf(target_widget):
                animation.stop()
                return
            top = target_widget.mapTo(self.widget_in_scroll_area, QPoint(0, 0)).y()
            if align_bottom:
                top = top + target_widget.height() - self.widget.viewport().height()
            target = max(bar.minimum(), min(top, bar.maximum()))
            bar.setValue(round(start + (target - start) * progress))

        animation = QVariantAnimation(self.widget)
        animation.setDuration(300)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        animation.valueChanged.connect(step)
        # Keep a reference so the animation is not garbage-collected mid-flight.
        self._scroll_animation = animation
        animation.start()

    def get_result_object(self, result_id):
        return (
            self.data_analysis_objects.get(result_id)
            or self.data_processing_objects.get(result_id)
            or self.raw_data_objects.get(result_id)
        )

    def refresh_result(self, result_id, result_element_id=None):
        result_object = self.get_result_object(result_id)
        if result_element_id is not None:
            result_object.refresh_element(result_element_id)
            return
        result_object.refresh()
        if result_id == self.focused_result_id and self.focused_result_element_id is not None:
            self._reselect_element()

    def _reselect_element(self):
        """The card of the selected table or plot was rebuilt: point the settings at the new one, or go back
        to the study if there is no such element anymore."""
        result_id, element_id = self.focused_result_id, self.focused_result_element_id
        elements = RESULTS[result_id].result_elements
        if element_id >= len(elements):
            self.activate_result(result_id, None)
            return
        self.get_result_object(result_id).set_focus(element_id)
        panel = self.root_class.settings_panel.panels[elements[element_id].settings_panel_index]
        if panel.result_element is not elements[element_id]:
            panel.configure(result_id, element_id)

    def delete_result(self, result_id):
        """Delete a study and refresh the rest of the chain, because removing a step changes
        what downstream 'Auto' sources resolve to. Downstream data-processing steps and all
        analyses are recomputed (auto-recalculate on) or marked stale (off). Deleting an
        analysis cascades to nothing (analyses are leaves, not in the chain)."""
        self.root_class.action_activate_home_panel()
        # Capture dependents while the node is still in the chain.
        dependents = self._dependent_ids(result_id) if result_id in DATA_MANAGER.data_chain else []

        self.root_class.autosave.remember_result(result_id)
        self.remove_result(result_id)
        RESULTS.pop(result_id, None)
        DATA_MANAGER.try_to_remove_result(result_id)

        survivors = [rid for rid in dependents if rid in RESULTS]
        if not survivors:
            return
        # Downstream data-processing studies always recompute; analyses honor Auto-recalculate.
        dp_survivors = [rid for rid in survivors if rid in self.data_processing_objects]
        analysis_survivors = [rid for rid in survivors if rid in self.data_analysis_objects]
        self._cascading = True
        try:
            for rid in dp_survivors:
                self._recompute_result(rid)
            if self.auto_recalculate:
                for rid in analysis_survivors:
                    self._recompute_result(rid)
        finally:
            self._cascading = False
        if not self.auto_recalculate:
            for rid in analysis_survivors:
                self._mark_stale(rid)

    def update_focus(self, result_id, result_element_id=None):
        if self.focused_result_id is not None:
            self.get_result_object(self.focused_result_id).remove_focus(self.focused_result_element_id)

        self.focused_result_id = result_id
        self.focused_result_element_id = result_element_id
        if result_id is not None:
            self.get_result_object(result_id).set_focus(result_element_id)

    @log_method
    def activate_result(self, result_id, result_element_id):
        logging.warning(f"Activating result {result_id} with element {result_element_id}")
        if result_element_id is None:
            if result_id is None:
                if len(RESULTS) == 0:
                    self.parent_class.action_activate_panel_by_index(
                        PanelRegistry.HOME_INITIAL.settings_stacked_widget_index
                    )
                else:
                    self.parent_class.action_activate_panel_by_index(PanelRegistry.HOME.settings_stacked_widget_index)
            else:
                self.parent_class.settings_panel.panels[RESULTS[result_id].settings_panel_index].configure(result_id)
                self.parent_class.action_activate_panel_by_index(RESULTS[result_id].settings_panel_index)
        else:
            self.parent_class.action_activate_panel_by_index(
                RESULTS[result_id].result_elements[result_element_id].settings_panel_index
            )
            self.parent_class.settings_panel.panels[
                RESULTS[result_id].result_elements[result_element_id].settings_panel_index
            ].configure(result_id, result_element_id)
        self.update_focus(result_id, result_element_id)

    def remove_result(self, result_id):
        self.root_class.mark_dirty()
        obj = self.get_result_object(result_id)

        if result_id in self.data_analysis_objects:
            layout = self.data_analysis_container_layout
            del self.data_analysis_objects[result_id]
        elif result_id in self.data_processing_objects:
            layout = self.data_processing_container_layout
            del self.data_processing_objects[result_id]
        elif result_id in self.raw_data_objects:
            layout = self.raw_data_container_layout
            del self.raw_data_objects[result_id]
            self.start_view.setVisible(not self.raw_data_objects)
        else:
            return
        layout.removeWidget(obj.widget)
        obj.widget.setParent(None)
        obj.widget.deleteLater()

        if self.focused_result_id == result_id:
            self.focused_result_id = None
            self.focused_result_element_id = None
        self.activate_result(None, None)
