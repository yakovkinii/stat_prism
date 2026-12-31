# Column Properties

Set up columns in one place, right after import: recode answers, set types, rename, invert, color
and delete.

## Select columns

The list shows every column. Click one to select it, **Ctrl-click** to add another, **Shift-click**
for a range. Selected rows carry a tick, and the table scrolls to the column you picked. Whatever you
change below the list applies to the **whole selection**, so a block of questions with the same
answers needs setting up only once.

Only the settings that make sense for the selection are shown:

- **Type**: Nominal, Ordinal or Numeric, and next to it the **color** tag.
- **Recode...**: replace values with new ones (see below).
- **Order...**: the order of the categories.
- **Rename**: click the name of a single column to edit it; with several selected, **Rename...**
  changes all of them with one rule (see below).
- **Normalize**: numeric columns. Z-score, Stanine (1–9), Center, Min-max, Log, or Rank.
- **Invert (reverse-score)**: numeric columns. New value = reference − value. The result
  replaces the column or is added next to it with a prefix or suffix. The **reference** is the lowest
  plus the highest answer of the columns inverted together; type it if an extreme answer never occurs
  (6 for a 1–5 scale).
- **Mark as inverted**: for a column that was already inverted before the import.
- The buttons at the top right copy the settings of a column, paste them to the selection (everything
  except the name), reset the selection to its original state, or delete it. A deleted column stays in the list, so you can restore it.

Tags next to a name show what was changed.

Inverted columns carry a **star** on their type icon everywhere in the application, which makes them
hard to confuse with the originals.

## Recode text answers into numbers

1. Select all questions that share the same answers.
2. Click **Recode...** and drag the answers into order, from lowest to highest.
3. Click **Number in this order**. The numbers start from 0 unless you change **starting from**.
4. Click **OK** and set the **Type**.

You can also type a new value next to each answer; an empty field makes the value missing. When a
column is mostly numbers, the few values that are *not* numbers ("22 years", "forty") are listed
first, because those are the ones to fix.

Clicking outside a pop-up cancels it. Drag its edges to resize it.

## Rename many columns

Select the columns and click **Rename...**:

- **Remove from start** / **Remove from end** strip a text that the names share.
- **Add to start** / **Add to end** add a text. `#` is the column's number: `Q#` gives *Q1, Q2*, and
  `Q##` gives *Q01, Q02*.
- **Replace the whole name** drops the old names, for example to turn long questions into *Q1, Q2, …*.
- **Use patterns** treats the text to remove as a regular expression.

The new names are previewed. Names that are empty, repeated, or already in use are red and cannot be
applied.
