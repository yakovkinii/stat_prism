# From exploratory to confirmatory factor analysis

A typical scale-development flow: explore the factor structure with EFA, then confirm it with CFA.
StatPrism can hand the EFA solution straight to a CFA so you do not re-enter the structure by hand.

## 1. Explore with EFA

Add an {doc}`../analyses/exploratory-factor-analysis` and select your items. Choose the
**correlation** (Pearson, or **Polychoric** for ordinal items), an **extraction method**, a
**rotation** (the default, *oblimin*, lets the factors correlate), and the
**number of factors**: type it, or let **Factors from** take it from Kaiser's rule or parallel analysis
(the scree plot helps you judge).

Read the **loadings**: each item should load strongly on one factor and weakly on the others.

## 2. Hand it to a CFA

At the bottom of the EFA settings, click **Create a CFA from this solution**. This creates a new
{doc}`../analyses/confirmatory-factor-analysis` and pre-configures it from the EFA: the same items
and number of factors, each item assigned to the factor it loaded on most strongly, factor
correlation enabled if the EFA rotation was oblique, the same factor names, and an Unweighted LS
(polychoric) estimator if the EFA used polychoric correlations. The new CFA is selected automatically.

(Run the EFA at least once first, so its loadings are available.)

## 3. Refine and confirm

Judge the CFA **fit indices** (chi-square, RMSEA, CFI, TLI, SRMR). To improve fit, turn on the
**Modification hints** and use **Apply cross-loadings** / **Apply correlated residuals** – only the
top few suggestions are listed (with the total in the heading). Tick one to free that parameter and
re-fit; the path diagram then shows the extra loading (dashed) or residual link.

## 4. Score and report

Once you are happy with the model, click **Create a scale from each factor** on the CFA. This adds
one {doc}`../data-processing/calculate-scale` step with a scale per factor. Items that load negatively on their
factor are inverted first. Name the scales (named factors pass their names on), then analyze or
export the scores as usual.
