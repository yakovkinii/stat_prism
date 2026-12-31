# Projects & settings

## Start screen

**Blank project** on the panel starts without a file (see {doc}`importing-data`). With no data open,
the main area lets you **drop a file** or click to choose one, and lists the **recent files**.
**Clear list** empties that list; the files themselves are not touched. You can drop a data file or a
project onto the window at any other time as well.

## Saving and reopening your work

A StatPrism **project** (`.sp` file) stores your imported dataset and every step and analysis
with its settings; the results are recomputed from those when you reopen it.

```{note}
Projects use a JSON + parquet format (since version 1.2.8). Projects saved by versions **before
1.2.8** use the old format, which this version no longer opens – open such a project once in
**version 1.2.8** and **Save** it to convert it, then it will open here. A project of version 1.2.8 or
later is converted when you open it: StatPrism offers to save the converted project as a new file, and
the original file is not changed. Opening a project saved by a
*newer* version than you have installed is also not supported – update StatPrism first.
```

- **File ▸ Save**: save to the current project file.
- **File ▸ Save As…**: save to a new file.
- **File ▸ Open…**: open a `.sp` project (or import a raw data file; see
  {doc}`importing-data`).

```{tip}
After you **Open** a `.sp` project, **Save** writes back to that same file – so once a
project is open, *Save* (not *Save As*) is the direct way to keep it up to date.
```

StatPrism also keeps an automatic backup of the current session. If the program did not close properly,
the next start offers to restore it, also when you start StatPrism by opening a project file.

Project files are independent of the application folder, so they are safe across app
updates and straightforward to back up or share.

All preferences live under the **Settings** menu.

## Language

**Settings ▸ Language** switches all results (tables, plots and verbal reports) between **English**
and **Ukrainian**; menus and settings stay in English. Switching re-renders existing results in the new language, so copy/export
*after* choosing the language you want.

## Plot theme

**Settings ▸ Plot theme** offers several looks for figures (*Default*, *Strict*, *Dark*,
*Grayscale*, and *Journal*). To restyle a single figure instead, use the **Style** section of its settings.
Changing the theme redraws all plots and returns you to the home view. Your choice is remembered
between sessions.

## UI theme

**Settings ▸ UI theme** switches the application's own appearance between **Light** and
**Dark**, including the result cards on screen. Plots keep the look of the **Plot theme**. Copied and
exported tables and figures do not depend on the UI theme. The change takes effect the next time you
start StatPrism.

## Auto-recalculate

**Settings ▸ Auto-recalculate analyses**, when enabled, recomputes analyses automatically as you
change data steps. With it off, affected analyses are marked as needing recalculation and you refresh
them yourself (or use **File ▸ Recalculate All**, or press **Ctrl+R**). Data steps always follow the
changes. After an undo or redo the analyses show their earlier results, and only those that no longer fit
the data or settings are marked. The setting is remembered between sessions.

## Tables

**Settings ▸ Tables** decides what happens to the data tables in the cards:

- **Auto-open table on create**: for *Raw data and processing steps* (default), *Raw data only*, or
  *Never*.
- **Auto-collapse other tables**: *When any table opens*, *Only when a table auto-opens* (default), or
  *Never*.

## Help / About

The **Help** menu includes the **User Guide** (this documentation) and **About**, with
version and project information.
