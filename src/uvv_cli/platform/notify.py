"""Notification delivery adapter for ntfy and generic JSON webhooks."""

import httpx
import msgspec

from uvv_cli.kernel.errors import NotifyError
from uvv_cli.kernel.sync import DiffEvent, DiffSeverity, NotifyTarget

_ENCODER = msgspec.json.Encoder()


def _format_ntfy_body(events: tuple[DiffEvent, ...]) -> tuple[str, str, str]:
    has_high = any(event.severity is DiffSeverity.HIGH for event in events)
    priority = "high" if has_high else "default"

    if len(events) == 1:
        ev = events[0]
        return f"UVV: {ev.title}", ev.detail, priority

    title = f"UVV: {len(events)} novidades no portal"
    lines = [f"- [{ev.category.value}] {ev.title}: {ev.detail}" for ev in events[:12]]
    if len(events) > 12:
        lines.append(f"... e mais {len(events) - 12} alterações.")

    return title, "\n".join(lines), priority


def dispatch_alerts(
    target: NotifyTarget,
    events: tuple[DiffEvent, ...],
    transport: httpx.BaseTransport | None = None,
) -> int | NotifyError:
    """Send detected change events to configured ntfy and/or webhook endpoints."""
    if not events:
        return 0

    sent = 0
    with httpx.Client(timeout=15.0, transport=transport) as client:
        if target.ntfy_url:
            title, body, priority = _format_ntfy_body(events)
            try:
                resp = client.post(
                    target.ntfy_url,
                    content=body.encode("utf-8"),
                    headers={
                        "Title": title,
                        "Priority": priority,
                        "Tags": "mortar_board",
                    },
                )
            except httpx.HTTPError as exc:
                return NotifyError(target=target.ntfy_url, message=str(exc))

            if resp.status_code >= 400:
                return NotifyError(
                    target=target.ntfy_url,
                    message=f"ntfy returned HTTP {resp.status_code}.",
                )
            sent += 1

        if target.webhook_url:
            payload = _ENCODER.encode({"events": events})
            try:
                resp = client.post(
                    target.webhook_url,
                    content=payload,
                    headers={"Content-Type": "application/json"},
                )
            except httpx.HTTPError as exc:
                return NotifyError(target=target.webhook_url, message=str(exc))

            if resp.status_code >= 400:
                return NotifyError(
                    target=target.webhook_url,
                    message=f"Webhook returned HTTP {resp.status_code}.",
                )
            sent += 1

    return sent
