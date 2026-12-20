"""Typer CLI entry point for uvv-cli."""

from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer

from uvv_cli.features.moodle import (
    fetch_moodle_course_content,
    fetch_moodle_courses,
    fetch_moodle_events,
    fetch_moodle_grades,
    fetch_moodle_notifications,
)
from uvv_cli.features.portal import (
    fetch_calendar,
    fetch_curriculum,
    fetch_exams,
    fetch_finance,
    fetch_grades,
    fetch_home,
    fetch_message_detail,
    fetch_messages,
    fetch_schedule,
)
from uvv_cli.features.sync import run_sync
from uvv_cli.front.formatters import (
    format_calendar,
    format_curriculum,
    format_download,
    format_exams,
    format_finance,
    format_grades,
    format_home,
    format_message_detail,
    format_messages,
    format_moodle_content,
    format_moodle_courses,
    format_moodle_events,
    format_moodle_grades,
    format_moodle_notifications,
    format_schedule,
    format_sync_outcome,
    to_json,
)
from uvv_cli.front.mcp import serve_mcp
from uvv_cli.kernel.env import Env
from uvv_cli.kernel.errors import (
    AppError,
    AuthError,
    ConfigError,
    MoodleUnavailableError,
    NetworkError,
    NotifyError,
    ParseError,
    StorageError,
    describe_error,
)
from uvv_cli.kernel.ids import MessageId, MoodleCourseId
from uvv_cli.kernel.sync import MoodleScope, NotifyMode, OutputFormat
from uvv_cli.wiring import build_production_session

app = typer.Typer(help="CLI and MCP server for the UVV Student Portal and Moodle AVA.")
moodle_app = typer.Typer(help="Commands for the UVV Moodle AVA (graduacao.ead.uvv.br).")
app.add_typer(moodle_app, name="moodle")

_ERROR_TYPES = (
    ConfigError,
    AuthError,
    NetworkError,
    ParseError,
    MoodleUnavailableError,
    StorageError,
    NotifyError,
)


def _output_format(as_json: bool) -> OutputFormat:
    return OutputFormat.JSON if as_json else OutputFormat.TEXT


def _emit[T](result: T | AppError, fmt: OutputFormat, render_text: Callable[[T], str]) -> None:
    if isinstance(result, _ERROR_TYPES):
        typer.echo(describe_error(result), err=True)
        raise typer.Exit(code=1)

    match fmt:
        case OutputFormat.JSON:
            typer.echo(to_json(result))
        case OutputFormat.TEXT:
            typer.echo(render_text(result))


def _with_env[T](
    config: Path | None,
    fn: Callable[[Env], T | AppError],
) -> T | AppError:
    session = build_production_session(config)
    if isinstance(session, ConfigError):
        return session

    try:
        return fn(session.env)
    finally:
        session.close()


JsonOpt = Annotated[bool, typer.Option("--json", help="Emit JSON output.")]
ConfigOpt = Annotated[Path | None, typer.Option("--config", help="Optional path to config.toml.")]


@app.command()
def courses(
    period: Annotated[str | None, typer.Option("--period", help="Semester such as 2026/2.")] = None,
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """List enrolled subjects, professors, Moodle links, and recent blog posts."""
    res = _with_env(config, lambda env: fetch_home(env, period=period))
    _emit(res, _output_format(as_json), format_home)


@app.command()
def grades(
    period: Annotated[str | None, typer.Option("--period", help="Semester such as 2026/2.")] = None,
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Show the Boletim grade and absence report."""
    res = _with_env(config, lambda env: fetch_grades(env, period=period))
    _emit(res, _output_format(as_json), format_grades)


@app.command()
def schedule(as_json: JsonOpt = False, config: ConfigOpt = None) -> None:
    """Show the class schedule and subject legend."""
    res = _with_env(config, fetch_schedule)
    _emit(res, _output_format(as_json), format_schedule)


@app.command()
def calendar(
    period: Annotated[str | None, typer.Option("--period", help="Semester such as 2026/2.")] = None,
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Show academic calendar events."""
    res = _with_env(config, lambda env: fetch_calendar(env, active_period=period))
    _emit(res, _output_format(as_json), format_calendar)


@app.command()
def messages(
    message_id: Annotated[
        str | None, typer.Option("--id", help="Read full body of a message id.")
    ] = None,
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """List institutional inbox messages or read one message in full."""
    fmt = _output_format(as_json)
    if message_id is not None:
        res = _with_env(config, lambda env: fetch_message_detail(env, MessageId(message_id)))
        _emit(res, fmt, format_message_detail)
        return

    res = _with_env(config, fetch_messages)
    _emit(res, fmt, format_messages)


@app.command()
def finance(as_json: JsonOpt = False, config: ConfigOpt = None) -> None:
    """Show financial ledger installments, amounts, due dates, and invoices."""
    res = _with_env(config, fetch_finance)
    _emit(res, _output_format(as_json), format_finance)


@app.command()
def history(as_json: JsonOpt = False, config: ConfigOpt = None) -> None:
    """Show full curriculum and transcript history."""
    res = _with_env(config, fetch_curriculum)
    _emit(res, _output_format(as_json), format_curriculum)


@app.command()
def exams(as_json: JsonOpt = False, config: ConfigOpt = None) -> None:
    """Show scheduled exams."""
    res = _with_env(config, fetch_exams)
    _emit(res, _output_format(as_json), format_exams)


@app.command()
def download(
    url: Annotated[str, typer.Argument(help="Portal or Moodle URL to download.")],
    output: Annotated[Path, typer.Option("-o", "--output", help="Destination file path.")],
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Download a file from the UVV portal or Moodle using the authenticated session."""
    res = _with_env(config, lambda env: env.download_file(url, str(output)))
    _emit(res, _output_format(as_json), format_download)


@app.command()
def sync(
    skip_moodle: Annotated[
        bool, typer.Option("--skip-moodle", help="Do not query Moodle AVA.")
    ] = False,
    no_notify: Annotated[
        bool, typer.Option("--no-notify", help="Do not send alerts for diffs.")
    ] = False,
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Sync portal + Moodle snapshot to disk, detect diffs, and send configured alerts."""
    moodle_scope = MoodleScope.SKIP if skip_moodle else MoodleScope.INCLUDE
    notify_mode = NotifyMode.SKIP if no_notify else NotifyMode.SEND
    res = _with_env(
        config,
        lambda env: run_sync(env, moodle_scope=moodle_scope, notify_mode=notify_mode),
    )
    _emit(res, _output_format(as_json), format_sync_outcome)


@moodle_app.command("courses")
def moodle_courses(
    classification: Annotated[
        str,
        typer.Option("--filter", help="Moodle timeline filter: inprogress, future, past, all."),
    ] = "inprogress",
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """List enrolled Moodle AVA courses."""
    res = _with_env(config, lambda env: fetch_moodle_courses(env, classification=classification))
    _emit(res, _output_format(as_json), format_moodle_courses)


@moodle_app.command("deadlines")
def moodle_deadlines(
    limit: Annotated[int, typer.Option("--limit", help="Maximum events to fetch.")] = 30,
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """List upcoming and overdue Moodle deadlines."""
    res = _with_env(config, lambda env: fetch_moodle_events(env, limit=limit))
    _emit(res, _output_format(as_json), format_moodle_events)


@moodle_app.command("course")
def moodle_course(
    course_id: Annotated[int, typer.Argument(help="Numeric Moodle course ID.")],
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """List sections, activities, and downloadable links for a Moodle course."""
    res = _with_env(
        config,
        lambda env: fetch_moodle_course_content(env, MoodleCourseId(course_id)),
    )
    _emit(res, _output_format(as_json), format_moodle_content)


@moodle_app.command("grades")
def moodle_grades(as_json: JsonOpt = False, config: ConfigOpt = None) -> None:
    """Show Moodle grade overview table."""
    res = _with_env(config, fetch_moodle_grades)
    _emit(res, _output_format(as_json), format_moodle_grades)


@moodle_app.command("notifications")
def moodle_notifications(
    limit: Annotated[int, typer.Option("--limit", help="Maximum notifications to fetch.")] = 20,
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Show Moodle popup notifications (teacher feedback, grade notices)."""
    res = _with_env(config, lambda env: fetch_moodle_notifications(env, limit=limit))
    _emit(res, _output_format(as_json), format_moodle_notifications)


@app.command()
def mcp(config: ConfigOpt = None) -> None:
    """Run the stdio MCP server for AI agents."""
    serve_mcp(config)
