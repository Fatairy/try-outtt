# 0002: Stack and one-command, cross-platform start

Status: accepted (milestone 1)

## Context
`CLAUDE.md` fixes the stack and requires `make dev`. A teammate's Windows machine has no GNU make.

## Decision
Backend: Python, FastAPI, SQLite, lxml, Pydantic, managed with `uv` (`uv.lock` committed). Frontend: React, TypeScript, Vite, vitest. `make dev` calls `uv run python scripts/dev.py`, which starts the backend (port 8000) and frontend (5173) on every OS. `make test` runs `uv run python -m pytest` and `npm --prefix frontend test`.

## Consequences
Windows users run `uv run python scripts/dev.py` directly. `python -m pytest` avoids the blocked `pytest.exe` launcher on some Windows setups.
