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


from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit, QPushButton, QSizePolicy

from src.common.constant import ColumnType
from src.data.data import infer_ordinal_order
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.controls import ElidedLabel, flat_button
from src.pyside_ext.elements.utility.primitive_elements import NoScrollComboBox
from src.pyside_ext.markup import css
from src.pyside_ext.overlay_popup import OverlayPopup
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.pyside_ext.value_popups import popup_content
from src.side_area_panel.iispwac.column_list_editor import ColumnListEditor, tooltip_css

# Schema editor: chooses for every column how the Add-Respondent step collects future entries (Integer /
# Decimal / free text / free text with suggestions / a fixed choice set), and -- for the last two -- the
# suggested or legal answers. It has the list of columns of Column Properties, so several can be set at once.
# The schema never edits the data; it only produces a list of {name, mode, values} specs read by the sibling
# Add-Rows element. Columns are not renamed, recoloured, added or removed here (the data defines them).

_OPT_INT = "Integer"
_OPT_FLOAT = "Decimal"
_OPT_FREE = "Text (free)"
_OPT_HINTS = "Text (free, with hints)"
_OPT_CHOICE = "Text (choice)"
_TYPE_OPTIONS = [_OPT_INT, _OPT_FLOAT, _OPT_FREE, _OPT_HINTS, _OPT_CHOICE]
_OPTION_TO_MODE = {_OPT_INT: "int", _OPT_FLOAT: "float", _OPT_FREE: "free", _OPT_HINTS: "hints", _OPT_CHOICE: "choice"}
_MODE_TO_OPTION = {mode: option for option, mode in _OPTION_TO_MODE.items()}
_VALID_MODES = ("int", "float", "free", "hints", "choice")
_BADGES = {"int": "Integer", "float": "Decimal", "free": "Text", "hints": "Hints", "choice": "Choice"}
_LIST_MODES = {  # modes with a list of answers -> (button text, its tooltip when empty, title and hint of the popup)
    "choice": (
        "Allowed values",
        "The legal answers (become the buttons when adding rows)",
        "One answer per line, in the order of the buttons.",
    ),
    "hints": (
        "Hints",
        "Answers to suggest, besides those of earlier respondents",
        "One hint per line. The answers of earlier respondents are suggested as well.",
    ),
}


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


class IISPWACSchemaEditor(ColumnListEditor):
    def __init__(self):
        super().__init__()
        self.specs = {}  # column name -> {name, mode, values (list[str])}
        self._types = {}  # column name -> its ColumnType in the data (the icon)
        self._colors = {}  # column name -> its color tag in the data
        self._inverted = set()  # names of the columns marked as inverted
        self._built_signature = None
        self._result_id = None
        self._data_label = "Auto"

    def configure(self, **kwargs):
        self._result_id = kwargs["result_id"]
        self._data_label = kwargs.get("data_source") or "Auto"
        saved = [self._normalize(spec) for spec in kwargs.get(self.name) or [] if isinstance(spec, dict)]
        saved_by_name = {}
        for spec in saved:
            if spec["name"]:
                saved_by_name.setdefault(spec["name"], spec)

        # Always read the incoming columns: the schema mirrors them one-to-one, matched by the exact name.
        # Without data to mirror (e.g. the source is not available yet), keep whatever was saved.
        columns = self._read_columns()
        shown = self.specs
        if columns:
            self.specs = {c.column_name: saved_by_name.get(c.column_name) or self._seed(c) for c in columns}
        else:
            self.specs = saved_by_name
        self._types = {c.column_name: c.column_type for c in columns}
        self._colors = {c.column_name: c.color for c in columns if isinstance(c.color, str) and c.color}
        self._inverted = {c.column_name for c in columns if c.inverted}
        self.order = list(self.specs)
        self.selection = [name for name in self.selection if name in self.specs]

        signature = (self._result_id, tuple(self.order))
        if signature != self._built_signature:
            self._built_signature = signature
            self._rebuild()
            return
        self._refresh_list()
        # An edit made here has already updated the controls; they only change when it is undone.
        if self.specs != shown:
            self._refresh_inspector()
        else:
            self._fit_list_height()  # the list of respondents above may have changed

    def get_kwargs(self):
        return {self.name: [self._normalize(self.specs[name]) for name in self.order]}

    def _read_columns(self):
        try:
            data = DATA_MANAGER.get_data_from_data_label(data_label=self._data_label, current_result_id=self._result_id)
            return [c for c in data.get_all_columns_as_column_types() if c.column_type != ColumnType.ID]
        except Exception:
            return []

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

    # -------------------------------------------------------------- list
    def _build_top(self):
        infer = QPushButton("Auto-infer from data", self.widget)
        infer.setToolTip("Guess every column again from the incoming data, replacing your changes")
        infer.clicked.connect(self._auto_infer)
        self.layout.addWidget(infer)

    def _auto_infer(self):
        """Guess every column again from the incoming data, replacing what was set by hand."""
        columns = self._read_columns()
        if columns:
            self.specs = {column.column_name: _infer(column) for column in columns}
            self._after_change()

    def _row_look(self, name):
        spec = self.specs[name]
        badge = _BADGES[spec["mode"]]
        if spec["mode"] in _LIST_MODES:
            badge += f" ({len(spec['values'])})"  # a block of questions can be checked for the same set at a glance
        return {
            "type": self._types.get(name, ColumnType.NOMINAL),
            "inverted": name in self._inverted,
            "color": self._colors.get(name),
            "text": name,
            "tooltip": "\n".join([name, _MODE_TO_OPTION[spec["mode"]], *self._listed(spec)]),
            "bold": False,
            "strike": False,
            "badges": [(None, badge)],
        }

    @staticmethod
    def _listed(spec):
        return [", ".join(spec["values"])] if spec["mode"] in _LIST_MODES and spec["values"] else []

    # -------------------------------------------------------------- inspector
    def _fill_inspector(self, sel):
        header = QHBoxLayout()
        header.setSpacing(6)
        if len(sel) > 1:
            title = self._selection_title(sel)
        else:
            title = ElidedLabel(sel[0], self.inspector)
            title.setToolTip(sel[0])
            title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            set_stylesheet(title, css(border="none", font_size=Style.FontSize.regular), tooltip_css())
        header.addWidget(title, 1)
        self._add_copy_paste(header, sel)
        self.inspector_layout.addLayout(header)

        modes = {self.specs[name]["mode"] for name in sel}
        type_combo = NoScrollComboBox(self.inspector)
        type_combo.addItems(_TYPE_OPTIONS)
        self._show_common_value(type_combo, {_MODE_TO_OPTION[mode] for mode in modes})
        type_combo.currentTextChanged.connect(self._apply_type)
        self._add_field_row(self.inspector_layout, "Answer", type_combo)

        if len(modes) == 1 and modes <= set(_LIST_MODES):
            text, tooltip, _hint = _LIST_MODES[next(iter(modes))]
            values = self._common_values(sel)
            count = " (mixed)" if values is None else f" ({len(values)})" if values else ""
            button = flat_button(
                f"{text}{count}...",
                self.inspector,
                active=values != [],
                tooltip=", ".join(values) if values else tooltip,
            )
            button.clicked.connect(lambda _=False: self._open_values(list(self.selection)))
            self.inspector_layout.addWidget(button)

    def _common_values(self, names):
        """The list of answers the columns share; None when their lists differ."""
        first = self.specs[names[0]]["values"]
        return first if all(self.specs[name]["values"] == first for name in names) else None

    # -------------------------------------------------------------- edits (applied to the selection)
    def _after_change(self):
        self._refresh_list()
        self._refresh_inspector()
        self.on_recalculate()

    def _apply_type(self, option):
        if self._suppress or option not in _OPTION_TO_MODE:
            return
        for name in self.selection:
            self.specs[name]["mode"] = _OPTION_TO_MODE[option]
        self._after_change()

    def _copy_settings(self, name):
        self._copied = self._normalize(self.specs[name])
        self._refresh_inspector()  # there is something to paste now

    def _paste_settings(self):
        for name in self.selection:
            self.specs[name] = {**self._normalize(self._copied), "name": name}
        self._after_change()

    def _set_values(self, names, text):
        """Give the columns the answers typed one per line."""
        values = list(dict.fromkeys(line.strip() for line in text.splitlines() if line.strip()))
        for name in names:
            self.specs[name]["values"] = list(values)
        self._after_change()

    def _open_values(self, names):
        title, _tooltip, hint = _LIST_MODES[self.specs[names[0]]["mode"]]
        values = self._common_values(names)
        if values is None:
            hint += " The selected columns have different lists; what you enter replaces them all."
        what = names[0] if len(names) == 1 else f"{len(names)} columns"
        content, outer = popup_content(f"{title}: {what}", hint)
        content.setFixedWidth(360)

        editor = QPlainTextEdit(content)
        editor.setPlainText("\n".join(values or []))
        editor.setMinimumHeight(200)
        outer.addWidget(editor)
        initial = editor.toPlainText()

        def on_close():
            if editor.toPlainText() != initial:  # different lists stay different unless a new one is entered
                self._set_values(names, editor.toPlainText())

        OverlayPopup(
            self.widget,
            content,
            on_close=on_close,
            near=self.inspector,
            dim=False,
            with_buttons=True,
            on_reset=lambda: editor.setPlainText(initial),
        )
