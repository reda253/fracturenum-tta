# Plan — `harmonize` + IVNC index (next steps after PR #5 merge)

## Context

Layer 1 status on `main` (updated 2026-11-24):
- Merged: referential + population (M2, PR #2), accessibility (M4, PR #3), census (M1, PR #5), connectivity (M3, PR #4).
- The four layer tables share the same 146 codes and join without conflict. Only `name_fr` and `pop_2024` appear twice; the reference wins.
- `src/harmonize.py`, `src/index.py`, `src/clustering.py`, `src/spatial.py` and `src/optimize.py` are still one-line stubs.

Questions to settle: how the index is built (a "model", or by us), and the detailed plan for `harmonize`.

**Answer to "model or ourselves": we build it ourselves.** The IVNC is a transparent composite indicator following the OECD/JRC Handbook.
- It is deterministic code: orient, transform, normalise, average per axis, then weight the axes. There is no trained model and no LLM.
- No supervised ML. Training a model to predict internet use would make the index circular, since `internet_use_est_pct` is our validation target.
- Statistical tools are used only around the index:
  - PCA, as an alternative weighting for the sensitivity analysis;
  - Monte Carlo, for rank uncertainty;
  - Ward/K-means, for the typology;
  - LISA, for hotspots.
- Jury argument: every point of a commune's score can be traced back to an indicator, a weight and a source.

## Data actually available (checked on main)

The four layer tables first joined to 146 × 113. That figure is out of date: the merged table on `main` is **146 × 127**, and **146 × 150** with the `supplements` layer (PR #8). Don't quote 113 in the report. The dictionary already tags `axis` and `direction`.

| Axis | Tagged | Notes |
|---|---|---|
| A Infrastructure | 6 | Ookla only (OpenCellID dropped: too few cells). mobile dl vs ul ρ=0.77, all other pairs below 0.5. `fixed_dl_mbps_wmed` NaN for 16 communes (no fixed test at all). Mobile speed `low_sample` in 72 of 146 communes, fixed speed in 60 |
| B Compétences | 10 | illiteracy vs illiteracy_f ρ=0.96; primary_or_less vs no_schooling ρ=0.88; primary_or_less vs higher_edu ρ=−0.86 |
| C Socio-éco | 13 (+ `rural_smod_pop_pct` C/D) | unemployment vs unemployment_m ρ=0.99 |
| D Enclavement | 23 | slope vs TRI ρ=1.00; tt_admin vs winter ρ=0.97; tt_health vs tt_city ρ=0.86; 4 rural-only (17 NaN) |

- Skew above 2: `precarious_housing_pct` 5.4, `pop_over_60min_admin_pct` 6.1, `wood_fuel_pct` 3.8, `pop_per_douar_mean` 3.2, `road_density_km_km2` 3.0, `tt_secondary_school` 2.5, `pop_over_30min_any_public_pct` 2.2, `internet_cafe_per_10k` 12.
- Sanity check already holds: ρ(internet_use_est, illiteracy) = −0.74.
- Trap: `utils.check_commune_table` fails on any column with more than 10% NaN. The 17 urban NaN are 11.6%, so `save_processed` would reject the harmonised table unless the structural-missing columns are allowed.

---

## Part 1 — `src/harmonize.py` (output: one table per commune)

**Role:** merge and check only. No normalisation and no winsorising: the table stays in real units for the dashboard, and the index does the transforms.

**Inputs:**
- `communes_ref.gpkg`: master key, name, province, urban/rural, geometry.
- `population_communes.csv`, `census_communes.csv`, `accessibility_communes.csv`, `connectivity_communes.csv` (all required; all four are on `main`).

**Steps:**
1. Load the reference and cast `code_commune` to str.
2. Left-join each layer on `code_commune`. Collision rule:
   - `name_fr`, `pop_2024` and `area_km2` come from the reference. A layer's copy must equal it (population exactly, area within 0.01 km²), then it is dropped;
   - any other duplicate column is an error.
3. Add `is_rural` (bool, `not is_urban`), used by the index for the rural-only normalisation.
4. Missing values: **no imputation in harmonize.** Every NaN stays NaN; the index works on the indicators available (decision 7.3). Today's NaN:
   - structural, rural-only: 6 census columns, NaN exactly for the 17 urban communes;
   - `fixed_dl_mbps_wmed`: 16 communes with no fixed test at all. That is information (likely no fixed broadband), so it must not be filled with a provincial median;
   - `mobile_dl_mbps_wmed`/`ul`/`lat`: 1 commune with no mobile test;
   - `mobile_dl_trend_pct`: 113 NaN (context column, no axis).

   Never 0. A column may exceed 10% NaN only if its NaN are exactly the urban communes (structural), or if it is listed in `ALLOWED_SPARSE` (`fixed_dl_mbps_wmed`, `mobile_dl_trend_pct`) with the reason.
5. Carry all `flag_*` columns through unchanged. Check that every flag value is one of {observed, estimated, low_sample, missing}, or a subtype written `<value>_<detail>` (accessibility uses `estimated_place` and `estimated_cluster`).
6. Checks (as assertions, and repeated in tests):
   - 146 rows, unique codes;
   - Σpop = 4,030,222;
   - provincial population sums match `config.PROVINCE_POP`;
   - every `_pct` value in [0, 100];
   - times and speeds ≥ 0;
   - ρ(internet_use_est, illiteracy) < 0;
   - no raw count columns tagged with an axis;
   - every column has a dictionary row.
7. Fix the trap: add an `allowed_missing` argument to `utils.check_commune_table` / `save_processed`. Harmonize derives the allowed set from the rule in step 4 (it does not import `census`: modules do not call each other).
8. Write `data/processed/communes_features.csv` and `communes_features.gpkg` (with geometry, for the maps and LISA).

**Also:**
- `tests/test_harmonize.py`: unit tests of the merge rules on small frames (collision, population mismatch, flag vocabulary, sparse-column rule), plus the checks above on the built table.
- `notebooks/02_harmonize.ipynb`: correlation matrix per axis, skew, missingness. It feeds the indicator selection below.

---

## Part 2 — `src/index.py` (IVNC 0–100 + 4 axis scores)

### Indicator selection v1 (3–6 per axis, |ρ| < 0.9, determinants only)

The list lives in `config.INDEX_INDICATORS`. The dictionary's `direction` is the single source of truth for orientation.

**A Infrastructure** (Ookla only, OpenCellID dropped in PR #4):
- `mobile_dl_mbps_wmed` (−);
- `mobile_lat_ms_wmed` (+, log1p: skew 3.6);
- `fixed_dl_mbps_wmed` (−; NaN for 16 communes, see below);
- `mobile_tests_per_1000` (−, log1p: skew 3.2). It measures usage as much as infrastructure: test it in the Monte Carlo drop-one variant and say so in the report;
- `internet_cafe_per_10k` (−, log1p: skew 12).

Dropped: `mobile_ul_mbps_wmed` (ρ=0.77 with download, same information). Context only (no axis): `fixed_presence_pop_pct`, `mobile_measured_pop_pct` (where tests exist, not coverage), `mobile_dl_trend_pct`.

`fixed_dl_mbps_wmed` NaN means "no fixed test in the commune". Main run: score it as the worst observed value (no measurable fixed access). Monte Carlo variant: leave it out of the axis mean. `low_sample` speeds (72 mobile, 60 fixed) get half weight, like the douar indicators.

**B Compétences:**
- `illiteracy_10p_f_pct`: the female rate instead of the total (ρ=0.96), which carries the gender angle;
- `primary_or_less_pct`;
- `reads_french_pct` (−);
- `pop_60p_pct`.

Dropped: total/male illiteracy, `no_schooling_pct`, `higher_edu_pct` (redundant).

**C Socio-économique:**
- `unemployment_pct`;
- `activity_f_pct` (−);
- `no_running_water_pct`;
- `wood_fuel_pct` (log1p);
- `establishments_per_1000` (−);
- `rural_smod_pop_pct`, with the C/D ambiguity resolved to C, as in the spec.

**D Enclavement:**
- `tt_admin_min_wmean`, `tt_health_min_wmean`, `pop_over_30min_any_public_pct` (log1p), `slope_wmean_deg`;
- `dist_paved_road_km`* and `dispersed_douar_pop_pct`* (*rural-only).

The winter travel time is used only in the sensitivity analysis.

**Excluded everywhere:**
- all `*_est_pct` estimates (internet, mobile, computer, gender gap): validation and dashboard only;
- counts (`n_douars`);
- context columns.

The selection is confirmed in notebook 02 by Cronbach's α (or the first-PC share) per axis. Drop an indicator if α rises when it is removed.

### Pipeline in `index.py`

1. **Orient:** high = vulnerable. Indicators with `direction == "-"` become `max − x`.
2. **Skew:** log1p if |skew| > 2, then winsorise at P1–P99. Both are done before normalising (spec pitfall).
3. **Normalise min–max to 0–1** (main method). Rural-only indicators are normalised on the 129 rural communes (decision 7.3).
4. **Axis score:**
   - the mean of the indicators available for that commune, with weights renormalised over non-NaN;
   - `low_sample` douar values get half weight in the main run (point 3 of the PR #5 review), and full weight as a Monte Carlo variant.
5. **IVNC:**
   - equal weights of 25% per axis;
   - arithmetic aggregation;
   - × 100;
   - 5 classes by quintile.
6. **Profile (Purdue split):** dominant sub-index → recommended policy.
   - Infrastructure (A) → network investment;
   - Human (B+C) → mediation and training;
   - Enclavement (D) → mobile units or proximity centres.
7. **Monte Carlo** (10,000 draws, `rng = default_rng(42)`), varying:
   - weights ~ Dirichlet(5,5,5,5);
   - normalisation: min–max, z-score or rank;
   - aggregation: arithmetic or geometric;
   - urban rural-only values: NaN or 0 (decision 7.3);
   - `low_sample` weight: 0.5 or 1;
   - drop one indicator at random.

   Outputs: median rank, P5–P95 interval, and `robust_top20` (in the top 20 in more than 80% of draws).
8. **Alternative weights, reported side by side:**
   - PCA: first component per axis, then loadings² as weights;
   - participative: if the mentors' 100-point allocation was collected at today's review, store it in `config`.
9. **Validation:**
   - (a) Spearman IVNC vs `internet_use_est_pct` (expected strongly negative). **Caveat for the report:** that estimate is built from the same education and urban/rural structure as axes B and C, so part of the correlation is mechanical.
   - (b) **Independent check:** population-weighted IVNC per province vs the 8 HCP provincial internet rates (observed, not estimated).
   - (c) Residuals: communes where usage is better or worse than the IVNC predicts, to give the report stories.
   - (d) Face validity: top and bottom 10, reviewed by the team and mentors.

### Outputs
- `data/processed/ivnc_results.csv`:
  - `code_commune`, `ivnc`, `ivnc_class`, `axis_A..D`, `n_indicators_A..D`;
  - `rank`, `rank_median`, `rank_p05`, `rank_p95`, `robust_top20`;
  - `profile`, `ivnc_pca`, `ivnc_participative`.
- `data/processed/ivnc_validation.csv`.
- Dictionary rows for every new column.
- `tests/test_index.py`:
  - 146 rows, `ivnc` in [0, 100], axes in [0, 1];
  - no `_est_` column among the inputs;
  - weights sum to 1;
  - the rural-only normalisation uses n=129;
  - a commune with NaN indicators still gets an axis score;
  - Monte Carlo reproducible with the seed;
  - Spearman < 0.

---

## File contracts (frozen 24 Nov)

Every analysis module reads its input path from `config` and is coded against these columns, so it can start on temporary data and switch to the real file without code changes.

| File | Written by | Key columns | Read by |
|---|---|---|---|
| `communes_features.csv` / `.gpkg` | harmonize | `code_commune` (str), `name_fr`, `province`, `province_code`, `is_urban`, `is_rural`, `pop_2024`, `area_km2`, every layer indicator and `flag_*` (names as in `dictionary.csv`); geometry in the `.gpkg` (EPSG:32630) | index, spatial, app |
| `ivnc_results.csv` | index | `code_commune`, `ivnc` (0–100), `ivnc_class` (1–5), `axis_A`..`axis_D` (0–1), `n_indicators_A`..`D`, `rank`, `rank_median`, `rank_p05`, `rank_p95`, `robust_top20`, `profile` | clustering, spatial, optimize, app |
| `typology.csv` | clustering | `code_commune`, `type`, `type_label`, `transitional`, `type_stability` | app |
| `hotspots.csv` | spatial | `code_commune`, `lisa_class`, `lisa_p`, `lisa_p_fdr`, `gi_z`, `lisa_class_A`..`D` | app |
| `optimization_results.parquet` | optimize | `scenario`, `candidates`, `T`, `weighting`, `N`, `strategy`, `covered_pop`, `covered_vulnerable_pop`, `coverage_pct`, `site_ids` | app (simulator) |
| `centres_selected.csv` | optimize | `site_id`, `code_commune`, `class`, `name`, `x`, `y`, `scenario`, `N`, `covered_pop`, `covered_vulnerable_pop`, `no_regret_share` | app |

Until `ivnc_results.csv` exists, clustering and spatial use temporary axis scores (mean of min–max indicators per axis) and optimize uses population-only demand weights.

**Detailed plan per module** (inputs, method, code skeletons, tests, definition of done):

| Module | Plan | Owner |
|---|---|---|
| `src/index.py` | [plan_index.md](plan_index.md) | Alae |
| `src/clustering.py` | [plan_typology.md](plan_typology.md) | Oubay |
| `src/spatial.py` + `src/maps.py` | [plan_cartography.md](plan_cartography.md) | Oubay |
| `src/optimize.py` | [plan_optimisation.md](plan_optimisation.md) | Omar |

## Sequencing (deadline 4 Dec, revised 24 Nov)

The data layers finished on 24 Nov, about a week later than the original schedule. To recover, the analysis modules run **in parallel** against the contracts above, not one after another.

| Date | Work |
|---|---|
| Mon 24 – Tue 25 | `harmonize.py` + tests (Reda). Index (Alae), typology + LISA (Oubay) and MCLP (Omar) start on temporary data |
| Wed 26 – Thu 27 | Index v1 on `communes_features.csv`; plug `ivnc_results.csv` into typology, LISA and the optimisation |
| Fri 28 – Sat 29 | Monte Carlo, validation, PCA/participative weights; dashboard pages; report data and methods sections |
| Sun 30 – Mon 1 | Results in the report, maps, policy recommendations |
| Tue 2 | Code freeze |
| Wed 3 | Pitch rehearsal, last fixes |
| Thu 4 | Submission |

## Critical files
- New/edit: `src/harmonize.py`, `src/index.py`, `src/config.py` (`FEATURES_CSV`, `FEATURES_GPKG`, `INDEX_INDICATORS`, `INDEX_SEED`, weights), `src/utils.py` (`allowed_missing`), `data/dictionary.csv`, `tests/test_harmonize.py`, `tests/test_index.py`, `notebooks/02_harmonize.ipynb`.
- Reuse: `utils.wmean`/`wmedian`, `utils.check_commune_table`/`save_processed`, `config.PROVINCE_POP` / `POP_TOTAL_TTA`.

## Verification
- `docker compose run --rm pipeline make features`: harmonize passes all checks, both with and without `connectivity_communes.csv`.
- `docker compose run --rm pipeline python -m src.index`, then `pytest tests`: all green.
- Manual checks:
  - Spearman IVNC vs internet estimate < −0.5;
  - the provincial IVNC ranking is the reverse of the HCP internet ranking (Ouezzane and Chefchaouen most vulnerable; Tanger-Assilah and M'diq least);
  - top 10 makes sense (Rif mountain communes such as Talambote and Tamorot are expected high on D).
