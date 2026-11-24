# Plan — Hotspots and cartography (`src/spatial.py`, `src/maps.py`)

**Owner:** Oubay · **Due:** 30 Nov · **Method reference:** spec §13 part 2, §15 (map style)
**Shared rules:** [plan_layer2_harmonize_index.md](plan_layer2_harmonize_index.md) · **Inputs from:** [plan_index.md](plan_index.md), [plan_typology.md](plan_typology.md)

## 1. Goal

Two jobs:
1. **Hotspots (`src/spatial.py`):** is vulnerability geographically concentrated? Where are the clusters of vulnerable communes (High–High), the isolated pockets (High–Low), and the favoured towns surrounded by vulnerable communes (Low–High, natural sites for a proximity centre)?
2. **Map standard (`src/maps.py`):** one helper that every module (index, typology, hotspots, optimisation, dashboard, report) uses, so all maps look the same.

## 2. Inputs

| File | Columns |
|---|---|
| `data/processed/communes_features.gpkg` | geometry (EPSG:32630), `code_commune`, `name_fr`, `province`, `pop_2024`, `internet_use_est_pct`, `illiteracy_gender_gap_pts` |
| `data/processed/ivnc_results.csv` | `code_commune`, `ivnc`, `axis_A`..`axis_D` |
| `data/processed/typology.csv` | `type`, `type_label` (for the side-by-side map) |

**Until the index exists,** run everything on `internet_use_est_pct` and the temporary axes from [plan_typology.md §2](plan_typology.md). The code is identical; only the column changes.

**Already checked on our data:**
- Queen contiguity on the 146 communes has **no islands**; neighbours: mean 5.1, min 2, max 9.
- Moran's I of `internet_use_est_pct` = **0.64** (p = 0.001): strong spatial structure, so LISA will find clusters.
- LISA on `illiteracy_10p_pct`: 43 communes significant at 0.05 *before* FDR correction.

## 3. Outputs (file contract)

`data/processed/hotspots.csv`:

| Column | Meaning |
|---|---|
| `code_commune` | text key |
| `lisa_class` | `HH`, `LH`, `LL`, `HL` or `ns` (on `ivnc`, FDR-corrected) |
| `lisa_p` | permutation p-value |
| `lisa_p_fdr` | significance after FDR (bool, or the FDR threshold applied) |
| `gi_z` | Getis–Ord Gi* z-score (control) |
| `lisa_class_A` … `lisa_class_D` | same LISA on each axis score |
| `lisa_class_bv` | bivariate LISA IVNC × `internet_use_est_pct` (bonus) |

Plus:
- `data/processed/hotspots_global.csv`: Moran's I, p-value, z and number of HH/HL/LH/LL per variable;
- figures (§7);
- dictionary rows (layer `spatial`).

## 4. Method, step by step

```python
def load() -> gpd.GeoDataFrame                         # features + ivnc (+ temporary axes)
def weights(gdf, kind="queen") -> libpysal.weights.W   # row-standardised; "knn6" for robustness
def global_moran(y, w, seed=42) -> dict
def local_moran(y, w, seed=42, alpha=0.05) -> pd.DataFrame   # q, p, fdr-significant, class
def getis_ord(y, w, seed=42) -> pd.Series
def bivariate(x, y, w, seed=42) -> pd.Series
def main() -> None
```

### 4.1 Spatial weights
```python
import libpysal
w = libpysal.weights.Queen.from_dataframe(gdf, use_index=False)
w.transform = "r"                                   # row-standardised
w_knn = libpysal.weights.KNN.from_dataframe(gdf, k=6); w_knn.transform = "r"
```
Queen is the main choice; 6 nearest neighbours is the robustness check (report how many classes change).

### 4.2 Global Moran's I
```python
import esda, numpy as np
np.random.seed(42)                 # esda 2.6: Moran() has NO seed argument
mi = esda.Moran(y, w, permutations=999)
mi.I, mi.p_sim, mi.z_sim
```

### 4.3 Local Moran (LISA) with FDR
```python
lisa = esda.Moran_Local(y, w, permutations=999, seed=42)   # Moran_Local does take seed
threshold = esda.fdr(lisa.p_sim, 0.05)                      # Benjamini-Hochberg
significant = lisa.p_sim <= threshold
classes = np.select([lisa.q == 1, lisa.q == 2, lisa.q == 3, lisa.q == 4],
                    ["HH", "LH", "LL", "HL"])
lisa_class = np.where(significant, classes, "ns")
```

Reading, for public action:

| Class | Meaning | Action |
|---|---|---|
| HH | vulnerable commune among vulnerable ones | provincial or inter-commune programme |
| LL | favoured among favoured | support hubs |
| HL | vulnerable pocket in a favoured area | targeted local action |
| LH | favoured town among vulnerable ones | natural site for a proximity centre (input for the optimisation discussion) |

### 4.4 Getis–Ord Gi* (control)
`esda.G_Local(y, w, star=True, permutations=999, seed=42)`. Report how many LISA HH communes are also significant positive Gi*.

### 4.5 Run on
`ivnc` (main), each of `axis_A`..`axis_D`, and as bonuses `internet_use_est_pct` (context) and `illiteracy_gender_gap_pts` (gender-gap hotspots). Bivariate: `esda.Moran_Local_BV(x=ivnc, y=internet_use_est_pct, w=w, permutations=999, seed=42)`.

## 5. Map standard — `src/maps.py`

One helper used by everyone (index, typology, optimisation, report, and the static images in the dashboard):

```python
def choropleth(gdf, column, *, scheme="quintiles", palette="vulnerability",
               title="", legend_title="", ax=None, provinces=True) -> plt.Axes
def categorical(gdf, column, *, colors=None, title="", ax=None) -> plt.Axes   # types, LISA
def save(fig, name) -> Path            # data/processed/fig_<name>.png, dpi 200
```

Rules:
- **Vulnerability palette** (spec §15): sequential orange, `#FDF1DE → #7E2A10`, 5 classes (quintiles). Build it with `matplotlib.colors.LinearSegmentedColormap.from_list`.
- **LISA colours:** HH `#d7191c`, LL `#2c7bb6`, HL `#fdae61`, LH `#abd9e9`, ns `#eeeeee`.
- **Missing values:** light grey with the label "Donnée manquante" (`missing_kwds`).
- **Province boundaries:** dissolve `communes_features.gpkg` by `province` and draw a dark outline over every map.
- **Text in French:** title, legend, a source line in the bottom-left ("Source : HCP RGPH 2024, Ookla, OSM — calculs FractureNum").
- Remove the axes; add a north arrow (a simple `ax.annotate` arrow). `matplotlib_scalebar` is **not** in the image, so draw the scale bar by hand (a line of 20 km in EPSG:32630 metres) or skip it.
- Classification with `mapclassify` (installed, checked): `scheme="quantiles", k=5`.
- `esda.fdr`, `esda.G_Local`, `esda.Moran_Local_BV` and `libpysal.weights.KNN.from_dataframe` were all checked in the image (esda 2.6.0, libpysal 4.12.1). On `internet_use_est_pct`, the FDR threshold is 0.011 and leaves 33 significant communes.

### Maps to deliver (report + dashboard)

| Map | Data | Made by |
|---|---|---|
| IVNC quintiles | `ivnc_results.ivnc` | index |
| 4 axis maps | `axis_A..D` | index |
| Commune types | `typology.type_label` | typology |
| LISA clusters | `hotspots.lisa_class` | this plan |
| Moran scatter plot | `ivnc` vs its spatial lag | this plan (`esda`'s `moran_scatterplot` or by hand) |
| LISA map + type map side by side | both | this plan (the pitch slide "L'arrière-pays rifain n'est pas un problème, mais trois") |
| Selected sites and covered areas | `centres_selected.csv` | optimisation |

## 6. Pitfalls
- **MAUP and commune sizes:** Tanger is small and very dense, mountain communes are huge. Say so in the report; don't over-read one isolated significant commune.
- Without FDR, about 7 of 146 communes are "significant" by chance at 0.05. Always report the FDR result.
- The esda seed difference: `Moran` needs `np.random.seed`, while `Moran_Local`/`G_Local` take `seed=`. Without it, results change at every run and tests fail.
- `Queen.from_dataframe` needs `use_index=False` (or an explicit index) in libpysal 4.12, to avoid a warning and an ID mix-up.
- HL and LH are rare and easy to misread: keep the action table next to the map.

## 7. Figures
Save in `data/processed/`:
- `fig_lisa_map.png`
- `fig_moran_scatter.png`
- `fig_lisa_axes.png` (4 small maps)
- `fig_lisa_types_side_by_side.png`
- `fig_gender_gap_hotspots.png` (bonus)

## 8. Tests (`tests/test_spatial.py`)
- **Unit:**
  - on a 3 × 3 grid of squares with a high-value block in a corner, LISA finds HH there;
  - `weights()` on the real gpkg has no islands and is row-standardised (rows sum to 1);
  - two runs with seed 42 give identical classes.
- **On the output:**
  - 146 rows, unique codes;
  - `lisa_class` values in {HH, LH, LL, HL, ns};
  - `lisa_p` in [0, 1];
  - `hotspots_global.csv` has a row for `ivnc` with its Moran's I.
- **`src/maps.py`:** `choropleth` returns an Axes and writes a PNG for a toy GeoDataFrame, including one NaN value.

## 9. Notebook `notebooks/04_typology_hotspots.ipynb` (second half)
- `%matplotlib inline` at the top.
- Contents: Moran results table, LISA map, Moran scatter plot, queen vs KNN6 comparison, Gi* agreement, the side-by-side slide, and a short "lecture pour l'action publique" paragraph per HH cluster.

## 10. Definition of done
- [ ] `src/maps.py` merged **first**, so the index and the optimisation can use it
- [ ] `python -m src.spatial` runs in Docker and writes `hotspots.csv` and `hotspots_global.csv`
- [ ] FDR-corrected classes, queen + KNN6 robustness reported
- [ ] `pytest tests` green, dictionary rows added
- [ ] Notebook 04 executed with outputs

## 11. Start now
1. Write `src/maps.py` today and share it.
2. Write `spatial.py` on `internet_use_est_pct` and the temporary axes.
3. Switch to `ivnc` when `ivnc_results.csv` is merged.
