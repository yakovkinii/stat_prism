# Exporting results to Word and other programs

Once your tables and figures look right, this page explains how to export them. See
{doc}`../results-and-export` for the full reference.

## What you can copy

Every result has copy buttons, so you can copy exactly what you need:

- **One element**: each table or figure has its own copy button (copies only that item).
- **A whole result**: the card's copy button copies all of that analysis's tables and figures
  together.
- **Everything**: **File ▸ Copy All Results** copies every result card at once, in order.

## Pasting into Word

For the cleanest result, paste as HTML:

1. Copy (one of the options above).
2. In Word, use **Paste Special ▸ HTML Format**. Tables come in as real, editable tables in APA
   style, and figures come in as images.

A **plain paste** (Ctrl+V) usually works too, but two things to watch for:

- **Remove the indent on the line you paste into.** Word's default first-line/left indent pushes
  the table columns out of alignment. Set the indent to **0** (Home ▸ Paragraph) for that spot, or
  clear the indent on the pasted table afterwards.
- Some columns may **lose their APA formatting** with a plain paste; Paste Special ▸ HTML keeps it.

```{tip}
Set the language (**Settings ▸ Language**) and plot theme (**Settings ▸ Plot theme**) *before*
copying – results are rendered in whatever language and theme are active.
```

## Saving a report file

**File ▸ Export Report (HTML)…** writes a single `.html` file with every table and figure built in.
It needs no other files, so you can open it in any web browser, email it, or print it to PDF.

## Saving a figure as an image

Click the **download button** on a figure and choose **PNG, 300 dpi** or **600 dpi** (the resolutions
journals usually ask for) or **SVG**, a vector format that stays sharp at any size.

## Exporting the data

**Export to Excel** on the card of a data step saves its (cleaned) table to `.xlsx`, with each column
header painted in its color tag, which helps when sharing or double-checking in another program.
