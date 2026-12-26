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
from PySide6.QtWidgets import QProgressDialog

from src.common.translations import t


class ComputationCancelled(Exception):
    """Raised inside a study's compute when the user cancels the run via the progress dialog.
    The runner catches it, leaves the previous result in place, and marks the card stale."""


class CancelableRun:
    """Context manager around a main_function call that makes a long computation cancellable.

    Computations run synchronously on the GUI thread, so a frozen UI cannot normally register a
    button click. This drives the inline settings-panel progress bar AND a modal Cancel dialog; the
    dialog's ``setValue`` pumps its own events on every ``update()`` call, which (a) keeps the Cancel
    button responsive and (b) forces the bar/dialog to actually repaint on platforms (notably macOS)
    where a bare ``repaint()`` on a blocked thread never reaches the window server. The dialog only
    becomes visible after ``min_duration_ms`` (QProgressDialog.minimumDuration), so quick studies
    never flash it. Being window-modal while shown, it also blocks reentrant recalculation. A study
    that never calls ``update()`` during its heavy step simply shows no dialog and cannot be
    cancelled mid-step -- cancellation works wherever the compute reports progress.
    """

    def __init__(self, progress_bar, parent, label=None, min_duration_ms=700):
        self.progress_bar = progress_bar
        self.parent = parent
        self.label = label if label is not None else t("common.computing")
        self.min_duration_ms = min_duration_ms
        self.dialog = None

    def __enter__(self):
        if self.progress_bar is not None:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_bar.show()
            self.progress_bar.repaint()
        self.dialog = QProgressDialog(self.label, t("common.cancel"), 0, 100, self.parent)
        self.dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self.dialog.setMinimumDuration(self.min_duration_ms)
        self.dialog.setAutoClose(False)
        self.dialog.setAutoReset(False)
        self.dialog.setValue(0)
        return self.update

    def update(self, value):
        clamped = max(0, min(100, int(value)))
        if self.progress_bar is not None:
            self.progress_bar.setValue(clamped)
            self.progress_bar.repaint()
        if self.dialog is not None:
            # setValue pumps the dialog's events (so Cancel registers) and shows it once
            # minimumDuration has elapsed. Hold at 99 until truly done so it is not auto-dismissed.
            self.dialog.setValue(clamped if clamped < 100 else 99)
            if self.dialog.wasCanceled():
                raise ComputationCancelled()

    def __exit__(self, exc_type, exc, tb):
        if self.dialog is not None:
            self.dialog.reset()
            self.dialog.deleteLater()
            self.dialog = None
        if self.progress_bar is not None:
            self.progress_bar.hide()
        return False
