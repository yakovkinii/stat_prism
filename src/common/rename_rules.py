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

# Pure, Qt-free rules for the Rename Column(s) study. Kept in src/common so both the side-panel
# editor widget (iispwac) and the module's main function share one implementation of how a spec
# maps an old column name to a new one. A rename spec is a plain dict:
#
#     {
#         "remove_prefix": {"on": bool, "pattern": <regex str>},  # matched at the START of the name
#         "remove_suffix": {"on": bool, "pattern": <regex str>},  # matched at the END of the name
#         "add_prefix": <str>,   # prepended; a run of '#' becomes the per-column number
#         "add_suffix": <str>,   # appended;  a run of '#' becomes the per-column number
#     }
#
# A new name is built as:  add_prefix + strip_suffix(strip_prefix(old)) + add_suffix. The removals
# are regexes (prefix anchored at the start, suffix at the end). In the added prefix/suffix, a run
# of '#' is replaced by the column's number -- 1-based, counting across the selected columns in
# their selected order -- zero-padded to the length of the run: '#' -> 7, '##' -> 07, '###' -> 007.

import re
from collections import Counter

DEFAULT_SPEC = {
    "remove_prefix": {"on": False, "pattern": ""},
    "remove_suffix": {"on": False, "pattern": ""},
    "add_prefix": "",
    "add_suffix": "",
}


def normalize_spec(spec):
    """Return a fully-formed spec dict, filling defaults for anything missing or malformed, so the
    rest of the module never has to guard individual keys."""
    source = spec if isinstance(spec, dict) else {}
    remove_prefix = source.get("remove_prefix") if isinstance(source.get("remove_prefix"), dict) else {}
    remove_suffix = source.get("remove_suffix") if isinstance(source.get("remove_suffix"), dict) else {}
    add_prefix = source.get("add_prefix")
    add_suffix = source.get("add_suffix")
    return {
        "remove_prefix": {"on": bool(remove_prefix.get("on")), "pattern": str(remove_prefix.get("pattern") or "")},
        "remove_suffix": {"on": bool(remove_suffix.get("on")), "pattern": str(remove_suffix.get("pattern") or "")},
        "add_prefix": add_prefix if isinstance(add_prefix, str) else "",
        "add_suffix": add_suffix if isinstance(add_suffix, str) else "",
    }


def _active_removals(spec):
    """The (field_name, pattern) pairs whose removal is switched on and non-empty."""
    out = []
    for field in ("remove_prefix", "remove_suffix"):
        part = spec[field]
        if part["on"] and part["pattern"]:
            out.append((field, part["pattern"]))
    return out


def pattern_error(spec):
    """(field, message) for the first active removal whose regex does not compile, else None.
    field is "remove_prefix" or "remove_suffix"."""
    for field, pattern in _active_removals(normalize_spec(spec)):
        try:
            re.compile(pattern)
        except re.error as exc:
            return field, str(exc)
    return None


def _strip_prefix(name, pattern):
    """Drop a leading match of `pattern` (anchored at the start). A zero-width match removes
    nothing. An invalid regex is treated as "no match" (the caller validates separately)."""
    try:
        match = re.match(pattern, name)
    except re.error:
        return name
    if match and match.end() > 0:
        return name[match.end() :]
    return name


def _strip_suffix(name, pattern):
    """Drop a trailing match of `pattern` (anchored at the end). A zero-width match removes
    nothing. An invalid regex is treated as "no match" (the caller validates separately)."""
    try:
        regex = re.compile("(?:" + pattern + r")\Z")
    except re.error:
        return name
    match = regex.search(name)
    if match and match.start() < len(name):
        return name[: match.start()]
    return name


def _expand_template(template, number):
    """Replace each run of '#' in the added prefix/suffix with `number`, zero-padded to the run's
    length ('#' -> 7, '##' -> 07). Everything else is copied verbatim."""
    return re.sub(r"#+", lambda m: str(number).zfill(len(m.group())), template)


def transform_name(old_name, spec, index):
    """Apply a (normalized or raw) spec to one name. `index` is the column's 0-based position in the
    selection; the per-column number used by '#' tokens is index + 1."""
    spec = normalize_spec(spec)
    base = old_name
    if spec["remove_prefix"]["on"] and spec["remove_prefix"]["pattern"]:
        base = _strip_prefix(base, spec["remove_prefix"]["pattern"])
    if spec["remove_suffix"]["on"] and spec["remove_suffix"]["pattern"]:
        base = _strip_suffix(base, spec["remove_suffix"]["pattern"])
    number = index + 1
    return _expand_template(spec["add_prefix"], number) + base + _expand_template(spec["add_suffix"], number)


def compute_new_names(old_names, spec):
    """The new name for each old name, in order (numbering follows this order)."""
    spec = normalize_spec(spec)
    return [transform_name(name, spec, index) for index, name in enumerate(old_names)]


def evaluate_names(old_names, kept_names, spec):
    """For each selected column (in order), its new name and whether that name is bad -- blank,
    duplicated among the renamed set, or clashing with a kept (non-selected) column. Shared by the
    module's main function (no-ops on any bad name) and the side-panel preview (reddens them), so
    both agree on exactly which names are invalid."""
    new_names = compute_new_names(old_names, spec)
    counts = Counter(new_names)
    kept = set(kept_names)
    bad = [(not name.strip()) or counts[name] > 1 or name in kept for name in new_names]
    return new_names, bad


def is_identity(spec):
    """True when the spec renames nothing (no active removal, no added prefix or suffix). Used to
    tell a pure color-tagging run from a real rename."""
    spec = normalize_spec(spec)
    return not _active_removals(spec) and not spec["add_prefix"] and not spec["add_suffix"]
