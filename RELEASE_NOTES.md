<style>
g{
  color: green;
}
y{
  color: #aa0;
}
r{
  color: #a00;
}
</style>

# StatPrism Release Notes



### StatPrism 1.4.1 (30 Dec 2026)

**Changes to calculations**

* Calculate Scale: inverted questions are now added next to the originals by default; new options Save inverted, Keep original and suffix. Existing projects keep replacing the originals
* Calculate Scale: scales that invert the same question with different references now need different suffixes
* Confirmatory Factor Analysis (ML): CFI is limited to 1
* Correlation plots: corrected the standard-error band of the regression line, which now ends at the data
* Exploratory Factor Analysis: corrected Bartlett's test for more than about 50 variables
* Formula Column: a division by zero gives an empty cell instead of an infinite value
* Monte Carlo: answers are rounded to whole numbers also when some archetype answers are missing
* Power Analysis (ANOVA): the detectable effect is now found for small samples too
* Repeated measures ANOVA: corrected Mauchly's test for few respondents and for small variances; the Greenhouse-Geisser correction is used when the test is not possible
* Regression: corrected the standard-error bands of the mediation plot
* Structural Equation Model: corrected the log-likelihood, AIC, BIC, GFI and AGFI
* Structural Equation Model: corrected the degrees of freedom and fit indices of models with observed predictors
* Structural Equation Model (DWLS): AIC, BIC and the log-likelihood are no longer shown, as this method has no likelihood
* Structural Equation Model (DWLS): models with more parameters than the data can determine are now refused

**Interface**

* Preprocess is now called Column Properties, Arrange Columns is now called Reorder Columns
* Data processing and data analysis menus: grouped and colored by purpose
* Column Properties and Add Rows: copy and paste settings between columns
* Add Rows: several columns can be set up at once
* Add Rows: hints can be specified, and include the answers of earlier respondents
* Group comparisons: means and standard deviations of small values are shown with more decimals
* Exploratory Factor Analysis: a note tells when the chosen criterion suggests no factors
* Regression: small coefficients are shown with up to four decimals; moderation tables note the mean-centering
* Histograms: the bars of new studies start at the lowest value
* Contingency Table: chart labels are turned only when they do not fit
* Descriptive Statistics: the pie chart settings are now in the settings of the plot
* T-test/ANOVA: new plot of the group means with 95% confidence intervals
* Plots: labels can be renamed (answers, groups, columns)
* Plots: new Journal style with colorblind-safe colors
* Plots: new settings for the font, the legend position, numbers on bars, percents in contingency charts and half heatmaps
* Box plots: new option to spread overlapping outlier labels
* Grayscale style: the lines of different groups have different line styles
* Plots: reference lines are gray and dashed, frequency bars are stronger, and axis steps are rounder. Existing projects keep their look
* Plot settings: buttons to change a value by one step, more suitable ranges, and no settings without effect
* Pop-ups can be resized by dragging their edges
* Undo and redo are faster in projects with many plots, and the list stays where it was
* Raw Data: simpler window for creating an empty dataset
* Structural Equation Model: covariances are always listed in the order of the model
* Studies show only the options that affect the chosen method
* Multiple Response: a note names the columns with values other than 0 and 1
* Reliability: the report points out items that may need to be inverted
* Split Multi-Select: a space can be the separator
* Smaller fixes



### StatPrism 1.4.0 (26 Dec 2026)

**New modules**

* Introduced a new module: Add Rows
* Introduced a new module: Monte Carlo

**Retired modules** (projects that contain them still open)

* Transform Column(s), Rename Column(s) and Invert Scale: now part of Preprocess
* Grouped Outliers and ND Outliers: now part of Outliers
* Bootstrap Sensitivity: replaced by Monte Carlo

**Alignment of statistical analyses**

*T-test/ANOVA*

* Levene's test: now median-centered (Brown&ndash;Forsythe)
* One-way ANOVA: added omega-squared
* Welch's ANOVA: not calculated when a group has no variance
* Kruskal&ndash;Wallis: Dunn's post-hoc p-values are now Holm-adjusted
* Mann&ndash;Whitney: sign of the rank-biserial correlation aligned with Cohen's d
* T-test and ANOVA: group order aligned with Mann&ndash;Whitney and Kruskal&ndash;Wallis by using the defined order of the groups; this can change the sign of Cohen's d

*Paired T-test/ANOVA*

* Repeated-measures ANOVA: Greenhouse&ndash;Geisser correction is now used when sphericity is violated
* Ordinal columns: fixed ranking by using one shared scale for all conditions

*Correlation*

* Spearman: confidence interval now uses the Bonett&ndash;Wright standard error
* Added Holm and Benjamini&ndash;Hochberg corrections for multiple comparisons

*Contingency Table*

* Fisher's exact test is now shown for every 2&times;2 table with low counts
* Added a Bonferroni-adjusted threshold for post-hoc residuals
* Exact McNemar test: fixed the reported statistic (the p-value is unchanged)

*Regression*

* Moderation: predictors are now mean-centered before forming the interaction
* Mediation: added a bootstrap 95% confidence interval for the indirect effect
* Logistic and multinomial: respondents without an outcome are now excluded; perfect separation is now reported instead of coefficients

*Reliability*

* All coefficients now use listwise deletion; N is reported
* Cronbach's &alpha; is now labeled as standardized (the value is calculated as before)

*Exploratory Factor Analysis*

* Principal Axis: aligned with R `psych` by using iterated principal axis factoring
* Communalities with an oblique rotation: aligned with R `psych` by including the factor correlations
* Oblique rotation: fixed the order of factors in the factor correlation and structure matrices
* Default rotation is now oblimin
* Added a choice of the number of factors: manual, Kaiser's rule or parallel analysis
* Factor direction aligned with Confirmatory Factor Analysis

*Confirmatory Factor Analysis and Structural Equation Model*

* Ordinal (polychoric) estimator: aligned with R `lavaan` by using robust ULSMV fit indices and standard errors
* SRMR, residuals and modification hints: fixed for models with more than 10 items
* Second-order models: fixed the correlations between factors
* Models without degrees of freedom are no longer rated; models that the data cannot determine are no longer reported

*Exploratory and Confirmatory Factor Analysis*

* Polychoric matrices: aligned with Reliability by smoothing to positive-definite

*Other*

* Power Analysis, one-way ANOVA: sample size is now per group
* Multivariate outliers: fixed for columns that are exact sums of each other
* Bootstrap Sensitivity (existing projects): generated data is closer to the requested correlation
* Impute Missing: mean and median no longer erase text answers
* Response Quality: fixed detection of identical answers in ordinal questions; blank answers count as missing
* Response Quality and Outliers: flagged respondents are removed only when selected
* Import: the answer "None" is no longer treated as missing
* Tables: p-values are shown as &lt; .05, &lt; .01 or &lt; .001 when significant, otherwise exactly; no leading zero for statistics that cannot exceed 1
* Results that cannot be calculated are shown as a dash

**Interface**

* Redesigned Preprocess and Outliers
* Redesigned plot settings, with style presets and image export
* New start screen, recent files, drag and drop, and blank projects
* New import formats: SPSS, Stata, SAS and tab-separated text
* Data tables are shown inside the cards
* Long calculations can be canceled, and are faster
* Clearer notes, error messages and verbal reports; more results available in Ukrainian
* Improved macOS support
* Safer saving, crash recovery and undo; formulas can no longer run arbitrary code
* Many smaller fixes


### StatPrism 1.3.9 (17 Dec 2026)

* New data-processing study: Rename Column(s) &mdash; bulk-rename selected columns (strip a regex prefix and/or suffix, add a prefix and suffix where `#` inserts an auto-number) with a live preview and one shared color tag
* First macOS build (StatPrism.app)


### StatPrism 1.3.8 (25 Nov 2026)

* Value labels in Rose plot can be rounded to a set number of decimal places and moved further from the rim, and new group shading marks alternating blocks of rays and their legend rows to make them easier to count
* Prepare for macOS builds
* Prepare for code-signing and Zenodo


### StatPrism 1.3.7 (15 Nov 2026)

* New visualisation module: Rose Plot — a circular (polar) bar chart comparing the aggregate (mean/sum/median) of several columns on one radial scale, with colour-coded rays, each ray's value at the rim, an automatic or manual scale, and selectable colour maps
* Exploratory Factor Analysis: the Full verbal report now flags Heywood cases (an item communality above 1) and notes that the solution is statistically improper
* Descriptive statistics: ordinal columns whose categories are numeric now get a mean, SD, and normality test from their face values (marked with a table note); ordinal columns with non-numeric categories keep their ordinal-only summaries and are no longer normality-tested
* Paired/repeated-measures: the normality and sphericity assumption checks are no longer shown when a non-parametric test is used (they were previously computed on internal order codes)
* Fixed: the group-normality summary in T-test/ANOVA now writes p-values in APA style, without a leading zero (e.g. "p < .05")
* Fixed: some Ukrainian interpretation labels (reliability, and factor-analysis sampling adequacy) now use the correct grammatical form


### StatPrism 1.3.6 (4 Nov 2026)

* Verbal reports now summarise many results into a few sentences (e.g. "All correlations were significant except X and Y") instead of one sentence per result, keeping the full APA statistics for every named result
* New "Headline" verbal-report level: a one-sentence verdict naming the single most notable result
* Single-result analyses (reliability, cluster, factor analysis, SEM) now layer their written description by level, adding structure, assumption, and fit detail as the level rises
* Regression verbal reports now interpret logistic and multinomial coefficients, not just linear
* Internal: unified verbal-report generation behind a shared compacter, so report structure and grammar stay consistent across analyses and languages
* Documentation: new online User Guide (Shibuya theme) with a module gallery and a Ukrainian translation


### StatPrism 1.3.5 (18 Oct 2026)

* Confirmatory Factor Analysis: added a dedicated ordinal estimator, "Unweighted LS (polychoric)". The ML/DWLS estimators now use face values if applied to ordinal data
* Power Analysis: the correlation power / sample-size calculation now uses Cohen's Fisher-z method
* Correlation: the tetrachoric coefficient's p-value now comes from a likelihood-ratio test 
* Exploratory Factor Analysis: removed the Oblimax rotation
* General SEM: LS/DWLS estimator now uses face values of ordinal columns
* Testing: added an extended R-vs-StatPrism numeric benchmark


### StatPrism 1.3.4 (14 Oct 2026)

* New data-processing study: Random Sub-samples
* Descriptive pie charts were redesigned
* Descriptive statistics: optional frequencies on numeric columns
* T-test/ANOVA and paired/repeated-measures plots can now show significant results only 
* T-test/ANOVA and paired post-hoc tables now include notes naming the variable/condition set they belong to
* Exploratory Factor Analysis can now sort the loading table and loading heatmap by each item's strongest factor loading
* Correlation tables now default to the full layout instead of the compact layout
* Result cards can be collapsed/expanded by double-clicking the card body, and Ctrl+D collapses all result cards
* The Duplicate analysis/result button uses a different icon
* Large side-panel menu buttons no longer keep a stale selected/focused appearance
* Fixed: mediation path diagrams from older/saved result settings could cause a crash


### StatPrism 1.3.3 (1 Oct 2026)

* Ordinal handling is now more explicit and consistent: analyses that support ordinal data use ordinal order codes internally but display only the original face values; analyses that need numeric inputs use the visible face values and report a clear error when they cannot be parsed as numbers
* Pearson correlations, parametric mean comparisons, paired parametric tests, linear regression, Calculate Scale, Invert Scale, and Transform Column now warn when ordinal columns are treated as numeric face-value scales
* Descriptive statistics now avoid arithmetic summaries for ordinal variables, show ordinal min/median/quartiles/max as face values, and relabel ordinal plot axes so internal order codes are not exposed
* Nominal and ordinal category ordering is respected more broadly in frequency tables, plots, one-hot encoding, grouping, regression outcomes, and categorical filters; missing/blank category values are displayed consistently as an em dash
* Calculate Scale now accepts ordinal items by parsing their face values as numbers; reverse-keyed ordinal items remain ordinal when written back, while the calculated scale itself is numeric
* One-Hot Encoding now keeps all generated columns by default instead of dropping a reference category
* Transform / Preprocess value mapping and category ordering now use the same string/mdash-safe comparison rules as filters and one-hot encoding
* Undo / redo is available through Ctrl+Z / Ctrl+Y using autosave snapshots; crash recovery autosave is always kept in the background
* Pop-up editors are easier to close: reset pop-ups now also have an OK button, and overlay pop-ups show a visible close mark on the dimmed background
* Descriptive distribution plots gained bin-width and KDE smoothing controls; KDE failures for constant groups are reported as warnings instead of crashing the plot
* Reliability: tetrachoric/polychoric item correlation matrices are smoothed when needed before alpha, omega, and item-rest statistics are computed


### StatPrism 1.3.2 (16 Sep 2026)

* Fixed: settings (UI theme, UI scale, language, autosave, ...) were not being saved on installed builds - the config file could not be written next to the app. Settings are now stored per-user under %LOCALAPPDATA%/StatPrism and persist reliably
* Crash logs are now kept under a unique name (statprism-crash-<timestamp>.log) instead of being overwritten by the next launch, so a crash can still be diagnosed afterwards
* UI scale: added an 80% option


### StatPrism 1.3.1 (15 Sep 2026)

* Automatic crash recovery: StatPrism keeps a background snapshot of your session and, if it did not close properly last time, offers to restore it on the next start. Can be turned off in Settings
* Regression: the results now state the dependent variable (a note under the model-fit table), so the analysis is unambiguous even when column names are long
* Preprocess: columns you did not change are no longer written into the project file - smaller saves, and an untouched column now follows upstream changes instead of being pinned to its old type/color
* Preprocess: a column's color tag now defaults to "no change" (it inherits the upstream color); the color button shows whether it is overridden for this study, and the picker has a "No change" option to remove an override
* Fixed: Preprocess and Transform Column no longer reset an ordinal column's custom category order when you edit the column for another reason or leave its order untouched




### StatPrism 1.3.0 (4 Sep 2026)

* Project files: figure and table display settings (colors, fonts, axis titles, sizes, ...) are now saved with the project and restored on open
* Project files: dropped the old pickle format. Projects saved before 1.2.8 must be opened in 1.2.8 and re-saved first; this version tells you so if you try to open one
* Removed Reorder Columns (use Arrange Columns); an old project's Reorder step is converted to a pass-through Arrange step on load
* Removed the QtWebEngine dependency (it was unused), for a smaller, simpler build


### StatPrism 1.2.8 (4 Sep 2026)

* Descriptive: optional frequency table for ordinal variables (off by default; rows follow the ordinal order)
* Project files: routed by module identity (not a positional index) so reordering/adding modules no longer breaks older saves; opening a project made with a newer StatPrism is now refused with a clear message
* Project files: now saved as JSON + parquet (the raw dataset and each study's settings; results are recomputed on open). 1.2.8 still opens older pickle projects, so use it to re-save them in the new format - later versions will drop pickle
* Heatmaps: color-bar width slider; tick font shrinks automatically when there are many categories
* EFA: per-item MSA and the eigenvalues table are now optional (off by default, they get long); cleaner table titles ("Eigenvalues"; "Factor loadings" with no "(none)")
* EFA: "Create a CFA from this solution" now properly selects the new CFA (its settings panel shows)
* CFA/SEM path diagram: separate name-label font slider, smaller by default and auto-shrinking with model size
* CFA: modification suggestions (cross-loadings / correlated residuals) list only the top 6, with the total count shown
* Analyses: add per-analysis inline filters (Add filter on the card) - preview removed rows, combine with AND, no chain step needed
* Formula Column: double-click a column in the new column list to insert it into the formula
* Data-processing steps now always auto-update; the Auto-recalculate setting governs analyses only
* A column an earlier study renames/removes (or retypes) now shows bold red and stops the study instead of being silently dropped
* Preprocess: rename a column by clicking its name in place (Tab fills the original); Map values / type / order are now big aligned buttons that highlight when set, with a Reset in each pop-up
* Plot settings: clicking a slider now jumps to the clicked position instead of a large step
* Heatmaps: x-axis labels are upright (rotated 90 degrees) by default
* Inline filters: each shows its condition and the extra rows it removes, are included when copying, and open by clicking the row (highlighted like a result element); the broken-column picker now keeps missing columns so you can drag them out
* Plots: contingency and heatmap x-axis labels are upright by default; long tick labels and default axis titles are trimmed with an ellipsis to avoid overlap
* Plot settings: wider ranges for size, font, spacing and related sliders
* EFA: Create a CFA from this solution (same items/factors, items assigned by loading, oblique -> correlated factors)
* Replaced Reorder Columns with Arrange Columns: drag every column into order in one compact, color-tagged list (no column selector), listed right after Calculate Scale
* Transform Column: reworked layout (Map values + type side by side, bold when set, pop-up resets); rename hidden when multiple columns are selected
* Heatmaps: a "Trim long labels" option (on by default; hidden when labels are numbered)
* CFA / SEM path diagram: size fixed by Plot Size and Aspect, spacing sliders distribute items within it; cross-loadings (dashed) and freed residual correlations now shown
* About: fixed the banner showing as a black strip (it was drawn unscaled)
* Column names shown on a color tag now pick black or white text and the matching icon set by the tag's brightness, everywhere they appear (data viewer, column selectors, Arrange) and in both UI themes
* Formula Column: multiline formula field, with Tab to auto-complete column names



### StatPrism 1.2.7 (13 Aug 2026)

* Results: rename any result by clicking its title; exports and copy use the new name
* Calculate Scale: more normalization options (Z-score, Stanine, Center, Min-max, Log, Rank)
* Calculate Scale: an unset (transparent) color now leaves item color tags unchanged
* CFA: button to create one Calculate Scale step per factor, with that factor's items pre-selected
* CFA / SEM: use semopy's standardized loadings and fit indices; DWLS fit indices are now Satorra-Bentler (WLSMV) scaled
* Descriptive: Kolmogorov-Smirnov normality test now uses the Lilliefors significance correction
* Correlation: more accurate tetrachoric standard error
* Fix stanine normalization
* Recalculate All (Ctrl+R) now deselects the current study first
* Collapsed data-processing cards keep their summary on a single line
* Docs: keyboard shortcuts reference

### StatPrism 1.2.6 (11 Aug 2026)

* CFA: add item residual correlations
* CFA: use semopy's fit indexes
* MISC: ui alignment
* New reorder dp study


### StatPrism 1.2.5 (4 Aug 2026)

* Streamline UI
* Fix html rendering after grouping with non-UNICODE symbols


### StatPrism 1.2.4 (1 Aug 2026)

* Internal clean-up
* Fix spelling


### StatPrism 1.2.3 (5 Jul 2026)

* Reformat license file
* Clean up and update resources
* Remove dev tools
* Update copyright notice


### StatPrism 1.2.2 (3 Jul 2026)

* Remove sympy tests from build.


### StatPrism 1.2.1 (3 Jul 2026)

* Remove console from installed app run.


### StatPrism 1.2.0 (2 Jul 2026)

**Data Processing**

* Allow immediate question flipping in Calculate Scale.

**Data Analysis**

* Add SEM through semopy
* Use semopy in CFA
* Add new diagrams in regression/FA/SEM
* Improve verbal indicators and prose

**Miscellaneous**

* Prepare for CI nuitka build
* Overall alignment of modules


### StatPrism 1.1.0 (28 Jun 2026)

* Set up releases. 


### StatPrism 1.0.0 (20 June 2026)

**New data-processing steps**

* Transform Column — change type / mapping / order / normalisation, now over **multiple
  columns at once** (one shared spec; rename disabled for multi-select)
* One-Hot Encoding and Split Multi-Select for "select all that apply" data
* Group Values, Impute Missing, Select ID, and Bootstrap Sensitivity
* Outlier detection: grouped and 2-D variants, with ordinal support

**New & extended analyses**

* Confirmatory Factor Analysis (CFA), Cluster Analysis
* Partial/controlled correlation, paired correlation, logistic regression
* Power Analysis with confidence intervals and effect sizes
* Multiple Response summaries; question numbering for wide tables

**Interface**

* Dark mode, with a light/dark UI-theme switch in the menu
* Collapsible study cards with modern toggle switches and compact titles
* Settings-panel breadcrumbs and back-to-parent navigation
* Opt-in verbal (plain-text) interpretation across analyses
* Optional auto-recalculate, plus Ctrl+R to recalculate everything
* Restructured menus (File / Settings / Help)

**Under the hood**

* Plot theme and language are remembered between sessions (statprism.ini)
* Interface translations (i18n) with language switching
* Modules regrouped in the registry with shared, family-based icons
* Online user guide (Read the Docs)
* Packaging prepared for Nuitka-built Windows executables
