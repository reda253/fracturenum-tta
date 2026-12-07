.PHONY: data referential features features-cached analysis test web-data web-notebooks web web-build

data:
	python -m src.collect

referential:
	python -m src.referential

features: referential
	python -m src.population
	python -m src.census
	python -m src.connectivity
	python -m src.accessibility
	python -m src.supplements
	python -m src.harmonize
	python -m src.supplements --validate

# Chemins des tables de couches commises (data/processed/)
P = data/processed
# $(call run,<table>,<module>) : lance le module seulement si la table manque
run = $(if $(wildcard $(P)/$(1)),@echo [cached] $(1) present - skip $(2),python -m $(2))
features-cached:
	$(call run,communes_ref.gpkg,src.referential)
	$(call run,population_communes.csv,src.population)
	$(call run,census_communes.csv,src.census)
	$(call run,connectivity_communes.csv,src.connectivity)
	$(call run,accessibility_communes.csv,src.accessibility)
	$(call run,supplements_communes.csv,src.supplements)
	$(call run,communes_features.csv,src.harmonize)
	python -m src.supplements --validate

pmedian:
	python -m src.pmedian

analysis:
	python -m src.index
	python -m src.validate_ivnc
	python -m src.clustering
	python -m src.spatial
	python -m src.optimize
	python -m src.optimize_figures

# Site web (docs/07_site_tizi.md). web-data tourne dans Docker ; web et web-build
# tournent sur l'hôte (Node 20+), Node n'est pas dans l'image.
web-data:
	python -m src.export_web

# Notebooks en HTML pour la page Méthode (commune-level aggregates only).
web-notebooks:
	jupyter nbconvert --to html notebooks/0[1-5]_*.ipynb --output-dir web/public/notebooks

web:
	cd web && npm run dev

web-build:
	cd web && npm ci && npm run build

test:
	pytest tests