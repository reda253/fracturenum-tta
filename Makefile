.PHONY: data referential features analysis app test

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

analysis:
	python -m src.index
	python -m src.clustering
	python -m src.spatial
	python -m src.optimize

app:
	streamlit run app/streamlit_app.py

test:
	pytest tests
