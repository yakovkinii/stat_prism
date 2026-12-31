# Descriptive statistics

```{image} ../_static/img/descriptive.png
:align: right
:width: 240px
:alt: Distribution plot example
```

Summarizes one or more variables (central tendency, spread, distribution shape) and can also
produce frequency tables, normality tests, and a range of plots.

## When to use it

To describe your sample before (or alongside) inferential tests: means and standard
deviations for numeric variables, counts for categories, and figures that show each
variable's distribution.

## Inputs

- **Variables**: the columns to summarize. Numeric columns get a full quantitative summary;
  ordinal columns get order-based statistics (and a mean / SD / normality test when their
  categories are numeric — see Notes); nominal columns get frequency tables and category charts.
- **Grouping Column (optional)**: a categorical column to split every summary by group.

## Options

Tables
: **Extended numeric stats** adds the median, quartiles, skewness, kurtosis, and more to
  the basic N / missing / mean / SD / minimum / maximum. **Categorical frequency table** lists category counts (for categorical
  variables, split by group when grouping is set). **Ordinal frequency table** (off by default)
  adds the same count table for ordinal variables, with the rows in their defined order.
  **Numeric frequency table** (off by default) also treats exact numeric values
  as categories for frequency tables and category plots.
  **Normality test** runs Shapiro–Wilk,
  Kolmogorov–Smirnov (Lilliefors-corrected), or Anderson–Darling, with optional verbal
  indicators of normality.

Plots
: **Distribution plots** (histogram, with an optional KDE smoothing curve and control over bin
  width), **Box plots** (optionally labeling outliers), **Q-Q plots**, **Frequency bar charts**, and
  **Pie charts** (click a chart to set its colors, legend and shape). Ordinal variables can also get a pie chart in their defined order.

Verbal output
: Two independent controls. **Verbal indicators in tables** adds in-table verbal columns (for
  example a *Normal?* conclusion in the normality table). **Verbal report** is a dropdown that
  sets how much written prose is added – the outlier report, normality summary, and
  grouped-frequency summary: **None**, **Headline**, **Key findings** / **Significant only** (in the normality
  summary, only the non-normal variables), or **Full** (every variable).

Other
: **Number variables in tables** for compact wide tables.

## Output

- A **numeric summary** table (per group when grouping is on).
- An **outlier report** beneath the summary (when the plain-language summary is on), naming
  each outlier and listing their IDs for follow-up.
- A **normality** table (if requested).
- **Frequency** tables and the requested **plots**.

## Notes

- Ordinal columns always get order-based statistics — median, quartiles, min and max — shown
  as their category labels. The mean, SD and normality test are
  numeric-only: they are computed for an ordinal column **only when its categories are numeric**,
  using those face values, and that row is flagged with a note. An ordinal column with
  non-numeric categories shows no mean/SD and is not normality-tested. Frequency tables and pie
  charts keep the original labels and order.
- Pie charts always use a legend. Their look is set in the settings of the plot: colors, percents and
  counts in the legend, donut hole, slice gap, outline width, shadow, pattern fill, and legend spacing.
- Histogram bars are centered on whole numbers when they are narrow enough, and start at the lowest
  value otherwise. **Manual bin reference** centers one of the bars on the value you enter instead.
- Bin-width and KDE controls only apply when the distribution plot is shown. If the manual bin width
  is far too small for the data, the plot is replaced by a note asking for a larger one.
