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

"""JSON project storage (the successor to the pickle format).

A ``.sp`` is a ZIP. In the JSON form it holds:

* ``meta.json``          -- version / theme / language / ``storage: "json"``;
* ``project.json``       -- the data chain and, per study, its module, title and config (plus any
                            inline filters). Only the *source of truth* is stored;
* ``raw.parquet`` +      -- the imported (raw) dataset: values in parquet, per-column metadata
  ``raw_columns.json``      (type, colour, order, ...) alongside.

Derived studies are NOT stored -- they are recomputed from the raw dataset and the configs on load.
This keeps the file small, safe (no pickled code), and easy to migrate.
"""

import inspect
import json
import logging
import os
import tempfile
import zipfile
from pathlib import PurePath

import attrs
import numpy as np
import pandas as pd

from src.common.constant import ColumnType
from src.data.data import Data, DataColumn
from src.savefile.versioning import migrate_project
from src.side_area_panel.modules.dp_filter.dp_filter_result import FilterDataStudyConfig
from src.side_area_panel.modules.registry import ModuleRegistry


def _json_default(obj):
    """Let json.dump handle the non-JSON types that can appear in configs / column orders:
    numpy scalars/arrays and filesystem paths."""
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, PurePath):
        return str(obj)
    raise TypeError(f"Not JSON serializable: {type(obj)}")


def _config_to_dict(config):
    """A study config as a JSON-safe dict. attrs configs use attrs.asdict; a plain-class config
    (e.g. RawDataStudyConfig) keeps its scalar fields but drops any stored DataFrame -- the raw
    values are saved to parquet, not into the config."""
    if attrs.has(type(config)):
        return attrs.asdict(config)
    return {key: value for key, value in vars(config).items() if not isinstance(value, pd.DataFrame)}


def _known_fields(config_class):
    """The field/parameter names a config class accepts, so unknown keys from a newer save (e.g. a
    field added in a later patch) are ignored instead of raising."""
    if attrs.has(config_class):
        return {field.name for field in attrs.fields(config_class)}
    params = inspect.signature(config_class.__init__).parameters
    return {name for name in params if name != "self"}


def _config_from_dict(config_class, config_dict):
    """Build a config from a saved dict, keeping only the fields the class knows. Unknown keys (from
    a newer save) are dropped; fields the save predates fall back to the attrs class defaults."""
    known = _known_fields(config_class)
    kwargs = {key: value for key, value in (config_dict or {}).items() if key in known}
    return config_class(**kwargs)


def _serialize_element_settings(element):
    """The settings the user changed on a plot or table, by name."""
    values = {
        name: setting.get_current_value() for name, setting in element.named_settings().items() if setting.is_modified()
    }
    if element.is_classic:
        values["is_classic"] = True
    return values


def reapply_element_settings(result) -> bool:
    saved = getattr(result, "_saved_element_settings", None) or {}
    has_classic_plots = getattr(result, "has_classic_plots", False)
    applied = False
    for name, element in getattr(result, "old_result_elements", {}).items():
        if has_classic_plots:
            element.use_classic_look()
            applied = True
        if name in saved:
            element.apply_stored_settings(saved[name])
            applied = True
    return applied


def _serialize_data(data):
    """A raw dataset -> (DataFrame of values, per-column metadata). Columns are keyed positionally
    (c0, c1, ...) so duplicate display names don't collide in the parquet frame."""
    series_map = {}
    columns_meta = []
    for i, column in enumerate(data.columns):
        key = f"c{i}"
        series_map[key] = column.data_series.reset_index(drop=True)
        columns_meta.append(
            {
                "key": key,
                "name": column.column_name,
                "original_name": column.original_name,
                "column_dtype": column.column_dtype,
                "column_type": column.column_type.value,
                "is_numeric": bool(column.is_numeric),
                "inverted": bool(column.inverted),
                "color": column.color,
                # order keys can be int/float/str, so store [value, index] pairs (not a JSON object).
                "order": [[k, v] for k, v in (column.order or {}).items()],
            }
        )
    return pd.DataFrame(series_map), columns_meta


def _deserialize_data(df, columns_meta):
    columns = []
    for meta in columns_meta:
        series = df[meta["key"]].copy()
        series.name = meta["name"]
        order = {k: v for k, v in meta.get("order", [])}
        columns.append(
            DataColumn(
                column_name=meta["name"],
                original_name=meta.get("original_name", meta["name"]),
                data_series=series,
                column_dtype=meta["column_dtype"],
                column_type=ColumnType(meta["column_type"]),
                is_numeric=bool(meta.get("is_numeric", False)),
                inverted=bool(meta.get("inverted", False)),
                color=meta.get("color"),
                order=order,
            )
        )
    return Data(columns)


def build_project_dict(data_manager, results) -> dict:
    """The chain + per-study module/title/config (plus inline filters and per-element display
    settings) as a JSON-safe dict. This is the whole project *except* the raw dataset, which is
    stored separately in parquet."""
    config_to_module_name = {
        module.value.config_class: module.name for module in ModuleRegistry if module.value.config_class is not None
    }

    project = {
        "raw_data_result_id": data_manager.raw_data_result_id,
        "data_chain": list(data_manager.data_chain),
        "marks_classic_plots": True,  # absent before 1.4.1: all plots are to keep their look then
        "results": [],
    }
    for result_id, result in results.items():
        module_name = config_to_module_name.get(type(result.config))
        if module_name is None:
            logging.warning("Skipping study with unknown config %s while saving", type(result.config))
            continue
        entry = {
            "id": result_id,
            "module": module_name,
            "title": getattr(result, "title", ""),
            "title_context": getattr(result, "title_context", ""),
            "config": _config_to_dict(result.config),
        }
        inline_filters = getattr(result, "inline_filters", None)
        if inline_filters:
            entry["inline_filters"] = [attrs.asdict(f) for f in inline_filters]
        # Those of plots that are switched off now, too.
        old_elements = getattr(result, "old_result_elements", {})
        saved = getattr(result, "_saved_element_settings", None) or {}
        element_settings = {name: values for name, values in saved.items() if name not in old_elements}
        for name, element in getattr(result, "old_result_elements", {}).items():
            values = _serialize_element_settings(element)
            if values:
                element_settings[name] = values
        if element_settings:
            entry["element_settings"] = element_settings
        project["results"].append(entry)
    return project


def analysis_inputs(data_manager, results, result_id) -> str:
    """Everything a result is computed from besides the raw dataset: the settings and inline filters of
    each step of the data chain and of the study itself. Equal inputs mean an equal result."""
    inputs = []
    steps = [step for step in data_manager.data_chain if step != data_manager.raw_data_result_id]
    for study_id in [*steps, result_id]:
        study = results[study_id]
        filters = [attrs.asdict(f) for f in getattr(study, "inline_filters", None) or []]
        inputs.append([study_id, _config_to_dict(study.config), filters])
    return json.dumps(inputs, sort_keys=True, default=str)


def adopt_computed_result(result, computed):
    """Give a study loaded from a snapshot the output it had before (undo/redo), with the plot and table
    settings of the snapshot. Returns the study to use."""
    computed.config = result.config
    computed.inline_filters = result.inline_filters
    computed.title, computed.title_context = result.title, result.title_context
    computed._saved_element_settings = result._saved_element_settings
    for element in computed.old_result_elements.values():
        for setting in element.named_settings().values():
            setting.restore_default_value()
    return computed


def write_meta(directory, meta):
    with open(f"{directory}/meta.json", "w", encoding="utf-8") as file:
        json.dump({**meta, "storage": "json"}, file, ensure_ascii=False, indent=2)


def write_project_files(directory, project, meta) -> list:
    """Write a (prebuilt) project dict + meta as loose ``meta.json`` / ``project.json`` in
    ``directory``. Used to lay down a specific snapshot -- notably an older one, for undo/redo -- so
    it takes the project dict rather than rebuilding it from the live results."""
    write_meta(directory, meta)
    with open(f"{directory}/project.json", "w", encoding="utf-8") as file:
        json.dump(project, file, ensure_ascii=False, indent=2, default=_json_default)
    return ["meta.json", "project.json"]


def write_raw_files(directory, data_manager, results) -> bool:
    """Write the raw dataset (``raw.parquet`` + ``raw_columns.json``) into ``directory``. Returns
    True when a raw dataset was present and written."""
    raw_result = results.get(data_manager.raw_data_result_id)
    if raw_result is None or getattr(raw_result, "data", None) is None:
        return False
    raw_df, raw_columns_meta = _serialize_data(raw_result.data)
    raw_df.to_parquet(f"{directory}/raw.parquet")
    with open(f"{directory}/raw_columns.json", "w", encoding="utf-8") as file:
        json.dump(raw_columns_meta, file, ensure_ascii=False, indent=2, default=_json_default)
    return True


def write_project_bundle(directory, data_manager, results, meta, write_raw=True) -> list:
    """Write the project as loose files into ``directory`` (the unzipped form of a ``.sp``):
    ``meta.json`` and ``project.json`` always; ``raw.parquet`` + ``raw_columns.json`` only when
    ``write_raw``. Autosave passes ``write_raw=False`` on ticks where the raw dataset is unchanged,
    so only the two small JSON files are rewritten and the heavy parquet is left in place. Returns
    the member filenames written. Shared by :func:`save_project_json` (which then zips them) and by
    the crash-recovery autosave (which leaves them loose)."""
    project = build_project_dict(data_manager, results)
    members = write_project_files(directory, project, meta)
    if write_raw and write_raw_files(directory, data_manager, results):
        members += ["raw.parquet", "raw_columns.json"]
    return members


def save_project_json(file_path, data_manager, results, meta):
    """Write ``results`` + ``data_manager`` to ``file_path`` as a zipped JSON+parquet ``.sp``. The earlier
    file is replaced only once the new one is complete, so a full disk cannot destroy it."""
    unfinished = f"{file_path}.tmp"
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            members = write_project_bundle(temp_dir, data_manager, results, meta, write_raw=True)
            with zipfile.ZipFile(unfinished, "w", zipfile.ZIP_DEFLATED) as zipf:
                for member in members:
                    zipf.write(f"{temp_dir}/{member}", member)
        os.replace(unfinished, file_path)
    except BaseException:
        if os.path.exists(unfinished):
            os.remove(unfinished)
        raise


def load_project_json(temp_dir, file_version=None):
    """Rebuild study objects from an extracted JSON project directory. Returns
    ``(results_by_id, raw_data_result_id, data_chain)``. Derived studies come back empty and must be
    recomputed by the caller; the raw study's data is restored from parquet. The project dict is
    first run through any version migrations."""
    with open(f"{temp_dir}/project.json", encoding="utf-8") as file:
        project = json.load(file)

    project = migrate_project(project, file_version)

    raw_data_result_id = project.get("raw_data_result_id")
    data_chain = project.get("data_chain") or []

    raw_data = None
    raw_columns_path = f"{temp_dir}/raw_columns.json"
    raw_parquet_path = f"{temp_dir}/raw.parquet"
    if os.path.exists(raw_parquet_path) and os.path.exists(raw_columns_path):
        df = pd.read_parquet(raw_parquet_path)
        with open(raw_columns_path, encoding="utf-8") as file:
            raw_columns_meta = json.load(file)
        raw_data = _deserialize_data(df, raw_columns_meta)
    elif raw_data_result_id is not None and len(project.get("results", [])) > 1:
        raise ValueError("The project has studies but no raw data")

    modules_by_name = {module.name: module.value for module in ModuleRegistry}
    results = {}
    for entry in project.get("results", []):
        module = modules_by_name.get(entry.get("module"))
        if module is None:
            logging.warning("Skipping study with unknown module %s while loading", entry.get("module"))
            continue
        result_id = entry["id"]
        config = _config_from_dict(module.config_class, entry.get("config"))
        result = module.result_class(
            unique_id=result_id,
            settings_panel_index=module.settings_stacked_widget_index,
            config=config,
        )
        result.title = entry.get("title", result.title)
        result.title_context = entry.get("title_context", getattr(result, "title_context", ""))
        inline_filters = entry.get("inline_filters")
        if inline_filters:
            result.inline_filters = [_config_from_dict(FilterDataStudyConfig, f) for f in inline_filters]
        result._saved_element_settings = entry.get("element_settings") or {}
        result.has_classic_plots = not project.get("marks_classic_plots", False)
        if result.has_classic_plots:
            # Also a plot that is switched off now and has settings is to come back as it was.
            result._saved_element_settings = {
                name: {**values, "is_classic": True} for name, values in result._saved_element_settings.items()
            }
            if getattr(config, "bin_reference", 0.0) in (None, ""):
                config.bin_reference = 0.0  # what a blank one meant before 1.4.1
        if result_id == raw_data_result_id and raw_data is not None:
            result.data = raw_data
        results[result_id] = result

    return results, raw_data_result_id, data_chain
