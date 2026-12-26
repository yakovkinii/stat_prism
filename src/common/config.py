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


import configparser
import json
import os
from pathlib import Path

from src.common.paths import user_data_dir

_INI_NAME = "statprism.ini"
_DEFAULT_THEME = "light"


def _env_override(key: str):
    # STATPRISM_<KEY> env var overrides the [ui] setting; the test suite uses this to force a
    # deterministic look (see tests/conftest.py).
    return os.environ.get(f"STATPRISM_{key.upper()}")


def _user_ini_path() -> Path:
    # Per-user, always-writable location. An installed app's own directory (cwd) is often read-only
    # (e.g. Program Files, or a macOS .app bundle), so writing the ini there silently fails and
    # nothing persists. Mirrors the launcher log and the autosave folder (see user_data_dir).
    return user_data_dir() / _INI_NAME


def _ini_candidates() -> list:
    # Read order: the per-user ini we write to, then a portable ini next to the app (cwd), then the
    # repository root (for source runs).
    return [_user_ini_path(), Path.cwd() / _INI_NAME, Path(__file__).resolve().parents[2] / _INI_NAME]


def _writable_ini_path() -> Path:
    # Always write to the per-user location so settings persist even when the app directory is
    # read-only (the source of the "settings not saved / no ini anywhere" reports).
    return _user_ini_path()


def _create_default_ini() -> None:
    path = _writable_ini_path()
    try:  # writing can still fail (e.g. no home dir); a missing config is non-fatal
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"[ui]\n# UI color theme: light or dark\ntheme = {_DEFAULT_THEME}\n",
            encoding="utf-8",
        )
    except Exception:
        pass


def read_theme_name() -> str:
    override = _env_override("theme")
    if override is not None:
        return override.strip().lower()
    for path in _ini_candidates():
        try:  # a candidate may be unreadable (permissions); try the next one
            if path.is_file():
                parser = configparser.ConfigParser()
                parser.read(path, encoding="utf-8")
                return parser.get("ui", "theme", fallback=_DEFAULT_THEME).strip().lower()
        except Exception:
            continue
    _create_default_ini()
    return _DEFAULT_THEME


def read_ui_value(key: str, fallback: str) -> str:
    override = _env_override(key)
    if override is not None:
        return override.strip()
    for path in _ini_candidates():
        try:  # a candidate may be unreadable; try the next one
            if path.is_file():
                parser = configparser.ConfigParser()
                parser.read(path, encoding="utf-8")
                return parser.get("ui", key, fallback=fallback).strip()
        except Exception:
            continue
    return fallback


def write_ui_value(key: str, value: str) -> None:
    path = _writable_ini_path()
    parser = configparser.ConfigParser()
    try:  # an existing file may be unreadable/corrupt; start fresh
        if path.is_file():
            parser.read(path, encoding="utf-8")
    except Exception:
        parser = configparser.ConfigParser()
    if not parser.has_section("ui"):
        parser.add_section("ui")
    parser.set("ui", key, value)
    try:  # failing to persist a setting is non-fatal (e.g. no home dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            parser.write(handle)
    except Exception:
        pass


def read_language(fallback: str = "en") -> str:
    return read_ui_value("language", fallback)


def read_plot_theme(fallback: str = "Default") -> str:
    return read_ui_value("plot_theme", fallback)


_MAX_RECENT_FILES = 8


def read_recent_files() -> list:
    """Recently opened or saved files that still exist, latest first."""
    try:
        paths = json.loads(read_ui_value("recent_files", "[]"))
    except ValueError:  # edited by hand
        return []
    return [path for path in paths if os.path.exists(path)]


def write_recent_files(paths) -> None:
    # "%" starts a reference to another setting in the ini format, so it is stored doubled.
    write_ui_value("recent_files", json.dumps(paths).replace("%", "%%"))


def add_recent_file(path: str) -> None:
    path = os.path.abspath(path)
    others = [p for p in read_recent_files() if os.path.normcase(p) != os.path.normcase(path)]
    write_recent_files([path, *others][:_MAX_RECENT_FILES])


def read_ui_scale(default: float = 1.0) -> float:
    """The user's UI zoom factor (applied via QT_SCALE_FACTOR at startup). Clamped to a sane range;
    an unreadable/garbage value falls back to the default."""
    try:
        scale = float(read_ui_value("ui_scale", str(default)))
    except ValueError:
        return default
    return min(3.0, max(0.5, scale))


def read_auto_recalculate(default: bool = False) -> bool:
    value = read_ui_value("auto_recalculate", "true" if default else "false").strip().lower()
    if value == "true":
        return True
    if value == "false":
        return False
    return default  # unrecognized value in the ini -> fall back to the default


# Inline data-table reveal behavior. When a raw-data card (file import / new project) or a
# data-processing step is created, its table can auto-open so the data is visible at once, and
# the other table cards can auto-collapse so only the relevant one stays open.
_TABLE_AUTOOPEN_VALUES = ("both", "raw", "none")  # new DP + raw / only raw / never
_TABLE_AUTOCOLLAPSE_VALUES = ("open", "auto", "none")  # on any open / on auto-open only / never


def read_table_autoopen(default: str = "both") -> str:
    """Which newly-created table cards auto-open: 'both' (raw data + data-processing),
    'raw' (only raw-data imports), or 'none'."""
    value = read_ui_value("table_autoopen", default).strip().lower()
    return value if value in _TABLE_AUTOOPEN_VALUES else default


def read_table_autocollapse(default: str = "auto") -> str:
    """When other table cards collapse: 'open' (whenever any card is opened, manual included),
    'auto' (only when a card is auto-opened on creation), or 'none'."""
    value = read_ui_value("table_autocollapse", default).strip().lower()
    return value if value in _TABLE_AUTOCOLLAPSE_VALUES else default
