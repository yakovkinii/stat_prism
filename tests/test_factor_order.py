"""Factor analysis results refer to the right factors and items, whatever order the libraries use."""

import numpy as np
import pandas as pd
import pytest

from src.common.constant import ColumnType
from src.data.data import Data
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.base.base import _SILENT_ELEMENTS
from src.side_area_panel.modules.common.mathematics.factor_direction import factor_directions
from src.side_area_panel.modules.confirmatory_factor_analysis.cfa_semopy import (
    OBJECTIVE_ML,
    OBJECTIVE_ULS,
    CFASemopyEstimator,
)
from src.side_area_panel.modules.exploratory_factor_analysis.exploratory_factor_analysis_main import (
    recalculate_factor_analysis_study,
)
from src.side_area_panel.modules.exploratory_factor_analysis.exploratory_factor_analysis_result import (
    FactorAnalysisResult,
    FactorAnalysisStudyConfig,
)

SIZES = [4, 6, 3]  # items per factor; factor_analyzer changes the order of such factors
PHI = np.array([[1.0, 0.6, -0.4], [0.6, 1.0, 0.0], [-0.4, 0.0, 1.0]])


def items(n=4000):
    rng = np.random.default_rng(3)
    factors = rng.multivariate_normal(np.zeros(3), PHI, n)
    belongs = np.repeat(range(3), SIZES)
    values = factors[:, belongs] * 0.75 + rng.normal(size=(n, len(belongs))) * np.sqrt(1 - 0.75**2)
    return pd.DataFrame(values, columns=[f"item {i}" for i in range(len(belongs))]), belongs


@pytest.mark.parametrize("rotation", ["promax (obl)", "oblimin (obl)", "quartimin (obl)"])
def test_factor_correlations_belong_to_the_factors_of_the_loadings(monkeypatch, rotation):
    frame, belongs = items()
    data = Data.initialize_from_dataframe(frame)
    for name in frame:
        data[name].column_type = ColumnType.NUMERIC
    monkeypatch.setattr(DATA_MANAGER, "get_data_from_data_label", lambda data_label, current_result_id: data)
    config = FactorAnalysisStudyConfig(
        column_selector=[list(frame)],
        correlation_method="Pearson",
        method="Principal Axis (PAF)",
        rotation=rotation,
        n_factors=3,
        kaiser_normalization=True,
    )
    result = recalculate_factor_analysis_study(_SILENT_ELEMENTS, FactorAnalysisResult(1, 0, config), lambda value: None)
    tables = {supplement["kind"]: supplement for supplement in result.numeric_supplements()}
    loadings = np.array(result.efa_loadings)
    order = [belongs[int(np.argmax(np.abs(loadings[:, j])))] for j in range(3)]
    assert order != [0, 1, 2]
    assert np.allclose(tables["efa_phi"]["phi"], PHI[np.ix_(order, order)], atol=0.08)
    assert np.allclose(tables["efa_structure"]["structure"], 0.75 * PHI[np.ix_(belongs, order)], atol=0.08)
    assert np.allclose(tables["efa_loadings"]["communalities"], 0.75**2, atol=0.06)


@pytest.mark.parametrize("objective", [OBJECTIVE_ML, OBJECTIVE_ULS])
def test_fit_of_a_model_with_more_than_ten_items(objective):
    frame, belongs = items()
    if objective == OBJECTIVE_ULS:
        frame = frame.apply(lambda column: np.digitize(column, [-1, 0, 1]))
    structure = [[name for name, factor in zip(frame, belongs) if factor == j] for j in range(3)]
    fit = CFASemopyEstimator(structure, objective=objective).fit(frame.to_numpy(), list(frame))
    assert fit.fit_indices_["SRMR"] < 0.02 and fit.fit_indices_["CFI"] > 0.99 and fit.fit_indices_["RMSEA"] < 0.02
    assert np.abs(fit.std_resid_).max() < 0.08


def test_balanced_factor_takes_the_direction_of_its_first_item():
    balanced = np.array([[-0.699, 0.0], [0.7, 0.0], [0.7, 0.01], [-0.7, 0.0], [0.0, -0.6], [0.0, 0.5], [0.0, -0.4]])
    assert factor_directions(balanced).tolist() == [-1.0, -1.0]
    assert factor_directions(balanced * [-1, -1]).tolist() == [1.0, 1.0]


def test_second_order_loadings_follow_the_direction_of_their_factors():
    rng = np.random.default_rng(5)
    general = rng.normal(size=3000)
    data = {}
    for f in range(4):
        factor = 0.7 * general + 0.7 * rng.normal(size=3000)
        for i, sign in enumerate((-1, 1, 1)):  # the first item, which sets the scale, is reverse-worded
            data[f"f{f}i{i}"] = sign * factor + 0.6 * rng.normal(size=3000)
    frame = pd.DataFrame(data)
    structure = [[f"f{f}i{i}" for i in range(3)] for f in range(4)]
    fitted = CFASemopyEstimator(structure, second_order=True).fit(frame.values, list(frame.columns))
    assert all(loading > 0.5 for _, loading in fitted.second_order_loadings_)
