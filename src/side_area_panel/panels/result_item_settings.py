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

import qtawesome as qta
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.common.constant import RTRIANGLE
from src.common.decorators import log_method
from src.common.messages import Message, MessageType
from src.common.progress import with_progress
from src.common.theme import Themes, plot_theme
from src.common.ui_constructor import create_tool_button_qta
from src.pyside_ext.controls import flat_button
from src.pyside_ext.elements.utility.primitive_elements import QWidgetClickable
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.modules.common.result.html_result import HTMLTableV2
from src.side_area_panel.modules.common.result.plot_result import PlotV2
from src.side_area_panel.modules.common.result.registry import RESULTS
from src.side_area_panel.panels.base import BasePanel
from src.side_area_panel.panels.result_item_settings_classes import ValueNamesSetting

_PREVIEW_SIZE = QSize(58, 40)
_PRESETS_PER_ROW = 3


def _theme_preview(theme: Themes, ratio) -> QPixmap:
    """A tiny plot (three bars and a line) in the look of a style preset."""
    look = plot_theme(theme)
    width, height = _PREVIEW_SIZE.width(), _PREVIEW_SIZE.height()
    pixmap = QPixmap(int(width * ratio), int(height * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    page = QPainterPath()
    page.addRoundedRect(QRectF(0, 0, width, height), 3, 3)
    painter.fillPath(page, QColor(*look.background_color))
    base = height - 6
    for i, bar_height in enumerate((13, 24, 18)):
        color = QColor(*look.palette[i])
        color.setAlpha(max(look.bar_fill_alpha, 90))
        painter.fillRect(QRectF(11 + i * 14, base - bar_height, 9, bar_height), color)
    painter.setPen(QPen(QColor(*look.palette[0]), 1.6))
    painter.drawPolyline([QPointF(12, 22), QPointF(24, 12), QPointF(36, 15), QPointF(50, 7)])
    painter.setPen(QPen(QColor(*look.frame_color), 1))
    painter.drawLine(QPointF(7, 5), QPointF(7, base))
    painter.drawLine(QPointF(7, base), QPointF(width - 5, base))
    painter.end()
    return pixmap


class ResultItemSettingsV2(BasePanel):
    """Settings of one plot or table: a single scrolling page of sections that fold."""

    def setup_ui(self):
        self.setup(stretch=False, label="Settings")
        self._folded = set()  # titles of folded sections; kept while switching between plots
        self._undo_styles = None  # the styles replaced by the last "Apply to all plots"
        self._preset_buttons = {}
        self._rows = []
        self._page = None

        # The Back button here goes *up* to the parent study (not home), so give it an
        # "up to parent" icon rather than the generic back/close arrow.
        self._cancel_button.setIcon(qta.icon("mdi6.arrow-up-left"))
        self._cancel_button.setToolTip("Back to study")

        # "Reset to defaults" lives in the navigation bar; only shown for plots.
        self._reset_button = create_tool_button_qta(
            parent=self.widget, icon_path="mdi6.restore", icon_size=QSize(24, 24)
        )
        self._reset_button.setToolTip("Restore all defaults")
        self._reset_button.clicked.connect(self.reset_element)
        self._navigation_widget_layout.addWidget(self._reset_button)
        self._reset_button.hide()

    # ----- building the page -----
    @log_method
    def configure(self, result_id, element_id):
        is_same_element = self._page is not None and (result_id, element_id) == (self.result_id, self.element_id)
        self.result_id = result_id
        self.element_id = element_id
        self.result_element = RESULTS[result_id].result_elements[element_id]
        is_plot = isinstance(self.result_element, PlotV2)
        self._reset_button.setVisible(is_plot)
        if not is_same_element:
            self._undo_styles = None

        # Breadcrumb title: a short study name + the element kind, e.g. "Correlation > Plot".
        study_title = str(RESULTS[result_id].title or "")
        short_title = study_title if len(study_title) <= 15 else study_title[:15] + "..."
        kind = "Table" if isinstance(self.result_element, HTMLTableV2) else "Plot"
        self._label.setText(f"{short_title} {RTRIANGLE} {kind}")

        scroll_position = self.scroll_area.verticalScrollBar().value() if is_same_element else 0
        if self._page is not None:
            self._page.hide()
            self._page.deleteLater()
        self._page = QWidget(self.widget_for_elements)
        layout = QVBoxLayout(self._page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self._rows = []
        if is_plot:
            self._add_section(layout, "Style", self._fill_style_section)
        for title, rows in self.result_element.settings_sections():
            if any(row.is_visible() for row in rows):
                self._add_section(layout, title, lambda body, box, r=rows: self._fill_rows(body, box, r))
        layout.addStretch(1)
        self.widget_for_elements_layout.addWidget(self._page)
        self.widget_for_elements_layout.activate()
        QTimer.singleShot(0, lambda: self.scroll_area.verticalScrollBar().setValue(scroll_position))

    def _add_section(self, page_layout, title, fill):
        header = QWidgetClickable(self._page)
        header.setCursor(Qt.CursorShape.PointingHandCursor)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 8, 0, 8)
        header_layout.setSpacing(4)
        chevron = QLabel(header)
        header_layout.addWidget(chevron)
        name = QLabel(title, header)
        set_stylesheet(name, css(font_weight="bold"))
        header_layout.addWidget(name, 1)

        body = QWidget(self._page)
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(4, 0, 0, 12)
        body_layout.setSpacing(5)
        fill(body, body_layout)

        def show_state():
            is_open = title not in self._folded
            body.setVisible(is_open)
            icon = "mdi6.chevron-down" if is_open else "mdi6.chevron-right"
            chevron.setPixmap(qta.icon(icon, color=Style.Color.SecondaryText.value).pixmap(18, 18))

        def toggle():
            self._folded.symmetric_difference_update({title})
            show_state()

        header.clicked.connect(toggle)
        show_state()
        if page_layout.count():
            line = QFrame(self._page)
            line.setFixedHeight(1)
            set_stylesheet(line, css(background_color=Style.Color.BorderElevated, border="none"))
            page_layout.addWidget(line)
        page_layout.addWidget(header)
        page_layout.addWidget(body)

    def _fill_rows(self, body, body_layout, rows):
        for row in rows:
            row.inject(parent_widget=body, handler=self.handler, element_id=str(self.element_id))
            if isinstance(row, ValueNamesSetting):
                row.find_others = self._plots_with_values
                row.on_changed = self._labels_renamed
            row.setup()
            row.widget.setVisible(row.is_visible())
            body_layout.addWidget(row.widget)
            self._rows.append(row)

    # ----- style presets -----
    def _fill_style_section(self, body, body_layout):
        presets = QGridLayout()
        presets.setSpacing(4)
        self._preset_buttons = {}
        for i, theme in enumerate(Themes):
            button = QToolButton(body)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setIcon(QIcon(_theme_preview(theme, body.devicePixelRatioF())))
            button.setIconSize(_PREVIEW_SIZE)
            button.setText(theme.value)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(f"Give this plot the {theme.value} style")
            button.clicked.connect(lambda _=False, t=theme: self._apply_theme(t))
            presets.addWidget(button, i // _PRESETS_PER_ROW, i % _PRESETS_PER_ROW)
            self._preset_buttons[theme] = button
        body_layout.addLayout(presets)
        self._show_current_preset()

        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        apply_button = flat_button(
            "Apply to all plots...", body, tooltip="Give other plots the colors, fonts, sizes and lines of this one"
        )
        apply_button.clicked.connect(lambda _=False: self._open_apply_menu(apply_button))
        buttons.addWidget(apply_button, 1)
        if self._undo_styles is not None:
            count = len(self._undo_styles)
            undo_button = flat_button("Undo", body, tooltip=f"Give {count} changed plots their previous look back")
            undo_button.clicked.connect(lambda _=False: self._undo_apply())
            buttons.addWidget(undo_button)
        body_layout.addLayout(buttons)

    def _show_current_preset(self):
        current = self.result_element.palette.get_current_value()
        for theme, button in self._preset_buttons.items():
            is_current = theme.value == current
            set_stylesheet(
                button,
                css(
                    color=Style.Color.Text,
                    background_color=Style.Color.Selection if is_current else "transparent",
                    border=f"1px solid {Style.Color.Highlight if is_current else Style.Color.BorderElevated}",
                    border_radius=Style.General.border_radius_small,
                    padding="4px 0px 2px 0px",
                ),
                css("#id:hover", border_color=Style.Color.Highlight),
            )

    def _apply_theme(self, theme):
        self._commit_typing()
        self.result_element.apply_theme(theme)
        self._redraw([(self.result_id, self.element_id)])
        self.configure(self.result_id, self.element_id)

    def _other_plots(self, result_ids):
        return [
            (result_id, element_id)
            for result_id in result_ids
            for element_id, element in enumerate(RESULTS[result_id].result_elements)
            if isinstance(element, PlotV2) and element is not self.result_element
        ]

    def _plots_with_values(self, values):
        plots = [(target, RESULTS[target[0]].result_elements[target[1]]) for target in self._other_plots(list(RESULTS))]
        return [(target, plot.value_names) for target, plot in plots if not set(values).isdisjoint(plot.named_values())]

    def _labels_renamed(self, other_plots):
        self._redraw([(self.result_id, self.element_id), *other_plots])
        self.configure(self.result_id, self.element_id)

    def _open_apply_menu(self, button):
        menu = QMenu(button)
        for text, result_ids in (("in this study", [self.result_id]), ("in the project", list(RESULTS))):
            targets = self._other_plots(result_ids)
            noun = "plot" if len(targets) == 1 else "plots"
            action = menu.addAction(f"{len(targets)} other {noun} {text}")
            action.setEnabled(bool(targets))
            action.triggered.connect(lambda _=False, t=targets: self._apply_style_to(t))
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    def _apply_style_to(self, targets):
        self._commit_typing()
        self._undo_styles = {}
        for result_id, element_id in targets:
            plot = RESULTS[result_id].result_elements[element_id]
            self._undo_styles[result_id, element_id] = (
                plot,
                {name: setting.get_current_value() for name, setting in plot.named_settings().items()},
            )
            plot.copy_style_from(self.result_element)
        self._redraw(targets)
        self.configure(self.result_id, self.element_id)

    def _undo_apply(self):
        self._commit_typing()
        targets = []
        for (result_id, element_id), (plot, values) in self._undo_styles.items():
            elements = RESULTS[result_id].result_elements if result_id in RESULTS else []
            if element_id >= len(elements) or elements[element_id] is not plot:
                continue  # deleted or recalculated since
            for name, setting in plot.named_settings().items():
                setting.set_current_value(values[name])
            targets.append((result_id, element_id))
        self._undo_styles = None
        self._redraw(targets)
        self.configure(self.result_id, self.element_id)

    # ----- changes -----
    def _commit_typing(self):
        """Finish an edit in a field that still has the focus, so that it cannot overwrite what comes next."""
        focused = self.widget.window().focusWidget()
        if focused is not None and self.widget.isAncestorOf(focused):
            focused.clearFocus()

    def _redraw(self, targets):
        for result_id, element_id in with_progress(targets, progress_bar=self.root_class.settings_panel.progress_bar):
            self.root_class.main_area_panel.refresh_result(result_id, element_id)
        self.root_class.mark_dirty()

    @log_method
    def reset_element(self):
        self._commit_typing()
        self.result_element.reset_to_defaults()
        self._redraw([(self.result_id, self.element_id)])
        self.configure(self.result_id, self.element_id)

    @log_method
    def back_button_pressed(self):
        # Go up to the parent study (focus it and show its settings panel) rather than home.
        self.root_class.main_area_panel.activate_result(self.result_id, None)

    @log_method
    def handler(self, message: Message):
        if message.message_type == MessageType.EDITING_FINISHED:
            for row in self._rows:  # one setting can make another one relevant
                row.widget.setVisible(row.is_visible())
            self._redraw([(self.result_id, self.element_id)])
            return
        super().handler(message)
