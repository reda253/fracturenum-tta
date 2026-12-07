"""Shared cartography standard: one helper for every map of the project.

The interface is frozen in ``docs/05_analyse_spatiale.md`` §5 so that index,
typology, hotspots, optimisation, the report and the dashboard all draw the
same map without depending on each other:

    choropleth(gdf, column, *, scheme="quintiles", palette="vulnerability",
               title="", legend_title="", ax=None, provinces=True) -> plt.Axes
    categorical(gdf, column, *, colors=None, title="", ax=None) -> plt.Axes
    save(fig, name) -> Path

Rules (spec §15):
- sequential orange palette for vulnerability, LISA colours for clusters;
- missing values in light grey, always labelled "Donnée manquante" (never 0);
- province outlines over every map;
- French text, no axes, north arrow, 20 km scale bar, source line.

Overlays (optimisation sites, demand points) are drawn by the caller on the
returned ``Axes``::

    ax = maps.choropleth(communes, "ivnc", title="IVNC")
    sites.plot(ax=ax, color="#111111", markersize=8)
    maps.save(ax.figure, "opt_sites_map")

``save`` takes a ``Figure``, as frozen in the plan; when only an ``Axes`` is at
hand, pass ``ax.figure``.
"""
from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch

from src import config

# mapclassify calls the quintile scheme "quantiles"; the plan uses "quintiles"
_SCHEMES = {
    "quintiles": "quantiles",
    "quantiles": "quantiles",
    "equal_interval": "equal_interval",
    "fisher_jenks": "fisher_jenks",
    "natural_breaks": "natural_breaks",
    "percentiles": "percentiles",
}

# fallback palette for categorical maps that are not LISA clusters
_QUALITATIVE = [
    "#0E6E64", "#C25A2C", "#2C7BB6", "#D9A441", "#7E5A9B",
    "#4C9F70", "#B5525C", "#5C8FB2", "#8A8A3C", "#A46C3F",
]


# --- internals --------------------------------------------------------------
def _to_metric(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Map into EPSG:32630 (metres): the scale bar is wrong in degrees."""
    if gdf.crs is None:
        raise ValueError(
            "the GeoDataFrame has no CRS: set it before mapping "
            "(communes_features.gpkg is EPSG:32630)"
        )
    if gdf.crs.to_epsg() != 32630:
        return gdf.to_crs(config.CRS_METRIC)
    return gdf


def _resolve_cmap(palette):
    """Name, list of colours or Colormap -> a matplotlib Colormap."""
    if palette == "vulnerability":
        return LinearSegmentedColormap.from_list("vulnerability", config.VULN_PALETTE)
    if isinstance(palette, (list, tuple)):
        return LinearSegmentedColormap.from_list("custom", list(palette))
    return plt.get_cmap(palette)


def _check_column(gdf: gpd.GeoDataFrame, column: str) -> None:
    if column not in gdf.columns:
        raise KeyError(
            f"{column!r} is not a column of the GeoDataFrame. "
            f"Available columns: {sorted(map(str, gdf.columns))}"
        )


def _draw_provinces(gdf: gpd.GeoDataFrame, ax) -> None:
    """Dark outline of the province boundaries, over the choropleth."""
    if "province" not in gdf.columns:
        return
    gdf.dissolve(by="province").boundary.plot(
        ax=ax, color="#3A3A3A", linewidth=0.9, zorder=5
    )


def _north_arrow(ax) -> None:
    ax.annotate(
        "",
        xy=(0.955, 0.955), xytext=(0.955, 0.885),
        xycoords="axes fraction", textcoords="axes fraction",
        arrowprops={"arrowstyle": "-|>", "color": "#333333", "lw": 1.4},
        zorder=7,
    )
    ax.text(
        0.955, 0.965, "N", transform=ax.transAxes,
        ha="center", va="bottom", fontsize=10, fontweight="bold", zorder=7,
    )


def _scale_bar(ax) -> None:
    """A 20 km line, in metres (the data CRS), bottom-left of the map."""
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    length = config.MAP_SCALE_KM * 1000
    x = x0 + 0.05 * (x1 - x0)
    y = y0 + 0.05 * (y1 - y0)
    ax.plot([x, x + length], [y, y], color="#333333", lw=3, solid_capstyle="butt", zorder=7)
    ax.text(
        x + length / 2, y + 0.012 * (y1 - y0), f"{config.MAP_SCALE_KM} km",
        ha="center", va="bottom", fontsize=8, color="#333333", zorder=7,
    )


def _decorate(ax, fig, title: str) -> None:
    ax.set_axis_off()
    ax.set_aspect("equal")
    if title:
        ax.set_title(title, fontsize=13, loc="left", pad=10)
    _north_arrow(ax)
    _scale_bar(ax)
    fig.text(
        0.01, 0.005, config.SOURCE_LINE,
        fontsize=7, color="#666666", ha="left", va="bottom",
    )


def _new_axes(ax):
    """Return ``(axes, figure)``, reusing the caller's axes when given."""
    if ax is not None:
        return ax, ax.figure
    fig, axes = plt.subplots(figsize=config.MAP_FIGSIZE)
    return axes, fig


def _category_colors(column: str, categories: list, colors) -> dict:
    """Stable colour per category: explicit dict/list, LISA, or qualitative."""
    if isinstance(colors, dict):
        mapping = {str(k): v for k, v in colors.items()}
        spare = [c for c in _QUALITATIVE if c not in mapping.values()]
        for index, category in enumerate(categories):
            mapping.setdefault(str(category), spare[index % len(spare)])
        return mapping

    if isinstance(colors, (list, tuple)):
        return {
            str(category): colors[index % len(colors)]
            for index, category in enumerate(categories)
        }

    if column.startswith("lisa_class"):
        mapping = dict(config.LISA_COLORS)
        for category in categories:
            mapping.setdefault(str(category), config.MISSING_COLOR)
        return mapping

    return {
        str(category): _QUALITATIVE[index % len(_QUALITATIVE)]
        for index, category in enumerate(categories)
    }


# --- public interface (frozen) ---------------------------------------------
def choropleth(gdf: gpd.GeoDataFrame, column: str, *, scheme: str = "quintiles",
               palette="vulnerability", title: str = "", legend_title: str = "",
               ax=None, provinces: bool = True):
    """Quintile choropleth of ``column``; returns the ``Axes``.

    ``scheme`` is a mapclassify scheme ("quintiles", "equal_interval",
    "fisher_jenks", ...); when the column has fewer than ``MAP_CLASSES``
    distinct values the map falls back to a continuous scale instead of
    failing. Missing values are drawn in grey and labelled.
    """
    _check_column(gdf, column)
    data = _to_metric(gdf)
    if not pd.api.types.is_numeric_dtype(data[column]):
        raise ValueError(
            f"{column!r} is not numeric: use categorical() for classes and types"
        )

    ax, fig = _new_axes(ax)
    scheme_name = _SCHEMES.get(scheme, scheme)
    distinct = data[column].dropna().nunique()
    use_scheme = scheme_name if distinct >= config.MAP_CLASSES else None

    if use_scheme:
        legend_kwds = {
            "title": legend_title or column,
            "loc": "lower right",
            "fontsize": 8,
            "title_fontsize": 9,
            "frameon": False,
        }
    else:
        legend_kwds = {"label": legend_title or column, "shrink": 0.6}

    data.plot(
        column=column,
        scheme=use_scheme,
        k=config.MAP_CLASSES if use_scheme else None,
        cmap=_resolve_cmap(palette),
        legend=True,
        legend_kwds=legend_kwds,
        missing_kwds={"color": config.MISSING_COLOR, "label": "Donnée manquante"},
        edgecolor="white",
        linewidth=0.3,
        ax=ax,
    )
    if provinces:
        _draw_provinces(data, ax)
    _decorate(ax, fig, title)
    return ax


def _legend_title(column: str) -> str:
    """Human, French legend title; the column name alone is not readable."""
    known = {
        "lisa_class": "Classe LISA",
        "type_label": "Type de commune",
        "province": "Province",
    }
    return known.get(column, column.replace("_", " "))


def categorical(gdf: gpd.GeoDataFrame, column: str, *, colors=None,
                title: str = "", ax=None):
    """Categorical map (commune types, LISA classes); returns the ``Axes``.

    ``colors`` may be a ``{category: colour}`` dict, a list used in order, or
    ``None``: LISA columns get the frozen LISA palette, anything else gets a
    stable qualitative palette.
    """
    _check_column(gdf, column)
    data = _to_metric(gdf)
    ax, fig = _new_axes(ax)

    values = data[column]
    present = [v for v in pd.unique(values.dropna())]
    if column.startswith("lisa_class"):
        order = {name: index for index, name in enumerate(config.LISA_ORDER)}
        present.sort(key=lambda v: (order.get(str(v), 99), str(v)))
    else:
        present.sort(key=str)

    mapping = _category_colors(column, present, colors)
    face = values.map(lambda v: mapping.get(str(v), config.MISSING_COLOR))
    data.plot(color=face, edgecolor="white", linewidth=0.3, ax=ax)

    handles = [
        Patch(facecolor=mapping[str(category)], edgecolor="white", label=str(category))
        for category in present
    ]
    if values.isna().any():
        handles.append(
            Patch(facecolor=config.MISSING_COLOR, edgecolor="white",
                  label="Donnée manquante")
        )
    if handles:
        ax.legend(
            handles=handles, loc="lower right", frameon=False,
            fontsize=8, title=_legend_title(column), title_fontsize=9,
        )

    if "province" in data.columns:
        _draw_provinces(data, ax)
    _decorate(ax, fig, title)
    return ax


def save(fig, name: str) -> Path:
    """Write ``data/processed/fig_<name>.png`` at 200 dpi and return the path."""
    stem = Path(str(name)).stem
    if not stem.startswith("fig_"):
        stem = f"fig_{stem}"
    path = config.PROCESSED / f"{stem}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=config.MAP_DPI, bbox_inches="tight", facecolor="white")
    print(f"wrote {path}")
    return path
