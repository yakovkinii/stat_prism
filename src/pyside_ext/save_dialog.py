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


"""The one way to ask where to save a file."""

import os

from PySide6.QtWidgets import QFileDialog, QMessageBox


def ask_save_path(parent, title: str, suggestion: str, file_filter: str, extension: str) -> str:
    """The chosen path, always with `extension` (".sp"), or "" when the user backs out.

    The system dialog asks before it replaces a file, but only about the name as typed. macOS does not add
    a missing extension, so the file that would really be replaced is asked about here."""
    while True:
        path, _ = QFileDialog.getSaveFileName(parent, title, suggestion, file_filter)
        if not path or path.lower().endswith(extension):
            return path
        path += extension
        if not os.path.exists(path):
            return path
        answer = QMessageBox.question(
            parent.window(), title, f"{os.path.basename(path)} already exists. Do you want to replace it?"
        )
        if answer == QMessageBox.StandardButton.Yes:
            return path
        suggestion = path
