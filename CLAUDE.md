# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

FractureNum TTA: a hackathon entry for Datathon Data-Territoires 2026 (HCP DR Tanger-Tétouan-Al Hoceima). It builds a commune-level digital vulnerability index (IVNC) for the 146 communes of the Tanger-Tétouan-Al Hoceima region. It then groups the communes (typology), finds hotspots, and chooses where to place "centres de proximité numériques" with an MCLP optimisation. Results are shown on a static website (`web/`, React + MapLibre), which replaces the Streamlit dashboard: see `docs/plan_website.md` and `docs/DESIGN.md`.

- The full methodology and scoring plan are in `../FractureNum_TTA_complete (1).md`, outside the repo.
- Deliverables are due 4 Dec 2026. The mid-term review is 23 Nov.
- Project docs (README, `data/sources.md`) are in French. Code and commits are in English.

## Commands

The environment comes from `environment.yml`: conda-forge, Python 3.11, all versions pinned. Run everything in Docker:

```bash
docker compose up -d --build web                  # the Tizi website on 127.0.0.1:8080 (web/Dockerfile, nginx)
docker compose build                              # needed after any environment.yml change
docker compose up                                 # dashboard on 127.0.0.1:8501, JupyterLab on 127.0.0.1:8888
docker compose run --rm pipeline                  # make data features analysis
docker compose run --rm pipeline make features    # one stage
docker compose run --rm pipeline python -m src.index         # one module
docker compose run --rm pipeline pytest tests/test_x.py::test_name   # one test
```

All three services bind-mount the repo at `/app`, so code edits take effect without a rebuild.

## Architecture

The pipeline is a chain of `src/` modules, each run with `python -m src.<module>` and wired in the `Makefile`. Each stage reads files written by the stage before it; modules do not call each other.

1. **`data`**: `collect` downloads raw sources into `data/raw/`, which git ignores.
2. **`features`**: `population`, `census`, `connectivity` and `accessibility` each build commune-level variables. `harmonize` merges them into one table keyed by commune.
3. **`analysis`**:
   - `index` builds the IVNC from 4 axes (A Infrastructure, B Compétences, C Socio-économique, D Enclavement), with Monte Carlo sensitivity analysis.
   - `clustering` builds the typology (Ward + K-means).
   - `spatial` finds hotspots with LISA (esda/libpysal).
   - `optimize` places the centres with MCLP/LSCP, using PuLP + CBC.
4. **Website (`web/`, planned).** `src/export_web.py` (`make web-data`) turns `data/processed/` into `web/public/data/*.json`; the React site only reads those files. Build plan: `docs/plan_website.md`. Design system and motion: `docs/DESIGN.md`. `app/streamlit_app.py` is a leftover stub.

Data folders: `raw` holds the downloaded sources (not committed), `interim` holds intermediate extracts, `processed` holds the analysis-ready outputs, and `crosswalks` holds the hand-made name/code matches.

Most modules are still one-line stubs. The `notebooks/` folders `01`–`05` follow the same five stages and are used for exploration.

## Data facts

`data/sources.md` has the verified source list with URLs, access methods and contents. Read it before adding a source. Points that affect the design:

- **Commune join key.** HCP census xlsx (`hcp.ma/file/242671`): 146 TTA communes plus 4 arrondissements. OSM polygons have **no HCP code**, so they are joined by fuzzy name match (rapidfuzz + unidecode).
  - 140 of 146 match automatically.
  - 6 need a manual crosswalk in `data/crosswalks/`: Sebt Azzinate, Ain Lahsan, Souk L'qolla, Sahel, Rissana Chamalia, Rissana Janoubia.
- **No commune-level internet data exists.** Internet use is published only by province and as regional cross-tabs (age, education, sex × urban/rural): pages 23–25 and 49–50 of the regional PDF (`m.hcp.ma/file/244113`). Commune values must be estimated by small-area estimation: apply the regional rates to each commune's age, education and urban/rural structure, then calibrate to the provincial totals. These estimates also serve as the validation target for the index.
- **Datathon files** (`data/raw/datathon-data/`, sent by e-mail, see `data/sources.md`). The poverty base gives an *observed* commune ICT proxy (`comm_deprived_2024_pct`), used only for validation. `XY_Douars_*` is **strictly confidential**: never commit, publish or map it point by point, and only aggregates leave `src/validate_xy.py`.
- **Boundaries.** `data/interim/osm_communes_tta.gpkg` is committed and holds the 146 communes, extracted from the Geofabrik pbf with `ogr2ogr` (multipolygons layer, `boundary='administrative'`, `admin_level=8`). Do not use GADM: it predates the current division and lacks Ouezzane and M'diq-Fnideq. HDX and geoBoundaries do not go down to commune level.
- **RGPH Superset platform** (`resultats2024.rgphapps.ma`). Guests can call `/api/v1/chart/{id}/data/` without logging in. It has commune "distance to paved road". The `/values/` endpoint needs authentication.
- **Other sources:**
  - OpenCellID needs a personal token. Keep it in `.env`, which git ignores.
  - Ookla tiles are global files of about 380 MB per quarter. Filter them to the TTA bounding box.
  - Google Open Buildings does not cover TTA.

## Gotchas

- conda-forge `pulp` ships a relative CBC path. The Dockerfile `sed`s `pulp.cfg.linux` to point at `/opt/conda/bin/cbc`. Keep that line if you change the base image or the Python version.
- `PYTHONDONTWRITEBYTECODE=1` and `MPLBACKEND=Agg` are set in the image, so use headless matplotlib in modules.
- The 19 MB `data/interim/osm_admin.gpkg` is git-ignored. Rebuild it from `data/raw/osm/morocco-latest.osm.pbf` when needed.
