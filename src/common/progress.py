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
import traceback
from typing import List

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import QProgressBar

WORKER_COUNT = 0

# Optional callback used to drive the startup splash-screen progress bar.
_splash_callback = None


def set_splash_callback(fn):
    global _splash_callback
    _splash_callback = fn


def report_splash_progress(value, maximum):
    if _splash_callback is not None:
        _splash_callback(value, maximum)


class Worker(QObject):
    progress = Signal(int)
    finished = Signal(object)
    canceled = Signal()
    error = Signal(str)  # emits traceback string to be logged in main thread

    def __init__(self, func):
        super().__init__()
        self.func = func
        self._running = True
        self.exception = None  # what stopped the run, for a user-facing message

    def stop(self):
        self._running = False

    def run(self):
        def update_progress(value: int):
            self.progress.emit(value)
            if not self._running:
                raise Exception("Cancelled")

        try:  # the worker runs arbitrary user analysis; any failure is reported, not raised
            result = self.func(update_progress)
        except Exception as exc:
            self.exception = exc
            self.canceled.emit()
            tb = traceback.format_exc()
            try:  # emitting can fail if the receiver's thread is already gone; log as a last resort
                self.error.emit(tb)
            except Exception:
                logging.error(tb)
            return
        self.finished.emit(result)


def run_in_separate_thread(
    func, progress_bar: QProgressBar, steps=100, on_done=None, cancel_button=None, on_error=None
):
    global WORKER_COUNT
    WORKER_COUNT += 1

    progress_bar.setRange(0, steps)
    progress_bar.setValue(0)
    progress_bar.setTextVisible(False)
    progress_bar.show()

    thread = QThread()
    # macOS gives threads only 512 KB, too little for the numeric libraries.
    thread.setStackSize(16 * 1024 * 1024)
    worker = Worker(func)
    worker.moveToThread(thread)

    worker.error.connect(lambda msg: logging.error(msg))

    progress_bar._thread = thread
    progress_bar._worker = worker

    worker.progress.connect(progress_bar.setValue)

    def cleanup():
        global WORKER_COUNT
        thread.quit()
        thread.wait()
        progress_bar.hide()
        if cancel_button:
            cancel_button.setEnabled(False)
            cancel_button.clicked.disconnect(worker.stop)

        # cleanup can run from both finished and canceled paths; the attrs may already be gone.
        if hasattr(progress_bar, "_thread"):
            delattr(progress_bar, "_thread")
        if hasattr(progress_bar, "_worker"):
            delattr(progress_bar, "_worker")

        WORKER_COUNT -= 1

    def handle_finished(result):
        progress_bar.setValue(steps)
        cleanup()
        if on_done:
            on_done(result)

    worker.finished.connect(handle_finished)

    def handle_canceled():
        cleanup()
        if on_error is not None:
            on_error(worker.exception)

    worker.canceled.connect(handle_canceled)

    if cancel_button:
        cancel_button.setEnabled(True)
        cancel_button.clicked.connect(worker.stop)

    thread.started.connect(worker.run)
    thread.start()


def with_progress(elements: List, progress_bar: QProgressBar):
    progress_bar.show()
    progress_bar.setRange(0, len(elements))
    for i, element in enumerate(elements):
        progress_bar.setValue(i + 1)
        yield element
    progress_bar.setValue(len(elements))
    progress_bar.hide()
