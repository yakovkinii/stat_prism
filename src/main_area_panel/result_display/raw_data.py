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


import os

import qtawesome as qta
from PySide6.QtCore import QSize
from PySide6.QtGui import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout

from src.common.constant import DOT, TIMES
from src.common.decorators import log_method
from src.common.ui_constructor import create_simple_tool_button_qta
from src.main_area_panel.data_viewer.data_viewer import InlineDataTable, view_data_popup
from src.main_area_panel.result_display.base import BaseResultDisplay
from src.main_area_panel.result_display.elements.result_label import ResultLabel
from src.main_area_panel.result_display.export import export_data_to_excel
from src.pyside_ext.elements.utility.layout_helpers import empty_widget, widget_in_layout
from src.pyside_ext.elements.utility.primitive_elements import ElidedLabelClickable, QLabelClickable, QWidgetClickable
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.modules.common.result.registry import RESULTS


class RawDataResultDisplay(BaseResultDisplay):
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

        # Header band: [type glyph] [title + metadata] ... [actions].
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

        # A small muted glyph marks this as a data source (replaces the old oversized eye button).
        # Clickable, opening the full-view popup -- old users reach for this icon to see the data.
        self.leading_icon = widget_in_layout(
            widget=QLabelClickable(self.body_widget),
            layout=self.body_layout,
            alignment=Qt.AlignmentFlag.AlignVCenter,
            setup=lambda w, l: [
                w.setPixmap(qta.icon("mdi6.table-large", color=Style.Color.SecondaryText.value).pixmap(22, 22)),
                w.setFixedWidth(26),
                w.setCursor(Qt.CursorShape.PointingHandCursor),
                w.setToolTip("Open full view"),
                w.clicked.connect(
                    lambda: view_data_popup(
                        parent=self.root_class.main_area_panel.widget,
                        data=RESULTS[self.result_id].data,
                    )
                ),
            ],
        )

        # Title and the one-line metadata, stacked.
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

        # Title row: brand-gold title followed by a subtle rows x cols pill.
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
            widget=ResultLabel(parent=self.title_row, label_text=label_text),
            layout=self.title_row_layout,
            setup=lambda w, l: [
                w.clicked.connect(lambda: self.activate_result(self.result_id, None)),
                w.setFont(Style.font_study_title),
                set_stylesheet(w, css(color=Style.Color.TitleBrand)),
            ],
        )

        # Compact "rows x cols" pill -- the dataset shape at a glance.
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
        self.title_row_layout.addStretch(1)

        # One muted metadata line: file name + timestamp (full path on hover). Ignored width
        # policy shortens a long name instead of stretching the card.
        self.meta_label = widget_in_layout(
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

        # Compact ghost-icon action row, right-aligned.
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

        self.open_button = widget_in_layout(
            widget=create_simple_tool_button_qta(
                parent=self.actions_widget,
                icon_path="mdi6.arrow-expand-all",
                icon_size=QSize(20, 20),
            ),
            layout=self.actions_layout,
            setup=lambda w, l: [
                w.setToolTip("Open full view"),
                w.clicked.connect(
                    lambda: view_data_popup(
                        parent=self.root_class.main_area_panel.widget,
                        data=RESULTS[self.result_id].data,
                    )
                ),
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
                w.clicked.connect(lambda: export_data_to_excel(self.widget, RESULTS[self.result_id].data)),
            ],
        )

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
        """Collapsed shows just the header band; expanded reveals the inline data grid below it
        (with a slide animation when toggled by the user)."""
        self.collapsed = collapsed
        self.collapse_button.setIcon(qta.icon("mdi6.chevron-down" if collapsed else "mdi6.chevron-up", color="#888"))
        self.inline_table.set_expanded(not collapsed, animate=animate)

    def show_loading(self, file_name: str):
        """A first import in progress: say so in the card instead of showing an empty frame."""
        self.meta_label.setText(f"Loading {file_name}...")
        self.badge.hide()
        self.actions_widget.hide()
        self.body_widget.show()

    def refresh(self):
        result = RESULTS[self.result_id]
        config = result.config
        if result.data is None:
            self.inline_table.set_data(None)
            return self.body_widget.hide()
        self.body_widget.show()
        self.badge.show()
        self.actions_widget.show()
        path = str(config.path)
        name = os.path.basename(path) or path
        created = "Created by hand" if result.data.n_columns() else "No data yet"
        self.meta_label.setText(f"   {DOT}   ".join(filter(None, [name or created, config.timestamp])))
        self.meta_label.setToolTip(path)
        rows, cols = result.data.n_rows(), result.data.n_columns()
        self.badge.setText(f"{rows} {TIMES} {cols}")
        self.badge.setToolTip(f"{rows} rows {TIMES} {cols} columns")
        self.inline_table.set_data(result.data)
        self.inline_table.set_expanded(not self.collapsed, animate=False)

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
