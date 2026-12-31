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


import math

import numpy as np
from PySide6 import QtCore, QtGui
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from src.common.config import read_ui_value, write_ui_value
from src.common.constant import COLUMN_TYPE_ICONS, MDASH, ColumnType, column_type_icon, is_light_color
from src.data.data import Data, column_tooltip, is_empty_value
from src.pyside_ext.controls import EscapeClosesMixin, popup_close_button, scroll_sideways, style_combo
from src.pyside_ext.elements.utility.primitive_elements import NoScrollComboBox
from src.pyside_ext.frame_resizer import FrameResizer
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet

# Custom header-data roles carrying per-column metadata to the painted header.
TYPE_ROLE = QtCore.Qt.UserRole + 101
COLOR_ROLE = QtCore.Qt.UserRole + 102
INVERTED_ROLE = QtCore.Qt.UserRole + 103

_STANDARD_MIN_WIDTH = 80
_STANDARD_MAX_WIDTH = 300
_FIXED_WIDTH = 140  # uniform medium width used by the default "Fixed width" mode
_ICON_SIZE = 16
_MAX_HEADER_LINES = 5  # a wrapped header never grows past this
_INLINE_ROWS = 8  # rows an inline grid shows before it scrolls

# Inline-table drag handle: dragging the grid shorter than this collapses the card (shrink-to-0).
_MIN_TABLE_HEIGHT = 48
_HANDLE_HEIGHT = 11

# Column-width modes, in combo order.
_MODE_FIXED = 0
_MODE_STANDARD = 1
_MODE_FIT = 2


def _format_cell(value, sig_figs: int = 5) -> str:
    """Display formatter for the data grid: floats are shown to at most `sig_figs`
    significant figures, but never coarser than the ones place (the integer part is kept
    intact and only the fractional part is rounded). Ints / strings are shown verbatim;
    NaN shows an em dash."""
    if isinstance(value, (float, np.floating)):
        x = float(value)
        if math.isnan(x):
            return MDASH
        if math.isinf(x) or x == 0:
            return "0" if x == 0 else str(x)
        magnitude = math.floor(math.log10(abs(x)))
        if abs(x) >= 1:
            decimals = max(0, sig_figs - (magnitude + 1))  # never round the integer part
        else:
            decimals = sig_figs - 1 - magnitude  # keep sig_figs after the leading zeros
        text = f"{round(x, decimals):.{decimals}f}"
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text
    if is_empty_value(value):  # blank text is missing too -- same mark as a missing number
        return MDASH
    return str(value)


class _DataTableModel(QtCore.QAbstractTableModel):
    """Read-only grid model over a Data. Cells are formatted only when they are painted, so building
    it is instant however many rows there are (a card's grid is rebuilt on every edit)."""

    def __init__(self, data: Data, highlight_rows=None):
        super().__init__()
        self._values = [column.data_series.tolist() for column in data.columns]
        self._header = [
            {
                QtCore.Qt.DisplayRole: column.column_name,
                QtCore.Qt.ToolTipRole: column_tooltip(column),
                INVERTED_ROLE: bool(column.inverted),
                TYPE_ROLE: column.column_type,
                COLOR_ROLE: column.color if isinstance(column.color, str) and column.color else "",
            }
            for column in data.columns
        ]
        self._row_count = data.n_rows()
        self._highlight_rows = set(highlight_rows or [])
        self._highlight_brush = QtGui.QBrush(QtGui.QColor(Style.Color.RemovedRow.value))

    def rowCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else self._row_count

    def columnCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else len(self._values)

    def data(self, index, role=QtCore.Qt.DisplayRole):
        if not index.isValid():
            return None
        if role in (QtCore.Qt.DisplayRole, QtCore.Qt.ToolTipRole):  # full value on hover
            return _format_cell(self._values[index.column()][index.row()])
        if role == QtCore.Qt.ForegroundRole and index.row() in self._highlight_rows:
            return self._highlight_brush
        return None

    def headerData(self, section, orientation, role=QtCore.Qt.DisplayRole):
        if orientation == QtCore.Qt.Horizontal and 0 <= section < len(self._header):
            return self._header[section].get(role)
        return None


def build_data_model(data: Data, highlight_rows=None):
    """Build the (model, frozen_column) pair for the data grid, shared by the popup and the
    inline card table. `highlight_rows` is an optional set of row positions rendered in red
    (used by the Filter / outlier steps to mark rows they remove)."""
    # The ID column is always the leftmost column (the loader inserts it first); freeze it.
    frozen_column = 0
    for c, column in enumerate(data.columns):
        if column.column_type == ColumnType.ID:
            frozen_column = c
            break
    return _DataTableModel(data, highlight_rows), frozen_column


def view_data_popup(parent, data: Data, highlight_rows=None):
    """Show the data in a popup table. `highlight_rows` is an optional set of row positions
    to render in red (used by the Filter module to mark rows it removed)."""
    model, frozen_column = build_data_model(data, highlight_rows)
    TablePopup(parent, model, frozen_column)


class CustomHeader(QHeaderView):
    def __init__(self, orientation, parent):
        super().__init__(orientation, parent)
        self.setSectionsClickable(False)
        self.setHighlightSections(False)
        self.setDefaultAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)
        self._wrap = False

    def set_wrap(self, wrap: bool):
        self._wrap = wrap
        self.viewport().update()

    def paintSection(self, painter, rect, logicalIndex):
        model = self.model()
        if model is None:
            return
        painter.save()

        color = model.headerData(logicalIndex, self.orientation(), COLOR_ROLE)
        # Tagged columns keep their (light) pastel; untagged headers use the panel chrome -- a
        # shade distinct from both zebra row backgrounds so the header reads clearly as a header.
        chrome = Style.Color.BackgroundPanel.value
        background = QtGui.QColor(color) if color else QtGui.QColor(chrome)
        painter.fillRect(rect, background)

        # Decide legibility from the actual background: light background -> black text + the dark
        # icon set; dark background -> white text + the lighter icon set. This adapts to each tag's
        # exact color, and to the theme-dependent chrome for untagged headers (which is light in the
        # light theme, dark in the dark theme).
        on_light = is_light_color(color if color else chrome)

        pen = QtGui.QPen(QtGui.QColor(Style.Color.BorderElevated.value))
        pen.setWidth(2)
        painter.setPen(pen)
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())

        text_rect = rect.adjusted(4, 2, -4, -2)

        column_type = model.headerData(logicalIndex, self.orientation(), TYPE_ROLE)
        if column_type is not None:
            inverted = model.headerData(logicalIndex, self.orientation(), INVERTED_ROLE)
            pixmap = column_type_icon(column_type, color, inverted).pixmap(_ICON_SIZE, _ICON_SIZE)
            # Beside the first line of a wrapped name, centered on a single-line header.
            line_height = painter.fontMetrics().height()
            icon_y = (
                text_rect.top() + max(0, (line_height - _ICON_SIZE) // 2)
                if self._wrap
                else (rect.top() + (rect.height() - _ICON_SIZE) // 2)
            )
            painter.drawPixmap(text_rect.left(), icon_y, pixmap)
            text_rect.setLeft(text_rect.left() + _ICON_SIZE + 4)

        text = str(model.headerData(logicalIndex, self.orientation(), QtCore.Qt.DisplayRole))
        if self._wrap:
            flags = QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop | QtCore.Qt.TextWordWrap
        else:
            flags = QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter
        # Black text on a light background, white on a dark one.
        text_color = "black" if on_light else "white"
        painter.setPen(QtGui.QPen(QtGui.QColor(text_color)))
        if not self._wrap:
            text = painter.fontMetrics().elidedText(text, QtCore.Qt.ElideRight, text_rect.width())
        painter.drawText(text_rect, flags, text)

        painter.restore()


class DataTableView(QTableView):
    def __init__(self, model, frozen_column: int = 0):
        super().__init__()
        self._frozen_column = frozen_column
        self.setModel(model)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setFocusPolicy(QtCore.Qt.NoFocus)
        self.verticalHeader().hide()
        self.setHorizontalHeader(CustomHeader(QtCore.Qt.Horizontal, self))
        self.horizontalHeader().setHighlightSections(False)
        self.setShowGrid(False)
        self._apply_style(self)
        # Between the two scrollbars: the native corner paints a stray dark edge.
        self.setCornerWidget(QWidget(self))

        self.frozen = QTableView(self)
        self._init_frozen(model)

    @staticmethod
    def _apply_style(view):
        view.setAlternatingRowColors(True)
        set_stylesheet(
            view,
            css(
                "QTableView",
                font_size="10pt",
                color=Style.Color.Text,
                background=Style.Color.Background,
                alternate_background_color=Style.Color.BackgroundElevated,
                border="none",
                outline="none",
            ),
            # Clean, grid-less rows: zebra striping does the row separation; a little horizontal
            # breathing room on each cell keeps values from crowding the column edges.
            css("QTableView::item", padding="3px 8px", border="none"),
        )

    def _init_frozen(self, model):
        frozen = self.frozen
        frozen.setModel(model)
        frozen.setHorizontalHeader(CustomHeader(QtCore.Qt.Horizontal, frozen))
        frozen.horizontalHeader().setHighlightSections(False)
        frozen.verticalHeader().hide()
        frozen.setEditTriggers(QAbstractItemView.NoEditTriggers)
        frozen.setSelectionMode(QAbstractItemView.NoSelection)
        frozen.setFocusPolicy(QtCore.Qt.NoFocus)
        frozen.setShowGrid(False)
        frozen.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        frozen.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        frozen.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self._apply_style(frozen)
        # A subtle right edge separates the frozen column from the scrolling area.
        set_stylesheet(
            frozen,
            css(
                "QTableView", border_right=f"1px solid {Style.Color.BorderElevated}", background=Style.Color.Background
            ),
        )

        for c in range(model.columnCount()):
            frozen.setColumnHidden(c, c != self._frozen_column)

        self.viewport().stackUnder(frozen)  # draw the frozen column on top of the scroll area

        # Vertical scroll is shared in both directions.
        self.verticalScrollBar().valueChanged.connect(frozen.verticalScrollBar().setValue)
        frozen.verticalScrollBar().valueChanged.connect(self.verticalScrollBar().setValue)
        # Keep the frozen width in sync if the user drags the ID column wider.
        self.horizontalHeader().sectionResized.connect(self._on_section_resized)

        frozen.show()

    def _on_section_resized(self, logical_index, _old, new_size):
        if logical_index == self._frozen_column:
            self.frozen.setColumnWidth(self._frozen_column, new_size)
            self._update_frozen_geometry()

    def _update_frozen_geometry(self):
        frame = self.frameWidth()
        self.frozen.horizontalHeader().setFixedHeight(self.horizontalHeader().height())
        self.frozen.setColumnWidth(self._frozen_column, self.columnWidth(self._frozen_column))
        self.frozen.setGeometry(
            frame,
            frame,
            self.columnWidth(self._frozen_column),
            self.viewport().height() + self.horizontalHeader().height(),
        )

    def set_uniform_rows(self) -> int:
        """Give every row the same single-line height (no per-row measuring) and return it."""
        height = QtGui.QFontMetrics(self.font()).height() + 9
        for view in (self, self.frozen):
            header = view.verticalHeader()
            header.setMinimumSectionSize(height)
            header.setDefaultSectionSize(height)
            header.reset()
        return height

    def sync_row_heights(self):
        for r in range(self.model().rowCount()):
            self.frozen.setRowHeight(r, self.rowHeight(r))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_frozen_geometry()

    def wheelEvent(self, event):
        # Spec: horizontal scroll with the mouse wheel while hovering over the header.
        pos = event.position().toPoint()
        if pos.y() < self.horizontalHeader().height():
            scroll_sideways(self.horizontalScrollBar(), event)
        else:
            super().wheelEvent(event)


class TablePopup(EscapeClosesMixin, QWidget):
    def __init__(self, parent, model, frozen_column: int = 0):
        # Cover the whole top-level window (main + side panel) so clicking anywhere
        # outside the table -- including the side panel -- closes the popup.
        window = parent.window()
        super().__init__(window, QtCore.Qt.FramelessWindowHint)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.setGeometry(window.rect())
        self._model = model

        overlay = QWidget(self)
        overlay.setGeometry(self.rect())
        set_stylesheet(overlay, css(background_color=Style.Color.Overlay))
        overlay.show()

        self.popup = QFrame(self)
        w, h = int(window.width() * 0.95), int(window.height() * 0.95)
        self.popup.setGeometry((window.width() - w) // 2, (window.height() - h) // 2, w, h)
        set_stylesheet(
            self.popup,
            css(
                background=Style.Color.Background,
                border=f"1px solid {Style.Color.BorderElevated}",
                border_radius="8px",
            ),
        )
        self._close_mark = popup_close_button(self, self.close)
        self.popup.mousePressEvent = lambda e: e.accept()

        popup_layout = QVBoxLayout(self.popup)
        popup_layout.setContentsMargins(10, 8, 10, 10)
        popup_layout.setSpacing(6)

        popup_layout.addWidget(self._build_options_bar())

        self.table = DataTableView(model, frozen_column)
        popup_layout.addWidget(self.table)

        self.width_combo.currentIndexChanged.connect(self._relayout)
        self.wrap_checkbox.stateChanged.connect(self._relayout)
        self._relayout()

        self.raise_()
        self.show()
        self._resizer = FrameResizer(self.popup, self._place_close_mark)
        self._place_close_mark()
        # Take keyboard focus so Escape closes the popup (same outcome as clicking outside).
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        self.setFocus()

    def _place_close_mark(self):
        self._close_mark.move(self.popup.geometry().right() - 16, self.popup.y() - 16)
        self._close_mark.raise_()

    def _build_options_bar(self) -> QWidget:
        bar = QWidget(self.popup)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(8)

        layout.addWidget(QLabel("Columns:", bar))
        self.width_combo = NoScrollComboBox(bar)
        style_combo(self.width_combo)
        self.width_combo.addItems(["Fixed width", "Standard widths", "Fit content"])
        # Restore the last-used column-width mode from the .ini; default: uniform medium width.
        saved_mode = self.width_combo.findText(read_ui_value("table_preview_columns", "Fixed width"))
        self.width_combo.setCurrentIndex(saved_mode if saved_mode >= 0 else _MODE_FIXED)
        layout.addWidget(self.width_combo)

        self.wrap_checkbox = QCheckBox("Wrap text", bar)
        # Restore the last-used wrap state from the .ini; default: off.
        self.wrap_checkbox.setChecked(read_ui_value("table_preview_wrap", "false").strip().lower() == "true")
        layout.addWidget(self.wrap_checkbox)

        layout.addStretch(1)
        return bar

    def _relayout(self, *args):
        mode = self.width_combo.currentIndex()
        wrap = self.wrap_checkbox.isChecked()
        # Remember both controls across popups / sessions.
        write_ui_value("table_preview_columns", self.width_combo.currentText())
        write_ui_value("table_preview_wrap", "true" if wrap else "false")
        table = self.table
        frozen = table.frozen
        model = self._model

        for view in (table, frozen):
            view.setWordWrap(wrap)
            view.setTextElideMode(QtCore.Qt.ElideNone if wrap else QtCore.Qt.ElideRight)
            view.horizontalHeader().set_wrap(wrap)

        # Column widths: Fixed = uniform medium; Standard = content clamped 80-300; Fit = content.
        if mode != _MODE_FIXED:
            table.resizeColumnsToContents()
        # Make sure content-based widths are available for the always-fit ID column even in
        # Fixed mode (which otherwise skips the content measurement above).
        if mode == _MODE_FIXED:
            table.resizeColumnToContents(table._frozen_column)
        widths = {}
        for c in range(model.columnCount()):
            if c == table._frozen_column:
                # The ID column always fits its content (it is the frozen column and never
                # benefits from a uniform/standard width), accounting for the painted header.
                widths[c] = max(table.columnWidth(c), self._header_content_width(c, wrap))
            elif mode == _MODE_FIXED:
                widths[c] = _FIXED_WIDTH
            elif mode == _MODE_FIT:
                # resizeColumnsToContents ignores the icon + paddings the custom header paints,
                # so a long column name would be clipped on the right. Ensure the column is at
                # least as wide as the painted header content.
                widths[c] = max(table.columnWidth(c), self._header_content_width(c, wrap))
            else:  # standard
                widths[c] = max(_STANDARD_MIN_WIDTH, min(table.columnWidth(c), _STANDARD_MAX_WIDTH))
            table.setColumnWidth(c, widths[c])
        frozen.setColumnWidth(table._frozen_column, widths.get(table._frozen_column, _STANDARD_MIN_WIDTH))

        # Header height: grows to fit wrapped names; single line otherwise.
        header_height = self._compute_header_height(wrap, widths)
        table.horizontalHeader().setFixedHeight(header_height)
        frozen.horizontalHeader().setFixedHeight(header_height)

        # Wrapped rows follow their content, mirrored to the frozen view; single-line rows are uniform.
        if wrap:
            table.resizeRowsToContents()
            table.sync_row_heights()
        else:
            table.set_uniform_rows()
        table._update_frozen_geometry()

    def _header_content_width(self, column: int, wrap: bool) -> int:
        """Width the custom header needs to paint its content without clipping: the column
        name plus left/right padding (4+4, matching paintSection's text_rect) and, when an
        icon is present, the icon width plus its gap (_ICON_SIZE + 4)."""
        model = self._model
        column_type = model.headerData(column, QtCore.Qt.Horizontal, TYPE_ROLE)
        icon_width = (_ICON_SIZE + 4) if COLUMN_TYPE_ICONS.get(column_type) is not None else 0
        chrome = 8 + icon_width
        if wrap:
            # When wrapping, the name flows over multiple lines, so the icon + paddings alone
            # set the minimum horizontal footprint.
            return chrome + _ICON_SIZE
        name = str(model.headerData(column, QtCore.Qt.Horizontal, QtCore.Qt.DisplayRole))
        metrics = QtGui.QFontMetrics(self.table.horizontalHeader().font())
        return metrics.horizontalAdvance(name) + chrome + 2

    def _compute_header_height(self, wrap, widths) -> int:
        header = self.table.horizontalHeader()
        metrics = QtGui.QFontMetrics(header.font())
        base = metrics.height() + 10
        if not wrap:
            return base
        max_height = base
        model = self._model
        for c in range(model.columnCount()):
            name = str(model.headerData(c, QtCore.Qt.Horizontal, QtCore.Qt.DisplayRole))
            available = max(10, widths.get(c, _STANDARD_MIN_WIDTH) - _ICON_SIZE - 12)
            bounds = metrics.boundingRect(QtCore.QRect(0, 0, available, 10000), QtCore.Qt.TextWordWrap, name)
            max_height = max(max_height, bounds.height() + 10)
        # One very long question must not blow the header up for every column: cap it (the full name
        # is in the tooltip).
        return min(max_height, _MAX_HEADER_LINES * metrics.lineSpacing() + 10)

    def mousePressEvent(self, event):
        if not self.popup.geometry().contains(event.position().toPoint()):
            self.close()

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape:
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)


def _inline_header_width(table, model, column) -> int:
    """Width the painted header needs for a column name without clipping (icon + paddings),
    used to size the frozen ID column of an inline table."""
    column_type = model.headerData(column, QtCore.Qt.Horizontal, TYPE_ROLE)
    icon_width = (_ICON_SIZE + 4) if COLUMN_TYPE_ICONS.get(column_type) is not None else 0
    chrome = 8 + icon_width
    name = str(model.headerData(column, QtCore.Qt.Horizontal, QtCore.Qt.DisplayRole))
    metrics = QtGui.QFontMetrics(table.horizontalHeader().font())
    return metrics.horizontalAdvance(name) + chrome + 2


class _ResizeHandle(QWidget):
    """A thin grip under the inline grid. Drag it to make the grid taller (up to its full content)
    or shorter; drag it past the minimum -- or double-click it -- to collapse the card, matching the
    header's expand/collapse toggle."""

    def __init__(self, owner):
        super().__init__(owner)
        self._owner = owner
        self.setFixedHeight(_HANDLE_HEIGHT)
        self.setCursor(QtCore.Qt.SizeVerCursor)
        self.setToolTip("Drag to resize - drag up to collapse")
        self._origin_y = None
        self._start_height = 0

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        pen = QtGui.QPen(QtGui.QColor(Style.Color.BorderElevated.value))
        pen.setWidth(2)
        painter.setPen(pen)
        cx = self.width() // 2
        cy = self.height() // 2
        painter.drawLine(cx - 16, cy, cx + 16, cy)

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self._origin_y = event.globalPosition().toPoint().y()
            self._start_height = self._owner.current_table_height()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._origin_y is None:
            return
        dy = event.globalPosition().toPoint().y() - self._origin_y
        if not self._owner.drag_resize(self._start_height + dy):
            self._origin_y = None  # collapsed mid-drag; stop tracking
        event.accept()

    def mouseReleaseEvent(self, event):
        self._origin_y = None
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self._owner.request_collapse()
        event.accept()


class InlineDataTable(QWidget):
    """The data grid embedded directly in a study card (raw data / data-processing steps),
    as an alternative to the full-window popup. Fixed medium column widths with the ID column
    frozen; grows only as tall as its rows, up to `_INLINE_ROWS`, then scrolls. A bottom handle lets
    the user drag the grid taller (up to the full content) or shorter, or collapse it entirely."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._anim = None
        self._user_height = None  # height chosen by dragging the handle (None = default cap)
        self._column_names = []  # columns shown last, to notice newly added ones
        self._content_height = 0  # full height of all rows: the drag upper bound
        # Building a grid is slow, so a collapsed one keeps its latest data here until it is opened.
        self._expanded = False
        self._pending = None
        # Set by the owning card: collapse the whole card when the grid is dragged to nothing.
        self.on_collapse_request = None
        self._layout = QVBoxLayout(self)
        # A small top margin separates the grid from the title band; a 1px inset lets the
        # rounded container border below show around the (square) table edges.
        self._layout.setContentsMargins(1, 6, 1, 1)
        self._layout.setSpacing(0)
        # Contained, rounded panel so the inline grid reads as a tidy block within the card.
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        set_stylesheet(
            self,
            css(
                "#id",
                background=Style.Color.Background,
                border=f"1px solid {Style.Color.Border}",
                border_radius="6px",
            ),
        )
        self.table = None
        self.handle = _ResizeHandle(self)
        self.handle.setVisible(False)
        self._layout.addWidget(self.handle)

    def has_data(self) -> bool:
        return self.table is not None

    def natural_height(self) -> int:
        """The height the grid wants when fully shown (used as the animation target)."""
        return self.sizeHint().height() if self.has_data() else 0

    def current_table_height(self) -> int:
        return self.table.height() if self.has_data() else 0

    def drag_resize(self, proposed: int) -> bool:
        """Resize the grid to `proposed` px (clamped to the full content height). Returns False, and
        asks the card to collapse, when dragged below the minimum -- so a drag to nothing behaves
        like the header's collapse toggle."""
        if not self.has_data():
            return False
        if proposed < _MIN_TABLE_HEIGHT:
            self.request_collapse()
            return False
        new_height = min(int(proposed), self._content_height)
        self._user_height = new_height
        self.table.setFixedHeight(new_height)
        self.updateGeometry()
        return True

    def request_collapse(self):
        """Collapse the whole card (used by the handle). A later re-expand starts from the default
        height, not the dragged-down one."""
        self._user_height = None
        if callable(self.on_collapse_request):
            self.on_collapse_request()

    def set_expanded(self, expanded: bool, animate: bool = False, duration: int = 150):
        """Show or hide the grid. With `animate`, slide the height open/closed; the card height
        follows because a layout item's size is bounded by the widget's maximumHeight."""
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        self._expanded = expanded
        if expanded and self._pending is not None:
            self._build(*self._pending)
        if not self.has_data():
            self.setVisible(False)
            return
        if not animate:
            self.setVisible(expanded)
            # Lift the cap when shown so later (taller) data is never clipped.
            self.setMaximumHeight(16777215 if expanded else 0)
            return
        self.setVisible(True)
        start = 0 if expanded else self.height()
        target = self.natural_height() if expanded else 0
        anim = QtCore.QPropertyAnimation(self, b"maximumHeight", self)
        anim.setDuration(duration)
        anim.setStartValue(max(0, start))
        anim.setEndValue(target)
        anim.setEasingCurve(QtCore.QEasingCurve.InOutCubic)
        anim.finished.connect(lambda: self._on_anim_finished(expanded))
        self._anim = anim
        anim.start()

    def _scroll_position_of(self, column_name) -> int:
        """Horizontal scroll that shows the column with two columns of context before it."""
        position = self.table.horizontalHeader().sectionPosition(self._column_names.index(column_name))
        return max(0, position - self.table.columnWidth(self.table._frozen_column) - 2 * _FIXED_WIDTH)

    def scroll_to_column(self, column_name):
        """Bring a column into view; one that is already fully visible (or not in the data) stays put."""
        if not self.has_data() or self.isHidden() or column_name not in self._column_names:
            return
        table = self.table
        index = self._column_names.index(column_name)
        left = table.columnViewportPosition(index)
        right = left + table.columnWidth(index)
        if left >= table.columnWidth(table._frozen_column) and right <= table.viewport().width():
            return
        table.horizontalScrollBar().setValue(self._scroll_position_of(column_name))

    def _on_anim_finished(self, expanded: bool):
        if expanded:
            self.setMaximumHeight(16777215)  # release the cap once fully open
        else:
            self.setVisible(False)
        self._anim = None

    def set_data(self, data: Data, highlight_rows=None):
        self._pending = (data, highlight_rows)
        if self._expanded:
            self._build(data, highlight_rows)

    def _build(self, data: Data, highlight_rows):
        self._pending = None
        previous_names = self._column_names
        self._column_names = data.column_names() if data is not None else []
        # Remember the scroll position so a refresh (recompute) does not jump the grid back to the
        # top-left -- the user is often looking at a particular area while editing upstream.
        prev_v = prev_h = 0
        if self.table is not None:
            prev_v = self.table.verticalScrollBar().value()
            prev_h = self.table.horizontalScrollBar().value()
            self.table.setParent(None)
            self.table.deleteLater()
            self.table = None
        if data is None or data.n_columns() == 0:
            self.handle.setVisible(False)
            self.setVisible(False)
            return
        model, frozen_column = build_data_model(data, highlight_rows)
        table = DataTableView(model, frozen_column)
        self.table = table

        # No wrapping inline: single-line rows, long values elided with an ellipsis (full value
        # stays available on hover via the per-cell tooltip).
        for view in (table, table.frozen):
            view.setWordWrap(False)
            view.setTextElideMode(QtCore.Qt.ElideRight)
            view.horizontalHeader().set_wrap(False)

        # Fixed medium widths; the frozen ID column fits its content and painted header.
        for c in range(model.columnCount()):
            if c == frozen_column:
                table.resizeColumnToContents(c)
                table.setColumnWidth(c, max(table.columnWidth(c), _inline_header_width(table, model, c)))
            else:
                table.setColumnWidth(c, _FIXED_WIDTH)

        metrics = QtGui.QFontMetrics(table.horizontalHeader().font())
        header_height = metrics.height() + 10
        table.horizontalHeader().setFixedHeight(header_height)
        table.frozen.horizontalHeader().setFixedHeight(header_height)
        row_height = table.set_uniform_rows()
        table.frozen.setColumnWidth(frozen_column, table.columnWidth(frozen_column))
        table._update_frozen_geometry()

        # Default to a whole number of rows (never a row cut in half), unless the user dragged the
        # handle to a preferred height, which persists across refreshes. Either way never exceed the
        # full content height.
        chrome = header_height + table.horizontalScrollBar().sizeHint().height()
        self._content_height = chrome + model.rowCount() * row_height
        default = chrome + min(model.rowCount(), _INLINE_ROWS) * row_height
        cap = self._user_height if self._user_height is not None else default
        table.setFixedHeight(min(self._content_height, max(_MIN_TABLE_HEIGHT, cap)))

        # Keep the drag handle as the last row, with the grid above it.
        self._layout.insertWidget(0, table, alignment=QtCore.Qt.AlignTop)
        self.handle.setVisible(True)
        self.setVisible(True)

        # A step that just added columns (a scale, groups, inverted copies) brings the first one into view:
        # it is usually far to the right, and otherwise the result of the step would not be seen.
        added = [name for name in self._column_names if name not in set(previous_names)]
        if previous_names and added and len(self._column_names) > len(previous_names):
            prev_h = self._scroll_position_of(added[0])

        # Restore the previous scroll position (clamped to the new content). Apply now and once more
        # after layout settles, since the scrollbar range is not final until the view is laid out.
        if prev_v or prev_h:

            def _restore(t=table, v=prev_v, h=prev_h):
                t.verticalScrollBar().setValue(min(v, t.verticalScrollBar().maximum()))
                t.horizontalScrollBar().setValue(min(h, t.horizontalScrollBar().maximum()))

            _restore()
            QtCore.QTimer.singleShot(0, table, _restore)
