# Contingency tables

Cross-tabulates two categorical variables and tests whether they are associated.

## When to use it

To relate two categorical questions: for example, region by preference, or gender by a
yes/no outcome.

## Inputs

- **Variable 1**: one categorical column (the table's rows).
- **Variable 2**: a second categorical column (the table's columns).

## Options

- **Continuity correction**: applies Yates' correction (2×2 tables only).
- **Effect size**: Cramér's V / phi.
- **Percentages**: adds a percentages table normalized by **row**, **column**, or **total**
  (or *None* to hide it).
- **Post-hoc residuals**: when the chi-square test is significant, adds a table of
  **adjusted standardized residuals**; cells with |z| > 1.96 (shown in bold) are the ones
  driving the association. **Bonferroni-adjust residual flags** raises that threshold to the
  critical value for α split across all cells, so a flag by chance is rare.
- **Verbal indicators**: in-table verbal columns (a *Significant?* conclusion and effect-size
  magnitude).
- **Verbal report**: dropdown for how much written interpretation to add (None / Headline / Key
  findings / Significant only / Full).
- **Paired data (symmetry test)**: for a square table of the same categories measured twice,
  adds a symmetry test (McNemar / Bowker). When fewer than 25 answers changed in a 2×2 table, the exact
  McNemar test is used, which has a *p* but no χ².
- **Plots**: a distribution chart of the cross-tabulation.

## Output

- The **counts** table (the cross-tabulation).
- A **chi-square** test of independence with df and *p*, plus an effect size.
- **Fisher's exact** test, reported whenever a 2×2 table has a low expected count (where
  chi-square is unreliable), independently of the verbal-report setting.
- Optional plot.

## Notes

- Both variables need at least two categories with data.
- Blank answers form a category of their own, shown as `—`; remove them (e.g. with **Filter**) if you
  do not want them as a row/column.
