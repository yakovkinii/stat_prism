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


from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QSizePolicy, QVBoxLayout, QWidget

from src.common.constant import MU, RHO, SIGMA, ColumnType, column_text_color
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.elements.utility.primitive_elements import NoScrollComboBox
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig

# One card per (non-ID) column -- the single place columns are listed. Tick "Bootstrap this column"
# to synthesise values for it; the detail controls (value pool, distribution, and an optional
# correlation with another bootstrapped column) appear only for ticked columns. There is no separate
# column picker, so a column name is never shown twice. The editor emits a per-column spec list that
# dp_bootstrap_main consumes; it never edits the data.

# (spec key, label) pairs for the two combos. The stored spec value is the key.
VALUE_SOURCES = [("existing", "From existing rows"), ("custom", "Custom list (comma-sep)")]
DISTRIBUTIONS = [("empirical", "Empirical (match existing)"), ("uniform", "Uniform")]
# Normal is only offered for ordinal / numeric columns.
DISTRIBUTION_NORMAL = ("normal", f"Normal ({MU}, {SIGMA})")

_SOURCE_LABEL = {key: label for key, label in VALUE_SOURCES}
_SOURCE_KEY = {label: key for key, label in VALUE_SOURCES}
_DIST_LABEL = {key: label for key, label in [*DISTRIBUTIONS, DISTRIBUTION_NORMAL]}
_DIST_KEY = {label: key for key, label in [*DISTRIBUTIONS, DISTRIBUTION_NORMAL]}

# Dropdown entry that means "no correlation target".
_NO_TARGET = "(independent)"


def _default_spec(column_name):
    return {
        "column": column_name,
        "include": False,  # synthesise values for this column?
        "value_source": "existing",
        "custom_values": "",
        "distribution": "empirical",
        "mu": "",
        "sigma": "",
        "target": None,  # another included column to correlate with
        "coefficient": "",  # desired rank correlation, -1..1 (blank/0 = independent)
    }


class IISPWACBootstrapColumnEditor(ItemInSidePanelWithAutoConfig):
    def __init__(self):
        super().__init__()
        self.handler_changed = None
        self.specs = {}  # column_name -> spec dict
        self.order = []  # all (non-ID) column names, in data order
        self.col_types = {}  # column_name -> ColumnType.value
        self.colors = {}  # column_name -> colour tag
        self.cards = []
        self._built_signature = None
        self._suppress = False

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
        saved_by_col = {s["column"]: s for s in saved if isinstance(s, dict) and "column" in s}

        try:
            data = DATA_MANAGER.get_data_from_data_label(data_label=data_label, current_result_id=result_id)
            columns = [c for c in data.get_all_columns_as_column_types() if c.column_type != ColumnType.ID]
        except Exception:
            columns = []

        self.order = [c.column_name for c in columns]
        self.col_types = {c.column_name: c.column_type.value for c in columns}
        self.colors = {c.column_name: (c.color if isinstance(c.color, str) and c.color else None) for c in columns}

        specs = {}
        for name in self.order:
            spec = _default_spec(name)
            saved_spec = saved_by_col.get(name)
            if isinstance(saved_spec, dict):
                for key in spec:
                    if key in saved_spec:
                        spec[key] = saved_spec[key]
                spec["column"] = name
            # A normal distribution is invalid for nominal columns; fall back to empirical.
            if spec["distribution"] == "normal" and self.col_types.get(name) == ColumnType.NOMINAL.value:
                spec["distribution"] = "empirical"
            specs[name] = spec
        self.specs = specs

        # Resolve correlation targets against the columns actually included.
        self._reconcile_targets()

        # Rebuild the cards only for another study or column set; everything else updates in place so the
        # widget being edited is never destroyed mid-signal.
        signature = (result_id, tuple(self.order))
        if signature != self._built_signature:
            self._built_signature = signature
            self._rebuild()
        else:
            self._refresh_targets()
            self._refresh_enabled()

    def get_kwargs(self):
        return {self.name: [self.specs[name] for name in self.order if name in self.specs]}

    # ------------------------------------------------------------------ helpers
    def _included(self):
        return [name for name in self.order if self.specs.get(name, {}).get("include")]

    def _reconcile_targets(self):
        included = set(self._included())
        for name in self.order:
            spec = self.specs[name]
            if not spec["include"] or spec["target"] not in included or spec["target"] == name:
                spec["target"] = None

    def _clear_layout(self):
        while self.layout.count():
            item = self.layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()  # deleteLater is async; until then it would paint over the new controls
                widget.deleteLater()

    # ------------------------------------------------------------------ cards
    def _rebuild(self):
        self._clear_layout()
        self.cards = []

        if not self.order:
            hint = QLabel("Connect a data source above to choose which columns to bootstrap.", self.widget)
            set_stylesheet(hint, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText))
            self.layout.addWidget(hint)
            return

        for name in self.order:
            self.layout.addWidget(self._card(name))
        self._refresh_targets()
        self._refresh_enabled()

    def _card(self, name):
        spec = self.specs[name]
        allow_normal = self.col_types.get(name) in (ColumnType.ORDINAL.value, ColumnType.NUMERIC.value)

        card = QFrame(self.widget)
        set_stylesheet(card, css(border=Style.General.border_elevated))
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(6, 6, 6, 6)
        card_layout.setSpacing(4)

        # Header: include checkbox + the column name on its colour tag (so groups are easy to tell apart).
        header = QHBoxLayout()
        include = QCheckBox(card)
        include.setChecked(bool(spec["include"]))
        include.setToolTip("Synthesise bootstrap values for this column")
        include.toggled.connect(lambda checked, n=name: self._on_include(n, checked))
        header.addWidget(include)

        title = QLabel(name, card)
        title.setToolTip(f"{name} ({self.col_types.get(name, '')})")
        title.setWordWrap(False)
        title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        color = self.colors.get(name)
        if color:
            set_stylesheet(
                title,
                css(
                    background=color,
                    color=column_text_color(color),
                    border="none",
                    border_radius="3px",
                    padding="1px 5px",
                ),
            )
        else:
            set_stylesheet(title, css(border="none"))
        header.addWidget(title, 1)
        card_layout.addLayout(header)

        # Detail (only meaningful when the column is included): value source, distribution, correlation.
        detail = QWidget(card)
        detail_layout = QVBoxLayout(detail)
        detail_layout.setContentsMargins(0, 0, 0, 0)
        detail_layout.setSpacing(3)

        source_row = QHBoxLayout()
        source_row.addWidget(QLabel("Values:", detail))
        source_combo = NoScrollComboBox(detail)
        source_combo.addItems([label for _, label in VALUE_SOURCES])
        source_combo.setCurrentText(_SOURCE_LABEL.get(spec["value_source"], VALUE_SOURCES[0][1]))
        source_combo.currentTextChanged.connect(lambda text, n=name: self._on_source(n, text))
        source_row.addWidget(source_combo, 1)
        detail_layout.addLayout(source_row)

        custom_edit = QLineEdit(detail)
        custom_edit.setPlaceholderText("Comma-separated values, e.g. 1, 2, 3")
        custom_edit.setText(spec["custom_values"])
        custom_edit.editingFinished.connect(lambda n=name, e=custom_edit: self._on_custom(n, e))
        detail_layout.addWidget(custom_edit)

        dist_row = QHBoxLayout()
        dist_row.addWidget(QLabel("Draw:", detail))
        dist_combo = NoScrollComboBox(detail)
        dist_labels = [label for _, label in DISTRIBUTIONS]
        if allow_normal:
            dist_labels.append(DISTRIBUTION_NORMAL[1])
        dist_combo.addItems(dist_labels)
        dist_combo.setCurrentText(_DIST_LABEL.get(spec["distribution"], DISTRIBUTIONS[0][1]))
        dist_combo.currentTextChanged.connect(lambda text, n=name: self._on_dist(n, text))
        dist_row.addWidget(dist_combo, 1)
        detail_layout.addLayout(dist_row)

        normal_row = QWidget(detail)
        normal_layout = QHBoxLayout(normal_row)
        normal_layout.setContentsMargins(0, 0, 0, 0)
        normal_layout.addWidget(QLabel(f"{MU}:", normal_row))
        mu_edit = QLineEdit(normal_row)
        mu_edit.setPlaceholderText("auto")
        mu_edit.setText(spec["mu"])
        mu_edit.editingFinished.connect(lambda n=name, e=mu_edit: self._on_mu(n, e))
        normal_layout.addWidget(mu_edit, 1)
        normal_layout.addWidget(QLabel(f"{SIGMA}:", normal_row))
        sigma_edit = QLineEdit(normal_row)
        sigma_edit.setPlaceholderText("auto")
        sigma_edit.setText(spec["sigma"])
        sigma_edit.editingFinished.connect(lambda n=name, e=sigma_edit: self._on_sigma(n, e))
        normal_layout.addWidget(sigma_edit, 1)
        detail_layout.addWidget(normal_row)

        corr_row = QWidget(detail)
        corr_layout = QHBoxLayout(corr_row)
        corr_layout.setContentsMargins(0, 0, 0, 0)
        corr_layout.addWidget(QLabel("Correlate with:", corr_row))
        target_combo = NoScrollComboBox(corr_row)
        target_combo.currentTextChanged.connect(lambda text, n=name: self._on_target(n, text))
        corr_layout.addWidget(target_combo, 1)
        corr_layout.addWidget(QLabel(f"{RHO}:", corr_row))
        coef_edit = QLineEdit(corr_row)
        coef_edit.setPlaceholderText("0")
        coef_edit.setText(spec["coefficient"])
        coef_edit.editingFinished.connect(lambda n=name, e=coef_edit: self._on_coefficient(n, e))
        corr_layout.addWidget(coef_edit, 1)
        detail_layout.addWidget(corr_row)

        card_layout.addWidget(detail)

        self.cards.append(
            {
                "name": name,
                "card": card,
                "detail": detail,
                "source_combo": source_combo,
                "custom_edit": custom_edit,
                "dist_combo": dist_combo,
                "normal_row": normal_row,
                "target_combo": target_combo,
                "coef_edit": coef_edit,
            }
        )
        return card

    # ------------------------------------------------------------------ refresh (no rebuild)
    def _refresh_targets(self):
        """Repopulate each correlation dropdown with the other currently-included columns."""
        included = self._included()
        for card in self.cards:
            name = card["name"]
            combo = card["target_combo"]
            options = [_NO_TARGET] + [c for c in included if c != name]
            spec = self.specs[name]
            current = spec["target"] if spec["target"] in options else _NO_TARGET
            self._suppress = True
            combo.clear()
            combo.addItems(options)
            combo.setCurrentText(current)
            self._suppress = False
            spec["target"] = None if current == _NO_TARGET else current

    def _refresh_enabled(self):
        for card in self.cards:
            spec = self.specs.get(card["name"])
            if spec is None:
                continue
            card["detail"].setVisible(bool(spec["include"]))
            card["custom_edit"].setEnabled(spec["value_source"] == "custom")
            card["normal_row"].setVisible(spec["distribution"] == "normal")
            card["coef_edit"].setEnabled(spec.get("target") is not None)

    # ------------------------------------------------------------------ events
    def _changed(self):
        if self._suppress:
            return
        if self.handler_changed:
            self.handler_changed()
        self.on_recalculate()

    def _on_include(self, name, checked):
        if self._suppress:
            return
        self.specs[name]["include"] = bool(checked)
        self._reconcile_targets()
        self._refresh_targets()
        self._refresh_enabled()
        self._changed()

    def _on_source(self, name, text):
        self.specs[name]["value_source"] = _SOURCE_KEY.get(text, "existing")
        self._refresh_enabled()
        self._changed()

    def _on_custom(self, name, edit):
        self.specs[name]["custom_values"] = edit.text().strip()
        self._changed()

    def _on_dist(self, name, text):
        self.specs[name]["distribution"] = _DIST_KEY.get(text, "empirical")
        self._refresh_enabled()
        self._changed()

    def _on_mu(self, name, edit):
        self.specs[name]["mu"] = edit.text().strip()
        self._changed()

    def _on_sigma(self, name, edit):
        self.specs[name]["sigma"] = edit.text().strip()
        self._changed()

    def _on_target(self, name, text):
        if self._suppress:
            return
        self.specs[name]["target"] = None if text == _NO_TARGET else text
        self._refresh_enabled()
        self._changed()

    def _on_coefficient(self, name, edit):
        self.specs[name]["coefficient"] = edit.text().strip()
        self._changed()

    # ------------------------------------------------------------------ misc
    def set_handler_changed(self, handler):
        self.handler_changed = handler

    def set_alert(self):
        pass

    def clear_alert(self):
        for card in getattr(self, "cards", []):
            set_stylesheet(card["card"], css(border=Style.General.border_elevated))
