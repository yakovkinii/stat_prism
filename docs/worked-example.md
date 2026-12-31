# Worked example: from a Google Form to a report

This end-to-end example takes a survey export all the way to results pasted into Word. It
follows a typical workflow; adapt the column names to your own study.

Consider a short survey with questions such as: age, monthly income, a test score, an
overall satisfaction rating (1–5), whether the person passed an exam (Yes/No), gender,
region, and a "which features do you use? (select all that apply)" checkbox question.

## 1. Import the export

1. **File ▸ Open…** and select the Forms `.xlsx`.
2. The table opens on the **Raw Data** card. Confirm that the columns loaded and check their **types**
   (numbers as Numeric, text as Nominal). Note that the app added an **ID** column at the front.

```{figure} _static/img/worked-1-import.png
:alt: The imported survey data on the Raw Data card
:width: 100%

Step 1 – the imported data, with column types and the added ID column.
```

## 2. Clean the data

Add the processing steps you need (each becomes a card in the chain):

- **Column Properties** to shorten long questions into column names and to turn text answers into numbers.
- **Impute Missing** on income with **Median**, to fill the few skipped answers.
- **Filter** to drop test rows – for example, keep only rows where age **is not empty**.
- **Outliers** (IQR) on income, if you want to exclude extreme values. Toggle it off later
  to compare.
- **Response Quality** to drop careless respondents – for example, those who straightlined the
  rating grid or skipped most questions.

Preview any step to see its effect (removed rows show in red). **Outliers** and **Response
Quality** list the flagged IDs with the reason – tick the ones to remove.

```{figure} _static/img/worked-2-clean.png
:alt: Data-processing steps stacked as cards in the chain
:width: 100%

Step 2 – cleaning steps stacked as cards in the chain; each feeds the next.
```

## 3. Build derived variables

- **One-Hot Encoding** on *region* → 0/1 indicator columns, so region can enter a
  regression.
- **Split Multi-Select** on the features question → one 0/1 column per feature.
- **Calculate Scale** if you have several items that form a scale (Sum or Mean).

## 4. Run the analyses

Pick modules in the settings panel on the right and choose the relevant columns:

- **Descriptive Statistics** on age, income, score (add a histogram and box plot).
- **Correlation** among age, income, score (Pearson, with confidence intervals).
- **T-test/ANOVA** of score by *passed* (Yes/No).
- **Regression** predicting score from age, income, and the region indicators.
- **Multiple Response** on the split feature indicators.

Each result appears as a card on the left and updates if you change the cleaning steps.

```{figure} _static/img/worked-3-analyse.png
:alt: An analysis configured in the settings panel, with the assembled result cards
:width: 100%

An analysis configured on the right, with the resulting cards (tables and plots) assembled on
the left – ready to copy or export together.
```

## 5. Export to your document

1. Choose your **Language** (**Settings ▸ Language**) and **Plot theme**
   (**Settings ▸ Plot theme**).
2. **File ▸ Copy All Results**, then **paste into Word** – tables arrive as editable tables,
   figures as images. (See {doc}`results-and-export` for the paste tips, including removing
   Word's paragraph indent so tables line up.)
3. Or **File ▸ Export Report (HTML)…** for a single self-contained file you can archive or
   print to PDF.

## 6. Save the project

**File ▸ Save As…** to a `.sp` file so you can reopen the entire session – data, steps, and
analyses – later.

---

This completes the workflow: **import → clean → derive → analyze → export**. Once it is set
up, re-running with new responses only takes **Load from file** on the Raw Data card: every
step and analysis is kept and applied to the new file.
