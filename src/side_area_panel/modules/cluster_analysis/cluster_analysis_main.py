#  Copyright (C) 2023-2026  StatPrism Team
#  Balashevych O. K., Petrova N. V., Yakovkin I. I.
#
#  This file is part of StatPrism.
#
#  StatPrism is free software: you can redistribute it and/or modify it under
#  the terms of the GNU General Public License as published by the Free Software
#  Foundation, either version 3 of the License, or (at your option) any later
#  version.
#
#  StatPrism is distributed in the hope that it will be useful, but WITHOUT ANY
#  WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR
#  A PARTICULAR PURPOSE.  See the GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License along with
#  StatPrism.  If not, see <https://www.gnu.org/licenses/>.


import logging

import numpy as np
from scipy.cluster.hierarchy import fcluster
from scipy.cluster.hierarchy import linkage as scipy_linkage
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score

from src.common.decorators import log_function
from src.common.qcolor import Colors
from src.common.translations import t
from src.data.data import OrdinalCastError
from src.data.data_manager import DATA_MANAGER
from src.side_area_panel.modules.cluster_analysis.cluster_analysis_result import ClusterAnalysisResult, ClusterMethod
from src.side_area_panel.modules.common.prose import ProseDetail, prose_at_least, prose_enabled
from src.side_area_panel.modules.common.result.html_result import Cell, HTMLTableV2, Row
from src.side_area_panel.modules.common.result.plot_result import (
    Dendrogram,
    Line,
    LinePlotConfig,
    PlotV2,
    Scatter,
    ScatterPlotConfig,
)
from src.side_area_panel.modules.common.utility import (
    format_r_apa,
    format_statistic_apa,
    format_value_apa,
    indefinite_article,
    ordinal_cast_error_message,
    ordinal_numeric_cast_warning,
)

_ROW_ID_COLUMN = "__STATPRISM_ROW_ID__"


def _fail(result: ClusterAnalysisResult, message: str) -> ClusterAnalysisResult:
    """Show a validation message to the user and log it, then stop."""
    logging.warning("Cluster: %s", message)
    result.set_error(message)
    return result


# Clusters whose largest and smallest share differ by at most this many percentage points are
# described as comparable in size, unless the largest is more than twice the smallest (many small clusters).
_BALANCED_SPREAD = 15.0
_BALANCED_RATIO = 2.0


def _cut_tree(linkage_matrix, k: int):
    """Cluster number of every respondent, for ``k`` clusters or, with ties, the nearest number below."""
    labels = fcluster(linkage_matrix, t=k, criterion="maxclust")
    if len(np.unique(labels)) < k:  # scipy can miss a cut when k is close to the number of respondents
        merges = len(linkage_matrix) + 1 - k
        height = linkage_matrix[merges - 1, 2] if merges else 0.0
        by_height = fcluster(linkage_matrix, t=height, criterion="distance")
        if len(np.unique(by_height)) > len(np.unique(labels)):
            labels = by_height
    return labels - 1


def _silhouette_key(score: float) -> str:
    if score > 0.7:
        return "strong"
    if score > 0.5:
        return "reasonable"
    if score > 0.25:
        return "weak"
    return "none"


@log_function
def recalculate_cluster_analysis_study(elements, result: ClusterAnalysisResult, update) -> ClusterAnalysisResult:
    """Validate inputs, run K-means (optionally on standardised variables), and report the
    cluster sizes + centroids, a silhouette quality score, a 2-D cluster scatter and the
    per-observation assignments. `update(pct)` drives the progress bar. Unexpected exceptions
    are handled centrally by the panel's recalculate()."""
    cfg = result.config
    result.result_elements = []
    result.warnings = []

    method = ClusterMethod(cfg.method)

    selected = cfg.column_selector[0]
    if not selected:
        result.set_placeholder(t("cluster.msg.select_variable"))
        return result
    update(5)

    data = DATA_MANAGER.get_data_from_data_label(
        data_label=cfg.data_source,
        current_result_id=result.unique_id,
    )

    # Clustering is numeric (Euclidean distance): ordinal columns are used via their face values
    # (error on non-numeric categories, warn that they were cast). Non-numeric columns are dropped.
    try:
        df, cast = data.get_numeric_face_dataframe(selected)
    except OrdinalCastError as error:
        return _fail(result, ordinal_cast_error_message(error.column_name))
    if cast:
        result.set_warning(ordinal_numeric_cast_warning(cast))
    ids = data.get_id_series().reindex(df.index)
    df = df.select_dtypes(include=[np.number]).astype(float)
    columns = list(df.columns)
    df[_ROW_ID_COLUMN] = ids
    df = df.dropna(axis=0)
    n_rows, n_cols = df.shape
    n_cols -= 1
    if n_cols < 1:
        return _fail(result, t("cluster.msg.select_variable"))
    k = cfg.n_clusters
    if n_rows < k:
        return _fail(result, t("cluster.msg.not_enough", n=k))

    id_labels = df[_ROW_ID_COLUMN].tolist()
    original = df[columns].values
    standardize = bool(cfg.standardize)
    verbal = bool(cfg.verbal_indicators)

    # K-means uses Euclidean distance, so optionally z-score the variables first.
    if standardize:
        std = original.std(axis=0, ddof=0)
        std[std == 0] = 1.0
        x = (original - original.mean(axis=0)) / std
    else:
        x = original

    update(10)
    linkage_method = (cfg.linkage or "Ward").lower()
    linkage_matrix = None
    inertia = None
    if method == ClusterMethod.HIERARCHICAL:
        linkage_matrix = scipy_linkage(x, method=linkage_method)
        labels = _cut_tree(linkage_matrix, k)
    else:
        kmeans = KMeans(n_clusters=k, n_init=10, random_state=0)
        labels = kmeans.fit_predict(x)
        inertia = kmeans.inertia_
    # Ties (the same answers, the same distances) can leave fewer clusters than requested.
    found, labels = np.unique(labels, return_inverse=True)
    requested, k = k, len(found)
    counts = np.bincount(labels, minlength=k)
    update(25)

    try:
        silhouette = silhouette_score(x, labels) if len(np.unique(labels)) > 1 else float("nan")
    except Exception:  # pragma: no cover - defensive
        silhouette = float("nan")
    update(30)

    # ----- Centroids (in original units) + sizes + prose -----
    centroid_table = HTMLTableV2(table_caption=t("cluster.caption.centroids"))
    centroid_table.add_title_row_apa(
        Row(
            [
                Cell(t("cluster.col.cluster")),
                Cell(t("cluster.col.size"), center=True),
                Cell(t("cluster.col.percent"), center=True),
            ]
            + [Cell(col, center=True) for col in columns]
        )
    )
    if k < requested:
        centroid_table.table_note = t("cluster.note.fewer", found=k, wanted=requested)
    cluster_rows = []
    for c in range(k):
        cluster_original = original[labels == c]
        centroid = cluster_original.mean(axis=0) if cluster_original.size else np.full(n_cols, np.nan)
        cluster_rows.append({"size": int(counts[c]), "centroid": [float(v) for v in centroid]})
        centroid_table.add_single_row_apa(
            Row(
                [
                    Cell(str(c + 1), push_to_left=True),
                    Cell(str(int(counts[c])), center=True),
                    Cell(format_value_apa(100.0 * counts[c] / n_rows, 1), center=True),
                ]
                + [Cell(format_statistic_apa(v, 2), center=True) for v in centroid]
            )
        )

    # Deterministic (hierarchical) numeric supplement: label-invariant signatures that a trusted R
    # run (hclust/cutree/cluster::silhouette) can reproduce -- the merge heights, the mean silhouette,
    # and the per-cluster size + centroid sorted canonically so cluster numbering does not matter.
    # (KMeans is reproducible via random_state=0 but its centroids are not cross-validated against R.)
    if method == ClusterMethod.HIERARCHICAL and linkage_matrix is not None:
        centroid_table.add_numeric_supplement(
            {
                "kind": "cluster_hierarchical",
                "silhouette": float(silhouette),
                "heights": sorted(float(h) for h in linkage_matrix[:, 2]),
                "clusters": sorted(cluster_rows, key=lambda row: tuple(row["centroid"])),
            }
        )

    # Layered description: a one-line verdict at Headline, the size balance from Key findings up,
    # the explicit size list + standardisation note from Significant up, and the numeric silhouette
    # at Full. Sizes are stated as percentages so the balance reads the same regardless of N.
    detail = cfg.interpretation
    if prose_enabled(detail):
        sil_label = t(f"cluster.sil.{_silhouette_key(silhouette)}") if not np.isnan(silhouette) else ""
        parts = [
            (
                t("cluster.report.headline", article=indefinite_article(k), k=k, label=sil_label)
                if sil_label
                else t("cluster.report.headline_plain", article=indefinite_article(k), k=k)
            )
        ]
        if prose_at_least(detail, ProseDetail.KEY) and k >= 2:
            pct = 100.0 * counts / n_rows
            max_pct, min_pct = float(pct.max()), float(pct.min())
            # Check comparability first: a small spread is "balanced" even when the larger share
            # happens to exceed 50% (e.g. a 55/45 two-cluster split is comparable, not dominated).
            if max_pct - min_pct <= _BALANCED_SPREAD and max_pct <= _BALANCED_RATIO * min_pct:
                parts.append(t("cluster.report.balanced"))
            elif max_pct > 50.0:
                parts.append(
                    t(
                        "cluster.report.dominant",
                        max_pct=format_value_apa(max_pct, 1),
                        min_pct=format_value_apa(min_pct, 1),
                    )
                )
            else:
                parts.append(
                    t(
                        "cluster.report.uneven",
                        min_pct=format_value_apa(min_pct, 1),
                        max_pct=format_value_apa(max_pct, 1),
                    )
                )
        if prose_at_least(detail, ProseDetail.SIGNIFICANT):
            parts.append(t("cluster.report.summary", sizes=", ".join(str(int(s)) for s in counts)))
            parts.append(t("cluster.report.standardized") if standardize else t("cluster.report.unstandardized"))
        if prose_at_least(detail, ProseDetail.FULL):
            # Methods note: which algorithm produced the solution (and, for hierarchical, its linkage).
            if method == ClusterMethod.HIERARCHICAL:
                parts.append(t("cluster.report.method_hier", linkage=(cfg.linkage or "Ward")))
            else:
                parts.append(t("cluster.report.method_kmeans"))
        if prose_at_least(detail, ProseDetail.FULL) and not np.isnan(silhouette):
            parts.append(
                t(
                    "cluster.report.silhouette",
                    sil=format_r_apa(silhouette),
                    label=t(f"cluster.sil.{_silhouette_key(silhouette)}"),
                )
            )
        centroid_table.add_text("".join(parts))
    result.update_and_add_element(centroid_table, "cluster centroids")

    # ----- Quality table -----
    quality_table = HTMLTableV2(table_caption=t("cluster.caption.quality"))
    quality_header = [Cell(t("cluster.col.metric")), Cell(t("cluster.col.value"), center=True)]
    if verbal:
        quality_header.append(Cell(t("cluster.col.interpretation"), center=True))
    quality_table.add_title_row_apa(Row(quality_header))

    silhouette_cells = [
        Cell(t("cluster.metric.silhouette"), push_to_left=True),
        Cell(format_r_apa(silhouette), center=True),
    ]
    if verbal:
        silhouette_cells.append(
            Cell(t(f"cluster.sil.{_silhouette_key(silhouette)}") if not np.isnan(silhouette) else "—", center=True)
        )
    quality_table.add_single_row_apa(Row(silhouette_cells))

    if inertia is not None:
        inertia_cells = [
            Cell(t("cluster.metric.inertia"), push_to_left=True),
            Cell(format_statistic_apa(inertia, 1), center=True),
        ]
        if verbal:
            inertia_cells.append(Cell("—", center=True))
        quality_table.add_single_row_apa(Row(inertia_cells))
    result.update_and_add_element(quality_table, "cluster quality")

    # ----- Plots: k-selection sweep, dendrogram (hierarchical), 2-D scatter -----
    if cfg.plots:
        # The k-selection sweep refits the model for k=2..10, so it is the slow part: report
        # per-k progress across 30 -> 85.
        for i, plot in enumerate(_k_selection_plots(x, method, linkage_method, linkage_matrix, n_rows, update, 30, 85)):
            result.update_and_add_element(plot, f"cluster kselect {i}")
        if linkage_matrix is not None:
            result.update_and_add_element(_dendrogram_plot(linkage_matrix), "cluster dendrogram")
        scatter_plot = _build_scatter(x, original, labels, k, columns)
        if scatter_plot is not None:
            result.update_and_add_element(scatter_plot, "cluster scatter")
    update(90)

    # ----- Per-observation assignments (optional; can be large) -----
    if cfg.show_assignments:
        assign_table = HTMLTableV2(table_caption=t("cluster.caption.assignments"))
        assign_table.add_title_row_apa(
            Row([Cell(t("cluster.col.observation")), Cell(t("cluster.col.cluster"), center=True)])
        )
        for id_label, label in zip(id_labels, labels):
            assign_table.add_single_row_apa(Row([Cell(id_label, push_to_left=True), Cell(str(label + 1), center=True)]))
        result.update_and_add_element(assign_table, "cluster assignments")

    update(100)
    result.title_context = f"{k} clusters"
    return result


def _build_scatter(x: np.ndarray, original: np.ndarray, labels: np.ndarray, k: int, columns):
    """One scatter series per cluster in two dimensions: the two variables directly (in
    their original units) when exactly two are selected, otherwise the first two principal
    components of the clustered (possibly standardised) space."""
    n_cols = x.shape[1]
    if n_cols < 2:
        return None

    if n_cols == 2:
        coords = original
        x_title, y_title = columns[0], columns[1]
    else:
        pca = PCA(n_components=2, random_state=0)
        coords = pca.fit_transform(x)
        variance = pca.explained_variance_ratio_ * 100.0
        x_title = t("cluster.plot.pc", n=1, pct=format_value_apa(variance[0], 1))
        y_title = t("cluster.plot.pc", n=2, pct=format_value_apa(variance[1], 1))

    colors = Colors()
    items = []
    for c in range(k):
        mask = labels == c
        if not np.any(mask):
            continue
        label = t("cluster.plot.cluster_label", n=c + 1)
        items.append(
            Scatter(
                x=coords[mask, 0],
                y=coords[mask, 1],
                label=label,
                legend_string=label,
                config=ScatterPlotConfig(color=colors.get_color_list()),
            )
        )

    return PlotV2(
        items=items,
        title=t("cluster.plot.scatter"),
        plot_title=t("cluster.plot.scatter"),
        x_axis_title=x_title,
        y_axis_title=y_title,
    )


def _k_selection_plots(x, method, linkage_method, linkage_matrix, n_rows, update, lo, hi):
    """Sweep k = 2..min(10, n-1): mean silhouette for the chosen method (both methods), and
    the K-means inertia 'elbow' (K-means only), to help choose the number of clusters.
    Reports progress across [lo, hi] as the sweep proceeds."""
    max_k = min(10, n_rows - 1)
    if max_k < 2:
        return []
    ks = list(range(2, max_k + 1))
    silhouettes = []
    inertias = []
    for step, candidate_k in enumerate(ks):
        if method == ClusterMethod.HIERARCHICAL:
            labels_k = _cut_tree(linkage_matrix, candidate_k)
        else:
            model_k = KMeans(n_clusters=candidate_k, n_init=10, random_state=0)
            labels_k = model_k.fit_predict(x)
            inertias.append(model_k.inertia_)
        try:
            sil = silhouette_score(x, labels_k) if len(np.unique(labels_k)) > 1 else float("nan")
        except Exception:  # pragma: no cover - defensive
            sil = float("nan")
        silhouettes.append(sil)
        update(lo + (hi - lo) * (step + 1) / len(ks))

    colors = Colors()
    ks_arr = np.array(ks, dtype=float)
    plots = []

    sil_color = colors.get_color_list()
    plots.append(
        PlotV2(
            items=[
                Line(
                    x=ks_arr,
                    y=np.array(silhouettes, dtype=float),
                    label=t("cluster.metric.silhouette"),
                    legend_string=t("cluster.metric.silhouette"),
                    config=LinePlotConfig(color=sil_color),
                ),
                Scatter(x=ks_arr, y=np.array(silhouettes, dtype=float), label=t("cluster.metric.silhouette")),
            ],
            title=t("cluster.plot.kselect_sil"),
            plot_title=t("cluster.plot.kselect_sil"),
            x_axis_title=t("cluster.plot.k"),
            y_axis_title=t("cluster.metric.silhouette"),
        )
    )

    if inertias:  # K-means elbow
        inertia_color = colors.get_color_list()
        plots.append(
            PlotV2(
                items=[
                    Line(
                        x=ks_arr,
                        y=np.array(inertias, dtype=float),
                        label=t("cluster.metric.inertia"),
                        legend_string=t("cluster.metric.inertia"),
                        config=LinePlotConfig(color=inertia_color),
                    ),
                    Scatter(x=ks_arr, y=np.array(inertias, dtype=float), label=t("cluster.metric.inertia")),
                ],
                title=t("cluster.plot.kselect_inertia"),
                plot_title=t("cluster.plot.kselect_inertia"),
                x_axis_title=t("cluster.plot.k"),
                y_axis_title=t("cluster.metric.inertia"),
            )
        )

    return plots


def _dendrogram_plot(linkage_matrix):
    """Dendrogram of the agglomerative linkage (rendered by the Dendrogram plot item)."""
    return PlotV2(
        items=[Dendrogram(linkage_matrix=linkage_matrix, label=t("cluster.plot.dendrogram"))],
        title=t("cluster.plot.dendrogram"),
        plot_title=t("cluster.plot.dendrogram"),
        x_axis_title=t("cluster.plot.observations"),
        y_axis_title=t("cluster.plot.distance"),
    )
