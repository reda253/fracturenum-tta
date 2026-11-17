.PHONY: data features analysis app test

data:
	python -m src.collect

features:
	python -m src.population
	python -m src.census
	python -m src.connectivity
	python -m src.accessibility
	python -m src.harmonize

analysis:
	python -m src.index
	python -m src.clustering
	python -m src.spatial
	python -m src.optimize

app:
	streamlit run app/streamlit_app.py

test:
	pytest tests
