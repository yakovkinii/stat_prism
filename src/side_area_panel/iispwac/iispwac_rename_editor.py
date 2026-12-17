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


from PySide6.QtWidgets import QCheckBox, QFrame, QLabel, QLineEdit, QVBoxLayout, QWidget

from src.common.rename_rules import normalize_spec
from src.pyside_ext.markup import css
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig

_PREFIX_HINT = r"regex at the start, e.g.  Q_   or   [A-Za-z]+_   (.*  removes everything)"
_SUFFIX_HINT = r"regex at the end, e.g.  \s*\(\d+\)   strips  ' (104)'   (_\d+  strips  '_7')"
_ADD_PREFIX_HINT = "prepended, e.g.  Q   or   Q#   (# = number, ## = 01, 02, ...)"
_ADD_SUFFIX_HINT = "appended, e.g.  _r   or   -#"


class IISPWACRenameEditor(ItemInSidePanelWithAutoConfig):
    """Bulk-rename rule shared by every selected column: strip a regex prefix and/or suffix, then
    add a prefix and a suffix. In the added prefix/suffix a run of '#' becomes the column's number
    (## zero-pads: 01, 02, ...). Pure name logic lives in src.common.rename_rules; this is only the
    controls (no data access, no preview). The module's main function validates the resulting names
    and no-ops on a clash."""

    def __init__(self):
        super().__init__()
        self.handler_changed = None
        self.spec = normalize_spec(None)
        self._suppress = False

    def post_init(self, name, parent_widget):
        self.name = name
        self.widget = QWidget(parent_widget)
        self.layout = QVBoxLayout(self.widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(6)

        card = QFrame(self.widget)
        set_stylesheet(card, css(border=Style.General.border_elevated))
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(6, 6, 6, 6)
        card_layout.setSpacing(6)

        # --- Remove prefix (regex, anchored at the start) ---
        self.remove_prefix_check = QCheckBox("Remove prefix (regex)", card)
        self.remove_prefix_check.toggled.connect(self._on_change)
        card_layout.addWidget(self.remove_prefix_check)
        self.remove_prefix_edit = QLineEdit(card)
        self.remove_prefix_edit.setPlaceholderText(_PREFIX_HINT)
        self.remove_prefix_edit.setToolTip(_PREFIX_HINT)
        # textEdited (per keystroke, user edits only) so the Result columns preview updates as you
        # type; it does not fire on programmatic setText, so it never re-enters during configure.
        self.remove_prefix_edit.textEdited.connect(self._on_change)
        card_layout.addWidget(self.remove_prefix_edit)

        # --- Remove suffix (regex, anchored at the end) ---
        self.remove_suffix_check = QCheckBox("Remove suffix (regex)", card)
        self.remove_suffix_check.toggled.connect(self._on_change)
        card_layout.addWidget(self.remove_suffix_check)
        self.remove_suffix_edit = QLineEdit(card)
        self.remove_suffix_edit.setPlaceholderText(_SUFFIX_HINT)
        self.remove_suffix_edit.setToolTip(_SUFFIX_HINT)
        self.remove_suffix_edit.textEdited.connect(self._on_change)
        card_layout.addWidget(self.remove_suffix_edit)

        card_layout.addWidget(self._separator(card))

        # --- Add prefix / suffix (literal text; a run of '#' becomes the per-column number) ---
        card_layout.addWidget(QLabel("Add prefix:", card))
        self.add_prefix_edit = QLineEdit(card)
        self.add_prefix_edit.setPlaceholderText(_ADD_PREFIX_HINT)
        self.add_prefix_edit.setToolTip(_ADD_PREFIX_HINT)
        self.add_prefix_edit.textEdited.connect(self._on_change)
        card_layout.addWidget(self.add_prefix_edit)

        card_layout.addWidget(QLabel("Add suffix:", card))
        self.add_suffix_edit = QLineEdit(card)
        self.add_suffix_edit.setPlaceholderText(_ADD_SUFFIX_HINT)
        self.add_suffix_edit.setToolTip(_ADD_SUFFIX_HINT)
        self.add_suffix_edit.textEdited.connect(self._on_change)
        card_layout.addWidget(self.add_suffix_edit)

        hint = QLabel(
            "Order: strip prefix, strip suffix, then add prefix and suffix. In added text, # is the "
            "column number and ## zero-pads it (01, 02, ...), counting across the selected columns.",
            card,
        )
        hint.setWordWrap(True)
        set_stylesheet(hint, css(font_size=Style.FontSize.smaller, color=Style.Color.SecondaryText))
        card_layout.addWidget(hint)

        self.layout.addWidget(card)
        self._load_into_widgets()
        # Initial border only. clear_alert is NOT called from _load_into_widgets, so a reconfigure
        # right after main (recalculate_on_done) cannot wipe an alert main just set for a bad regex;
        # the framework clears alerts via clear_alerts() before each run instead.
        self.clear_alert()

    @staticmethod
    def _separator(parent):
        line = QFrame(parent)
        line.setFrameShape(QFrame.Shape.HLine)
        set_stylesheet(line, css(color=Style.Color.BorderElevated))
        return line

    def configure(self, **kwargs):
        self.spec = normalize_spec(kwargs.get(self.name))
        self._load_into_widgets()

    def get_kwargs(self):
        return {self.name: self.spec}

    @staticmethod
    def _set_text(edit, value):
        # Skip setText when unchanged: a live reconfigure (preview update while typing) would
        # otherwise reset the cursor to the end of the field mid-edit.
        if edit.text() != value:
            edit.setText(value)

    def _load_into_widgets(self):
        self._suppress = True
        spec = self.spec
        self.remove_prefix_check.setChecked(spec["remove_prefix"]["on"])
        self._set_text(self.remove_prefix_edit, spec["remove_prefix"]["pattern"])
        self.remove_suffix_check.setChecked(spec["remove_suffix"]["on"])
        self._set_text(self.remove_suffix_edit, spec["remove_suffix"]["pattern"])
        self._set_text(self.add_prefix_edit, spec["add_prefix"])
        self._set_text(self.add_suffix_edit, spec["add_suffix"])
        self._refresh_visibility()
        self._suppress = False

    def _refresh_visibility(self):
        self.remove_prefix_edit.setEnabled(self.remove_prefix_check.isChecked())
        self.remove_suffix_edit.setEnabled(self.remove_suffix_check.isChecked())

    def _collect(self):
        self.spec = normalize_spec(
            {
                "remove_prefix": {
                    "on": self.remove_prefix_check.isChecked(),
                    "pattern": self.remove_prefix_edit.text(),
                },
                "remove_suffix": {
                    "on": self.remove_suffix_check.isChecked(),
                    "pattern": self.remove_suffix_edit.text(),
                },
                "add_prefix": self.add_prefix_edit.text(),
                "add_suffix": self.add_suffix_edit.text(),
            }
        )

    def _on_change(self, *_args):
        if self._suppress:
            return
        self._collect()
        self._refresh_visibility()
        if self.handler_changed is not None:
            self.handler_changed()
        self.on_recalculate()

    def set_handler_changed(self, handler):
        self.handler_changed = handler

    def set_alert(self, target=None):
        """Outline the offending regex field red. target is "remove_prefix", "remove_suffix", or
        None (both)."""
        if target in (None, "remove_prefix"):
            set_stylesheet(self.remove_prefix_edit, css(border="1px solid red"))
        if target in (None, "remove_suffix"):
            set_stylesheet(self.remove_suffix_edit, css(border="1px solid red"))

    def clear_alert(self):
        set_stylesheet(self.remove_prefix_edit, css(border=Style.General.border_elevated))
        set_stylesheet(self.remove_suffix_edit, css(border=Style.General.border_elevated))
