# FAQ & troubleshooting

**A column I want is not offered in a selector.**
: Selectors only show columns of a compatible type. Check the column's **type** in the data
  table – for example, a numeric summary will not list a text column. Use **Column Properties**
  to change a column's type (see {doc}`data-processing/preprocess`).

**My nominal variable will not go into a regression.**
: Regression accepts only numeric/ordinal predictors. Convert the nominal column with
  **One-Hot Encoding** first; then select the resulting 0/1 indicator columns. See
  {doc}`analyses/regression`.

**A category is called `—`.**
: These are the blank answers of a text column. Fill them with **Impute Missing** or remove them with
  **Filter**. See {doc}`importing-data`.

**A correlation cell shows a dash or is empty.**
: If a variable has **no variance** (one repeated value), its correlation is undefined and
  shown as a dash (—) – a note explains this. Also, confidence intervals are only shown for Pearson
  and Spearman; other coefficients legitimately show none.

**My results did not change after I edited a cleaning step.**
: Results read from a **data source**. With **Auto** they follow your latest step
  automatically; if you set a specific source, make sure it points where you intend.

**A step I used before is not in the menu.**
: Version 1.4.0 merged several steps into others; see {doc}`data-processing/retired-steps`. Projects
  that contain the old steps still open.

**A calculation takes too long.**
: Click **Cancel** in the window that appears. The previous result stays, and its card shows that it
  needs recalculating.

**A group comparison says there are not enough groups / cases.**
: The grouping column must define at least two groups, each with enough cases. Check the
  grouping column's values (blank answers appear as `—`).

**Tables/figures pasted into Word look wrong.**
: Use **File ▸ Copy All Results**, then paste into Word. A **regular paste** (Ctrl+V) works
  fine. For more precise formatting, use **Paste Special ▸ HTML Format** instead. Either way,
  if tables come out misaligned, **remove the paragraph indent** first: Word applies a default
  first-line/left indent that distorts pasted tables, so set the indent to 0 (Home ▸ Paragraph,
  or clear formatting) before or right after pasting. Also set the **Language**
  (**Settings ▸ Language**) and **Plot theme** (**Settings ▸ Plot theme**) before copying,
  since results render in the current settings.

**How do I share or archive a full report?**
: **File ▸ Export Report (HTML)…** writes one self-contained file (figures embedded). Open it
  in a browser to read or print to PDF.

**How do I reopen everything later?**
: Save a `.sp` **project** (**File ▸ Save As…**). It stores the data, all processing steps,
  and all analyses. See {doc}`projects-and-settings`.

**Is StatPrism free?**
: Yes. StatPrism is open source; report issues or request features on the
  [project's GitHub repository](https://github.com/yakovkinii/stat_prism).

```{seealso}
New users should start with {doc}`getting-started`, then follow the {doc}`worked-example`.
```
