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
from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.common.constant import ID_COLUMN_NAME, RARROW, ColumnType, column_text_color, column_type_icon
from src.common.decorators import log_method_noarg
from src.data.data import category_display_value, is_empty_value, sorted_numeric_or_alpha
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.controls import (
    CONTROL_HEIGHT,
    ElidedLabel,
    ResizeWatcher,
    flat_button,
    style_color_swatch,
    style_combo,
    style_field,
    style_flat_button,
)
from src.pyside_ext.elements.utility.primitive_elements import NoScrollComboBox
from src.pyside_ext.markup import css
from src.pyside_ext.overlay_popup import show_color_picker
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.pyside_ext.value_popups import (
    cast_like,
    is_number_text,
    show_order_popup,
    show_recode_popup,
    show_rename_popup,
)
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig
from src.side_area_panel.modules.common.utility import NORMALIZATION_METHODS, unique_values

_TYPES = [ColumnType.NOMINAL.value, ColumnType.ORDINAL.value, ColumnType.NUMERIC.value]
_NO_NORMALIZATION = NORMALIZATION_METHODS[0]
_CTRL = "Cmd" if sys.platform == "darwin" else "Ctrl"  # what Qt calls Control is the Cmd key on a Mac
_ROW_HEIGHT = 28  # fixed, so a row does not jump when it gains a change badge
_MIN_LIST_ROWS = 6  # the column list never gets shorter than this
_INVERT_AFFIXES = {"prefix": "inv_", "suffix": "_inv"}  # where the new name differs -> its default text


def _tooltip_css():
    # Explicit readable tooltip colors: a widget stylesheet that sets `color` otherwise bleeds into
    # that widget's own QToolTip (QTipLabel is a QLabel), which would make a chip tooltip unreadable.
    return (
        f"QToolTip{{color:{Style.Color.Text};background:{Style.Color.BackgroundElevated};"
        f"border:1px solid {Style.Color.BorderElevated};padding:3px;}}"
    )


def _to_python(value):
    return value.item() if hasattr(value, "item") else value


def _normalized_mapping(mapping):
    return {category_display_value(source): target for source, target in (mapping or [])}


def _mapped_value(value, mapping):
    return mapping.get(category_display_value(value), value)


def _normalized_invert(invert):
    """Coerce a saved invert value to the stored shape: None, or {"mode": "replace"|"add",
    "prefix": <str>, "suffix": <str>, "reference": None|float, "pool": [names]}. Exactly one of prefix /
    suffix is set (it names the new column in "add" mode); reference None means auto = (min + max) over
    the columns in `pool`, the ones inverted together. Anything unexpected becomes None."""
    if not isinstance(invert, dict) or invert.get("mode") not in ("replace", "add"):
        return None
    reference = invert.get("reference")
    if isinstance(reference, bool) or not isinstance(reference, (int, float)):
        reference = None
    prefix, suffix = (invert.get(key) if isinstance(invert.get(key), str) else "" for key in ("prefix", "suffix"))
    if suffix:
        prefix = ""
    elif not prefix:
        prefix = _INVERT_AFFIXES["prefix"]
    return {
        "mode": invert["mode"],
        "prefix": prefix,
        "suffix": suffix,
        "reference": reference,
        "pool": [name for name in (invert.get("pool") or []) if isinstance(name, str)],
    }


class _EditableColumnName(QLineEdit):
    # The column's name, editable in place like a result-card title: it reads as plain text
    # (frameless) and shows the effective name (the rename, or the original when unchanged).
    # Clicking edits it; committing an empty value (or the original) clears the rename. Tab on an
    # empty field fills the original name so the user can edit from it -- intercepted in event()
    # because the focus framework consumes Tab before keyPressEvent.
    def __init__(self, parent, original, new_name, on_commit):
        super().__init__(parent)
        self._original = original
        self._new_name = new_name or ""
        self._on_commit = on_commit
        self.setFrame(False)
        self.setPlaceholderText("Tab for original name")
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self._refresh_display()

    def _effective(self):
        return self._new_name or self._original

    def _refresh_display(self):
        if not self.hasFocus():
            self.setText(self._effective())
            self.home(False)
        self.setToolTip(self._effective())
        set_stylesheet(
            self,
            css(background="transparent", border="none", padding="0", font_size=Style.FontSize.regular),
            _tooltip_css(),
        )
        font = self.font()
        font.setBold(bool(self._new_name))  # emphasise only a renamed column, not every title
        self.setFont(font)

    def set_new_name(self, new_name):
        self._new_name = new_name or ""
        self._refresh_display()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.setText(self._new_name)
        self.selectAll()

    def focusOutEvent(self, event):
        text = self.text().strip()
        self._new_name = "" if text == self._original else text
        super().focusOutEvent(event)
        self._refresh_display()
        self._on_commit(self._new_name)

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clearFocus()
            return
        if key == Qt.Key.Key_Escape:
            self.setText(self._new_name)
            self.clearFocus()
            return
        super().keyPressEvent(event)

    def event(self, e):
        if e.type() == QEvent.Type.ShortcutOverride and e.key() == Qt.Key.Key_Escape:
            e.accept()  # cancels the edit here, instead of leaving the study (the window's Escape shortcut)
            return True
        if e.type() == QEvent.Type.KeyPress and e.key() == Qt.Key.Key_Tab and not self.text():
            self.setText(self._original)
            return True
        return super().event(e)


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


class IISPWACColumnEditor(ItemInSidePanelWithAutoConfig):
    """Preprocess column editor (variant C): a scannable master LIST of columns on top, and an
    INSPECTOR below that edits the current selection. Several columns can be selected at once
    (click = one, Ctrl/Cmd-click = toggle, Shift-click = range) and then a type, color, mapping,
    order, inversion, normalization or delete is applied to all of them in one go -- e.g. recode or
    reverse-score a whole block of Likert items at once. Each column is shown the app's standard way:
    the type icon and the name on the column's color tag. The optional "invert" and "normalize" spec
    keys are absent from older projects, which load unchanged."""

    def __init__(self):
        super().__init__()
        self.handler_changed = None
        self.handler_column_picked = None  # called with the output name of a column the user clicked
        self.specs = {}  # original_name -> spec dict
        self.unique_values = {}  # original_name -> sorted list of (python) unique values
        self.original_types = {}  # original_name -> the column's original ColumnType value
        self.original_colors = {}  # original_name -> the column's upstream color ("no change" baseline)
        self._upstream_ordered = set()  # original names that arrive with an assigned category order
        self._upstream_inverted = set()  # original names that arrive already marked as inverted
        self.order = []  # current column order (original names)
        self.row_widgets = {}  # original_name -> {row, icon, name, flags}
        self._row_state = {}  # original_name -> last-rendered visual state tuple (refresh skip cache)
        self.selection = []  # currently selected original names (the inspector edits these)
        self._anchor = None  # anchor for Shift-range selection
        self._last_clicked = None
        self._alert_names = set()
        self._built_columns = None
        self._built_result_id = None
        self._suppress = False
        self.list_scroll = None
        self._viewport = None  # the panel's scroll viewport: the column list grows to fill it
        self._watcher = None

    # ------------------------------------------------------------------ layout
    def post_init(self, name, parent_widget):
        self.name = name
        self.widget = QWidget(parent_widget)
        self.layout = QVBoxLayout(self.widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(6)

    def configure(self, **kwargs):
        data_label = kwargs.get("data_source") or "Auto"
        result_id = kwargs["result_id"]
        saved = kwargs.get(self.name) or []
        saved_by_original = {s["original"]: s for s in saved if isinstance(s, dict) and "original" in s}

        try:
            data = DATA_MANAGER.get_data_from_data_label(data_label=data_label, current_result_id=result_id)
            # The ID column is system-managed and must not be modifiable here; hide it.
            columns = [col for col in data.get_all_columns_as_column_types() if col.column_type != ColumnType.ID]
        except Exception:
            columns = []

        self.order = [col.column_name for col in columns]
        self.original_types = {col.column_name: col.column_type.value for col in columns}
        self.original_colors = {
            col.column_name: (col.color if isinstance(col.color, str) and col.color else None) for col in columns
        }
        self._upstream_ordered = {col.column_name for col in columns if col.order}
        self._upstream_inverted = {col.column_name for col in columns if col.inverted}
        self.unique_values = {}
        specs = {}
        for col in columns:
            uniques = self._sorted_unique(col)
            self.unique_values[col.column_name] = uniques
            specs[col.column_name] = self._spec_from(saved_by_original.get(col.column_name), col, uniques)
        self.specs = specs

        # Keep the selection pointing at columns that still exist.
        self.selection = [n for n in self.selection if n in self.specs]

        if self.order != self._built_columns or result_id != self._built_result_id:
            self._rebuild()
            self._built_columns = list(self.order)
            self._built_result_id = result_id
        else:
            self._refresh_list()
            self._refresh_inspector()

    def _sorted_unique(self, col):
        values = [_to_python(v) for v in col.data_series.dropna().unique()]
        if col.order:
            ranked = sorted((v for v in values if v in col.order), key=lambda v: col.order[v])
            unranked = sorted_numeric_or_alpha(v for v in values if v not in col.order)
            return ranked + unranked
        return sorted_numeric_or_alpha(values)

    def _spec_from(self, saved, col, uniques):
        default_color = col.color if isinstance(col.color, str) and col.color else None
        if saved is None:
            return {
                "original": col.column_name,
                "new_name": "",
                "type": col.column_type.value,
                "order": None,
                "mapping": None,
                "remove": False,
                "invert": None,
                "mark_inverted": None,
                "normalize": None,
            }
        # Values that are not in the data now (a filter was added before this step) keep their recoding and rank.
        mapping = [[f, t] for f, t in (saved.get("mapping") or [])]
        mapping_dict = _normalized_mapping(mapping)
        mapped_uniques = unique_values([_mapped_value(value, mapping_dict) for value in uniques])
        order = list(saved.get("order") or [])
        if order:
            order = order + [v for v in mapped_uniques if v not in order]
        spec = {
            "original": col.column_name,
            "new_name": saved.get("new_name") or "",
            "type": saved.get("type") if saved.get("type") in _TYPES else col.column_type.value,
            "order": order or None,
            "mapping": mapping or None,
            "remove": bool(saved.get("remove", False)),
            "invert": _normalized_invert(saved.get("invert")),
            "mark_inverted": saved.get("mark_inverted") if isinstance(saved.get("mark_inverted"), bool) else None,
            "normalize": saved.get("normalize") if saved.get("normalize") in NORMALIZATION_METHODS[1:] else None,
        }
        if "color" in saved and saved.get("color") != default_color:
            spec["color"] = saved.get("color")
        return spec

    def _mapped_unique_values(self, name):
        mapping = _normalized_mapping(self.specs[name].get("mapping"))
        values = unique_values([_mapped_value(value, mapping) for value in self.unique_values.get(name, [])])
        return [value for value in values if not is_empty_value(value)]  # missing is not a category

    def get_kwargs(self):
        specs = [self.specs[name] for name in self.order if name in self.specs]
        # Drop untouched columns entirely (keeps the JSON small; see _is_default_spec).
        return {self.name: [s for s in specs if not self._is_default_spec(s)]}

    def _is_default_spec(self, spec) -> bool:
        if spec.get("remove"):
            return False
        if (spec.get("new_name") or "").strip():
            return False
        if self._has_mapping(spec):
            return False
        if spec.get("order"):
            return False
        if spec.get("invert") or spec.get("normalize") or spec.get("mark_inverted") is not None:
            return False
        if "color" in spec:
            return False
        return spec.get("type") == self.original_types.get(spec.get("original"))

    @staticmethod
    def _has_mapping(spec) -> bool:
        return any(f != t for f, t in (spec.get("mapping") or []))

    def _effective_color(self, name):
        spec = self.specs.get(name, {})
        return spec["color"] if "color" in spec else self.original_colors.get(name)

    def _effective_name(self, name):
        return (self.specs.get(name, {}).get("new_name") or "").strip() or name

    def _numeric_values(self, name):
        """(numeric values after recoding, labels that are not numbers)."""
        numbers_, other = [], []
        for value in self._mapped_unique_values(name):
            try:
                numbers_.append(float(value))
            except (TypeError, ValueError):
                other.append(str(value))
        return numbers_, other

    def _invertible(self, name) -> bool:
        """Numeric columns only: reversing an ordinal's category order would be ignored by every study
        that reads its labels as numbers (sums, Cronbach's alpha)."""
        return self.specs.get(name, {}).get("type") == ColumnType.NUMERIC.value

    def _source_inverted(self, name) -> bool:
        """Whether the column is inverted before this study's own Invert: marked here, or upstream."""
        mark = self.specs.get(name, {}).get("mark_inverted")
        return mark if mark is not None else name in self._upstream_inverted

    def _is_inverted(self, name) -> bool:
        """Whether the column comes out inverted (a new inverted copy leaves the original as it was)."""
        invert = self.specs.get(name, {}).get("invert")
        flips = bool(invert) and invert["mode"] == "replace"
        return self._source_inverted(name) != flips

    def _default_order(self, name):
        """The category order without an override here: the one assigned upstream, else the natural one."""
        values = self._mapped_unique_values(name)
        return values if name in self._upstream_ordered else sorted_numeric_or_alpha(values)

    # ------------------------------------------------------------------ build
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

        if not self.order:
            hint = QLabel("Connect a data source above to edit its columns.", self.widget)
            set_stylesheet(hint, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText))
            self.layout.addWidget(hint)
            self.inspector = None
            self.widget.setUpdatesEnabled(True)
            return

        # Toolbar: selection count + select-all / none helpers.
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(2, 0, 2, 0)
        toolbar.setSpacing(6)
        self.count_label = QLabel("", self.widget)
        self.count_label.setToolTip(f"Click to select a column, {_CTRL}-click to add one, Shift-click for a range")
        set_stylesheet(
            self.count_label, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText), _tooltip_css()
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

        hint = QLabel(f"{_CTRL}-click or Shift-click to select several", self.widget)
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
            spec = self.specs.get(name, {})
            is_sel = name in selected
            removed = bool(spec.get("remove"))
            color = self._effective_color(name)
            has_color = isinstance(color, str) and bool(color)

            # Skip rows whose visible state is unchanged: a plain selection click then only restyles
            # the one or two rows that gained/lost selection, instead of every row (which thrashes
            # setStyleSheet and makes the panel feel slow with many columns).
            state = (
                is_sel,
                name in self._alert_names,
                removed,
                color,
                spec.get("type"),
                self._effective_name(name),
                bool((spec.get("new_name") or "").strip()),
                self._has_mapping(spec),
                bool(spec.get("order")),
                str(spec.get("invert")),
                spec.get("normalize"),
                self._is_inverted(name),
            )
            if self._row_state.get(name) == state:
                continue
            self._row_state[name] = state

            # Row paint: the color tag fills the row (transparent when none); selection and the
            # broken-cast alert are shown as a border so they read on top of any tag color.
            if name in self._alert_names:
                border = "2px solid red"
            elif is_sel:
                border = f"2px solid {Style.Color.Highlight}"
            else:
                border = "2px solid transparent"
            if has_color:
                background = color
            elif is_sel:
                background = Style.Color.Selection
            else:
                background = "transparent"
            set_stylesheet(widgets["row"], css(background=background, border=border, border_radius="5px"))

            # Type icon suited to the tag (dark icon on a light tag, light on a dark one).
            try:
                ctype = ColumnType(spec.get("type"))
            except ValueError:
                ctype = ColumnType.NOMINAL
            widgets["icon"].setPixmap(column_type_icon(ctype, color, self._is_inverted(name)).pixmap(16, 16))

            text_color = column_text_color(color) or (
                str(Style.Color.SecondaryText) if removed else str(Style.Color.Text)
            )
            # A tick as well as the border: the border alone is hard to see next to some tag colors.
            widgets["tick"].setPixmap(
                qta.icon("mdi6.check-bold", color=text_color).pixmap(14, 14) if is_sel else QPixmap()
            )

            # Name: effective name; struck through when removed; a color-suited text color on a tag.
            effective = self._effective_name(name)
            widgets["name"].setText(effective)
            tooltip = self._row_tooltip(name)
            widgets["name"].setToolTip(tooltip)
            widgets["icon"].setToolTip(tooltip)
            font = widgets["name"].font()
            font.setBold(bool((spec.get("new_name") or "").strip()))
            font.setStrikeOut(removed)
            widgets["name"].setFont(font)
            set_stylesheet(
                widgets["name"],
                css(background="transparent", border="none", color=text_color),
                _tooltip_css(),
            )

            self._fill_pills(widgets["flags"], widgets["row"], name)
        if getattr(self, "count_label", None) is not None:
            self.count_label.setText(f"{len(self.selection)} of {len(self.order)} columns selected")

    def _changes(self, name):
        """The column's edits as (icon, text) pairs, for the row badges and tooltip. The type has no
        badge: the row's type icon already shows it."""
        spec = self.specs.get(name, {})
        if spec.get("remove"):
            return [("mdi6.trash-can-outline", "Deleted from the output")]
        changes = []
        if spec.get("type") != self.original_types.get(name):
            changes.append((None, f"Type: {self.original_types.get(name)} {RARROW} {spec.get('type')}"))
        if self._has_mapping(spec):
            count = sum(f != t for f, t in spec["mapping"])
            changes.append(("mdi6.format-list-numbered", f"Recoded: {count} value{'s' if count != 1 else ''}"))
        if spec.get("order"):
            changes.append(("mdi6.sort-variant", "Category order set"))
        invert = spec.get("invert")
        if invert:
            new_name = f"{invert['prefix']}{self._effective_name(name)}{invert['suffix']}"
            changes.append(
                (
                    "mdi6.swap-vertical",
                    f"Inverted copy added: {new_name}" if invert["mode"] == "add" else "Inverted (reverse-scored)",
                )
            )
        if spec.get("mark_inverted") is not None:
            changes.append((None, "Marked as inverted" if spec["mark_inverted"] else "Inverted mark removed"))
        if spec.get("normalize"):
            changes.append(("mdi6.chart-bell-curve", f"Normalized: {spec['normalize']}"))
        return changes

    def _row_tooltip(self, name):
        effective = self._effective_name(name)
        lines = [effective] if effective == name else [effective, f"Was: {name}"]
        if self._is_inverted(name) and not self.specs[name].get("invert"):
            lines.append("Inverted (reverse-scored)")
        return "\n".join(lines + [text for _, text in self._changes(name)])

    def _fill_pills(self, layout, parent, name):
        self._clear_layout(layout)
        for icon_name, text in self._changes(name):
            if icon_name is None:
                continue
            badge = QLabel(parent)
            badge.setFixedSize(20, 18)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setPixmap(qta.icon(icon_name, color=Style.Color.Text.value).pixmap(14, 14))
            badge.setToolTip(text)
            set_stylesheet(
                badge,
                css(
                    background=Style.Color.BackgroundEdit,
                    border=f"1px solid {Style.Color.BorderElevated}",
                    border_radius="5px",
                ),
                _tooltip_css(),
            )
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
        if name in chosen and self.handler_column_picked is not None:
            shown = self.selection[0] if shift else name  # a range is shown from its start
            self.handler_column_picked(self._effective_name(shown))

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
    def _clear_inspector(self):
        self._clear_layout(self.inspector_layout)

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
        if getattr(self, "inspector", None) is None:
            return
        self._build_inspector()
        self._fit_list_height()

    def _build_inspector(self):
        self.inspector.setUpdatesEnabled(False)  # batch teardown + rebuild -> no flash of ghost widgets
        self._suppress = True
        self._clear_inspector()
        sel = self.selection
        if not sel:
            hint = QLabel("Select one or more columns above to edit them.", self.inspector)
            set_stylesheet(hint, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText, border="none"))
            self.inspector_layout.addWidget(hint)
            self._suppress = False
            self.inspector.setUpdatesEnabled(True)
            return

        multi = len(sel) > 1

        # Header: the name itself (editable when a single column) + per-selection actions.
        header = QHBoxLayout()
        header.setSpacing(6)
        if multi:
            title = QLabel(f"{len(sel)} columns selected", self.inspector)
            title.setToolTip(", ".join(sel))
            title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            set_stylesheet(title, css(border="none", font_size=Style.FontSize.regular), _tooltip_css())
            header.addWidget(title, 1)
        else:
            name_field = _EditableColumnName(
                self.inspector,
                original=sel[0],
                new_name=self.specs[sel[0]]["new_name"],
                on_commit=lambda value, n=sel[0]: self._rename(n, value),
            )
            header.addWidget(name_field, 1)
            index = self.order.index(sel[0])
            copy_btn = self._icon_button("mdi6.content-copy", "Copy the settings of the column above")
            copy_btn.setEnabled(index > 0)
            if index == 0:
                copy_btn.setToolTip("No column above")
            copy_btn.clicked.connect(lambda _=False, n=sel[0]: self._copy_from_above(n))
            header.addWidget(copy_btn)

        reset_btn = self._icon_button("mdi6.backup-restore", "Undo every change to the selection")
        reset_btn.clicked.connect(self._reset_selected)
        header.addWidget(reset_btn)

        all_removed = all(self.specs[n].get("remove") for n in sel)
        if all_removed:
            del_btn = self._icon_button("mdi6.delete-restore", "Restore: keep the selection in the output")
        else:
            del_btn = self._icon_button("mdi6.trash-can-outline", "Delete the selection from the output")
        del_btn.clicked.connect(lambda _=False, remove=not all_removed: self._set_removed(list(self.selection), remove))
        header.addWidget(del_btn)
        self.inspector_layout.addLayout(header)

        if all_removed:
            what = f"These {len(sel)} columns are" if multi else "This column is"
            note = QLabel(f"{what} deleted from the output. The source data keeps it.", self.inspector)
            set_stylesheet(note, css(border="none", color=Style.Color.SecondaryText, font_size=Style.FontSize.smaller))
            note.setWordWrap(True)
            self.inspector_layout.addWidget(note)
            restore = flat_button("Restore", self.inspector)
            restore.clicked.connect(lambda _=False: self._set_removed(list(self.selection), False))
            self.inspector_layout.addWidget(restore)
            self._suppress = False
            self.inspector.setUpdatesEnabled(True)
            return

        # Type + color.
        type_combo = NoScrollComboBox(self.inspector)
        type_combo.addItems(_TYPES)
        types = {self.specs[n]["type"] for n in sel}
        self._show_common_value(type_combo, types)
        type_combo.currentTextChanged.connect(self._apply_type)
        color_btn = QPushButton(self.inspector)
        color_btn.setToolTip("Color tag of the selection")
        color_btn.clicked.connect(lambda _=False, b=color_btn: self._open_color_picker(b))
        self._style_color_button(color_btn)
        self._add_field_row(self.inspector_layout, "Type", type_combo, color_btn)

        problem = self._cast_problem(sel)
        if problem:
            note = QLabel(problem, self.inspector)
            note.setTextFormat(Qt.TextFormat.PlainText)
            note.setWordWrap(True)
            set_stylesheet(note, css(border="none", color=Style.Color.Danger, font_size=Style.FontSize.smaller))
            self.inspector_layout.addWidget(note)

        # Only the controls that make sense for the current selection.
        actions = QHBoxLayout()
        actions.setSpacing(6)
        if multi:  # a single column is renamed right in the header
            rename_btn = flat_button(
                "Rename...",
                self.inspector,
                active=any((self.specs[n].get("new_name") or "").strip() for n in sel),
                tooltip="Rename all selected columns with one rule: strip or add text, or number them",
            )
            rename_btn.clicked.connect(lambda _=False: self._open_rename(list(self.selection), self.inspector))
            actions.addWidget(rename_btn, 1)
        map_btn = flat_button(
            "Recode...",
            self.inspector,
            active=any(self._has_mapping(self.specs[n]) for n in sel),
            tooltip="Replace values; applies to every selected column that has them",
        )
        map_btn.clicked.connect(lambda _=False: self._open_mapping(list(self.selection), self.inspector))
        actions.addWidget(map_btn, 1)
        if any(t in (ColumnType.ORDINAL.value, ColumnType.NOMINAL.value) for t in types):
            order_btn = flat_button(
                "Order...",
                self.inspector,
                active=any(self.specs[n].get("order") for n in sel),
                tooltip="Set the category order of every selected nominal or ordinal column",
            )
            order_btn.clicked.connect(lambda _=False: self._open_order(list(self.selection), self.inspector))
            actions.addWidget(order_btn, 1)
        self.inspector_layout.addLayout(actions)

        if types == {ColumnType.NUMERIC.value}:
            normalize_combo = NoScrollComboBox(self.inspector)
            normalize_combo.addItems(NORMALIZATION_METHODS)
            self._show_common_value(normalize_combo, {self.specs[n].get("normalize") or _NO_NORMALIZATION for n in sel})
            normalize_combo.currentTextChanged.connect(self._apply_normalize)
            self._add_field_row(self.inspector_layout, "Normalize", normalize_combo)

        # Invert (reverse-score), inline; or just the marker for data that arrived already inverted.
        if all(self._invertible(n) for n in sel):
            self._build_invert_section(sel)
        if ColumnType.NOMINAL.value not in types and not any(self.specs[n].get("invert") for n in sel):
            marked = [self._source_inverted(n) for n in sel]
            mark = QCheckBox("Mark as inverted", self.inspector)
            mark.setTristate(len(set(marked)) > 1)
            mark.setCheckState(
                Qt.CheckState.PartiallyChecked
                if len(set(marked)) > 1
                else Qt.CheckState.Checked if marked[0] else Qt.CheckState.Unchecked
            )
            mark.setToolTip(
                "For data that was already inverted, e.g. before the import. Adds the star to the\n"
                "column's type icon everywhere; the values stay as they are."
            )
            set_stylesheet(mark, css(border="none"), _tooltip_css())
            mark.clicked.connect(lambda _=False, on=not all(marked): self._mark_inverted(on))
            self.inspector_layout.addWidget(mark)

        self._suppress = False
        self.inspector.setUpdatesEnabled(True)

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
        set_stylesheet(label, css(border="none", color=Style.Color.SecondaryText), _tooltip_css())
        row.addWidget(label)
        row.addWidget(field, 1)
        if trailing is not None:
            row.addWidget(trailing)
        layout.addLayout(row)

    def _cast_problem(self, sel):
        """What a Numeric type would lose in the selected columns: labels that are not numbers."""
        lost = []
        for name in sel:
            if self.specs[name]["type"] == ColumnType.NUMERIC.value:
                lost.extend(self._numeric_values(name)[1])
        lost = list(dict.fromkeys(lost))
        if not lost:
            return ""
        examples = ", ".join(f'"{value}"' for value in lost[:3])
        if len(lost) > 3:
            examples += f" and {len(lost) - 3} more"
        return f"Not numbers, will become missing: {examples}. Use Recode to fix."

    def _build_invert_section(self, sel):
        states = [self.specs[n].get("invert") for n in sel]
        any_inv = any(states)

        checkbox = QCheckBox("Invert (reverse-score)", self.inspector)
        checkbox.setChecked(any_inv)
        checkbox.setToolTip("New value = reference - value")
        set_stylesheet(checkbox, css(border="none"), _tooltip_css())
        checkbox.toggled.connect(self._toggle_invert)
        self.inspector_layout.addWidget(checkbox)
        if not any_inv:
            return

        inverted = [n for n in sel if self.specs[n].get("invert")]
        settings = [self.specs[n]["invert"] for n in inverted]
        if len(inverted) < len(sel):
            self._add_note(f"On for {len(inverted)} of the {len(sel)} selected columns.")
        twice = [n for n in inverted if self._source_inverted(n)]
        if twice:
            which = "This column is" if len(sel) == 1 else f"{len(twice)} of these columns are"
            self._add_note(f"Note: {which} already inverted. Inverting again restores the original direction.")

        is_add = {s["mode"] for s in settings} == {"add"}
        add_checkbox = QCheckBox("Keep original, add a new column", self.inspector)
        add_checkbox.setChecked(is_add)
        set_stylesheet(add_checkbox, css(border="none"))
        add_checkbox.toggled.connect(self._set_invert_add_mode)
        self.inspector_layout.addWidget(add_checkbox)

        if is_add:
            kinds = {"suffix" if s["suffix"] else "prefix" for s in settings}
            texts = {s["suffix"] or s["prefix"] for s in settings}
            kind_combo = NoScrollComboBox(self.inspector)
            kind_combo.addItems(["Prefix", "Suffix"])
            self._show_common_value(kind_combo, {kind.capitalize() for kind in kinds})
            kind_combo.currentTextChanged.connect(self._set_invert_affix_kind)
            affix_field = QLineEdit(next(iter(texts)) if len(texts) == 1 else "", self.inspector)
            affix_field.setPlaceholderText("(mixed)" if len(texts) > 1 else "")
            style_field(affix_field)
            affix_field.editingFinished.connect(lambda f=affix_field: self._set_invert_affix(f.text()))
            affix_row = QHBoxLayout()
            affix_row.setSpacing(6)
            kind_combo.setFixedWidth(80)
            affix_row.addWidget(kind_combo)
            affix_row.addWidget(affix_field, 1)
            self.inspector_layout.addLayout(affix_row)

        manual = {s["reference"] for s in settings}
        auto = {self._auto_reference(n) for n in inverted}
        ref_field = QLineEdit(self.inspector)
        style_field(ref_field)
        if len(manual) > 1:
            ref_field.setPlaceholderText("(mixed)")
        elif manual != {None}:
            ref_field.setText(self._fmt_num(next(iter(manual))))
        elif len(auto) == 1 and auto != {None}:
            ref_field.setPlaceholderText(f"auto: {self._fmt_num(next(iter(auto)))}")
        else:
            ref_field.setPlaceholderText("auto: min + max")
        ref_field.editingFinished.connect(lambda f=ref_field: self._set_invert_reference(f.text()))
        self._add_field_row(
            self.inspector_layout,
            "Reference",
            ref_field,
            tooltip="New value = reference - value. Empty = min + max of the columns inverted together.\n"
            "Set it by hand if an extreme answer never occurs (6 for a 1-5 scale).",
        )

        preview = self._invert_preview(inverted)
        if preview:
            self._add_note(preview)

    def _add_note(self, text):
        note = QLabel(text, self.inspector)
        note.setTextFormat(Qt.TextFormat.PlainText)
        note.setWordWrap(True)
        set_stylesheet(note, css(border="none", color=Style.Color.SecondaryText, font_size=Style.FontSize.smaller))
        self.inspector_layout.addWidget(note)

    def _invert_preview(self, names):
        """The resulting recode of a short scale ("0 -> 4   1 -> 3 ..."), plus a note when columns
        inverted with one automatic reference do not span the same range (common: an extreme answer may
        simply not occur)."""
        references = {
            (
                self.specs[n]["invert"]["reference"]
                if self.specs[n]["invert"]["reference"] is not None
                else self._auto_reference(n)
            )
            for n in names
        }
        if len(references) != 1 or None in references:
            return ""
        reference = next(iter(references))
        ranges = {(min(v), max(v)) for v in (self._numeric_values(n)[0] for n in names) if v}
        lines = []
        values = sorted({v for n in names for v in self._numeric_values(n)[0]})
        if 0 < len(values) <= 10:
            lines.append("   ".join(f"{self._fmt_num(v)} {RARROW} {self._fmt_num(reference - v)}" for v in values))
        if len(ranges) > 1 and self.specs[names[0]]["invert"]["reference"] is None:
            lines.append(
                "Note: not every column uses the full range of answers. All of them are inverted with the "
                "same reference."
            )
        return "\n".join(lines)

    def _icon_button(self, icon_name, tooltip):
        button = QPushButton(self.inspector)
        button.setIcon(qta.icon(icon_name, color=str(Style.Color.Text)))
        button.setIconSize(QSize(16, 16))
        button.setFixedSize(28, CONTROL_HEIGHT)
        button.setToolTip(tooltip)
        style_flat_button(button)
        return button

    def _style_color_button(self, button):
        sel = self.selection
        effective = {self._effective_color(n) for n in sel}
        overridden = {("color" in self.specs[n]) for n in sel}
        uniform = len(effective) == 1
        eff = next(iter(effective)) if uniform else None
        all_override = overridden == {True}
        style_color_swatch(button, eff, emphasized=all_override and uniform)

    # ------------------------------------------------------------------ apply (to the selection)
    def _after_change(self):
        # A setting whose control no longer applies (and so is hidden) must not stay on unseen.
        for name in self.selection:
            spec = self.specs[name]
            if spec["type"] != ColumnType.NUMERIC.value:
                spec["normalize"] = None
            if spec.get("invert") and not self._invertible(name):
                spec["invert"] = None
            if spec["type"] == ColumnType.NOMINAL.value or spec.get("mark_inverted") == (
                name in self._upstream_inverted
            ):
                spec["mark_inverted"] = None  # not applicable, or the same as without it
        self._refresh_list()
        self._refresh_inspector()
        self._changed()

    def _apply_type(self, text):
        if self._suppress or text not in _TYPES:
            return
        for name in self.selection:
            self.specs[name]["type"] = text
        self._after_change()

    def _apply_normalize(self, text):
        if self._suppress or text not in NORMALIZATION_METHODS:
            return
        for name in self.selection:
            self.specs[name]["normalize"] = None if text == _NO_NORMALIZATION else text
        self._after_change()

    def _set_removed(self, names, removed):
        for name in names:
            self.specs[name]["remove"] = removed
        self._after_change()

    def _rename(self, name, new_name):
        if self.specs[name].get("new_name", "") == new_name:
            return  # focus left the field but the name is unchanged -- don't trigger a recompute
        self.specs[name]["new_name"] = new_name
        self._after_change()

    def _open_rename(self, names, near=None):
        kept = [self._effective_name(n) for n in self.order if n not in names and not self.specs[n].get("remove")]
        show_rename_popup(
            self.widget,
            [(n, self._effective_name(n)) for n in names],
            [ID_COLUMN_NAME, *kept],
            self._apply_names,
            near=near,
        )

    def _apply_names(self, new_names):
        """Set {original name -> new name}; going back to the original name clears the rename."""
        for name, new_name in new_names.items():
            self.specs[name]["new_name"] = "" if new_name == name else new_name
        self._after_change()

    def _reset_selected(self):
        for name in self.selection:
            spec = self.specs[name]
            spec["new_name"] = ""
            spec["type"] = self.original_types.get(name, spec["type"])
            spec["order"] = None
            spec["mapping"] = None
            spec["remove"] = False
            spec["invert"] = None
            spec["mark_inverted"] = None
            spec["normalize"] = None
            spec.pop("color", None)
        self._after_change()

    def _copy_from_above(self, name):
        index = self.order.index(name)
        if index == 0:
            return
        previous = self.specs[self.order[index - 1]]
        uniques = self.unique_values.get(name, [])
        spec = self.specs[name]
        spec["type"] = previous["type"]
        spec["invert"] = _normalized_invert(previous.get("invert"))
        spec["mark_inverted"] = previous.get("mark_inverted")
        spec["normalize"] = previous.get("normalize")
        if "color" in previous:
            spec["color"] = previous["color"]
        else:
            spec.pop("color", None)
        if previous["mapping"]:
            spec["mapping"] = [[f, t] for f, t in previous["mapping"] if f in uniques] or None
        else:
            spec["mapping"] = None
        if previous["order"]:
            mapped = self._mapped_unique_values(name)
            kept = [v for v in previous["order"] if v in mapped]
            spec["order"] = (kept + [v for v in mapped if v not in kept]) or None
        else:
            spec["order"] = None
        self._after_change()

    def _open_color_picker(self, near=None):
        sel = list(self.selection)
        if not sel:
            return
        colors = {self._effective_color(n) for n in sel}
        show_color_picker(
            self.widget,
            lambda color: self._apply_color(sel, color),
            current=next(iter(colors)) if len(colors) == 1 else None,
            on_keep=lambda: self._apply_color(sel, None, keep=True),
            near=near,
            dim=False,
        )

    def _apply_color(self, names, color, keep=False):
        """Apply a color tag to each selected column. `keep` (the picker's 'No change') drops the
        override so the column follows its upstream color; choosing the upstream color does the
        same, while any other color is stored as an explicit override."""
        for name in names:
            if keep or color == self.original_colors.get(name):
                self.specs[name].pop("color", None)
            else:
                self.specs[name]["color"] = color
        self._after_change()

    # ------------------------------------------------------------------ recode / order popups
    def _open_mapping(self, names, near=None):
        if not names:
            return
        # One row per distinct source value across the selected columns, with the target it currently
        # has in each column that contains it.
        rows = {}
        for name in names:
            mapping = _normalized_mapping(self.specs[name].get("mapping"))
            for value in self.unique_values.get(name, []):
                label = category_display_value(value)
                rows.setdefault(label, (value, []))[1].append(_mapped_value(value, mapping))
        numeric = [is_number_text(value) for value, _ in rows.values()]
        mostly_numbers = sum(numeric) > len(rows) / 2
        entries = [(label, value, targets) for label, (value, targets) in rows.items()]
        if mostly_numbers:
            # The answers that need recoding are the few that are not numbers ("21 years" among ages).
            entries = [e for e, ok in zip(entries, numeric) if not ok] + [e for e, ok in zip(entries, numeric) if ok]
        show_recode_popup(
            self.widget,
            f"Recode {len(names)} columns" if len(names) > 1 else f"Recode: {self._effective_name(names[0])}",
            entries,
            lambda changed: self._apply_mapping(names, changed),
            near=near,
            can_number=not mostly_numbers,
        )

    def _apply_mapping(self, names, changed):
        """Apply {display label -> typed text} to each selected column, for the values it has. Values
        not in `changed` keep the target they had. The text is cast to the source value's type (a
        numeric column keeps numeric targets, text that will not cast stays text); empty = missing.
        An all-identity result is stored as 'no mapping'."""
        for name in names:
            existing = _normalized_mapping(self.specs[name].get("mapping"))
            mapping = []
            for value in self.unique_values.get(name, []):
                label = category_display_value(value)
                if label not in changed:
                    target = _mapped_value(value, existing)
                elif changed[label] == ("" if is_empty_value(value) else str(value)):
                    target = value
                else:
                    target = cast_like(changed[label], value)
                mapping.append([value, target])
            present = {category_display_value(value) for value in self.unique_values.get(name, [])}
            mapping += [
                pair for pair in self.specs[name].get("mapping") or [] if category_display_value(pair[0]) not in present
            ]
            self.specs[name]["mapping"] = None if all(f == t for f, t in mapping) else mapping
            # An order set earlier follows its categories; ones that no longer exist are dropped.
            if self.specs[name].get("order"):
                mapped = self._mapped_unique_values(name)
                kept = [v for v in self.specs[name]["order"] if v in mapped]
                self.specs[name]["order"] = (kept + [v for v in mapped if v not in kept]) if kept else None
        self._after_change()

    def _open_order(self, names, near=None):
        names = [n for n in names if self.specs[n]["type"] in (ColumnType.ORDINAL.value, ColumnType.NOMINAL.value)]
        if not names:
            return
        # Union of the recoded values across the selected columns, in their order without an override.
        natural = []
        for name in names:
            natural.extend(value for value in self._default_order(name) if value not in natural)
        if len(names) > 1 and not any(name in self._upstream_ordered for name in names):
            natural = sorted_numeric_or_alpha(natural)
        saved = next((self.specs[name]["order"] for name in names if self.specs[name].get("order")), None) or []
        saved = [value for value in saved if value in natural]
        show_order_popup(
            self.widget,
            (
                f"Order categories of {len(names)} columns"
                if len(names) > 1
                else f"Order: {self._effective_name(names[0])}"
            ),
            saved + [value for value in natural if value not in saved],
            natural,
            lambda ordered: self._apply_order(names, ordered),
            near=near,
        )

    def _apply_order(self, names, ordered):
        """Apply a category order to each selected ordered column, filtered to the values it has.
        Matching the order it has without an override is stored as 'no order'."""
        for name in names:
            col_natural = self._default_order(name)
            col_order = [v for v in ordered if v in col_natural]
            self.specs[name]["order"] = col_order if (col_order and col_order != col_natural) else None
        self._after_change()

    def _auto_reference(self, name):
        """(min + max) over the recoded values of the columns inverted together with this one, matching
        what dp_preprocess_main computes; None when there are no numbers."""
        pool = {name, *((self.specs[name].get("invert") or {}).get("pool") or [])}
        values = [v for n in pool if n in self.specs for v in self._numeric_values(n)[0]]
        return min(values) + max(values) if values else None

    @staticmethod
    def _fmt_num(value):
        return str(int(value)) if float(value).is_integer() else f"{value:g}"

    def _toggle_invert(self, checked):
        if self._suppress:
            return
        pool = list(self.selection)
        for name in pool:
            self.specs[name]["invert"] = _normalized_invert({"mode": "replace", "pool": pool}) if checked else None
        self._after_change()

    def _set_invert_add_mode(self, checked):
        if self._suppress:
            return
        for name in self.selection:
            inv = self.specs[name].get("invert")
            if inv:
                inv["mode"] = "add" if checked else "replace"
        self._after_change()

    def _mark_inverted(self, marked):
        if self._suppress:
            return
        for name in self.selection:
            self.specs[name]["mark_inverted"] = marked
        self._after_change()

    def _set_invert_affix_kind(self, text):
        """Prefix <-> suffix; starts from that kind's default text."""
        kind = text.lower()
        if self._suppress or kind not in _INVERT_AFFIXES:
            return
        self._set_invert_values(**{"prefix": "", "suffix": "", kind: _INVERT_AFFIXES[kind]})

    def _set_invert_affix(self, text):
        if self._suppress:
            return
        inverts = [self.specs[n]["invert"] for n in self.selection if self.specs[n].get("invert")]
        kinds = {"suffix" if inv["suffix"] else "prefix" for inv in inverts}
        if len(kinds) != 1 or (not text.strip() and len({inv["suffix"] or inv["prefix"] for inv in inverts}) > 1):
            return  # "(mixed)" left as it is
        kind = next(iter(kinds))
        self._set_invert_values(**{kind: text.strip() or _INVERT_AFFIXES[kind]})

    def _set_invert_reference(self, text):
        if self._suppress:
            return
        text = text.strip().replace(",", ".")
        if (
            not text
            and len({self.specs[n]["invert"]["reference"] for n in self.selection if self.specs[n].get("invert")}) > 1
        ):
            return  # "(mixed)" left as it is
        try:
            reference = float(text) if text else None
        except ValueError:
            reference = None
        self._set_invert_values(reference=reference)

    def _set_invert_values(self, **values):
        """Change invert settings of the selected inverted columns; leaving a field unedited (it also
        fires on focus loss) changes nothing and must not trigger a recompute."""
        inverts = [self.specs[n]["invert"] for n in self.selection if self.specs[n].get("invert")]
        if all(inv[key] == value for inv in inverts for key, value in values.items()):
            return
        for inv in inverts:
            inv.update(values)
        self._after_change()

    # ------------------------------------------------------------------ misc
    def _changed(self):
        if self._suppress:
            return
        if self.handler_changed:
            self.handler_changed()
        self.on_recalculate()

    def set_handler_changed(self, handler):
        self.handler_changed = handler

    def set_handler_column_picked(self, handler):
        self.handler_column_picked = handler

    def set_alert(self, column_names):
        """Outline the given (original) columns in red (e.g. a failed Numeric cast). The selection stays
        where the user put it: this runs on every recompute, also while they edit another column."""
        self._alert_names = set(column_names or [])
        self._refresh_list()
        self._refresh_inspector()

    @log_method_noarg
    def clear_alert(self):
        if not self._alert_names:
            return
        self._alert_names = set()
        self._refresh_list()
