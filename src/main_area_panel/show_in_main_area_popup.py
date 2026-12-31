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


from PySide6 import QtCore
from PySide6.QtWidgets import QTextBrowser, QWidget

from src.pyside_ext.controls import EscapeClosesMixin, popup_close_button
from src.pyside_ext.frame_resizer import FrameResizer
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet


def view_widget_in_popup(parent, widget, handler_on_close):
    return WidgetPopup(parent, widget, handler_on_close)


def view_text_in_popup(parent, html, handler_on_close, width=560):
    """Show formatted text in a popup just tall enough for it (scrolling when it outgrows the window)."""
    browser = QTextBrowser()
    browser.setOpenExternalLinks(True)
    set_stylesheet(
        browser,
        css(
            background_color=Style.Color.BackgroundPanel,
            color=Style.Color.Text,
            border=f"1px solid {Style.Color.BorderElevated}",
            border_radius="8px",
            padding="16px",
        ),
    )
    browser.setHtml(html)
    padding = 2 * 17
    measure = browser.document().clone()
    measure.setTextWidth(width - padding)
    browser.setFixedSize(width, min(int(measure.size().height()) + padding + 2, parent.height() - 80))
    popup = WidgetPopup(parent, browser, handler_on_close)
    popup.make_resizable()
    return popup


class WidgetPopup(EscapeClosesMixin, QWidget):
    def __init__(self, parent, widget, handler_on_close):
        super().__init__(parent, QtCore.Qt.FramelessWindowHint)
        self.handler_on_close = handler_on_close
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.setGeometry(parent.rect())

        # Semi-transparent dim. Not given a mousePressEvent override, so clicks on it
        # propagate up to this popup's mousePressEvent (which closes).
        self._overlay = QWidget(self)
        self._overlay.setGeometry(self.rect())
        set_stylesheet(self._overlay, css(background_color=Style.Color.Overlay))
        self._overlay.show()

        self._close_mark = popup_close_button(self, self._close_with_handler)

        self.content = widget
        self.content.setParent(self)
        # Clicks on the content itself must not close the popup.
        self.content.mousePressEvent = lambda e: e.accept()
        self.recenter_content()
        self.content.raise_()
        self._close_mark.raise_()
        self.show()
        # Take keyboard focus so Escape closes the popup (same outcome as clicking outside).
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        self.setFocus()

    def recenter_content(self):
        """Size the content to its own size hint and center it (re-call when the
        content's size changes, e.g. after the plot is resized)."""
        self.content.adjustSize()
        self.content.move(
            max(0, (self.width() - self.content.width()) // 2),
            max(0, (self.height() - self.content.height()) // 2),
        )
        self._place_close_mark()

    def make_resizable(self):
        """Let the user drag the edges of the content, which opens at its own (fixed) size."""
        size = self.content.size()
        self.content.setMinimumSize(0, 0)
        self.content.setMaximumSize(self.size())
        self.content.resize(size)
        self._resizer = FrameResizer(self.content, self._place_close_mark)
        self._place_close_mark()

    def _place_close_mark(self):
        # On the content's corner, so it reads as belonging to it.
        corner = self.content.geometry().topRight()
        self._close_mark.move(min(corner.x() - 16, self.width() - 40), max(corner.y() - 16, 8))
        self._close_mark.raise_()

    def mousePressEvent(self, event):
        if not self.content.geometry().contains(event.position().toPoint()):
            self._close_with_handler()
            event.accept()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape:
            self._close_with_handler()
            event.accept()
            return
        super().keyPressEvent(event)

    def _close_with_handler(self):
        self.close()
        if self.handler_on_close is not None:
            self.handler_on_close()
