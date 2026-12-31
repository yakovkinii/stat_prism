# Importing data

StatPrism reads spreadsheet exports – the kind you get from survey tools such as Google
Forms – and the files of other statistics programs.

## Opening a file

Use **File ▸ Open…**, or drop the file onto the window. StatPrism supports:

- **Excel**: `.xlsx` (if a workbook has several sheets, you will be asked which one to load),
- **text**: `.csv` (separated by commas, not semicolons) and `.tsv` or `.tab` (tab-separated), in the
  UTF-8 encoding,
- **jamovi**: `.omv`,
- **SPSS**: `.sav`, `.zsav`, `.por`,
- **Stata**: `.dta`,
- **SAS**: `.sas7bdat`, `.xpt`,
- `.sp` StatPrism project files (these reopen a whole saved session – see
  {doc}`projects-and-settings`).

The loaded data becomes the **raw data** at the start of your chain.

## Starting without a file

1. Click **Blank project** on the start panel, then **Create empty dataset**.
2. Type the names of the columns, or copy a list of names (one per line, or cells of a spreadsheet) and
   click **Paste list**. Until there are rows, **Create empty dataset** opens the same list again, so you
   can correct it.
3. Add an **Add Rows** step and enter the answers, see {doc}`data-processing/add-rows`. A column becomes numeric
   when you choose a number pad for it there; the others are text. Other types
   and colors are set with {doc}`data-processing/preprocess`.

## What a Google Forms export looks like

A Forms response sheet usually has:

- a **Timestamp** column first,
- one column per question, with the **full question text as the header**,
- multiple-choice answers as plain text,
- "select all that apply" (checkbox) answers as a **comma-separated list in one cell**,
- linear-scale answers as numbers.

StatPrism reads all of this as-is. You do not need to rename or reshape anything before
importing.

## The ID column

On import, StatPrism adds a mandatory **ID** column (1, 2, 3, …) as the first column. It
uniquely identifies each respondent/row and is used, for example, to list which respondents
are outliers. No further action is required.

If your file already contained a column literally named `ID`, it is kept but renamed out of
the way so the automatic identifier can take that name. If you would rather use one of your
own columns as the identifier, use the **Select ID** processing step (see
{doc}`data-processing/select-id`).

## Column types

Every column has a **type** that controls how StatPrism treats it and which analyses will
accept it:

Numeric
: Quantities and scores (age, income, test score, a 1–5 scale treated as a number).

Nominal
: Unordered categories (gender, region).

Ordinal
: Ordered categories (education level; a Likert scale treated as ordered labels).

ID
: The identifier column.

On import, StatPrism infers a type from the data: numbers become **Numeric**, text becomes
**Nominal**. Dates/timestamps are read as text.

Blank cells and the usual codes for missing data (`NA`, `N/A`, `NULL`, `NaN`) stay missing; the answer
`None` is kept as text. In text columns missing answers are shown as `—` and can form a category of their
own in tables; use **Impute Missing** or **Filter** to handle them.

## Setting a column to Ordinal (and its order)

Many survey items are ordered (e.g. *High school < Bachelor < Master < PhD*). To
have StatPrism respect that order in tables and charts, set the column to **Ordinal** and
define the category order with the **Column Properties** step (see {doc}`data-processing/preprocess`).
Ordinal columns are scored numerically where an analysis needs numbers (e.g. correlations),
and keep their labels and order in frequency tables and pie charts.

## Color tags

Columns can carry a soft **color tag** that follows them through the app and into exported
Excel headers, which helps when you have many variables. Colors from a source sheet's
colored header cells are picked up automatically on import.

## Viewing and checking the data

The **Raw Data** card shows the imported table. Check the column types there; the icon next to a
column's name shows its type. Every cleaning step has such a table too, with the effect of the step –
for example, **Filter** and **Outliers** show removed rows in red. See {doc}`data-processing/index`.

## Replacing the data

Click the **Raw Data** card, then **Load from file**, to load a newer version of your file. All steps and
analyses stay and are applied to the new data. A step that uses a column the new file does not have
says so.
