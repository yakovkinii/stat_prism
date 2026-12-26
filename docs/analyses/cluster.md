# Cluster analysis

```{image} ../_static/img/cluster.png
:align: right
:width: 240px
:alt: Cluster scatter example
```

Groups respondents into clusters based on their values across several variables.

## When to use it

To find natural segments in your sample – for example, grouping respondents by a profile of
scores.

## Inputs

- **Variables**: the numeric/ordinal columns that define similarity between respondents.

## Options

- **Method**: **Hierarchical** (default) or **KMeans**.
- **Linkage** (hierarchical): Ward (default), Average, Complete, or Single.
- **Number of clusters**. If many respondents have the same answers, fewer clusters may be possible; a
  note then says how many were formed.
- **Standardize variables**: z-scores each variable first, so variables on larger scales
  do not dominate the distance.
- **Show per-observation assignments**: adds a per-respondent cluster table.
- **Verbal indicators** (in-table columns), **Verbal report** (dropdown for how much written
  interpretation), and **Plots**.

## Output

- **Cluster sizes** and **centroids** (the average profile of each cluster).
- A **silhouette** score indicating how well-separated the clusters are.
- A 2-D **cluster scatter** (via PCA), a **dendrogram** for hierarchical clustering, and a
  **k-selection** plot to help choose the number of clusters.
- Per-respondent **assignments** (if enabled).

## Notes

- Results are reproducible – the clustering and 2-D projection use a fixed random seed.
- Standardizing is usually advisable when variables are on different scales.
