# Plan — IVNC index (`src/index.py`)

**Owner:** Alae · **Due:** 29 Nov (v1 on 27 Nov) · **Method reference:** spec §12, OECD/JRC *Handbook on Constructing Composite Indicators*
**Shared rules:** [plan_layer2_harmonize_index.md](plan_layer2_harmonize_index.md) (file contracts, schedule)

## 1. Goal

Build the **IVNC** (Indice de Vulnérabilité Numérique Communale): one score from 0 to 100 per commune (100 = most vulnerable), plus 4 axis scores (0–1), a median rank with a 90% interval, and a policy profile. We build it ourselves with transparent, deterministic code. There is no trained model, because internet use is our *validation* target, and training on it would make the index circular.

## 2. Inputs

| File | What you use |
|---|---|
| `data/processed/communes_features.csv` (from `config.FEATURES_CSV`) | 146 rows: `code_commune`, `province`, `is_rural`, `pop_2024`, the indicators listed in §4, their `flag_*` columns, and `internet_use_est_pct` (validation only) |
| `data/dictionary.csv` (`config.DICTIONARY`) | `direction` (`+` = higher is more vulnerable, `-` = higher is better) and `axis` of each column |
| `data/crosswalks/hcp_internet_rates.csv` | rows with `dimension == "province"`: the 8 observed HCP provincial internet-use rates, for the independent validation |

Open `notebooks/02_harmonize.ipynb` first: it shows the table, missing values, flags and the per-axis correlation matrices.

## 3. Outputs (file contract, do not rename columns)

`data/processed/ivnc_results.csv`, one row per commune:

| Column | Meaning |
|---|---|
| `code_commune` | text key |
| `ivnc` | 0–100, main run |
| `ivnc_class` | 1–5 (quintiles, 5 = most vulnerable) |
| `axis_A`, `axis_B`, `axis_C`, `axis_D` | 0–1 axis scores (1 = most vulnerable) |
| `n_indicators_A` … `n_indicators_D` | number of indicators actually available for that commune |
| `rank` | rank in the main run (1 = most vulnerable) |
| `rank_median`, `rank_p05`, `rank_p95` | Monte Carlo median rank and 90% interval |
| `robust_top20` | True if in the top 20 in more than 80% of draws |
| `profile` | `infrastructure`, `human` or `enclavement` (dominant sub-index) |
| `ivnc_pca`, `ivnc_participative` | same index with PCA weights and participative weights (NaN if not collected) |

Also:
- `data/processed/ivnc_validation.csv`: the 8 provinces, with population-weighted IVNC, the HCP rate and Spearman ρ.
- Dictionary rows for every new column (layer `index`, empty `axis`).

## 4. Indicator selection (v1)

Put this in `src/config.py` as `INDEX_INDICATORS`, the single list the code reads. Direction comes from the dictionary; the transform is set here.

| Axis | Indicator | Dir. | Transform | Note |
|---|---|---|---|---|
| A | `mobile_dl_mbps_wmed` | − | — | 72 communes `low_sample`, 1 NaN |
| A | `mobile_lat_ms_wmed` | + | log1p | skew 3.6 |
| A | `fixed_dl_mbps_wmed` | − | — | 16 NaN = no fixed test (see §5.4) |
| A | `mobile_tests_per_1000` | − | log1p | usage proxy, check it in the drop-one variant |
| A | `internet_cafe_per_10k` | − | log1p | skew 12, mostly 0 |
| B | `illiteracy_10p_f_pct` | + | — | female rate (ρ = 0.96 with total), keeps the gender angle |
| B | `primary_or_less_pct` | + | — | |
| B | `reads_french_pct` | − | — | |
| B | `pop_60p_pct` | + | — | |
| C | `unemployment_pct` | + | — | |
| C | `activity_f_pct` | − | — | |
| C | `no_running_water_pct` | + | — | |
| C | `wood_fuel_pct` | + | log1p | skew 3.8 |
| C | `establishments_per_1000` | − | — | |
| C | `rural_smod_pop_pct` | + | — | dictionary says `C/D`: we put it in C |
| D | `tt_admin_min_wmean` | + | — | |
| D | `tt_health_min_wmean` | + | — | |
| D | `pop_over_30min_any_public_pct` | + | log1p | skew 2.2 |
| D | `slope_wmean_deg` | + | — | ρ = 1.00 with TRI, so TRI is dropped |
| D | `dist_paved_road_km` | + | — | **rural-only**: NaN for the 17 urban communes |
| D | `dispersed_douar_pop_pct` | + | — | **rural-only**; 20 communes `low_sample` |

**Never** used as inputs:
- any `*_est_pct` / `*_est_pts` column (internet, mobile, computer, gender gap): validation and dashboard only;
- counts (`n_douars`, `n_settlements`);
- the context columns `fixed_presence_pop_pct`, `mobile_measured_pop_pct`, `mobile_dl_trend_pct`, `mobile_ul_mbps_wmed`;
- the poverty columns from `supplements` (`mpi_2024`, `poverty_*`, `comm_deprived_*`): `comm_deprived_2024_pct` is the only *observed* commune-level ICT measure, so it is a second validation target (§5.9); MPI overlaps axis C.

**Candidates for axis D** (layer `supplements`, HCP douar distances, rural-only like `dist_paved_road_km`): `dist_health_km`, `dist_college_km`, `dist_lycee_km`, `dist_primary_school_km`, `dist_drivable_road_km`. The XY check on the 149 douars of Tanger-Assilah (`xy_validation_summary.csv`) shows that OSM misses many rural health centres and primary schools: OSM puts the nearest health facility 13.8 km away (median) vs 5.9 km for HCP, Spearman ≈ 0. Collège and lycée distances agree (ρ 0.88 and 0.73). Consider replacing `tt_health_min_wmean` with `dist_health_km` for the rural communes, or adding it to the axis, and test both in notebook 03.

Confirm the list in notebook 03 with Cronbach's α per axis (or the first-PC share). Drop an indicator if α goes *up* without it, and write the decision in the notebook.

## 5. Method, step by step

Write one function per step in `src/index.py`. Each takes and returns a DataFrame indexed by `code_commune`.

```python
def load() -> tuple[pd.DataFrame, pd.DataFrame]          # features, dictionary
def orient(df, spec) -> pd.DataFrame                      # higher = more vulnerable
def transform(df, spec) -> pd.DataFrame                   # log1p where asked, then winsorise P1-P99
def normalise(df, spec, rural, method="minmax")           # 0-1; rural-only columns on the 129 rural
def indicator_weights(features, spec) -> pd.DataFrame     # 1.0, or 0.5 when the flag is low_sample
def axis_scores(norm, weights, spec) -> pd.DataFrame      # axis_A..D + n_indicators_A..D
def aggregate(axes, w=(0.25,)*4, how="arithmetic")        # ivnc 0-100
def classes(ivnc) -> pd.Series                            # quintiles 1-5
def profile(axes) -> pd.Series                            # infrastructure / human / enclavement
def monte_carlo(features, spec, n=10_000, seed=42)        # rank_median, rank_p05, rank_p95, robust_top20
def pca_weights(axes) -> np.ndarray
def validate(results, features, rates) -> pd.DataFrame
def main() -> None
```

### 5.1 Orient
For `direction == "-"`: `x' = max(x) − x`, so every indicator reads "higher = more vulnerable". Orient *before* normalising, so the min–max bounds stay meaningful.

### 5.2 Transform (before normalising; spec pitfall)
1. `log1p` on the columns marked log1p.
2. Winsorise at P1–P99, computed on the communes that have a value (for rural-only columns: the 129 rural communes).

### 5.3 Normalise
- Main run: min–max to 0–1.
- Rural-only columns (`dist_paved_road_km`, `dispersed_douar_pop_pct`): min and max over the **129 rural communes only**; urban communes stay NaN (team decision 7.3, never 0).
- Monte Carlo variants: z-score (then rescaled to 0–1 with min–max) and percentile rank.

### 5.4 Missing values and flags
- **Axis score = weighted mean of the indicators the commune has**, with weights renormalised over the non-NaN ones. Store `n_indicators_X`, so the dashboard can show how many indicators were used.
- `low_sample` values (flags `flag_mobile_speed`, `flag_fixed_speed`, `flag_dispersed_douar_pop_pct`) get **weight 0.5** in the main run; Monte Carlo varies it between 0.5 and 1.
- `fixed_dl_mbps_wmed` NaN (16 communes) means **"no fixed test at all"**, which is informative, not random. Main run: give these communes the worst normalised value (1.0). Monte Carlo variant: leave the indicator out of their axis mean.
- The single commune with no mobile test: its mobile indicators are NaN, so it uses the mean of the others.

### 5.5 Aggregate
- Main run: equal weights of 25% per axis, arithmetic mean, × 100.
- Sensitivity: geometric mean (partial compensation): `exp(Σ w_k · log(axis_k + 1e-6))`.
- `ivnc_class`: quintiles of `ivnc` (`pd.qcut(ivnc, 5, labels=[1, 2, 3, 4, 5])`).

### 5.6 Profile → policy (Purdue split)
- Sub-indices: Infrastructure = `axis_A`; Human = mean(`axis_B`, `axis_C`); Enclavement = `axis_D`.
- `profile` is the largest one. Policies:
  - infrastructure → network investment (universal service, operators);
  - human → digital mediation and training;
  - enclavement → mobile units or proximity centres.

### 5.7 Monte Carlo (10,000 draws, `rng = np.random.default_rng(42)`)
Each draw randomly picks:

| Source of uncertainty | Values |
|---|---|
| axis weights | `rng.dirichlet([5, 5, 5, 5])` |
| normalisation | min–max, z-score, rank |
| aggregation | arithmetic, geometric |
| urban value of rural-only indicators | NaN (main) or 0 (best value) |
| `low_sample` weight | 0.5 or 1 |
| drop one indicator | none, or one at random (tests `mobile_tests_per_1000` and the others) |
| `fixed_dl` NaN | worst value, or left out |

Outputs:
- rank per draw: `(-score).argsort().argsort() + 1`;
- `rank_median`, `rank_p05`, `rank_p95`;
- `robust_top20` = share of draws in the top 20 > 0.8.

Precompute the transformed matrix once per normalisation method, so 10,000 draws take seconds, not minutes.

### 5.8 Alternative weights
- **PCA:** PCA on the 4 standardised axis scores; weights = squared loadings of PC1, normalised to sum to 1. Report them next to 25/25/25/25.
- **Participative:** if the mentors' 100-point allocation was collected, put it in `config.PARTICIPATIVE_WEIGHTS`; otherwise `ivnc_participative` stays NaN and the report says so.

### 5.9 Validation
1. **Commune level:** Spearman of `ivnc` against `internet_use_est_pct` (expected strongly negative, below −0.5). **Caveat for the report:** that estimate is built from the same age, education and urban/rural structure as axes B and C, so part of this correlation is mechanical.
2. **Independent:** population-weighted IVNC per province against the 8 *observed* HCP rates. Expected ranking: Ouezzane and Chefchaouen most vulnerable; Tanger-Assilah and M'diq-Fnideq least.
3. **Residuals:** the 10 communes where usage is much better or worse than the IVNC predicts become stories for the report.
4. **Face validity:** top 10 and bottom 10, reviewed by the team. Rif mountain communes (Talambote, Tamorot, Bni Smih) are expected high on D.
5. **Commune level against observed HCP data** (`src/validate_ivnc.py`, run after `index`). Spearman of `ivnc` on the 146 communes against the HCP poverty base sent by the organizers, with a 95% bootstrap interval:

   | Target | ρ (all) | 95% CI | Rural (129) | Independent of the IVNC inputs? |
   |---|---|---|---|---|
   | `comm_deprived_2024_pct` | **+0.37** | [0.21 ; 0.52] | +0.17 | **yes** |
   | `poverty_2024_pct` | +0.81 | [0.73 ; 0.87] | +0.73 | no: the MPI shares schooling, water and housing with axes B and C |
   | `mpi_2024` | +0.81 | [0.73 ; 0.87] | +0.73 | no |
   | `internet_use_est_pct` | −0.70 | [−0.78 ; −0.58] | −0.57 | no: same structure as axes B and C |

   **How to say it in the report:**
   - The IVNC goes the expected way against every HCP measure.
   - It agrees strongly with multidimensional poverty, but part of that is built in, so the figure must be presented as consistency, not proof.
   - The only fully independent measure, communication deprivation, gives a moderate agreement (ρ = 0.37), weak among rural communes (0.17).
   - **Why it is only moderate:** that indicator is almost saturated (median 2.6% deprived: nearly every household owns a phone or a TV). By IVNC quintile its median rises from 1.8% to 3.5% up to the 4th quintile, then falls to 2.7% in the most vulnerable one. It measures owning basic equipment; the IVNC measures infrastructure, skills and isolation. It cannot separate the most vulnerable communes, and that is itself an argument for a multi-axis index rather than one equipment indicator.

## 6. Reuse
- `src/utils.py`: `wmean` (provincial means), `save_processed(df, "ivnc_results")` (runs the shared checks).
- `src/config.py`: `FEATURES_CSV`, `DICTIONARY`, `PROVINCE_POP`, `N_COMMUNES`. Add `INDEX_INDICATORS`, `INDEX_SEED = 42`, `MC_DRAWS = 10_000`, `IVNC_OUT`.
- `scipy.stats.spearmanr`, `sklearn.decomposition.PCA`.

## 7. Pitfalls
- Normalising before winsorising lets one outlier squash every other commune.
- Replacing urban NaN with 0 gives 63% of the population the "best" isolation score. Don't.
- Hidden weights: an axis with 6 indicators must not weigh more than one with 4. That's why we average inside each axis first.
- False precision: show `ivnc` with 1 decimal and always next to its rank interval.
- Never put an `_est_` column into the index and then "validate" with it.

## 8. Tests (`tests/test_index.py`)
- **Unit tests on small frames:** orientation flips `-` columns; min–max of the rural-only columns uses only rural rows; an axis with one NaN indicator still gets a score from the others; the weights of each axis sum to 1; `low_sample` halves the weight.
- **On the output:**
  - 146 rows, unique codes;
  - `ivnc` in [0, 100], axes in [0, 1], classes in 1–5;
  - no `_est_` column in `INDEX_INDICATORS`;
  - every indicator exists in `communes_features.csv`;
  - Monte Carlo gives the same result twice with the same seed;
  - `rank_p05 ≤ rank_median ≤ rank_p95`;
  - Spearman(ivnc, internet_use_est_pct) < 0.

## 9. Notebook `notebooks/03_index.ipynb`
- First line: `%matplotlib inline` (the image sets `MPLBACKEND=Agg`).
- Contents: Cronbach's α per axis, final indicator list, distributions before and after transforms, the IVNC map, the 4 axis maps, the uncertainty plot (communes sorted by rank, P5–P95 bars), the validation scatter plots, the top and bottom 10 tables.

## 10. Figures for the report and dashboard
Save in `data/processed/`:
- `fig_ivnc_map.png`: quintiles, orange palette;
- `fig_ivnc_axes.png`: 4 axis maps;
- `fig_ivnc_uncertainty.png`;
- `fig_ivnc_validation.png`.

Use the shared map helper from [plan_cartography.md](plan_cartography.md).

## 11. Definition of done
- [ ] `python -m src.index` runs in Docker and writes `ivnc_results.csv` and `ivnc_validation.csv`
- [ ] `pytest tests` green
- [ ] Dictionary rows for every new column
- [ ] Notebook 03 executed, with outputs
- [ ] Validation numbers written in the PR description (commune Spearman, provincial Spearman, top 10)
- [ ] `make analysis` calls `python -m src.index` (already in the Makefile)

## 12. Start now
`communes_features.csv` is on `main`, so nothing blocks the index. Typology, cartography and optimisation teammates use temporary axis scores until `ivnc_results.csv` lands. Push a first v1 (main run only, no Monte Carlo) as early as possible, so the others can switch.
