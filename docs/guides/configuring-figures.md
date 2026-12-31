# Adjusting figures

Every figure in StatPrism is adjustable; the default appearance can be changed. This guide
shows where the controls are and how to correct the most common problem: text that overlaps.

## Where the settings are

Click a **figure** on a result card. Its **settings** appear in the panel on the right, on one page
of sections that fold (click a section's name). Drag a slider for a rough value, click **–** or **+**
(or press an arrow key) to move by one step, or type an exact value in the field. Each change redraws the figure immediately, and a changed setting shows a
small button that restores its default.

## What you can change

Only the controls that affect the figure are shown. You will usually find:

- **Style**: ready-made looks (*Default*, *Strict*, *Dark*, *Grayscale* for black-and-white print, with a
  different line style for each group, and *Journal* for articles: colors that people with color-vision
  deficiency can tell apart, black axes, and one font).
- **Colors and lines**: one row per group. Click its color to change it, or the row to set line width,
  line style, opacity, and point size.
- **Text**: the titles, **Rename labels...**, the font and its sizes, the text color, the position of the
  **Legend** (*Automatic*, *Above*, *Right*, or *None*), and, for bar charts of counts, **Numbers on bars**.
- **Axes**: minimum, maximum, and tick step for X and Y (blank means automatic), label rotation,
  numbers instead of category names, and grid lines.
- **Size**: the **Width**, the **Height / width** ratio (taller vs. wider), and the margin.
- **Frame and background**.

Heatmaps, pie charts, and rose plots also have a **color scale**. The scales marked with an eye stay
readable for people with color-vision deficiency.

A correlation heatmap can **Show the lower half only**, because the other half repeats it. A contingency
chart can show **Percents in the bars**; a percent that does not fit into its part of the bar is left out.

When the labels of outliers in a box plot cover each other, check **Spread outlier labels** in the **Text**
section. Each label then gets its own place, with a thin line to its point.

## Renaming labels

Answers, groups, and columns appear in a figure under the names they have in the data, which can be long
questions or codes such as 1 and 2. To show other names, click **Rename labels...** in the **Text** section
and type the new name next to the original one. An empty field keeps the original name.

- The names stay when the study is recalculated.
- To use them in the other figures of the project that show the same labels, check
  **Also rename them in ... other plots**.
- Your data and tables do not change. To rename a column everywhere, use
  {doc}`Column Properties </data-processing/preprocess>`.

## Making all figures look the same

Set up one figure, then click **Apply to all plots...** in its **Style** section and choose this study
or the whole project. Colors, fonts, sizes, and lines are copied; titles and axis limits are not.
**Undo** next to the button gives the other figures their previous look back until you leave the figure.

## Fixing overlapping or cut-off text

If labels overlap or run off the edge – usually because you have many columns or long column names – 
this can usually be corrected by adjusting one or two settings:

- **Rotate the x-axis labels** (upright labels take far less width). Heatmaps do this by
  default, and so do contingency tables whose labels do not fit side by side.
- **Reduce the Axis label size**.
- **Make the figure wider** with **Width**, or change **Height / width** to give the labels room.
- **Shorten long names**: click **Rename labels...** to type shorter ones, turn on **Trim long labels**
  (on heatmaps), or number the categories and read the key beneath the figure.
- **Line up the names on a heatmap**: with long questions, **Left-align row labels** starts them all at
  the same position, which is easier to read when only some of them are trimmed.

```{tip}
Nothing you change here affects your data or your numbers, only how the figure is drawn. The button
at the top of the panel restores all defaults at once.
```

Adjust the figure until it looks right, then copy or export it (see {doc}`exporting-results`).
