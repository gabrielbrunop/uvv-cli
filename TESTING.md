# Testing

Tests never touch live university servers. Pure parsers and the diff engine
run against anonymized synthetic fixtures, flows run against fake `Env`
stand-ins with real `tmp_path` storage, and HTTP/notification adapters are
tested with `httpx.MockTransport`.

## Commands

```sh
uv run pytest
uv run ruff check
uv run ruff format --check
uv run pyright
uv run lint-imports
```
