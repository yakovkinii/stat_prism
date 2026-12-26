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
import re
import sys

import qtawesome as qta
from PySide6 import QtCore
from PySide6.QtCore import QMimeData, Qt
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QMessageBox, QVBoxLayout

from src.common.decorators import log_method
from src.common.ui_constructor import create_simple_tool_button_qta
from src.main_area_panel.result_display.base import BaseResultDisplay
from src.main_area_panel.result_display.elements.result_element_label import ResultElementLabel
from src.pyside_ext.elements.utility.layout_helpers import empty_widget, widget_in_layout
from src.pyside_ext.elements.utility.primitive_elements import QLabelClickable, QWidgetClickable
from src.pyside_ext.markup import HTML, css
from src.pyside_ext.save_dialog import ask_save_path
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.modules.common.result.registry import RESULTS


class PlotResultElementDisplay(BaseResultDisplay):
    def __init__(self, parent_widget, parent_class, root_class, label_text: str, result_id, result_element_id):
        super().__init__(parent_widget, parent_class, root_class)
        self.result_id = result_id
        self.result_element_id = result_element_id

        self.widget, self.layout = empty_widget(
            widget_class=QWidgetClickable,
            parent=self.parent_widget,
            inner_layout_class=QVBoxLayout,
            setup=lambda w, l: [
                w.clicked.connect(lambda: self.activate_result(self.result_id, self.result_element_id)),
            ],
        )
        self.layout.setContentsMargins(5, 5, 5, 5)
        self.layout.setSpacing(5)

        self.header_widget, self.header_layout = empty_widget(
            widget_class=QWidgetClickable,
            parent=self.widget,
            outer_layout=self.layout,
            inner_layout_class=QHBoxLayout,
            setup=lambda w, l: [
                w.clicked.connect(lambda: self.activate_result(self.result_id, self.result_element_id)),
                l.setSpacing(5),
            ],
        )

        self.label = widget_in_layout(
            widget=ResultElementLabel(parent=self.header_widget, label_text=""),
            layout=self.header_layout,
            setup=lambda w, l: [
                w.clicked.connect(lambda: self.activate_result(self.result_id, self.result_element_id))
            ],
        )

        self.copy_button = widget_in_layout(
            widget=create_simple_tool_button_qta(
                parent=self.widget,
                icon_path="fa.copy",
                icon_size=QtCore.QSize(20, 20),
            ),
            layout=self.header_layout,
            alignment=Qt.AlignmentFlag.AlignTop,
            setup=lambda w, l: [
                w.setToolTip("Copy plot to clipboard"),
                w.clicked.connect(self.copy_plot),
            ],
        )

        self.save_button = widget_in_layout(
            widget=create_simple_tool_button_qta(
                parent=self.widget,
                icon_path="mdi6.download",
                icon_size=QtCore.QSize(20, 20),
            ),
            layout=self.header_layout,
            alignment=Qt.AlignmentFlag.AlignTop,
            setup=lambda w, l: [
                w.setToolTip("Save image..."),
                w.clicked.connect(self.open_save_menu),
            ],
        )

        self.zoom_button = widget_in_layout(
            widget=create_simple_tool_button_qta(
                parent=self.widget,
                icon_path="fa.search-plus",
                icon_size=QtCore.QSize(20, 20),
            ),
            layout=self.header_layout,
            alignment=Qt.AlignmentFlag.AlignTop,
            setup=lambda w, l: [
                w.setToolTip("Zoom plot"),
                w.clicked.connect(self.open_zoom),
            ],
        )

        self.image = widget_in_layout(
            widget=QLabelClickable(self.widget),
            layout=self.layout,
            setup=lambda w, l: [
                w.clicked.connect(lambda: self.activate_result(self.result_id, self.result_element_id)),
                w.doubleClicked.connect(self.open_zoom),
            ],
        )
        self.refresh()
        self.remove_focus(self.result_element_id)

    def open_zoom(self):
        # Select the plot (so its settings show) and open the zoom popup.
        self.activate_result(self.result_id, self.result_element_id)
        self.parent_class.set_display_element(self.result_element_id)

    def refresh(self):
        result_element = RESULTS[self.result_id].result_elements[self.result_element_id]
        # Render straight to a raster QImage (fast) and scale to the thumbnail width.
        pixmap = QPixmap.fromImage(result_element.render_qimage(dpi=100))
        if pixmap.width() > 0:
            ratio = self.image.devicePixelRatioF()  # all the pixels of a high-density display
            pixmap = pixmap.scaledToWidth(round(265 * ratio), Qt.TransformationMode.SmoothTransformation)
            pixmap.setDevicePixelRatio(ratio)
        self.image.setPixmap(pixmap)
        self.label.setText(result_element.display_title())

    @log_method
    def activate_result(self, result_id, result_element_id):
        self.parent_class.activate_result(result_id, result_element_id)

    def set_focus(self, focused_result_element_id):
        logging.warning(f"Setting focus on {self.result_id} with element {focused_result_element_id}")
        assert focused_result_element_id is not None
        set_stylesheet(
            self.widget,
            css(
                border=Style.General.border_thin_selected_element,
                border_radius=Style.General.border_radius_medium,
            ),
        )

    def remove_focus(self, focused_result_element_id):
        logging.warning(f"Removing focus from {self.result_id} with element {focused_result_element_id}")
        assert focused_result_element_id is not None
        set_stylesheet(
            self.widget,
            css(
                border=Style.General.border_thin_unselected,
                border_radius=Style.General.border_radius_medium,
            ),
        )

    def open_save_menu(self):
        menu = QMenu(self.save_button)
        for text, extension, dpi in (
            ("PNG, 300 dpi", "png", 300),
            ("PNG, 600 dpi", "png", 600),
            ("SVG (vector)", "svg", 300),
        ):
            action = menu.addAction(text)
            action.triggered.connect(lambda _=False, e=extension, d=dpi: self.save_image(e, d))
        menu.exec(self.save_button.mapToGlobal(self.save_button.rect().bottomLeft()))

    def save_image(self, extension, dpi):
        result_element = RESULTS[self.result_id].result_elements[self.result_element_id]
        name = re.sub(r'[\\/:*?"<>|\s]+', " ", result_element.plot_title.get_current_value()).strip()[:80] or "Plot"
        file_path = ask_save_path(
            self.widget.window(),
            "Save image",
            f"{name}.{extension}",
            f"{extension.upper()} image (*.{extension})",
            f".{extension}",
        )
        if not file_path:
            return
        try:
            result_element.save_image(file_path, dpi)
        except OSError as error:
            QMessageBox.warning(self.widget.window(), "Cannot save image", f"The image was not saved.\n\n{error}")

    def copy_plot(self):
        self.copy_button.setIcon(qta.icon("fa.check", color=Style.Color.SimpleToolButton.value))
        result_element = RESULTS[self.result_id].result_elements[self.result_element_id]
        # Copy as HTML (title text + image) so the title can be edited after pasting.
        mime = QMimeData()
        numbered = bool(result_element._numbering_caption())
        if sys.platform != "darwin" or numbered:
            mime.setHtml(HTML.page(result_element.get_html()))
        if sys.platform == "darwin":  # Word for Mac does not show a picture that is a part of the HTML
            mime.setImageData(result_element.render_qimage(dpi=150))
        QGuiApplication.clipboard().setMimeData(mime)
        QtCore.QTimer.singleShot(
            500,
            self.copy_button,
            lambda: self.copy_button.setIcon(qta.icon("fa.copy", color=Style.Color.SimpleToolButton.value)),
        )


# Minimal enlarged plot for the zoom popup: the figure at its native size with a small margin --
# no title, buttons, or selectable border. Sizes to the plot.
class ZoomedPlotView(QFrame):
    def __init__(self, result_id, result_element_id, parent=None):
        super().__init__(parent)
        self.result_id = result_id
        self.result_element_id = result_element_id
        set_stylesheet(self, css(background="white"))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(0)
        self.image = QLabel(self)
        layout.addWidget(self.image)
        self.refresh()

    def refresh(self):
        result_element = RESULTS[self.result_id].result_elements[self.result_element_id]
        ratio = self.devicePixelRatioF()
        pixmap = QPixmap.fromImage(result_element.render_qimage(dpi=100 * ratio))
        pixmap.setDevicePixelRatio(ratio)
        self.image.setPixmap(pixmap)
        self.image.setFixedSize(pixmap.deviceIndependentSize().toSize())
        self.adjustSize()
