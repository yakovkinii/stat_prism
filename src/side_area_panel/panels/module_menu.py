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


from src.pyside_ext.elements.button_large import LargeButton
from src.pyside_ext.styling import Scheme
from src.side_area_panel.modules.registry import ModuleRegistry


def module_buttons(module_type) -> dict:
    """The buttons of an "add study" menu, {module name: button}, in the color of their group."""
    return {
        module.name: LargeButton(
            label_text=module.value.display_name,
            icon_path=module.value.icon_path,
            tint=Scheme.module_groups[module.value.group],
        )
        for module in ModuleRegistry
        if module.value.module_type == module_type and module.value.creatable
    }
