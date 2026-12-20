"""Stdio MCP server exposing UVV portal and Moodle tools to AI agents."""

from collections.abc import Callable
from functools import partial
from pathlib import Path

import anyio.to_thread
from mcp.server.mcpserver import MCPServer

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
from uvv_cli.kernel.sync import MissingSnapshot, MoodleScope, NotifyMode
from uvv_cli.wiring import build_production_session

INSTRUCTIONS = (
    "Access the UVV Student Portal (Hercules/Phidelis) and Moodle AVA (graduacao.ead.uvv.br): "
    "read subjects, grades, schedules, calendar events, messages, financial installments, "
    "curriculum history, scheduled exams, Moodle courses, deadlines, materials, and run sync."
)

_ERROR_TYPES = (
    ConfigError,
    AuthError,
    NetworkError,
    ParseError,
    MoodleUnavailableError,
    StorageError,
    NotifyError,
)


def _render_result[T](result: T | AppError, render: Callable[[T], str]) -> str:
    if isinstance(result, _ERROR_TYPES):
        return describe_error(result)
    return render(result)


def _cached_snapshot_text(env: Env) -> str:
    res = env.read_snapshot()
    match res:
        case MissingSnapshot():
            return "No cached snapshot exists yet. Call uvv_sync first."
        case StorageError():
            return describe_error(res)
        case _:
            return to_json(res)


def build_mcp_server(env: Env) -> MCPServer:
    """Create the MCPServer registered with all UVV portal and Moodle tools."""
    server = MCPServer("uvv", instructions=INSTRUCTIONS)

    async def uvv_courses(period: str | None = None) -> str:
        return await anyio.to_thread.run_sync(
            partial(lambda: _render_result(fetch_home(env, period=period), format_home))
        )

    async def uvv_grades(period: str | None = None) -> str:
        return await anyio.to_thread.run_sync(
            partial(lambda: _render_result(fetch_grades(env, period=period), format_grades))
        )

    async def uvv_schedule() -> str:
        return await anyio.to_thread.run_sync(
            partial(lambda: _render_result(fetch_schedule(env), format_schedule))
        )

    async def uvv_calendar(period: str | None = None) -> str:
        return await anyio.to_thread.run_sync(
            partial(
                lambda: _render_result(fetch_calendar(env, active_period=period), format_calendar)
            )
        )

    async def uvv_messages() -> str:
        return await anyio.to_thread.run_sync(
            partial(lambda: _render_result(fetch_messages(env), format_messages))
        )

    async def uvv_message_read(message_id: str) -> str:
        return await anyio.to_thread.run_sync(
            partial(
                lambda: _render_result(
                    fetch_message_detail(env, MessageId(message_id)),
                    format_message_detail,
                )
            )
        )

    async def uvv_finance() -> str:
        return await anyio.to_thread.run_sync(
            partial(lambda: _render_result(fetch_finance(env), format_finance))
        )

    async def uvv_history() -> str:
        return await anyio.to_thread.run_sync(
            partial(lambda: _render_result(fetch_curriculum(env), format_curriculum))
        )

    async def uvv_exams() -> str:
        return await anyio.to_thread.run_sync(
            partial(lambda: _render_result(fetch_exams(env), format_exams))
        )

    async def uvv_moodle_courses(classification: str = "inprogress") -> str:
        return await anyio.to_thread.run_sync(
            partial(
                lambda: _render_result(
                    fetch_moodle_courses(env, classification=classification),
                    format_moodle_courses,
                )
            )
        )

    async def uvv_moodle_deadlines(limit: int = 30) -> str:
        return await anyio.to_thread.run_sync(
            partial(
                lambda: _render_result(fetch_moodle_events(env, limit=limit), format_moodle_events)
            )
        )

    async def uvv_moodle_course(course_id: int) -> str:
        return await anyio.to_thread.run_sync(
            partial(
                lambda: _render_result(
                    fetch_moodle_course_content(env, MoodleCourseId(course_id)),
                    format_moodle_content,
                )
            )
        )

    async def uvv_moodle_grades() -> str:
        return await anyio.to_thread.run_sync(
            partial(lambda: _render_result(fetch_moodle_grades(env), format_moodle_grades))
        )

    async def uvv_moodle_notifications(limit: int = 20) -> str:
        return await anyio.to_thread.run_sync(
            partial(
                lambda: _render_result(
                    fetch_moodle_notifications(env, limit=limit),
                    format_moodle_notifications,
                )
            )
        )

    async def uvv_download(url: str, output_path: str) -> str:
        return await anyio.to_thread.run_sync(
            partial(lambda: _render_result(env.download_file(url, output_path), format_download))
        )

    async def uvv_sync(skip_moodle: bool = False, no_notify: bool = False) -> str:
        moodle_scope = MoodleScope.SKIP if skip_moodle else MoodleScope.INCLUDE
        notify_mode = NotifyMode.SKIP if no_notify else NotifyMode.SEND
        return await anyio.to_thread.run_sync(
            partial(
                lambda: _render_result(
                    run_sync(env, moodle_scope=moodle_scope, notify_mode=notify_mode),
                    format_sync_outcome,
                )
            )
        )

    async def uvv_cached_snapshot() -> str:
        return await anyio.to_thread.run_sync(partial(_cached_snapshot_text, env))

    server.add_tool(
        uvv_courses,
        name="uvv_courses",
        description="List enrolled UVV subjects, professors, Moodle links, and recent blog posts.",
    )
    server.add_tool(
        uvv_grades,
        name="uvv_grades",
        description="Fetch UVV Boletim grades, averages, absences, and results.",
    )
    server.add_tool(
        uvv_schedule,
        name="uvv_schedule",
        description="Fetch UVV class schedule and subject abbreviation legend.",
    )
    server.add_tool(
        uvv_calendar,
        name="uvv_calendar",
        description="Fetch UVV academic calendar events for a semester.",
    )
    server.add_tool(
        uvv_messages,
        name="uvv_messages",
        description="List institutional messages from the UVV portal inbox.",
    )
    server.add_tool(
        uvv_message_read,
        name="uvv_message_read",
        description="Read the full text of a specific UVV portal message by message_id.",
    )
    server.add_tool(
        uvv_finance,
        name="uvv_finance",
        description=(
            "Fetch UVV financial installments, due dates, amounts, statuses, and invoice links."
        ),
    )
    server.add_tool(
        uvv_history,
        name="uvv_history",
        description="Fetch full UVV curriculum and transcript history across all terms.",
    )
    server.add_tool(
        uvv_exams,
        name="uvv_exams",
        description="Fetch scheduled UVV exams and results.",
    )
    server.add_tool(
        uvv_moodle_courses,
        name="uvv_moodle_courses",
        description="List enrolled Moodle AVA courses (inprogress, future, past, or all).",
    )
    server.add_tool(
        uvv_moodle_deadlines,
        name="uvv_moodle_deadlines",
        description="Fetch upcoming and overdue Moodle AVA assignment/quiz deadlines.",
    )
    server.add_tool(
        uvv_moodle_course,
        name="uvv_moodle_course",
        description=(
            "List sections, activities, assignments, and material URLs of a Moodle course by ID."
        ),
    )
    server.add_tool(
        uvv_moodle_grades,
        name="uvv_moodle_grades",
        description="Fetch Moodle AVA overview grades per course.",
    )
    server.add_tool(
        uvv_moodle_notifications,
        name="uvv_moodle_notifications",
        description="Fetch Moodle AVA popup notifications (teacher feedback and grade notices).",
    )
    server.add_tool(
        uvv_download,
        name="uvv_download",
        description="Download an authenticated UVV portal or Moodle file URL to a local path.",
    )
    server.add_tool(
        uvv_sync,
        name="uvv_sync",
        description=(
            "Run a full UVV portal + Moodle sync, update snapshot, and report detected diffs."
        ),
    )
    server.add_tool(
        uvv_cached_snapshot,
        name="uvv_cached_snapshot",
        description=(
            "Read the last locally cached UVV sync snapshot JSON without hitting the network."
        ),
    )

    return server


def serve_mcp(config_path: Path | None = None) -> None:
    """Start the stdio MCP server for an agent session."""
    session = build_production_session(config_path)
    if isinstance(session, ConfigError):
        server = MCPServer("uvv", instructions=f"uvv-cli is not configured: {session.message}")
        server.run("stdio")
        return

    try:
        build_mcp_server(session.env).run("stdio")
    finally:
        session.close()
