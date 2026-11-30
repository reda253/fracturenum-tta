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
| `data/processed/candidate_sites.gpkg` | 1,229 | `site_id`, `class`, `code_commune`, `name`, geometry | classes: `school_any` 1,126, `post` 72, `youth_community` 12, `library` 10, `admin` 9. Sites exist in 135 of the 146 communes. **19 sites have no `name`** (13 schools, 3 libraries, 1 post, 1 admin, 1 youth centre): in `centres_selected.csv` use the fallback `"<class> – <name_fr of the commune>"` |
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
- **`restricted` (main), 231 sites:** every `post`, `youth_community`, `library` and `admin` site (103), plus **one school per commune** (128). These are realistic places to host a centre, and the smaller set makes the model fast.
  - **Which school:** the `school_any` site of the commune that reaches the largest demand population within 15 min (from `travel_matrix.parquet`). Ties go to the lowest `site_id`. Do not use "lowest `site_id`" alone: it follows OSM order, so the pick would be arbitrary.
  - Only **128** communes have a school in OSM. Seven of the 135 communes with candidates offer only a non-school building. The XY check of PR #8 shows that OSM misses many rural schools and health centres (primary-school distances: Spearman 0.07 against HCP), so the candidate list is incomplete in rural areas. Put this in the limitations.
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

**Speed (re-measured on the full implementation, 26 Nov):** restricted set, T = 15 → about 0.3 s per solve. The `all` set at T = 60 is the slow case: 1,229 binaries, 3,416 constraints, about 6.3 s per solve. The full grid took **1,197 s (20 min)** serially. Running the N values in parallel on 8 cores brings it to 373 s (6 min 28 end to end). The gain is ×3.2, not ×8, because loading, LSCP and the baselines run serially. The first estimate here (0.1 s, 2 min) had been measured on a narrower set. If the runtime matters, run the `all` set (a robustness check) only for N ∈ {10, 20, 30}. Keep `timeLimit=120` as a guard anyway.

**Benchmark to check your code against** (population-only weights, restricted set, T = 15): N = 10 covers **72.0%** of the demand population, N = 30 covers **79.9%** (ceiling 86.3%). With all sites, N = 10 covers 72.4%, so the restricted set loses almost nothing. Check one case against a **greedy** heuristic (add the site with the largest marginal gain, N times): greedy should be within about 1% of the MILP, and it's the fallback if CBC is slow.

### 4.5 LSCP (how many centres to cover everyone)
Minimise `Σ x_j` subject to `Σ_{j∈N_i} x_j ≥ 1` for every coverable `i`. Also solve a 99% variant, so a few remote clusters don't drive the number. This gives the "cost of full coverage" figure.

**The 99% is of the *reachable* weight**: `Σ_i w_i y_i ≥ 0.99 Σ_{i coverable} w_i`, summed over the demand points with a non-empty `N_i`. Over all demand points the constraint is infeasible at T = 15, because only 86.3% of the demand population has any candidate within 15 min (1,544 of the 3,434 points, restricted set). Write a `coverable_pct` column next to every LSCP result, and always quote both numbers together.

Results at T = 15, restricted set: **140 sites** cover every reachable point; **86 sites** cover 99% of the reachable population. In other words, 86 centres reach 99% of the 86.3% who can be reached at all; this is not 99% of the region. The last few per cent almost double the network. That is a strong message for the report, but 140 is far above any realistic budget, so the MCLP curve (coverage against N) matters more than the LSCP figure.

### 4.6 Baselines at the same N (proof of value)
| Strategy | How |
|---|---|
| `capitals` | one site in each provincial capital commune (the commune with the largest `pop_2024` of each province), then the next largest communes until N |
| `largest_towns` | one site in each of the N most populated communes (the site closest to the commune's population centroid) |
| `random` | N random candidate sites; mean over 1,000 draws (`np.random.default_rng(42)`) |

Report for each N: MCLP coverage, each baseline's coverage, and the **gain** (MCLP − best baseline), as vulnerable people reached.

- **The random baseline is strong.** With 231 candidates, 30 random sites already cover 63.8%. The MCLP gain over random is +7.4 points at N = 10 and +5.4 points at N = 30. Report it honestly, and in people as well as points: 5.4 points ≈ **207,000 more people** (5.4% of 3.84M).
- **Count people separately from the weight.** Each baseline must carry its covered *population* and its covered *weight* as two separate sums. Never compute `covered_pop = coverage_pct × total_weight`. That is right with population weights, but with IVNC weights it gives a weight, not people, and duplicates `covered_vulnerable_pop`. Fix this before `ivnc_results.csv` lands.
- `demand_weights(how="ivnc")` must **raise** when the index file is missing. It must not fall back to population silently.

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
- The matrix is in minutes by car on the road graph. This is the main run, consistent with the accessibility layer. Add `walk_min` (median 1.1 min, max 58 min) for remote clusters in a variant only.
- **Reachable ≠ many points.** At T = 15 only 1,544 of the 3,434 demand points can be reached, yet they hold 86.3% of the people: the population is concentrated in far fewer clusters than the point count suggests. The 3 points with no site within 90 min are dropped at presolve. Report the number of points actually modelled.

## 7. Tests (`tests/test_optimize.py`)
- **Unit, on a toy problem:** 4 demand points, 3 sites, known reach sets → MCLP with N = 1 picks the site with the largest covered weight; N = 3 covers everything; LSCP returns the known minimum.
- Coverage never decreases when N grows (monotonic).
- Greedy ≤ MILP objective for the same N.
- Same seed → same random baseline.
- **Two weightings, end to end:** run the grid on a toy `ivnc_results.csv` (dummy IVNC values) so the `("population", "ivnc")` path is exercised before the real index lands. Check that `covered_pop` stays a number of people and differs from `covered_vulnerable_pop`.
- LSCP 99%: the constraint uses the reachable weight, and `coverable_pct` is written.
- Every row of `centres_selected.csv` has a non-empty `name`.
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
- They are produced by `python -m src.optimize_figures` (`src/optimize_figures.py`), which reads the three artefacts and calls no solver, so they can be regenerated in seconds; `make analysis` runs it right after `src.optimize`.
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

## 12. p-median comparison — locked decisions (30 Nov 2026)

A second objective, **minimise average travel time** instead of maximising coverage
within T. It answers the question a jury will ask anyway ("why not minimise
distance?") with a measurement rather than an assertion. It is **additive**: it
lives in its own module, writes its own CSV and figure, and never touches the
1 920-row MCLP grid.

| Decision | Value | Reason |
|---|---|---|
| Candidate set | the same **231 restricted** sites | comparability with the MCLP main run |
| Demand | the 3 434 clusters, weight `pop × IVNC / 100` | same objective scale |
| Weightings | vulnerability (main) and population (variant) | matches the grid |
| N | **10 and 20** | the two budgets the deck discusses |
| Pairs | only those ≤ 90 min (181 024 for this set) | keeps the MILP tractable |
| Demand with no pair | constant penalty **M = 120 min**, reported | no invented assignment, no hidden loss |
| Solver | exact MILP, **HiGHS** (`scipy.optimize.milp`) | optimality proven, unlike a swap heuristic |
| Output | `data/processed/pmedian_results.csv` + one map | one row per weighting × N |

**Why it matters, previewed on a greedy solution.** At N = 10: MCLP covers
**72,0 %** of the population within 15 min with a mean of **36,7 min**; a p-median
network reaches **25,5 min** but covers only **63,9 %** — *less than the naive
"largest communes" rule (64,8 %)*. Only **2 sites out of 10** are shared. The
comparison therefore does not show "two objectives, same answer"; it shows that
**the choice of objective is a policy decision**, and that optimising distance
would be worse than intuition on the access criterion.

**Acceptance.** For each weighting × N: one row, `len(site_ids) == N`,
`mean_min ≤ 25,46` at N = 10 (must beat the greedy preview), coverage computed with
the same `coverage_stats` as everywhere else, and the MCLP artefacts untouched
(`git diff` on `optimization_results.parquet` empty).

**Non-goals.** No capacity, no attendance, no distance decay: these remain data
gaps, and p-median adds robustness of objective, not operational realism.

**Branch:** `feat/pmedian`. Delete the branch and the module to return to the
current state.
