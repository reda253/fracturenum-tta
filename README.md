# FractureNum TTA

Indice communal de vulnérabilité numérique (IVNC) pour la région Tanger-Tétouan-Al Hoceima, couplé à un modèle d'optimisation de l'implantation des centres de proximité numériques.

Datathon Data-Territoires 2026 — HCP DR Tanger-Tétouan-Al Hoceima.

## Reproduction

With Docker:

```bash
docker compose build
docker compose up                                   # dashboard :8501, JupyterLab :8888
docker compose run --rm pipeline                    # full pipeline
docker compose run --rm pipeline make features      # a single step
```

Without Docker (conda):

```bash
conda env create -n fracturenum-tta -f environment.yml && conda activate fracturenum-tta
make data && make features && make analysis
streamlit run app/streamlit_app.py
```
