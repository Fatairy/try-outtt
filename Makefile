.PHONY: dev install test evaluate

# One command to start backend (port 8000) and frontend (port 5173).
dev:
	uv run python scripts/dev.py

# Python and Node dependencies.
install:
	uv sync
	npm --prefix frontend install

# Backend and frontend tests. "python -m pytest" avoids the pytest.exe launcher,
# which some Windows setups block.
test:
	uv run python -m pytest
	npm --prefix frontend test

# Rule findings against the approved labels of the reviewed subset (data/ground_truth.json).
# Prints "Genauigkeit nicht gemessen" as long as no approved labels exist.
evaluate:
	uv run python scripts/evaluate.py
