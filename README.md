# Challenge A: BoQ analysis assistant

Project directory: `/Users/omarelfatairy/Desktop/My Computer/D/Mechatum`.

This directory is prepared for Kimi through the existing OpenCode/Tesseracted configuration. Application code has not been implemented by this setup.

## Read first

- [CLAUDE.md](CLAUDE.md): goal, work order and implementation rules.
- [Requirements](docs/requirements.md): extracted from the supplied Pages document; 26 functional requirements.
- [Check catalogue](docs/check_catalouge.md): all 24 checks. The filename follows the requested spelling; `docs/check_catalogue.md` is a compatibility pointer.
- [Data inventory](docs/data_inventory.md): actual input paths and current gaps.
- [Dataset availability](docs/dataset_availability.md): what was actually delivered against the four promised data categories.
- [Ground-truth plan](docs/ground_truth_plan.md): active plan selecting 91 existing items, with review before scoring.
- [Ground-truth audit](docs/ground_truth_audit.md): full inspection results and how to obtain or create missing labels.
- [Supplementary data](docs/external_data_report.md): extracted price catalogue and reliable public historical, faulty-case and price references.

Original input: `Challenge A Dataset/` (44 files). Original requirements: `Challenge_A_Requirements_EN_AR.pages`. Keep both unchanged. The setup adds documentation and ignores local source data, uploads, caches and keys in Git.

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

The app's eventual `make dev` command, test commands and UI trial run must be added as part of implementation. They are requirements, not commands that already work in this prepared directory.
