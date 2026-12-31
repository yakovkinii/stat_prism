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


import numpy as np
import pandas as pd
from scipy import stats

from src.side_area_panel.modules.common.removal import ids_for_mask


def _face_numeric(data, column_name) -> pd.Series:
    """Column values as numeric on the user-facing scale: for an ordinal this is its face values cast
    to numbers (non-numeric -> NaN), never the internal order codes. Outlier detection is numeric, so
    the caller validates/warns via Data.get_numeric_face_dataframe first."""
    return pd.to_numeric(data[column_name].data_series, errors="coerce")


def _univariate_mask(series: pd.Series, method: str, k: float) -> pd.Series:
    if method == "Z-score":
        std = series.std()
        if std == 0 or pd.isna(std):
            return pd.Series(False, index=series.index)
        return ((series - series.mean()).abs() / std) > k
    q1, q3 = series.quantile(0.25), series.quantile(0.75)
    iqr = q3 - q1
    return (series < q1 - k * iqr) | (series > q3 + k * iqr)


def _limits(series: pd.Series, method: str, k: float):
    if method == "Z-score":
        return series.mean() - k * series.std(), series.mean() + k * series.std()
    q1, q3 = series.quantile(0.25), series.quantile(0.75)
    return q1 - k * (q3 - q1), q3 + k * (q3 - q1)


def plain_number(value: float, digits: int = 4) -> str:
    """``value`` with about ``digits`` significant digits, never in the 1e+05 form or with a rounded
    whole part."""
    if not np.isfinite(value):
        return str(value)
    digits = max(digits, len(str(int(abs(value)))))
    return np.format_float_positional(value, precision=digits, unique=False, fractional=False, trim="-")


def _add_reasons(reasons: dict, series: pd.Series, suffix: str, method: str):
    """Note for every outlier of ``series`` why it is one, under its row label in ``reasons``. The value
    comes first: the list is narrow, and a long column name would push it out of view."""
    k = 1.5 if method != "Z-score" else 3.0
    flagged = series[_univariate_mask(series, method, k).fillna(False)]
    low, high = _limits(series, method, k)
    for row, value in flagged.items():
        limit = f"above {plain_number(high)}" if value > high else f"below {plain_number(low)}"
        reasons.setdefault(row, []).append(f"{plain_number(value)} ({limit}){suffix}")


def _reasons_by_id(data, reasons: dict, index) -> dict:
    """{ID: reason} in row order."""
    rows = [row for row in index if row in reasons]
    return dict(zip(ids_for_mask(data, index.isin(rows)), ("; ".join(reasons[row]) for row in rows)))


def detect_univariate_outliers(data, columns, method) -> dict:
    """{ID: reason} of the rows that are an outlier (IQR or Z-score) on any selected column."""
    columns = [c for c in (columns or []) if c in data.column_names()]
    if not columns:
        return {}
    reasons = {}
    for column_name in columns:
        suffix = f": {column_name}" if len(columns) > 1 else ""
        _add_reasons(reasons, _face_numeric(data, column_name), suffix, method)
    return _reasons_by_id(data, reasons, data.get_id_series().index)


def detect_grouped_outliers(data, columns, grouping_column, method) -> dict:
    """Like univariate, but each value is judged against its own group's distribution."""
    columns = [c for c in (columns or []) if c in data.column_names()]
    if not columns or not grouping_column or grouping_column not in data.column_names():
        return {}
    group_labels = data[grouping_column].data_series
    reasons = {}
    for column_name in columns:
        suffix = f": {column_name}" if len(columns) > 1 else ""
        for _, series in _face_numeric(data, column_name).groupby(group_labels):
            _add_reasons(reasons, series, suffix, method)
    return _reasons_by_id(data, reasons, data.get_id_series().index)


def detect_nd_outliers(data, columns, confidence=0.95) -> dict:
    """Multivariate (N-dimensional) outliers via the Mahalanobis distance of each point
    from the joint center, with a chi-square cutoff (df = number of independent columns). Needs at
    least two columns; returns {} otherwise. The result is {ID: reason}."""
    columns = [c for c in (columns or []) if c in data.column_names()]
    if len(columns) < 2:
        return {}

    frame = pd.concat([_face_numeric(data, c) for c in columns], axis=1)
    reasons = {}
    valid = ~frame.isna().any(axis=1)
    points = frame[valid].to_numpy()

    # Need more points than dimensions for a non-degenerate covariance estimate.
    if points.shape[0] >= len(columns) + 1:
        center = points.mean(axis=0)
        cov = np.cov(points, rowvar=False)
        # A column that follows from the others (a total next to its items) adds no dimension.
        dimensions = np.linalg.matrix_rank(cov, hermitian=True)
        inv_cov = np.linalg.pinv(cov, rcond=1e-10, hermitian=True)
        diff = points - center
        d2 = np.einsum("ij,jk,ik->i", diff, inv_cov, diff)
        threshold = stats.chi2.ppf(confidence, df=dimensions)
        for row, distance in zip(frame[valid].index, np.sqrt(d2)):
            if distance**2 > threshold:
                reasons[row] = [f"distance {distance:.2f} (above {np.sqrt(threshold):.2f})"]

    return _reasons_by_id(data, reasons, frame.index)
