"""Pure deterministic diff engine comparing two FullSnapshot records."""

from uvv_cli.kernel.moodle import DeadlineState, MoodleSnapshot, NotificationReadState
from uvv_cli.kernel.portal import BillStatus, GradeRow
from uvv_cli.kernel.sync import DiffCategory, DiffEvent, DiffSeverity, FullSnapshot


def _grade_key(row: GradeRow) -> str:
    return f"{row.period}|{row.class_code}|{row.subject}"


def _format_scores(row: GradeRow) -> str:
    parts = [f"{k}={v}" for k, v in row.scores if v and v != "-"]
    summary = ", ".join(parts) if parts else f"Final={row.final_grade or '-'}"
    return f"{summary} ({row.result})" if row.result else summary


def _diff_grades(previous: tuple[GradeRow, ...], current: tuple[GradeRow, ...]) -> list[DiffEvent]:
    prev_map = {_grade_key(row): row for row in previous}
    events: list[DiffEvent] = []

    for row in current:
        key = _grade_key(row)
        old = prev_map.get(key)
        if old is None:
            events.append(
                DiffEvent(
                    category=DiffCategory.GRADE,
                    severity=DiffSeverity.HIGH,
                    key=f"grade:{key}",
                    title=f"Nova nota: {row.subject}",
                    detail=_format_scores(row),
                )
            )
            continue

        if (
            old.scores != row.scores
            or old.final_grade != row.final_grade
            or old.result != row.result
        ):
            events.append(
                DiffEvent(
                    category=DiffCategory.GRADE,
                    severity=DiffSeverity.HIGH,
                    key=f"grade:{key}",
                    title=f"Nota atualizada: {row.subject}",
                    detail=f"{_format_scores(old)} -> {_format_scores(row)}",
                )
            )

        if old.absences != row.absences and row.absences is not None:
            events.append(
                DiffEvent(
                    category=DiffCategory.ABSENCE,
                    severity=DiffSeverity.HIGH,
                    key=f"absence:{key}",
                    title=f"Faltas atualizadas: {row.subject}",
                    detail=f"{old.absences or '0'} -> {row.absences}",
                )
            )

    return events


def _diff_messages(previous: FullSnapshot, current: FullSnapshot) -> list[DiffEvent]:
    prev_ids = {msg.message_id for msg in previous.portal.messages}
    events: list[DiffEvent] = []

    for msg in current.portal.messages:
        if msg.message_id not in prev_ids:
            detail = f"{msg.date_label} - {msg.title}" if msg.date_label else msg.title
            events.append(
                DiffEvent(
                    category=DiffCategory.MESSAGE,
                    severity=DiffSeverity.NORMAL,
                    key=f"message:{msg.message_id}",
                    title="Nova mensagem no portal",
                    detail=detail,
                )
            )

    return events


def _diff_posts(previous: FullSnapshot, current: FullSnapshot) -> list[DiffEvent]:
    prev_ids = {
        post.post_id for subject in previous.portal.home.subjects for post in subject.recent_posts
    }
    events: list[DiffEvent] = []

    for subject in current.portal.home.subjects:
        for post in subject.recent_posts:
            if post.post_id not in prev_ids:
                events.append(
                    DiffEvent(
                        category=DiffCategory.POST,
                        severity=DiffSeverity.NORMAL,
                        key=f"post:{post.post_id}",
                        title=f"Novo arquivo em {subject.name}",
                        detail=post.title,
                    )
                )

    return events


def _diff_finance(previous: FullSnapshot, current: FullSnapshot) -> list[DiffEvent]:
    prev_map = {item.key: item for item in previous.portal.finance}
    events: list[DiffEvent] = []

    for item in current.portal.finance:
        old = prev_map.get(item.key)
        urgent = item.status in (BillStatus.OPEN, BillStatus.OVERDUE)
        severity = DiffSeverity.HIGH if urgent else DiffSeverity.NORMAL

        if old is None:
            events.append(
                DiffEvent(
                    category=DiffCategory.FINANCE,
                    severity=severity,
                    key=f"finance:{item.key}",
                    title=f"Novo lançamento: {item.service} ({item.installment})",
                    detail=f"{item.amount_due} - venc. {item.due_date} ({item.status_label})",
                )
            )
            continue

        if old.status_label != item.status_label or old.amount_due != item.amount_due:
            detail = (
                f"{old.status_label} -> {item.status_label} "
                f"({item.amount_due}, venc. {item.due_date})"
            )
            events.append(
                DiffEvent(
                    category=DiffCategory.FINANCE,
                    severity=severity,
                    key=f"finance:{item.key}",
                    title=f"Financeiro atualizado: {item.service} ({item.installment})",
                    detail=detail,
                )
            )

    return events


def _diff_exams(previous: FullSnapshot, current: FullSnapshot) -> list[DiffEvent]:
    prev_map = {exam.exam_id: exam for exam in previous.portal.exams}
    events: list[DiffEvent] = []

    for exam in current.portal.exams:
        old = prev_map.get(exam.exam_id)
        if old is None:
            events.append(
                DiffEvent(
                    category=DiffCategory.EXAM,
                    severity=DiffSeverity.HIGH,
                    key=f"exam:{exam.exam_id}",
                    title=f"Prova agendada: {exam.subject}",
                    detail=f"{exam.date_label} - {exam.location}".strip(" -"),
                )
            )
        elif old.date_label != exam.date_label or old.result != exam.result:
            events.append(
                DiffEvent(
                    category=DiffCategory.EXAM,
                    severity=DiffSeverity.HIGH,
                    key=f"exam:{exam.exam_id}",
                    title=f"Prova atualizada: {exam.subject}",
                    detail=f"{exam.date_label} (resultado: {exam.result or '-'})",
                )
            )

    return events


def _diff_moodle(
    previous: MoodleSnapshot | None,
    current: MoodleSnapshot | None,
) -> list[DiffEvent]:
    if previous is None or current is None:
        return []

    events: list[DiffEvent] = []
    prev_events = {ev.event_id: ev for ev in previous.events}

    for ev in current.events:
        if ev.deadline_state is DeadlineState.CLOSED_COURSE:
            continue

        old = prev_events.get(ev.event_id)
        if old is None:
            prefix = (
                "Prazo vencido"
                if ev.deadline_state is DeadlineState.OVERDUE
                else "Nova atividade Moodle"
            )
            events.append(
                DiffEvent(
                    category=DiffCategory.MOODLE_EVENT,
                    severity=DiffSeverity.HIGH,
                    key=f"moodle_event:{ev.event_id}",
                    title=f"{prefix}: {ev.name}",
                    detail=f"{ev.course_name} - {ev.due_label}".strip(" -"),
                )
            )
        elif (
            old.deadline_state is DeadlineState.UPCOMING
            and ev.deadline_state is DeadlineState.OVERDUE
        ):
            events.append(
                DiffEvent(
                    category=DiffCategory.MOODLE_EVENT,
                    severity=DiffSeverity.HIGH,
                    key=f"moodle_event_overdue:{ev.event_id}",
                    title=f"Atividade vencida no Moodle: {ev.name}",
                    detail=f"{ev.course_name} - {ev.due_label}".strip(" -"),
                )
            )

    prev_grades = {row.course_name: row.grade for row in previous.grades}
    for row in current.grades:
        old_grade = prev_grades.get(row.course_name)
        if old_grade is not None and old_grade != row.grade and row.grade not in ("", "-"):
            events.append(
                DiffEvent(
                    category=DiffCategory.MOODLE_GRADE,
                    severity=DiffSeverity.HIGH,
                    key=f"moodle_grade:{row.course_name}",
                    title=f"Nota Moodle atualizada: {row.course_name}",
                    detail=f"{old_grade} -> {row.grade}",
                )
            )

    prev_notifs = {notif.notification_id for notif in previous.notifications}
    for notif in current.notifications:
        if (
            notif.notification_id not in prev_notifs
            and notif.read_state is NotificationReadState.UNREAD
        ):
            events.append(
                DiffEvent(
                    category=DiffCategory.MOODLE_NOTIFICATION,
                    severity=DiffSeverity.NORMAL,
                    key=f"moodle_notif:{notif.notification_id}",
                    title=f"Notificação Moodle: {notif.subject}",
                    detail=notif.time_label or notif.text[:140],
                )
            )

    return events


def compute_diffs(previous: FullSnapshot, current: FullSnapshot) -> tuple[DiffEvent, ...]:
    """Return every deterministic change detected between previous and current snapshots."""
    diffs: list[DiffEvent] = []
    diffs.extend(_diff_grades(previous.portal.grades, current.portal.grades))
    diffs.extend(_diff_messages(previous, current))
    diffs.extend(_diff_posts(previous, current))
    diffs.extend(_diff_finance(previous, current))
    diffs.extend(_diff_exams(previous, current))
    diffs.extend(_diff_moodle(previous.moodle, current.moodle))
    return tuple(diffs)
