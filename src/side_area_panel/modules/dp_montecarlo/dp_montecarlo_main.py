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


import logging
import math

import numpy as np

from src.common.compute_cache import cached_compute
from src.common.constant import ColumnType
from src.common.decorators import log_function
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.iispwac.iispwac_archetype_matrix import MAX_ARCHETYPES
from src.side_area_panel.modules.common.utility import list_error
from src.side_area_panel.modules.dp_bootstrap.dp_bootstrap_main import _rebuild_series
from src.side_area_panel.modules.dp_montecarlo.dp_montecarlo_result import MonteCarloResult
from src.side_area_panel.modules.dp_montecarlo.dp_montecarlo_ui import Elements


def _to_float(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else number


def _name_text(value):
    if value is None:
        return ""
    text = str(value)
    return "" if text == "nan" else text


def _first_row_per_name(name_series):
    """Map each archetype name to the index of its first row in the table."""
    index_of = {}
    for i, value in enumerate(name_series.tolist()):
        text = _name_text(value)
        if text and text not in index_of:
            index_of[text] = i
    return index_of


def _nearest_correlation(matrix):
    """Nearest positive-definite correlation matrix (symmetrise, clip eigenvalues, rescale to a unit
    diagonal) so the latent draw is always valid even for an inconsistent entered matrix."""
    symmetric = (matrix + matrix.T) / 2.0
    values, vectors = np.linalg.eigh(symmetric)
    values = np.clip(values, 1e-8, None)
    rebuilt = (vectors * values) @ vectors.T
    scale = np.sqrt(np.diag(rebuilt))
    rebuilt = rebuilt / np.outer(scale, scale)
    np.fill_diagonal(rebuilt, 1.0)
    return rebuilt


def _requested_matrix(factors, correlations):
    """K x K matrix of the requested pairwise correlations among the factors (unit diagonal)."""
    index = {name: i for i, name in enumerate(factors)}
    k = len(factors)
    matrix = np.eye(k)
    for entry in correlations or []:
        if not isinstance(entry, dict):
            continue
        a, b = entry.get("a"), entry.get("b")
        if a in index and b in index and a != b:
            rho = max(-0.999, min(0.999, float(entry.get("rho", 0.0) or 0.0)))
            matrix[index[a], index[b]] = rho
            matrix[index[b], index[a]] = rho
    return matrix


@cached_compute
def _simulate(base, gaps, requested, n, sigma, seed, lo, hi, integer_scale):
    """Pure, seeded population draw, memoized on all its arguments (see compute_cache). Returns a
    tuple of question columns (each a tuple of n values) plus the realized high-indicator correlation
    matrix. Threshold a latent normal with correlation sin(pi/2 * requested) to get the high/not-high
    profiles, add the summed gaps and one Gaussian noise term, then clip/round to the scale."""
    base = np.asarray(base, dtype=float)
    q = len(base)
    k = len(gaps)
    gaps_arr = np.asarray(gaps, dtype=float).reshape(k, q) if k else np.zeros((0, q))
    rng = np.random.default_rng(seed)
    if k >= 1:
        req = np.asarray(requested, dtype=float).reshape(k, k)
        latent_corr = _nearest_correlation(np.sin(np.pi / 2.0 * req))
        z = rng.multivariate_normal(np.zeros(k), latent_corr, size=n)
        indicators = (z > 0.0).astype(float)  # n x k
    else:
        indicators = np.zeros((n, 0))

    answers = np.tile(base, (n, 1)) + indicators @ gaps_arr  # n x q
    if sigma > 0.0:
        answers = answers + rng.normal(0.0, sigma, answers.shape)
    answers = np.clip(answers, lo, hi)

    columns = []
    for qi in range(q):
        col = answers[:, qi]
        if integer_scale:
            columns.append(tuple(np.rint(col).astype(int).tolist()))
        else:
            columns.append(tuple(col.tolist()))
    realized = _correlation_of(indicators) if k >= 2 else np.eye(max(k, 1))
    realized_t = tuple(tuple(float(x) for x in row) for row in np.asarray(realized))
    return tuple(columns), realized_t


def _realized_lines(factors, requested, realized):
    """Requested and realized correlation of every linked pair of archetypes."""
    lines = []
    for i in range(len(factors)):
        for j in range(i):
            req = requested[i, j]
            if abs(req) < 1e-9:
                continue
            lines.append(f"{factors[i]} \u2194 {factors[j]}: {req:g} (in the sample {realized[i, j]:.2f})")
    return lines


@log_function
def dp_montecarlo_main(elements: Elements, result: MonteCarloResult, update):
    cfg = result.config
    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )
    new_data = data.copy()
    # Default to a pass-through so downstream stays valid while the inputs are incomplete.
    result.data = new_data
    result.realized_lines = []
    result.error_message = ""
    result.update_description()

    n = int(cfg.n_rows or 0)
    spec = cfg.archetypes if isinstance(cfg.archetypes, dict) else {}
    name_column = spec.get("name_column")
    neutral = spec.get("neutral")
    sigma = float(cfg.noise) if cfg.noise is not None else 1.0

    if n <= 0:
        result.set_incomplete("Set the number of rows to generate.")
        return result
    if not name_column or not neutral or name_column not in new_data.column_names():
        result.set_incomplete("Choose the column with the archetype names and the neutral archetype.")
        return result

    # Numeric (non-ID) question columns, in table order; the label column is excluded even if numeric.
    question_cols = [
        c.column_name
        for c in new_data.columns
        if c.column_type != ColumnType.ID
        and c.column_name != name_column
        and (bool(c.is_numeric) or c.column_type == ColumnType.NUMERIC)
    ]
    if not question_cols:
        result.error_message = (
            "The archetype table has no numeric columns to simulate. Set the type of the questions to Numeric with "
            "Preprocess, or choose Integer for them in Add Rows."
        )
        return result

    name_series = new_data[name_column].data_series
    row_of = _first_row_per_name(name_series)
    if neutral not in row_of:
        result.set_incomplete("Choose the neutral archetype.")
        return result

    names = [_name_text(value) for value in name_series.tolist()]
    repeated = [name for name in row_of if names.count(name) > 1] if len(row_of) <= MAX_ARCHETYPES else []
    if repeated:
        result.set_incomplete(list_error("Give every archetype its own name. These occur more than once:", repeated))
        return result
    if len(row_of) > MAX_ARCHETYPES:
        result.set_incomplete(
            f"The column with the names has {len(row_of)} different values. The table needs one row per "
            f"archetype, and at most {MAX_ARCHETYPES} archetypes."
        )
        return result

    factors = [name for name in _ordered_names(name_series) if name != neutral and name in row_of]

    # Per-question neutral baseline and each factor's gap vector (archetype answer minus neutral).
    neutral_idx = row_of[neutral]
    base = {}
    gaps = {name: {} for name in factors}
    pooled = []  # every numeric archetype cell, for the scale range
    unanswered = [q for q in question_cols if _to_float(new_data[q].data_series.iloc[neutral_idx]) is None]
    if unanswered:
        result.set_incomplete(list_error(f"{neutral} has no answer to these questions:", unanswered))
        return result
    same_as_neutral = []
    for q in question_cols:
        series = new_data[q].data_series
        neutral_val = _to_float(series.iloc[neutral_idx])
        pooled.append(neutral_val)
        base[q] = neutral_val
        for name in factors:
            arch_val = _to_float(series.iloc[row_of[name]])
            if arch_val is not None:
                pooled.append(arch_val)
                gaps[name][q] = arch_val - neutral_val
            else:
                gaps[name][q] = 0.0
                same_as_neutral.append(f"{name}: {q}")
    if same_as_neutral:
        lead_in = f"Questions without an answer are taken to be answered like {neutral}:"
        result.set_note(list_error(lead_in, same_as_neutral))
    if "" in names:
        result.set_note("Rows without a name are not used.")

    seed = int(cfg.seed or 0)
    k = len(factors)
    requested = _requested_matrix(factors, spec.get("correlations"))

    # Scale range and whether to snap to integers (all question columns integer-typed).
    integer_scale = all(new_data[q].column_dtype == "int" for q in question_cols)
    lo, hi = float(min(pooled)), float(max(pooled))

    # Hand the whole draw to a cached, seeded pure function: unchanged inputs (including the seed)
    # return the same population without recomputing, so an upstream cascade or a re-open is instant.
    update(10)
    base_vec = tuple(base[q] for q in question_cols)
    gaps_mat = tuple(tuple(gaps[name][q] for q in question_cols) for name in factors)
    requested_t = tuple(tuple(float(x) for x in row) for row in requested)
    columns, realized_t = _simulate(
        base_vec,
        gaps_mat,
        requested_t,
        n,
        float(sigma),
        seed,
        lo,
        hi,
        bool(integer_scale),
    )
    update(90)
    generated = {q: list(columns[i]) for i, q in enumerate(question_cols)}
    realized = np.asarray(realized_t, dtype=float) if realized_t else np.eye(max(k, 1))

    # Build the output population: keep ID (renumbered) + question columns; drop the rest.
    drop = [
        c.column_name
        for c in list(new_data.columns)
        if c.column_type != ColumnType.ID and c.column_name not in question_cols
    ]
    for name in drop:
        new_data.remove_column(name)

    for column in new_data.columns:
        if column.column_type == ColumnType.ID:
            _rebuild_series(column, list(range(1, n + 1)))
        else:
            _rebuild_series(column, generated[column.column_name])

    new_data.update_lookups()

    result.data = new_data
    result.realized_lines = _realized_lines(factors, requested, realized) if k >= 2 else []
    result.update_description()
    update(100)
    logging.info("Monte Carlo: generated %d rows from %d archetypes", n, k)
    return result


def _ordered_names(name_series):
    """Distinct archetype names in first-seen table order."""
    seen = []
    for value in name_series.tolist():
        text = _name_text(value)
        if text and text not in seen:
            seen.append(text)
    return seen


def _correlation_of(indicators):
    """Pairwise correlation among the simulated high-indicator columns (constant columns -> 0)."""
    k = indicators.shape[1]
    out = np.eye(k)
    for i in range(k):
        for j in range(i):
            xi, xj = indicators[:, i], indicators[:, j]
            if xi.std() < 1e-12 or xj.std() < 1e-12:
                r = 0.0
            else:
                r = float(np.corrcoef(xi, xj)[0, 1])
            out[i, j] = out[j, i] = r
    return out
