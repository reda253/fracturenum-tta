# Layer 1: data collection, cleaning and feature extraction

This is the implementation plan for the 4 team members. It covers getting every source from download to a clean table with one row per commune. Harmonisation, the index, the typology and the optimisation all start from what this layer produces.

**Window:** Thu 19 Nov to Sun 22 Nov 2026. The mid-term review is Mon 23 Nov. All 4 data layers must be finished, tested and on `main` before the review.

| Member | Layer | Module(s) | Sources |
|---|---|---|---|
| **M1** | Census and internet-use estimate | `src/census.py` | HCP indicators xlsx, HCP CEE xlsx, douars xlsx, regional PDF, RGPH Superset API |
| **M2** | Commune reference, population, terrain | `src/referential.py` (new), `src/population.py` | OSM boundaries, WorldPop, Copernicus DEM, GHSL SMOD |
| **M3** | Connectivity | `src/connectivity.py` | Ookla fixed and mobile, OpenCellID |
| **M4** | Roads, services, travel times | `src/accessibility.py` | OSM pbf (roads and points of interest) |

---

## 0. Shared rules (agree on these Thursday morning, about 1 h)

These rules let 4 people build in parallel without breaking each other's work.

### 0.1 Join key and reference table

- Everything is joined on **`code_commune`**, the HCP code stored as a string, never an integer.
- M2 owns the reference table **`data/processed/communes_ref.gpkg`**. It has 146 rows with these columns:
  - `code_commune`, `name_fr`, `name_ar`, `province`, `province_code`, `is_urban`
  - `pop_2024`, `area_km2`, `geometry`
- Every layer's output must contain exactly these 146 codes.
- The 4 Tanger arrondissements are not rows. Tanger counts as one commune.

### 0.2 Shared code

M2 writes the shared code on Thursday. Everyone else imports it instead of copying it.

- **`src/config.py`** holds the constants:
  - folder paths (`RAW`, `INTERIM`, `PROCESSED`, `CROSSWALKS`)
  - `CRS_METRIC = "EPSG:32630"` and `CRS_WGS84 = "EPSG:4326"`
  - `TTA_BBOX` (lon/lat, with a 10 km buffer)
  - `POP_TOTAL_TTA = 4_030_222`
- **`src/utils.py`** holds the shared helpers:
  - `load_communes()` returns the reference GeoDataFrame
  - `wmedian(values, weights)` and `wmean(values, weights)`
  - `check_commune_table(df)` runs the shared checks in 0.4

### 0.3 File and code conventions

| What | Where | Format |
|---|---|---|
| Downloads (not committed) | `data/raw/<source>/` | as downloaded |
| Intermediate files (clipped or cleaned) | `data/interim/<layer>_<name>.parquet` / `.gpkg` / `.tif` | GeoParquet, GPKG, GeoTIFF |
| Layer output | `data/processed/<layer>_communes.csv` | `code_commune` plus feature columns plus `flag_*` columns |
| Data dictionary | `data/dictionary.csv` | `column, layer, description, unit, source, denominator, direction (+ = more vulnerable / − = less), axis` |
| Hand-entered tables | `data/crosswalks/` | CSV |

- **One `main()` per module.** Running `python -m src.<module>` must be idempotent: if a download already exists in `data/raw`, skip it.
- **Downloads.** Each layer module provides its own `download()` function, and `src/collect.py` just calls the 4 of them. This avoids 4 people editing the same file.
- **Units.** Use rates in % (0–100), speeds in Mbit/s, times in minutes, distances in km and altitudes in m. Every value is per inhabitant or a rate, never a raw count. The only exceptions are `pop_2024` and `area_km2`.
- **Missing values.** Never write 0 for "no data": leave it NaN and set the flag. Each flag column `flag_<feature>` takes one of these values:
  - `observed`
  - `estimated`
  - `low_sample`
  - `missing`
- **Git.** Work on one branch per layer (`feat/census`, `feat/referential`, `feat/connectivity`, `feat/accessibility`) and open a small pull request into `main`. Each PR is checked by one other member.

### 0.4 Acceptance checks for every layer

Each check is a test in `tests/test_<layer>.py`:

- The table has 146 rows, `code_commune` is unique, and every code is in `communes_ref`.
- Rates are within [0, 100]. Speeds, times and distances are ≥ 0.
- No column is NaN for more than 10% of communes unless the reason is documented in the dictionary.
- Every new column has a row in `data/dictionary.csv`.
- `make features` runs from a clean clone, after `make data`.

### 0.5 Dependency map

```
M2 communes_ref.gpkg ──► M1, M3, M4         (needed Thu evening)
M2 pop_grid_tta.tif  ──► M3 (pop weights), M4 (trip origins), M1 (checks)   (needed Fri noon)
M1 douars_tta.csv    ──► M2 (douar geolocation), M4 (optimisation demand points)
M4 services_tta.gpkg ──► optimisation (candidate sites)
```

**Rules for waiting on others:**
- Until the final reference table exists, use `data/interim/osm_communes_tta.gpkg`, which is already in the repo.
- Until the calibrated population grid exists, use the raw WorldPop clip.
- Write your code against the **file paths**, so the final file can replace the placeholder without code changes.

---

## M1: Census and internet-use estimate (`src/census.py`)

### Collect

| File | URL | Notes |
|---|---|---|
| HCP indicators, RGPH 2024 | https://www.hcp.ma/file/242671/ | sheets `Population` (191 columns) and `Ménages` (38 columns) |
| CEE 2023/24 | https://www.hcp.ma/file/242672/ | economic establishments per commune |
| Douars, TTA | https://www.hcp.ma/region-tanger/attachment/2814273/ | about 3,020 rows, Arabic headers |
| Regional note, TTA | https://m.hcp.ma/file/244113 | PDF, pages 23–25 and 49–50 |
| RGPH platform | `https://resultats2024.rgphapps.ma/api/v1/chart/{id}/data/` | open to guests: distance to the nearest paved road |

**Also on Thursday:** send the email to `forumdata@hcp.ma` asking for commune-level internet use and household equipment data. If they reply, that data replaces the estimate.

### Clean

1. **Headers.**
   - The `Population` sheet has a 3-row header: row 0 is the sex block, row 1 the indicator group, row 2 the sub-category. Forward-fill rows 0 and 1, then build snake_case column names.
   - The column blocks repeat 3 times (Ensemble, Masculin, Féminin). Use row 0 to tell which block is which.
2. **Keep only the region's communes.**
   - Keep TTA codes, which start with `1`, at commune level: names start with "Commune de" or "Municipalité".
   - Drop the region, prefecture and province rows, and the 4 Tanger arrondissements. Exactly 146 rows must remain.
3. **Names.**
   - Strip the "Commune de / d'" prefixes.
   - Some names end with a `*`. Find the footnote that explains it, store it in a boolean column, then remove the `*` from the name.
   - Add `is_urban`: municipality = 1, rural commune = 0.
4. **Types.** Convert all values to float. Values shown as "-" or blank become NaN.
5. **Denominators.** Write down the denominator of each % column in the dictionary. For example, illiteracy is out of the population aged 10+, and education level is out of the population of the reference age (check which age in the sheet's notes).
6. **Totals check.**
   - The 146 communes must sum to 4,030,222. Note whether that is the *légale* or the *municipale* population.
   - Each province's sum must match the HCP provincial totals.
7. **Douars.** Translate the Arabic headers. Keep these columns: douar code, commune code, type (grouped or scattered), households, population, the 3 broad age groups. Write `data/interim/douars_tta.csv`.
8. **Superset distance-to-road chart.** Download it, convert it to a table and join it on the commune code. Check that the codes match.

### Features (`data/processed/census_communes.csv`)

| Column | Calculation | Axis | Direction |
|---|---|---|---|
| `pop_2024`, `households_2024`, `hh_size` | direct | context | — |
| `pop_growth_2014_24_pct` | needs RGPH 2014, optional | context | — |
| `illiteracy_10p_pct` | Ensemble block | B Skills | + |
| `illiteracy_10p_f_pct`, `illiteracy_10p_m_pct` | Féminin and Masculin blocks | B | + |
| `illiteracy_gender_gap_pts` | female minus male | B / gender | + |
| `no_schooling_pct` | "Aucun niveau d'études" | B | + |
| `primary_or_less_pct` | aucun + préscolaire + primaire | B | + |
| `higher_edu_pct` | "Supérieur" | B | − |
| `reads_french_pct` | (100 − illiteracy) × % of literate people who read French / 100, i.e. % of the 10+ population | B (e-government services use French) | − |
| `pop_60p_pct` | sum of the 60–64 to 75+ age bands | B | + |
| `pop_15_29_pct` | sum of the 15–19 to 25–29 age bands | context (target group of the centres) | — |
| `schooling_6_11_pct` | direct | B | − |
| `unemployment_pct`, `unemployment_f_pct` | direct | C Socio-economic | + |
| `activity_f_pct` | female activity rate | C | − |
| `family_aid_pct` | "Aide familial" share of employed people (proxy for informal work) | C | + |
| `disability_pct` | direct | C | + |
| `no_electricity_pct` | 100 − Électricité | C | + |
| `no_running_water_pct` | 100 − Eau courante | C | + |
| `no_public_sewer_pct` | 100 − Réseau public | C | + |
| `rural_housing_pct` | "Logement rural" | C | + |
| `precarious_housing_pct` | "Maison sommaire / Bidonville" | C | + |
| `wood_fuel_pct` | "Bois énergie" (proxy for poverty) | C | + |
| `establishments_per_1000` | CEE count / pop × 1,000 | C | − |
| `dist_paved_road_km` | Superset API | D Isolation | + |
| `n_douars`, `pop_per_douar_mean` | douars file | D | — / − |
| `dispersed_douar_pop_pct` | population of scattered douars / commune population | D | + |

**Not available per commune:** youth unemployment, household ICT equipment. Note both in the dictionary.

### Internet-use estimate (`internet_use_est_pct`)

This estimate is a **validation target**: it is **not an input of the index**.

1. **Enter the PDF tables by hand** into `data/crosswalks/hcp_internet_rates.csv`, with columns `dimension, category, scope, rate_pct`:
   - region by urban/rural × sex, by age group and by education level (pages 49–50);
   - the 8 provincial rates (pages 23–25);
   - mobile phone and computer ownership, using the same layout where the PDF has it.

   A second member re-checks every value against the PDF.
2. **One prediction per dimension** for each commune c and dimension k (age, education, urban/rural × sex):
   `p_k(c) = Σ share_c(category) × regional rate(category)`.
3. **Combine them on the logit scale:**
   `logit p̂(c) = logit p_reg + w · Σ_k [logit p_k(c) − logit p_reg]`.
   Fit the single parameter `w` so that the population-weighted provincial averages best match the 8 observed provincial rates. With w = 1 the dimensions are treated as independent, which counts the overlap between age and education twice.
4. **Calibrate:** within each province, add one logit offset so the weighted mean equals the HCP provincial rate exactly.
5. **Estimate the error** with leave-one-province-out, and report the mean absolute error in percentage points.
6. **Output columns:**
   - `internet_use_est_pct`
   - `internet_use_f_est_pct` and `internet_use_m_est_pct` (the sex effect is taken from the urban/rural × sex table)
   - `internet_gender_gap_est_pts`
   - `flag_internet_use = "estimated"`

> ⚠️ **Circular validation.** The estimate is built from age and education, which are also axis-B inputs. If the index is checked against it at commune level, the correlation is partly guaranteed by construction. The only independent check is at province level (8 observed points), or against real commune data if HCP sends it. Say this explicitly in the report.

**M1 done when:** `census_communes.csv` passes the checks, the internet-estimate notebook shows the provincial validation, and `douars_tta.csv` is delivered to M2.

---

## M2: Commune reference, population grid, terrain (`src/referential.py`, `src/population.py`)

### Collect

| Source | URL / method |
|---|---|
| OSM boundaries | already extracted: `data/interim/osm_communes_tta.gpkg` (146 polygons, from the Geofabrik pbf, `admin_level=8`) |
| WorldPop R2025A, 2024, 100 m constrained | `https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2024/MAR/v1/100m/constrained/mar_pop_2024_CN_100m_R2025A_v1.tif` |
| Copernicus DEM GLO-30 | `https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N35_00_W006_00_DEM/...`: tiles N34–N35 × W004–W007 (about 8 tiles) |
| GHSL GHS-SMOD | `https://human-settlement.emergency.copernicus.eu/download.php` (degree of urbanisation grid) |

### Clean: reference table (Thursday, blocks everyone)

1. **Name matching.**
   - Normalise both name lists the same way: remove accents, lower-case, and remove "commune", "de", "el" and "al" (the `norm()` function in the dossier).
   - Match with rapidfuzz **within each province only**.
   - Expected result: 140 of 146 matched automatically, with a score of 85 or more.
2. **The 6 manual matches** go in `data/crosswalks/osm_hcp_communes.csv` with columns `osm_name, hcp_code, hcp_name, score, method`. They are Sebt Azzinate, Ain Lahsan, Souk L'qolla, Sahel, Rissana Chamalia and Rissana Janoubia. Confirm each one by looking at it on a map.
3. **Geometry.**
   - Run `make_valid`, then reproject to EPSG:32630.
   - Check that the total area is about 16,157 km² and that overlaps are below 0.1%.
   - Check that every commune falls inside its province.
4. **Write `communes_ref.gpkg`.** Add `pop_2024` from M1's file, or read the xlsx directly if M1 isn't ready yet. Add `area_km2`.

### Clean: population grid (Friday noon, blocks M3 and M4)

1. **Clip** WorldPop to `TTA_BBOX`.
   - Keep the raster in its native CRS (EPSG:4326). Reproject the vector layers to match the raster, not the other way round: resampling a count raster changes its total.
2. **Calibrate to the census.** Run zonal sums by commune, compute `factor = pop_2024 / grid_sum` for each commune, rasterise the factors and multiply the grid by them. This gives `data/interim/pop_grid_tta.tif`.
3. **Check:**
   - The grid's total equals 4,030,222, up to rounding.
   - Flag communes whose factor is outside [0.5, 2].
   - Optional: spot-check 2–3 scattered-settlement communes against Meta HRSL.

### Clean: terrain

1. Merge the DEM tiles, clip them, and reproject to EPSG:32630 at 30 m.
2. Compute slope (degrees) and TRI (terrain ruggedness index) with numpy or rasterio.
3. Compute mean altitude and mean slope for each 100 m population cell, then weight by population for each commune.

### Settlement dispersion

1. **Main method:** group the populated cells of the calibrated grid into connected settlement clusters.
2. **Optional:** geolocate the douars by matching M1's douar names to OSM `place=village|hamlet|locality` nodes (`name:ar` and `name:fr`) within the same commune polygon. Report the match rate. Douars that don't match fall back to the cluster centroids.

### Features (`data/processed/population_communes.csv`)

| Column | Calculation | Axis | Direction |
|---|---|---|---|
| `area_km2`, `density_hab_km2` | geometry, pop / area | context | — |
| `density_inhabited` | pop / km² of populated cells | context | — |
| `elev_wmean_m` | altitude weighted by population | D | + |
| `slope_wmean_deg` | slope weighted by population | D | + |
| `tri_wmean` | TRI weighted by population | D | + |
| `pop_above_800m_pct`, `pop_above_1200m_pct` | share of population above each altitude | D | + |
| `rural_smod_pop_pct` | % of population in GHS-SMOD rural classes (codes ≤ 13) | C / D | + |
| `settlements_per_1000` | number of clusters / pop × 1,000 | D | + |
| `settlement_nn_km_mean` | mean nearest-neighbour distance between settlement clusters | D | + |
| `douar_match_rate_pct` | quality column, not a feature | — | — |

**Also delivered to other members:**
- `communes_ref.gpkg`
- `pop_grid_tta.tif`
- `settlements_tta.gpkg`: points with population, used as trip origins by M4 and demand points by the optimisation

---

## M3: Connectivity (`src/connectivity.py`)

### Collect

- **Ookla Open Data.** Each file covers the whole world in Parquet, about 380 MB per quarter.
  - Path: `https://ookla-open-data.s3.amazonaws.com/parquet/performance/type={mobile|fixed}/year=YYYY/quarter=Q/...`
  - Download 2025 Q1 to 2026 Q3, for both mobile and fixed: 7 quarters × 2 types.
  - **Clip right after download** and delete the global file, or keep it outside the repo. To clip, read only the `quadkey` column, keep the quadkeys whose prefix falls in the TTA bounding box (convert the bbox to zoom-level-8 quadkey prefixes), then read the full rows for those tiles.
- **OpenCellID.** Create the free token on Thursday and put it in `.env` as `OPENCELLID_TOKEN`.
  - Download the Morocco file (MCC 604): `https://opencellid.org/ocid/downloads?token=...&type=mcc&file=604.csv.gz`.
  - Downloads per day are limited, so download once and keep the file in `data/raw/opencellid/`.

### Clean

1. **Ookla.**
   - Keep these columns: `quadkey, avg_d_kbps, avg_u_kbps, avg_lat_ms, tests, devices, tile`. Turn `tile` (WKT) into a geometry and add `year`, `quarter` and `type`.
   - **Pool the quarters** to fill in rural tiles. For each tile, average the last 4 quarters (2025 Q4 to 2026 Q3), weighting by number of tests: this is the "current" value. For the trend, compare 2025 Q1–Q2 with 2026 Q2–Q3.
   - **Assign tiles to communes** by tile centroid. Get the population of each tile by zonal sum on `pop_grid_tta.tif`.
   - **Minimum sample:** a commune needs at least 30 tests **and** at least 10 devices. Below that, set `flag = low_sample` and keep the value. A missing tile means *no measurement*, not *no coverage*: never set it to zero.
      - Pool the available recent quarters before applying the commune-level thresholds.
   - `observed`: at least 30 tests and 10 devices.
   - `low_sample`: below either threshold; retain the calculated value but flag its reliability.
   - `missing`: no measurement; keep the value as NaN.
   - Calculate the trend only when both comparison periods satisfy the minimum sample thresholds.
2. **OpenCellID.**
   - Conserver le téléchargement du fichier Maroc (MCC 604) et les fonctions de préparation pour une réutilisation future.
   - Les données actuellement disponibles sont trop peu nombreuses dans la zone TTA pour produire des indicateurs communaux fiables.
   - Ne pas intégrer les indicateurs OpenCellID dans `connectivity_communes.csv` ni dans le calcul actuel des indicateurs de connectivité.
   - Les résultats OpenCellID ne doivent donc pas être interprétés comme une mesure de couverture mobile.

### Features (`data/processed/connectivity_communes.csv`)

Les indicateurs Ookla sont agrégés à l'échelle communale. Les vitesses sont calculées par médiane pondérée par la population.

| Column | Calculation | Axis | Direction |
|---|---|---|---|
| `mobile_dl_mbps_wmed` | Médiane pondérée du débit descendant mobile | A Infrastructure | − |
| `mobile_ul_mbps_wmed` | Médiane pondérée du débit montant mobile | A | − |
| `mobile_lat_ms_wmed` | Médiane pondérée de la latence mobile | A | + |
| `fixed_dl_mbps_wmed` | Médiane pondérée du débit descendant fixe | A | − |
| `fixed_presence_pop_pct` | Part de la population située dans les tuiles avec au moins un test fixe | Contexte / qualité des mesures | — |
| `mobile_measured_pop_pct` | Part de la population située dans les tuiles avec au moins un test mobile | Contexte / qualité des mesures | — |
| `mobile_tests_per_1000` | Nombre de tests mobiles pour 1 000 habitants | A | − |
| `mobile_dl_trend_pct` | Évolution du débit descendant mobile entre les périodes de comparaison | Contexte / dashboard | − |
| `flag_mobile_speed` | Qualité de l'échantillon mobile : `observed`, `low_sample` ou `missing` | — | — |
| `flag_fixed_speed` | Qualité de l'échantillon fixe : `observed`, `low_sample` ou `missing` | — | — |

**Note méthodologique :** les indicateurs `fixed_presence_pop_pct` et `mobile_measured_pop_pct` décrivent l'empreinte géographique des mesures Ookla disponibles. La présence de tests ne constitue pas une preuve de couverture réseau, et l'absence de tests ne signifie pas nécessairement une absence de service. Ils doivent donc être interprétés comme des indicateurs de disponibilité des mesures, et non comme des mesures directes de couverture.

**Validation :** comparer au niveau provincial `mobile_dl_mbps_wmean` et `fixed_presence_pop_pct` avec le taux d'utilisation d'Internet du HCP. Cette comparaison porte sur 8 provinces et constitue un contrôle exploratoire de cohérence.

## M4: Roads, services, travel times (`src/accessibility.py`)

### Collect

- Use the local file `data/raw/osm/morocco-latest.osm.pbf`, already downloaded.
- **Do not use the Overpass API:** it was unavailable when we tested it, and `osmnx.graph_from_polygon` relies on it.
- Read with `pyrosm.OSM(pbf, bounding_box=TTA_BBOX)`. The bounding box keeps memory use reasonable.

### Clean

1. **Points of interest.** Classify each one by tags **and** by name (French and Arabic regular expressions):

| Class | OSM tags | Name patterns |
|---|---|---|
| `admin` | `amenity=townhall`, `office=government` | commune, جماعة, caïdat, قيادة |
| `post` | `amenity=post_office` | Barid, بريد |
| `health` | `amenity=hospital,clinic,doctors`, `healthcare=*` | centre de santé, dispensaire, مستوصف |
| `school_secondary` | `amenity=school` + name, `college` | lycée, ثانوية, collège, إعدادية |
| `school_any` | `amenity=school,college,university` | — |
| `youth_community` | `amenity=community_centre` | Dar Chabab, دار الشباب, foyer féminin |
| `library` | `amenity=library` | — |
| `internet_cafe` | `amenity=internet_cafe` | cyber |
| `bank_atm` | `amenity=bank,atm` | — |

2. **Polygons and duplicates.** Replace each polygon by a point inside it. Merge points of the same class that are within 50 m of each other.
3. **Completeness of OSM in the rural Rif.** For each province, count how many communes have at least one `admin` point. Where the commune's administration is missing, use the main settlement's centroid (from M2) and flag it as `estimated`.
4. **Road graph.** Build it from the pbf with `osm.get_network(network_type="driving", nodes=True)`, then `osm.to_graph(..., graph_type="networkx")`. Keep the largest strongly connected component.
5. **Speeds** in km/h, stored in `src/config.py`:

| Road type | Speed |
|---|---|
| motorway / trunk | 100 / 80 |
| primary / secondary | 60 / 50 |
| tertiary / unclassified / residential | 40 / 30 / 30 |
| track | 15 |
| **Winter scenario** | tracks at 5, and unclassified roads in the mountains at 20 |

6. **Origins.** Use the settlement clusters from M2.
   - Snap each one to the nearest node.
   - Add walking time for the snap distance at 4 km/h, slowed down on steep slopes (Tobler's hiking function, using the slope from M2).
7. **Travel times.** Run a multi-source Dijkstra for each service class. Each run gives the time from every origin to the nearest service of that class.
8. **Test on one province first** (M'diq-Fnideq is small), then run the whole region.

### Features (`data/processed/accessibility_communes.csv`)

| Column | Calculation | Axis | Direction |
|---|---|---|---|
| `tt_admin_min_wmean` | time to the nearest `admin`, weighted by population | D | + |
| `tt_post_min_wmean` | time to the nearest `post` | D | + |
| `tt_health_min_wmean` | time to the nearest `health` | D | + |
| `tt_secondary_school_min_wmean` | time to the nearest `school_secondary` | D | + |
| `tt_city_min_wmean` | time to the nearest city of 50,000+ inhabitants (municipality centroids) | D | + |
| `pop_over_30min_any_public_pct` | % of population more than 30 min from **every** public service (the dossier's main isolation measure) | D | + |
| `pop_over_60min_admin_pct` | % of population more than 60 min from the administration | D | + |
| `services_per_10k` | public points of interest / pop × 10,000 | D | − |
| `internet_cafe_per_10k` | internet cafés / pop × 10,000 | A | − |
| `road_density_km_km2` | km of road / area | D | − |
| `track_share_pct` | km of `track` / total km | D | + |
| `tt_admin_min_wmean_winter` | winter scenario, used for the sensitivity analysis | D | + |

### Prepared for the optimisation

| File | Contents |
|---|---|
| `data/processed/candidate_sites.gpkg` | `site_id, class, code_commune, geometry` for every existing public building: admin, post, youth_community, library, school_any |
| `data/processed/demand_points.gpkg` | M2's settlement clusters, with population and `code_commune` |
| `data/processed/travel_matrix.parquet` | `demand_id, site_id, minutes`, keeping only pairs within 90 min so the table stays small |

**Validation:** check that `tt_admin_min_wmean` and `dist_paved_road_km` (from M1) are positively correlated across the communes.

---

## Schedule

| Day | M1 | M2 | M3 | M4 |
|---|---|---|---|---|
| **Thu 19** | Kickoff (shared rules). Email HCP. Read the HCP xlsx into a clean 146-row table | Kickoff. `config.py` + `utils.py`. **`communes_ref.gpkg` v1 by evening** (6 manual matches done) | Kickoff. OpenCellID token. Download and clip Ookla | Kickoff. Read the pbf with pyrosm. Points of interest classified and deduplicated |
| **Fri 20** | Census features + dictionary. Enter the PDF tables (M3 double-checks them) | **`pop_grid_tta.tif` calibrated by noon.** DEM, slope, TRI | | **Fri 20** | Pool the Ookla quarters, assign tiles to communes, apply sample thresholds and verify the OpenCellID download for future reuse (no OpenCellID features in the current output) | Road graph + speeds, tested on M'diq-Fnideq |
| **Sat 21** | Internet estimate + provincial validation. Douars → M2. Superset API | Terrain features, settlement clusters, douar matching (optional) | Connectivity features + flags + provincial validation | Dijkstra for the whole region, accessibility features, winter scenario |
| **Sun 22** | Tests, PR merged. Help with QA | Tests, PR merged. **Start harmonisation** (`src/harmonize.py`) | Tests, PR merged. One QA map per feature for the review | Optimisation files (candidate sites, demand points, travel matrix). Tests, PR merged |
| **Mon 23** | **Mid-term review:** "From 6 sources to 1 table", with maps, coverage figures and check results | | | |

## Risks and fallbacks

| Risk | Fallback |
|---|---|
| The population grid is late, which blocks M3 and M4 | Use the raw WorldPop clip, then rerun when the calibrated grid lands. Only the file path changes |
| Ookla files too big for a laptop | Read the `quadkey` column alone first, then only the matching rows. Clip each quarter and delete it before downloading the next |
| OpenCellID token or download limit | Download once and share the file between members (the licence allows it). Without it, axis A relies on Ookla alone |
| Douar names don't match OSM | Use settlement clusters from the population grid (that is the main method anyway) |
| OSM is missing administrations or post offices in rural areas | Use the commune's main settlement as its administrative centre, with a flag. Report completeness for each province |
| HCP doesn't answer about internet data | Use the small-area estimate and state the circular-validation caveat |
| pyrosm runs out of memory on the whole country | Use the bounding box option. If it still fails, convert to GPKG first with `ogr2ogr -spat` (GDAL is in the image) |

## What the index owner receives on Sunday

- About 60 candidate features across 4 layers, each with a direction and an axis in `data/dictionary.csv`.
- Selection happens later, in harmonisation and the index:
  - 3–6 indicators per axis;
  - when two indicators correlate with |r| > 0.9, one of them is removed.
- The internet estimates (`internet_use_*`) are kept apart, for validation only.
