# Preparing data

Data-processing steps clean and reshape your data before analysis. Each step is added to
the **chain**: it takes the data from the step before it and produces a new version, leaving
the original untouched. You can stack as many steps as you need, reorder them, and turn some
of them on or off.

## How processing steps work

- **Data source.** Like analyses, each step reads from a source. **Auto** means "the output
  of the previous step", so a chain flows naturally from one step to the next.
- **Most steps add a new column** and leave the source column in place (for example, *Group
  Values*, *One-Hot Encoding*). *Column Properties* changes columns **in place**; *Filter*, *Outliers*,
  *Response Quality* and *Impute Missing ▸ Remove rows* remove rows; *Add Rows* and *Monte Carlo*
  create them.
- **Toggleable steps.** *Filter*, *Outliers*, and *Response Quality* have an
  enable/disable switch on their card, so you can compare results with and without them without
  deleting the step.
- **The step's card** says what the step did. **Not set up yet** means that a choice is still
  missing, **Note** is a harmless remark, and **Warning** and **Error** need your attention; click
  the word to read the details.

## Seeing the data

A step's card contains its **data table**. It opens when you create the step; double-click the card
or use its arrow to fold it, and drag the handle below the table to change its height. Removed rows
are shown in red. **Open full view** shows the table in a larger pop-up, and **Export to Excel**
saves it. Which tables open and close by themselves is set under **Settings ▸ Tables** (see
{doc}`../projects-and-settings`).

The pages below describe each step, in the order of the menu. Steps with a similar purpose have the same
color there.

```{toctree}
:maxdepth: 1

preprocess
arrange
add-rows
monte-carlo
filter
random-subsamples
calculate-scale
onehot
split-multiselect
group
response-quality
outliers
impute
formula
select-id
retired-steps
```
