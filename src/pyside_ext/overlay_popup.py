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
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from src.common.constant import PASTEL_PALETTE
from src.pyside_ext.controls import EscapeClosesMixin, flat_button, popup_close_button
from src.pyside_ext.frame_resizer import FrameResizer
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet

_MARGIN = 10
_NO_LIMIT = 16777215  # Qt's largest widget size
_MIN_GROWING_HEIGHT = 80


# Full-window overlay holding one framed panel. Clicking outside the panel closes it. By default the
# panel is centered over a dimmed window; pass `near=<widget>` to put it beside that widget (or
# `below=True`, under it) and `dim=False` for a transparent backdrop that still catches the click.
#
# Two chromes:
#  - Plain (default): clicking outside or Escape closes and runs `on_close` (cleanup). A centered one
#    (no `near`) also gets a close button; one anchored to its control does not need it.
#  - Editor (`with_buttons=True`): a Cancel / Reset / OK bar. Only OK commits (runs `on_close`); Cancel,
#    Escape and clicking outside close WITHOUT committing; Reset calls `on_reset`, stays open.
#
# The panel opens at the size of its content and can then be resized by its edges (`resizable`). Content
# that fixes its size to open at it is let go afterwards; `grows` lists the widgets inside it, such as a
# list, that fix their height the same way and take up the space the user adds.
#
# The caller's content is wrapped in the frame, so it must not draw its own border or background.
class OverlayPopup(EscapeClosesMixin, QWidget):
    def __init__(
        self,
        anchor_widget,
        content: QWidget,
        on_close=None,
        near=None,
        dim=True,
        with_buttons=False,
        on_reset=None,
        below=False,
        resizable=True,
        grows=(),
    ):
        window = anchor_widget.window()
        super().__init__(window, Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setGeometry(window.rect())
        self._on_close = on_close
        self._editor_mode = with_buttons
        self.ok_button = None
        self._commit_on_close = True  # cleared when an editor is dismissed, so no commit fires
        self._near = near
        self._below = below
        self._size = None  # of the panel once it is open; the user may change it
        self._resizer = None

        self._overlay = QWidget(self)
        self._overlay.setGeometry(self.rect())
        set_stylesheet(self._overlay, css(background_color=Style.Color.Overlay if dim else "transparent"))

        # The shadow is cast by a plain frame behind the panel: a graphics effect on the panel itself
        # would re-render every child through a pixmap on each keystroke.
        self._shadow = QFrame(self)
        set_stylesheet(self._shadow, css(background_color=Style.Color.BackgroundPanel, border_radius="8px"))
        effect = QGraphicsDropShadowEffect(self._shadow)
        effect.setBlurRadius(28)
        effect.setOffset(0, 4)
        self._shadow.setGraphicsEffect(effect)

        self.content = QFrame(self)
        set_stylesheet(
            self.content,
            css(
                background_color=Style.Color.BackgroundPanel,
                border=f"1px solid {Style.Color.BorderElevated}",
                border_radius="8px",
            ),
        )
        wrapper = QVBoxLayout(self.content)
        wrapper.setContentsMargins(1, 1, 1, 1)
        wrapper.setSpacing(0)
        wrapper.addWidget(content)
        if with_buttons:
            wrapper.addLayout(self._build_button_bar(on_reset))
        # Clicks on the panel itself must not close the popup.
        self.content.mousePressEvent = lambda event: event.accept()

        window.installEventFilter(self)  # follow the window when it is resized
        self._close_button = None
        if near is None and not with_buttons:
            self._close_button = popup_close_button(self, self.close)
        self._place_content()
        if resizable:
            self._make_resizable(content, grows)
        self.raise_()
        self.show()
        # Take keyboard focus so Escape closes the popup (same outcome as clicking outside).
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFocus()

    def _build_button_bar(self, on_reset):
        bar = QHBoxLayout()
        bar.setContentsMargins(12, 4, 12, 12)
        bar.setSpacing(8)
        bar.addStretch(1)
        buttons = [("Cancel", self._cancel, False)]
        if on_reset is not None:
            buttons.append(("Reset", on_reset, False))
        buttons.append(("OK", self.close, True))
        for text, action, primary in buttons:
            button = flat_button(text, self.content, primary=primary)
            button.setMinimumWidth(78)
            button.clicked.connect(lambda _=False, a=action: a())
            bar.addWidget(button)
            if primary:
                self.ok_button = button  # an editor disables it while its input is invalid
        return bar

    def _cancel(self):
        """Close an editor without running the commit callback."""
        self._commit_on_close = False
        self.close()

    def _dismiss(self):
        """Escape or a click outside: an editor aborts without committing; a plain popup just closes
        (its on_close is cleanup, so it must still run)."""
        self._cancel() if self._editor_mode else self.close()

    def _sidebar(self):
        """The sidebar that holds `near`, or None."""
        panel = self._near
        while panel is not None and not isinstance(panel.parentWidget(), QSplitter):
            panel = panel.parentWidget()
        return panel

    def _side_edge(self):
        """The x where a popup opened beside `near` ends: the outer edge of the sidebar holding it (so
        it never covers the sidebar), or just left of `near` outside a sidebar."""
        panel = self._sidebar()
        if panel is None:
            return self.mapFromGlobal(self._near.mapToGlobal(self._near.rect().topLeft())).x() - _MARGIN
        return self.mapFromGlobal(panel.mapToGlobal(panel.rect().topLeft())).x() - panel.parentWidget().handleWidth()

    def _make_resizable(self, content, grows):
        content.setMinimumSize(0, 0)
        content.setMaximumSize(_NO_LIMIT, _NO_LIMIT)
        for widget in grows:
            widget.setMinimumHeight(min(widget.minimumHeight(), _MIN_GROWING_HEIGHT))
            widget.setMaximumHeight(_NO_LIMIT)
        self._size = self.content.size()
        self._resizer = FrameResizer(self.content, self._panel_resized)
        self._panel_resized()

    def _panel_resized(self):
        self._size = self.content.size()
        self._follow_panel()

    def _follow_panel(self):
        """Keep what is drawn around the panel with it."""
        self._shadow.setGeometry(self.content.geometry())
        if self._close_button is not None:
            corner = self.content.geometry().topRight()
            self._close_button.move(min(corner.x() - 15, self.width() - 40), max(corner.y() - 16, 8))
            self._close_button.raise_()

    def _place_content(self):
        """Center the panel, or put it beside `near` (see _side_edge; right of it when there is no
        room), or below `near` with right edges aligned (left ones if it would stick out of the
        sidebar). Always clamped inside the window."""
        self.content.setMaximumSize(self.width() - 2 * _MARGIN, self.height() - 2 * _MARGIN)
        if self._size is None:
            self.content.adjustSize()
        else:
            self.content.resize(self._size.boundedTo(self.content.maximumSize()))
        cw, ch = self.content.width(), self.content.height()
        if self._near is None:
            x, y = (self.width() - cw) // 2, (self.height() - ch) // 2
        else:
            # Map through global coords: `near` is in a different branch of the widget tree than this
            # overlay, so mapTo(self, ...) is invalid (and crashes).
            near = self._near
            origin = self.mapFromGlobal(near.mapToGlobal(near.rect().topLeft()))
            if self._below:
                x, y = origin.x() + near.width() - cw, origin.y() + near.height() + 4
                if self._sidebar() is not None and x < self._side_edge():
                    x = origin.x()  # a control at the sidebar's left: open to the right instead
            else:
                x, y = self._side_edge() - cw, origin.y()
                if x < _MARGIN:
                    x = origin.x() + near.width() + _MARGIN
        x = max(_MARGIN, min(x, self.width() - cw - _MARGIN))
        y = max(_MARGIN, min(y, self.height() - ch - _MARGIN))
        self.content.move(x, y)
        if self._resizer is not None:
            self._resizer.place()
        self._follow_panel()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize and watched is self.parentWidget():
            self.setGeometry(watched.rect())
            self._overlay.setGeometry(self.rect())
            self._place_content()
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event):
        if not self.content.geometry().contains(event.position().toPoint()):
            self._dismiss()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._dismiss()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        if self._on_close is not None and self._commit_on_close:
            self._on_close()
        super().closeEvent(event)


def show_color_picker(
    anchor_widget, on_choose, on_keep=None, near=None, dim=True, current=None, palette_rows=None
) -> OverlayPopup:
    """Swatch palette plus a "No color" button. One click picks and closes: calls `on_choose(color)`
    with a hex string or None. Clicking outside changes nothing. With `on_keep`, also offers "Same as
    source", for a color that can be inherited from upstream. `current` is outlined. With `near`, the
    palette opens right under that control. `palette_rows` replaces the column tags by other colors, one of
    which has to be chosen (no "No color")."""
    holder = {}

    def pick(action):
        holder["popup"].close()
        action()

    content = QWidget()
    grid = QGridLayout(content)
    grid.setContentsMargins(12, 12, 12, 12)
    grid.setSpacing(6)

    per_row = 5
    rows = palette_rows or [PASTEL_PALETTE[i : i + per_row] for i in range(0, len(PASTEL_PALETTE), per_row)]
    for row, column, hex_color in [(r, c, color) for r, colors in enumerate(rows) for c, color in enumerate(colors)]:
        is_current = isinstance(current, str) and current.lower() == hex_color.lower()
        swatch = QPushButton(content)
        swatch.setFixedSize(34, 28)
        swatch.setCursor(Qt.CursorShape.PointingHandCursor)
        set_stylesheet(
            swatch,
            css(
                background_color=hex_color,
                border=f"2px solid {Style.Color.Text}" if is_current else f"1px solid {Style.Color.BorderElevated}",
                border_radius=Style.General.border_radius_small,
            ),
            css("#id:hover", border=f"2px solid {Style.Color.Highlight}"),
        )
        swatch.clicked.connect(lambda _=False, c=hex_color: pick(lambda: on_choose(c)))
        grid.addWidget(swatch, row, column)

    row = len(rows)
    if palette_rows is None:
        none_button = flat_button("No color", content)
        none_button.clicked.connect(lambda _=False: pick(lambda: on_choose(None)))
        grid.addWidget(none_button, row, 0, 1, per_row)
    if on_keep is not None:
        keep_button = flat_button("Same as source", content, tooltip="Follow the color set in the source data")
        keep_button.clicked.connect(lambda _=False: pick(on_keep))
        grid.addWidget(keep_button, row + 1, 0, 1, per_row)

    holder["popup"] = OverlayPopup(anchor_widget, content, near=near, dim=dim, below=near is not None, resizable=False)
    return holder["popup"]


def show_value_mapping_popup(anchor_widget, unique_values, reference_value) -> OverlayPopup:
    """Preview showing each value mapped to its inverted (reference - value)."""
    content = QWidget()
    grid = QGridLayout(content)
    grid.setContentsMargins(16, 12, 16, 12)

    for i, value in enumerate(unique_values):
        label_left = QLabel(str(value), content)
        label_left.setFont(Style.font_regular)
        label_left.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        label_center = QLabel(content)
        label_center.setPixmap(qta.icon("mdi.arrow-right", color=Style.Color.Text.value).pixmap(20, 20))
        label_center.setFixedWidth(20)

        label_right = QLabel(str(reference_value - value), content)
        label_right.setFont(Style.font_regular)
        label_right.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        grid.addWidget(label_left, i, 0)
        grid.addWidget(label_center, i, 1)
        grid.addWidget(label_right, i, 2)

    return OverlayPopup(anchor_widget, content, near=anchor_widget, dim=False)
