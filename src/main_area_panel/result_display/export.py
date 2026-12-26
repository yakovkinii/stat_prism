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


import logging
from pathlib import Path

import pandas as pd
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, PatternFill
from openpyxl.utils import get_column_letter
from PySide6.QtWidgets import QMessageBox

from src.common.constant import hex_to_argb
from src.pyside_ext.save_dialog import ask_save_path

# Content-based column widths (in Excel character units). A comfortable floor so even short
# columns don't feel cramped, a cap so one long free-text cell doesn't blow the sheet out, and a
# little padding on top of the longest cell/header. Width scales with whichever is longer, the
# header or the content, so a column with both short header and short values stays narrow.
_EXCEL_MIN_WIDTH = 12
_EXCEL_MAX_WIDTH = 32
_EXCEL_PADDING = 2


def _without_control_characters(value):
    """Excel files cannot hold control characters, e.g. a vertical tab pasted into an answer."""
    return ILLEGAL_CHARACTERS_RE.sub("", value) if isinstance(value, str) else value


def show_export_error(parent_widget, file_path, error):
    """A failed export must not look like a finished one."""
    logging.error("Export to %s failed: %s", file_path, error)
    reason = (
        "The file is open in another program. Close it and try again."
        if isinstance(error, PermissionError)
        else str(error)
    )
    QMessageBox.warning(parent_widget.window(), "Cannot export", f"{Path(file_path).name} was not saved.\n\n{reason}")


def export_data_to_excel(parent_widget, data):
    """Prompt for a path and write `data` to .xlsx, painting each header cell with its
    column's color tag. Shared by the Raw Data and data-processing result cards."""
    if data is None or data.n_columns() == 0:
        logging.info("No data to export")
        return

    file_path = ask_save_path(parent_widget, "Export to Excel", "", "Excel files (*.xlsx)", ".xlsx")
    if not file_path:
        return

    try:
        df = data.get_dataframe()
        for name in df.columns[df.dtypes == object]:
            df[name] = df[name].map(_without_control_characters)
        with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
            header = [_without_control_characters(name) for name in df.columns]
            df.to_excel(writer, index=False, header=header, sheet_name="Sheet1")
            worksheet = writer.sheets["Sheet1"]
            for col_index, name in enumerate(df.columns, start=1):
                # Header cell (row 1; openpyxl is 1-based): paint its column's color tag and keep the
                # name left-aligned (not centered) so it reads like the data below it.
                header_cell = worksheet.cell(row=1, column=col_index)
                header_cell.alignment = Alignment(horizontal="left")
                # openpyxl takes any text that starts with "=" for a formula; an answer like "=)" is not.
                for row_index, value in enumerate([name, *df[name]], start=1):
                    if isinstance(value, str) and value.startswith("="):
                        worksheet.cell(row=row_index, column=col_index).data_type = "s"
                argb = hex_to_argb(data[name].color)
                if argb:
                    header_cell.fill = PatternFill(fill_type="solid", fgColor=argb)
                # Width = longest of (header, any cell), clamped to [MIN, MAX], plus padding.
                longest = len(str(name))
                for value in df[name]:
                    length = len(str(value)) if value is not None and value == value else 0  # NaN != NaN
                    if length > longest:
                        longest = length
                width = min(_EXCEL_MAX_WIDTH, max(_EXCEL_MIN_WIDTH, longest + _EXCEL_PADDING))
                worksheet.column_dimensions[get_column_letter(col_index)].width = width
    except Exception as e:
        show_export_error(parent_widget, file_path, e)
