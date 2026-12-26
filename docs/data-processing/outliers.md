# Outliers

Finds rows with unusual values and lets you decide which to remove.

## What counts as unusual

**Scope** sets what each value is compared with:

- **Per column**: a row is flagged when its value on **any** selected column is an outlier in the
  whole sample.
- **Within groups**: the same, but each value is compared with **its own group**. Choose a grouping
  column. Useful when groups differ in level or spread.
- **Multivariate**: a row is flagged when its *combination* of values is unusual, even if each value
  on its own is not. Select two or more columns. The measure is the **Mahalanobis distance**, which
  accounts for the correlations between the columns; the limit is the chi-square value at 95%, with
  as many degrees of freedom as there are columns. A column that follows from the others, such as a
  total next to its items, does not count.

For the first two scopes, **Method** sets the limits:

- **IQR**: outside Q1 − 1.5×IQR … Q3 + 1.5×IQR.
- **Z-score**: |z| > 3.

## Choosing what to remove

Flagged rows are listed under **Remove:** with the reason: the value and the limit it crosses, or the
distance. Nobody is removed until you tick them, because an extreme value can be legitimate; **All**
ticks the whole list. The table shows the removed rows in **red**. Switch the step off on its card to
keep all rows.

```{note}
Projects saved before version 1.4.0 keep their old behavior: there every flagged row is removed
except the unticked ones.
```
