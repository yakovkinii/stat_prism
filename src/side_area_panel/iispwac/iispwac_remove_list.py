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


from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from src.common.constant import DOT
from src.common.decorators import log_method_noarg
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.controls import ElidedCheckBox, style_frame
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig


class IISPWACRemoveList(ItemInSidePanelWithAutoConfig):
    """The flagged respondents as checkboxes: ticked = removed. The config's `remove_by_default` says
    whether they start ticked (studies without that setting) or not; stored are the exceptions."""

    def __init__(self, detector, label_text="Remove:"):
        super().__init__()
        # detector(data, params_dict) -> the candidate IDs in order: a list, or a dict {ID: reason}.
        self.detector = detector
        self.label_text = label_text
        self.remove_by_default = True
        self.pairs = []  # list of (id_value, ElidedCheckBox)

    def post_init(self, name, parent_widget):
        self.name = name

        self.widget = QWidget(parent_widget)
        self.layout = QVBoxLayout(self.widget)
        self.layout.setContentsMargins(5, 5, 5, 5)
        self.layout.setSpacing(5)
        style_frame(self.widget)

        header = QWidget(self.widget)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(5)
        self.label = QLabel(self.label_text, header)
        header_layout.addWidget(self.label)
        header_layout.addStretch()
        self.all_button = QPushButton("All", header)
        self.none_button = QPushButton("None", header)
        for button in (self.all_button, self.none_button):
            button.setFixedHeight(24)
            header_layout.addWidget(button)
        self.all_button.clicked.connect(lambda: self._set_all(True))
        self.none_button.clicked.connect(lambda: self._set_all(False))
        self.layout.addWidget(header)

        self.container = QWidget(self.widget)
        self.container_layout = QVBoxLayout(self.container)
        self.container_layout.setContentsMargins(0, 0, 0, 0)
        self.container_layout.setSpacing(3)
        self.layout.addWidget(self.container)

        self.clear_alert()

    def configure(self, **kwargs):
        self.remove_by_default = kwargs.get("remove_by_default", True)
        exceptions = set(kwargs.get(self.name) or [])

        self._clear_container()
        self.pairs = []

        candidates = []
        data_label = kwargs.get("data_source") or "Auto"
        result_id = kwargs.get("result_id")
        try:
            data = DATA_MANAGER.get_data_from_data_label(data_label=data_label, current_result_id=result_id)
            candidates = self.detector(data, kwargs) or []
        except Exception:
            candidates = []

        self._toggle_buttons_enabled(bool(candidates))
        reasons = candidates if isinstance(candidates, dict) else {}

        for id_value in candidates:
            text = f"{id_value}  {DOT}  {reasons[id_value]}" if id_value in reasons else str(id_value)
            checkbox = ElidedCheckBox(text, self.container)
            checkbox.setToolTip(text)
            checkbox.setChecked((id_value in exceptions) != self.remove_by_default)
            checkbox.stateChanged.connect(self.on_changed)
            self.container_layout.addWidget(checkbox)
            self.pairs.append((id_value, checkbox))

        removed = sum(checkbox.isChecked() for _, checkbox in self.pairs)
        self.label.setText(f"{self.label_text} {removed} of {len(self.pairs)} flagged")

    def _clear_container(self):
        while self.container_layout.count():
            item = self.container_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()  # deleteLater is async; until then it would paint over the new controls
                widget.deleteLater()

    def _toggle_buttons_enabled(self, enabled):
        self.all_button.setEnabled(enabled)
        self.none_button.setEnabled(enabled)

    def _set_all(self, checked):
        if not self.pairs:
            return
        for _, checkbox in self.pairs:
            checkbox.blockSignals(True)
            checkbox.setChecked(checked)
            checkbox.blockSignals(False)
        self.on_changed()

    def get_kwargs(self):
        # Only the exceptions, so newly detected respondents follow the default.
        return {
            self.name: [id_value for id_value, checkbox in self.pairs if checkbox.isChecked() != self.remove_by_default]
        }

    @log_method_noarg
    def set_alert(self):
        style_frame(self.widget, alert=True)

    @log_method_noarg
    def clear_alert(self):
        style_frame(self.widget)

    def on_changed(self, *args):
        self.on_recalculate()
