# Impute Missing

Fills missing cells in the selected columns, or removes rows that have missing values.

- **Mean** / **Median**: from the column's non-missing numeric values.
- **Mode**: the most frequent value.
- **Constant value**: a value you supply.
- **Remove rows**: drops rows missing any selected column.

Both blank text and missing numbers count as missing. **Mean** and **Median** need numbers: a column
with other answers in it is left as it is, and the step shows a note. In a numeric column the constant
must be a number too.
