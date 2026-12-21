# uvv-cli

[![CI](https://github.com/gabrielbrunop/uvv-cli/actions/workflows/ci.yml/badge.svg)](https://github.com/gabrielbrunop/uvv-cli/actions/workflows/ci.yml)

CLI, MCP server, and change-detection sync tool for the **Universidade Vila
Velha (UVV)** Student Portal (`aluno.uvv.br`) and Moodle AVA
(`graduacao.ead.uvv.br`).

## Features

- **Portal do Aluno (Hercules/Phidelis):** subjects, recent files/posts,
  grades (`boletim`), class schedule, academic calendar, institutional
  messages, multi-year financial ledger (`extrato`), **PIX Copia e Cola** and
  **boleto digitable line** extraction, curriculum history, and full **exam
  scheduling** (list eligible subjects, inspect available slots/seats, book,
  reschedule, and cancel).
- **Moodle AVA (UVV ON):** automatic SSO using the same portal credentials to
  query enrolled courses, upcoming/overdue deadlines (reconciled against
  already-finalized Boletim grades), full course sections/materials (including
  RemUI card formats), assignment instructions & teacher feedback, forum
  threads, multi-chapter course books (`mod_book`), finished quiz reviews
  (`review.php` study aid), overview grades, and popup notifications.
- **Change detection & alerts (`uvv sync`):** saves a local JSON snapshot,
  computes deterministic diffs since the previous run, and dispatches alerts to
  [ntfy](https://ntfy.sh) or a JSON webhook.
- **MCP server (`uvv mcp`):** exposes portal, payment, exam-booking, and Moodle
  tools directly to AI agents (Claude, Codex, Gemini, Cursor).

## Installation

Requires Python 3.14+ and [`uv`](https://docs.astral.sh/uv/):

```sh
uv tool install git+https://github.com/gabrielbrunop/uvv-cli.git
```

## Configuration

Provide your UVV credentials via environment variables:

```sh
export UVV_MATRICULA="your-matricula"
export UVV_PASSWORD="your-password"
# Optional:
export UVV_STATE_DIR="$HOME/.local/state/uvv-cli"
export UVV_NTFY_URL="https://ntfy.sh/your-topic"
export UVV_WEBHOOK_URL="https://example.com/hook"
```

You can also point to secret files (`UVV_MATRICULA_FILE`, `UVV_PASSWORD_FILE`,
`UVV_NTFY_URL_FILE`, `UVV_WEBHOOK_URL_FILE`) or create
`~/.config/uvv-cli/config.toml`:

```toml
matricula = "your-matricula"
password = "your-password"
ntfy_url = "https://ntfy.sh/your-topic"
```

## Usage

```sh
uvv courses
uvv grades
uvv messages
uvv messages --id "<message-id>"
uvv finance
uvv pay                          # updated amount, PIX (if enabled), and boleto barcode
uvv pix                          # PIX Copia e Cola for next open installment
uvv history
uvv schedule
uvv calendar

uvv exams                        # current bookings
uvv exams overview               # eligible subjects (with offer IDs) and bookings
uvv exams slots <offer_id>       # available dates, locations, seats, and slot keys
uvv exams book <offer_id> <key>  # book an exam slot
uvv exams cancel <exam_id>       # cancel an exam booking

uvv moodle courses
uvv moodle deadlines
uvv moodle notifications
uvv moodle course <course_id>
uvv moodle activity <url>        # instructions, attachments, status, and feedback
uvv moodle review <review_url>   # questions & professor feedback from a finished quiz
uvv moodle book <url_or_id>      # export all chapters of a course book to Markdown
uvv moodle grades

uvv sync
uvv sync --json
uvv mcp
```

Every command accepts `--json` for structured machine output.
