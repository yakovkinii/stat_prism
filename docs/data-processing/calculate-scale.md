# Calculate Scale

Builds a new scale column by aggregating selected numeric or ordinal item columns per row:

- **Sum** or **Mean** across the items.
- Ordinal items are parsed from their displayed values, not their internal order codes. If those
  displayed values cannot be parsed as numbers, the study shows an error.
- Optionally **normalize** the result – Z-score, Stanine, Center, Min-max, Log, or Rank.
  *Stanine* is the normalized 1–9 score (mean 5, SD ≈ 2) from each value's percentile rank,
  using the standard stanine bands (not a linear rescale).
- The source questions can be kept, deleted, or auto-renamed.

**Several scales in one step**: click **Add another scale**. Each scale in the list has its own
questions and settings; click one to edit it, or use its trash icon to delete it. All of them are
calculated from the data that comes into the step. A scale that is not finished yet does not hold up
the others.

**Color** tags the new scale column and its item columns. Leaving the color unset (**None**)
means "no change" – the items keep their existing color tags rather than being cleared.

**Reverse-keyed items**: put any reverse-scored questions in the **Invert first**
field. They are inverted (new value = reference − value, where the reference is
*max + min* over their pooled values, or a **Manual** override you can **Preview**) and then
aggregated together with the normal questions. If a manual reference puts the inverted answers
outside the range of the answers, the step shows a note.

- **Save inverted** (on by default) writes the inverted questions to the data. Turned off, they are used
  only for the scale.
- **Keep original** (on by default) adds them as new columns next to the originals. Turned off, they
  replace the originals.
- **Suffix of inverted questions** is added to their names, `(inverted)` by default. Questions that are
  **auto-renamed** take the `<scale> Q1`, `<scale> Q2` … names instead.

If several scales invert the same question with **different references**, give these scales different
suffixes. With the same suffix the step shows an error and changes nothing.

**Missing values** controls respondents who skipped some items:

- **Skip respondent** (default): a row missing **any** item gets no scale value.
- **Allow up to max %**: aggregate over the items that are present, as long as the share of
  missing items is within **Max missing %**. For example, `0` keeps only complete respondents,
  `100` always aggregates over whatever is present, and `25` allows up to a quarter of items to
  be missing.
