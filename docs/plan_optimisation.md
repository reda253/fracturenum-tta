# Plan — Siting the digital proximity centres (`src/optimize.py`)

**Owner:** Omar · **Due:** 1 Dec · **Method reference:** spec §14 (MCLP), §15 screen 5 (Simulateur)
**Shared rules:** [plan_layer2_harmonize_index.md](plan_layer2_harmonize_index.md) · **Inputs from:** [plan_index.md](plan_index.md)

## 1. Goal

**Question:** with N centres, where should they go to reach the most *vulnerable* people within T minutes?

Main model: **MCLP** (Maximal Covering Location Problem). Key cost figure: **LSCP** (how many centres to cover everyone). The proof of value is the comparison with naive strategies (provincial capitals, biggest towns, random) at the same N. That comparison is the key message of the pitch.

## 2. Inputs (all on `main`, built by the accessibility layer)

| File | Rows | Columns | Notes |
|---|---|---|---|
| `data/processed/demand_points.gpkg` | 3,434 | `demand_id`, `cluster_id`, `code_commune`, `pop`, `node`, `walk_min`, geometry | settlement clusters. They hold **3,836,146** people (95% of 4,030,222: clusters under 50 inhabitants were dropped). `walk_min` = walk from the cluster to the road network |
| `data/processed/candidate_sites.gpkg` | 1,229 | `site_id`, `class`, `code_commune`, `name`, geometry | classes: `school_any` 1,126, `post` 72, `youth_community` 12, `library` 10, `admin` 9. Sites exist in 135 of the 146 communes |
| `data/processed/travel_matrix.parquet` | 991,800 | `demand_id`, `site_id`, `minutes` | **sparse**: only pairs ≤ 90 min. A missing pair = not reachable within 90 min. 3 demand points reach no site at all |
| `data/processed/ivnc_results.csv` | 146 | `code_commune`, `ivnc` | for the vulnerability weights |
| `data/processed/communes_features.gpkg` | 146 | `province`, `pop_2024`, geometry | for the baselines and maps |

Note: Tanger's HCP code is 7 digits (`1511010`). That's correct, so keep codes as text everywhere.

**Coverage ceiling** (share of the demand population with *at least one* candidate within T minutes):

| T | all 1,229 sites | restricted 231 sites (§4.2) |
|---|---|---|
| 15 min | 88.9% | 86.3% |
| 30 min | 97.6% | 96.8% |
| 45 min | 99.5% | 99.4% |
| 60 min | 99.9% | 99.9% |

The ceiling is high because schools are everywhere. **The interesting result is how fast coverage grows with a small N** (1 to 30 centres), not the ceiling. Main threshold: T = 15 min (local access), with T = 30 as the second scenario. 45 and 60 min are nearly saturated and only serve the sensitivity analysis.

## 3. Outputs (file contract)

`data/processed/optimization_results.parquet`, one row per scenario × N:

| Column | Meaning |
|---|---|
| `scenario` | e.g. `restricted_T15_ivnc` |
| `candidates` | `restricted` or `all` |
| `T` | 15, 30, 45, 60 |
| `weighting` | `ivnc` or `population` |
| `N` | 1..30 |
| `strategy` | `mclp`, `capitals`, `largest_towns`, `random` |
| `covered_pop` | population within T of a chosen site |
| `covered_vulnerable_pop` | Σ w_i of the covered points |
| `coverage_pct` | covered_vulnerable_pop / Σ w_i × 100 |
| `site_ids` | list of chosen sites |
| `solve_seconds`, `gap` | solver diagnostics |

Also:
- `data/processed/centres_selected.csv`: `site_id`, `code_commune`, `class`, `name`, `x`, `y`, `scenario`, `N`, `covered_pop`, `covered_vulnerable_pop`, `no_regret_share`;
- `data/processed/lscp_results.csv`: `candidates`, `T`, `weighting`, `n_sites_100pct`, `n_sites_99pct`.

## 4. Method, step by step

```python
def load() -> tuple                                   # demand, candidates, matrix, ivnc
def demand_weights(demand, ivnc, how="ivnc") -> pd.Series
def restrict_candidates(candidates) -> pd.DataFrame
def reach_sets(matrix, T, demand_ids, site_ids, walk=None) -> dict[str, list[str]]
def mclp(weights, reach, N, time_limit=120) -> list[str]
def lscp(reach, share=1.0) -> list[str]
def coverage(chosen, reach, weights, pop) -> dict
def baselines(N, demand, candidates, reach, weights, seed=42) -> pd.DataFrame
def scenario_grid() -> pd.DataFrame
def no_regret(results) -> pd.DataFrame
def main() -> None
```

### 4.1 Demand weights
- `w_i = pop_i × ivnc(commune_i) / 100`: vulnerability-weighted (main).
- `w_i = pop_i`: population-only (variant).
- **Until the index exists, use population-only.** Switching is one argument.

### 4.2 Candidate sets
- **`restricted` (main), 231 sites:** every `post`, `youth_community`, `library` and `admin` site (103), plus **one school per commune** (the first `school_any` of each commune, 128). These are realistic places to host a centre, and the smaller set makes the model fast.
- **`all` (sensitivity):** the 1,229 sites.
- 11 communes have no candidate site at all. Report them: their population can only be covered from a neighbouring commune.

### 4.3 Reach sets
`N_i = { j : minutes_ij (+ walk_min_i, optional) ≤ T }`, built with one `groupby` on the filtered matrix (not a dense 3,434 × 1,229 matrix). Presolve:
- drop demand points with an empty `N_i` (they can never be covered);
- drop sites that reach nobody.

### 4.4 MCLP (PuLP + CBC)
```python
import pulp

def mclp(weights, reach, N, time_limit=120):
    sites = sorted({j for js in reach.values() for j in js})
    m = pulp.LpProblem("MCLP", pulp.LpMaximize)
    x = pulp.LpVariable.dicts("x", sites, cat="Binary")
    y = pulp.LpVariable.dicts("y", list(reach), lowBound=0, upBound=1)   # continuous is enough
    m += pulp.lpSum(weights[i] * y[i] for i in reach)
    for i, js in reach.items():
        m += y[i] <= pulp.lpSum(x[j] for j in js)
    m += pulp.lpSum(x.values()) == N
    m.solve(pulp.PULP_CBC_CMD(msg=False, timeLimit=time_limit))
    return [j for j in sites if x[j].value() > 0.5]
```

`y_i` can stay continuous: with binary `x`, the optimum puts `y_i` at 0 or 1 anyway, and the model solves much faster.

**Speed (measured in the Docker image with this exact code):** restricted set, T = 15 → 0.1 s per solve; all 1,229 sites → 0.3 s. The full grid of 30 N × 4 T × 2 weightings × 2 candidate sets = 480 solves takes about 2 minutes. Keep `timeLimit=120` as a guard anyway.

**Benchmark to check your code against** (population-only weights, restricted set, T = 15): N = 10 covers **72.0%** of the demand population, N = 30 covers **79.9%** (ceiling 86.3%). With all sites, N = 10 covers 72.4%, so the restricted set loses almost nothing. Check one case against a **greedy** heuristic (add the site with the largest marginal gain, N times): greedy should be within about 1% of the MILP, and it's the fallback if CBC is slow.

### 4.5 LSCP (how many centres to cover everyone)
Minimise `Σ x_j` subject to `Σ_{j∈N_i} x_j ≥ 1` for every coverable `i`. Also solve a 99% variant: a coverage constraint `Σ w_i y_i ≥ 0.99 Σ w_i`, so a few remote clusters don't drive the number. This gives the "cost of full coverage" figure.

### 4.6 Baselines at the same N (proof of value)
| Strategy | How |
|---|---|
| `capitals` | one site in each provincial capital commune (the commune with the largest `pop_2024` of each province), then the next largest communes until N |
| `largest_towns` | one site in each of the N most populated communes (the site closest to the commune's population centroid) |
| `random` | N random candidate sites; mean over 1,000 draws (`np.random.default_rng(42)`) |

Report for each N: MCLP coverage, each baseline's coverage, and the **gain** (MCLP − best baseline), as vulnerable people reached.

### 4.7 Sensitivity → "no-regret" sites
Vary T, the weighting, the candidate set, and index variants (`ivnc_pca`, plus Monte Carlo rank variants if exported). If time allows, scale speeds by ±25% (multiply `minutes`) and use the winter scenario (accessibility's `tt_admin_min_wmean_winter` shows the effect is large in the Rif).

**No-regret site** = selected in ≥ 50% of scenarios for a given N (report N = 10 and N = 20). `no_regret_share` goes into `centres_selected.csv`.

## 5. Reuse
- `src/config.py`: `PROCESSED`, `FEATURES_GPKG`. Add `OPT_T = (15, 30, 45, 60)`, `OPT_N_MAX = 30`, `OPT_SEED = 42`, and the output paths.
- `src/accessibility.py` already built the matrix: **don't recompute travel times**.
- The shared map helper `src/maps.py` from [plan_cartography.md](plan_cartography.md).
- `pulp.listSolvers(onlyAvailable=True)` → `['PULP_CBC_CMD', 'COIN_CMD']` in the Docker image. The Dockerfile already fixes the CBC path; don't touch it.

## 6. Pitfalls
- **Coverage is not attendance:** "within 15 min" doesn't mean people will come. Say it in the report.
- **Existing services are ignored:** schools and post offices already exist, but they aren't digital centres. We site a *new* service in an existing building. Say that clearly.
- **Weights:** with IVNC weights, Tanger's population is huge and its IVNC low, so check that the vulnerability weighting really moves centres towards the Rif. If it doesn't, also report the "vulnerable population" as pop × (IVNC class ≥ 4).
- **False precision:** report covered people rounded to the hundred.
- **A single scenario is not a recommendation:** always show the no-regret map.
- The matrix is in minutes by car on the road graph. Add `walk_min` (median 1.1 min, max 58 min) for remote clusters in a variant.

## 7. Tests (`tests/test_optimize.py`)
- **Unit, on a toy problem:** 4 demand points, 3 sites, known reach sets → MCLP with N = 1 picks the site with the largest covered weight; N = 3 covers everything; LSCP returns the known minimum.
- Coverage never decreases when N grows (monotonic).
- Greedy ≤ MILP objective for the same N.
- Same seed → same random baseline.
- **On the output:**
  - `coverage_pct` in [0, 100];
  - `site_ids` length = N;
  - every `site_id` exists in `candidate_sites.gpkg`;
  - MCLP coverage ≥ every baseline at the same N.

## 8. Notebook `notebooks/05_optimize.ipynb`
- `%matplotlib inline` at the top.
- Contents:
  - coverage ceiling table;
  - marginal-return curve (coverage vs N, one line per T);
  - optimised vs naive bars at N = 10 and N = 20;
  - map of the chosen sites with their 15-minute catchment (colour demand points by covered or not);
  - map of uncovered vulnerable population (→ mobile units);
  - no-regret sites map;
  - LSCP table.

## 9. Figures and dashboard
- Figures in `data/processed/`: `fig_opt_marginal.png`, `fig_opt_vs_naive.png`, `fig_opt_sites_map.png`, `fig_opt_uncovered.png`, `fig_opt_no_regret.png`.
- The dashboard **Simulateur** (spec §15, screen 5) reads only the precomputed `optimization_results.parquet`: slider N, buttons T, weighting toggle. **Precompute the whole grid**, so the simulator is instant during the pitch (no solver in the app).

## 10. Definition of done
- [ ] `python -m src.optimize` runs in Docker and writes the three outputs
- [ ] Grid N = 1..30 × T × weighting × candidate set complete, with solve times recorded
- [ ] MCLP beats every baseline at every N; the gain is written in the PR
- [ ] LSCP figures for T = 15 and 30
- [ ] No-regret sites for N = 10 and 20
- [ ] `pytest tests` green, dictionary rows added, notebook 05 executed

## 11. Start now
Everything except the IVNC weights is already on `main`. Today:
1. Write the loader, reach sets, MCLP, LSCP, baselines and tests with **population-only** weights.
2. Run the full grid once to measure solve times.
3. When `ivnc_results.csv` is merged, switch `demand_weights(how="ivnc")` and re-run.
