# Exploratory factor analysis

**Exploratory Factor Analysis (EFA)** uncovers the latent factors behind a set of items – 
how many underlying factors a battery reflects, and which items load on which factor. Use it
when you do *not* yet have a hypothesized structure; to test a structure you already have,
see {doc}`confirmatory-factor-analysis`.

## When to use it

To discover how many underlying factors a battery of items reflects, and which items load on
which factor.

## Inputs

- **Variables**: two or more numeric/ordinal items.

## Options

- **Correlation**: **Pearson** (from the raw data) or **Polychoric** (tetrachoric for binary
  items), the latter estimated in-house and better suited to ordinal Likert items. The chosen
  matrix drives the KMO/Bartlett checks, the eigenvalues, and the extraction.
- **Extraction method**: Minimum Residual (MINRES), Maximum Likelihood (ML), or Principal
  Axis (PAF, iterated until the communalities settle).
- **Rotation**: oblimin (default), varimax, promax, quartimax, none, and others (oblique rotations
  such as oblimin allow correlated factors).
- **Factors from**: **Manual** (you type the **Number of factors**), **Kaiser-Guttman** (eigenvalues
  greater than 1), or **Parallel analysis**. The last two set the number from the data. If they
  suggest no factors, one is extracted and a note says so.
- **Factor names**: optional comma-separated labels for the factors (e.g. `Anxiety, Mood`).
  They replace the default `F1`, `F2` … in every table and the loadings heatmap; blank or
  missing entries keep the default for that factor.
- **Kaiser normalization** (varimax and promax rotations), **Verbal indicators in tables** (adds a plain-language column to the
  sampling-adequacy table – a KMO/MSA adequacy word per row and a significance verdict for
  Bartlett), **Number variables**, **Verbal report** (dropdown for how much written interpretation),
  and **Plots**.
- **Sort by factor loadings** sorts the loading table and loading heatmap by each item's strongest
  loading. It is off by default.
- **Show per-item MSA** and **Show eigenvalues table** – both off by default, since these tables
  get long with many items. The overall KMO/Bartlett row is always shown; the scree plot appears with **Plots**.

## Output

- **Suggested number of factors**: a short table with two retention criteria – **Kaiser's
  rule** (the count of eigenvalues greater than 1) and **parallel analysis** (how many observed
  eigenvalues exceed the 95th percentile of the eigenvalues from random, uncorrelated data of the
  same size). Kaiser tends to over-extract, so parallel analysis and the scree plot are usually the
  better guide. Both are always listed, whichever way you set the number of factors.
- **Sampling adequacy**: the overall KMO and Bartlett's test (plus per-item MSA when **Show
  per-item MSA** is on), with plain-language adequacy labels when verbal indicators are on.
- A **scree plot**, and the **eigenvalues** table when **Show eigenvalues table** is on.
- **Factor loadings** with communalities and uniquenesses, plus a loadings **heatmap**.
- **Factor correlations** and a structure matrix for oblique rotations.

## Create a CFA from this solution

The **Create a CFA from this solution** button (at the bottom of the settings) spins off a new
{doc}`confirmatory-factor-analysis` study pre-configured from the current EFA: the same variables
and number of factors, each item assigned to the factor it loads on most strongly, factor
correlation enabled when the rotation was oblique, and the **Unweighted LS (polychoric)** estimator
when the EFA used polychoric correlations (ML otherwise). Run the EFA first so its loadings are
available, then
adjust the generated CFA as needed. The button is unavailable while a factor has fewer than two
items that load on it most strongly; the text below it names that factor. The two studies are independent.

## Notes

- The number of factors cannot exceed the number of variables, and you need enough complete
  cases for a stable solution.
- A **Heywood case** — an item communality above 1 (equivalently a negative uniqueness) — marks
  a statistically improper solution, usually from extracting too many factors, an unstable item,
  or a small sample. At the **Full** verbal-report level the written report flags it and names the
  affected item.
