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


import json
import logging
import os
import tempfile
import zipfile

import pandas as pd
from PySide6 import QtWidgets

from src.about import version
from src.common.config import add_recent_file
from src.common.decorators import log_method, log_method_noarg
from src.common.languages import LANGUAGE, Languages
from src.common.messages import MessageType
from src.common.theme import THEME, Themes
from src.data.data_manager import DATA_MANAGER
from src.pyside_ext.elements.button_large import LargeButton
from src.savefile.json_store import adopt_computed_result, load_project_json, reapply_element_settings
from src.savefile.versioning import IncompatibleProjectError, check_openable, needs_migration
from src.side_area_panel.blueprint.registry import PanelRegistry
from src.side_area_panel.modules.common.result.registry import RESULTS, get_unique_result_id
from src.side_area_panel.modules.raw_data.raw_data_ui import OPEN_FILE_FILTER
from src.side_area_panel.modules.registry import ModuleRegistry, ModuleType
from src.side_area_panel.panels.base import BasePanel


class HomeInitial(BasePanel):
    def setup_ui(self):
        self.elements = {
            "open": LargeButton(
                label_text="Open",
                icon_path="msc.folder-opened",
            ),
            "new": LargeButton(
                label_text="Blank project",
                icon_path="msc.new-file",
            ),
            "about": LargeButton(
                label_text="About",
                icon_path="ri.questionnaire-line",
            ),
        }

        self.setup(stretch=True, navigation_elements=False)

    @log_method_noarg
    def open_handler(self):
        if self.root_class.settings_panel.is_busy():  # a file is still loading (Ctrl+O gets here directly)
            return
        if not self.root_class.confirm_discard_if_dirty():
            return
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self.widget,
            "Open File",
            "",
            OPEN_FILE_FILTER,
        )

        if not file_path:
            logging.info("No file selected")
            return

        try:
            self.load_file(file_path)
        except IncompatibleProjectError as error:
            QtWidgets.QMessageBox.warning(self.widget, "Cannot open project", str(error))

    @log_method_noarg
    def new_blank_project_handler(self):
        """Start a blank project, as an alternative to opening a file: create an empty raw dataset.
        The user then defines its columns with the Raw Data step's "Create empty dataset" button (or
        loads a file), and adds rows by hand. No downstream steps are
        pre-created -- an empty dataset has no columns for them to act on yet."""
        if not self.root_class.confirm_discard_if_dirty():
            return

        self.root_class.main_area_panel.clear_all()

        raw_module = ModuleRegistry.RAW_DATA.value
        raw_id = get_unique_result_id()
        raw_config = raw_module.config_class()
        raw_config.dataframe = pd.DataFrame()
        RESULTS[raw_id] = raw_module.result_class(
            unique_id=raw_id,
            settings_panel_index=raw_module.settings_stacked_widget_index,
            config=raw_config,
        )
        self.root_class.main_area_panel.add_raw_data(result_id=raw_id, expanded=True)
        raw_module.ui_instance.configure(result_id=raw_id)
        RESULTS[raw_id].data = raw_module.ui_instance._build_data(raw_config)
        DATA_MANAGER.set_raw_data_result_id(raw_id)
        self.root_class.main_area_panel.refresh_result(raw_id)
        self.root_class.main_area_panel.cascade_update(raw_id)
        self.root_class.main_area_panel.update_focus(result_id=raw_id)

        self.root_class.set_current_file_path(None)
        self.root_class.clear_dirty()
        self.root_class.autosave.mark_raw_changed()
        # Open the Raw Data step so its "Create empty dataset" / "Load from file" buttons are in view.
        self.root_class.action_activate_panel_by_index(raw_module.settings_stacked_widget_index)

    @log_method
    def load_file(self, file_path):
        """Load a project (.sp) or a raw data file (jamovi .omv, Excel .xlsx, CSV/TSV, SPSS
        .sav/.zsav/.por, Stata .dta, SAS .sas7bdat/.xpt). Shared by the Open button and the
        command-line / file-association startup path (launcher -> ui_main)."""
        file_path = os.path.abspath(file_path)
        if not os.path.exists(file_path):
            raise IncompatibleProjectError(f"This file no longer exists:\n{file_path}")

        migrated = False
        if file_path.lower().endswith(".sp"):
            with tempfile.TemporaryDirectory() as temp_dir:
                meta, project = self._read_project(file_path, temp_dir)  # before the open session is closed
                self._close_session()
                self._restore_json_project(temp_dir, meta, project=project)
            migrated = needs_migration(meta.get("version"))
            # Remember the project file so the next Save writes back to it (and the title bar shows it).
            # Not for a migrated project: it must NEVER overwrite the original old-version file (migration
            # can be lossy/breaking), so a plain Save acts as Save As and a converted copy is offered below.
            if not migrated:
                self.root_class.set_current_file_path(file_path)
        elif RESULTS:  # the open project stays until the new data has been read

            def replace_session():
                self._start_data_session()
                add_recent_file(file_path)

            def show_start():
                self.root_class.clear_dirty()
                self.root_class.action_activate_panel_by_index(PanelRegistry.HOME.settings_stacked_widget_index)

            ModuleRegistry.RAW_DATA.ui_instance.open_file(file_path, replace_session, show_start)
            return
        else:
            result_id = self._start_data_session()
            ModuleRegistry.RAW_DATA.ui_instance.open_file(file_path)
            if result_id not in RESULTS:  # unreadable, or the sheet picker was cancelled: back at the start
                return

        add_recent_file(file_path)
        # A migrated project is unsaved until written to its new converted file; a plain load or a
        # raw import has no unsaved changes yet (even though building its cards marked it dirty).
        if migrated:
            self.root_class.mark_dirty()
        else:
            self.root_class.clear_dirty()
        # The raw dataset was (re)established -> the crash-recovery snapshot must rewrite its parquet.
        self.root_class.autosave.mark_raw_changed()

        self.root_class.action_activate_panel_by_index(PanelRegistry.HOME.settings_stacked_widget_index)

        # Opening an old project migrated it in memory; offer to save a converted copy so the
        # original file is preserved untouched.
        if migrated:
            self._prompt_save_converted(file_path)

    def _start_data_session(self) -> int:
        """Close the open session and show a raw data card that is still to be filled in. Returns its id."""
        self._close_session()
        module = ModuleRegistry.RAW_DATA.value
        result_id = get_unique_result_id()
        RESULTS[result_id] = module.result_class(
            unique_id=result_id,
            settings_panel_index=module.settings_stacked_widget_index,
            config=module.config_class(),
        )
        self.root_class.main_area_panel.add_raw_data(result_id=result_id, expanded=True)
        module.ui_instance.configure(result_id=result_id)
        return result_id

    def _read_project(self, file_path, directory):
        """Unpack a project into `directory` and read it. Returns (meta, what load_project_json gives)."""
        try:
            with zipfile.ZipFile(file_path, "r") as zipf:
                zipf.extractall(directory)
            meta = self._read_meta(directory)
            self._check_project(meta)
            return meta, load_project_json(directory, meta.get("version"))
        except IncompatibleProjectError:
            raise
        except OSError as error:
            raise IncompatibleProjectError(
                f"The file cannot be read. Is it open in another program?\n\n{error}"
            ) from error
        except Exception as error:
            logging.exception("Could not read the project")
            raise IncompatibleProjectError("This file is damaged or is not a StatPrism project.") from error

    def _close_session(self):
        """Tear down the open session, so that opening never appends to / collides with it. Its path is
        forgotten too: whatever happens next, Save must not write over that project."""
        self.root_class.main_area_panel.clear_all()
        self.root_class.set_current_file_path(None)

    def _prompt_save_converted(self, original_path):
        """After opening (and migrating) an old project, offer to save it under a new name so the
        original file is preserved. Default name: '<original> converted_to_<version>.sp'."""
        stem = os.path.splitext(os.path.basename(original_path))[0]
        directory = os.path.dirname(original_path)
        default_path = os.path.join(directory, f"{stem} converted_to_{version}.sp")
        PanelRegistry.HOME.ui_instance.save_converted_as(default_path)

    def _read_meta(self, directory) -> dict:
        meta_path = f"{directory}/meta.json"
        if os.path.exists(meta_path):
            with open(meta_path, encoding="utf-8") as f:
                return json.load(f)
        return {}

    @staticmethod
    def _check_project(meta: dict):
        """Raise IncompatibleProjectError for a project this version cannot open."""
        # Refuse projects saved by a newer, incompatible version (see savefile.versioning).
        check_openable(meta)

        # Legacy pickle projects (StatPrism <= 1.2.7) are no longer supported. 1.2.8 reads both
        # formats and saves JSON, so route the user through it to upgrade.
        if meta.get("storage") != "json":
            raise IncompatibleProjectError(
                "This project was saved in the old (pickle) format, which this version no "
                "longer opens. Open it in StatPrism 1.2.8 and use File > Save to convert it "
                "to the current format, then open it here."
            )

    def _restore_json_project(self, directory, meta: dict, computed: dict = None, project=None):
        """Rebuild the session from an extracted JSON project directory -- shared by opening a .sp,
        crash recovery, and undo/redo. Refuses newer / legacy-pickle files, applies the saved theme &
        language before results render, routes each study to its module by config-object identity
        (a stable class, not a positional index) so adding/reordering modules never mis-routes a
        project, restores the raw dataset, then rebuilds the derived studies (only the raw dataset
        and configs are stored) and reapplies per-element display settings. ``project``: the content of
        ``directory`` if it was read before.

        With ``computed`` (undo/redo: the analyses of the session by id), the rebuild follows the
        Auto-recalculate setting instead of forcing a full recompute the way opening a project does:
        data-processing always recomputes, analyses only when it is on. When it is off they show their
        earlier results, marked stale if anything they depend on is different now."""
        self._check_project(meta)

        if meta:
            self._apply_project_meta(meta)

        config_to_module = {
            module.value.config_class: module.value
            for module in ModuleRegistry
            if module.value.config_class is not None
        }
        add_by_type = {
            ModuleType.RAW_DATA: self.root_class.main_area_panel.add_raw_data,
            ModuleType.DATA_PROCESSING: self.root_class.main_area_panel.add_data_processing,
            ModuleType.DATA_ANALYSIS: self.root_class.main_area_panel.add_data_analysis,
        }

        main_area = self.root_class.main_area_panel
        keep_results = computed is not None and not main_area.auto_recalculate
        main_area.restoring = True
        try:
            if project is None:
                project = load_project_json(directory, meta.get("version"))
            results, raw_data_result_id, data_chain = project
            for result in results.values():
                module = config_to_module.get(type(result.config))
                if module is None:
                    logging.warning("Skipping study with unknown config %s", type(result.config))
                    continue
                if keep_results and result.unique_id in computed:
                    result = adopt_computed_result(result, computed[result.unique_id])
                result.settings_panel_index = module.settings_stacked_widget_index
                RESULTS[result.unique_id] = result
                add_by_type[module.module_type](result.unique_id)
            DATA_MANAGER.raw_data_result_id = raw_data_result_id
            DATA_MANAGER.data_chain = list(data_chain)

            if keep_results:
                main_area.recompute_data_and_check_analyses()
            else:
                main_area.recompute_all()
            for result in list(RESULTS.values()):
                if reapply_element_settings(result) or (keep_results and result.unique_id in computed):
                    main_area.refresh_result(result_id=result.unique_id)
        finally:
            main_area.restoring = False

    def restore_snapshot_from_autosave(self, directory, computed: dict):
        """Reload the current session from the autosave snapshot in `directory` (used by undo/redo). Unlike
        opening a project it honors Auto-recalculate on the rebuild and keeps the current file path
        (undo changes the session, so it stays unsaved)."""
        meta = self._read_meta(directory)
        main_area = self.root_class.main_area_panel
        scroll_position = main_area.scroll_position()
        main_area.clear_all()
        self._restore_json_project(directory, meta, computed=computed)
        main_area.restore_scroll_position(scroll_position)
        self.root_class.mark_dirty()
        self.root_class.action_activate_panel_by_index(PanelRegistry.HOME.settings_stacked_widget_index)

    def recover_autosave(self, directory):
        """Restore the crash-recovery snapshot in `directory` into a live session. The restored work is
        marked unsaved (it postdates the last real save), and Save targets the original project file when
        the snapshot recorded one -- except a file of an older version, which is never overwritten."""
        meta = self._read_meta(directory)
        self.root_class.main_area_panel.clear_all()
        self._restore_json_project(directory, meta)
        if not needs_migration(meta.get("version")):
            self.root_class.set_current_file_path(meta.get("source_path"))
        # Recovered work has not been saved to a real project file yet.
        self.root_class.mark_dirty()
        self.root_class.autosave.mark_raw_changed()
        self.root_class.action_activate_panel_by_index(PanelRegistry.HOME.settings_stacked_widget_index)

    def _apply_project_meta(self, meta: dict):
        """Apply a loaded project's saved language & theme (and sync the menu ticks),
        without triggering a recompute -- the results render in this state next."""
        logging.info("Loading StatPrism project saved with version %s", meta.get("version"))
        settings_panel = self.root_class.settings_panel

        try:
            LANGUAGE.set_language(Languages(meta.get("language")))
        except ValueError:
            logging.warning("Unknown language in project meta: %s", meta.get("language"))
        settings_panel.en_action.setChecked(LANGUAGE.is_en())
        settings_panel.ua_action.setChecked(LANGUAGE.is_ua())

        try:
            theme = Themes(meta.get("theme"))
            THEME.set_theme(theme)
            for candidate, action in settings_panel.theme_actions.items():
                action.setChecked(candidate == theme)
        except ValueError:
            logging.warning("Unknown theme in project meta: %s", meta.get("theme"))

    @log_method
    def handler(self, message):
        if message.message_type == MessageType.CLICKED:
            if message.caller_id == "open":
                return self.open_handler()
            elif message.caller_id == "new":
                return self.new_blank_project_handler()
            elif message.caller_id == "about":
                PanelRegistry.HOME.ui_instance.about_handler()
                return
        return super().handler(message)
