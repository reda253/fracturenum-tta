# Plan — Commune typology (`src/clustering.py`)

**Owner:** Oubay · **Due:** 30 Nov · **Method reference:** spec §13 part 1
**Shared rules:** [plan_layer2_harmonize_index.md](plan_layer2_harmonize_index.md) · **Inputs from:** [plan_index.md](plan_index.md)

## 1. Goal

Group the 146 communes into **4–5 types** that share the same *kind* of vulnerability, and give each type a policy. The IVNC answers "how vulnerable?"; the typology answers "vulnerable **how**?". For example, two communes with the same IVNC can need a 4G mast in one case and digital mediation in the other.

## 2. Inputs

| File | Columns |
|---|---|
| `data/processed/ivnc_results.csv` (from the index) | `code_commune`, `axis_A`, `axis_B`, `axis_C`, `axis_D`, `ivnc` |
| `data/processed/communes_features.csv` | `name_fr`, `province`, `is_rural`, `pop_2024`, and `illiteracy_gender_gap_pts` for the optional variant |
| `data/processed/communes_features.gpkg` | geometry, for the type map |

**Until `ivnc_results.csv` exists, use temporary axis scores.** Compute them from `communes_features.csv` with the indicator list in [plan_index.md §4](plan_index.md): orient, min–max, then average per axis. Put this in `clustering.temporary_axes()`, delete it once the index is merged, and keep the rest of the code unchanged.

## 3. Outputs (file contract)

`data/processed/typology.csv`:

| Column | Meaning |
|---|---|
| `code_commune` | text key |
| `type` | integer 1..k, ordered by mean IVNC (1 = least vulnerable) |
| `type_label` | short French name, e.g. `Enclavée de montagne` |
| `transitional` | True if the commune changes type in more than 30% of bootstrap runs |
| `type_stability` | share of bootstrap runs in which it keeps its type |

Plus:
- `data/processed/typology_profiles.csv`: one row per type, with mean axis scores, number of communes, population, and policy text;
- figures (§9);
- dictionary rows for the new columns (layer `clustering`).

## 4. Method, step by step

```python
def load_axes() -> pd.DataFrame               # axis_A..D indexed by code_commune
def standardise(X) -> np.ndarray              # StandardScaler on the 4 axes
def scan_k(X, ks=range(3, 8)) -> pd.DataFrame # silhouette, Calinski-Harabasz, Ward inertia per k
def fit(X, k, seed=42) -> np.ndarray          # Ward, then K-means started from Ward centroids
def order_types(labels, ivnc) -> np.ndarray   # renumber 1..k by mean IVNC
def bootstrap(X, k, n=500, seed=42)           # ARI distribution, per-commune stability
def describe(types, axes, features) -> pd.DataFrame
def main() -> None
```

### 4.1 Standardise
`sklearn.preprocessing.StandardScaler` on the 4 axis scores, so each axis has the same spread and none dominates the distances.

### 4.2 Choose k (3 to 7)
For each k:
- `AgglomerativeClustering(n_clusters=k, linkage="ward")`;
- record `silhouette_score`, `calinski_harabasz_score` and the Ward merge height (for the elbow).

Plot all three plus the dendrogram (`scipy.cluster.hierarchy.linkage(X, "ward")`). **Pick k for interpretability first** (4–5 expected), then check the scores aren't bad. Write the reason in the notebook.

### 4.3 Final clustering
1. Ward labels for the chosen k → centroids.
2. `KMeans(n_clusters=k, init=centroids, n_init=1, random_state=42)` refines them. Also run `KMeans(n_clusters=k, n_init=50, random_state=42)` and keep the solution with the lower inertia.
3. Renumber types by mean IVNC, so type 1 is always the least vulnerable. This keeps labels stable between runs.

### 4.4 Stability (bootstrap, 500 runs)
For each run:
- resample the 146 communes with replacement;
- refit with the same k;
- predict every commune with the fitted model;
- compute the adjusted Rand index (ARI) against the main labels (match labels with the Hungarian algorithm, `scipy.optimize.linear_sum_assignment`, before counting per-commune agreement).

Then:
- **ARI median > 0.7 = stable typology.** If it's lower, try k − 1.
- `type_stability` = share of runs keeping the commune's type; `transitional = type_stability < 0.7`.

### 4.5 Name the types and attach a policy
Read each type's mean profile (heatmap of mean standardised axes). Start from the expected types in spec §13 and **rename them to fit what the data shows**:

| Expected profile | Label | Policy |
|---|---|---|
| low on all axes | Urbain connecté | Maintain, advanced e-services |
| good A, high B/C | Connecté, faibles compétences | Mediation, training, assisted counters |
| high A | Rural sous-équipé | 4G extension, universal service |
| high D and A | Enclavée de montagne | Mobile units, proximity centres |
| mixed | Périurbain en transition | Anticipate demand |

Two types with the same policy should be merged (spec pitfall).

### 4.6 Optional variant
Add `illiteracy_gender_gap_pts` (standardised) as a fifth input and report whether a "gender gap" type appears. Report it as a variant only.

### 4.7 Spatial variant (bonus, only if time allows)
`spopt.region.Skater` or `spopt.region.MaxPHeuristic` for contiguous inter-commune zones. `spopt` is available in the Docker image (checked), so no install is needed.

## 5. Reuse
- `src/config.py`: `FEATURES_CSV`, `FEATURES_GPKG`, `PROCESSED`. Add `TYPOLOGY_OUT`, `TYPOLOGY_K` (the chosen k, fixed after the scan) and `CLUSTER_SEED = 42`.
- `src/utils.py`: `save_processed(df, "typology")`.
- The shared map helper from [plan_cartography.md](plan_cartography.md) for the type map (categorical palette there).

## 6. Pitfalls
- Clustering on raw indicators instead of the 4 axes gives 40-dimensional noise. Use the axes.
- K-means labels change number between runs: always renumber by mean IVNC.
- Silhouette is often highest at k = 2 or 3. Don't pick it blindly: the jury wants actionable types.
- A type of 2 communes isn't a policy group. Prefer a minimum of about 8 communes per type, or merge.
- The 17 urban communes have no rural-only indicators, so their axis D is built from fewer indicators. Check `n_indicators_D` in the profile table.

## 7. Tests (`tests/test_clustering.py`)
- **Unit:** `order_types` makes type 1 the lowest mean IVNC; on 3 synthetic well-separated blobs, `fit` finds 3 groups with ARI = 1; `bootstrap` with the same seed gives the same result.
- **On the output:**
  - 146 rows, unique codes;
  - `type` in 1..k with 3 ≤ k ≤ 7;
  - every type has a label and a policy in `typology_profiles.csv`;
  - `type_stability` in [0, 1];
  - `transitional == (type_stability < 0.7)`.

## 8. Notebook `notebooks/04_typology_hotspots.ipynb` (first half)
- First line: `%matplotlib inline`.
- Contents: k scan table and plots, dendrogram, profile heatmap, type map, bootstrap ARI histogram, list of transitional communes, one paragraph per type (size, population, provinces, policy).

## 9. Figures
Save in `data/processed/`:
- `fig_typology_k.png`: silhouette, Calinski–Harabasz, elbow;
- `fig_typology_dendrogram.png`;
- `fig_typology_profiles.png`: heatmap of the mean axes per type;
- `fig_typology_map.png`.

For the dashboard "Typologie" page (spec §15, screen 3), the app reads `typology.csv` and `typology_profiles.csv`.

## 10. Definition of done
- [ ] `python -m src.clustering` runs in Docker and writes `typology.csv` and `typology_profiles.csv`
- [ ] ARI median reported, above 0.7 (or the reason why not)
- [ ] `pytest tests` green, dictionary rows added
- [ ] Notebook 04 (typology part) executed with outputs
- [ ] Each type has a name, a policy and a one-line description in the PR

## 11. Start now
Use `temporary_axes()` from `communes_features.csv` today, and write the whole pipeline (scan, fit, bootstrap, figures, tests). When `ivnc_results.csv` is merged, switch the input and re-run. The k choice and type names must be checked again on the real axes.
