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

# Nuitka build configuration. Build with:
#   python -m nuitka launcher.py
#
# nuitka-project-set: APP_VERSION = __import__("src.about", fromlist=["version"]).version
# nuitka-project-if: {OS} == "Darwin":
#    nuitka-project: --mode=app
# nuitka-project-if: {OS} != "Darwin":
#    nuitka-project: --mode=standalone
# nuitka-project: --output-dir={MAIN_DIRECTORY}/build/nuitka
# nuitka-project: --remove-output
# nuitka-project: --python-flag=unbuffered
# nuitka-project: --enable-plugin=pyside6
# nuitka-project: --enable-plugin=matplotlib
# nuitka-project: --include-package=src
# nuitka-project: --include-module=main
# nuitka-project: --include-module=resources_rc
# nuitka-project: --include-package=qtawesome
# nuitka-project: --include-package-data=qtawesome
# nuitka-project: --include-package-data=matplotlib
# nuitka-project: --include-package-data=pandas
# nuitka-project: --include-package-data=openpyxl
# nuitka-project: --include-package=pyreadstat
# nuitka-project: --include-package-data=pyreadstat
# nuitka-project: --include-package-data=pyarrow
# nuitka-project: --include-package-data=sklearn
# nuitka-project: --include-package-data=scipy
# nuitka-project: --include-package-data=statsmodels
# nuitka-project: --include-package-data=pingouin
# nuitka-project: --include-package-data=scikit_posthocs
# nuitka-project: --include-package-data=factor_analyzer
# nuitka-project: --include-package=semopy
# nuitka-project: --include-package-data=semopy
# nuitka-project: --include-package=sympy
# nuitka-project: --include-package-data=sympy
# Exclude every package's test/benchmark subpackages. sympy's in particular ship huge
# auto-generated modules (sympy.polys.tests.test_rootoftools, sympy.polys.benchmarks.bench_solvers)
# whose .c files exhaust the MSVC compiler heap (fatal error C1060/C1002). None are needed at
# runtime, and skipping them also shrinks the build. --nofollow-import-to overrides the
# --include-package above for the matched modules.
# nuitka-project: --nofollow-import-to=*.tests
# nuitka-project: --nofollow-import-to=*.benchmarks
# nuitka-project: --nofollow-import-to=sympy.testing
# nuitka-project-if: {OS} == "Windows":
#    nuitka-project: --windows-console-mode=disable
#    nuitka-project: --output-filename=StatPrism.exe
#    nuitka-project: --windows-icon-from-ico={MAIN_DIRECTORY}/resources/icon.ico
#    nuitka-project: --product-name=StatPrism
#    nuitka-project: --file-description=StatPrism
#    nuitka-project: --file-version={APP_VERSION}
#    nuitka-project: --product-version={APP_VERSION}
# nuitka-project-if: {OS} == "Darwin":
#    nuitka-project: --macos-app-name=StatPrism
#    nuitka-project: --macos-signed-app-name=com.yakovkinii.statprism
#    nuitka-project: --macos-app-icon={MAIN_DIRECTORY}/resources/icon.png
#    nuitka-project: --macos-app-version={APP_VERSION}
#    nuitka-project: --product-name=StatPrism
#    nuitka-project: --product-version={APP_VERSION}


def _setup_logging(level=None):
    """Send logs to a single file that is overwritten on each launch (the packaged app runs with
    no console, so a file is the only place logs can go). On Windows/Linux the file sits next to the
    executable (handy for portable use), falling back to the per-user data directory if that is
    read-only (e.g. an install under Program Files). On macOS it goes straight to the Apple-standard
    ~/Library/Logs/StatPrism, because an app must never write inside its own .app bundle. A coloured
    console handler is added only when a real stderr exists (source runs / console builds)."""
    import logging
    import sys
    from pathlib import Path

    from src.common.paths import user_data_dir, user_log_dir

    if level is None:
        level = logging.INFO

    base = Path(sys.executable).resolve().parent if "__compiled__" in globals() else Path.cwd()
    formatter = logging.Formatter("%(asctime)s %(levelname).4s %(name)s: %(message)s", "%H:%M:%S")
    root = logging.getLogger()
    root.setLevel(level)

    if sys.platform == "darwin":
        candidates = (user_log_dir() / "statprism.log", user_data_dir() / "statprism.log")
    else:
        candidates = (base / "statprism.log", user_data_dir() / "statprism.log")
    for path in candidates:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(path, mode="w", encoding="utf-8")  # truncate each launch
            file_handler.setFormatter(formatter)
            root.addHandler(file_handler)
            break
        except Exception:
            continue

    # Console logging only where there is a console to print to.
    if sys.stderr is not None:
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        root.addHandler(stream_handler)


if __name__ == "__main__":
    import time

    time0 = time.time()

    import sys

    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import QApplication, QSplashScreen

    import resources_rc

    _ = resources_rc

    import os

    # Qt-free, so it is safe to import before the QApplication exists.
    from src.common.ui_theme import IS_DARK_THEME

    if sys.platform == "win32":
        # Match the window chrome (title bar) to the active UI theme. Must be set before the
        # QApplication is constructed.
        os.environ.setdefault("QT_QPA_PLATFORM", f"windows:darkmode={'2' if IS_DARK_THEME else '0'}")

    if sys.platform == "darwin":
        # macOS counts 72 points per inch and Windows 96, so all text would be a quarter smaller than the
        # layout is made for. The font DPI only replaces the screen's own when the DPI scaling is off;
        # sharp text on Retina displays and the UI scale below do not depend on it.
        os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
        os.environ.setdefault("QT_FONT_DPI", "96")

    # User UI zoom: scales the whole interface (fonts and all widget sizes) on top of the system's own
    # display scaling. Applied via QT_SCALE_FACTOR, which must be set before the QApplication exists.
    from src.common.config import read_ui_scale

    _ui_scale = read_ui_scale()
    if abs(_ui_scale - 1.0) > 1e-3:
        os.environ.setdefault("QT_SCALE_FACTOR", f"{_ui_scale:g}")

    app = QApplication(sys.argv)

    # macOS delivers a double-clicked .sp as a QFileOpenEvent (not on argv). Install an event filter
    # before the window exists so an event fired during launch is not lost; the path is opened once
    # the window is ready (see _startup below) or routed straight to it while the app is running.
    from PySide6.QtCore import QEvent, QObject

    class _FileOpenRouter(QObject):
        def __init__(self):
            super().__init__()
            self.pending_path = None
            self.handler = None

        def eventFilter(self, obj, event):
            if event.type() == QEvent.Type.FileOpen:
                path = event.file()
                if path:
                    if self.handler is not None:
                        self.handler(path)
                    else:
                        self.pending_path = path
                return True
            return super().eventFilter(obj, event)

    file_open_router = _FileOpenRouter()
    app.installEventFilter(file_open_router)

    pixmap = QPixmap(":/mat/resources/splash.png")

    from PySide6.QtGui import QColor, QFont, QPainter

    from src.about import version

    version_painter = QPainter(pixmap)
    version_painter.setPen(QColor("#eedd88"))
    version_font = QFont()
    version_font.setPointSize(20)
    version_painter.setFont(version_font)
    version_painter.drawText(90, 257, f"v{version}")
    version_painter.end()

    splash = QSplashScreen(pixmap)
    splash.show()

    # Loading line drawn along the bottom of the splash; extended after each
    # import in src/ui_main.py finishes (see report_splash_progress).
    from PySide6.QtGui import QColor, QPainter

    from src.common.progress import set_splash_callback

    def _update_splash_progress(value, maximum):
        fraction = value / max(maximum, 1)
        frame = pixmap.copy()
        painter = QPainter(frame)
        painter.fillRect(40, frame.height() - 24, int((frame.width() - 80) * fraction), 2, QColor("#eedd88"))
        painter.end()
        splash.setPixmap(frame)
        app.processEvents()

    set_splash_callback(_update_splash_progress)
    app.processEvents()

    # ================= Set Global Styles =================
    from src.pyside_ext.app_style import apply_app_style

    apply_app_style(app)
    import logging

    _setup_logging(logging.INFO)
    from src.about import version

    logging.info(f"Version: {version}")

    # Stdlib helpers used by the crash hook below. Kept module-level; `traceback` is imported as
    # `tb` because the hook's own `traceback` parameter would otherwise shadow the module.
    import shutil
    import traceback as tb
    from datetime import datetime
    from pathlib import Path

    # Back up the reference to the exceptionhook
    sys._excepthook = sys.excepthook
    main_win = None

    def my_exception_hook(exctype, value, traceback):
        global win_main

        logging.error("".join(tb.format_exception(exctype, value, traceback)))

        # Best-effort: capture the very latest state so the crash-recovery prompt on the next start
        # restores work done since the last autosave tick.
        if main_win is not None:
            try:
                main_win.autosave.perform_autosave()
            except Exception:
                pass

        # Preserve this run's log under a unique name: the main log is truncated on every launch, so
        # without this the crash log would be overwritten the next time StatPrism starts.
        try:
            for handler in logging.getLogger().handlers:
                if isinstance(handler, logging.FileHandler):
                    handler.flush()
                    log_path = Path(handler.baseFilename)
                    crash_path = log_path.with_name(f"statprism-crash-{datetime.now():%Y%m%d-%H%M%S}.log")
                    shutil.copyfile(log_path, crash_path)
                    logging.error("Crash log saved to %s", crash_path)
                    break
        except Exception:
            pass

        # Call the normal Exception hook after
        sys._excepthook(exctype, value, traceback)

        # if main_win is not None:
        #     logging.info("Recovering the project after crash ...")
        #     if main_win.current_file_path is not None:
        #         main_win.current_file_path += ".recovered.sp"
        #     else:
        #         import os
        #
        #         main_win.current_file_path = os.path.abspath("recovered.sp")
        #
        #     logging.debug("Saving recovered project to:")
        #     logging.debug(main_win.current_file_path)
        #
        #     from src.side_area_panel.registry import PanelRegistry
        #
        #     PanelRegistry.HOME.ui_instance.save_handler()
        #
        #     logging.error(
        #         f"StatPrism crashed, but the project was recovered and saved to: {main_win.current_file_path}"
        #     )
        #
        #     from PySide6.QtWidgets import QMessageBox
        #
        #     msg = QMessageBox()
        #     msg.setIcon(QMessageBox.Icon.Critical)
        #     msg.setText(f"StatPrism crashed. The project was recovered and saved to:\n{main_win.current_file_path}")
        #     msg.setWindowTitle("Oops... StatPrism crashed")
        #     msg.setDetailedText("\n".join(tb.format_exception(exctype, value, traceback)))
        #
        #     msg.setStandardButtons(QMessageBox.StandardButton.Ignore | QMessageBox.StandardButton.Abort)
        #     msg.setDefaultButton(QMessageBox.StandardButton.Ignore)
        #     ret = msg.exec()
        #     if ret == QMessageBox.StandardButton.Ignore:
        #         logging.warning("Ignoring the crash")
        #         return

        sys.exit(1)

    # Set the exception hook to our wrapping function
    sys.excepthook = my_exception_hook

    # Set app id for windows taskbar (windll exists only on Windows; skip elsewhere)
    if sys.platform == "win32":
        import ctypes

        from src.about import version

        myappid = f"stat_prism_{version}"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)

    # Load all modules
    logging.info("Loading all modules")
    from main import load_all

    main_win = load_all()

    # Show window after loading
    from PySide6.QtCore import QTimer

    delta_time = time.time() - time0
    logging.info(f"Time to load: {delta_time} seconds")
    splash_time = int(max(10.0, 1500 - delta_time * 1000))

    def _startup():
        # Windows passes the associated file on argv; macOS via the QFileOpenEvent captured above.
        # (Older macOS versions add a process number to argv, "-psn_0_12345", which is not a file.)
        argv_path = next((arg for arg in sys.argv[1:] if not arg.startswith("-psn_")), None)
        initial_path = argv_path or file_open_router.pending_path
        file_open_router.pending_path = None
        main_win.init_web_view_and_show_maximized(file_path=initial_path)
        # From now on a Finder double-click (macOS) opens in this running instance.
        file_open_router.handler = main_win.open_project_path
        if file_open_router.pending_path and not initial_path:
            queued = file_open_router.pending_path
            file_open_router.pending_path = None
            main_win.open_project_path(queued)

    QTimer.singleShot(splash_time, splash.close)
    QTimer.singleShot(splash_time, _startup)
    app.exec()
