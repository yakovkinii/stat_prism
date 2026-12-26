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
from scipy.optimize import minimize_scalar
from scipy.stats import chi2, chi2_contingency, multivariate_normal, norm

from src.common.compute_cache import cached_compute


def phi_coefficient(var1, var2):
    contingency_table = pd.crosstab(var1, var2)
    # No Yates correction so |phi| matches the standard ad-bc definition for 2x2 tables.
    chi2, p_value, dof, _ = chi2_contingency(contingency_table, correction=False)
    n = contingency_table.sum().sum()
    phi = np.sqrt(chi2 / n)
    # sqrt() is always non-negative; for a 2x2 table phi has a sign (direction of the
    # association), given by the sign of the cross-product (ad - bc).
    if contingency_table.shape == (2, 2):
        values = contingency_table.values
        a, b = values[0, 0], values[0, 1]
        c, d = values[1, 0], values[1, 1]
        if (a * d - b * c) < 0:
            phi = -phi
    return phi, p_value, dof


def phi_correlation_table(df):
    cols = df.columns
    corr_matrix = pd.DataFrame(np.zeros((len(cols), len(cols))), index=cols, columns=cols)

    for i in range(len(cols)):
        for j in range(i, len(cols)):
            corr, _, _ = phi_coefficient(df[cols[i]], df[cols[j]])
            corr_matrix.iloc[i, j] = corr
            corr_matrix.iloc[j, i] = corr
    return corr_matrix


@cached_compute
def tetrachoric_corr_2x2_table(table):
    """
    Estimate tetrachoric correlation from a 2x2 contingency table.
    Returns:
        rho_est: Estimated tetrachoric correlation
        se: Standard error of the estimate
        p_value: Two-tailed p-value
        df: Degrees of freedom
    """
    assert table.shape == (2, 2), "Input must be a 2x2 table"

    # Proportions in each cell
    a, b = table[0, 0], table[0, 1]
    c, d = table[1, 0], table[1, 1]
    n = a + b + c + d

    # Marginal proportions with epsilon to prevent 0 or 1
    epsilon = 1e-6
    p1 = (a + b) / n
    p2 = (a + c) / n
    p1 = np.clip(p1, epsilon, 1 - epsilon)
    p2 = np.clip(p2, epsilon, 1 - epsilon)

    # Function to compute the negative log likelihood
    def neg_log_likelihood(rho):
        rho = float(rho)  # minimize_scalar passes a plain float

        # Inverse of CDF of the marginal proportions (used as thresholds)
        phi_a = norm.ppf(p1)
        phi_b = norm.ppf(p2)

        # Define the covariance matrix for the bivariate normal distribution
        cov_matrix = np.array([[1, rho], [rho, 1]])

        # Compute probabilities for each quadrant of the 2x2 table
        try:
            prob_11 = multivariate_normal.cdf([phi_a, phi_b], mean=[0, 0], cov=cov_matrix)
        except np.linalg.LinAlgError:
            return np.inf  # Return a large value if covariance matrix is not positive definite

        prob_10 = norm.cdf(phi_a) - prob_11
        prob_01 = norm.cdf(phi_b) - prob_11
        prob_00 = 1 - prob_11 - prob_10 - prob_01

        # Ensure all probabilities are positive and finite
        probs = [prob_11, prob_10, prob_01, prob_00]
        if any([p <= 0 or not np.isfinite(p) for p in probs]):
            return np.inf

        # Log likelihood
        return -(a * np.log(prob_11) + b * np.log(prob_10) + c * np.log(prob_01) + d * np.log(prob_00))

    # Bounded scalar search (Brent). A gradient-based optimizer (L-BFGS-B from x0=0) frequently
    # got stuck at the start: multivariate_normal.cdf is only ~1e-8 accurate, so the
    # finite-difference gradient near 0 underflowed and the estimate stayed exactly 0.
    result = minimize_scalar(neg_log_likelihood, bounds=(-1 + epsilon, 1 - epsilon), method="bounded")

    rho_est = float(result.x)  # Estimated correlation

    # Asymptotic SE from the 2x2 multinomial Fisher information. Each cell probability changes with
    # rho by +/- the bivariate-normal density at the threshold corner (h, k), so the information is
    # I = n * density(h, k; rho)^2 * sum(1 / p_ij) and SE = 1 / sqrt(I). (The old 1/(sqrt(n)(1-r^2))
    # was not the tetrachoric SE and gave unreliable p-values.)
    h, k = norm.ppf(p1), norm.ppf(p2)
    density = np.exp(-(h**2 - 2 * rho_est * h * k + k**2) / (2 * (1 - rho_est**2))) / (
        2 * np.pi * np.sqrt(1 - rho_est**2)
    )
    p11 = float(multivariate_normal.cdf([h, k], mean=[0, 0], cov=[[1, rho_est], [rho_est, 1]]))
    cells = np.clip([p11, norm.cdf(h) - p11, norm.cdf(k) - p11, 1 - norm.cdf(h) - norm.cdf(k) + p11], epsilon, None)
    information = n * density**2 * float(np.sum(1.0 / cells))
    se = 1.0 / np.sqrt(information) if information > 0 else np.nan

    # Significance by a likelihood-ratio test of H0: rho = 0, not a Wald z = rho/se. With the
    # thresholds fixed at the marginals, rho carries the table's single remaining degree of freedom,
    # so this LR equals the G^2 likelihood-ratio test of independence (matching R's DescTools::GTest).
    # Unlike the Wald test it stays well-defined at the boundary (a zero cell drives rho -> 1, where
    # the asymptotic SE diverges and a Wald p collapses to ~1 for a near-perfect association).
    lr_stat = max(2.0 * (neg_log_likelihood(0.0) - neg_log_likelihood(rho_est)), 0.0)
    p_value = float(chi2.sf(lr_stat, df=1)) if np.isfinite(lr_stat) else np.nan
    # The reported p comes from the 1-df likelihood-ratio test above, so the displayed df must be 1
    # to match it (it is not the n-2 of a Pearson t-test). df is used only for display, not in any
    # downstream computation.
    df = 1

    return rho_est, se, p_value, df


def tetrachoric_corr_matrix(df):
    cols = df.columns
    n_cols = len(cols)
    corr_matrix = pd.DataFrame(np.zeros((n_cols, n_cols)), index=cols, columns=cols)
    p_value_matrix = pd.DataFrame(np.zeros((n_cols, n_cols)), index=cols, columns=cols)
    se_matrix = pd.DataFrame(np.zeros((n_cols, n_cols)), index=cols, columns=cols)
    df_matrix = pd.DataFrame(np.zeros((n_cols, n_cols)), index=cols, columns=cols)

    for i in range(n_cols):
        for j in range(i, n_cols):
            # Create a 2x2 contingency table for the two variables
            table = pd.crosstab(df.iloc[:, i], df.iloc[:, j]).values
            if table.shape == (2, 2):
                rho_est, se, p_value, df_value = tetrachoric_corr_2x2_table(table)
                corr_matrix.iloc[i, j] = rho_est
                corr_matrix.iloc[j, i] = rho_est
                p_value_matrix.iloc[i, j] = p_value
                p_value_matrix.iloc[j, i] = p_value
                se_matrix.iloc[i, j] = se
                se_matrix.iloc[j, i] = se
                df_matrix.iloc[i, j] = df_value
                df_matrix.iloc[j, i] = df_value
            else:
                corr_matrix.iloc[i, j] = np.nan
                corr_matrix.iloc[j, i] = np.nan
                p_value_matrix.iloc[i, j] = np.nan
                p_value_matrix.iloc[j, i] = np.nan
                se_matrix.iloc[i, j] = np.nan
                se_matrix.iloc[j, i] = np.nan
                df_matrix.iloc[i, j] = np.nan
                df_matrix.iloc[j, i] = np.nan

    return corr_matrix, p_value_matrix, se_matrix, df_matrix
