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


import re

# A "<" that does not open or close one of the tags the results are built from.
_STRAY_LESS_THAN = re.compile(
    r"<(?!!|/?(?:html|head|body|style|div|span|p|br|hr|h[1-6]|b|i|u|sub|sup|code|a|img|ul|ol|li|table|tr|th|td)"
    r"(?:\s+[a-z-]+=[^<>]*)?\s*/?>)"
)


def escape_stray_less_than(html: str) -> str:
    """Column names and answers are put into the results as they are, so "<18" or "A<B" would be read as
    a tag and disappear. Escapes every "<" that is not part of the results' own markup."""
    return _STRAY_LESS_THAN.sub("&lt;", html)


def css(selector: str = "#id", **kwargs):
    properties = "\n".join(f"\t{key.replace('_', '-')}: {value};" for key, value in kwargs.items())
    return f"{selector}{{\n{properties}\n}}"


class HTML:
    @staticmethod
    def page(body: str) -> str:
        """A complete document. Without a declared encoding Word (also when pasting on macOS) garbles
        dashes and Cyrillic."""
        encoding = '<meta http-equiv="Content-Type" content="text/html; charset=utf-8">'
        return f"<html><head>{encoding}</head><body>{body}</body></html>"

    @staticmethod
    def div(contents: str, **kwargs):
        style = "; ".join(f"{key.replace('_', '-')}: {value}" for key, value in kwargs.items())
        return f'<div style="{style}">{contents}</div>'

    @staticmethod
    def bold(contents: str):
        return f"<b>{contents}</b>"

    @staticmethod
    def hr():
        return "<hr>"
