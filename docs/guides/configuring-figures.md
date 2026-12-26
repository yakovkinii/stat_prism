# Adjusting figures

Every figure in StatPrism is adjustable; the default appearance can be changed. This guide
shows where the controls are and how to correct the most common problem: text that overlaps.

## Where the settings are

Click a **figure** on a result card. Its **settings** appear in the panel on the right, on one page
of sections that fold (click a section's name). Drag a slider for a rough value or type an exact one
in the field next to it. Each change redraws the figure immediately, and a changed setting shows a
small button that restores its default.

## What you can change

Only the controls that affect the figure are shown. You will usually find:

- **Style**: ready-made looks (*Default*, *Strict*, *Dark*, and *Grayscale* for black-and-white print).
- **Colors and lines**: one row per group. Click its color to change it, or the row to set line width,
  line style, opacity, and point size.
- **Text**: the titles, their font sizes, and the text color.
- **Axes**: minimum, maximum, and tick step for X and Y (blank means automatic), label rotation,
  numbers instead of category names, and grid lines.
- **Size**: the **Width**, the **Height / width** ratio (taller vs. wider), and the margin.
- **Frame and background**.

Heatmaps, pie charts, and rose plots also have a **color scale**. The scales marked with an eye stay
readable for people with color-vision deficiency.

## Making all figures look the same

Set up one figure, then click **Apply to all plots...** in its **Style** section and choose this study
or the whole project. Colors, fonts, sizes, and lines are copied; titles and axis limits are not.
**Undo** next to the button gives the other figures their previous look back until you leave the figure.

## Fixing overlapping or cut-off text

If labels overlap or run off the edge – usually because you have many columns or long column names – 
this can usually be corrected by adjusting one or two settings:

- **Rotate the x-axis labels** (upright labels take far less width). Heatmaps and contingency tables
  already do this by default.
- **Reduce the Axis label size**.
- **Make the figure wider** with **Width**, or change **Height / width** to give the labels room.
- **Shorten long names**: either turn on **Trim long labels** (on heatmaps), rename the columns
  first (see {doc}`organizing-data`), or number the categories and read the key beneath the figure.
- **Line up the names on a heatmap**: with long questions, **Left-align row labels** starts them all at
  the same position, which is easier to read when only some of them are trimmed.

```{tip}
Nothing you change here affects your data or your numbers, only how the figure is drawn. The button
at the top of the panel restores all defaults at once.
```

Adjust the figure until it looks right, then copy or export it (see {doc}`exporting-results`).
