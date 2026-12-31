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


import sys

import qtawesome as qta
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from src.common.constant import column_text_color, column_type_icon
from src.common.decorators import log_method_noarg
from src.pyside_ext.controls import (
    CONTROL_HEIGHT,
    ElidedLabel,
    ResizeWatcher,
    flat_button,
    style_combo,
    style_flat_button,
)
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig

CTRL = "Cmd" if sys.platform == "darwin" else "Ctrl"  # what Qt calls Control is the Cmd key on a Mac
_ROW_HEIGHT = 28  # fixed, so a row does not jump when it gains a badge
_MIN_LIST_ROWS = 6  # the column list never gets shorter than this


def tooltip_css():
    # Explicit readable tooltip colors: a widget stylesheet that sets `color` otherwise bleeds into
    # that widget's own QToolTip (QTipLabel is a QLabel), which would make a chip tooltip unreadable.
    return (
        f"QToolTip{{color:{Style.Color.Text};background:{Style.Color.BackgroundElevated};"
        f"border:1px solid {Style.Color.BorderElevated};padding:3px;}}"
    )


class _ColumnRow(QFrame):
    """A row in the master list. Reports clicks (with keyboard modifiers) so the editor can run
    single / toggle (Ctrl) / range (Shift) selection."""

    def __init__(self, parent, name, on_click):
        super().__init__(parent)
        self._name = name
        self._on_click = on_click

    def mousePressEvent(self, event):
        self._on_click(self._name, event.modifiers())
        super().mousePressEvent(event)


class ColumnListEditor(ItemInSidePanelWithAutoConfig):
    """Base of the editors that set up columns: a scannable master LIST of columns on top, and an
    INSPECTOR below that edits the current selection. Several columns can be selected at once
    (click = one, Ctrl/Cmd-click = toggle, Shift-click = range), and an edit applies to all of them.
    A subclass fills `order`, and says what a row shows (`_row_look`) and what the inspector offers
    (`_fill_inspector`)."""

    def __init__(self):
        super().__init__()
        self.order = []  # column names, in the order of the data
        self.row_widgets = {}  # name -> {row, tick, icon, name, flags}
        self._row_state = {}  # name -> last-rendered visual state (refresh skip cache)
        self.selection = []  # currently selected names (the inspector edits these)
        self._anchor = None  # anchor for Shift-range selection
        self._last_clicked = None
        self._copied = None  # the setting taken with "Copy settings"
        self._alert_names = set()
        self._suppress = False
        self.count_label = None
        self.list_scroll = None
        self.inspector = None
        self._viewport = None  # the panel's scroll viewport: the column list grows to fill it
        self._watcher = None

    # ------------------------------------------------------------------ for the subclass
    def _row_look(self, name):
        """{type: ColumnType, inverted, color, text, tooltip, bold, strike, badges: [(icon name or None, text)]}.
        A badge with an icon shows the icon and has the text as its tooltip; without one it shows the text."""
        raise NotImplementedError

    def _fill_inspector(self, sel):
        """Add the controls for the selected columns (at least one) to `inspector_layout`."""
        raise NotImplementedError

    def _build_top(self):
        """Add what goes above the list to `layout`."""

    def _on_picked(self, name):
        """The user clicked a column (for a range: its first one)."""

    # ------------------------------------------------------------------ build
    def post_init(self, name, parent_widget):
        self.name = name
        self.widget = QWidget(parent_widget)
        self.layout = QVBoxLayout(self.widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(6)

    def _rebuild(self):
        self.widget.setUpdatesEnabled(False)  # batch the teardown + rebuild into one repaint (no flicker)
        while self.layout.count():
            item = self.layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()  # not setParent(None): that would make it a floating top-level window
                widget.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())
        self.row_widgets = {}
        self._row_state = {}  # widgets are new; force a full restyle on the next refresh
        self.count_label = self.list_scroll = self.inspector = None

        if not self.order:
            hint = QLabel("Connect a data source above to edit its columns.", self.widget)
            set_stylesheet(hint, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText))
            self.layout.addWidget(hint)
            self.widget.setUpdatesEnabled(True)
            return

        self._build_top()

        # Toolbar: selection count + select-all / none helpers.
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(2, 0, 2, 0)
        toolbar.setSpacing(6)
        self.count_label = QLabel("", self.widget)
        self.count_label.setToolTip(f"Click to select a column, {CTRL}-click to add one, Shift-click for a range")
        set_stylesheet(
            self.count_label, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText), tooltip_css()
        )
        toolbar.addWidget(self.count_label)
        toolbar.addStretch(1)
        for text, tooltip, action in (
            ("All", "Select all columns", self._select_all),
            ("None", "Clear the selection", self._select_none),
        ):
            button = flat_button(text, self.widget, tooltip=tooltip)
            button.setFixedWidth(56)
            button.clicked.connect(lambda _=False, a=action: a())
            toolbar.addWidget(button)
        self.layout.addLayout(toolbar)

        # Master list, in its own scroll area; it takes the panel height the inspector leaves free.
        scroll = QScrollArea(self.widget)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        set_stylesheet(
            scroll,
            css(
                border=f"1px solid {Style.Color.BorderElevated}",
                border_radius="6px",
                background=Style.Color.BackgroundEdit,
            ),
        )
        list_container = QWidget()
        set_stylesheet(list_container, css(background="transparent"))
        self.list_layout = QVBoxLayout(list_container)
        self.list_layout.setContentsMargins(4, 4, 4, 4)
        self.list_layout.setSpacing(2)
        for name in self.order:
            self.list_layout.addWidget(self._build_row(name, list_container))
        self.list_layout.addStretch(1)
        scroll.setWidget(list_container)
        self.list_scroll = scroll
        self.layout.addWidget(scroll)
        scroll.setFixedHeight(_MIN_LIST_ROWS * (_ROW_HEIGHT + 2) + 8)  # until the first _fit_list_height

        hint = QLabel(f"{CTRL}-click or Shift-click to select several", self.widget)
        hint.setContentsMargins(2, 0, 2, 0)
        set_stylesheet(hint, css(font_size=Style.FontSize.smallest, color=Style.Color.SecondaryText))
        self.layout.addWidget(hint)

        # Inspector frame (contents rebuilt per selection).
        self.inspector = QFrame(self.widget)
        set_stylesheet(
            self.inspector,
            css(
                border=f"1px solid {Style.Color.BorderElevated}",
                border_radius="6px",
                background=Style.Color.BackgroundPanel,
            ),
        )
        self.inspector_layout = QVBoxLayout(self.inspector)
        self.inspector_layout.setContentsMargins(10, 9, 10, 10)
        self.inspector_layout.setSpacing(8)
        self.layout.addWidget(self.inspector)

        if not self.selection and self.order:
            self.selection = [self.order[0]]
            self._anchor = self.order[0]
        self._watch_viewport()
        self._refresh_list()
        self._refresh_inspector()
        self.widget.setUpdatesEnabled(True)

    def _watch_viewport(self):
        if self._watcher is not None:
            return
        ancestor = self.widget.parentWidget()
        while ancestor is not None and not isinstance(ancestor, QScrollArea):
            ancestor = ancestor.parentWidget()
        if ancestor is not None:
            self._viewport = ancestor.viewport()
            self._watcher = ResizeWatcher(self.widget, self._fit_list_height)
            self._viewport.installEventFilter(self._watcher)

    def _fit_list_height(self):
        """Give the column list all the panel height the other controls leave, whatever the screen: the
        list ends where the inspector begins, and the inspector where the panel ends. Short lists stay
        short; when even the minimum does not fit, the panel scrolls."""
        if self.list_scroll is None or self._viewport is None:
            return
        holder = self.widget.parentWidget().layout()
        self.inspector_layout.activate()
        self.layout.activate()
        holder.activate()
        width = self._viewport.width()
        total = holder.totalHeightForWidth(width) if holder.hasHeightForWidth() else holder.totalSizeHint().height()
        room = self._viewport.height() - (total - self.list_scroll.height())
        row = _ROW_HEIGHT + 2
        content = len(self.order) * row + 8
        height = min(content, max(min(len(self.order), _MIN_LIST_ROWS) * row + 8, room))
        if height != self.list_scroll.height():
            self.list_scroll.setFixedHeight(height)
            if self._last_clicked in self.row_widgets:  # a shorter list must not hide the row being edited
                self.list_scroll.ensureWidgetVisible(self.row_widgets[self._last_clicked]["row"], 0, 4)

    def _build_row(self, name, parent):
        # One flat row painted the app's standard way: the type icon and the name on the column's
        # color tag (the whole row is the tag, like the column selector), with change badges at the
        # right. Flat (no nested frame) so the name can clip at its END without pushing them off.
        row = _ColumnRow(parent, name, self._on_row_click)
        row.setCursor(Qt.CursorShape.PointingHandCursor)
        row.setFixedHeight(_ROW_HEIGHT)
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(6, 0, 4, 0)
        row_layout.setSpacing(6)

        tick = QLabel(row)
        tick.setFixedSize(14, 16)
        set_stylesheet(tick, css(background="transparent", border="none"))
        row_layout.addWidget(tick)

        icon = QLabel(row)
        icon.setFixedSize(16, 16)
        set_stylesheet(icon, css(background="transparent", border="none"))
        row_layout.addWidget(icon)

        name_label = ElidedLabel(name, row)
        name_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        name_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        name_label.setMinimumWidth(0)
        row_layout.addWidget(name_label, 1)

        flags = QHBoxLayout()
        flags.setContentsMargins(0, 0, 0, 0)
        flags.setSpacing(3)
        row_layout.addLayout(flags)

        self.row_widgets[name] = {"row": row, "tick": tick, "icon": icon, "name": name_label, "flags": flags}
        return row

    # ------------------------------------------------------------------ list refresh
    def _refresh_list(self):
        selected = set(self.selection)
        for name in self.order:
            widgets = self.row_widgets.get(name)
            if widgets is None:
                continue
            look = self._row_look(name)
            is_sel = name in selected
            # Skip rows whose visible state is unchanged: a plain selection click then only restyles
            # the one or two rows that gained/lost selection, instead of every row (which thrashes
            # setStyleSheet and makes the panel feel slow with many columns).
            state = (is_sel, name in self._alert_names, look)
            if self._row_state.get(name) == state:
                continue
            self._row_state[name] = state
            color = look["color"]

            # Row paint: the color tag fills the row (transparent when none); selection and the
            # alert are shown as a border so they read on top of any tag color.
            if name in self._alert_names:
                border = "2px solid red"
            elif is_sel:
                border = f"2px solid {Style.Color.Highlight}"
            else:
                border = "2px solid transparent"
            background = color or (Style.Color.Selection if is_sel else "transparent")
            set_stylesheet(widgets["row"], css(background=background, border=border, border_radius="5px"))

            # Type icon suited to the tag (dark icon on a light tag, light on a dark one).
            widgets["icon"].setPixmap(column_type_icon(look["type"], color, look["inverted"]).pixmap(16, 16))

            text_color = column_text_color(color) or (
                str(Style.Color.SecondaryText) if look["strike"] else str(Style.Color.Text)
            )
            # A tick as well as the border: the border alone is hard to see next to some tag colors.
            widgets["tick"].setPixmap(
                qta.icon("mdi6.check-bold", color=text_color).pixmap(14, 14) if is_sel else QPixmap()
            )

            widgets["name"].setText(look["text"])
            widgets["name"].setToolTip(look["tooltip"])
            widgets["icon"].setToolTip(look["tooltip"])
            font = widgets["name"].font()
            font.setBold(look["bold"])
            font.setStrikeOut(look["strike"])
            widgets["name"].setFont(font)
            set_stylesheet(
                widgets["name"], css(background="transparent", border="none", color=text_color), tooltip_css()
            )
            self._fill_badges(widgets["flags"], widgets["row"], look["badges"])
        if self.count_label is not None:
            self.count_label.setText(f"{len(self.selection)} of {len(self.order)} columns selected")

    def _fill_badges(self, layout, parent, badges):
        self._clear_layout(layout)
        for icon_name, text in badges:
            badge = QLabel(parent)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            style = dict(
                background=Style.Color.BackgroundEdit,
                border=f"1px solid {Style.Color.BorderElevated}",
                border_radius="5px",
            )
            if icon_name is None:
                badge.setText(text)
                badge.setFixedHeight(18)
                style.update(color=Style.Color.Text, font_size=Style.FontSize.smallest, padding="0px 5px")
            else:
                badge.setFixedSize(20, 18)
                badge.setPixmap(qta.icon(icon_name, color=Style.Color.Text.value).pixmap(14, 14))
                badge.setToolTip(text)
            set_stylesheet(badge, css(**style), tooltip_css())
            layout.addWidget(badge)

    # ------------------------------------------------------------------ selection
    def _on_row_click(self, name, modifiers):
        self._last_clicked = name
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        toggle = bool(modifiers & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier))
        if shift and self._anchor in self.order:
            a, b = self.order.index(self._anchor), self.order.index(name)
            lo, hi = sorted((a, b))
            chosen = set(self.order[lo : hi + 1])
        elif toggle:
            chosen = set(self.selection)
            chosen.discard(name) if name in chosen else chosen.add(name)
            self._anchor = name
        else:
            chosen = {name}
            self._anchor = name
        self.selection = [n for n in self.order if n in chosen]
        self._refresh_list()
        self._refresh_inspector()
        if name in chosen:
            self._on_picked(self.selection[0] if shift else name)

    def _select_all(self):
        self.selection = list(self.order)
        self._anchor = self.order[0] if self.order else None
        self._refresh_list()
        self._refresh_inspector()

    def _select_none(self):
        self.selection = []
        self._refresh_list()
        self._refresh_inspector()

    # ------------------------------------------------------------------ inspector
    def _clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # hide() now, then deleteLater() (which is async): a widget taken out of its layout
                # but still shown keeps painting until the event loop deletes it. Must NOT setParent(None)
                # -- a parentless visible widget becomes a top-level WINDOW, and if a slow recompute then
                # blocks the event loop it floats on screen as a tiny detached window until deleteLater runs.
                widget.hide()
                widget.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    def _refresh_inspector(self):
        if self.inspector is None:
            return
        self.inspector.setUpdatesEnabled(False)  # batch teardown + rebuild -> no flash of ghost widgets
        self._suppress = True
        self._clear_layout(self.inspector_layout)
        if self.selection:
            self._fill_inspector(self.selection)
        else:
            self._add_note("Select one or more columns above to edit them.")
        self._suppress = False
        self.inspector.setUpdatesEnabled(True)
        self._fit_list_height()

    def _selection_title(self, sel):
        title = QLabel(f"{len(sel)} columns selected", self.inspector)
        title.setToolTip(", ".join(sel))
        title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        set_stylesheet(title, css(border="none", font_size=Style.FontSize.regular), tooltip_css())
        return title

    def _add_copy_paste(self, header, sel):
        """The buttons that copy the setting of a single column, and paste it into the selection."""
        if len(sel) == 1:
            copy_btn = self._icon_button("mdi6.content-copy", "Copy settings")
            copy_btn.clicked.connect(lambda _=False, n=sel[0]: self._copy_settings(n))
            header.addWidget(copy_btn)
        can_paste = self._copied is not None
        paste_btn = self._icon_button(
            "mdi6.content-paste", "Paste settings" if can_paste else "Copy the settings of a column first"
        )
        paste_btn.setEnabled(can_paste)
        paste_btn.clicked.connect(self._paste_settings)
        header.addWidget(paste_btn)

    @staticmethod
    def _show_common_value(combo, values):
        """Show the one value the selected columns share, or a "(mixed)" placeholder."""
        combo.setFixedHeight(CONTROL_HEIGHT)
        style_combo(combo)
        if len(values) == 1:
            combo.setCurrentText(next(iter(values)))
        else:
            combo.setPlaceholderText("(mixed)")
            combo.setCurrentIndex(-1)

    def _add_field_row(self, layout, text, field, trailing=None, tooltip=""):
        """[label][field][trailing] with the labels in one aligned column."""
        row = QHBoxLayout()
        row.setSpacing(6)
        label = QLabel(text, self.inspector)
        label.setFixedSize(70, CONTROL_HEIGHT)
        label.setToolTip(tooltip)
        set_stylesheet(label, css(border="none", color=Style.Color.SecondaryText), tooltip_css())
        row.addWidget(label)
        row.addWidget(field, 1)
        if trailing is not None:
            row.addWidget(trailing)
        layout.addLayout(row)

    def _add_note(self, text):
        note = QLabel(text, self.inspector)
        note.setTextFormat(Qt.TextFormat.PlainText)
        note.setWordWrap(True)
        set_stylesheet(note, css(border="none", color=Style.Color.SecondaryText, font_size=Style.FontSize.smaller))
        self.inspector_layout.addWidget(note)

    def _icon_button(self, icon_name, tooltip):
        button = QPushButton(self.inspector)
        button.setIcon(qta.icon(icon_name, color=str(Style.Color.Text), color_disabled=str(Style.Color.BorderElevated)))
        button.setIconSize(QSize(16, 16))
        button.setFixedSize(28, CONTROL_HEIGHT)
        button.setToolTip(tooltip)
        style_flat_button(button)
        return button

    # ------------------------------------------------------------------ alert
    def set_alert(self, column_names):
        """Outline the given columns in red. The selection stays where the user put it: this runs on
        every recompute, also while they edit another column."""
        self._alert_names = set(column_names or [])
        self._refresh_list()
        self._refresh_inspector()

    @log_method_noarg
    def clear_alert(self):
        if not self._alert_names:
            return
        self._alert_names = set()
        self._refresh_list()
