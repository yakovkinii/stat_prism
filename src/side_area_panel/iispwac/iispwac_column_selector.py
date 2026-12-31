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


from typing import List

import attrs
import qtawesome as qta
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidgetItem

from src.common.constant import COLUMN_TYPE_ICONS, ColumnType, column_text_color, column_type_icon
from src.common.decorators import log_method, log_method_noarg
from src.data.data import DataColumn, column_tooltip
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.controls import flat_button, style_frame, style_list
from src.pyside_ext.elements.utility.layout_helpers import add_widget, clean_up_list_widget, widget_in_layout
from src.pyside_ext.elements.utility.primitive_elements import QListWidgetClickable, QWidgetClickable
from src.pyside_ext.layout import GridLayout, HBoxLayout, VBoxLayout
from src.pyside_ext.markup import css
from src.pyside_ext.overlay_popup import OverlayPopup
from src.pyside_ext.unique_qss import set_stylesheet
from src.pyside_ext.value_popups import popup_content
from src.side_area_panel.blueprint.element import ItemInSidePanelWithAutoConfig

ITEM_HEIGHT = 20
POPUP_ROWS = 20  # height of the popup's list of all columns
POPUP_ITEM_HEIGHT = 24  # roomier in the popup, where items are clicked and dragged


def _column_item(column, height=ITEM_HEIGHT) -> QListWidgetItem:
    """A list item for a column: type icon (starred when the column is inverted) and name, with the full
    name as a tooltip so one truncated in the narrow panel is still readable. The color tag paints the
    background; the text goes black or white to stay legible on it, matching the data-viewer header."""
    color = column.color
    item = QListWidgetItem(column.column_name)
    item.setToolTip(column_tooltip(column))
    item.setSizeHint(QtCore.QSize(0, height))
    item.setIcon(column_type_icon(column.column_type, color, column.inverted))
    if isinstance(color, str) and color:
        item.setBackground(QtGui.QColor(color))
        item.setForeground(QtGui.QColor(column_text_color(color)))
    return item


def _broken_item(text, height=ITEM_HEIGHT) -> QListWidgetItem:
    """A selected column that is no longer valid (renamed/removed, or its type changed): shown
    bold red so the user sees exactly what broke. The study is stopped / no-oped separately."""
    item = QListWidgetItem(text)
    item.setToolTip(f"{text} — no longer available; re-select it")
    item.setSizeHint(QtCore.QSize(0, height))
    item.setIcon(qta.icon("mdi.alert", color="red"))
    item.setForeground(QtGui.QColor("red"))
    font = item.font()
    font.setBold(True)
    item.setFont(font)
    return item


def _allowed_types_for(column_type: ColumnType):
    """Column types a field of the given type accepts (ID is a closed type)."""
    if column_type == ColumnType.ID:
        return [ColumnType.ID]
    if column_type == ColumnType.NOMINAL:
        return [ColumnType.NOMINAL, ColumnType.ORDINAL, ColumnType.NUMERIC]
    if column_type == ColumnType.ORDINAL:
        return [ColumnType.ORDINAL, ColumnType.NUMERIC]
    return [ColumnType.NUMERIC]


@attrs.define
class Field:
    name: str
    column_type: ColumnType
    reasonable_number_of_columns: int = 5
    allow_only_single_column: bool = False
    minimum_columns: int = 0
    # Opt-in: also let the (otherwise hidden) ID column be selected into this field.
    include_id: bool = False


class IISPWACColumnSelector(ItemInSidePanelWithAutoConfig):
    def __init__(self, fields: List[Field]):
        super().__init__()
        self.fields = fields
        self.fields_vary = False  # True once another setting (e.g. the number of factors) replaced them
        self.handler_changed = None

    def post_init(self, name, parent_widget):
        self.popup = None  # built when it is opened

        self.name = name
        self.widget, self.layout = add_widget(
            parent=parent_widget,
            inner_layout_class=VBoxLayout,
            widget_class=QWidgetClickable,
        )
        style_frame(self.widget)
        self.widget.clicked.connect(self.handler_open_popup)

        self.fields_panel, self.fields_panel_layout = add_widget(
            parent=self.widget,
            inner_layout_class=VBoxLayout,
            outer_layout=self.layout,
        )
        self.fields_panel_layout.setContentsMargins(5, 5, 5, 5)
        self.fields_panel_layout.setSpacing(15)

        self._build_field_panels()
        self.clear_alert()

    def _build_field_panels(self):
        self.panel_list_widgets = []
        self.panel_list_buttons = []
        self.panel_list_icons = []
        for index, field in enumerate(self.fields):
            panel, panel_layout = add_widget(
                parent=self.fields_panel,
                inner_layout_class=VBoxLayout,
                outer_layout=self.fields_panel_layout,
            )

            title, title_layout = add_widget(
                parent=panel,
                inner_layout_class=HBoxLayout,
                outer_layout=panel_layout,
            )

            field_label, _ = add_widget(
                widget=QLabel(title),
                outer_layout=title_layout,
            )
            field_label.setText(field.name)

            title_layout.addStretch()

            pixmaps = [COLUMN_TYPE_ICONS[field.column_type].pixmap(24, 24)]
            if field.column_type == ColumnType.ORDINAL:
                pixmaps.append(COLUMN_TYPE_ICONS[ColumnType.NUMERIC].pixmap(24, 24))
            elif field.column_type == ColumnType.NOMINAL:
                pixmaps.append(COLUMN_TYPE_ICONS[ColumnType.ORDINAL].pixmap(24, 24))
                pixmaps.append(COLUMN_TYPE_ICONS[ColumnType.NUMERIC].pixmap(24, 24))

            for pixmap in pixmaps:
                icon = widget_in_layout(
                    widget=QLabel(title),
                    layout=title_layout,
                    setup=lambda widget, layout: [
                        widget.setPixmap(pixmap),
                    ],
                )
                self.panel_list_icons.append(icon)

            panel_list, _ = add_widget(
                parent=panel,
                widget_class=QListWidgetClickable,
                outer_layout=panel_layout,
            )
            panel_list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection),
            panel_list.clicked.connect(self.handler_open_popup)
            panel_list.setFocusPolicy(Qt.FocusPolicy.NoFocus),
            panel_list.setDragEnabled(True),
            panel_list.setAcceptDrops(True),
            panel_list.setDropIndicatorShown(True),
            panel_list.setDefaultDropAction(QtCore.Qt.DropAction.MoveAction),
            panel_list.reasonable_number_of_columns = field.reasonable_number_of_columns
            panel_list.placeholder = (
                "Click to choose a column" if field.allow_only_single_column else "Click to choose columns"
            )
            panel_list.viewport().setCursor(Qt.CursorShape.PointingHandCursor)

            self.panel_list_widgets.append(panel_list)

    def change_fields(self, fields: List[Field]):
        """Rebuild the field panels (and popup) for a new set of fields. Used by
        modules whose number of inputs depends on another control (e.g. CFA factors)."""
        self.fields = fields
        self.fields_vary = True
        # Keep selected_columns_list length in sync with the new field count, preserving
        # selections for the fields that remain. Otherwise popup_closed (which iterates the
        # rebuilt panels) indexes past the old, shorter list -> IndexError.
        previous = getattr(self, "selected_columns_list", [])
        self.selected_columns_list = [previous[i] if i < len(previous) else [] for i in range(len(fields))]

        self.popup = None  # built when it is opened

        self.fields_panel.hide()  # deleteLater is async; until then it would show next to the new boxes
        self.fields_panel.deleteLater()
        self.fields_panel, self.fields_panel_layout = add_widget(
            parent=self.widget,
            inner_layout_class=VBoxLayout,
            outer_layout=self.layout,
        )
        self.fields_panel_layout.setContentsMargins(5, 5, 5, 5)
        self.fields_panel_layout.setSpacing(15)

        self._build_field_panels()
        self._render_selected_into_panels()
        self.clear_alert()

    def _render_selected_into_panels(self):
        """Show the current per-field selections in the inline panels (each column appears
        once across the fields). No-op until the element has been configured with data."""
        if not getattr(self, "columns", None):
            return
        main_list_names = [column.column_name for column in self.columns]
        for panel_list, selected_columns in zip(self.panel_list_widgets, self.selected_columns_list):
            clean_up_list_widget(panel_list)
            for column in selected_columns:
                if column not in main_list_names:
                    continue
                main_list_names.remove(column)
                panel_list.addItem(_column_item(self.columns[self.column_names.index(column)]))

    @log_method
    def set_alert(self, field_index: int):
        style_list(self.panel_list_widgets[field_index], alert=True)

    @log_method_noarg
    def clear_alert(self):
        for panel_list in self.panel_list_widgets:
            style_list(panel_list)

    def configure(self, **kwargs):
        assert "data_source" in kwargs, "data_source element must be present to configure Column Selector."
        data_label = kwargs["data_source"]
        if data_label is None:
            data_label = "Auto"
        result_id = kwargs["result_id"]

        selected_columns_list = kwargs[self.name]
        if selected_columns_list is None:
            selected_columns_list = [[] for _ in self.fields]
        selected_columns_list = selected_columns_list.copy()

        columns: List[DataColumn] = DATA_MANAGER.get_data_from_data_label(
            data_label=data_label,
            current_result_id=result_id,
        ).get_all_columns_as_column_types()
        # The ID column is hidden by default; keep it available only when a field opts in
        # via include_id (e.g. the Filter module, so rows can be filtered by ID).
        if not any(getattr(field, "include_id", False) for field in self.fields):
            columns = [column for column in columns if column.column_type != ColumnType.ID]

        self.columns = columns
        self.column_names = [column.column_name for column in columns]

        # Keep every previously-selected column, even ones an upstream edit broke (the column was
        # renamed/removed, or its type changed so this field no longer accepts it). Broken ones are
        # shown bold-red so the user sees exactly what broke; broken_columns() then stops the study
        # (analysis) or makes it a no-op (data-processing). Dropping them silently would hide the
        # breakage and change results without warning.
        self.selected_columns_list = [list(selected) for selected in selected_columns_list]
        self._broken = []

        for field, panel_list, selected_columns in zip(
            self.fields, self.panel_list_widgets, self.selected_columns_list
        ):
            clean_up_list_widget(panel_list)
            for column in selected_columns:
                if self._is_broken(column, field):
                    self._broken.append(column)
                    panel_list.addItem(_broken_item(column))
                    continue
                panel_list.addItem(_column_item(columns[self.column_names.index(column)]))

    def _allowed_types_for_field(self, field):
        allowed = list(_allowed_types_for(field.column_type))
        if getattr(field, "include_id", False):
            allowed.append(ColumnType.ID)
        return allowed

    def _is_broken(self, column_name, field) -> bool:
        """True if a selected column can no longer be used by this field: it no longer exists,
        or its (possibly changed) type is not one the field accepts."""
        if column_name not in self.column_names:
            return True
        column_type = self.columns[self.column_names.index(column_name)].column_type
        return column_type not in self._allowed_types_for_field(field)

    def broken_columns(self):
        """Names of currently-selected columns that are no longer valid (empty when all fine)."""
        return list(getattr(self, "_broken", []))

    @log_method_noarg
    def handler_open_popup(self):
        self.popup = popup = ColumnSelectorExPopup(self.fields)
        popup.configure(self.columns, self.selected_columns_list)
        OverlayPopup(
            self.widget,
            popup.widget,
            on_close=self.popup_closed,
            near=self.widget,
            dim=False,
            with_buttons=True,
            on_reset=lambda: popup.configure(self.columns, self.selected_columns_list),
        )

    @log_method_noarg
    def popup_closed(self):
        """OK in the popup: take over its lists (nothing to do when they are as they were)."""
        chosen = [
            [panel_list.item(i).text() for i in range(panel_list.count())]
            for panel_list in self.popup.panel_list_widgets
        ]
        if chosen == [list(selected) for selected in self.selected_columns_list]:
            return
        self._broken = []
        for i, (panel_list, selected_columns) in enumerate(zip(self.panel_list_widgets, chosen)):
            clean_up_list_widget(panel_list)
            self.selected_columns_list[i] = selected_columns
            field = self.fields[i]
            for column in selected_columns:
                if self._is_broken(column, field):
                    self._broken.append(column)
                    panel_list.addItem(_broken_item(column))
                    continue
                col = self.columns[self.column_names.index(column)]
                panel_list.addItem(_column_item(col))
            # tell layout to recalculate heights
            panel_list.updateGeometry()

        if self.handler_changed is not None:
            self.handler_changed()
        self.on_recalculate()

    def get_kwargs(self):
        return {self.name: self.selected_columns_list.copy()}

    def set_handler_changed(self, handler: callable):
        self.handler_changed = handler


class ColumnSelectorExPopup:
    """Picks columns for one or more fields: all columns on the left, the fields on the right. This is only
    the content; the selector shows it in an OverlayPopup and reads the lists back when OK is pressed."""

    def __init__(self, fields: List[Field]):
        self.fields = fields
        self.columns: List[DataColumn] = []
        self.column_names: List[str] = []

        self.widget, layout = popup_content(
            "Select columns", "Double-click or drag a column, or select several and press Add."
        )
        self.widget.setFixedWidth(820)
        body = QHBoxLayout()
        body.setSpacing(12)
        layout.addLayout(body)

        self.main_list = QListWidgetClickable(self.widget)
        style_list(self.main_list)
        self.main_list.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        self.main_list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.main_list.clicked.connect(self.main_list_clicked)
        self.main_list.selectionModel().selectionChanged.connect(self.main_list_clicked)
        self.main_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.main_list.setDragEnabled(True)
        self.main_list.setAcceptDrops(True)
        self.main_list.setDropIndicatorShown(True)
        self.main_list.setDefaultDropAction(QtCore.Qt.DropAction.MoveAction)
        self.main_list.height = POPUP_ITEM_HEIGHT
        self.main_list.reasonable_number_of_columns = POPUP_ROWS
        body.addWidget(self.main_list, 1)

        # Many fields (e.g. one per factor) scroll instead of outgrowing the window.
        self.fields_panel = QtWidgets.QWidget()
        self.fields_panel_layout = VBoxLayout(self.fields_panel)
        self.fields_panel_layout.setContentsMargins(0, 0, 8, 0)
        self.fields_panel_layout.setSpacing(12)
        fields_scroll = QtWidgets.QScrollArea(self.widget)
        fields_scroll.setWidgetResizable(True)
        fields_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Both see-through: their own background differs from the popup's in the dark theme.
        set_stylesheet(fields_scroll, css(border="none", background_color="transparent"))
        set_stylesheet(self.fields_panel, css(background_color="transparent"))
        fields_scroll.setWidget(self.fields_panel)
        body.addWidget(fields_scroll, 1)

        self.panel_list_widgets = []
        self.panel_list_buttons = []
        self.panel_list_icons = []
        for index, field in enumerate(fields):
            panel, panel_layout = add_widget(
                parent=self.fields_panel,
                inner_layout_class=GridLayout,
                outer_layout=self.fields_panel_layout,
            )

            title, title_layout = add_widget(
                parent=panel,
                inner_layout_class=HBoxLayout,
                outer_layout=panel_layout,
                outer_layout_grid_column=1,
                outer_layout_grid_row=0,
            )

            field_label, _ = add_widget(
                widget=QLabel(title),
                outer_layout=title_layout,
            )
            field_label.setText(field.name)

            title_layout.addStretch()

            pixmaps = [COLUMN_TYPE_ICONS[field.column_type].pixmap(24, 24)]
            if field.column_type == ColumnType.ORDINAL:
                pixmaps.append(COLUMN_TYPE_ICONS[ColumnType.NUMERIC].pixmap(24, 24))
            elif field.column_type == ColumnType.NOMINAL:
                pixmaps.append(COLUMN_TYPE_ICONS[ColumnType.ORDINAL].pixmap(24, 24))
                pixmaps.append(COLUMN_TYPE_ICONS[ColumnType.NUMERIC].pixmap(24, 24))

            for pixmap in pixmaps:
                icon = widget_in_layout(
                    widget=QLabel(title),
                    layout=title_layout,
                    setup=lambda widget, layout: [
                        widget.setPixmap(pixmap),
                    ],
                )
                self.panel_list_icons.append(icon)

            button_stretch, button_stretch_layout = add_widget(
                parent=panel,
                inner_layout_class=VBoxLayout,
                outer_layout=panel_layout,
                outer_layout_grid_column=0,
                outer_layout_grid_row=1,
            )
            button_stretch_layout.setContentsMargins(0, 0, 5, 0)

            panel_list_button, _ = add_widget(
                widget=flat_button("Add", button_stretch),
                outer_layout=button_stretch_layout,
            )
            panel_list_button.setFixedWidth(66)
            panel_list_button.clicked.connect((lambda _: lambda: self.button_pressed(_))(index))

            button_stretch_layout.addStretch()

            list_stretch, list_stretch_layout = add_widget(
                parent=panel,
                inner_layout_class=VBoxLayout,
                outer_layout=panel_layout,
                outer_layout_grid_column=1,
                outer_layout_grid_row=1,
            )

            panel_list, _ = add_widget(
                widget=QListWidgetClickable(list_stretch),
                outer_layout=list_stretch_layout,
            )
            style_list(panel_list)
            panel_list.height = POPUP_ITEM_HEIGHT
            panel_list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection),
            panel_list.clicked.connect((lambda _: lambda: self.panel_list_clicked(_))(index)),
            panel_list.selectionModel().selectionChanged.connect((lambda _: lambda: self.panel_list_clicked(_))(index)),
            panel_list.setFocusPolicy(Qt.FocusPolicy.NoFocus),
            panel_list.setDragEnabled(True),
            panel_list.setAcceptDrops(True),
            panel_list.setDropIndicatorShown(True),
            panel_list.setDefaultDropAction(QtCore.Qt.DropAction.MoveAction),
            # Fields share the height of the main list, so that a few of them fit without scrolling.
            fitting_rows = POPUP_ROWS // len(self.fields) - 2
            panel_list.reasonable_number_of_columns = min(field.reasonable_number_of_columns, max(3, fitting_rows))
            list_stretch_layout.addStretch()

            self.panel_list_widgets.append(panel_list)
            self.panel_list_buttons.append(panel_list_button)

            panel_list.dropEvent = lambda event, _=index: self.dropEvent(event, _)

        self.main_list.dropEvent = lambda event: self.dropEvent(event, -1)

        self.fields_panel_layout.addStretch()

        self.main_list.itemDoubleClicked.connect(self.handle_double_click)
        for panel_list in self.panel_list_widgets:
            panel_list.itemDoubleClicked.connect(self.handle_double_click)

    def _popup_item(self, text) -> QListWidgetItem:
        """An item for a column name, red/bold when the column no longer exists so a broken
        selection stays visible in the popup (the user drags it to the pool to drop it)."""
        if text in self.column_names:
            column = self.columns[self.column_names.index(text)]
            return _column_item(column, POPUP_ITEM_HEIGHT)
        return _broken_item(text, POPUP_ITEM_HEIGHT)

    def configure(self, columns: List[DataColumn], selected_columns_list: List[List[str]]):
        clean_up_list_widget(self.main_list)
        self.columns = columns
        self.column_names = [column.column_name for column in columns]
        main_list_names = [column.column_name for column in columns]

        # Keep every selected column in its field -- including broken ones (shown red) -- so opening
        # then closing the popup is a no-op. The user removes a broken column by dragging it out.
        for panel_list, selected_columns in zip(self.panel_list_widgets, selected_columns_list):
            clean_up_list_widget(panel_list)
            for column in selected_columns:
                if column in main_list_names:
                    main_list_names.remove(column)
                panel_list.addItem(self._popup_item(column))

        for column in main_list_names:
            self.main_list.addItem(self._popup_item(column))
        self.main_list_clicked()

    def main_list_clicked(self):
        for button in self.panel_list_buttons:
            button.setText("Add")
            button.setEnabled(True)

    def panel_list_clicked(self, panel_index):
        for button_index, button in enumerate(self.panel_list_buttons):
            if button_index == panel_index:
                button.setText("Remove")
                button.setEnabled(True)
            else:
                button.setText("Remove")
                button.setEnabled(False)

    def dropEvent(self, event, index):
        source_list = event.source()
        target_list = self.panel_list_widgets[index] if index != -1 else self.main_list
        if target_list == source_list:
            super(QListWidgetClickable, source_list).dropEvent(event)
            event.ignore()
            return

        if isinstance(target_list, QListWidgetClickable):
            if source_list == self.main_list:
                # index != -1
                self.button_pressed(index, from_drop=True, remove=False)
            else:
                index_of_source_list = self.panel_list_widgets.index(source_list)
                if index == -1:
                    # index_of_source_list -> main
                    self.button_pressed(index_of_source_list, from_drop=True, remove=True)
                else:
                    # index_of_source_list -> index
                    # index != -1
                    selected_items = source_list.selectedItems()
                    selected_items_text = [item.text() for item in selected_items]
                    self.button_pressed(index_of_source_list, from_drop=True, remove=True)
                    selected_items_in_main_list = [
                        self.main_list.item(i)
                        for i in range(self.main_list.count())
                        if self.main_list.item(i).text() in selected_items_text
                    ]
                    for item in selected_items_in_main_list:
                        item.setSelected(True)
                    self.button_pressed(index, from_drop=True, remove=False)

        event.ignore()

    @staticmethod
    def _allowed_types(panel_type):
        """Column types a field of the given type accepts. ID is a closed type: an ID field
        takes only ID columns, and ID columns are excluded from the analysis-variable fields."""
        if panel_type == ColumnType.ID:
            return [ColumnType.ID]
        if panel_type == ColumnType.NOMINAL:
            return [ColumnType.NOMINAL, ColumnType.ORDINAL, ColumnType.NUMERIC]
        if panel_type == ColumnType.ORDINAL:
            return [ColumnType.ORDINAL, ColumnType.NUMERIC]
        return [ColumnType.NUMERIC]

    def _field_allowed_types(self, field):
        """Types this field accepts, including ID when the field opts in via include_id."""
        allowed = list(self._allowed_types(field.column_type))
        if getattr(field, "include_id", False):
            allowed.append(ColumnType.ID)
        return allowed

    def _field_can_accept(self, field_index, column_type):
        """True if this field accepts the column's type and has room (single-column fields
        must be empty)."""
        field = self.fields[field_index]
        if field.allow_only_single_column and self.panel_list_widgets[field_index].count() > 0:
            return False
        return column_type in self._field_allowed_types(field)

    def handle_double_click(self, item):
        source_list = item.listWidget()
        if source_list == self.main_list:
            if item.text() not in self.column_names:
                return  # a broken column in the pool cannot be added to a field
            # Place into the first field that accepts this column's type and has room
            # (field 1, then 2, ...), rather than only the first single-column-or-empty field.
            column_type = self.columns[self.column_names.index(item.text())].column_type
            for i in range(len(self.panel_list_widgets)):
                if self._field_can_accept(i, column_type):
                    self.button_pressed(i, from_double_click=True, remove=False, item=item)
                    break
        else:
            # Move item back to the main list
            panel_index = self.panel_list_widgets.index(source_list)
            self.button_pressed(panel_index, from_double_click=True, remove=True, item=item)

    def button_pressed(self, button_index, from_drop=False, from_double_click=False, remove=False, item=None):
        button = self.panel_list_buttons[button_index]
        panel_list: QListWidgetClickable = self.panel_list_widgets[button_index]
        if (
            (button.text() == "Add" and not from_drop and not from_double_click)
            or (from_drop and not remove)
            or (from_double_click and not remove)
        ):
            selected_main = [item] if from_double_click else (self.main_list.selectedItems())

            if self.fields[button_index].allow_only_single_column:
                if (panel_list.count() > 0) or (len(selected_main) > 1):
                    return

            # Broken (non-existent) columns can sit in the pool but cannot be added to a field.
            selected_main = [it for it in selected_main if it.text() in self.column_names]
            if selected_main:
                selected_main_types = [
                    self.columns[self.column_names.index(it.text())].column_type for it in selected_main
                ]
                allowed_types = self._field_allowed_types(self.fields[button_index])

                if not all([selected_main_type in allowed_types for selected_main_type in selected_main_types]):
                    icon = self.panel_list_icons[button_index]
                    old_pixmap = icon.pixmap()
                    icon.setPixmap(qta.icon("mdi.alert", color="red").pixmap(24, 24))
                    QtCore.QTimer.singleShot(50, icon, lambda _=old_pixmap: icon.setPixmap(_))
                    return

                for item in selected_main:
                    panel_list.addItem(self._popup_item(item.text()))
                    self.main_list.takeItem(self.main_list.row(item))
        elif (
            (button.text() == "Remove" and not from_drop and not from_double_click)
            or (from_drop and remove)
            or (from_double_click and remove)
        ):
            selected_list = [item] if from_double_click else (panel_list.selectedItems())
            if selected_list:
                for item in selected_list:
                    text = item.text()
                    panel_list.takeItem(panel_list.row(item))
                    # A broken column removed from a field is simply dropped (it no longer exists);
                    # a real column returns to the pool.
                    if text in self.column_names:
                        self.main_list.addItem(self._popup_item(text))

                sorted_items = sorted(
                    (self.main_list.item(i).text() for i in range(self.main_list.count())),
                    key=lambda x: self.column_names.index(x) if x in self.column_names else len(self.column_names),
                )
                clean_up_list_widget(self.main_list)
                for text in sorted_items:
                    self.main_list.addItem(self._popup_item(text))
        for panel_list in self.panel_list_widgets:
            panel_list.updateGeometry()
