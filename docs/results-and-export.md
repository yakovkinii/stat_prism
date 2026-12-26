# Results & export

Everything you compute appears as a **result card** in the large area on the left. This page covers reading,
customizing, and getting those results out, especially into Word for a report or article.

## Result cards

- Each analysis produces one **result card** with its tables and plots. Double-click the card, or use
  its arrow, to fold it.
- **Rename a study** by clicking its title and typing a new name (press Enter or click away to
  finish). The name is used on the card and in the copied/exported report. For data-processing
  steps the `[Data N]` label is kept automatically.
- Results update when you change a setting. After a change in an earlier data step they update
  automatically or are marked as needing recalculation (see {doc}`projects-and-settings`).
- A long calculation shows a window with a **Cancel** button; the previous result stays.

## Customizing plots

Click a plot to open its settings: ready-made styles, colors and lines, texts, axes, and size. The look
of one plot can be applied to all the others. See {doc}`guides/configuring-figures`.

## APA-style tables

Tables are formatted in **APA** style (clean rules, italicized statistics where
appropriate), so they require minimal reformatting in a manuscript. Significant *p*-values are shown
as < .05, < .01, or < .001 and the others exactly. Values that cannot be larger than 1, such as *p*,
*r*, or Cramér's *V*, have no zero before the decimal point.

## Copy everything into Word

To copy all results into a report:

1. **File ▸ Copy All Results.**
2. Switch to Word (or another rich-text editor) and **paste**.

Tables paste as real, editable tables; plots paste as embedded images. This copies *all*
result cards at once in the order they appear.

```{figure} _static/img/word-paste.png
:alt: A StatPrism result and the same result pasted into Word, side by side
:width: 100%

A StatPrism result (left) and the same tables and figure pasted into Word (right).
```

### Regular paste vs. Paste Special

- **Regular paste** (Ctrl+V) works well for most reports.
- For more precise formatting, use **Paste Special ▸ HTML Format**.

```{important}
**Remove the paragraph indent before pasting tables.** Word applies a default first-line/left
indent to body text, which distorts pasted tables (columns drift or overflow the page). Set
the indent to **0** (Home ▸ Paragraph) for the area you paste into – or select the pasted
tables and clear their indent – and they will line up correctly.
```

```{tip}
Set the language (**Settings ▸ Language**) and plot theme (**Settings ▸ Plot theme**)
**before** copying – results are rendered in the current language and theme.
```

## Export a self-contained report

**File ▸ Export Report (HTML)…** writes a single `.html` file containing every result – 
tables and figures (images embedded inline). It needs no other files, so you can archive it,
email it, or open it in a browser and print to PDF. It is also suitable as a supplement to a
manuscript.

## Export data to Excel

Click **Export to Excel** on the **Raw Data** card or on the card of any data step to save its table
to `.xlsx`, with each column header painted in its color tag, which helps when sharing a cleaned dataset or checking it independently in another tool.

## Resolution note

Exported plots are rendered at higher resolution than they appear on screen, so pasted and
exported figures remain sharp in print. To save one figure as a PNG or SVG file, use the download button
next to it.
