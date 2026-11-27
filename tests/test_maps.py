"""Checks for the shared map standard (src/maps.py, plan_cartography §5/§8)."""
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Polygon

from src import config, maps


@pytest.fixture(autouse=True)
def _close_figures():
    yield
    plt.close("all")


def _toy(values=(2, 4, 6, 8, 10, 12, 14, 16, None), crs="EPSG:4326"):
    """3 x 3 grid of squares; the last cell carries a missing value."""
    cells = []
    for row in range(3):
        for col in range(3):
            x, y = -5.9 + 0.1 * col, 35.7 + 0.1 * row
            cells.append(Polygon([(x, y), (x + 0.09, y), (x + 0.09, y + 0.09),
                                  (x, y + 0.09)]))
    frame = pd.DataFrame({
        "code_commune": [f"c{i}" for i in range(9)],
        "province": ["A"] * 5 + ["B"] * 4,
        "value": values,
    })
    return frame, cells, crs


def _gdf(values=(2, 4, 6, 8, 10, 12, 14, 16, None), crs="EPSG:4326"):
    import geopandas as gpd

    frame, cells, crs = _toy(values, crs)
    return gpd.GeoDataFrame(frame, geometry=cells, crs=crs)


def test_choropleth_returns_axes_and_saves(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROCESSED", tmp_path)
    gdf = _gdf()
    ax = maps.choropleth(gdf, "value", title="Vulnérabilité")
    assert isinstance(ax, plt.Axes)
    assert ax.get_title(loc="left") == "Vulnérabilité"
    assert not ax.axison  # axes removed

    path = maps.save(ax.figure, "toy_choropleth")
    assert path == tmp_path / "fig_toy_choropleth.png"
    assert path.exists() and path.stat().st_size > 1000


def test_choropleth_reprojects_from_wgs84():
    gdf = _gdf()
    assert gdf.crs.to_epsg() == 4326
    ax = maps.choropleth(gdf, "value")
    # the helper maps in EPSG:32630; the toy frame itself is left untouched
    assert gdf.crs.to_epsg() == 4326
    assert len(ax.collections) > 0


def test_choropleth_accepts_external_axes():
    gdf = _gdf()
    fig, ax = plt.subplots()
    assert maps.choropleth(gdf, "value", ax=ax) is ax


def test_choropleth_handles_missing_values():
    gdf = _gdf()
    assert gdf["value"].isna().sum() == 1
    ax = maps.choropleth(gdf, "value")
    labels = [t.get_text() for t in ax.get_legend().get_texts()]
    assert "Donnée manquante" in labels


def test_choropleth_falls_back_when_too_few_classes():
    gdf = _gdf((1, 1, 2, 2, 3, 3, 3, 3, None))
    ax = maps.choropleth(gdf, "value")  # no exception on 3 distinct values
    assert isinstance(ax, plt.Axes)


def test_choropleth_rejects_unknown_column():
    with pytest.raises(KeyError, match="not a column"):
        maps.choropleth(_gdf(), "nope")


def test_choropleth_rejects_non_numeric():
    gdf = _gdf()
    gdf["label"] = "x"
    with pytest.raises(ValueError, match="not numeric"):
        maps.choropleth(gdf, "label")


def test_choropleth_requires_a_crs():
    gdf = _gdf().set_crs(None, allow_override=True)
    with pytest.raises(ValueError, match="no CRS"):
        maps.choropleth(gdf, "value")


def test_categorical_legend_and_missing():
    gdf = _gdf()
    gdf["type_label"] = ["A", "A", "B", "B", "B", "C", "C", "C", None]
    ax = maps.categorical(gdf, "type_label", title="Types")
    labels = [t.get_text() for t in ax.get_legend().get_texts()]
    assert labels[:3] == ["A", "B", "C"]
    assert labels[-1] == "Donnée manquante"


def test_categorical_uses_the_lisa_palette():
    gdf = _gdf()
    gdf["lisa_class"] = ["HH", "HH", "LL", "LL", "ns", "ns", "HL", "LH", None]
    ax = maps.categorical(gdf, "lisa_class")
    labels = [t.get_text() for t in ax.get_legend().get_texts()]
    assert labels[:5] == ["HH", "LL", "HL", "LH", "ns"]
    legend_colors = [h.get_facecolor() for h in ax.get_legend().get_patches()]
    expected = matplotlib.colors.to_rgba(config.LISA_COLORS["HH"])
    assert np.allclose(legend_colors[0], expected)


def test_categorical_accepts_explicit_colors():
    gdf = _gdf()
    gdf["type"] = [1, 1, 2, 2, 2, 3, 3, 3, None]
    colors = {1: "#111111", 2: "#222222", 3: "#333333"}
    ax = maps.categorical(gdf, "type", colors=colors)
    assert len(ax.get_legend().get_patches()) == 4  # three types + missing


def test_save_does_not_double_the_prefix(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROCESSED", tmp_path)
    fig, _ = plt.subplots()
    assert maps.save(fig, "fig_ready").name == "fig_ready.png"
    assert maps.save(fig, "plain").name == "fig_plain.png"


def test_save_uses_the_standard_dpi(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROCESSED", tmp_path)
    fig, _ = plt.subplots(figsize=(2, 2))
    path = maps.save(fig, "dpi_check")
    import matplotlib.image as mpimg

    image = mpimg.imread(path)
    # 2 in at 200 dpi is roughly 400 px; bbox_inches="tight" trims a little
    assert image.shape[0] > 300
