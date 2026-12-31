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


import ast
import logging
import re

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_float_dtype, is_numeric_dtype
from pandas.errors import UndefinedVariableError

from src.common.constant import ColumnType
from src.common.decorators import log_function
from src.data.data import DataColumn
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.common.utility import unique_name
from src.side_area_panel.modules.dp_formula.dp_formula_result import FormulaResult
from src.side_area_panel.modules.dp_formula.dp_formula_ui import Elements

# What a formula may call on a column. A project file can come from someone else and its formulas run
# when it is opened, so anything outside calculations (writing files, running code) is refused.
_COLUMN_METHODS = frozenset(
    """abs add all any astype between ceil clip contains count cummax cummin cumprod cumsum date day dayofweek
    dayofyear days diff div dt endswith eq extract fillna find floor floordiv ge get gt hour isin isna isnull
    kurt le len lower lstrip lt mask max mean median min minute mod month mul ne notna notnull nunique
    pad pct_change pow prod quantile quarter rank replace round rstrip second sem shift skew slice
    startswith std str strip sub sum title total_seconds upper var weekday where year zfill""".split()
)


def formula_problem(formula: str, column_names) -> str:
    """Why a formula cannot run, or "" when it only calculates with columns."""
    without_text = re.sub(r"'[^'`]*'|\"[^\"`]*\"", " ", formula)
    for name in re.findall(r"`([^`]+)`", without_text):
        if name not in column_names:
            return f"There is no column named '{name}'."
    bare = re.sub(r"'[^']*'|\"[^\"]*\"|`[^`]*`", " name ", formula)
    if "@" in bare:
        return "The @ sign is not allowed in a formula."
    if "`" in bare:
        return "A backtick (`) is missing: put one before and one after the column name."
    try:
        statements = ast.parse(bare.strip()).body
    except SyntaxError:
        return "The formula is not complete or has a typing mistake. Check the brackets, signs and column names."
    if len(statements) != 1 or not isinstance(statements[0], ast.Expr):
        return "Enter one expression without an equals sign, e.g. price * 2. To compare values use ==."
    for node in ast.walk(statements[0]):
        if isinstance(node, ast.Attribute) and node.attr not in _COLUMN_METHODS:
            return f"'.{node.attr}' cannot be used in a formula."
    return ""


@log_function
def dp_formula_main(elements: Elements, result: FormulaResult, update):
    cfg = result.config
    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    new_data = data.copy()
    # Default to a pass-through so downstream stays valid while inputs are incomplete.
    result.data = new_data
    result.error_message = ""
    result.warnings = []
    result.notes = []

    # The formula field is multiline (for readability); flatten newlines to spaces before eval.
    formula = (cfg.formula or "").replace("\r", " ").replace("\n", " ").strip()
    new_name_raw = (cfg.new_name or "").strip()
    if not new_name_raw:
        elements.new_name.set_alert()
        result.set_incomplete("Enter a name for the new column.")
        return result
    if not formula:
        elements.formula.set_alert()
        result.set_incomplete("Enter a formula.")
        return result

    problem = formula_problem(formula, new_data.column_names())
    if problem:
        elements.formula.set_alert()
        result.error_message = problem
        return result

    df = new_data.get_dataframe()
    try:
        evaluated = df.eval(formula)
    except UndefinedVariableError as error:
        elements.formula.set_alert()
        name = str(error).split("'")[1]
        result.error_message = (
            f"There is no column named '{name}'. Put names with spaces or symbols in backticks, e.g. `my column`."
        )
        return result
    except TypeError as error:
        logging.info("Formula: %s", error)
        elements.formula.set_alert()
        used = set(re.findall(r"`([^`]+)`", formula)) | set(re.findall(r"\w+", formula))
        text_columns = [f"'{name}'" for name in df.columns if name in used and not is_numeric_dtype(df[name])]
        result.error_message = "The formula cannot calculate with text." + (
            f" In Column Properties, set to Numeric: {', '.join(text_columns)}." if text_columns else ""
        )
        return result
    except Exception as e:
        elements.formula.set_alert()
        result.error_message = f"Could not evaluate the formula: {e}"
        return result
    if hasattr(evaluated, "__len__") and not isinstance(evaluated, str) and len(evaluated) != len(df):
        elements.formula.set_alert()
        result.error_message = "The formula must give one value per row, or a single value for all rows."
        return result

    # eval may return a scalar (e.g. a constant expression); broadcast it to a full column.
    if np.isscalar(evaluated) or not hasattr(evaluated, "__len__"):
        evaluated = pd.Series([evaluated] * new_data.n_rows(), index=df.index)
    else:
        evaluated = pd.Series(evaluated, index=df.index)

    if is_float_dtype(evaluated):
        infinite = np.isinf(evaluated)
        if infinite.any():  # no analysis can use an infinite value
            evaluated = evaluated.mask(infinite)
            result.set_note(f"Rows left empty because of a division by zero: {int(infinite.sum())}.")
    elif is_bool_dtype(evaluated) and not re.search(r"\.(isna|isnull|notna|notnull|fillna)\b", formula):
        used = set(re.findall(r"`([^`]+)`", formula)) | set(re.findall(r"\w+", formula))
        incomplete = df[[name for name in df.columns if name in used]].isna().any(axis=1)
        if incomplete.any():
            result.set_note(f"Rows with a missing answer that count as a missed condition: {int(incomplete.sum())}.")

    new_name = unique_name(new_name_raw, set(new_data.column_names()))
    evaluated = evaluated.copy()
    evaluated.name = new_name

    # initialize_from_series assigns NUMERIC for int/float dtype, NOMINAL otherwise -- exactly
    # the requested "numeric result -> numeric, else nominal" behaviour.
    new_column = DataColumn.initialize_from_series(evaluated)

    column_names = new_data.column_names()
    if column_names:
        new_data.add_column_after(column_names[-1], new_column)
    else:
        new_data.add_column_first(new_column)

    if "+" in formula and new_column.column_type == ColumnType.NOMINAL:
        result.set_note(
            "The result is text: + joins text values. To add numbers, first "
            "set the columns to Numeric in Column Properties."
        )
    result.data = new_data
    logging.info("Formula column %s added", new_name)
    return result
