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


from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QLineEdit, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from src.common.constant import RHO, ColumnType
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.elements.utility.primitive_elements import NoScrollComboBox
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig

# One reactive element that owns the whole archetype specification for the Monte Carlo study:
#   * which column labels the rows (the archetype-name column),
#   * which archetype is the neutral baseline,
#   * the correlation matrix among the remaining archetypes (the factors).
# The non-neutral archetype names are the factors; the matrix is their pairwise target correlation
# (among the high/not-high indicators). The element reads the upstream data to list the archetype
# names and rebuilds the grid when that set changes; it never edits the data. It emits a single
# JSON-safe spec dict that dp_montecarlo_main consumes.


MAX_ARCHETYPES = 21  # including the neutral one; ordinary data has far more values in a text column
_CELL_WIDTH = 40


def _default_spec():
    return {"name_column": None, "neutral": None, "correlations": []}


def _pair_key(a, b):
    return (a, b) if a <= b else (b, a)


class IISPWACArchetypeMatrix(ItemInSidePanelWithAutoConfig):
    def __init__(self):
        super().__init__()
        self.name_column = None
        self.neutral = None
        self.corr = {}  # (a, b) sorted tuple -> rho string
        self._data = None
        self.candidate_columns = []  # non-ID column names eligible as the label column
        self.archetype_names = []  # distinct values of the chosen label column, in first-seen order
        self.factors = []  # archetype_names without the neutral
        self._built_signature = None
        self._suppress = False
        self.name_combo = None
        self.neutral_combo = None
        self.grid_host = None
        self.cells = {}  # (a, b) -> QLineEdit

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
        saved = kwargs.get(self.name) or _default_spec()
        if not isinstance(saved, dict):
            saved = _default_spec()

        try:
            data = DATA_MANAGER.get_data_from_data_label(data_label=data_label, current_result_id=result_id)
            columns = [c for c in data.get_all_columns_as_column_types() if c.column_type != ColumnType.ID]
        except Exception:
            data, columns = None, []

        self.candidate_columns = [c.column_name for c in columns]
        non_numeric = [c.column_name for c in columns if not _is_numeric(c)]

        # Resolve the label column: a saved choice that still exists, else the first non-numeric
        # column (archetype labels are text), else the first column.
        saved_name_col = saved.get("name_column")
        if saved_name_col in self.candidate_columns:
            self.name_column = saved_name_col
        elif non_numeric:
            self.name_column = non_numeric[0]
        elif self.candidate_columns:
            self.name_column = self.candidate_columns[0]
        else:
            self.name_column = None

        self._data = data
        self.archetype_names = _distinct_values(data, self.name_column)

        saved_neutral = saved.get("neutral")
        if saved_neutral in self.archetype_names:
            self.neutral = saved_neutral
        elif self.archetype_names:
            self.neutral = self.archetype_names[0]
        else:
            self.neutral = None

        self.factors = [n for n in self.archetype_names if n != self.neutral]

        # Keep only saved correlations whose both ends are current factors.
        factor_set = set(self.factors)
        self.corr = {}
        for entry in saved.get("correlations") or []:
            if not isinstance(entry, dict):
                continue
            a, b = entry.get("a"), entry.get("b")
            if a in factor_set and b in factor_set and a != b:
                self.corr[_pair_key(a, b)] = _fmt_rho(entry.get("rho"))

        signature = (self.name_column, self.neutral, tuple(self.candidate_columns), tuple(self.factors))
        if signature != self._built_signature:
            self._built_signature = signature
            self._rebuild()
        else:
            self._refresh_cells()

    def get_kwargs(self):
        correlations = []
        for (a, b), text in self.corr.items():
            rho = _parse_rho(text)
            if rho != 0.0:
                correlations.append({"a": a, "b": b, "rho": rho})
        return {self.name: {"name_column": self.name_column, "neutral": self.neutral, "correlations": correlations}}

    # ------------------------------------------------------------------ build
    def _clear_layout(self):
        while self.layout.count():
            item = self.layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()  # deleteLater is async; until then it would paint over the new controls
                widget.deleteLater()

    def _rebuild(self):
        self._suppress = True
        self._clear_layout()
        self.cells = {}

        if not self.candidate_columns:
            hint = QLabel("Connect an archetype table above (one row per archetype).", self.widget)
            set_stylesheet(hint, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText))
            self.layout.addWidget(hint)
            self._suppress = False
            return

        self.layout.addWidget(self._pickers())

        caption = QLabel("Correlations between archetypes:", self.widget)
        set_stylesheet(caption, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText))
        self.layout.addWidget(caption)

        self.grid_host = QWidget()
        self._build_grid(self.grid_host)
        scroll = QScrollArea(self.widget)  # many archetypes do not fit side by side
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.grid_host)
        scroll.setFixedHeight(self.grid_host.sizeHint().height() + scroll.horizontalScrollBar().sizeHint().height())
        self.layout.addWidget(scroll)
        self.layout.addStretch(1)  # the free space goes below, not between the rows
        self._suppress = False

    def _pickers(self):
        host = QWidget(self.widget)  # a widget, so that _clear_layout removes the rows
        host.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        self.name_combo, self.neutral_combo = NoScrollComboBox(host), NoScrollComboBox(host)
        self.name_combo.addItems(self.candidate_columns)
        self.name_combo.setCurrentText(self.name_column or "")
        self.name_combo.currentTextChanged.connect(self._on_name_column)
        self.neutral_combo.addItems(self.archetype_names[:MAX_ARCHETYPES])
        self.neutral_combo.setCurrentText(self.neutral or "")
        self.neutral_combo.currentTextChanged.connect(self._on_neutral)
        for row, (label, combo) in enumerate((("Names:", self.name_combo), ("Neutral:", self.neutral_combo))):
            combo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)  # long names do not widen it
            grid.addWidget(QLabel(label, host), row, 0)
            grid.addWidget(combo, row, 1)
        return host

    def _build_grid(self, host):
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(3)
        grid.setVerticalSpacing(3)

        factors = self.factors
        if len(factors) < 2:
            hint = QLabel("Add at least two non-neutral archetypes to set correlations.", host)
            set_stylesheet(hint, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText))
            grid.addWidget(hint, 0, 0)
            return

        if len(self.archetype_names) > MAX_ARCHETYPES:
            hint = QLabel(f"The names column has {len(self.archetype_names)} different values, too many.", host)
            set_stylesheet(hint, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText))
            grid.addWidget(hint, 0, 0)
            return

        # The rows are numbered and the columns refer to the numbers, so long names stay readable. The
        # first factor has no row of its own in a lower triangle: only its name is shown.
        grid.setColumnStretch(0, 1)
        grid.setColumnMinimumWidth(0, 90)
        grid.addWidget(self._row_name(host, 0, factors[0]), 0, 0)
        for j, name in enumerate(factors[:-1]):
            header = QLabel(str(j + 1), host)
            header.setAlignment(Qt.AlignmentFlag.AlignCenter)
            header.setToolTip(name)
            set_stylesheet(header, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText))
            grid.addWidget(header, 0, j + 1)
        # One row per factor from the second onward; lower-triangle cells only.
        for i, row_name in enumerate(factors[1:], start=1):
            grid.addWidget(self._row_name(host, i, row_name), i, 0)
            for j in range(i):
                col_name = factors[j]
                edit = QLineEdit(host)
                edit.setPlaceholderText("0")
                edit.setFixedWidth(_CELL_WIDTH)
                edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
                edit.setText(self.corr.get(_pair_key(row_name, col_name), ""))
                edit.setToolTip(f"{RHO}: {row_name} \u2194 {col_name}")
                edit.editingFinished.connect(lambda r=row_name, c=col_name, e=edit: self._on_cell(r, c, e))
                self.cells[_pair_key(row_name, col_name)] = edit
                grid.addWidget(edit, i, j + 1)

    def _row_name(self, host, index, name):
        label = QLabel(f"{index + 1}. {name}", host)
        label.setToolTip(name)
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        set_stylesheet(label, css(font_size=Style.FontSize.smaller, border="none"))
        return label

    # ------------------------------------------------------------------ refresh (no rebuild)
    def _refresh_cells(self):
        self._suppress = True
        for key, edit in self.cells.items():
            edit.setText(self.corr.get(key, ""))
        self._suppress = False

    # ------------------------------------------------------------------ events
    def _changed(self):
        if not self._suppress:
            self.on_recalculate()

    def _on_name_column(self, text):
        if self._suppress:
            return
        self.name_column = text or None
        # The neutral archetype is one of the names, so another column means another neutral.
        self.neutral = next(iter(_distinct_values(self._data, self.name_column)), None)
        self.on_recalculate()

    def _on_neutral(self, text):
        if self._suppress:
            return
        self.neutral = text or None
        self.on_recalculate()

    def _on_cell(self, row_name, col_name, edit):
        if self._suppress:
            return
        self.corr[_pair_key(row_name, col_name)] = edit.text().strip()
        self._changed()

    # ------------------------------------------------------------------ alerts
    def set_alert(self):
        pass

    def clear_alert(self):
        pass


def _is_numeric(column):
    return bool(column.is_numeric) or column.column_type == ColumnType.NUMERIC


def _distinct_values(data, column_name):
    if data is None or column_name is None or column_name not in data.column_names():
        return []
    seen = []
    for value in data[column_name].data_series.tolist():
        text = "" if value is None else str(value)
        if text == "" or text == "nan":
            continue
        if text not in seen:
            seen.append(text)
    return seen


def _fmt_rho(value):
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return ""


def _parse_rho(text):
    try:
        rho = float(str(text).replace(",", "."))
    except (TypeError, ValueError):
        return 0.0
    return max(-0.999, min(0.999, rho))
