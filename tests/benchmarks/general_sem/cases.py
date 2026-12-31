from __future__ import annotations

from pathlib import Path

import pandas as pd

DATA_PATH = Path(__file__).resolve().parent / "data" / "sem_data.csv"


def sem_data() -> pd.DataFrame:
    # 6 items, two latent factors (F1 = v1-v3, F2 = v4-v6) where F2 depends on F1 (standardized path
    # ~0.5), so the structural coefficient is well away from zero. Read identically by Python and R.
    return pd.read_csv(DATA_PATH)


# One ML SEM: measurement model for F1, F2 plus a structural regression F2 ~ F1. Standardized loadings
# and the structural path match lavaan closely; fit indices carry the same convention caveats as CFA.
CASES = [
    {"study": "sem_fit", "kind": "sem_fit"},
    {"study": "sem_params", "kind": "sem_params"},
    # Covariance (undirected ~~) path between the two factors instead of a regression.
    {"study": "sem_covariance", "paths": [{"from": "F1", "to": "F2", "type": "~~"}], "kind": "sem_params"},
    # DWLS estimator (robust): semopy DWLS on the standardized values + WLSMV-scaled fit indices.
    {"study": "sem_dwls_fit", "estimator": "Diagonally Weighted LS (DWLS)", "kind": "sem_fit"},
    # Observed columns that predict a factor and another column.
    {
        "study": "sem_predictor_fit",
        "structure": [["v1", "v2", "v3"]],
        "paths": [
            {"from": "v5", "to": "F1", "type": "~"},
            {"from": "v6", "to": "F1", "type": "~"},
            {"from": "F1", "to": "v4", "type": "~"},
            {"from": "v5", "to": "v4", "type": "~"},
        ],
        "kind": "sem_fit",
    },
]
