# Regression

```{image} ../_static/img/regression.png
:align: right
:width: 240px
:alt: Regression plot example
```

Predicts one outcome from one or more predictors, with optional moderation and mediation.
Three model types are available: **linear (OLS)** for a numeric outcome, **binary logistic**
for a two-category outcome, and **multinomial logistic** for an unordered outcome with three
or more categories.

## When to use it

To model how an outcome depends on several variables at once – for example, predicting a
test score from age and income – and to estimate each predictor's unique contribution.

## Inputs

- **Dependent**: the outcome: numeric for linear, two categories for binary logistic, or
  three-plus categories for multinomial logistic. The logistic models accept a text column.
- **Independent**: one or more predictors.
- **Moderator Variable (optional)**: adds an interaction (moderation model).
- **Mediator Variable (optional)**: fits a mediation model with indirect paths.

Moderation and mediation are mutually exclusive.

## Options

- **Model**: Linear (OLS), Logistic (binary), or Multinomial (logistic).
- **Standardized coefficients**: reports standardized (β) alongside unstandardized
  estimates (linear model).
- **Diagnostics**: an influence table (**Mahalanobis distance**, **Cook's distance**,
  **leverage**, **studentized residuals**, listing the observations that exceed the usual
  cut-offs, up to 20 with the largest Cook's distance) plus the **Durbin–Watson** autocorrelation statistic and residual plots. This is
  a *report only* – nothing is excluded from the model.
- **Verbal indicators** (in-table columns), **Verbal report** (dropdown for how much written
  interpretation: None / Headline / Key findings / Significant only / Full), and **Plots**.

## Output

- A **model fit** table (R², adjusted R², F, *p* for OLS; pseudo-R² and a likelihood-ratio
  χ² for the logistic models).
- A **coefficients** table (estimates, standard errors, *t*/*z*, *p*, CIs; standardized if
  requested; odds ratios for logistic). The multinomial model reports one coefficient block
  per non-reference category, each compared against the first category as the baseline.
- **Path tables** for mediation (plus an **X → M → Y path diagram** for a single-predictor
  mediation when plots are on – with arrow-color, label-size and spread controls), **diagnostics**
  when enabled, and a plot. The indirect effect a·b is reported with a **bootstrap 95% confidence
  interval** (percentile method, Preacher–Hayes), so it carries an inferential test rather than a
  bare point estimate; the interval appears in the written report and on the path diagram.
- **Plots.** With a single predictor the plot is a scatter with the fitted line (plus simple slopes
  / mediation paths where relevant). With **several predictors** there is no 2-D scatter, so an
  **observed-vs-predicted** plot is drawn instead (each point is a case, plotted as its actual
  outcome against the model's prediction; points near the 45° line indicate a good fit).
  With a moderator, the lines are drawn for its mean and one SD below and above, on the predictor's
  original scale. With a mediator, the plot shows the direct and the total effect, each with the standard-error
  band of its line.

If a predictor tells the outcome groups of a logistic or multinomial model apart (almost) perfectly, the
coefficients have no finite values. The study then names the problem instead of showing a table.

## Using categorical predictors

Regression accepts only **numeric / ordinal** predictors. To include a **nominal** variable
(e.g. region), first convert it with **One-Hot Encoding** (see
{doc}`../data-processing/onehot`); the resulting 0/1 indicator columns can then be selected
as predictors.

## Notes

- Rows with any missing value in the used columns are dropped (list-wise).
- A predictor literally named `const` is not allowed (the model adds its own intercept).
- In a **moderation** model the predictors and the moderator are **mean-centered** before the
  interaction term is formed (Aiken & West). This removes the artifactual (non-essential)
  multicollinearity a raw product carries, and each lower-order coefficient becomes the effect at
  the mean of the other predictor. The interaction's own magnitude and the model's predictions are
  unchanged; the interaction term has no standardized coefficient (it is shown as a dash).
