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
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPlainTextEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from src.common.constant import ColumnType, column_text_color
from src.data.data import infer_ordinal_order
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.controls import ElidedLabel, style_frame
from src.pyside_ext.elements.utility.primitive_elements import NoScrollComboBox
from src.pyside_ext.markup import css
from src.pyside_ext.overlay_popup import OverlayPopup
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.pyside_ext.value_popups import popup_content
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig

# Schema editor: one card per existing column with a read-only name, a single dropdown choosing how
# the Add-Respondent step should collect future entries (Integer / Decimal / free text / free text
# with suggestions / a fixed choice set), and -- for a choice column -- a popup to enter the legal
# answers. "Copy from above / below" propagate a setting to a neighbour. The schema never edits the
# data; it only produces a list of {name, mode, values} specs read by the sibling Add-Rows element.
# Columns are not renamed, recoloured, added or removed here (the data defines them).

_OPT_INT = "Integer"
_OPT_FLOAT = "Decimal"
_OPT_FREE = "Text (free)"
_OPT_HINTS = "Text (free, with hints)"
_OPT_CHOICE = "Text (choice)"
_TYPE_OPTIONS = [_OPT_INT, _OPT_FLOAT, _OPT_FREE, _OPT_HINTS, _OPT_CHOICE]
_OPTION_TO_MODE = {_OPT_INT: "int", _OPT_FLOAT: "float", _OPT_FREE: "free", _OPT_HINTS: "hints", _OPT_CHOICE: "choice"}
_MODE_TO_OPTION = {mode: option for option, mode in _OPTION_TO_MODE.items()}
_VALID_MODES = ("int", "float", "free", "hints", "choice")
_COPY_UP = "\u2191"
_COPY_DOWN = "\u2193"


def _legacy_mode(spec):
    """Map a project saved under the old {type, dtype} schema model onto a mode."""
    if spec.get("type") == ColumnType.NUMERIC.value:
        return "int" if spec.get("dtype") == "int" else "float"
    return "choice" if spec.get("values") else "free"


def _infer(col):
    """Guess how a column is entered: numeric columns as Integer / Decimal; a complete text column with
    fewer than 10 distinct values as a choice between them; anything else as free text."""
    if col.column_type == ColumnType.NUMERIC or col.column_dtype in ("int", "float"):
        return {"name": col.column_name, "mode": "int" if col.column_dtype == "int" else "float", "values": []}
    series = col.data_series
    has_missing = bool(series.isna().any()) or bool((series.astype(str).str.strip() == "").any())
    distinct = [str(value) for value in series.dropna().unique() if str(value).strip() != ""]
    if has_missing or not 0 < len(distinct) < 10:
        return {"name": col.column_name, "mode": "free", "values": []}
    if col.column_type == ColumnType.ORDINAL:
        order = {str(value): position for value, position in infer_ordinal_order(col).items()}
        distinct.sort(key=lambda value: order.get(value, len(order)))
    return {"name": col.column_name, "mode": "choice", "values": distinct}


class IISPWACSchemaEditor(ItemInSidePanelWithAutoConfig):
    def __init__(self):
        super().__init__()
        self.specs = []  # list of {name, mode, values (list[str])}
        self.cards = []  # per-column widget bundles, parallel to specs
        self._alert_names = set()
        self._built_signature = None
        self._result_id = None
        self._data_label = "Auto"
        self._suppress = False
        self._colors = {}  # column_name -> colour tag from the data (shown behind the name)

    def post_init(self, name, parent_widget):
        self.name = name
        self.widget = QWidget(parent_widget)
        self.layout = QVBoxLayout(self.widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(6)

    def configure(self, **kwargs):
        data_label = kwargs.get("data_source") or "Auto"
        result_id = kwargs["result_id"]
        self._result_id = result_id
        self._data_label = data_label
        saved = kwargs.get(self.name)

        # Always read the incoming columns: the schema mirrors them one-to-one (it configures
        # existing columns, never renames/adds/removes). Reconciling here keeps every spec aligned
        # with a real column by name, so a saved spec that has drifted (a column renamed/removed
        # upstream) can never leave a column unconfigured -- which previously showed as "no colour"
        # and the Add-Respondent step falling back to the wrong control.
        try:
            data = DATA_MANAGER.get_data_from_data_label(data_label=data_label, current_result_id=result_id)
            columns = [c for c in data.get_all_columns_as_column_types() if c.column_type != ColumnType.ID]
        except Exception:
            columns = []
        self._colors = {c.column_name: (c.color if isinstance(c.color, str) and c.color else None) for c in columns}

        shown = self.specs
        saved_by_name = {}
        for spec in saved or []:
            if isinstance(spec, dict):
                norm = self._normalize(spec)
                if norm["name"]:
                    saved_by_name.setdefault(norm["name"], norm)

        if columns:
            # One spec per current column, in column order, carrying the column's exact name. Reuse
            # the saved setting matched by that exact name, else seed a default from the column.
            self.specs = [saved_by_name.get(col.column_name) or self._seed(col) for col in columns]
        else:
            # No data to mirror (e.g. source not yet available): keep whatever was saved.
            self.specs = [self._normalize(spec) for spec in saved or [] if isinstance(spec, dict)]

        # Only rebuild the cards when they show something else (other columns, or an edit was undone). An
        # edit made here updates its widgets in place, so the combo being used is never destroyed mid-signal.
        signature = (result_id, tuple(spec["name"] for spec in self.specs))
        if signature != self._built_signature or self.specs != [self._normalize(spec) for spec in shown]:
            self._built_signature = signature
            self._rebuild()

    def get_kwargs(self):
        return {self.name: [self._normalize(spec) for spec in self.specs]}

    def set_alert(self, names):
        self._alert_names = set(names or [])
        for index in range(len(self.cards)):
            self._style_card(index)

    def clear_alert(self):
        if self._alert_names:
            self._alert_names = set()
            for index in range(len(self.cards)):
                self._style_card(index)

    # -------------------------------------------------------------- spec helpers
    @staticmethod
    def _normalize(spec):
        # Keep the name exactly as stored: it must match a data column byte-for-byte, and real
        # columns can carry trailing/leading whitespace (e.g. "Duration " from a spreadsheet).
        mode = spec.get("mode") if spec.get("mode") in _VALID_MODES else _legacy_mode(spec)
        return {
            "name": spec.get("name") or "",
            "mode": mode,
            "values": [str(v) for v in (spec.get("values") or [])],
        }

    @staticmethod
    def _seed(col):
        """What a column starts with: the schema of an earlier Add Rows step, else a guess."""
        if getattr(col, "entry_mode", None) in _VALID_MODES:
            values = [str(v) for v in (col.entry_values or [])]
            return {"name": col.column_name, "mode": col.entry_mode, "values": values}
        return _infer(col)

    def _changed(self):
        if not self._suppress:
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

    # -------------------------------------------------------------- build
    def _rebuild(self):
        self._clear_layout(self.layout)
        self.cards = []

        infer = QPushButton("Auto-infer from data", self.widget)
        infer.setToolTip("Guess every column again from the incoming data, replacing your changes")
        infer.clicked.connect(self._auto_infer)
        self.layout.addWidget(infer)

        for index, spec in enumerate(self.specs):
            self.layout.addWidget(self._card(index, spec))

    def _auto_infer(self):
        """Guess every column again from the incoming data, replacing what was set by hand."""
        try:
            data = DATA_MANAGER.get_data_from_data_label(data_label=self._data_label, current_result_id=self._result_id)
            columns = data.get_all_columns_as_column_types()
        except Exception:
            return
        self.specs = [_infer(col) for col in columns if col.column_type != ColumnType.ID]
        self._built_signature = (self._result_id, tuple(spec["name"] for spec in self.specs))
        self._rebuild()
        self._changed()

    def _card(self, index, spec):
        card = QFrame(self.widget)
        style_frame(card)
        box = QVBoxLayout(card)
        box.setContentsMargins(6, 6, 6, 6)
        box.setSpacing(6)

        # Header: read-only name (not renamed here), copy-from-above, copy-from-below.
        header = QHBoxLayout()
        name_label = ElidedLabel(spec["name"], card, padding=5)
        name_label.setToolTip(spec["name"])  # full name on hover (it may be clipped)
        name_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        color = self._colors.get(spec["name"])
        if color:
            # Paint the column's colour tag behind the name, so groups (e.g. a questionnaire block)
            # are easy to tell apart and you can see where one ends.
            set_stylesheet(
                name_label,
                css(
                    background=color,
                    color=column_text_color(color),
                    border="none",
                    border_radius="3px",
                    padding="1px 5px",
                ),
            )
        else:
            set_stylesheet(name_label, css(border="none"))
        header.addWidget(name_label, 1)

        copy_up = QPushButton(_COPY_UP, card)
        copy_up.setFixedSize(26, 24)
        if index == 0:
            copy_up.setEnabled(False)
            copy_up.setToolTip("No column above to copy from")
        else:
            copy_up.setToolTip("Copy this setting from the column above")
            copy_up.clicked.connect(lambda _c=False, i=index: self._copy_from(i, i - 1))
        header.addWidget(copy_up)

        copy_down = QPushButton(_COPY_DOWN, card)
        copy_down.setFixedSize(26, 24)
        if index == len(self.specs) - 1:
            copy_down.setEnabled(False)
            copy_down.setToolTip("No column below to copy from")
        else:
            copy_down.setToolTip("Copy this setting from the column below")
            copy_down.clicked.connect(lambda _c=False, i=index: self._copy_from(i, i + 1))
        header.addWidget(copy_down)

        fill_down = QPushButton(card)
        fill_down.setIcon(qta.icon("mdi6.chevron-double-down", color=str(Style.Color.Text)))
        fill_down.setFixedSize(26, 24)
        fill_down.setToolTip("Use this setting for all columns below")
        fill_down.setEnabled(index < len(self.specs) - 1)
        fill_down.clicked.connect(lambda _c=False, i=index: self._fill_down(i))
        header.addWidget(fill_down)
        box.addLayout(header)

        # Body: the input-type dropdown + the allowed-values popup button (choice columns only).
        body = QHBoxLayout()
        type_combo = NoScrollComboBox(card)
        type_combo.addItems(_TYPE_OPTIONS)
        type_combo.setCurrentText(_MODE_TO_OPTION.get(spec["mode"], _OPT_FREE))
        type_combo.currentTextChanged.connect(lambda text, i=index: self._on_type(i, text))
        body.addWidget(type_combo, 1)

        allowed_button = QPushButton("Allowed values...", card)
        allowed_button.clicked.connect(lambda _c=False, i=index: self._open_values(i))
        body.addWidget(allowed_button, 1)
        box.addLayout(body)

        self.cards.append(
            {"card": card, "name_label": name_label, "type_combo": type_combo, "allowed_button": allowed_button}
        )
        self._style_allowed(index)
        return card

    # -------------------------------------------------------------- styling
    @staticmethod
    def _set_bold(widget, bold):
        font = widget.font()
        font.setBold(bold)
        widget.setFont(font)

    def _style_card(self, index):
        style_frame(self.cards[index]["card"], alert=self.specs[index]["name"] in self._alert_names)

    def _style_allowed(self, index):
        spec = self.specs[index]
        button = self.cards[index]["allowed_button"]
        is_choice = spec["mode"] == "choice"
        count = len(spec["values"])
        # Show the number of values so a block of questions can be checked for the same set at a glance.
        button.setText(f"Allowed values ({count})..." if (is_choice and count) else "Allowed values...")
        button.setVisible(is_choice)
        if is_choice and count:
            button.setToolTip(", ".join(spec["values"]))  # the full value set on hover
        else:
            button.setToolTip("The legal answers (become the buttons when adding rows)")
        self._set_bold(button, is_choice and count > 0)

    # -------------------------------------------------------------- edits (no rebuild)
    def _on_type(self, index, option):
        if self._suppress:
            return
        self.specs[index]["mode"] = _OPTION_TO_MODE.get(option, "free")
        self._style_allowed(index)
        self._changed()

    def _copy_from(self, index, source_index):
        if not (0 <= source_index < len(self.specs)) or source_index == index:
            return
        self._copy_setting(index, source_index)
        self._changed()

    def _fill_down(self, index):
        for below in range(index + 1, len(self.specs)):
            self._copy_setting(below, index)
        self._changed()

    def _copy_setting(self, index, source_index):
        source = self.specs[source_index]
        current = self.specs[index]
        current["mode"] = source["mode"]
        current["values"] = list(source["values"])

        card = self.cards[index]
        self._suppress = True
        card["type_combo"].setCurrentText(_MODE_TO_OPTION.get(current["mode"], _OPT_FREE))
        self._suppress = False
        self._style_allowed(index)

    def _open_values(self, index):
        spec = self.specs[index]
        content, outer = popup_content(
            f"Allowed values: {spec['name']}", "One answer per line, in the order of the buttons."
        )
        content.setFixedWidth(360)

        editor = QPlainTextEdit(content)
        editor.setPlainText("\n".join(spec["values"]))
        editor.setMinimumHeight(200)
        outer.addWidget(editor)

        def on_close():
            values = []
            for line in editor.toPlainText().splitlines():
                text = line.strip()
                if text != "" and text not in values:
                    values.append(text)
            spec["values"] = values
            self._style_allowed(index)
            self._changed()

        initial = editor.toPlainText()
        OverlayPopup(
            self.widget,
            content,
            on_close=on_close,
            near=self.widget,
            dim=False,
            with_buttons=True,
            on_reset=lambda: editor.setPlainText(initial),
        )
