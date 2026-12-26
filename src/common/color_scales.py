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

"""The color scales plots can use, with the names shown to the user."""

import matplotlib
import numpy as np
from matplotlib import pyplot as plt
from matplotlib.colors import ListedColormap

# Figures are only ever drawn to files. The default backend would also make a hidden window for each one.
matplotlib.use("Agg")

# Follows the plot's own style palette instead of a fixed scale.
AUTO_SCALE = "Auto"
OKABE_ITO = "Okabe-Ito"

# Eight categorical colors that stay distinguishable with any common color-vision deficiency (Okabe & Ito, 2008).
matplotlib.colormaps.register(
    ListedColormap(
        ["#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7", "#000000"], name=OKABE_ITO
    )
)

_LABELS = {
    AUTO_SCALE: "Plot style colors",
    "bwr": "Blue-white-red",
    "RdBu": "Red-white-blue, muted",
    "coolwarm": "Blue-gray-red",
    "seismic": "Blue-white-red, deep",
    "PuOr": "Orange-white-purple",
    "viridis": "Purple-green-yellow",
    "cividis": "Navy-gray-yellow",
    "plasma": "Purple-orange-yellow",
    "Blues": "Blues",
    "Greys": "Grays",
    "tab10": "Vivid",
    "Set2": "Soft",
    "Set3": "Light",
    "Pastel1": "Pastel",
    "Dark2": "Dark",
    "hsv": "Full rainbow",
    "rainbow": "Violet to red",
    "turbo": "Deep rainbow",
    "twilight": "Twilight",
}

COLORBLIND_SAFE = {OKABE_ITO, "RdBu", "PuOr", "viridis", "cividis", "plasma", "Blues", "Greys"}


def scale_label(name: str) -> str:
    return _LABELS.get(name, name)


def scale_preview(name: str, palette) -> list:
    """RGB tuples (0-255) to draw the scale as a strip: one per color of a categorical scale, or a fine
    ramp of a continuous one. `palette` is what AUTO_SCALE stands for."""
    if name == AUTO_SCALE:
        return [tuple(color) for color in palette]
    colormap = plt.get_cmap(name)
    count = colormap.N if colormap.N <= 20 else 64
    return [tuple(int(round(255 * c)) for c in colormap(position)[:3]) for position in np.linspace(0.0, 1.0, count)]
