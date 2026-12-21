"""Typer CLI entry point for uvv-cli."""

from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer

from uvv_cli.features.moodle import (
    fetch_moodle_activity,
    fetch_moodle_book,
    fetch_moodle_course_content,
    fetch_moodle_courses,
    fetch_moodle_events,
    fetch_moodle_grades,
    fetch_moodle_notifications,
    fetch_moodle_quiz_review,
)
from uvv_cli.features.portal import (
    book_exam,
    cancel_exam,
    fetch_calendar,
    fetch_curriculum,
    fetch_exam_overview,
    fetch_exam_slots,
    fetch_exams,
    fetch_finance,
    fetch_grades,
    fetch_home,
    fetch_message_detail,
    fetch_messages,
    fetch_payment_details,
    fetch_pix,
    fetch_schedule,
)
from uvv_cli.features.sync import run_sync
from uvv_cli.front.formatters import (
    format_calendar,
    format_curriculum,
    format_download,
    format_exam_action,
    format_exam_overview,
    format_exam_slots,
    format_exams,
    format_finance,
    format_grades,
    format_home,
    format_message_detail,
    format_messages,
    format_moodle_activity,
    format_moodle_book,
    format_moodle_content,
    format_moodle_courses,
    format_moodle_events,
    format_moodle_grades,
    format_moodle_notifications,
    format_moodle_quiz_review,
    format_payment_details,
    format_pix,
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
from uvv_cli.kernel.ids import ExamId, MessageId, MoodleCourseId
from uvv_cli.kernel.portal import PixMode
from uvv_cli.kernel.sync import MoodleScope, NotifyMode, OutputFormat
from uvv_cli.wiring import build_production_session

app = typer.Typer(help="CLI and MCP server for the UVV Student Portal and Moodle AVA.")
moodle_app = typer.Typer(help="Commands for the UVV Moodle AVA (graduacao.ead.uvv.br).")
exams_app = typer.Typer(help="List, inspect slots, book, and cancel UVV exams.")
app.add_typer(moodle_app, name="moodle")
app.add_typer(exams_app, name="exams")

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
    """Show financial ledger installments, amounts, due dates, boletos, and invoices."""
    res = _with_env(config, fetch_finance)
    _emit(res, _output_format(as_json), format_finance)


@app.command()
def pix(
    boleto: Annotated[
        str | None,
        typer.Argument(help="Boleto URL or token (defaults to first open installment)."),
    ] = None,
    recreate: Annotated[
        bool,
        typer.Option("--recreate", help="Force regenerating a new PIX charge."),
    ] = False,
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Generate or fetch a PIX Copia e Cola charge for an open installment."""
    mode = PixMode.RECREATE if recreate else PixMode.REUSE
    res = _with_env(config, lambda env: fetch_pix(env, boleto_url_or_token=boleto, mode=mode))
    _emit(res, _output_format(as_json), format_pix)


@app.command()
def pay(
    boleto: Annotated[
        str | None,
        typer.Argument(help="Boleto URL or token (defaults to first open installment)."),
    ] = None,
    recreate_pix: Annotated[
        bool,
        typer.Option("--recreate-pix", help="Force regenerating a new PIX charge."),
    ] = False,
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Show updated payable amount, PIX Copia e Cola (if enabled), and boleto digitable line."""
    mode = PixMode.RECREATE if recreate_pix else PixMode.REUSE
    res = _with_env(
        config,
        lambda env: fetch_payment_details(env, boleto_url_or_token=boleto, pix_mode=mode),
    )
    _emit(res, _output_format(as_json), format_payment_details)


@app.command()
def history(as_json: JsonOpt = False, config: ConfigOpt = None) -> None:
    """Show full curriculum and transcript history."""
    res = _with_env(config, fetch_curriculum)
    _emit(res, _output_format(as_json), format_curriculum)


@exams_app.callback(invoke_without_command=True)
def exams_default(
    ctx: typer.Context,
    period: Annotated[str | None, typer.Option("--period", help="Semester such as 2026/2.")] = None,
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Show scheduled exams when called without a subcommand."""
    if ctx.invoked_subcommand is not None:
        return
    res = _with_env(config, lambda env: fetch_exams(env, period=period))
    _emit(res, _output_format(as_json), format_exams)


@exams_app.command("overview")
def exams_overview(
    period: Annotated[str | None, typer.Option("--period", help="Semester such as 2026/2.")] = None,
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Show exam-eligible subjects (with offer IDs) and current bookings."""
    res = _with_env(config, lambda env: fetch_exam_overview(env, period=period))
    _emit(res, _output_format(as_json), format_exam_overview)


@exams_app.command("slots")
def exams_slots(
    subject_offer_id: Annotated[
        int, typer.Argument(help="IdDisciplinasOferta from exams overview.")
    ],
    polo_id: Annotated[int | None, typer.Option("--polo", help="Optional campus/polo ID.")] = None,
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """List available exam date/time slots and seat counts for a subject."""
    res = _with_env(
        config,
        lambda env: fetch_exam_slots(env, subject_offer_id=subject_offer_id, polo_id=polo_id),
    )
    _emit(res, _output_format(as_json), format_exam_slots)


@exams_app.command("book")
def exams_book(
    subject_offer_id: Annotated[
        int, typer.Argument(help="IdDisciplinasOferta from exams overview.")
    ],
    slot_key: Annotated[str, typer.Argument(help="Slot key returned by `uvv exams slots`.")],
    *,
    period: Annotated[str | None, typer.Option("--period", help="Semester such as 2026/2.")] = None,
    reschedule_id: Annotated[
        int,
        typer.Option("--reschedule-id", help="Existing booking ID when rescheduling."),
    ] = 0,
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Book or reschedule an exam slot."""
    res = _with_env(
        config,
        lambda env: book_exam(
            env,
            subject_offer_id=subject_offer_id,
            slot_key=slot_key,
            period=period,
            existing_booking_id=reschedule_id,
        ),
    )
    _emit(res, _output_format(as_json), format_exam_action)


@exams_app.command("cancel")
def exams_cancel(
    exam_id: Annotated[str, typer.Argument(help="IdAgendamentoProva to cancel.")],
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Cancel an existing exam booking."""
    res = _with_env(config, lambda env: cancel_exam(env, ExamId(exam_id)))
    _emit(res, _output_format(as_json), format_exam_action)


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


@moodle_app.command("activity")
def moodle_activity(
    url: Annotated[
        str,
        typer.Argument(help="Moodle activity URL or path (e.g. /mod/assign/view.php?id=...)."),
    ],
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Read full instructions, attachments, status, and feedback of a Moodle activity."""
    res = _with_env(config, lambda env: fetch_moodle_activity(env, url))
    _emit(res, _output_format(as_json), format_moodle_activity)


@moodle_app.command("review")
def moodle_review(
    url: Annotated[
        str,
        typer.Argument(help="Finished Moodle quiz review URL (/mod/quiz/review.php?attempt=...)."),
    ],
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Read questions, answers, and professor feedback from a finished Moodle quiz attempt."""
    res = _with_env(config, lambda env: fetch_moodle_quiz_review(env, url))
    _emit(res, _output_format(as_json), format_moodle_quiz_review)


@moodle_app.command("book")
def moodle_book(
    url_or_id: Annotated[
        str,
        typer.Argument(help="Moodle book URL (/mod/book/view.php?id=...) or numeric module ID."),
    ],
    as_json: JsonOpt = False,
    config: ConfigOpt = None,
) -> None:
    """Export all chapters of a Moodle course book (apostila) as clean Markdown."""
    res = _with_env(config, lambda env: fetch_moodle_book(env, url_or_id))
    _emit(res, _output_format(as_json), format_moodle_book)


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
