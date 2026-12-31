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


from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QWidget

_THICKNESS = 10  # of the band around the frame's edge that can be grabbed, half of it on each side
_CORNER = 18
_MARGIN = 10  # kept free between the frame and the edge of the window
_MIN_WIDTH, _MIN_HEIGHT = 260, 140
_CURSORS = {
    (-1, 0): Qt.CursorShape.SizeHorCursor,
    (1, 0): Qt.CursorShape.SizeHorCursor,
    (0, -1): Qt.CursorShape.SizeVerCursor,
    (0, 1): Qt.CursorShape.SizeVerCursor,
    (-1, -1): Qt.CursorShape.SizeFDiagCursor,
    (1, 1): Qt.CursorShape.SizeFDiagCursor,
    (1, -1): Qt.CursorShape.SizeBDiagCursor,
    (-1, 1): Qt.CursorShape.SizeBDiagCursor,
}


class FrameResizer:
    """Lets the user resize `frame`, a panel placed by hand inside a full-window popup, by dragging its
    edges and corners. `on_resize` is called after every change; call `place` when the frame moves."""

    def __init__(self, frame, on_resize):
        self.frame = frame
        self.on_resize = on_resize
        # A frame that opens smaller than the usual minimum may keep that size.
        hint = frame.minimumSizeHint()
        self.min_width = min(max(hint.width(), _MIN_WIDTH), frame.width())
        self.min_height = min(max(hint.height(), _MIN_HEIGHT), frame.height())
        self._handles = [_EdgeHandle(self, dx, dy) for dx, dy in _CURSORS]  # the corners last, on top
        self.place()

    def place(self):
        for handle in self._handles:
            handle.place()
            handle.raise_()

    def drag(self, start: QRect, delta, dx, dy):
        """Move the edges on the side (dx, dy) of the `start` rectangle by `delta`."""
        window = self.frame.parentWidget()
        rect = QRect(start)
        if dx < 0:
            rect.setLeft(max(_MARGIN, min(start.left() + delta.x(), start.right() + 1 - self.min_width)))
        elif dx > 0:
            right = min(start.right() + delta.x(), window.width() - _MARGIN - 1)
            rect.setRight(max(right, start.left() - 1 + self.min_width))
        if dy < 0:
            rect.setTop(max(_MARGIN, min(start.top() + delta.y(), start.bottom() + 1 - self.min_height)))
        elif dy > 0:
            bottom = min(start.bottom() + delta.y(), window.height() - _MARGIN - 1)
            rect.setBottom(max(bottom, start.top() - 1 + self.min_height))
        if rect != self.frame.geometry():
            self.frame.setGeometry(rect)
            self.place()
            self.on_resize()


class _EdgeHandle(QWidget):
    """An invisible band over one edge or corner of the frame."""

    def __init__(self, resizer, dx, dy):
        super().__init__(resizer.frame.parentWidget())
        self._resizer = resizer
        self._dx, self._dy = dx, dy
        self._start = None  # (mouse position, geometry of the frame) while dragging
        self.setCursor(_CURSORS[dx, dy])
        self.show()

    def place(self):
        frame = self._resizer.frame.geometry()
        half = _THICKNESS // 2
        if self._dx and self._dy:
            center = {(-1, -1): frame.topLeft(), (1, -1): frame.topRight(), (-1, 1): frame.bottomLeft()}.get(
                (self._dx, self._dy), frame.bottomRight()
            )
            self.setGeometry(center.x() - _CORNER // 2, center.y() - _CORNER // 2, _CORNER, _CORNER)
        elif self._dx:
            x = frame.left() if self._dx < 0 else frame.right()
            self.setGeometry(x - half, frame.top(), _THICKNESS, frame.height())
        else:
            y = frame.top() if self._dy < 0 else frame.bottom()
            self.setGeometry(frame.left(), y - half, frame.width(), _THICKNESS)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._start = (event.globalPosition().toPoint(), self._resizer.frame.geometry())
        event.accept()  # a click on the edge must not count as one outside the popup

    def mouseMoveEvent(self, event):
        if self._start is not None:
            position, geometry = self._start
            self._resizer.drag(geometry, event.globalPosition().toPoint() - position, self._dx, self._dy)
        event.accept()

    def mouseReleaseEvent(self, event):
        self._start = None
        event.accept()
