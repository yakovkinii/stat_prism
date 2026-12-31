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


"""The popup editors of the column-editing studies: recode values, order categories, rename in bulk."""

import numbers
import re

import qtawesome as qta
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.common.constant import RARROW
from src.common.rename_rules import evaluate_names, pattern_error
from src.data.data import is_empty_value
from src.pyside_ext.controls import CONTROL_HEIGHT, ElidedLabel, flat_button, style_field
from src.pyside_ext.elements.order import CustomListWidget
from src.pyside_ext.markup import css
from src.pyside_ext.overlay_popup import OverlayPopup
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet

MISSING_TEXT = "(missing)"
_MIXED_TEXT = "(differs between columns)"
_MAX_VISIBLE_ROWS = 16


def cast_like(text, example):
    """Cast a user-typed string to the type of `example` (the source value being recoded), so a
    numeric column keeps numeric recode targets. A value that will not cast (e.g. collapsing codes
    into a text label on a numeric column) stays a string. bool is checked first (it is Integral)."""
    if isinstance(example, bool):
        low = text.strip().lower()
        if low in ("true", "1"):
            return True
        if low in ("false", "0"):
            return False
        return text
    if isinstance(example, numbers.Integral):
        try:
            number = float(text)
        except (TypeError, ValueError):
            return text
        return int(number) if number.is_integer() else number
    if isinstance(example, numbers.Real):
        try:
            return float(text)
        except (TypeError, ValueError):
            return text
    return text


def is_number_text(value) -> bool:
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


def _text(value) -> str:
    return "" if is_empty_value(value) else str(value)


def popup_content(caption, hint):
    """A popup body with a title and a muted hint; returns (widget, layout)."""
    content = QWidget()
    layout = QVBoxLayout(content)
    layout.setContentsMargins(16, 14, 16, 8)
    layout.setSpacing(8)
    title = QLabel(caption, content)
    title.setTextFormat(Qt.TextFormat.PlainText)
    title.setWordWrap(True)
    title.setToolTip(caption)
    set_stylesheet(title, css(font_size=Style.FontSize.regular, color=Style.Color.Text))
    layout.addWidget(title)
    hint_label = QLabel(hint, content)
    hint_label.setWordWrap(True)
    set_stylesheet(hint_label, css(font_size=Style.FontSize.smallest, color=Style.Color.SecondaryText))
    layout.addWidget(hint_label)
    return content, layout


class _TargetField(QLineEdit):
    """One recode target. Enter moves on to the next field, so a scale can be typed 0 Enter 1 Enter."""

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.selectAll()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.home(False)  # a long value shows its start, not its end


class _RecodeRow(QWidget):
    """source -> target, one row of the recode popup. Dragged by its grip or source text."""

    def __init__(self, key, source, targets, draggable):
        super().__init__()
        self.key = key
        self.source = _text(source)
        distinct = list(dict.fromkeys(_text(target) for target in targets))
        self.mixed = len(distinct) > 1
        self.initial = "" if self.mixed else distinct[0]
        self.was_reset = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 8, 3)
        layout.setSpacing(10)
        if draggable:
            grip = QLabel(self)
            grip.setPixmap(qta.icon("mdi6.drag-vertical", color=Style.Color.SecondaryText.value).pixmap(16, 16))
            grip.setFixedWidth(16)
            grip.setCursor(Qt.CursorShape.OpenHandCursor)
            layout.addWidget(grip)
        shown = self.source or MISSING_TEXT
        label = QLabel(shown, self)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setToolTip(shown)
        label.setMinimumWidth(60)
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        if not self.source:
            set_stylesheet(label, css(color=Style.Color.SecondaryText))
        layout.addWidget(label, 1)
        arrow = QLabel(RARROW, self)
        set_stylesheet(arrow, css(color=Style.Color.SecondaryText))
        layout.addWidget(arrow)
        self.field = _TargetField(self)
        style_field(self.field)
        self.field.setText(self.initial)
        self.field.setPlaceholderText(_MIXED_TEXT if self.mixed else MISSING_TEXT)
        self.field.home(False)
        self.field.setToolTip(self.field.text())
        self.field.textChanged.connect(self.field.setToolTip)
        layout.addWidget(self.field, 1)

    def set_target(self, text):
        self.field.setText(text)
        self.field.home(False)

    def reset(self):
        self.field.setPlaceholderText(MISSING_TEXT)
        self.set_target(self.source)
        self.was_reset = True


class _NameRow(_RecodeRow):
    """own name -> name to show; an empty field, which shows the own name in gray, leaves it as it is."""

    def __init__(self, key, source, targets, draggable):
        super().__init__(key, source, targets, draggable)
        self.field.setPlaceholderText(self.source)

    def reset(self):
        self.set_target("")


def show_names_popup(anchor_widget, values, names, on_apply, option=None) -> OverlayPopup:
    """Give `values` other names; `names` are the ones they have, {value: name}. On OK calls
    `on_apply({value: name}, is_checked)` with the names the user changed ("" = the own one). `option` is the
    text of a check box below the list; with it checked, `on_apply` is called even if nothing changed."""
    check_box = QCheckBox(option) if option else None
    return show_recode_popup(
        anchor_widget,
        "Rename labels",
        [(value, value, [names.get(value, "")]) for value in values],
        lambda changed: on_apply(changed, check_box is not None and check_box.isChecked()),
        near=anchor_widget,
        hint="Type the name to show in the plot. Leave a field empty to keep the label. Your data and tables "
        "do not change.",
        row_class=_NameRow,
        check_box=check_box,
    )


def show_recode_popup(
    anchor_widget,
    caption,
    rows,
    on_apply,
    near=None,
    can_number=False,
    hint=None,
    row_class=_RecodeRow,
    check_box=None,
) -> OverlayPopup:
    """Edit value -> target. `rows` is a list of (key, source, targets): `targets` holds the current
    target of each edited column (several entries when the columns disagree). On commit calls
    `on_apply({key: text})` with ONLY the rows the user changed ("" = missing); columns that disagree
    keep their own targets unless that row is edited. Nothing changed -> no call. With `can_number` the
    rows can be dragged into order and numbered at once (worded answers -> 0, 1, 2...)."""
    content, layout = popup_content(
        caption,
        hint
        or (
            "Drag the answers into order and number them, or type new values."
            if can_number
            else "Type a new value. Leave a field empty to make the value missing."
        ),
    )

    list_widget = QListWidget(content)
    list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    list_widget.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
    list_widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    if can_number:
        list_widget.setDragDropMode(QListWidget.DragDropMode.InternalMove)
    else:
        list_widget.setSelectionMode(QListWidget.SelectionMode.NoSelection)
    set_stylesheet(
        list_widget,
        css(background="transparent", border="none", outline="none"),
        css("QListWidget::item:hover, QListWidget::item:selected", background="transparent"),
    )
    row_height = CONTROL_HEIGHT + 5
    for key, source, targets in rows:
        item = QListWidgetItem(list_widget)
        item.setSizeHint(QSize(0, row_height))
        row = row_class(key, source, targets, can_number)
        list_widget.setItemWidget(item, row)
        row.field.returnPressed.connect(lambda r=row: focus_after(r))

    def ordered():
        """The rows as they are shown now (dragging moves them)."""
        return [list_widget.itemWidget(list_widget.item(i)) for i in range(list_widget.count())]

    def focus_after(row):
        shown = ordered()
        index = shown.index(row) + 1
        if index == len(shown):
            popup.close()
            return
        list_widget.scrollToItem(list_widget.item(index))
        shown[index].field.setFocus()

    if can_number:
        bar = QHBoxLayout()
        bar.setSpacing(6)
        number_button = flat_button(
            "Number in this order", content, tooltip="Fill in the new values from top to bottom"
        )
        start = QSpinBox(content)
        start.setRange(-100, 100)
        start.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        start.setAlignment(Qt.AlignmentFlag.AlignCenter)
        start.setFixedWidth(44)
        style_field(start)

        def number_rows():
            answers = [row for row in ordered() if row.source]
            for value, row in enumerate(answers, start.value()):
                row.set_target(str(value))

        number_button.clicked.connect(number_rows)
        bar.addWidget(number_button)
        bar.addWidget(QLabel("starting from", content))
        bar.addWidget(start)
        bar.addStretch(1)
        layout.addLayout(bar)

    list_widget.setFixedHeight(min(len(rows), _MAX_VISIBLE_ROWS) * row_height + 2)
    layout.addWidget(list_widget)
    if check_box is not None:
        layout.addWidget(check_box)

    # Both halves get room for the longest value, within a comfortable range.
    longest = max((len(_text(source)) for _, source, _ in rows), default=0)
    content.setFixedWidth(min(980, max(440, 2 * min(longest, 60) * 8 + 90)))

    def reset():
        for row in ordered():
            row.reset()

    def commit():
        changed = {}
        for row in ordered():
            text = row.field.text().strip()
            if text != row.initial or (row.mixed and row.was_reset):
                changed[row.key] = text
        if changed or (check_box is not None and check_box.isChecked()):
            on_apply(changed)

    popup = OverlayPopup(
        anchor_widget,
        content,
        on_close=commit,
        near=near,
        dim=False,
        with_buttons=True,
        on_reset=reset,
        grows=[list_widget],
    )
    if rows:
        ordered()[0].field.setFocus()
    return popup


def show_order_popup(anchor_widget, caption, values, natural, on_apply, near=None) -> OverlayPopup:
    """Drag categories into order, lowest first. On commit calls `on_apply(ordered_values)` if the
    order changed; Reset restores `natural`."""
    content, layout = popup_content(caption, "Drag to reorder: lowest at the top, highest at the bottom.")

    list_widget = CustomListWidget(content)
    list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    set_stylesheet(
        list_widget,
        css(background="transparent", border="none", outline="none"),
        css(
            "QListWidget::item",
            background=Style.Color.BackgroundEdit,
            border=f"1px solid {Style.Color.BorderElevated}",
            border_radius=Style.General.border_radius_small,
            margin="2px 0px",
        ),
        css("QListWidget::item:selected", border=f"1px solid {Style.Color.Highlight}"),
    )

    def populate(order_values):
        list_widget.clear()
        for value in order_values:
            list_widget.add_custom_item(value, str(value))
            item = list_widget.item(list_widget.count() - 1)
            item.setSizeHint(item.sizeHint() + QSize(0, 6))  # the margin and border of the style above

    def ordered():
        widgets = [list_widget.itemWidget(list_widget.item(i)) for i in range(list_widget.count())]
        return [widget.value for widget in widgets if widget is not None]

    populate(values)
    rows = min(len(values), _MAX_VISIBLE_ROWS)
    row_height = list_widget.sizeHintForRow(0) if values else CONTROL_HEIGHT
    list_widget.setFixedHeight(rows * row_height + 4)
    list_widget.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
    layout.addWidget(list_widget)
    longest = max((len(str(value)) for value in values), default=0)
    content.setFixedWidth(min(760, max(360, longest * 8 + 90)))

    def commit():
        result = ordered()
        if result != list(values):
            on_apply(result)

    return OverlayPopup(
        anchor_widget,
        content,
        on_close=commit,
        near=near,
        dim=False,
        with_buttons=True,
        on_reset=lambda: populate(natural),
        grows=[list_widget],
    )


def show_rename_popup(anchor_widget, columns, kept_names, on_apply, near=None) -> OverlayPopup:
    """Rename several columns with one rule, previewed live. `columns` is a list of (key, current name),
    `kept_names` the names already taken by other columns. On OK calls `on_apply({key: new name})` with
    the names that change. OK is off while any new name would be blank, repeated or already taken."""
    content, layout = popup_content(
        f"Rename {len(columns)} columns",
        "In added text, # is the column's number: Q# gives Q1, Q2; Q## gives Q01, Q02.",
    )
    content.setFixedWidth(720)

    form = QGridLayout()
    form.setHorizontalSpacing(10)
    form.setVerticalSpacing(6)
    form.setColumnStretch(1, 1)
    form.setColumnStretch(3, 1)
    fields = {}
    for key, text, row, column in (
        ("remove_prefix", "Remove from start", 0, 0),
        ("remove_suffix", "Remove from end", 0, 2),
        ("add_prefix", "Add to start", 1, 0),
        ("add_suffix", "Add to end", 1, 2),
    ):
        field = QLineEdit(content)
        style_field(field)
        fields[key] = field
        form.addWidget(QLabel(text, content), row, column)
        form.addWidget(field, row, column + 1)
    replace_all = QCheckBox("Replace the whole name", content)
    replace_all.setToolTip("Drop the old name; the new one is only what you add, e.g. Q#")
    patterns = QCheckBox("Use patterns (regular expressions)", content)
    patterns.setToolTip("E.g. \\d+\\.\\s* in Remove from start strips numbering such as '12. '")
    form.addWidget(replace_all, 2, 0, 1, 2)
    form.addWidget(patterns, 2, 2, 1, 2)
    layout.addLayout(form)

    inner = QWidget()
    grid = QGridLayout(inner)
    grid.setContentsMargins(10, 8, 10, 8)
    grid.setHorizontalSpacing(10)
    grid.setVerticalSpacing(3)
    grid.setColumnStretch(0, 1)
    grid.setColumnStretch(2, 1)
    previews = []
    for i, (_key, name) in enumerate(columns):
        old, arrow, new = ElidedLabel(name, inner), QLabel(RARROW, inner), ElidedLabel("", inner)
        for label in (old, new):
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        old.setToolTip(name)
        for label in (old, arrow):
            set_stylesheet(label, css(color=Style.Color.SecondaryText))
        for column, label in enumerate((old, arrow, new)):
            grid.addWidget(label, i, column)
        previews.append(new)
    grid.setRowStretch(len(columns), 1)  # a taller popup must not spread the rows
    scroll = QScrollArea(content)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    set_stylesheet(
        scroll,
        css(
            background=Style.Color.BackgroundEdit, border=f"1px solid {Style.Color.BorderElevated}", border_radius="6px"
        ),
    )
    set_stylesheet(inner, css(background="transparent"))
    scroll.setWidget(inner)
    row_height = previews[0].fontMetrics().height() + 5
    scroll.setFixedHeight(min(len(columns), 12) * row_height + 20)
    layout.addWidget(scroll)
    problem = QLabel("", content)
    set_stylesheet(problem, css(color=Style.Color.Danger, font_size=Style.FontSize.smaller))
    layout.addWidget(problem)

    current = [name for _, name in columns]
    state = {"names": current}

    def rule():
        whole, use_patterns = replace_all.isChecked(), patterns.isChecked()

        def removal(key):
            text = fields[key].text()
            return {"on": bool(text), "pattern": text if use_patterns else re.escape(text)}

        return {
            "remove_prefix": {"on": True, "pattern": "(?s).*"} if whole else removal("remove_prefix"),
            "remove_suffix": {"on": False, "pattern": ""} if whole else removal("remove_suffix"),
            "add_prefix": fields["add_prefix"].text(),
            "add_suffix": fields["add_suffix"].text(),
        }

    def refresh(*_args):
        for key in ("remove_prefix", "remove_suffix"):
            fields[key].setEnabled(not replace_all.isChecked())
        spec = rule()
        bad_pattern = pattern_error(spec)
        new_names, bad = evaluate_names(current, kept_names, spec)
        state["names"] = new_names
        for label, name, is_bad in zip(previews, new_names, bad):
            label.setText(name or "(empty)")
            label.setToolTip(name)
            set_stylesheet(label, css(color=Style.Color.Danger if is_bad else Style.Color.Text))
        if bad_pattern:
            problem.setText(f"The pattern is not valid: {bad_pattern[1]}")
        elif any(bad):
            problem.setText("The names in red are empty, repeated, or already used by another column.")
        else:
            problem.setText("")
        popup.ok_button.setEnabled(not bad_pattern and not any(bad))

    def commit():
        changed = {key: new for (key, old), new in zip(columns, state["names"]) if new != old}
        if changed:
            on_apply(changed)

    def reset():
        for field in fields.values():
            field.clear()
        replace_all.setChecked(False)
        patterns.setChecked(False)

    popup = OverlayPopup(
        anchor_widget,
        content,
        on_close=commit,
        near=near,
        dim=False,
        with_buttons=True,
        on_reset=reset,
        grows=[scroll],
    )
    for field in fields.values():
        field.textChanged.connect(refresh)
    for box in (replace_all, patterns):
        box.toggled.connect(refresh)
    refresh()
    fields["add_prefix"].setFocus()
    return popup
