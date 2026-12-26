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


import colorsys
import json
import logging
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import openpyxl
import pandas as pd
import pyreadstat
import qtawesome as qta
from PySide6 import QtWidgets
from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication

from src.common.constant import ID_COLUMN_NAME, ColumnType, argb_to_hex
from src.common.decorators import log_method, log_method_noarg
from src.common.messages import Message, MessageType
from src.common.progress import run_in_separate_thread
from src.data.data import Data, DataColumn
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.controls import flat_button, style_color_swatch, style_field
from src.pyside_ext.elements.button_large import LargeButton
from src.pyside_ext.markup import css
from src.pyside_ext.overlay_popup import show_color_picker
from src.pyside_ext.styling import Style
from src.pyside_ext.unique_qss import set_stylesheet
from src.side_area_panel.blueprint.registry import PanelRegistry
from src.side_area_panel.modules.base.base import BaseModulePanel
from src.side_area_panel.modules.common.result.registry import RESULTS
from src.side_area_panel.modules.common.utility import unique_name
from src.side_area_panel.modules.raw_data.raw_data_result import RawDataStudyConfig

_DRAWING_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
# The clrScheme XML lists colours as dk1, lt1, dk2, lt2, accent1..6, hlink, folHlink, but the
# spreadsheet "theme" index swaps the first two pairs (0=lt1, 1=dk1, 2=lt2, 3=dk2, ...).
_THEME_INDEX_ORDER = [1, 0, 3, 2, 4, 5, 6, 7, 8, 9, 10, 11]
_JAMOVI_INT_MISSING = -(2**31)


def _parse_theme_colors(theme_xml) -> list:
    """Extract the workbook theme's base palette as a list of '#rrggbb', ordered by the
    spreadsheet 'theme' index. Empty list if the theme is missing/unparseable."""
    if not theme_xml:
        return []
    try:
        if isinstance(theme_xml, bytes):
            theme_xml = theme_xml.decode("utf-8", "ignore")
        root = ET.fromstring(theme_xml)
        scheme = root.find(f".//{_DRAWING_NS}clrScheme")
        if scheme is None:
            return []
        scheme_colors = []
        for child in scheme:
            srgb = child.find(f"{_DRAWING_NS}srgbClr")
            sys_clr = child.find(f"{_DRAWING_NS}sysClr")
            if srgb is not None:
                scheme_colors.append("#" + srgb.get("val", "000000").lower())
            elif sys_clr is not None:
                scheme_colors.append("#" + (sys_clr.get("lastClr") or "000000").lower())
        if len(scheme_colors) < 12:
            return []
        return [scheme_colors[i] for i in _THEME_INDEX_ORDER]
    except ET.ParseError:
        return []


def _apply_tint(hex_color: str, tint: float) -> str:
    """Apply an OOXML tint (lighten/darken) to '#rrggbb' via HSL luminance, per ECMA-376."""
    if not tint:
        return hex_color
    r = int(hex_color[1:3], 16) / 255
    g = int(hex_color[3:5], 16) / 255
    b = int(hex_color[5:7], 16) / 255
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    l = l * (1 + tint) if tint < 0 else l * (1 - tint) + tint
    r, g, b = colorsys.hls_to_rgb(h, max(0.0, min(1.0, l)), s)
    return f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"


def _resolve_fill_color(fg_color, theme_colors: list):
    """Resolve an openpyxl fill fgColor to '#rrggbb': literal RGB directly, theme-palette
    colours via the parsed theme + tint. Indexed/auto colours return None (skipped)."""
    color_type = getattr(fg_color, "type", None)
    if color_type == "theme":
        index = getattr(fg_color, "theme", None)
        if isinstance(index, int) and 0 <= index < len(theme_colors):
            return _apply_tint(theme_colors[index], getattr(fg_color, "tint", 0.0) or 0.0)
        return None
    rgb = getattr(fg_color, "rgb", None)
    return argb_to_hex(rgb) if isinstance(rgb, str) else None


def _read_null_terminated_string(data: bytes, offset: int) -> str:
    end = data.find(b"\0", offset)
    if end == -1:
        end = len(data)
    return data[offset:end].decode("utf-8", "replace")


def _jamovi_label_map(column_name: str, xdata: dict) -> dict:
    """Return {raw_value: display_label} for a jamovi column, if labels are present."""
    labels = xdata.get(column_name, {}).get("labels", []) if isinstance(xdata, dict) else []
    mapping = {}
    for label in labels:
        if not isinstance(label, list) or len(label) < 2:
            continue
        raw_value, display_label = label[0], label[1]
        mapping[raw_value] = display_label
        mapping[str(raw_value)] = display_label
        if isinstance(raw_value, float) and raw_value.is_integer():
            mapping[int(raw_value)] = display_label
            mapping[str(int(raw_value))] = display_label
    return mapping


def _apply_jamovi_labels(values: list, column_name: str, xdata: dict) -> list:
    mapping = _jamovi_label_map(column_name, xdata)
    if not mapping:
        return values
    return [None if pd.isna(value) else mapping.get(value, mapping.get(str(value), value)) for value in values]


def _read_jamovi_omv(file_path: str) -> pd.DataFrame:
    """Read the tabular data from a jamovi .omv archive.

    jamovi stores the table as column metadata plus binary column vectors. This handles the
    core saved-data types used by jamovi: integer, number, and string columns. Analysis
    output and transforms are intentionally ignored; StatPrism imports the saved data table.
    """
    with zipfile.ZipFile(file_path, "r") as archive:
        metadata = json.loads(archive.read("metadata.json").decode("utf-8"))["dataSet"]
        try:
            xdata = json.loads(archive.read("xdata.json").decode("utf-8"))
        except KeyError:
            xdata = {}
        data_bytes = archive.read("data.bin")
        strings_bytes = archive.read("strings.bin") if "strings.bin" in archive.namelist() else b""

    row_count = int(metadata["rowCount"])
    fields = metadata.get("fields", [])
    if len(fields) != int(metadata["columnCount"]):
        raise ValueError("Jamovi metadata column count does not match the field list.")

    offset = 0
    columns = {}
    for field in fields:
        column_name = field["name"]
        column_type = field.get("type")

        if column_type == "integer":
            byte_count = 4 * row_count
            values = list(struct.unpack(f"<{row_count}i", data_bytes[offset : offset + byte_count]))
            offset += byte_count
            values = [None if value == _JAMOVI_INT_MISSING else value for value in values]
        elif column_type == "number":
            byte_count = 8 * row_count
            values = list(struct.unpack(f"<{row_count}d", data_bytes[offset : offset + byte_count]))
            offset += byte_count
        elif column_type == "string":
            byte_count = 4 * row_count
            indexes = struct.unpack(f"<{row_count}i", data_bytes[offset : offset + byte_count])
            offset += byte_count
            values = [
                None if index == _JAMOVI_INT_MISSING else _read_null_terminated_string(strings_bytes, index)
                for index in indexes
            ]
        else:
            raise ValueError(f"Unsupported jamovi column type: {column_type}")

        columns[column_name] = _apply_jamovi_labels(values, column_name, xdata)

    return pd.DataFrame(columns)


def _tidy_stats_df(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Normalise a dataframe read from a statistics package (SPSS/Stata/SAS via pyreadstat): turn
    value-labelled categoricals into plain text, and present a whole-number numeric column (these
    formats store every number as a double) as integers, matching how a CSV would import."""
    for column in dataframe.columns:
        series = dataframe[column]
        if isinstance(series.dtype, pd.CategoricalDtype):
            dataframe[column] = series.astype(object)
        elif pd.api.types.is_float_dtype(series) and len(series) and series.notna().all():
            if (series == series.round()).all():
                dataframe[column] = series.astype("int64")
        if dataframe[column].dtype == object:  # labels for some of the values only: "Never", 2.0, "Always"
            numbers = [value for value in dataframe[column] if isinstance(value, float) and not pd.isna(value)]
            if numbers and all(value.is_integer() for value in numbers):
                dataframe[column] = dataframe[column].map(
                    lambda value: int(value) if isinstance(value, float) and not pd.isna(value) else value
                )
    return dataframe


def _read_stats_file(file_path: str) -> pd.DataFrame:
    """Read an SPSS (.sav/.zsav/.por), Stata (.dta) or SAS (.sas7bdat/.xpt) file into a dataframe,
    replacing coded values with their value labels where the file provides them (as jamovi import
    does). Analysis output and metadata beyond the data table are ignored."""
    lower = file_path.lower()
    if lower.endswith((".sav", ".zsav")):
        dataframe, _ = pyreadstat.read_sav(file_path, apply_value_formats=True)
    elif lower.endswith(".por"):
        dataframe, _ = pyreadstat.read_por(file_path, apply_value_formats=True)
    elif lower.endswith(".dta"):
        dataframe, _ = pyreadstat.read_dta(file_path, apply_value_formats=True)
    elif lower.endswith(".sas7bdat"):
        dataframe, _ = pyreadstat.read_sas7bdat(file_path)  # labels would be in a separate catalog file
    elif lower.endswith(".xpt"):
        dataframe, _ = pyreadstat.read_xport(file_path)  # the format has no value labels
    else:
        raise ValueError(f"Unsupported statistics file: {file_path}")
    return _tidy_stats_df(dataframe)


# Open-dialog filters for data files, shared by Home > Open and Replace Data so both offer the same.
_DATA_PATTERNS = "*.omv *.xlsx *.csv *.tsv *.tab *.sav *.zsav *.por *.dta *.sas7bdat *.xpt"
_DATA_TYPE_FILTERS = (
    "Excel (*.xlsx);;CSV / TSV (*.csv *.tsv *.tab);;jamovi (*.omv);;SPSS (*.sav *.zsav *.por);;"
    "Stata (*.dta);;SAS (*.sas7bdat *.xpt);;All files (*)"
)
DATA_FILE_FILTER = f"Data files ({_DATA_PATTERNS});;{_DATA_TYPE_FILTERS}"
OPEN_FILE_SUFFIXES = (".sp", *_DATA_PATTERNS.replace("*", "").split())
OPEN_FILE_FILTER = f"Supported files (*.sp {_DATA_PATTERNS});;StatPrism project (*.sp);;{_DATA_TYPE_FILTERS}"


# Cells that mean "no answer". pandas also counts the word None, which is a real survey answer.
_MISSING_CODES = [
    "",
    "#N/A",
    "#N/A N/A",
    "#NA",
    "-1.#IND",
    "-1.#QNAN",
    "-NaN",
    "-nan",
    "1.#IND",
    "1.#QNAN",
    "<NA>",
    "N/A",
    "NA",
    "NULL",
    "NaN",
    "n/a",
    "nan",
    "null",
]
_MISSING_CELLS = {"na_values": _MISSING_CODES, "keep_default_na": False}


def _read_delimited(file_path, separator):
    """A .csv or .tsv file. When the rows have more values than there are column names, pandas would take the
    first column as row labels and shift the rest; a separator at the end of every row is harmless,
    anything else means the values cannot be matched to the names."""
    dataframe = pd.read_csv(file_path, sep=separator, **_MISSING_CELLS)
    if separator == "," and dataframe.shape[1] == 1 and isinstance(dataframe.index, pd.RangeIndex):
        lines = [dataframe.columns[0], *dataframe.iloc[:, 0].dropna().astype(str)]
        counts = {line.count(";") for line in lines}
        if len(counts) == 1 and counts != {0}:
            raise ValueError(
                "The values are separated by semicolons, not commas. In Excel, use Save As and choose "
                '"Excel Workbook (.xlsx)".'
            )
    if isinstance(dataframe.index, pd.RangeIndex):
        return dataframe
    extra = min(dataframe.index.nlevels, dataframe.shape[1])
    if dataframe.iloc[:, -extra:].notna().any(axis=None):
        raise pd.errors.ParserError("The rows have more values than there are column names in the first line")
    return pd.read_csv(file_path, sep=separator, index_col=False, **_MISSING_CELLS)


def _explain_open_error(file_path, error) -> str:
    """What the user can do about a file that did not load, for the common causes."""
    if isinstance(error, UnicodeDecodeError):
        return (
            "The text is not saved in the UTF-8 encoding. In Excel, use Save As and choose "
            '"CSV UTF-8" or "Excel Workbook (.xlsx)".'
        )
    if isinstance(error, pd.errors.EmptyDataError):
        return "The file is empty: there are no columns in it."
    if isinstance(error, pd.errors.ParserError):
        return f"The rows do not all have the same number of columns. {error}."
    if str(file_path).lower().endswith(".omv") and isinstance(error, (zipfile.BadZipFile, KeyError)):
        return "The file is damaged or not a jamovi file."
    if isinstance(error, pyreadstat.ReadstatError):
        return "The file is damaged or not in the format its name suggests."
    if str(file_path).lower().endswith(".xlsx") and isinstance(error, (ValueError, zipfile.BadZipFile)):
        return "The file is damaged, password-protected, or not an Excel workbook."
    return str(error)


class _DefineColumnsDialog(QtWidgets.QDialog):
    """Collect the columns for a dataset built from scratch: a name and an optional color tag per
    column. Columns start as text; Add Rows, which adds the rows afterwards, makes those numeric that get
    a number pad. `columns` are the (name, color) pairs to start with."""

    def __init__(self, parent=None, columns=()):
        super().__init__(parent)
        self.setWindowTitle("Create empty dataset")
        self.setMinimumWidth(440)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)
        title = QtWidgets.QLabel("Columns of the new dataset")
        set_stylesheet(title, css(font_size=Style.FontSize.regular))
        outer.addWidget(title)
        hint = QtWidgets.QLabel("Press Enter for the next column, or copy a list of names and click Paste list.")
        hint.setWordWrap(True)
        set_stylesheet(hint, css(font_size=Style.FontSize.smallest, color=Style.Color.SecondaryText))
        outer.addWidget(hint)

        self._rows_host = QtWidgets.QWidget()
        self._rows_layout = QtWidgets.QVBoxLayout(self._rows_host)
        self._rows_layout.setContentsMargins(0, 0, 8, 0)
        self._rows_layout.setSpacing(6)
        self._rows_layout.addStretch(1)
        self._scroll = scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._rows_host)
        scroll.setMinimumHeight(220)
        set_stylesheet(scroll, css(border="none"))
        outer.addWidget(scroll, 1)

        self._rows = []
        add_button = flat_button("Add column", self)
        add_button.setIcon(qta.icon("mdi6.plus", color=Style.Color.Text.value))
        paste_button = flat_button("Paste list", self, tooltip="One column per copied line or spreadsheet cell")
        paste_button.setIcon(qta.icon("mdi6.content-paste", color=Style.Color.Text.value))
        cancel, create = flat_button("Cancel", self), flat_button("Create", self, primary=True)
        buttons = QtWidgets.QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(add_button)
        buttons.addWidget(paste_button)
        buttons.addStretch(1)
        for button in (cancel, create):
            button.setMinimumWidth(78)
            buttons.addWidget(button)
        for button in (add_button, paste_button, cancel, create):
            button.setAutoDefault(False)  # Enter in a name field moves on; it must not close the dialog
        add_button.clicked.connect(lambda: self._add_row())
        paste_button.clicked.connect(self._paste_list)
        cancel.clicked.connect(self.reject)
        create.clicked.connect(self.accept)
        outer.addLayout(buttons)

        for name, color in columns or [("", None)]:  # at least one empty row
            self._add_row(name, color)

    def _paste_list(self):
        names = [name.strip() for name in re.split(r"[\t\r\n]+", QGuiApplication.clipboard().text())]
        for entry in [entry for entry in self._rows if not entry["name"].text().strip()]:
            self._remove_row(entry["row"])
        for name in filter(None, names):
            self._add_row(name)
        if not self._rows:
            self._add_row()

    def _next_row(self, row):
        """Enter in a name field: go to the next column, adding one after the last."""
        rows = [entry["row"] for entry in self._rows]
        index = rows.index(row)
        if index + 1 < len(rows):
            self._rows[index + 1]["name"].setFocus()
        elif self._rows[index]["name"].text().strip():
            self._add_row()

    def _add_row(self, name="", color=None):
        row = QtWidgets.QWidget()
        line = QtWidgets.QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(6)
        name_edit = QtWidgets.QLineEdit(row)
        name_edit.setPlaceholderText("Column name")
        name_edit.setText(name)
        style_field(name_edit)
        name_edit.returnPressed.connect(lambda r=row: self._next_row(r))
        color_button = QtWidgets.QPushButton(row)
        color_button.setToolTip("Color tag for this column (optional)")
        remove = flat_button("", row, tooltip="Remove this column")
        remove.setIcon(qta.icon("mdi6.close", color=Style.Color.SecondaryText.value))
        remove.setFixedWidth(28)
        remove.clicked.connect(lambda _c=False, r=row: self._remove_row(r))
        for button in (color_button, remove):
            button.setAutoDefault(False)
        line.addWidget(name_edit, 1)
        line.addWidget(color_button)
        line.addWidget(remove)
        self._rows_layout.insertWidget(self._rows_layout.count() - 1, row)  # above the trailing stretch
        entry = {"row": row, "name": name_edit, "color": color, "button": color_button}
        self._rows.append(entry)
        color_button.clicked.connect(lambda _c=False, e=entry: self._open_color(e))
        style_color_swatch(color_button, color)
        name_edit.setFocus()
        bar = self._scroll.verticalScrollBar()
        QTimer.singleShot(0, self, lambda: bar.setValue(bar.maximum()))

    def _open_color(self, entry):
        def choose(color):
            entry["color"] = color  # hex string, or None for "no color"
            style_color_swatch(entry["button"], color)

        show_color_picker(self, choose, near=entry["button"], dim=False, current=entry["color"])

    def _remove_row(self, row):
        for index, entry in enumerate(self._rows):
            if entry["row"] is row:
                self._rows.pop(index)
                row.deleteLater()
                return

    def columns(self):
        """The defined columns as (unique_name, color) pairs; blank-named rows are dropped. Colour is a
        hex string or None."""
        out = []
        seen = set()
        for entry in self._rows:
            name = entry["name"].text().strip()
            if not name:
                continue
            name = unique_name(name, seen)
            seen.add(name)
            color = entry["color"] if isinstance(entry["color"], str) and entry["color"] else None
            out.append((name, color))
        return out


class RawData(BaseModulePanel):
    def setup_ui(self):
        self.elements = {
            "open": LargeButton(
                label_text="Replace data",
                icon_path="ph.arrows-clockwise",
            ),
            "create": LargeButton(
                label_text="Create empty dataset",
                icon_path="mdi6.table-plus",
            ),
            "add_rows": LargeButton(
                label_text="Add Rows",
                icon_path="mdi6.table-row-plus-after",
            ),
        }
        self.setup(stretch=True, label="Raw Data")

    @log_method
    def configure(self, result_id: int):
        self.configuring = True
        self.result_id = result_id
        self.set_recalculate_button_highlight(RESULTS[result_id].needs_update)
        # The next step for a table that has columns but no rows yet.
        self.elements["add_rows"].widget.setVisible(self._is_empty_table())
        self.configuring = False

    def _is_empty_table(self):
        data = RESULTS[self.result_id].data
        return data is not None and data.n_columns() > 0 and data.n_rows() == 0

    def recalculate(self):
        pass

    def _build_data(self, config: RawDataStudyConfig) -> Data:
        data = Data.initialize_from_dataframe(config.dataframe.copy())
        if data.n_columns() > 0:
            # Apply colour tags read from the source sheet's coloured header cells.
            for name, color in (config.header_colors or {}).items():
                if name in data.column_names():
                    data[name].color = color
            # A mandatory identifier column, always named exactly ID_COLUMN_NAME and typed as ID.
            # If the loaded data already has such a column, rename that existing one out of the way.
            if ID_COLUMN_NAME in data.column_names():
                data.rename_column(ID_COLUMN_NAME, unique_name(ID_COLUMN_NAME, set(data.column_names())))
            index = data.columns[0].data_series.index
            id_series = pd.Series(range(1, len(index) + 1), index=index, name=ID_COLUMN_NAME)
            id_column = DataColumn.initialize_from_series(id_series)
            id_column.column_type = ColumnType.ID
            id_column.is_numeric = False
            data.add_column_first(id_column)
        return data

    @staticmethod
    def _read_header_colors(file_path, sheet_name) -> dict:
        """Read fill colours of the header row (row 1) of an .xlsx sheet, keyed by header text.
        Handles both literal RGB fills and theme-palette fills (the standard Excel colour grid,
        resolved to RGB via the workbook theme + tint). Indexed/auto colours are skipped."""
        if not file_path.lower().endswith(".xlsx"):
            return {}
        try:
            workbook = openpyxl.load_workbook(file_path)
            worksheet = workbook[sheet_name] if sheet_name not in (0, None) else workbook.worksheets[0]
            theme_colors = _parse_theme_colors(getattr(workbook, "loaded_theme", None))
            colors = {}
            for cell in worksheet[1]:
                if cell.value is None:
                    continue
                fill = cell.fill
                if fill is None or fill.patternType != "solid":
                    continue
                hex_color = _resolve_fill_color(fill.fgColor, theme_colors)
                if hex_color:
                    colors[str(cell.value)] = hex_color
            return colors
        except Exception as e:
            logging.warning(f"Could not read header colours from {file_path}: {e}")
            return {}

    @log_method_noarg
    def open_handler(self):
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self.widget,
            "Replace data",
            "",
            DATA_FILE_FILTER,
        )
        if not file_path:
            logging.info("No file selected")
            return
        self.open_file(file_path)

    def _choose_sheet(self, file_path):
        """For a multi-sheet .xlsx, ask which sheet to load. Returns the chosen sheet name,
        0 (first/only sheet, no prompt) for single-sheet or non-Excel files, or False if the
        user cancelled the picker."""
        if not file_path.lower().endswith(".xlsx"):
            return 0
        sheets = pd.ExcelFile(file_path).sheet_names
        if len(sheets) <= 1:
            return 0
        name, ok = QtWidgets.QInputDialog.getItem(self.widget, "Select sheet", "Worksheet:", sheets, 0, False)
        return name if ok else False

    @log_method
    def open_file(self, file_path, before=None, after=None):
        """Read a data file into the current raw data card. `before` and `after` are called around putting
        the data in place, once the file has been read."""
        # Sheet selection happens here (on the main thread, before the worker starts) so every
        # entry point -- "Replace data", first open, and sample load -- gets the same prompt.
        try:
            sheet_name = self._choose_sheet(file_path)
        except Exception as error:  # a damaged or password-protected workbook cannot even be listed
            logging.exception("Could not read the workbook")
            self._open_file_failed(file_path, error)
            return
        if sheet_name is False:  # multi-sheet workbook but the user cancelled the picker
            self._discard_empty_import()
            return

        def main(update):
            logging.info(f"Opening {file_path}")
            update(10)
            lower = file_path.lower()
            if lower.endswith(".csv"):
                dataframe = _read_delimited(file_path, ",")
            elif lower.endswith((".tsv", ".tab")):
                dataframe = _read_delimited(file_path, "\t")
            elif lower.endswith(".xlsx"):
                dataframe = pd.read_excel(file_path, sheet_name=sheet_name, **_MISSING_CELLS)
            elif lower.endswith(".omv"):
                dataframe = _read_jamovi_omv(file_path)
            elif lower.endswith((".sav", ".zsav", ".por", ".dta", ".sas7bdat", ".xpt")):
                dataframe = _read_stats_file(file_path)
            else:
                raise ValueError(f"Unsupported file format: {file_path}")
            if not len(dataframe.columns):
                raise pd.errors.EmptyDataError()
            update(80)
            config = RawDataStudyConfig(
                dataframe=dataframe,
                path=Path(file_path).resolve(),
                timestamp=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
                header_colors=self._read_header_colors(file_path, sheet_name),
            )
            return config

        # Until the data is in place there is nothing for the other panels to act on (creating a study
        # would fail), so the side panel waits for the load.
        self.root_class.settings_panel.set_busy(True)
        card = self.root_class.main_area_panel.raw_data_objects.get(self.result_id)
        if card is not None and RESULTS[self.result_id].data is None:
            card.show_loading(Path(file_path).name)

        def on_done(config):
            self.root_class.settings_panel.set_busy(False)
            if before is not None:
                before()
            self.open_file_on_done(config)
            if after is not None:
                after()

        run_in_separate_thread(
            main,
            progress_bar=self.root_class.settings_panel.progress_bar,
            on_done=on_done,
            on_error=lambda error: self._open_file_failed(file_path, error),
        )

    @log_method
    def _open_file_failed(self, file_path, error):
        """Say why the file did not load. A failed first import leaves no data behind, so return to the
        start screen; a failed Replace keeps the current dataset."""
        self.root_class.settings_panel.set_busy(False)
        self._discard_empty_import()
        QtWidgets.QMessageBox.warning(
            self.root_class,
            "Cannot open file",
            f"{Path(file_path).name} could not be opened.\n\n{_explain_open_error(file_path, error)}",
        )

    def _discard_empty_import(self):
        if self.result_id in RESULTS and RESULTS[self.result_id].data is None:
            self.root_class.main_area_panel.clear_all()
            self.root_class.clear_dirty()
            self.root_class.action_activate_panel_by_index(
                PanelRegistry.HOME_INITIAL.value.settings_stacked_widget_index
            )

    @log_method_noarg
    def create_empty_handler(self):
        """Build a dataset from scratch: ask for the columns (name + optional colour) and install an
        empty table. Rows are then added with Add Rows. While there are none, the columns can be edited."""
        existing = []
        if self._is_empty_table():
            columns = RESULTS[self.result_id].data.columns
            existing = [(c.column_name, c.color) for c in columns if c.column_type != ColumnType.ID]
        dialog = _DefineColumnsDialog(self.widget, existing)
        if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        columns = dialog.columns()
        if not columns:
            return
        frame = {name: pd.Series([], dtype="object") for name, _color in columns}
        header_colors = {name: color for name, color in columns if color}
        config = RawDataStudyConfig(
            dataframe=pd.DataFrame(frame),
            path="",
            timestamp=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
            header_colors=header_colors,
        )
        self.open_file_on_done(config)

    @log_method
    def open_file_on_done(self, config):
        RESULTS[self.result_id].config = config
        RESULTS[self.result_id].data = self._build_data(config)
        DATA_MANAGER.set_raw_data_result_id(self.result_id)
        self.root_class.main_area_panel.refresh_result(self.result_id)
        self.root_class.main_area_panel.cascade_update(self.result_id)
        self.root_class.set_current_file_path(None)
        self.root_class.autosave.mark_raw_changed()  # the snapshot (undo, crash recovery) needs the new table
        self.configure(self.result_id)

    @log_method
    def handler(self, message):
        if message.message_type == MessageType.CLICKED:
            if message.caller_id == "open":
                self.open_handler()
            elif message.caller_id == "create":
                self.create_empty_handler()
            elif message.caller_id == "add_rows":
                PanelRegistry.SELECT_DATA_PROCESSING.value.ui_instance.handler(
                    Message(message_type=MessageType.CLICKED, caller_id="MANUAL_ENTRY")
                )
            return
        super().handler(message)
