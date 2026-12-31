# Add Rows (manual)

Adds respondents by hand, for example from paper questionnaires. The new rows go below the data that
comes into the step; the original rows do not change.

To start without a file, create a **Blank project**, define its columns with **Create empty dataset**
(see {doc}`../importing-data`), and then add this step.

## Add a respondent

1. Click **Add respondent**. All questions appear side by side.
2. Answer them. Depending on the column you click an answer, type text, or use a number pad. An
   answered question is highlighted, and the counter shows how many are answered. With the keyboard,
   **Enter** or **Tab** goes to the next question that you type an answer to.
3. Click **Apply (add)**. **Cancel**, or a click outside, discards the respondent.

Questions left empty become missing values. The **ID** is filled in automatically.

The **Respondents** list shows everyone you added. Click one to change the answers, or use the buttons
next to it to duplicate or delete it. Your entries are kept with the project and in the automatic
backup.

## How each question is answered

The list of columns below the respondents shows the kind of answer for every column. Select one column, or
several with **Ctrl-click** and **Shift-click**, and choose the kind under **Answer**. It applies to all
selected columns:

- **Integer**, **Decimal**: a number pad. Both `1.5` and `1,5` are accepted.
- **Text (free)**: a text field.
- **Text (free, with hints)**: a text field, plus buttons with suggested answers: those you list under
  **Hints...**, the answers already in the data, and the answers of the respondents you added before.
- **Text (choice)**: only buttons. **Allowed values...** lists them, one per line.

StatPrism chooses a kind for each column from the data: a text column with fewer than 10 different
answers gets buttons. **Auto-infer from data** repeats this for every column and replaces your changes.
To reuse the setting of one column, select it and click **Copy settings**, then select the others and
click **Paste settings**.

These settings affect only how you enter answers. They never change the type or the values of a column
that has data, so existing answers that do not fit them stay. A column that is still empty becomes
numeric when you choose **Integer** or **Decimal** for it.

## Notes

- You can add several of these steps, for example one per batch. A later step starts with the settings
  of the earlier one.
- If a column is renamed or deleted in an earlier step, the answers entered for it are kept but not
  used, and the card names the column. They return when the column does.
