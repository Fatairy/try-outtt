# Challenge A: BoQ analysis assistant

Web app that imports German bills of quantities (Leistungsverzeichnis, LV) in GAEB DA XML format, checks them with a formal rule set (R01-R04) and lists the findings in the browser. User interface and messages are German. Milestone 1 covers: upload (X81/X83/X84/X86) -> common data model -> rules R01-R04 -> findings list with filters and jump to the quoted text.

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/) (Python 3.11+) and Node.js with npm.

```sh
make install     # uv sync + npm --prefix frontend install
make dev         # backend on :8000, UI on http://127.0.0.1:5173 (proxies /api to the backend)
make test        # backend tests (pytest) and frontend tests (vitest)
```

`make` is not installed on every machine (for example on Windows). The same steps without make:

```sh
uv sync
npm --prefix frontend install
uv run python scripts/dev.py            # starts backend and frontend, Ctrl+C stops both
uv run python -m pytest                 # backend tests
npm --prefix frontend test              # frontend tests
npm --prefix frontend run build         # type check and production build
```

`python -m pytest` and `python -m uvicorn` are used on purpose: some Windows policies block the generated `pytest.exe` and `uvicorn.exe` launchers.

Open http://127.0.0.1:5173, choose a GAEB XML file and press "Importieren und prüfen". A project and its upload can be deleted again in the UI.

## Data and privacy

- Input data: `Dataset/Challenge A Dataset/` (the 44 original files; also accepted at `Challenge A Dataset/`). Originals are never modified and are ignored by Git. The real-file tests read from there and are skipped with a clear reason if the folder is missing.
- Application data lives in `cache/` (SQLite database and stored uploads). Override with `BOQ_DATA_DIR` in `.env`. `cache/`, `uploads/`, `.env` and `*.sqlite3` are ignored by Git.
- Nothing leaves the machine: no language model is used in this milestone. BoQ content is never written to logs (only IDs, counts and durations).
- Upload limit: 25 MB (`BOQ_MAX_UPLOAD_BYTES`).

## API (backend, port 8000)

| Method and path | Purpose |
| --- | --- |
| `POST /api/projects` (multipart field `file`) | Import and check a GAEB XML file; returns the analysis result |
| `GET /api/projects/{id}` | Stored analysis result, 404 if unknown |
| `DELETE /api/projects/{id}` | Delete project, analysis and stored upload |
| `GET /api/health` | Liveness check |

Faulty files return 422 with a German message (413 if too large); a rule that fails is reported as an import warning and the other results stay visible.

## Rules in this milestone

R01 quantity missing/zero/negative; R02 unit missing/unknown/inconsistent spelling; R03 duplicate item number and gaps or deviations from the usual numbering step per title; R04 item total vs. quantity x unit price and title total vs. sum of its items (Bedarfspositionen ohne Gesamtbetrag are left out of the sum). See `docs/check_catalouge.md`.

## Read first

- [CLAUDE.md](CLAUDE.md): goal, work order and implementation rules.
- [Requirements](docs/requirements.md): extracted from the supplied Pages document; 26 functional requirements.
- [Check catalogue](docs/check_catalouge.md): all 24 checks. The filename follows the requested spelling; `docs/check_catalogue.md` is a compatibility pointer.
- [Data inventory](docs/data_inventory.md): actual input paths and current gaps.
- [Dataset availability](docs/dataset_availability.md): what was actually delivered against the four promised data categories.
- [Ground-truth plan](docs/ground_truth_plan.md): active plan selecting 91 existing items, with review before scoring.
- [Ground-truth audit](docs/ground_truth_audit.md): full inspection results and how to obtain or create missing labels.
- [Supplementary data](docs/external_data_report.md): extracted price catalogue and reliable public historical, faulty-case and price references.

Original input: `Dataset/Challenge A Dataset/` (44 files). Original requirements: `Challenge_A_Requirements_EN_AR.pages`. Keep both unchanged. The setup adds documentation and ignores local source data, uploads, caches and keys in Git.

Added data: `data/derived/price_catalogue/` (720 local project-price rows), `data/external/historical_costs/` (7 observations), `data/external/faulty_cases/` (5 case seeds) and `data/external/unit_prices/` (21 references). JSON retains provenance; CSV supports table viewing/import. The private catalogue is kept locally. The external cases are not approved accuracy labels for the supplied BoQs.

## Open Kimi

In a terminal where your Tesseracted gateway variables are exported:

```zsh
cd "/Users/omarelfatairy/Desktop/My Computer/D/Mechatum"
opencode --standalone
```

`opencode.json` keeps the existing `tesseracted/coder` model and gateway settings. Its `instructions` array loads CLAUDE.md, the requirements, check catalogue and concise data inventory. The [OpenCode instructions documentation](https://opencode.ai/docs/instructions/) describes this loading mechanism. Start a new session to use this setup.

Required environment variables: `TESSERACT_BASE_URL` (without trailing `/v1`, because the existing configuration appends it) and `TESSERACT_API_KEY`. `.env.example` contains blank placeholders only. No API key was copied or created, and a `.env` file must not be assumed to be automatically loaded into the terminal environment.

Paste this first message into Kimi:

> Follow CLAUDE.md and read docs/requirements.md, docs/check_catalouge.md and docs/data_inventory.md. Follow docs/ground_truth_plan.md for evaluation; the primary ground truth is a reviewed subset of existing data. Work in this Mechatum directory. The real data is in Challenge A Dataset/, and data/ground_truth.json is a draft for the 91-item selection with no approved labels yet. Do not treat unknown items as correct or create a synthetic primary ground truth. Propose the first narrow GAEB upload-to-findings package using GAEB-[PROJEKT_004].X83, with parser checks and focused rule fixtures. State missing prerequisites and how tests will run. Wait for my approval of that package before implementing it.
