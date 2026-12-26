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
# isort: skip_file
# flake8: noqa: E402
# Imports are deliberately interleaved with splash-progress ticks: each tick
# extends the loading line on the splash screen once that (often heavy) import
# has finished. Keep them in order -- do not let isort reorder this file.


import logging
import os

from src.common.progress import report_splash_progress as _tick

_TICKS = 14

from PySide6 import QtWidgets
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QFocusEvent

_tick(1, _TICKS)
_tick(2, _TICKS)
from PySide6.QtWidgets import QApplication, QStackedWidget, QWidget

_tick(3, _TICKS)
from src.about import version

_tick(4, _TICKS)
from src.common.decorators import log_method, log_method_noarg

_tick(5, _TICKS)
from src.common.ui_constructor import icon

_tick(6, _TICKS)
from src.main_area_panel.ui_main_area import MainAreaClass

_tick(7, _TICKS)
from src.pyside_ext.controls import EscapeClosesMixin
from src.pyside_ext.elements.utility.layout_helpers import add_widget

_tick(8, _TICKS)
from src.pyside_ext.layout import HBoxLayout, VBoxLayout

_tick(9, _TICKS)
from src.pyside_ext.markup import css

_tick(10, _TICKS)
from src.pyside_ext.styling import Style

_tick(11, _TICKS)
from src.pyside_ext.unique_qss import set_stylesheet

_tick(12, _TICKS)
from src.side_area_panel.blueprint.registry import PanelRegistry

_tick(13, _TICKS)
from src.side_area_panel.ui_settings import SettingsPanelClass

_tick(14, _TICKS)

from src.savefile.autosave import AutoSaveManager
from src.side_area_panel.modules.raw_data.raw_data_ui import OPEN_FILE_SUFFIXES


class MainWindowClass(QtWidgets.QMainWindow):
    """
    Root class and root widget
    """

    def __init__(self):
        super().__init__()

        # Special
        self.current_file_path = None
        # Dirty = there are changes since the last save / load. Drives the unsaved-changes
        # prompt on New / Open / window close.
        self.dirty = False

        # Crash-recovery autosave (a single rolling snapshot in the app-data folder). Created before
        # any panel so an early mark_dirty always has it; its timers start here, and the recovery
        # prompt for a previous crash is offered on first show.
        self.autosave = AutoSaveManager(self)

        # Setup
        self.widget = self  # split class and widget for clarity
        self.setWindowTitle(f"StatPrism v{version}")

        # Definitions
        self.central_widget = QtWidgets.QWidget(self.widget)
        self.central_widget_layout = HBoxLayout(self.central_widget)

        self.splitter = QtWidgets.QSplitter(self.central_widget)
        # self.tab_widget = main_tab_widget(self.splitter)

        self.stacked_widget = QStackedWidget(self.central_widget)
        self.main_area_panel: MainAreaClass = MainAreaClass(
            parent_widget=self.stacked_widget, parent_class=self.widget, root_class=self
        )
        self.stacked_widget.addWidget(self.main_area_panel.widget)

        self.main_area_display_widget, self.main_area_display_widget_layout = add_widget(
            parent=self.stacked_widget,
            inner_layout_class=VBoxLayout,
            css=css(background_color=Style.Color.Background),
        )
        self.stacked_widget.addWidget(self.main_area_display_widget)

        self.settings_panel: SettingsPanelClass = SettingsPanelClass(
            parent_widget=self.central_widget, parent_class=self.widget, root_class=self
        )

        # Relations
        self.widget.setCentralWidget(self.central_widget)
        self.central_widget.setLayout(self.central_widget_layout)
        self.central_widget_layout.addWidget(self.splitter)

        self.splitter.addWidget(self.stacked_widget)
        self.splitter.addWidget(self.settings_panel.widget)
        # increase size of splitter handle
        self.splitter.setHandleWidth(6)
        self.splitter.setSizes([1, 1])

        set_stylesheet(
            self.splitter,
            css(
                "#id::handle",
                background_color=Style.Color.BackgroundElevated,
                border_left=f"1px solid {Style.Color.BorderElevated}",
            ),
        )

        # Misc
        self.setWindowIcon(icon(":/mat/resources/icon_small.ico"))

        self._setup_shortcuts()
        self.setAcceptDrops(True)

    def _dropped_file(self, event):
        """The path when exactly one file that can be opened is dragged, else None."""
        urls = event.mimeData().urls()
        if len(urls) != 1 or self.settings_panel.is_busy() or self.popup_is_open():
            return None
        path = urls[0].toLocalFile()
        return path if path.lower().endswith(OPEN_FILE_SUFFIXES) else None

    def dragEnterEvent(self, event):
        if self._dropped_file(event) is not None:
            self.main_area_panel.start_view.set_drop_active(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self.main_area_panel.start_view.set_drop_active(False)

    def dropEvent(self, event):
        self.main_area_panel.start_view.set_drop_active(False)
        path = self._dropped_file(event)
        event.acceptProposedAction()
        # After the drop is finished: opening can ask about unsaved changes, and the program the file
        # was dragged from would hang until that is answered.
        QTimer.singleShot(0, lambda: self.open_project_path(path))

    def popup_is_open(self):
        return any(
            isinstance(widget, EscapeClosesMixin) and widget.isVisible() for widget in self.findChildren(QWidget)
        )

    def unless_popup(self, action):
        """A shortcut that replaces or rebuilds studies: ignored while a popup edits one of them."""
        return lambda: None if self.popup_is_open() else action()

    def commit_typing(self):
        """Finish an edit in the field that has the focus: fields store their text when they lose it."""
        field = self.focusWidget()
        if field is None:
            return
        if not field.hasFocus():  # the window is in the background, so clearing the focus sends no event
            QApplication.sendEvent(field, QFocusEvent(QEvent.Type.FocusOut, Qt.FocusReason.OtherFocusReason))
        field.clearFocus()

    def _setup_shortcuts(self):
        """Global keyboard shortcuts: Ctrl+S save, Ctrl+Shift+S save-as, Ctrl+O open.
        These drive the same handlers as the Home / Home-initial buttons."""
        from PySide6.QtGui import QKeySequence, QShortcut

        home = PanelRegistry.HOME.ui_instance
        home_initial = PanelRegistry.HOME_INITIAL.ui_instance

        QShortcut(QKeySequence.StandardKey.Save, self, activated=lambda: home.save_handler())
        QShortcut(QKeySequence.StandardKey.SaveAs, self, activated=lambda: home.save_as_handler())
        QShortcut(QKeySequence.StandardKey.Open, self, activated=self.unless_popup(lambda: home_initial.open_handler()))
        # Ctrl+Z / Ctrl+Y: session-level undo/redo over the autosave snapshots. A focused text field
        # claims these first via ShortcutOverride, so in-field text editing keeps its own undo.
        QShortcut(QKeySequence.StandardKey.Undo, self, activated=self.unless_popup(lambda: self.autosave.undo()))
        QShortcut(QKeySequence.StandardKey.Redo, self, activated=self.unless_popup(lambda: self.autosave.redo()))
        # Ctrl+R: recalculate every study (same as File ▸ Recalculate All).
        QShortcut(
            QKeySequence("Ctrl+R"), self, activated=self.unless_popup(lambda: self.main_area_panel.recompute_all())
        )
        # Ctrl+D: collapse all result cards.
        QShortcut(QKeySequence("Ctrl+D"), self, activated=lambda: self.main_area_panel.collapse_all())
        # Escape: deselect the active study (clear the main-area focus, back to the Home panel).
        QShortcut(QKeySequence("Escape"), self, activated=lambda: self.main_area_panel.activate_result(None, None))

    @log_method_noarg
    def activate_main_area_display(self):
        self.stacked_widget.setCurrentIndex(1)

    @log_method_noarg
    def activate_main_area_panel(self):
        self.stacked_widget.setCurrentIndex(0)

    @log_method_noarg
    def clean_up_main_area_display(self):
        for i in reversed(range(self.main_area_display_widget_layout.count())):
            widget_to_remove = self.main_area_display_widget_layout.itemAt(i).widget()
            if widget_to_remove is not None:
                self.main_area_display_widget_layout.removeWidget(widget_to_remove)
                widget_to_remove.deleteLater()
            else:
                self.main_area_display_widget_layout.removeItem(self.main_area_display_widget_layout.itemAt(i))

    @log_method
    def set_widget_in_main_area_display(self, widget: QWidget):
        self.clean_up_main_area_display()
        self.main_area_display_widget_layout.addWidget(widget)
        self.main_area_display_widget_layout.addStretch()

    def _apply_dark_titlebar(self):
        """Windows: match the native title bar (min/max/close buttons) to the active UI theme.
        Qt's darkmode hint does not reliably do this on Windows 10, so set the DWM attribute
        on the window's HWND directly (must be called after the window has a native handle)."""
        import sys

        if sys.platform != "win32":
            return
        try:
            import ctypes
            from ctypes import wintypes

            from src.common.ui_theme import IS_DARK_THEME

            hwnd = wintypes.HWND(int(self.winId()))
            enabled = ctypes.c_int(1 if IS_DARK_THEME else 0)
            # DWMWA_USE_IMMERSIVE_DARK_MODE: 20 on Win10 build >= 18985 / Win11, 19 on older
            # builds. Try both; the inapplicable one just returns a non-zero error and is ignored.
            for attribute in (20, 19):
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, ctypes.c_int(attribute), ctypes.byref(enabled), ctypes.sizeof(enabled)
                )
            # Force the non-client area (title bar) to recompute so the dark frame is applied
            # immediately, rather than only after the first manual resize.
            # SWP_NOSIZE|NOMOVE|NOZORDER|NOACTIVATE|FRAMECHANGE = 0x0037
            ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0037)
        except Exception:
            pass

    def init_web_view_and_show_maximized(self, file_path=None):
        # Apply the dark title bar *before* the first show so the frame is created dark
        # (setting it only after show leaves it light until a manual resize).
        self._apply_dark_titlebar()
        self.showMaximized()

        # Opened via command line / file association (double-click an .sp). On Windows the path
        # comes from the launcher's sys.argv[1]; on macOS it comes from a QFileOpenEvent routed here
        # at startup. At startup the session is empty, so no unsaved-changes prompt is needed.
        # The work of a session that crashed goes first: it would otherwise be forgotten.
        if self._recover_crashed_session(file_path):
            return
        if file_path is not None:
            self._open_path_no_confirm(file_path)

    def _open_path_no_confirm(self, file_path):
        """Load a project/data file, resolving it to an absolute path first (the process's working
        directory may differ from the file's). No unsaved-changes guard -- callers handle that."""
        from PySide6 import QtWidgets

        from src.savefile.versioning import IncompatibleProjectError

        file_path = os.path.abspath(file_path)
        try:
            PanelRegistry.HOME_INITIAL.ui_instance.load_file(file_path)
        except IncompatibleProjectError as error:
            QtWidgets.QMessageBox.warning(self, "Cannot open project", str(error))

    def open_project_path(self, file_path):
        """Open a file chosen outside the app while it is already running -- a macOS file-open event
        (double-click an .sp in Finder). Guards unsaved changes first, then loads. Waits for a file that
        is still loading, whose data would otherwise end up in the newly opened project, and for an open
        popup or question."""
        if self.settings_panel.is_busy() or self.popup_is_open() or QApplication.activeModalWidget() is not None:
            QTimer.singleShot(200, lambda: self.open_project_path(file_path))
            return
        if not self.confirm_discard_if_dirty():
            return
        self._open_path_no_confirm(file_path)

    def _recover_crashed_session(self, file_path=None) -> bool:
        """After a crash the previous session's autosave snapshot survives; offer to restore it. True if it
        was restored; the file the program was started with (if any) is then left alone."""
        directory = self.autosave.crashed_session()
        if directory is None:
            return False
        box = QtWidgets.QMessageBox(self)
        box.setIcon(QtWidgets.QMessageBox.Icon.Question)
        box.setWindowTitle("Recover session")
        box.setText("StatPrism didn't close properly last time. Restore your last session?")
        if file_path is not None:
            box.setInformativeText(f"If you restore it, {os.path.basename(file_path)} is not opened now.")
        restore_button = box.addButton("Restore", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Discard", QtWidgets.QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(restore_button)
        box.exec()
        if box.clickedButton() is restore_button:
            try:
                PanelRegistry.HOME_INITIAL.ui_instance.recover_autosave(directory)
                if self.autosave.has_snapshot():  # the restored session has a copy of its own by now
                    self.autosave.discard_session(directory)
                return True
            except Exception:
                logging.exception("Autosave recovery failed")
                QtWidgets.QMessageBox.warning(self, "Recover session", "Could not restore the last session.")
        # Declined or failed: drop the stale snapshot so it is not offered again next start.
        self.autosave.discard_session(directory)
        return False

    def mark_dirty(self):
        self.dirty = True
        self.autosave.notify_changed()

    def clear_dirty(self):
        self.dirty = False

    def confirm_discard_if_dirty(self) -> bool:
        """Return True if it's safe to proceed (the session was saved or the user chose to
        discard); False to abort. When there are unsaved changes, offer Save / Don't Save /
        Cancel. Choosing Save writes the project (opening Save As when there is no file yet);
        if the user backs out of the Save As dialog, the prompt is shown again."""
        self.commit_typing()
        if not self.dirty:
            return True

        while True:
            box = QtWidgets.QMessageBox(self)
            box.setIcon(QtWidgets.QMessageBox.Icon.Warning)
            box.setWindowTitle("Unsaved changes")
            box.setText("You have unsaved changes. Do you want to save them?")
            save_button = box.addButton(QtWidgets.QMessageBox.StandardButton.Save)
            dont_save_button = box.addButton(QtWidgets.QMessageBox.StandardButton.Discard)
            cancel_button = box.addButton(QtWidgets.QMessageBox.StandardButton.Cancel)
            dont_save_button.setText("Don't Save")
            box.setDefaultButton(save_button)
            box.exec()

            clicked = box.clickedButton()
            if clicked is cancel_button:
                return False
            if clicked is dont_save_button:
                return True
            # Save: proceed only if the project was actually written; otherwise (Save As
            # cancelled) loop back and show the prompt again.
            if PanelRegistry.HOME.ui_instance.save_handler():
                return True

    def closeEvent(self, event):
        if self.confirm_discard_if_dirty():
            # A clean exit: stop autosave and drop the snapshot, so the next start does not mistake
            # it for a crash.
            self.autosave.stop()
            self.autosave.clear_files()
            event.accept()
        else:
            event.ignore()

    def set_current_file_path(self, file_path):
        self.current_file_path = file_path
        if file_path is None:
            self.setWindowTitle(f"StatPrism v{version}")
        else:
            self.setWindowTitle(f"StatPrism v{version}: {file_path}")
        self.autosave.source_path_changed()

    @log_method
    def action_activate_column_panel(self, column_index):
        if (self.settings_panel.stacked_widget.currentIndex == PanelRegistry.COLUMN.settings_stacked_widget_index) and (
            PanelRegistry.COLUMN.ui_instance.column_index == column_index
        ):
            return
        logging.info("configuring column panel")
        self.settings_panel.stacked_widget.setCurrentIndex(PanelRegistry.COLUMN.settings_stacked_widget_index)
        PanelRegistry.COLUMN.ui_instance.configure(column_index)

    @log_method
    def action_current_column_begin_edit_title(self):
        PanelRegistry.COLUMN.ui_instance.begin_edit_title()

    @log_method_noarg
    def action_activate_home_panel(self):
        self.settings_panel.stacked_widget.setCurrentIndex(PanelRegistry.HOME.settings_stacked_widget_index)

    @log_method
    def action_activate_panel_by_index(self, index):
        if index is not None:
            self.settings_panel.stacked_widget.setCurrentIndex(index)

    @log_method
    def action_activate_columns_panel(self, column_indexes):
        if (
            self.settings_panel.stacked_widget.currentIndex == PanelRegistry.COLUMNS.settings_stacked_widget_index
        ) and (PanelRegistry.COLUMNS.ui_instance.column_indexes == column_indexes):
            return

        self.settings_panel.stacked_widget.setCurrentIndex(PanelRegistry.COLUMNS.settings_stacked_widget_index)
        PanelRegistry.COLUMNS.ui_instance.configure(column_indexes)
