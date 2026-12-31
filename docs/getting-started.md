# Getting started

This page introduces the StatPrism window and the general way of working.

## The main window

```{figure} _static/img/full-window-annotated.png
:alt: The StatPrism window with its main areas labeled
:width: 100%

The StatPrism window: the **results area** on the left (one card per result), the
**settings panel** on the right (modules and their options), and the **menu bar** along
the top.
```

StatPrism has two main areas:

- **The panel on the right** is where you configure and run steps. This narrower settings panel lists the
  available modules – data-processing steps and analyses – and shows the settings for
  whichever one you are configuring.
- **The large area on the left** shows *results* – the tables and figures produced by your
  analyses, each in its own card.

Along the top is the **menu bar** with **File**, **Settings**, and **Help**. Language and
the visual themes are set under **Settings**.

## The processing chain

StatPrism treats your work as a **chain**:

```
Raw data  →  (optional cleaning steps)  →  analyses
```

- When you import a file it becomes the **raw data** at the start of the chain.
- Each **data-processing** step (filter, recode, compute a scale, …) takes the data from the
  step before it and produces a new version. These steps stack up in order.
- Each **analysis** reads from a **data source** you choose. The default source, **Auto**,
  means "the most recent data" – so analyses automatically see your latest cleaning step.

This means you can clean once and run many analyses on the cleaned data, and if you change
a cleaning step everything downstream updates.

## A first run in four steps

1. **Import your data.** Drop your survey export onto the window, or use **File ▸ Open…**. The table
   appears at once. See {doc}`importing-data`.
2. **(Optional) Clean it.** Add data-processing steps: *Column Properties* to set up the columns, then for
   example *Filter* or *Impute Missing*.
   See {doc}`data-processing/index`.
3. **Run an analysis.** Pick an analysis module (for example *Descriptive Statistics*),
   choose the columns to analyze, and read the results on the left. See
   {doc}`analyses/index`.
4. **Export the output.** Use **File ▸ Copy All Results** and paste into Word, or
   **File ▸ Export Report (HTML)…** to save a self-contained report. See
   {doc}`results-and-export`.

## Choosing columns

Most modules ask you to pick one or more columns using a **column selector**. Selectors
only offer columns of a type that makes sense for that field – for example, a grouping
field accepts categorical columns, while a numeric summary accepts numeric columns. If a
column you expect is missing from a selector, check its **type** in the data table (see
{doc}`importing-data`).

## Languages and themes

Results can be written in **English** or **Ukrainian** (**Settings ▸ Language**); the menus and
settings stay in English. StatPrism also offers several **plot themes** (**Settings ▸ Plot theme**), and has a light/dark **UI theme**
(**Settings ▸ UI theme**). Changing the language or plot theme rebuilds your results to
match. See {doc}`projects-and-settings`.

If the interface looks too small or too large on your screen (displays and the
system's own scaling vary a lot), use **Settings ▸ UI scale** to zoom the whole interface (this is on top
of the system's display scaling). It applies the next time you start StatPrism.

## Saving your work

Use **File ▸ Save** / **Save As…** to store everything – the data, every processing step,
and every analysis – in a single `.sp` project file you can reopen later. See
{doc}`projects-and-settings`.

## Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| **Ctrl+O** | Open a project |
| **Ctrl+S** | Save |
| **Ctrl+Z** / **Ctrl+Y** | Undo / redo |
| **Ctrl+Shift+S** | Save As… |
| **Ctrl+R** | Recalculate all studies (also **File ▸ Recalculate All**) |
| **Ctrl+D** | Collapse all cards (also **File ▸ Collapse All**) |
| **Esc** | Deselect the current study (return to the Home panel) |

On a Mac, use **Cmd** instead of **Ctrl**, here and everywhere else in this guide; redo is **Cmd+Shift+Z**.
The menus are at the top of the screen.
