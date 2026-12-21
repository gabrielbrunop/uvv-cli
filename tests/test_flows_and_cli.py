"""Integration tests for flows, snapshot round-trip, HTTP adapter, and MCP server."""

from pathlib import Path

import anyio
import httpx
from conftest import SAMPLE_HOME_HTML, make_fake_env

from uvv_cli.features.sync import run_sync
from uvv_cli.front.mcp import build_mcp_server
from uvv_cli.kernel.errors import AuthError
from uvv_cli.kernel.ids import MoodleToken
from uvv_cli.kernel.moodle import DeadlineState, MoodleSession
from uvv_cli.kernel.sync import (
    Credentials,
    DiffCategory,
    DiffEvent,
    DiffSeverity,
    MoodleScope,
    NotifyMode,
    NotifyTarget,
    SyncOutcome,
)
from uvv_cli.platform.http import build_http_adapters
from uvv_cli.platform.notify import dispatch_alerts
from uvv_cli.platform.storage import read_snapshot_file


def test_sync_flow_persists_and_is_idempotent(tmp_path: Path) -> None:
    sent: list[tuple[DiffEvent, ...]] = []
    env = make_fake_env(tmp_path, sent_alerts=sent)

    first = run_sync(env, moodle_scope=MoodleScope.INCLUDE, notify_mode=NotifyMode.SEND)
    assert isinstance(first, SyncOutcome)
    assert first.diffs == ()
    assert first.notified_count == 0
    assert (tmp_path / "snapshot.json").exists()
    assert any(item.service == "RSemestralidade_2027/1" for item in first.snapshot.portal.finance)
    assert "01/12" in first.snapshot.portal.messages[0].body_text
    assert first.snapshot.moodle is not None
    assert first.snapshot.moodle.events[0].deadline_state is DeadlineState.CLOSED_COURSE
    assert len(first.snapshot.moodle.notifications) == 1

    reloaded = read_snapshot_file(tmp_path / "snapshot.json")
    assert reloaded == first.snapshot

    second = run_sync(env, moodle_scope=MoodleScope.INCLUDE, notify_mode=NotifyMode.SEND)
    assert isinstance(second, SyncOutcome)
    assert second.diffs == ()
    assert sent == []


def test_http_adapter_login_and_moodle_sso_with_mock_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/" and request.method == "GET":
            return httpx.Response(200, text='<form class="form-login portal-login-form"></form>')
        if request.url.path == "/" and request.method == "POST":
            return httpx.Response(200, text=SAMPLE_HOME_HTML)
        if request.url.path == "/AcessoMoodle/GetToken/":
            return httpx.Response(200, text='"SSO_TOKEN_ABC"')
        if str(request.url).startswith("https://moodle.example/login/index.php"):
            return httpx.Response(
                200,
                text='<div data-userid="777"></div><script>M.cfg={"sesskey":"SK123"};</script>',
            )
        if request.url.path == "/lib/ajax/service.php":
            return httpx.Response(200, json=[{"error": False, "data": {"courses": []}}])
        return httpx.Response(404, text="not found")

    http = build_http_adapters(
        portal_base="https://portal.example",
        moodle_base="https://moodle.example",
        credentials=Credentials(matricula="12345", password="secret"),
        transport=httpx.MockTransport(handler),
    )
    try:
        session = http.moodle_establish(MoodleToken("T1"), "https://moodle.example/login/index.php")
        assert isinstance(session, MoodleSession)
        assert session == MoodleSession(sesskey="SK123", user_id=777)
        data = http.moodle_ajax(session.sesskey, "core_course_test", {})
        assert data == {"courses": []}
    finally:
        http.close()


def test_http_adapter_rejects_bad_credentials() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        _ = request
        return httpx.Response(200, text='<form class="form-login portal-login-form"></form>')

    http = build_http_adapters(
        portal_base="https://portal.example",
        moodle_base="https://moodle.example",
        credentials=Credentials(matricula="bad", password="wrong"),
        transport=httpx.MockTransport(handler),
    )
    try:
        res = http.portal_get("/Aluno/MinhasTurmas/", None)
        assert isinstance(res, AuthError)
    finally:
        http.close()


def test_notify_adapter_dispatches_to_ntfy_and_webhook() -> None:
    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        return httpx.Response(200, text="ok")

    events = (
        DiffEvent(
            category=DiffCategory.GRADE,
            severity=DiffSeverity.HIGH,
            key="grade:1",
            title="Nova nota",
            detail="AV1=9,00",
        ),
    )
    count = dispatch_alerts(
        NotifyTarget(ntfy_url="https://ntfy.example/topic", webhook_url="https://hook.example/uvv"),
        events,
        transport=httpx.MockTransport(handler),
    )
    assert count == 2
    assert seen_urls == ["https://ntfy.example/topic", "https://hook.example/uvv"]


def test_mcp_server_registers_and_runs_tools(tmp_path: Path) -> None:
    env = make_fake_env(tmp_path)
    server = build_mcp_server(env)

    async def check() -> None:
        tools = await server.list_tools()
        names = {t.name for t in tools}
        assert "uvv_courses" in names
        assert "uvv_grades" in names
        assert "uvv_moodle_deadlines" in names
        assert "uvv_moodle_activity" in names
        assert "uvv_moodle_review" in names
        assert "uvv_moodle_book" in names
        assert "uvv_sync" in names
        assert "uvv_cached_snapshot" in names

        result = await server.call_tool("uvv_grades", {})
        rendered = str(result)
        assert "Algoritmos" in rendered
        assert "8,50" in rendered

    anyio.run(check)
