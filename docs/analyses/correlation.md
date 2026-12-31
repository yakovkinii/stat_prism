# Correlation

```{image} ../_static/img/correlation.png
:align: right
:width: 240px
:alt: Correlation heatmap example
```

Measures how strongly variables move together, as a correlation matrix with significance
and (where defensible) confidence intervals.

## When to use it

To quantify the association between two or more variables – for example, whether higher
scores on one item go with higher scores on another.

## Inputs

- **Variables**: two or more columns for the main matrix.
- **Control for (optional)**: turns the analysis into a **partial correlation**,
  holding these constant (Pearson or Spearman only).
- **Correlate with (optional)**: produces a rectangular **cross** matrix of the first
  set against the second, instead of a square matrix.

## Options

Coefficient
: **Pearson** (linear), **Spearman** and **Kendall** / **Kendall tau-c** (rank-based),
  **Phi** / **Tetrachoric** (binary), **Polychoric** (ordinal).

Table
: **Compact** vs full layout (full layout is the default); **Confidence intervals** (95%, via
  the Fisher-z transform for Pearson and Spearman); **p-value correction** for the many pairwise
  tests in the matrix – **None**, **Holm**, or **FDR (BH)** (Benjamini–Hochberg); **Number variables**
  for wide matrices.

Verbal report
: How much plain-language interpretation to write, as a single dropdown – **None**,
  **Headline**, **Key findings** (only strong correlations), **Significant only**, or **Full** (also names the non-significant pairs).
  The amount of prose scales with how much there is to say.

Plots
: **Heatmap** of the matrix, and pairwise **scatter plots** with a regression line and its
  standard-error band. **Plot only significant correlations** trims the pairwise plots. The
  heatmap's **color scale** is selectable in its plot settings (blue-white-red by default, plus
  other two-sided and one-sided scales, including colorblind-safe ones and grays).

## Output

- The **correlation matrix** with coefficients, significance, degrees of freedom, and
  optional CIs.
- A **verbal report** describing each association.
- Optional **heatmap** and **scatter** figures.

## Notes

- Confidence intervals are shown only for the coefficients where they are statistically
  defensible: Pearson and Spearman (the Spearman interval uses the Bonett–Wright standard error).
  The others show none.
- A **p-value correction** is off by default. When set to Holm or FDR, all the pairwise
  significance values in the matrix are adjusted together as one family, and a note records which
  method was applied. This also covers the matrix of two sets (**Correlate with**).
- A column with **no variance** (a single repeated value) has an undefined correlation; its
  cells show a dash (—) and a note explains why.
- Choosing Pearson on ordinal data shows a note, since rank-based coefficients are
  usually more appropriate there.
- For the **tetrachoric** coefficient the significance p-value comes from a likelihood-ratio test
  (the G² test of independence, df = 1), which stays valid even at the boundary (for example, a
  zero cell or a near-perfect association), where a Wald test would break down. Its reported df is
  therefore 1, not *n* − 2.
