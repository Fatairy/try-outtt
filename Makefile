.PHONY: dev install test e2e evaluate excel-sample pdf-survey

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

# Browser test (Playwright): starts its own backend (port 8100, data in cache/e2e) and frontend
# (port 5174), uploads real files from the dataset and walks through upload -> findings.
# First use: npx --prefix frontend playwright install chromium
e2e:
	npm --prefix frontend run test:e2e

# Rule findings against the approved labels of the reviewed subset (data/ground_truth.json).
# Prints "Genauigkeit nicht gemessen" as long as no approved labels exist.
evaluate:
	uv run python scripts/evaluate.py

# Trial-run Excel file derived from the real GAEB-[PROJEKT_004].X83, written to the git-ignored
# cache/samples/. Contains NDA data: never commit it. Another X83:
#   uv run python scripts/make_excel_sample.py "Challenge A Dataset/<file>.x83"
excel-sample:
	uv run python scripts/make_excel_sample.py

# Survey of the PDF import over all PDFs of the dataset: items, unreadable lines, supported layout
# and the agreement with the GAEB files of the same bills of quantities. Counts only, no BoQ text.
pdf-survey:
	uv run python scripts/pdf_survey.py
