# Architecture

`uvv-cli` follows a functional core, imperative shell design packaged by
feature. Pure parsing and diff functions operate over immutable records; all
HTTP, storage, and notification I/O enters flows through a frozen `Env`.

## Layout

```text
src/uvv_cli/
  features/
    portal/        Hercules student portal (aluno.uvv.br): subjects, grades,
                   schedule, calendar, messages, finance, curriculum, exams
    moodle/        Moodle AVA (graduacao.ead.uvv.br): SSO, courses, deadlines,
                   course contents, overview grades
    sync/          full snapshot collection, deterministic diffing, alerts
  kernel/          shared pure types, NewType identifiers, error variants, Env
  platform/        HTTP session adapter, atomic msgspec JSON storage, config,
                   ntfy/webhook notifications, clock
  front/           Typer CLI, shared formatters, stdio MCP server
  wiring.py        constructs production Env from platform
```

## Dependencies

```mermaid
flowchart TD
    front[front] --> feature
    front --> wiring[wiring.py]
    subgraph feature[each feature]
        flow[flow] --> core[core]
    end
    flow --> kernel
    core --> kernel
    wiring --> platform
    wiring --> kernel
    platform --> kernel
```

`uv run lint-imports` enforces these dependency contracts mechanically.
