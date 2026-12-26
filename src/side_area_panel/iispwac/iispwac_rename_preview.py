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


from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from src.common.rename_rules import evaluate_names
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig


class IISPWACRenamePreview(ItemInSidePanelWithAutoConfig):
    """Display-only list of the resulting column names, in selection order, at the bottom of the
    panel, reddening any new name that is blank, duplicated, or clashes with a kept column. Reads its
    sibling elements' values in configure (the sibling-config pattern) and stores no config of its
    own (get_kwargs returns nothing). The red rows mirror the main function's no-op check, because
    both use rename_rules.evaluate_names."""

    def post_init(self, name, parent_widget):
        self.name = name
        self.widget = QWidget(parent_widget)
        layout = QVBoxLayout(self.widget)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(3)

        title = QLabel("Result columns", self.widget)
        set_stylesheet(title, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText))
        layout.addWidget(title)

        self._rows = QWidget(self.widget)
        self._rows_layout = QVBoxLayout(self._rows)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        self._rows_layout.setSpacing(1)
        layout.addWidget(self._rows)

    def get_kwargs(self):
        return {}

    def configure(self, **kwargs):
        column_selector = kwargs["column_selector"]
        selected = column_selector[0] if column_selector else []
        spec = kwargs["rename_spec"]
        data_source = kwargs["data_source"] or "Auto"
        result_id = kwargs["result_id"]

        kept = []
        # Upstream data can be momentarily unresolvable while the chain is mid-edit or broken; then
        # the kept-column clash cannot be computed, so fall back to the blank/duplicate checks only.
        try:
            data = DATA_MANAGER.get_data_from_data_label(data_label=data_source, current_result_id=result_id)
            selected_set = set(selected)
            kept = [c for c in data.column_names() if c not in selected_set]
        except Exception:
            kept = []

        new_names, bad = evaluate_names(selected, kept, spec)
        self._render(selected, new_names, bad)

    def _render(self, old_names, new_names, bad):
        while self._rows_layout.count():
            item = self._rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()  # deleteLater is async; until then it would paint over the new controls
                widget.deleteLater()

        if not old_names:
            placeholder = QLabel("(no columns selected)", self._rows)
            set_stylesheet(placeholder, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText))
            self._rows_layout.addWidget(placeholder)
            return

        for new_name, is_bad in zip(new_names, bad):
            shown = new_name if new_name.strip() else "(empty)"
            row = QLabel(shown, self._rows)
            row.setWordWrap(True)
            color = Style.Color.Danger if is_bad else Style.Color.Text
            set_stylesheet(row, css(font_size=Style.FontSize.smaller, color=color))
            self._rows_layout.addWidget(row)

    def set_alert(self):
        pass

    def clear_alert(self):
        pass
