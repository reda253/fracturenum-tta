# FractureNum TTA

Indice communal de vulnérabilité numérique (IVNC) pour la région Tanger-Tétouan-Al Hoceima, couplé à un modèle d'optimisation de l'implantation des centres de proximité numériques.

Datathon Data-Territoires 2026 — HCP DR Tanger-Tétouan-Al Hoceima.

## Site web

Le tableau de bord est un site statique (React + MapLibre) dans `web/`, alimenté par `make web-data`. Plan de construction : [docs/plan_website.md](docs/plan_website.md). Charte graphique et animations : [docs/DESIGN.md](docs/DESIGN.md).

```bash
docker compose run --rm pipeline make web-data   # data/processed -> web/public/data
cd web && npm ci && npm run dev                  # http://localhost:5173 (Node 20+, sur l'hôte)
npm test                                         # Vitest ; sous Windows, lancer depuis C:\... (majuscule)
npm run build && npm run preview                 # build statique, démo hors ligne
```

## Reproduction

With Docker:

```bash
docker compose build
docker compose up                                   # dashboard :8501, JupyterLab :8888
docker compose run --rm pipeline                    # full pipeline
docker compose run --rm pipeline make features      # a single step
```

After pulling a change to `environment.yml` (for example `xlrd`, needed for the HCP poverty `.xls`), rebuild the image: `docker compose build`. If it fails with an `fs.read` permission error, run `docker build -t fracturenum-tta:latest .`.

The Datathon files (`data/raw/datathon-data/`) are private and cannot be downloaded: without them `make features` keeps the committed `supplements_communes.csv`. Never share `data/interim/xy_*`.

Without Docker (conda):

```bash
conda env create -n fracturenum-tta -f environment.yml && conda activate fracturenum-tta
make data && make features && make analysis
streamlit run app/streamlit_app.py
```
