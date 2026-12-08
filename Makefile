.PHONY: setup run test lint evaluate simulate ingest docker
PYTHON ?= .venv/bin/python

setup:
	python3 -m venv .venv
	$(PYTHON) -m pip install -r requirements-dev.txt
	$(PYTHON) -m playwright install chromium

run:
	$(PYTHON) -m flask --app app run

test:
	$(PYTHON) -m pytest -q

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .
	node --check static/js/api.js
	node --check static/js/game.js
	node --check static/js/field.js

evaluate:
	$(PYTHON) -m scripts.evaluate

simulate:
	$(PYTHON) -m scripts.simulate

ingest:
	$(PYTHON) -m pip install -r requirements-data.txt
	$(PYTHON) -m scripts.ingest

docker:
	docker compose up --build
