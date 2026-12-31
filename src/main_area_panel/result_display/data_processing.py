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


import html

import qtawesome as qta
from PySide6.QtCore import QSize, QTimer
from PySide6.QtGui import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout

from src.common.constant import DOT, TIMES
from src.common.decorators import log_method
from src.common.ui_constructor import create_simple_tool_button_qta
from src.main_area_panel.data_viewer.data_viewer import InlineDataTable, view_data_popup
from src.main_area_panel.result_display.base import BaseResultDisplay
from src.main_area_panel.result_display.elements.result_label import EditableTitle
from src.main_area_panel.result_display.export import export_data_to_excel
from src.main_area_panel.show_in_main_area_popup import view_text_in_popup
from src.pyside_ext.elements.toggle_switch import ToggleSwitch
from src.pyside_ext.elements.utility.layout_helpers import empty_widget, widget_in_layout
from src.pyside_ext.elements.utility.primitive_elements import ElidedLabelClickable, QLabelClickable, QWidgetClickable
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.modules.common.result.registry import RESULTS


class DataProcessingResultDisplay(BaseResultDisplay):
    def __init__(self, parent_widget, parent_class, root_class, label_text: str, result_id):
        super().__init__(parent_widget, parent_class, root_class)
        self.result_id = result_id

        self.widget, self.layout = empty_widget(
            widget_class=QWidgetClickable,
            parent=self.parent_widget,
            inner_layout_class=QVBoxLayout,
            setup=lambda w, l: [
                l.setContentsMargins(8, 2, 8, 2),
                l.setSpacing(0),
                # Hug content vertically: never grab viewport slack (which otherwise leaves the
                # collapsed card tall and empty); the scroll area's trailing stretch holds the slack.
                w.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum),
                w.clicked.connect(lambda: self.activate_result(self.result_id, None)),
            ],
        )

        # One compact band: [view data] [title + info] [actions] [toggle].
        self.body_widget, self.body_layout = empty_widget(
            widget_class=QWidgetClickable,
            parent=self.widget,
            outer_layout=self.layout,
            inner_layout_class=QHBoxLayout,
            setup=lambda w, l: [
                w.clicked.connect(lambda: self.activate_result(self.result_id, None)),
                w.doubleClicked.connect(self.toggle_collapsed),
                l.setContentsMargins(6, 4, 6, 4),
                l.setSpacing(10),
            ],
        )

        # Same leading table glyph as the Raw Data card, with the same behaviour: a click opens the
        # full-view data popup.
        self.popup_button = widget_in_layout(
            widget=QLabelClickable(self.body_widget),
            layout=self.body_layout,
            alignment=Qt.AlignmentFlag.AlignVCenter,
            setup=lambda w, l: [
                w.setPixmap(qta.icon("mdi6.table-large", color=Style.Color.SecondaryText.value).pixmap(22, 22)),
                w.setFixedWidth(26),
                w.setCursor(Qt.CursorShape.PointingHandCursor),
                w.setToolTip("Open full view"),
                w.clicked.connect(self._view_data),
            ],
        )

        # Title and description stacked next to the view button (no separate row).
        self.text_widget, self.text_layout = empty_widget(
            widget_class=QWidgetClickable,
            parent=self.body_widget,
            inner_layout_class=QVBoxLayout,
            setup=lambda w, l: [
                l.setContentsMargins(0, 0, 0, 0),
                l.setSpacing(2),
                w.clicked.connect(lambda: self.activate_result(self.result_id, None)),
                w.doubleClicked.connect(self.toggle_collapsed),
            ],
        )
        self.body_layout.addWidget(self.text_widget, 1)

        # Editable title in a [title][stretch] row: clicking the title renames it; clicking the
        # stretch beside it falls through and still activates the card.
        self.title_row, self.title_row_layout = empty_widget(
            widget_class=QWidgetClickable,
            parent=self.text_widget,
            outer_layout=self.text_layout,
            inner_layout_class=QHBoxLayout,
            setup=lambda w, l: [
                l.setContentsMargins(0, 0, 0, 0),
                l.setSpacing(8),
                w.clicked.connect(lambda: self.activate_result(self.result_id, None)),
                w.doubleClicked.connect(self.toggle_collapsed),
            ],
        )
        self.label = widget_in_layout(
            widget=EditableTitle(
                parent=self.title_row,
                result_id=result_id,
                suffix_fn=lambda: f" [Data{result_id}]",
                on_rename=self.root_class.mark_dirty,
            ),
            layout=self.title_row_layout,
        )

        # Compact "rows x cols" output-shape pill -- mirrors the Raw Data card.
        self.badge = widget_in_layout(
            widget=QLabel(self.title_row),
            layout=self.title_row_layout,
            alignment=Qt.AlignmentFlag.AlignVCenter,
            setup=lambda w, l: [
                set_stylesheet(
                    w,
                    css(
                        color=Style.Color.SecondaryText,
                        background_color=Style.Color.BackgroundElevated,
                        border_radius="9px",
                        padding="1px 8px",
                        font_size=Style.FontSize.smallest,
                    ),
                ),
            ],
        )

        # Compact status chip in the title row (the reading path): "Failed" (red) / "Warning"
        # (amber) -- apparent at a glance without the old wrapping red paragraph, and not alarming
        # enough to read as a hard blocker. Hover shows the full message; a click copies it.
        self.status_chip = widget_in_layout(
            widget=QLabelClickable(self.title_row),
            layout=self.title_row_layout,
            alignment=Qt.AlignmentFlag.AlignVCenter,
            setup=lambda w, l: [
                w.setVisible(False),
                w.setCursor(Qt.CursorShape.PointingHandCursor),
                w.setToolTip("Click for details"),
                w.clicked.connect(self.show_status_popup),
            ],
        )
        self.title_row_layout.addStretch()

        # One muted summary line (what the step did), always on a single line -- any overflow is
        # cut off with an ellipsis (Ignored width policy gives it only the leftover space). Matches the Raw Data
        # card's metadata line.
        self.summary_label = widget_in_layout(
            widget=ElidedLabelClickable(self.text_widget),
            layout=self.text_layout,
            setup=lambda w, l: [
                w.setWordWrap(False),
                w.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred),
                set_stylesheet(w, css(color=Style.Color.SecondaryText, font_size=Style.FontSize.smallest)),
                w.clicked.connect(lambda: self.activate_result(self.result_id, None)),
                w.doubleClicked.connect(self.toggle_collapsed),
            ],
        )

        # Current error/warning state (populated by refresh; "" / None when the step is fine).
        self._status_text = ""
        self._status_title = ""
        self._status_color = Style.Color.Danger.value
        self.status_popup = None

        # Enable/disable toggle for toggleable results (e.g. the Filter module). It sits to
        # the left of the small action icons in the top row.
        self.toggle_button = None
        if getattr(RESULTS[self.result_id], "toggleable", False):
            self.toggle_button = widget_in_layout(
                widget=ToggleSwitch(self.body_widget),
                layout=self.body_layout,
                alignment=Qt.AlignmentFlag.AlignVCenter,
                setup=lambda w, l: [
                    w.setToolTip("Enable / disable this step"),
                    w.toggled.connect(self.toggle_enabled),
                ],
            )

        # Action buttons, top-right.
        self.actions_widget, self.actions_layout = empty_widget(
            widget_class=QWidgetClickable,
            parent=self.body_widget,
            inner_layout_class=QHBoxLayout,
            setup=lambda w, l: [
                l.setContentsMargins(0, 0, 0, 0),
                l.setSpacing(2),
            ],
        )
        self.body_layout.addWidget(self.actions_widget, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.move_up_button = widget_in_layout(
            widget=create_simple_tool_button_qta(
                parent=self.actions_widget,
                icon_path="mdi6.arrow-up",
                icon_size=QSize(20, 20),
            ),
            layout=self.actions_layout,
            setup=lambda w, l: [
                w.setToolTip("Move up"),
                w.clicked.connect(lambda: self.parent_class.move_data_processing(self.result_id, -1)),
            ],
        )

        self.move_down_button = widget_in_layout(
            widget=create_simple_tool_button_qta(
                parent=self.actions_widget,
                icon_path="mdi6.arrow-down",
                icon_size=QSize(20, 20),
            ),
            layout=self.actions_layout,
            setup=lambda w, l: [
                w.setToolTip("Move down"),
                w.clicked.connect(lambda: self.parent_class.move_data_processing(self.result_id, 1)),
            ],
        )

        self.recalculate_button = widget_in_layout(
            widget=create_simple_tool_button_qta(
                parent=self.actions_widget,
                icon_path="ph.arrows-clockwise-bold",
                icon_size=QSize(20, 20),
            ),
            layout=self.actions_layout,
            setup=lambda w, l: [
                w.setToolTip("Recalculate"),
                w.clicked.connect(self.recalculate),
            ],
        )

        self.info_button = widget_in_layout(
            widget=create_simple_tool_button_qta(
                parent=self.actions_widget,
                icon_path="mdi6.information-outline",
                icon_size=QSize(20, 20),
            ),
            layout=self.actions_layout,
            setup=lambda w, l: [
                w.setToolTip("About this step (description & methodology)"),
                w.clicked.connect(self.show_description_popup),
            ],
        )
        self.description_popup = None

        self.open_button = widget_in_layout(
            widget=create_simple_tool_button_qta(
                parent=self.actions_widget,
                icon_path="mdi6.arrow-expand-all",
                icon_size=QSize(20, 20),
            ),
            layout=self.actions_layout,
            setup=lambda w, l: [
                w.setToolTip("Open full view"),
                w.clicked.connect(self._view_data),
            ],
        )

        self.export_button = widget_in_layout(
            widget=create_simple_tool_button_qta(
                parent=self.actions_widget,
                icon_path="mdi6.microsoft-excel",
                icon_size=QSize(20, 20),
            ),
            layout=self.actions_layout,
            setup=lambda w, l: [
                w.setToolTip("Export to Excel"),
                w.clicked.connect(self.export_to_excel),
            ],
        )

        self.delete_button = widget_in_layout(
            widget=create_simple_tool_button_qta(
                parent=self.actions_widget,
                icon_path="mdi6.delete",
                icon_size=QSize(20, 20),
            ),
            layout=self.actions_layout,
            setup=lambda w, l: [
                w.setToolTip("Delete"),
                w.clicked.connect(self.delete),
            ],
        )
        self.deleting = False
        self.deleted = False

        self.collapsed = True
        self.collapse_button = widget_in_layout(
            widget=create_simple_tool_button_qta(
                parent=self.actions_widget,
                icon_path="mdi6.chevron-down",
                icon_size=QSize(22, 22),
            ),
            layout=self.actions_layout,
            setup=lambda w, l: [
                w.setToolTip("Collapse / expand"),
                w.clicked.connect(self.toggle_collapsed),
            ],
        )

        # The data grid, inline in the card body, shown when the card is expanded.
        self.inline_table = InlineDataTable(self.widget)
        # Dragging the grid's handle down to nothing collapses the card, like the header toggle.
        self.inline_table.on_collapse_request = lambda: self.set_collapsed(True, animate=True)
        self.layout.addWidget(self.inline_table)

        self.refresh()
        self.set_collapsed(True)
        self.remove_focus(None)

    def toggle_collapsed(self):
        was_collapsed = self.collapsed
        self.set_collapsed(not self.collapsed, animate=True)
        if was_collapsed:  # the user just expanded this card -> let the accordion setting react
            self.parent_class.on_card_user_expanded(self)

    def set_collapsed(self, collapsed: bool, animate: bool = False):
        """Collapsed: the compact header band only. Expanded: the same band plus the inline data
        grid. The error/warning icon (if any) stays in the band either way."""
        self.collapsed = collapsed
        self.collapse_button.setIcon(qta.icon("mdi6.chevron-down" if collapsed else "mdi6.chevron-up", color="#888"))
        self.inline_table.set_expanded(not collapsed, animate=animate)

    def _preview_data(self):
        """The data and the rows to highlight red for this step: a step that tracks removed rows
        (Filter / outliers) shows the full data with those rows in red; others show their output."""
        result = RESULTS[self.result_id]
        full_data = getattr(result, "full_data", None)
        removed = getattr(result, "removed_positions", None)
        if full_data is not None and full_data.n_columns() > 0 and removed:
            return full_data, removed
        return result.data, None

    def _view_data(self):
        """Open the data preview popup (the same data the inline grid shows)."""
        data, highlight = self._preview_data()
        view_data_popup(
            parent=self.root_class.main_area_panel.widget,
            data=data,
            highlight_rows=highlight,
        )

    @log_method
    def activate_result(self, result_id, result_element_id):
        self.parent_class.activate_result(result_id, result_element_id)

    def set_focus(self, result_element_id):
        set_stylesheet(
            self.widget,
            css(
                background_color=Style.Color.Background,
                border=Style.General.border_thin_selected,
                border_left=Style.General.border_thick_selected,
                border_radius=Style.General.border_radius_medium,
            ),
        )

    def remove_focus(self, result_element_id):
        set_stylesheet(
            self.widget,
            css(
                background_color=Style.Color.Background,
                border=Style.General.border_thin_unselected,
                border_left=Style.General.border_thick_unselected,
                border_radius=Style.General.border_radius_medium,
            ),
        )

    def refresh(self):
        result = RESULTS[self.result_id]
        self.label.refresh()  # in case a reset reverted the title to the module type name
        self.body_widget.show()
        data = result.data

        # Output shape -> compact pill beside the title (mirrors Raw Data); kept out of the
        # summary text so the summary stays a single tidy line.
        if data is not None:
            self.badge.setText(f"{data.n_rows()} {TIMES} {data.n_columns()}")
            self.badge.setToolTip(f"{data.n_rows()} rows {TIMES} {data.n_columns()} columns")
            self.badge.setVisible(True)
        else:
            self.badge.setVisible(False)

        # One muted line describing what the step did: the description with its line breaks
        # flattened to dot separators (a plain-text label would render <br> / newlines as hard
        # breaks and balloon the header).
        flat = (result.description or "").replace("<br/>", "\n").replace("<br>", "\n")
        parts = [p.strip() for p in flat.replace("&times;", TIMES).splitlines() if p.strip()]
        summary = f"  {DOT}  ".join(parts)
        self.summary_label.setText(summary)
        self.summary_label.setToolTip(f"<span>{'<br>'.join(map(html.escape, parts))}</span>")  # a long line is cut off
        self.summary_label.setVisible(bool(summary))

        # A validation error (red) or non-fatal warning (orange), shown as a small coloured chip in
        # the title row: the full text is the hover tooltip, and a click copies it to the clipboard.
        error = getattr(result, "error_message", "")
        warnings = getattr(result, "warnings", []) or []
        notes = getattr(result, "notes", []) or []
        if error and result.incomplete:
            self._status_text = error
            self._status_title, self._status_color = "Not set up yet", Style.Color.SecondaryText.value
            self._style_status_chip("Not set up yet", self._status_color)
        elif error:
            self._status_text = error
            self._status_title, self._status_color = "Error", Style.Color.Danger.value
            self._style_status_chip("Error", self._status_color)
        elif warnings:
            self._status_text = "\n\n".join(warnings + notes)
            self._status_title, self._status_color = "Warning", Style.Color.Warning.value
            self._style_status_chip("Warning", self._status_color)
        elif notes:
            self._status_text = "\n\n".join(notes)
            self._status_title, self._status_color = "Note", Style.Color.SecondaryText.value
            self._style_status_chip("Note", self._status_color)
        else:
            self._status_text = ""
        self.status_chip.setVisible(bool(self._status_text))

        self._update_toggle()
        preview_data, highlight = self._preview_data()
        self.inline_table.set_data(preview_data, highlight_rows=highlight)
        self.inline_table.set_expanded(not self.collapsed, animate=False)

    def _style_status_chip(self, text: str, color_hex: str):
        """A small bold chip tinted by severity -- coloured text on a faint wash of the same
        colour (apparent, but softer than a solid fill so it does not read as a hard blocker)."""
        self.status_chip.setText(text)
        r, g, b = (int(color_hex[i : i + 2], 16) for i in (1, 3, 5))
        set_stylesheet(
            self.status_chip,
            css(
                color=color_hex,
                background_color=f"rgba({r}, {g}, {b}, 0.18)",
                border_radius="8px",
                padding="1px 7px",
                font_size=Style.FontSize.smallest,
                font_weight="bold",
            ),
        )

    def show_status_popup(self):
        """Explain the error / warning in a dimmed popup (click-outside to close), wrapped across
        several lines for comfortable reading -- the chip is just the at-a-glance signal."""
        if not self._status_text:
            return
        body = html.escape(self._status_text).replace("\n", "<br>")
        doc = (
            f"<div style='color:{self._status_color}; font-weight:bold; font-size:14px; "
            f"margin-bottom:10px'>{self._status_title}</div>"
            f"<div style='line-height:150%'>{body}</div>"
        )

        self._close_status_popup()
        self.status_popup = view_text_in_popup(
            parent=self.root_class.main_area_panel.widget,
            html=doc,
            width=460,
            handler_on_close=self._on_status_popup_closed,
        )

    def _close_status_popup(self):
        popup = self.status_popup
        self.status_popup = None
        if popup is not None:
            popup.close()

    def _on_status_popup_closed(self):
        self.status_popup = None

    def _update_toggle(self):
        if self.toggle_button is None:
            return
        enabled = getattr(RESULTS[self.result_id].config, "enabled", True)
        # Reflect the state without re-triggering toggle_enabled.
        self.toggle_button.blockSignals(True)
        self.toggle_button.setChecked(bool(enabled))
        self.toggle_button.blockSignals(False)

    def toggle_enabled(self, checked: bool):
        self.root_class.commit_typing()  # it can replace the config
        RESULTS[self.result_id].config.enabled = bool(checked)
        # Round-trips enabled through the side panel (configure pushes it into the
        # hidden checkbox, recalculate reads it back) and refreshes this card.
        self.recalculate()

    def show_description_popup(self):
        """Show this step's methodology (falling back to its live summary) in a dimmed
        popup that closes on click-outside -- mirrors the analysis cards' info button."""
        result = RESULTS[self.result_id]
        html = getattr(result, "methodology", "") or getattr(result, "description", "") or ""

        self._close_description_popup()
        self.description_popup = view_text_in_popup(
            parent=self.root_class.main_area_panel.widget,
            html=html,
            width=560,
            handler_on_close=self._on_description_popup_closed,
        )

    def _close_description_popup(self):
        popup = self.description_popup
        self.description_popup = None
        if popup is not None:
            popup.close()

    def _on_description_popup_closed(self):
        self.description_popup = None

    def recalculate(self):
        self.root_class.main_area_panel.recalculate_result(self.result_id)

    def set_stale(self, stale: bool):
        """Flag this study as out of date (manual-recalculate mode): tint the Refresh button
        an alarm color and set the result's needs_update. Reset when it is recalculated."""
        RESULTS[self.result_id].needs_update = stale
        self.recalculate_button.setIcon(qta.icon("ph.arrows-clockwise-bold", color="#e0a030" if stale else "#888"))

    def export_to_excel(self):
        export_data_to_excel(self.widget, RESULTS[self.result_id].data)

    def delete(self):
        if not self.deleting:
            self.delete_button.setIcon(qta.icon("mdi6.delete-alert", color="#AF4C50"))
            self.deleting = True
            QTimer.singleShot(1500, self.delete_button, lambda: self.set_not_deleting())
        else:
            self.deleted = True
            self.parent_class.delete_result(self.result_id)

    def set_not_deleting(self):
        if self.deleted:
            return
        self.delete_button.setIcon(qta.icon("mdi6.delete", color="#888"))
        self.deleting = False
