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
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from src.common.constant import ColumnType, column_text_color, column_type_icon
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.controls import ElidedLabel, flat_button, scroll_sideways
from src.pyside_ext.overlay_popup import OverlayPopup
from src.pyside_ext.styling import Style
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig


class _HScrollArea(QScrollArea):
    """A scroll area whose mouse wheel scrolls horizontally (the questions sit in a wide row)."""

    def wheelEvent(self, event):
        scroll_sideways(self.horizontalScrollBar(), event)


# Survey-style row entry. In the side panel one question (column) is shown at a time: multiple-choice
# questions list their variants as buttons (clicking one records the answer and advances), arrows
# move between questions, a button clears the current answer, and a button commits the respondent.
# Added respondents are listed below: click one to edit it, or duplicate / delete it. A pop-out
# opens a wide view with every question side-by-side for fast clicking.

_LIST_HEIGHT = 260  # of the list of respondents; a longer one scrolls
_CHOICE_TYPES = (ColumnType.NOMINAL.value, ColumnType.ORDINAL.value)


class IISPWACManualRows(ItemInSidePanelWithAutoConfig):
    def __init__(self):
        super().__init__()
        self.rows = []  # added respondents: list of {column_name: value}
        self.current = {}  # the in-progress respondent being entered in the popup
        self.editing_index = None  # index into rows being edited, or None when entering a new one
        self.columns = []
        self.col_types = {}
        self.col_dtypes = {}  # column_name -> "int" / "float" / "str"
        self.col_values = {}
        self.col_inverted = {}
        self.col_colors = {}
        self.col_modes = {}  # column_name -> schema entry_mode ("int"/"float"/"free"/"hints"/"choice") or None
        self.col_choices = {}  # column_name -> the answers listed in the schema (choices or hints)
        self.col_seen = {}  # column_name -> distinct values already present (suggestions for "hints")
        self._popout = None
        self._popout_outer = None
        self._popout_blocks = []
        self._popout_fields = []  # the text and number fields, in question order
        self._popout_qscroll = None
        self._popout_col_width = 170
        self._counter_label = None  # "answered X/Y" shown next to Apply

    def post_init(self, name, parent_widget):
        self.name = name
        self.widget = QWidget(parent_widget)
        # Spare height of the panel stays below, instead of spreading the list of respondents.
        self.widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.layout = QVBoxLayout(self.widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(6)

    def configure(self, **kwargs):
        data_label = kwargs.get("data_source") or "Auto"
        result_id = kwargs["result_id"]
        self.rows = list(kwargs.get(self.name) or [])

        # Entry modes come from the sibling schema editor (the per-column settings in this same study),
        # not from the data: the schema steers the entry UI without touching the stored data. Keyed by
        # the column's exact name.
        schema_by_name = {}
        for spec in kwargs.get("schema") or []:
            if isinstance(spec, dict) and spec.get("name"):
                schema_by_name.setdefault(spec["name"], spec)

        try:
            data = DATA_MANAGER.get_data_from_data_label(data_label=data_label, current_result_id=result_id)
            columns = data.get_all_columns_as_column_types()
        except Exception:
            columns = []

        self.columns = []
        self.col_types = {}
        self.col_dtypes = {}
        self.col_values = {}
        self.col_inverted = {}
        self.col_colors = {}
        self.col_modes = {}
        self.col_choices = {}
        self.col_seen = {}
        for column in columns:
            if column.column_type == ColumnType.ID:
                continue
            name = column.column_name
            self.columns.append(name)
            self.col_types[name] = column.column_type.value
            self.col_dtypes[name] = getattr(column, "column_dtype", None)
            self.col_inverted[name] = bool(column.inverted)
            self.col_colors[name] = column.color if isinstance(column.color, str) and column.color else None
            # Prefer the sibling schema spec; fall back to any entry mode carried on the column itself
            # (e.g. inherited from an upstream Add-Rows step) when this study has no spec for it yet.
            spec = schema_by_name.get(name)
            if spec is not None:
                self.col_modes[name] = spec.get("mode")
                self.col_choices[name] = [str(v) for v in (spec.get("values") or [])]
            else:
                self.col_modes[name] = getattr(column, "entry_mode", None)
                self.col_choices[name] = [str(v) for v in (getattr(column, "entry_values", None) or [])]
            # Distinct values already present -- suggestions for a "hints" column.
            seen = []
            for value in column.data_series.dropna().unique():
                text = str(value)
                if text != "" and text not in seen:
                    seen.append(text)
            self.col_seen[name] = seen
            # Fallback answer set when no schema mode is set: the prescribed category order if any,
            # else the values already present.
            order = getattr(column, "order", None) or {}
            if order:
                self.col_values[name] = [str(v) for v, _rank in sorted(order.items(), key=lambda kv: kv[1])]
            else:
                self.col_values[name] = list(seen)

        # Answers for a column that is no longer in the data stay in the rows (only hidden): it may come
        # back, e.g. when a rename in an earlier step is undone.
        if self.editing_index is not None and self.editing_index >= len(self.rows):
            self.editing_index = None
        self._rebuild()

    def get_kwargs(self):
        return {self.name: list(self.rows)}

    # -------------------------------------------------------------- helpers
    def _entry_plan(self, col):
        """How to collect this column's answer, as (kind, values, is_int):
        'choice' = only these buttons; 'hints' = these suggestion buttons plus a free "other" field;
        'number' = the calculator pad (is_int picks the layout); 'free' = a plain text field. Driven
        by the schema editor's entry mode, with a sensible fallback when no schema is set."""
        mode = self.col_modes.get(col)
        if mode == "choice":
            return "choice", self.col_choices.get(col, []), False
        if mode == "hints":
            # The hints from the schema, then the answers of earlier respondents (also those added here).
            added = [str(row.get(col, "")).strip() for row in self.rows]
            hints = dict.fromkeys([*self.col_choices.get(col, []), *self.col_seen.get(col, []), *added])
            return "hints", [hint for hint in hints if hint], False
        if mode == "free":
            return "free", [], False
        if mode in ("int", "float"):
            return "number", [], mode == "int"
        # No schema mode set: fall back to the column's own type.
        if self.col_types.get(col) == ColumnType.NUMERIC.value:
            return "number", [], self.col_dtypes.get(col) == "int"
        values = self.col_values.get(col, [])
        if self.col_types.get(col) in _CHOICE_TYPES and values:
            return "choice", values, False
        return "free", [], False

    def _changed(self):
        # on_recalculate() rebuilds the study's config from get_kwargs and recomputes the pipeline.
        self.on_recalculate()

    def _clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()  # deleteLater is async; until then it would paint over the new controls
                widget.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    def _summarize(self, row):
        parts = []
        for col in self.columns:
            value = row.get(col, "")
            if str(value).strip() != "":
                parts.append(f"{col}={value}")
        return ", ".join(parts) if parts else "(empty)"

    def _column_header(self, parent, col):
        """The app's standard column label: the type icon, then the name, on the column's colour tag
        (black/white text to suit) when it has one. Small, left/top-aligned -- no type text."""
        try:
            ctype = ColumnType(self.col_types.get(col, ColumnType.NOMINAL.value))
        except ValueError:
            ctype = ColumnType.NOMINAL
        if self._entry_plan(col)[0] == "number" and not self.col_seen.get(col):
            ctype = ColumnType.NUMERIC  # an empty column takes the type of its entry field
        color = self.col_colors.get(col)
        chip = QFrame(parent)
        row = QHBoxLayout(chip)
        row.setContentsMargins(4, 2, 4, 2)
        row.setSpacing(5)
        icon = QLabel(chip)
        icon.setPixmap(column_type_icon(ctype, color, self.col_inverted.get(col, False)).pixmap(15, 15))
        icon.setStyleSheet("QLabel{border:none;background:transparent;}")
        row.addWidget(icon)
        text_color = column_text_color(color)
        name = ElidedLabel(col, chip)
        name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        name.setToolTip(col)  # full column name on hover (it may be shortened)
        # Scope to QLabel, and give QToolTip its own readable colours, so the chip's (black/white)
        # text colour does not bleed into this widget's tooltip (which would be unreadable).
        name.setStyleSheet(
            f"QLabel{{border:none;background:transparent;font-weight:bold;font-size:{Style.FontSize.small};"
            + (f"color:{text_color};" if text_color else "")
            + "}"
            + self._tooltip_css()
        )
        row.addWidget(name, 1)
        clear = QPushButton(chip)
        clear.setIcon(qta.icon("mdi6.close", color=(text_color or str(Style.Color.SecondaryText))))
        clear.setIconSize(QSize(12, 12))
        clear.setFixedSize(18, 18)
        clear.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Tab goes from question to question
        clear.setToolTip("Clear this answer")
        clear.setStyleSheet("QPushButton{border:none;background:transparent;}")
        clear.clicked.connect(lambda _c=False, c=col: self._clear_answer(c))
        row.addWidget(clear)
        if color:
            chip.setStyleSheet(f"QFrame{{background:{color};border-radius:4px;}}")
        return chip

    def _question_block(self, parent, col, advance_on_click):
        """A single question: its standard column header, then the answer control the schema says to
        use -- fixed-choice buttons, suggestion buttons plus an "other" field, a number pad, or a
        plain text field. Flat and top-aligned."""
        block = QWidget(parent)
        box = QVBoxLayout(block)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(5)
        box.addWidget(self._column_header(block, col))

        kind, values, is_int = self._entry_plan(col)
        if kind in ("choice", "hints"):
            # Keep an existing answer selectable even if it is no longer in the list (e.g. a value
            # entered while the column was a choice set, after switching to free-with-hints, or an
            # allowed value that was later removed) -- so changing the schema never drops answers.
            value = str(self.current.get(col, ""))
            buttons = list(values)
            if value and value not in buttons:
                buttons.append(value)
            if buttons:
                self._add_choice_buttons(box, block, col, buttons, advance_on_click)
        if kind == "number":
            box.addWidget(self._number_pad(block, col, is_int=is_int))
        elif kind in ("free", "hints"):
            # "hints" keeps a free field below the suggestions so a new ("other") answer can be typed.
            self._add_free_field(box, block, col, placeholder="other..." if kind == "hints" else "type a value...")
        box.addStretch(1)  # keep the header + answers top-aligned when the card is taller
        return block

    def _add_choice_buttons(self, box, block, col, values, advance_on_click):
        value = str(self.current.get(col, ""))
        group = QButtonGroup(block)
        group.setExclusive(True)
        for variant in values:
            button = QPushButton(variant, block)
            button.setCheckable(True)
            button.setChecked(value == variant)
            button.setMinimumHeight(30)
            button.setToolTip(variant)  # full answer on hover
            button.setStyleSheet(self._variant_css())
            button.clicked.connect(
                lambda _checked=False, c=col, v=variant, adv=advance_on_click: self._select(c, v, adv)
            )
            group.addButton(button)
            box.addWidget(button)

    def _add_free_field(self, box, block, col, placeholder="type a value..."):
        value = str(self.current.get(col, ""))
        field = QLineEdit(block)
        field.setPlaceholderText(placeholder)
        field.setText(value)
        field.setCursorPosition(0)  # show the start of a long value, not its end
        field.setToolTip(value)
        self._apply_field_style(field)  # a filled field reads as "answered", like a checked choice
        field.textChanged.connect(field.setToolTip)
        field.textChanged.connect(lambda text, c=col: self.current.__setitem__(c, text.strip()))
        field.textChanged.connect(lambda _t, f=field: self._apply_field_style(f))
        field.textChanged.connect(lambda _t: self._update_counter())
        self._register_field(field)
        box.addWidget(field)

    def _register_field(self, field):
        """Enter moves to the next typed answer, as Tab does."""
        self._popout_fields.append(field)
        field.returnPressed.connect(lambda f=field: self._focus_next_field(f))

    def _focus_next_field(self, field):
        index = self._popout_fields.index(field) + 1
        if index < len(self._popout_fields):
            self._focus_field(self._popout_fields[index])

    def _focus_field(self, field):
        field.setFocus()
        field.selectAll()  # typing replaces the answer
        self._popout_qscroll.ensureWidgetVisible(field)

    def _number_pad(self, parent, col, is_int):
        wrap = QWidget(parent)
        v = QVBoxLayout(wrap)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        field = QLineEdit(wrap)
        field.setText(str(self.current.get(col, "")))
        field.setCursorPosition(0)
        field.setToolTip(field.text())
        self._apply_field_style(field)
        field.textChanged.connect(field.setToolTip)
        field.textChanged.connect(lambda text, c=col: self.current.__setitem__(c, text.strip()))
        field.textChanged.connect(lambda _t, f=field: self._apply_field_style(f))
        field.textChanged.connect(lambda _t: self._update_counter())
        # The first key of the pad replaces an answer that was already there (edited or duplicated respondent).
        field.setProperty("replace", bool(field.text()))
        field.textEdited.connect(lambda _t, f=field: f.setProperty("replace", False))
        self._register_field(field)
        v.addWidget(field)

        grid = QGridLayout()
        grid.setSpacing(3)
        for digit, r, c in (
            ("7", 0, 0),
            ("8", 0, 1),
            ("9", 0, 2),
            ("4", 1, 0),
            ("5", 1, 1),
            ("6", 1, 2),
            ("1", 2, 0),
            ("2", 2, 1),
            ("3", 2, 2),
        ):
            key = self._pad_button(wrap, digit, lambda _c=False, f=field, d=digit: self._pad_append(f, d))
            grid.addWidget(key, r, c)
        back = QPushButton(wrap)
        back.setIcon(qta.icon("mdi6.backspace-outline", color=str(Style.Color.Text)))
        back.setMinimumHeight(34)
        back.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        back.setToolTip("Backspace")
        back.clicked.connect(lambda _c=False, f=field: self._pad_back(f))
        zero = self._pad_button(wrap, "0", lambda _c=False, f=field: self._pad_append(f, "0"))
        if is_int:
            grid.addWidget(zero, 3, 0, 1, 2)
            grid.addWidget(back, 3, 2)
        else:
            grid.addWidget(self._pad_button(wrap, ".", lambda _c=False, f=field: self._pad_append(f, ".")), 3, 0)
            grid.addWidget(zero, 3, 1)
            grid.addWidget(back, 3, 2)
        v.addLayout(grid)
        return wrap

    @staticmethod
    def _pad_button(parent, text, handler):
        button = QPushButton(text, parent)
        button.setMinimumHeight(34)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(handler)
        return button

    @staticmethod
    def _pad_append(field, digit):
        text = "" if field.property("replace") else field.text()
        field.setProperty("replace", False)
        if digit == "." and "." in text:
            return
        field.setText(text + digit)

    @staticmethod
    def _pad_back(field):
        field.setProperty("replace", False)
        field.setText(field.text()[:-1])

    @staticmethod
    def _tooltip_css():
        # Explicit readable tooltip colours; needed because a widget stylesheet that sets `color`
        # otherwise bleeds into that widget's QToolTip (QTipLabel is itself a QLabel).
        return (
            f"QToolTip{{color:{Style.Color.Text};background:{Style.Color.BackgroundElevated};"
            f"border:1px solid {Style.Color.BorderElevated};padding:3px;}}"
        )

    @staticmethod
    def _field_css():
        return (
            f"QLineEdit{{border:1px solid {Style.Color.BorderElevated};border-radius:4px;padding:6px;"
            f"background:{Style.Color.Background};}}"
            f"QLineEdit:focus{{border:1px solid {Style.Color.Highlight};}}"
        )

    @staticmethod
    def _field_filled_css():
        # Mirror a checked choice button (highlight border + selection fill + bold), so a typed answer
        # is as visibly "answered" as a clicked one. 5px padding offsets the thicker border so the
        # field height does not jump when it fills.
        return (
            f"QLineEdit{{border:2px solid {Style.Color.Highlight};border-radius:4px;padding:5px;"
            f"background:{Style.Color.Selection};font-weight:bold;}}"
            f"QLineEdit:focus{{border:2px solid {Style.Color.Highlight};}}"
        )

    def _apply_field_style(self, field):
        field.setStyleSheet(self._field_filled_css() if field.text().strip() else self._field_css())

    @staticmethod
    def _variant_css():
        return (
            f"QPushButton{{text-align:left;padding:6px 10px;border:1px solid {Style.Color.BorderElevated};"
            f"border-radius:4px;background:{Style.Color.Background};}}"
            f"QPushButton:hover{{border:1px solid {Style.Color.Highlight};}}"
            f"QPushButton:checked{{border:2px solid {Style.Color.Highlight};"
            f"background:{Style.Color.Selection};font-weight:bold;}}"
        )

    # -------------------------------------------------------------- side panel (add + list)
    def _rebuild(self):
        self._clear_layout(self.layout)
        if not self.columns:
            info = QLabel(
                "No columns yet. Connect a data source above to add rows to it.",
                self.widget,
            )
            info.setWordWrap(True)
            self.layout.addWidget(info)
            return

        add = QPushButton("Add respondent", self.widget)
        add.setMinimumHeight(34)
        add.setStyleSheet("QPushButton{font-weight:bold;}")
        add.clicked.connect(self._start_add)
        self.layout.addWidget(add)

        header = QLabel(f"Respondents ({len(self.rows)})", self.widget)
        header.setStyleSheet("font-weight:bold;")
        self.layout.addWidget(header)
        if not self.rows:
            hint = QLabel("None yet. Click Add respondent.", self.widget)
            hint.setWordWrap(True)
            hint.setStyleSheet(f"color:{Style.Color.SecondaryText};")
            self.layout.addWidget(hint)
            return

        scroll = QScrollArea(self.widget)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{border:none;}")
        container = QWidget()
        inner = QVBoxLayout(container)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(1)
        for index, row in enumerate(self.rows):
            inner.addWidget(self._respondent_row(index, row))
        inner.addStretch(1)
        scroll.setWidget(container)
        scroll.setFixedHeight(min(container.sizeHint().height() + 2, _LIST_HEIGHT))
        self.layout.addWidget(scroll)

    def _respondent_row(self, index, row):
        frame = QWidget()
        line = QHBoxLayout(frame)
        line.setContentsMargins(2, 0, 2, 0)
        line.setSpacing(2)

        # Just the (enumerated) identifier; the full answers show on hover, as in other modules.
        label = QPushButton(f"Respondent {index + 1}", frame)
        label.setToolTip(self._summarize(row))
        label.setCursor(Qt.PointingHandCursor)
        label.setStyleSheet("QPushButton{text-align:left;border:none;background:transparent;padding:3px;}")
        label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        label.clicked.connect(lambda _c=False, i=index: self._edit(i))
        line.addWidget(label, 1)

        dup = QPushButton(frame)
        dup.setIcon(qta.icon("mdi6.content-copy", color=str(Style.Color.SecondaryText)))
        dup.setIconSize(QSize(15, 15))
        dup.setFixedSize(24, 22)
        dup.setToolTip("Duplicate")
        dup.setStyleSheet("QPushButton{border:none;background:transparent;}")
        dup.clicked.connect(lambda _c=False, i=index: self._duplicate(i))
        line.addWidget(dup)

        delete = QPushButton(frame)
        delete.setIcon(qta.icon("mdi6.delete-outline", color=str(Style.Color.Danger)))
        delete.setIconSize(QSize(15, 15))
        delete.setFixedSize(24, 22)
        delete.setToolTip("Delete")
        delete.setStyleSheet("QPushButton{border:none;background:transparent;}")
        delete.clicked.connect(lambda _c=False, i=index: self._delete(i))
        line.addWidget(delete)
        return frame

    # -------------------------------------------------------------- actions
    def _select(self, col, value, advance=False):
        # Record the answer. The exclusive button group already shows the selection, so there is no
        # rebuild -- that keeps the wide pop-out responsive and preserves its scroll. The study is
        # signalled only when the respondent is applied.
        self.current[col] = value
        self._update_counter()

    def _answered_count(self):
        return sum(1 for col in self.columns if str(self.current.get(col, "")).strip() != "")

    def _update_counter(self):
        if self._counter_label is None:
            return
        answered = self._answered_count()
        total = len(self.columns)
        self._counter_label.setText(f"{answered}/{total} answered")
        done = total > 0 and answered == total
        self._counter_label.setStyleSheet(
            f"font-weight:bold;color:{Style.Color.Highlight if done else Style.Color.SecondaryText};"
        )

    def _clear_answer(self, col):
        self.current.pop(col, None)
        self._refresh_popout()

    def _start_add(self):
        self.editing_index = None
        self.current = {}
        self._open_popout()

    def _edit(self, index):
        if 0 <= index < len(self.rows):
            self.editing_index = index
            self.current = dict(self.rows[index])
            self._open_popout()

    def _apply(self):
        """Commit the respondent being entered/edited, then close the popup."""
        if any(str(v).strip() != "" for v in self.current.values()):
            if self.editing_index is not None:
                self.rows[self.editing_index] = dict(self.current)
            else:
                self.rows.append(dict(self.current))
            self._changed()  # signal per add/save -> autosave snapshot
        if self._popout is not None:
            self._popout.close()  # _popout_closed resets state and rebuilds the side panel

    def _cancel_popup(self):
        if self._popout is not None:
            self._popout.close()

    def _duplicate(self, index):
        if 0 <= index < len(self.rows):
            self.rows.insert(index + 1, dict(self.rows[index]))
            self._rebuild()
            self._changed()

    def _delete(self, index):
        if 0 <= index < len(self.rows):
            self.rows.pop(index)
            self._rebuild()
            self._changed()

    # -------------------------------------------------------------- pop-out (left modal overlay)
    def _open_popout(self):
        window = self.widget.window()
        content = QFrame()
        # Span (almost) the whole window, over the side panel too -- the pop-out is modal. A 16px
        # left margin and a wider right margin leave room for the overlay's top-right close button.
        content.setFixedSize(max(320, window.width() - 76), int(window.height() * 0.9))
        content.setStyleSheet(
            f"QFrame{{background:{Style.Color.BackgroundElevated};"
            f"border:1px solid {Style.Color.BorderElevated};border-radius:6px;}}"
            "QLabel{border:none;background:transparent;}"  # a QLabel is a QFrame too
        )
        self._popout_outer = QVBoxLayout(content)
        self._popout_outer.setContentsMargins(12, 12, 12, 12)
        self._popout_outer.setSpacing(8)
        self._fill_popout()
        self._popout = OverlayPopup(self.widget, content, on_close=self._popout_closed)
        if self._popout_fields:
            self._focus_field(self._popout_fields[0])

    def _popout_closed(self):
        self._popout = None
        self._popout_outer = None
        self._popout_blocks = []
        self._popout_fields = []
        self._popout_qscroll = None
        self._counter_label = None
        self.current = {}
        self.editing_index = None
        self._rebuild()

    def _refresh_popout(self):
        if self._popout is not None and self._popout_outer is not None:
            self._fill_popout()

    def _fill_popout(self):
        saved_scroll = self._popout_qscroll.horizontalScrollBar().value() if self._popout_qscroll else 0
        self._clear_layout(self._popout_outer)
        self._popout_blocks = []
        self._popout_fields = []
        editing = self.editing_index is not None

        # Top bar: title, a column-width slider, and the big Apply + Cancel on the right.
        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel(f"Edit respondent {self.editing_index + 1}" if editing else "New respondent")
        title.setStyleSheet("font-weight:bold;")
        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(QLabel("Narrow"))
        slider = QSlider(Qt.Horizontal)
        slider.setFixedWidth(160)
        slider.setRange(60, 340)
        slider.setValue(self._popout_col_width)
        slider.valueChanged.connect(self._set_popout_width)
        top.addWidget(slider)
        top.addWidget(QLabel("Wide"))
        top.addStretch(1)
        # How many questions are answered, so progress is visible without scrolling the whole row.
        self._counter_label = QLabel()
        top.addWidget(self._counter_label)
        self._update_counter()
        apply_button = flat_button("Apply (save)" if editing else "Apply (add)", primary=True)
        apply_button.setMinimumWidth(130)
        apply_button.clicked.connect(self._apply)
        top.addWidget(apply_button)
        cancel_button = flat_button("Cancel")
        cancel_button.setMinimumWidth(78)
        cancel_button.clicked.connect(self._cancel_popup)
        top.addWidget(cancel_button)
        self._popout_outer.addLayout(top)

        # Questions in a wide, horizontally-scrolling (mouse-wheel) row.
        qscroll = _HScrollArea()
        qscroll.setWidgetResizable(True)
        qscroll.setCornerWidget(QWidget(qscroll))  # the native corner paints a stray edge
        qscroll.setStyleSheet("QScrollArea{border:none;}")
        qcontainer = QWidget()
        qrow = QHBoxLayout(qcontainer)
        qrow.setContentsMargins(0, 0, 0, 0)
        qrow.setSpacing(8)
        qrow.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        for col in self.columns:
            block = self._question_block(qcontainer, col, advance_on_click=False)
            block.setFixedWidth(self._popout_col_width)
            self._popout_blocks.append(block)
            qrow.addWidget(block)
        qrow.addStretch(1)
        qscroll.setWidget(qcontainer)
        self._popout_outer.addWidget(qscroll, 1)
        self._popout_qscroll = qscroll
        QTimer.singleShot(0, qscroll, lambda v=saved_scroll: qscroll.horizontalScrollBar().setValue(v))

    def _set_popout_width(self, value):
        self._popout_col_width = value
        for block in self._popout_blocks:
            block.setFixedWidth(value)
