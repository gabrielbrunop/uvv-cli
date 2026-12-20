# uvv-cli contributor rules

Read `ARCHITECTURE.md` before changing code and `TESTING.md` before writing
tests.

- Never commit credentials, personal student data, or private network names
  to this repository (including test fixtures and examples).
- Keep all pure parsing and diff logic inside `features/*/core` and `kernel`.
- Keep all HTTP, filesystem, and notification I/O inside `platform`, wired
  through `wiring.py` into `Env`.
- Run `uv run pytest`, `uv run ruff check`, `uv run ruff format --check`,
  `uv run pyright`, and `uv run lint-imports` before committing.
