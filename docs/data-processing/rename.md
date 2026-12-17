# Rename Column(s)

Renames every selected column **in place** using one shared rule, and optionally gives them all a
single **color tag**. Nothing is duplicated. The rule is applied in a fixed order:

1. **Remove prefix** (regex, anchored at the **start**): strip whatever matches off the front.
2. **Remove suffix** (regex, anchored at the **end**): strip whatever matches off the back.
3. **Add prefix**: prepend text to every name.
4. **Add suffix**: append text to every name.

In the added prefix and suffix, a run of `#` is replaced by the column's number, so you can renumber
a block in one step.

Use it to tidy a block of questionnaire items in one step — for example, turn messy wording into
`Q1, Q2, Q3, …` by stripping everything and adding the prefix `Q#`, strip trailing counts like
` (104)`, or add a common prefix and a shared color to a whole scale.

## The controls

**Remove prefix / Remove suffix** are each a checkbox plus a regular-expression field (enabled only
when the box is checked). The prefix pattern is matched at the start of the name, the suffix pattern
at the end — you do not write anchors yourself. Examples:

- Prefix `Q_` strips a leading `Q_`; prefix `.*` removes everything (handy before renumbering).
- Suffix `\s*\(\d+\)` strips a trailing ` (104)`; suffix `_\d+` strips a trailing `_7`.

**Add prefix** and **Add suffix** are text added to the front and back of every name. In either, a
run of `#` is replaced by the column's **number** — 1, 2, 3, … counting across the selected columns
in the order they are selected — and the number of `#` sets the zero-padding: `#` gives `1, 2, …,
10`, `##` gives `01, 02, …, 10`, `###` gives `001, …`. Text without `#` is added literally.

- Prefix `Q#` → `Q1, Q2, Q3, …`; prefix `item_##` → `item_01, item_02, …`.
- Suffix `_r` appends `_r` to every name; suffix `-#` appends `-1, -2, …`.

**Color tag** applies one color to all selected columns at once.

## Result columns preview

Below the controls, a **Result columns** list previews the resulting column names, in selection
order, updating live as you edit the rule. Any name that would be invalid is shown in red, so you
can see the result before running the step.

## When it fails (no-op)

The step validates the new names before applying them. If any new name would be **empty**,
**duplicate another renamed column**, or **clash with a column you did not select**, the whole step
does nothing — the data passes through unchanged, those names are shown in red in the Result columns
list, and an error message lists the offending columns. An **invalid regex** outlines that specific
field red with a message. Fix the rule and the step runs again. This mirrors how the other
data-processing steps signal a bad configuration.
