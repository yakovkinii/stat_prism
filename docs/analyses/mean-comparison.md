# Comparing groups (t-test / ANOVA)

```{image} ../_static/img/mean-comparison.png
:align: right
:width: 240px
:alt: Group comparison plot example
```

Compares a numeric measure across **independent groups** and routes automatically to the
right test family: two groups → a t-test, three or more → ANOVA.

## When to use it

When a grouping variable splits respondents into separate groups (e.g. passed vs. failed,
or region A/B/C) and you want to know whether a measure differs between them.

## Inputs

- **Variable(s)**: the numeric measure(s) to compare. You can list several.
- **Grouping Column**: exactly one categorical column defining the groups.

## Options

Method
: **Detect automatically**, **Parametric homogeneous** (Student's t / standard ANOVA),
  **Parametric inhomogeneous** (Welch's), or **Non-parametric** (Mann–Whitney for two
  groups / Kruskal–Wallis for more).

Assumption checks
: **Auto / Yes / No** – runs checks such as Levene's test for equal variances and a
  normality check. (With *Detect automatically*, assumption checks must be on so the method
  can be chosen.)

Other
: **Effect size** (Cohen's *d* for two groups; η² **and the less upward-biased ω²** for one-way
  ANOVA), **Confidence
  intervals**, handling of **missing grouping values**, **Verbal indicators** (in-table
  columns), **Verbal report** (dropdown for how much written interpretation: None / Headline / Key
  findings / Significant only / Full), **Number variables**, and **Plots**. When plots are on,
  **Plot significant only** is on by default and limits distribution/box plots to variables
  whose selected test is significant. **Group means with 95% CI** adds a plot of the mean of each group
  with its confidence interval, in front of the answers of all respondents. **Manual bin width** sets the width of the histogram bars (chosen
  from the data when it is off; use 1 for Likert-type answers). Whole numbers get a bar centered on each
  when the bars are narrow enough; wider bars start at the lowest value. **Manual bin reference** centers
  one of the bars on the value you enter instead.

## Output

- A **descriptives-by-group** table.
- The **test** result with statistic, df, *p*, and (if requested) effect size and CI.
- **Assumption-check** results when enabled.
- A post-hoc comparison for ANOVA where applicable.
- Plot outputs, when requested, for all tested variables or only significant variables depending
  on the plot filter.

## Notes

- The plot of the group means is drawn for numeric variables only, because ordered answers have no mean.
  The interval is based on the *t* distribution and on the respondents of that group alone. In the settings
  of the plot, **Spread points X** and **Spread points Y** move respondents with equal values apart, and a
  **Point opacity** of 0% hides them.
- Each group needs a minimum number of cases; very small groups are reported as insufficient.
- The equal-variance check uses **Levene's test with median-centering** (Brown–Forsythe), which is
  more robust to non-normal data.
- Parametric and non-parametric tables order the groups the same way (by the grouping variable's
  defined order), so the group columns line up across a study.
- For comparing **conditions measured on the same people** (repeated measures), use
  {doc}`paired` instead.
