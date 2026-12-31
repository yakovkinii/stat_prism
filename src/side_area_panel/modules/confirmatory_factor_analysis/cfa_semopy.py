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
import semopy
from scipy.stats import chi2 as _chi2
from semopy.stats import calc_cfi, calc_chi2, calc_dof, calc_nfi, calc_rmsea, calc_tli, get_baseline_model

from src.side_area_panel.modules.common.mathematics.correlation.matrix_smoothing import smooth_to_positive_definite
from src.side_area_panel.modules.common.mathematics.factor_direction import factor_directions
from src.side_area_panel.modules.confirmatory_factor_analysis.categorical_gamma import correlation_gamma
from src.side_area_panel.modules.confirmatory_factor_analysis.cfa_numpy import CFAResultStruct

# Objective labels exposed to the UI -> semopy `obj` argument. New options are APPENDED (never
# reordered) so estimator strings stored in old save files keep resolving.
OBJECTIVE_ML = "Maximum Likelihood (ML)"
OBJECTIVE_DWLS = "Diagonally Weighted LS (DWLS)"
# Ordinal estimator: ULS on the polychoric correlation matrix of the order codes (CFA only).
OBJECTIVE_ULS = "Unweighted LS (polychoric)"
_OBJECTIVE_TO_SEMOPY = {OBJECTIVE_ML: "MLW", OBJECTIVE_DWLS: "DWLS", OBJECTIVE_ULS: "ULS"}
# CFA offers all three; general SEM offers only the continuous estimators (no polychoric path there).
OBJECTIVES = [OBJECTIVE_ML, OBJECTIVE_DWLS, OBJECTIVE_ULS]
SEM_OBJECTIVES = [OBJECTIVE_ML, OBJECTIVE_DWLS]


def _polychoric_matrix_from_codes(codes, names):
    """Full, unit-diagonal polychoric (tetrachoric for binary items) correlation matrix of the
    ordinal order codes, via the same in-house pairwise routine the Reliability / EFA modules use,
    and smoothed to positive-definite with the same shared helper, so a non-positive-definite
    pairwise matrix does not give the ULS fit an improper solution."""
    # Imported inside the function: a module-level import here forms a circular import through
    # correlation_result -> common.result.registry -> correlation_result at load time.
    from src.side_area_panel.modules.common.mathematics.correlation.correlation import calculate_correlations
    from src.side_area_panel.modules.correlation.correlation_result import CorrelationType

    lower, _, _ = calculate_correlations(pd.DataFrame(codes, columns=names), CorrelationType.POLYCHORIC)
    arr = lower.to_numpy(dtype=float)
    arr = np.where(np.isnan(arr), arr.T, arr)  # mirror the filled lower triangle
    np.fill_diagonal(arr, 1.0)
    return smooth_to_positive_definite(arr)


def _column_order(model, names):
    """Positions of ``names`` in semopy's matrices: semopy sorts its variables as text (v0, v1, v10, v2),
    so with more than ten items they are not in the order of the data columns."""
    observed = list(model.vars["observed"])
    return np.ix_(*[[observed.index(name) for name in names]] * 2)


def _fit_report(S, Sigma):
    """SRMR and standardized residuals -- the two quantities semopy's ``calc_stats`` does not
    provide. ``Sigma`` is the fitted model-implied covariance in the order of ``S``, so it
    reflects a second-order factor, cross-loadings and freed residual covariances. SRMR averages
    the squared standardized residuals over the unique (lower-triangle, diagonal-inclusive)
    elements -- p(p+1)/2 of them, the standard definition. The standardized residuals feed the
    heatmap and modification hints."""
    resid = S - Sigma
    r = resid / np.sqrt(np.outer(np.diag(S), np.diag(S)))
    lower = np.tril_indices_from(r)
    srmr = float(np.sqrt(np.mean(r[lower] ** 2)))
    std_resid = resid / np.sqrt(np.outer(np.diag(S), np.diag(Sigma)))
    return srmr, std_resid


def _sb_scaled_chi2(model, naive_chi2, dof):
    """Satorra-Bentler mean-and-variance-adjusted (WLSMV) rescaling of a fit's naive ``N * F``
    statistic, returning ``(scaled_chi2, scaled_dof)``. Under diagonal weighting the naive statistic
    is a mixture of chi-squares (its mean is not the model df), so it must be rescaled to recover an
    approximately chi-square statistic -- this is the statistically valid test for DWLS.

    Uses semopy's own model matrices: ``mx_w`` is the empirical (ADF, fourth-moment) covariance of
    the sample moments Gamma, the DWLS fit weight is ``diag(Gamma)^-1``, and ``calc_sigma_grad``
    gives the model Jacobian Delta. With ``U = W - W Delta (Delta' W Delta)^-1 Delta' W`` the naive
    statistic has mean ``k1 = tr(U Gamma)`` and variance ``2 k2 = 2 tr((U Gamma)^2)``; matching the
    first two moments of a chi-square gives scaled df ``k1^2 / k2`` and scaled statistic
    ``naive * k1 / k2``."""
    if dof <= 0:  # nothing to test; the rescaling would hide it behind a positive df
        return naive_chi2, dof
    _, (m, c) = model.calc_sigma()
    inds = model.inds_triu_sigma
    delta = np.array([g[inds] for g in model.calc_sigma_grad(m, c)]).T  # (n_moments, n_params)
    predictors = _observed_predictors(model)
    if predictors:  # their moments are fitted exactly, as if each had a parameter of its own
        given = np.isin(inds[0], predictors) & np.isin(inds[1], predictors)
        delta = np.hstack([delta, np.eye(len(given))[:, given]])
    gamma = model.mx_w
    weight = np.diag(model.mx_w_inv) if np.ndim(model.mx_w_inv) == 1 else model.mx_w_inv
    wd = weight @ delta
    u = weight - wd @ np.linalg.pinv(delta.T @ wd) @ wd.T
    ug = u @ gamma
    k1 = float(np.trace(ug))
    k2 = float(np.trace(ug @ ug))
    if not (np.isfinite(k1) and np.isfinite(k2)) or k1 <= 0 or k2 <= 0:
        return naive_chi2, dof
    return naive_chi2 * k1 / k2, k1 * k1 / k2


def _scaled_shifted(naive, df, projector, gamma):
    """Scaled-and-shifted robust statistic: a * naive + b with a = sqrt(df / c2), b = df - a * c1,
    c1 = tr(U Gamma), c2 = tr((U Gamma)^2). Matches the mean and variance of chi-square(df)."""
    ug = projector @ gamma
    c1 = float(np.trace(ug))
    c2 = float(np.trace(ug @ ug))
    if c2 <= 0 or not np.isfinite(c2) or df <= 0:
        return naive
    a = np.sqrt(df / c2)
    b = df - a * c1
    return a * naive + b


def _uls_robust_fit_indices(model, sample_cov, codes, srmr, order):
    """Robust (mean-and-variance-adjusted, scaled-shifted) fit indices for the ordinal ULS fit,
    using the categorical Gamma (asymptotic covariance of the polychoric correlations). This is the
    ULSMV solution lavaan reports: the naive N*F statistic is not chi-square distributed for ordinal
    data, so the model and the independence-baseline statistics are rescaled with Gamma restricted to
    the off-diagonal correlation moments (W = I annihilates the just-identified thresholds)."""
    sample_cov = np.asarray(sample_cov, dtype=float)
    codes = np.asarray(codes)
    n = codes.shape[0]
    p = sample_cov.shape[0]
    triu = np.triu_indices(p, 1)
    gamma = correlation_gamma(codes)
    sigma = np.asarray(model.calc_sigma()[0], dtype=float)[order]
    residual = (sample_cov - sigma)[triu]
    naive = (n - 1) * float(np.sum(residual * residual))
    grads = model.calc_sigma_grad(*model.calc_sigma()[1])
    delta = np.array([np.asarray(g)[order][triu] for g in grads]).T
    df = int(round(len(triu[0]) - np.linalg.matrix_rank(delta)))
    projector = np.eye(len(triu[0])) - delta @ np.linalg.pinv(delta.T @ delta) @ delta.T
    chi2_model = _scaled_shifted(naive, df, projector, gamma)

    # Independence baseline: all off-diagonal model correlations zero, no structural parameters, so
    # the residual is the full set of sample correlations and the projector is the identity.
    residual_base = sample_cov[triu]
    naive_base = (n - 1) * float(np.sum(residual_base * residual_base))
    df_base = len(triu[0])
    chi2_base = _scaled_shifted(naive_base, df_base, np.eye(df_base), gamma)

    p_value = float(1 - _chi2.cdf(chi2_model, df)) if df > 0 else np.nan
    rmsea = np.sqrt(max((chi2_model - df) / (df * (n - 1)), 0.0)) if df > 0 else np.nan
    cfi = 1 - max(chi2_model - df, 0.0) / max(chi2_base - df_base, 1e-12) if df_base > 0 else np.nan
    if df > 0 and df_base > 0 and (chi2_base / df_base) != 1:
        tli = (chi2_base / df_base - chi2_model / df) / (chi2_base / df_base - 1)
    else:
        tli = np.nan
    return {
        "Chi-square": float(chi2_model),
        "df": float(df),
        "p-value": p_value,
        "RMSEA": float(rmsea),
        "CFI": float(cfi),
        "TLI": float(tli),
        "SRMR": srmr,
    }


def _uls_robust_loading_se(std_loadings, std_phi, free_positions, factor_pairs, residual_pairs, codes):
    """Robust (ULSMV) standard errors for the standardized loadings, factor correlations and freed
    residual correlations of a first-order ordinal CFA. Builds the analytic Jacobian of the off-
    diagonal model correlations with respect to the free parameters at the standardized solution
    (sigma_ij = (Lambda Phi Lambda')_ij + Psi_ij, residuals touch only the diagonal), then forms the
    ULS sandwich (Delta'Delta)^-1 Delta' (Gamma/N) Delta (Delta'Delta)^-1 with the categorical Gamma.
    Returns (loading_se matrix p x k, {factor_pair: se}, {residual_pair: se}). Matches lavaan ULSMV
    standardizedSolution SEs to the precision of the polychoric estimates."""
    lam = np.asarray(std_loadings, dtype=float)
    phi = np.asarray(std_phi, dtype=float)
    p, k = lam.shape
    n = codes.shape[0]
    triu = list(zip(*np.triu_indices(p, 1)))
    m = phi @ lam.T  # k x p : (Phi Lambda')

    params = [("load", pos) for pos in free_positions]
    params += [("phi", pair) for pair in factor_pairs]
    params += [("psi", pair) for pair in residual_pairs]
    delta = np.zeros((len(triu), len(params)))
    for row, (i, j) in enumerate(triu):
        for col, (kind, obj) in enumerate(params):
            if kind == "load":
                a, f = obj
                value = 0.0
                if a == i:
                    value += m[f, j]
                if a == j:
                    value += m[f, i]
                delta[row, col] = value
            elif kind == "phi":
                f, g = obj
                delta[row, col] = lam[i, f] * lam[j, g] + lam[i, g] * lam[j, f]
            else:  # psi residual correlation
                a, b = obj
                delta[row, col] = 1.0 if {i, j} == {a, b} else 0.0

    gamma = correlation_gamma(codes)
    dtd_inv = np.linalg.pinv(delta.T @ delta)
    acov = dtd_inv @ delta.T @ (gamma / n) @ delta @ dtd_inv
    se_vec = np.sqrt(np.clip(np.diag(acov), 0.0, None))

    loading_se = np.full((p, k), np.nan)
    factor_se = {}
    residual_se = {}
    for col, (kind, obj) in enumerate(params):
        if kind == "load":
            loading_se[obj] = se_vec[col]
        elif kind == "phi":
            factor_se[obj] = se_vec[col]
        else:
            residual_se[obj] = se_vec[col]
    return loading_se, factor_se, residual_se


def _semopy_fit_indices(model, srmr, sample_cov=None, codes=None, order=None):
    """Fit indices from semopy's model, computed the standard (lavaan-style) way so they line up
    with tools such as jamovi and reflect any freed residual covariances.

    For ML this is semopy's own ``calc_stats``. For DWLS the naive ``N * F`` statistic is not
    chi-square distributed, so the model *and* the baseline chi-square are each replaced by their
    Satorra-Bentler mean-and-variance-adjusted (WLSMV) values before the indices are formed. For the
    ordinal ULS (polychoric) fit the robust (ULSMV) statistics are formed from the categorical Gamma.
    SRMR is not part of calc_stats, so it is passed in from the matrix-based computation."""
    name_obj = str(getattr(model.last_result, "name_obj", "")).upper()
    if name_obj == "ULS" and codes is not None and sample_cov is not None:
        return _uls_robust_fit_indices(model, sample_cov, codes, srmr, order)
    is_dwls = name_obj == "DWLS"
    if not is_dwls:
        stats = semopy.calc_stats(model).iloc[0]
        return {
            "Chi-square": float(stats["chi2"]),
            "df": float(stats["DoF"]),
            "p-value": float(stats["chi2 p-value"]),
            "RMSEA": float(stats["RMSEA"]),
            "CFI": min(1.0, float(stats["CFI"])),  # semopy does not limit it
            "TLI": float(stats["TLI"]),
            "SRMR": srmr,
        }

    dof = calc_dof(model)
    chi2_model, dof = _sb_scaled_chi2(model, calc_chi2(model, dof)[0], dof)

    # The baseline (independence) model is refit with the same objective and rescaled the same way,
    # so CFI / TLI compare like with like.
    base = get_baseline_model(model)
    base.fit(obj=model.last_result.name_obj)
    dof_base = calc_dof(base)
    chi2_base, dof_base = _sb_scaled_chi2(base, calc_chi2(base, dof_base)[0], dof_base)

    p_value = float(1 - _chi2.cdf(chi2_model, dof)) if dof > 0 else np.nan
    rmsea = np.sqrt(max((chi2_model / dof - 1) / (model.n_samples - 1), 0.0)) if dof > 0 else np.nan
    cfi = 1 - max(chi2_model - dof, 0.0) / max(chi2_base - dof_base, 1e-12) if dof_base > 0 else np.nan
    if dof > 0 and dof_base > 0:
        a, b = chi2_model / dof, chi2_base / dof_base
        tli = (b - a) / (b - 1) if b != 1 else np.nan
    else:
        tli = np.nan
    return {
        "Chi-square": float(chi2_model),
        "df": float(dof),
        "p-value": p_value,
        "RMSEA": float(rmsea),
        "CFI": float(cfi),
        "TLI": float(tli),
        "SRMR": srmr,
    }


def _observed_predictors(model) -> list:
    """Positions of the observed variables that only predict. Their variances and covariances are taken from
    the data, not estimated."""
    return [i for i, name in enumerate(model.vars["observed"]) if name in model.vars["exogenous"]]


def _independence_statistic(cov) -> float:
    """Chi-square per case of "these variables are uncorrelated"."""
    return float(np.log(np.diag(cov)).sum() - np.linalg.slogdet(cov)[1]) if len(cov) else 0.0


def _log_likelihood(sigma, cov, n) -> float:
    """Normal log-likelihood of ``n`` cases with the covariance matrix ``cov`` under the model's ``sigma``."""
    p = len(cov)
    if not p:
        return 0.0
    return -n / 2 * (p * np.log(2 * np.pi) + np.linalg.slogdet(sigma)[1] + np.trace(np.linalg.solve(sigma, cov)))


def _goodness_of_fit(model, sigma, cov, is_dwls) -> float:
    """GFI: the share of the (weighted) sample moments that the model reproduces."""
    if is_dwls:
        inds = model.inds_triu_sigma
        weight = model.mx_w_inv
        return 1 - float(weight @ (cov - sigma)[inds] ** 2) / float(weight @ cov[inds] ** 2)
    ratio = np.linalg.solve(sigma, cov)
    residual = ratio - np.eye(len(cov))
    return 1 - float(np.trace(residual @ residual) / np.trace(ratio @ ratio))


def calc_sem_stats(model):
    """Fit statistics of a structural equation model as lavaan defines them, in the layout of
    ``semopy.calc_stats``. semopy's own table differs in three ways: it puts the misfit in place of the
    log-likelihood (and so in AIC and BIC), it counts the variances and covariances of observed predictors as
    if the model explained them (degrees of freedom, baseline model), and its GFI repeats the NFI.

    A DWLS chi-square is not chi-square distributed, so it is replaced by its Satorra-Bentler
    mean-and-variance-adjusted (WLSMV) value. DWLS has no likelihood, so there is no AIC or BIC either."""
    stats = semopy.calc_stats(model)
    is_dwls = str(getattr(model.last_result, "name_obj", "")).upper() == "DWLS"
    n, cov = model.n_samples, model.mx_cov
    sigma = model.calc_sigma()[0]
    predictors = _observed_predictors(model)
    block = np.ix_(predictors, predictors)
    p, q = len(cov), len(predictors)
    given = q * (q + 1) // 2
    names = {model.vars["observed"][i] for i in predictors}
    n_params = len(model.param_vals) - sum(  # a covariance of two predictors that the user added is given, too
        parameter.active
        and any(
            place.matrix is model.mx_psi and {model.names_psi[0][i] for i in place.indices} <= names
            for place in parameter.locations
        )
        for parameter in model.parameters.values()
    )
    dof = p * (p + 1) // 2 - given - n_params
    dof_base = p * (p + 1) // 2 - given - (p - q)

    row = stats.iloc[0].copy()
    if is_dwls:
        base = get_baseline_model(model)
        base.fit(obj=model.last_result.name_obj)
        chi2_model, dof_used = _sb_scaled_chi2(model, calc_chi2(model, dof)[0], dof)
        chi2_base, dof_base = _sb_scaled_chi2(base, calc_chi2(base, dof_base)[0], dof_base)
        row = row.drop(["LogLik", "AIC", "BIC"])
    else:
        chi2_model, dof_used = float(row["chi2"]), dof
        chi2_base = float(row["chi2 Baseline"]) - n * _independence_statistic(cov[block])
        log_likelihood = _log_likelihood(sigma, cov, n) - _log_likelihood(cov[block], cov[block], n)
        row["LogLik"] = log_likelihood
        row["AIC"] = 2 * n_params - 2 * log_likelihood
        row["BIC"] = np.log(n) * n_params - 2 * log_likelihood
    row["DoF"] = dof_used
    row["DoF Baseline"] = dof_base
    row["chi2"] = chi2_model
    row["chi2 p-value"] = float(_chi2.sf(chi2_model, dof_used)) if dof > 0 else np.nan
    row["chi2 Baseline"] = chi2_base
    row["CFI"] = min(1.0, calc_cfi(model, dof_used, chi2_model, dof_base, chi2_base))
    row["TLI"] = calc_tli(model, dof_used, chi2_model, dof_base, chi2_base)
    row["RMSEA"] = calc_rmsea(model, chi2_model, dof_used) if dof > 0 else np.nan
    row["NFI"] = calc_nfi(model, chi2_model, chi2_base)
    row["GFI"] = _goodness_of_fit(model, sigma, cov, is_dwls)
    row["AGFI"] = 1 - p * (p + 1) / 2 / dof * (1 - row["GFI"]) if dof > 0 else np.nan
    return pd.DataFrame([row], index=stats.index)


class CFASemopyEstimator:
    """CFA via semopy. Produces a :class:`cfa_numpy.CFAResultStruct`."""

    # Name of the general (second-order) factor added when second_order is on.
    SECOND_ORDER = "G"

    def __init__(
        self,
        structure,
        allow_factor_correlation=True,
        objective=OBJECTIVE_ML,
        second_order=False,
        residual_correlations=None,
        **_ignored,
    ):
        self.structure = structure
        self.allow_factor_correlation = allow_factor_correlation
        self.objective = objective
        # A single second-order factor loading on every first-order factor (needs >= 3 factors to
        # be identified). semopy backend only.
        self.second_order = second_order
        # Item pairs whose residual covariance is freed: [[item_a, item_b], ...].
        self.residual_correlations = residual_correlations or []

    def _model_description(self, factor_names, present, residual_pairs=None):
        lines = []
        for name, indicators in zip(factor_names, present):
            lines.append(f"{name} =~ " + " + ".join(indicators))
        if self.second_order and len(factor_names) >= 3:
            # Higher-order factor explaining the first-order factors' covariances.
            lines.append(f"{self.SECOND_ORDER} =~ " + " + ".join(factor_names))
        elif not self.allow_factor_correlation and len(factor_names) > 1:
            # Orthogonal model: fix every factor covariance to 0 (semopy correlates by default).
            for i in range(len(factor_names)):
                for j in range(i + 1, len(factor_names)):
                    lines.append(f"{factor_names[i]} ~~ 0*{factor_names[j]}")
        # Free the residual covariance of each requested item pair (measurement errors correlate).
        for alias_a, alias_b in residual_pairs or []:
            lines.append(f"{alias_a} ~~ {alias_b}")
        return "\n".join(lines)

    def fit(self, X, var_names=None):
        X = np.asarray(X, dtype=float)
        if np.isnan(X).any():
            X = X[~np.isnan(X).any(axis=1)]
        n_samples, n_vars = X.shape
        if var_names is None:
            var_names = [f"x{i + 1}" for i in range(n_vars)]

        # semopy's model syntax cannot handle real column names that contain spaces, "+", digits
        # or punctuation (survey items are whole sentences). Fit on safe positional aliases
        # (v0, v1, …) and map the parsed estimates back by position.
        aliases = [f"v{i}" for i in range(n_vars)]
        alias_of = {var_names[i]: aliases[i] for i in range(n_vars)}
        alias_index = {aliases[i]: i for i in range(n_vars)}

        factor_names = [f"F{i + 1}" for i in range(len(self.structure))]
        present = []
        for j, factor_vars in enumerate(self.structure):
            cols = [alias_of[v] for v in factor_vars if v in alias_of]
            if len(cols) < 2:
                raise ValueError(f"Factor {j + 1} must have at least 2 variables for identification.")
            present.append(cols)

        # Map requested residual-correlation pairs to their aliases, keeping only pairs whose
        # two (distinct) items are both in the model.
        residual_pairs = []
        for pair in self.residual_correlations:
            try:
                item_a, item_b = pair[0], pair[1]
            except (TypeError, IndexError):
                continue
            if item_a in alias_of and item_b in alias_of and item_a != item_b:
                residual_pairs.append((alias_of[item_a], alias_of[item_b]))

        model = semopy.Model(self._model_description(factor_names, present, residual_pairs))
        obj = _OBJECTIVE_TO_SEMOPY.get(self.objective, "MLW")
        uls_codes = None
        if self.objective == OBJECTIVE_ULS:
            # Ordinal estimator: fit ULS on the in-house polychoric correlation matrix of the order
            # codes (no standardization, no face-value casting). semopy cannot run DWLS from a cov
            # matrix (it needs the raw data for the ADF weight), so ULS is used; the robust (ULSMV)
            # fit indices are then formed from the categorical Gamma (see _uls_robust_fit_indices).
            uls_codes = np.asarray(X)
            S = _polychoric_matrix_from_codes(X, aliases)
            res = model.fit(cov=pd.DataFrame(S, index=aliases, columns=aliases), n_samples=n_samples, obj="ULS")
        else:
            # Standardize (fit on the correlation matrix) -- matches cfa_numpy so factor variances are 1.
            col_std = X.std(axis=0, ddof=0)
            col_std[col_std == 0] = 1.0
            X = (X - X.mean(axis=0)) / col_std
            S = np.cov(X, rowvar=False, bias=True)
            res = model.fit(pd.DataFrame(X, columns=aliases), obj=obj)
        converged = bool(getattr(res, "success", True))
        message = str(getattr(res, "name_method", obj))

        insp = model.inspect(std_est=True)

        # Parse the estimates into the L / phi / uniq matrices this app reports on. Indicators
        # come back as aliases; factors keep their F1/F2/G names.
        n_factors = len(factor_names)
        factor_index = {f: j for j, f in enumerate(factor_names)}
        L = np.zeros((n_vars, n_factors))  # raw (unstandardized) loadings, used for uniqueness fill
        std_L = np.zeros((n_vars, n_factors))  # standardized loadings (reported), from semopy
        loading_se = np.full((n_vars, n_factors), np.nan)
        phi = np.eye(n_factors)  # raw factor covariance, used only for the uniqueness fill below
        std_phi = np.eye(n_factors)  # standardized factor correlations (reported), from semopy
        uniq = np.full(n_vars, np.nan)
        second_order = {}  # first-order factor name -> standardized loading on G

        for _, row in insp.iterrows():
            lval, op, rval = row["lval"], row["op"], row["rval"]
            est = _to_float(row.get("Estimate"))
            # semopy's own standardized estimate (raw * factor SD / indicator SD): the correct
            # standardized loading (~ -1..1). Deriving it as L / sqrt(diag(Sigma)) drops the factor
            # SD and inflates it whenever a factor's variance is not 1 (e.g. with DWLS).
            est_std = _to_float(row.get("Est. Std"))
            se = _to_float(row.get("Std. Err"))

            if op in ("=~", "~"):
                # semopy reports a loading as "indicator ~ factor" (op '~', indicator on the left);
                # accept either operator and either orientation so parsing is convention-proof.
                if lval in factor_index and rval in alias_index:
                    factor, indicator = lval, rval
                elif rval in factor_index and lval in alias_index:
                    factor, indicator = rval, lval
                else:
                    factor = indicator = None
                if factor is not None:
                    L[alias_index[indicator], factor_index[factor]] = est
                    std_L[alias_index[indicator], factor_index[factor]] = est_std
                    loading_se[alias_index[indicator], factor_index[factor]] = se
                    continue
                # Second-order loading: the general factor G on a first-order factor.
                if lval == self.SECOND_ORDER and rval in factor_index:
                    second_order[rval] = est_std
                elif rval == self.SECOND_ORDER and lval in factor_index:
                    second_order[lval] = est_std
            elif op == "~~":
                if lval in alias_index and rval == lval:
                    uniq[alias_index[lval]] = est  # residual (unique) variance
                elif lval in factor_index and rval in factor_index and lval != rval:
                    i, j = factor_index[lval], factor_index[rval]
                    phi[i, j] = phi[j, i] = est
                    std_phi[i, j] = std_phi[j, i] = est_std

        # Fill any uniqueness semopy did not report from the model-implied common variance.
        for i in range(n_vars):
            if np.isnan(uniq[i]):
                uniq[i] = max(1.0 - float(L[i] @ phi @ L[i].T), 1e-6)
        uniq = np.clip(uniq, 1e-6, None)

        # Give each factor its reporting direction (the sign is arbitrary; Sigma is invariant).
        directions = factor_directions(std_L)
        L *= directions
        std_L *= directions
        std_phi *= np.outer(directions, directions)
        if second_order:
            on_general = np.array([[second_order.get(name, 0.0)] for name in factor_names]) * directions[:, None]
            on_general *= factor_directions(on_general)
            second_order = {name: float(on_general[factor_index[name], 0]) for name in second_order}
            # The factors correlate only through the general one: r = product of their loadings on it.
            std_phi = on_general @ on_general.T
            np.fill_diagonal(std_phi, 1.0)

        # Robust (ULSMV) standard errors for the first-order ordinal model: replace semopy's naive
        # loading SEs with the categorical-Gamma sandwich at the standardized solution. Second-order
        # models (where the factor correlations are themselves structured) keep the naive SEs.
        if self.objective == OBJECTIVE_ULS and uls_codes is not None and not self.second_order:
            free_positions = [
                (alias_index[alias_of[v]], j)
                for j, factor_vars in enumerate(self.structure)
                for v in factor_vars
                if v in alias_of
            ]
            factor_pairs = (
                [(a, b) for a in range(n_factors) for b in range(a + 1, n_factors)]
                if self.allow_factor_correlation
                else []
            )
            residual_pairs_idx = [
                (alias_index[a], alias_index[b]) for a, b in residual_pairs if a in alias_index and b in alias_index
            ]
            robust_se_std, _, _ = _uls_robust_loading_se(
                std_L, std_phi, free_positions, factor_pairs, residual_pairs_idx, uls_codes
            )
            # The downstream significance stars form z = raw loading / SE, so express the robust SE
            # on the raw loading scale (the z statistic is invariant to the loading's scale: the
            # standardization multiplies the loading and its SE by the same factor).
            with np.errstate(divide="ignore", invalid="ignore"):
                raw_scale = np.where(np.abs(std_L) > 1e-12, np.abs(L) / np.abs(std_L), np.nan)
            loading_se = robust_se_std * raw_scale

        order = _column_order(model, aliases)
        sigma_model = model.calc_sigma()[0][order]
        srmr, std_resid = _fit_report(S, sigma_model)
        # Fit indices come from semopy (ML) or the Satorra-Bentler scaling (DWLS). If that raises,
        # the study fails and shows an error -- no silent fallback to an invalid matrix computation.
        fit_indices = _semopy_fit_indices(model, srmr, sample_cov=S, codes=uls_codes, order=order)

        second_order_loadings = None
        if self.second_order and second_order:
            second_order_loadings = [(name, second_order[name]) for name in factor_names if name in second_order]

        return CFAResultStruct(
            L,
            std_phi,
            uniq,
            fit_indices,
            converged,
            message,
            std_L,
            std_resid,
            loading_se,
            second_order_loadings=second_order_loadings,
        )


def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return np.nan
