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
"""Sphinx configuration for the StatPrism user guide.

Authored in Markdown (via MyST). Built to HTML on Read the Docs. Keep prose in the .md files; this file is wiring only.
"""

import os
import re
from pathlib import Path

# -- Project information ------------------------------------------------------
project = "StatPrism"
author = "StatPrism Team"
copyright = "2026, StatPrism Team"


def _read_version() -> str:
    """Single source of truth: the version string in src/about.py. Parsed (not imported)
    so building the docs needs no app dependencies. Falls back to a placeholder."""
    about = Path(__file__).resolve().parent.parent / "src" / "about.py"
    try:
        match = re.search(r'version\s*=\s*["\']([^"\']+)["\']', about.read_text(encoding="utf-8"))
        if match:
            return match.group(1)
    except OSError:
        pass
    return "0.0.0"


release = _read_version()  # full version, e.g. "1.0.2"
version = ".".join(release.split(".")[:2])  # short X.Y, e.g. "1.0"

# -- General configuration ----------------------------------------------------
extensions = [
    "myst_parser",
    "sphinx_copybutton",
    "sphinx_design",  # CSS-only responsive card grids for the landing-page gallery
]

# MyST Markdown extensions used across the guide.
myst_enable_extensions = [
    "colon_fence",  # ::: fenced admonitions / directives
    "deflist",  # definition lists
    "attrs_inline",  # inline attributes
    "linkify",  # bare URLs become links
    "tasklist",  # - [ ] checklists
    "substitution",
]
myst_heading_anchors = 3  # auto-anchor h1..h3 for cross-page links

# Expose the version to Markdown so prose can use {{ release }} instead of hardcoding it.
myst_substitutions = {
    "release": release,
    "version": version,
}

source_suffix = {".md": "markdown", ".rst": "restructuredtext"}

templates_path = ["_templates"]
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store", "locales/**", "README.md", "_static/img/README.md"]

# On Read the Docs each translation is a separate project that sets this env var
# to its own language; locally it defaults to English. Override with
# `sphinx-build -D language=uk ...` to preview the Ukrainian build.
language = os.environ.get("READTHEDOCS_LANGUAGE", "en")

# -- Internationalisation (translated guide, e.g. Ukrainian) -------------------
# Strings are extracted to docs/locale/<lang>/LC_MESSAGES/*.po; build a translation
# with `sphinx-build -D language=uk ...`. One .po file per source page.
locale_dirs = ["locales/"]
gettext_compact = False

# -- HTML output --------------------------------------------------------------
html_theme = "shibuya"
html_title = "StatPrism User Guide"
html_static_path = ["_static"]

html_theme_options = {
    "github_url": "https://github.com/yakovkinii/stat_prism",
    "accent_color": "amber",
}

# Drop the ad sidebars Shibuya ships by default (carbon-ads, ethical-ads /
# readthedocs). Keep the useful ones: local ToC, repo stats, edit-this-page.
html_sidebars = {
    "**": [
        "sidebars/localtoc.html",
        "sidebars/repo-stats.html",
        "sidebars/edit-this-page.html",
    ]
}

# -- PDF (LaTeX) output -------------------------------------------------------
latex_elements = {
    "papersize": "a4paper",
    "pointsize": "11pt",
}
latex_documents = [
    ("index", "StatPrism.tex", "StatPrism User Guide", author, "manual"),
]
