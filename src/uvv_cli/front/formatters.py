"""Plain-text and JSON formatters shared by the CLI and MCP tools."""

import msgspec

from uvv_cli.kernel.moodle import (
    MoodleActionEvent,
    MoodleActivityDetail,
    MoodleBook,
    MoodleCourse,
    MoodleCourseContent,
    MoodleGradeRow,
    MoodleNotification,
    MoodleQuizReview,
    SelectionState,
)
from uvv_cli.kernel.portal import (
    CalendarEvent,
    CurriculumEntry,
    ExamActionOutcome,
    ExamBooking,
    ExamScheduleOverview,
    ExamSlot,
    FinancialItem,
    GradeRow,
    MessageDetail,
    MessageSummary,
    PaymentDetails,
    PixCharge,
    PortalHome,
    Schedule,
)
from uvv_cli.kernel.sync import DownloadedFile, SyncOutcome

_ENCODER = msgspec.json.Encoder()


def to_json(value: object) -> str:
    """Serialize any domain record or tuple to indented UTF-8 JSON."""
    return msgspec.json.format(_ENCODER.encode(value), indent=2).decode("utf-8")


def format_home(home: PortalHome) -> str:
    """Format MinhasTurmas subjects, period, and recent blog posts as plain text."""
    lines = [f"Periodo: {home.active_period or '-'}"]
    if home.enrollments:
        enr = ", ".join(f"{e.course_name} ({e.enrollment_id})" for e in home.enrollments)
        lines.append(f"Matriculas: {enr}")

    lines.append("")
    if not home.subjects:
        lines.append("Nenhuma disciplina encontrada.")
        return "\n".join(lines)

    for subj in home.subjects:
        prof = f" | Prof: {subj.professor}" if subj.professor else ""
        moodle = " [Moodle]" if subj.moodle_token else ""
        lines.append(f"- {subj.code} - {subj.name} ({subj.modality.value}){prof}{moodle}")
        for post in subj.recent_posts:
            date = f"[{post.published_at}] " if post.published_at else ""
            lines.append(f"    * {date}{post.title} ({post.url})")

    return "\n".join(lines)


def format_grades(grades: tuple[GradeRow, ...]) -> str:
    """Format Boletim grade rows as plain text."""
    if not grades:
        return "Nenhuma nota encontrada no boletim."

    lines: list[str] = []
    for row in grades:
        scores = ", ".join(f"{k}: {v}" for k, v in row.scores)
        absences = f" | Faltas: {row.absences}" if row.absences is not None else ""
        lines.append(f"- [{row.period}] {row.subject} ({row.class_code}) -> {row.result or '-'}")
        lines.append(f"    {scores}{absences}")

    return "\n".join(lines)


def format_schedule(schedule: Schedule) -> str:
    """Format QuadroDeHorarios legend and timetable slots as plain text."""
    lines = [f"Quadro de Horarios ({schedule.period or '-'})"]

    if schedule.legend:
        lines.append("")
        lines.append("Legenda:")
        for item in schedule.legend:
            lines.append(f"- {item.code}: {item.subject_name}")

    if schedule.slots:
        lines.append("")
        lines.append("Horarios:")
        for slot in schedule.slots:
            loc = f" @ {slot.location}" if slot.location else ""
            lines.append(f"- {slot.day} {slot.time_range}: {slot.subject_name}{loc}")
    else:
        lines.append("")
        lines.append("Nenhum horario presencial cadastrado na grade.")

    return "\n".join(lines)


def format_calendar(events: tuple[CalendarEvent, ...]) -> str:
    """Format academic calendar events as plain text."""
    if not events:
        return "Nenhum evento no calendario para o periodo."

    return "\n".join(
        f"- [{ev.start}] {ev.title}" + (f" ({ev.category})" if ev.category else "") for ev in events
    )


def format_messages(messages: tuple[MessageSummary, ...]) -> str:
    """Format institutional inbox messages as plain text."""
    if not messages:
        return "Nenhuma mensagem no portal."

    return "\n".join(
        f"- [{msg.read_state.value}] ({msg.date_label}) {msg.title} [id={msg.message_id}]"
        for msg in messages
    )


def format_message_detail(detail: MessageDetail) -> str:
    """Format a full institutional message body as plain text."""
    header = f"{detail.title} ({detail.date_label})" if detail.date_label else detail.title
    return f"{header}\n\n{detail.body_text}"


def format_finance(items: tuple[FinancialItem, ...]) -> str:
    """Format financial installments and status as plain text."""
    if not items:
        return "Nenhum lancamento financeiro encontrado."

    lines: list[str] = []
    for item in items:
        boleto = f" | Boleto: {item.boleto_url}" if item.boleto_url else ""
        nf = f" | NF: {item.invoice_url}" if item.invoice_url else ""
        lines.append(
            f"- {item.service} parcela {item.installment} | venc. {item.due_date} "
            f"| pagar: {item.amount_due} | pago: {item.amount_paid} "
            f"| {item.status_label}{boleto}{nf}"
        )

    return "\n".join(lines)


def format_curriculum(entries: tuple[CurriculumEntry, ...]) -> str:
    """Format curriculum/transcript rows grouped by term."""
    if not entries:
        return "Nenhum registro encontrado no historico."

    lines: list[str] = []
    current_group = ""
    for entry in entries:
        if entry.term_group != current_group:
            if lines:
                lines.append("")
            current_group = entry.term_group
            lines.append(f"## {current_group}")

        lines.append(
            f"- {entry.subject} ({entry.workload}) | {entry.year_semester} "
            f"| media: {entry.final_grade} | {entry.status}"
        )

    return "\n".join(lines)


def format_exams(exams: tuple[ExamBooking, ...]) -> str:
    """Format scheduled exams as plain text."""
    if not exams:
        return "Nenhuma prova agendada."

    return "\n".join(
        f"- [id={exam.exam_id}] {exam.subject} ({exam.exam_type}) | {exam.date_label} "
        f"| {exam.location} | {exam.result or '-'}"
        for exam in exams
    )


def format_exam_overview(overview: ExamScheduleOverview) -> str:
    """Format exam-eligible subjects and current student bookings."""
    header = (
        f"Agendamento de Provas ({overview.period or '-'}) "
        f"| Polo padrao: {overview.default_polo_id}"
    )
    lines = [header]
    lines.append("")
    lines.append("Disciplinas elegiveis:")
    if not overview.subjects:
        lines.append("  (nenhuma disciplina)")
    else:
        for subj in overview.subjects:
            lines.append(
                f"- [offer_id={subj.subject_offer_id}] {subj.code} - {subj.name} "
                f"({subj.class_code}) | {subj.professor}"
            )

    lines.append("")
    lines.append("Agendamentos atuais:")
    lines.append(format_exams(overview.bookings))
    return "\n".join(lines)


def format_exam_slots(slots: tuple[ExamSlot, ...]) -> str:
    """Format bookable exam slots returned by GetCalendario3."""
    if not slots:
        return "Nenhum horario disponivel para agendamento."

    return "\n".join(
        f"- [{slot.availability.value}/{slot.exam_kind.value}] {slot.date_formatted} "
        f"{slot.start_time}-{slot.end_time} | {slot.unit_name} ({slot.location}) "
        f"| vagas: {slot.seats_available} | key={slot.slot_key}"
        for slot in slots
    )


def format_exam_action(outcome: ExamActionOutcome) -> str:
    """Format a completed exam booking or cancellation result."""
    return f"[{outcome.action.value}] {outcome.message}"


def format_pix(pix: PixCharge) -> str:
    """Format a PIX charge payload."""
    lines: list[str] = []
    if pix.amount:
        lines.append(f"Valor: {pix.amount}")
    if pix.expires_at:
        lines.append(f"Expira em: {pix.expires_at}")
    if pix.copy_paste:
        lines.append(f"PIX Copia e Cola:\n{pix.copy_paste}")
    if pix.qr_url:
        lines.append(f"QR Code URL: {pix.qr_url}")
    if pix.message:
        lines.append(f"Mensagem: {pix.message}")
    return "\n".join(lines) if lines else "PIX gerado sem dados adicionais."


def format_payment_details(details: PaymentDetails) -> str:
    """Format recalculated amount, PIX payload (if available), and boleto barcode."""
    lines = [f"Boleto token: {details.boleto_token}"]
    if details.calculation is not None:
        lines.append(f"Valor a pagar: R$ {details.calculation.formatted_amount}")

    if details.pix is not None:
        lines.append("")
        lines.append(format_pix(details.pix))
    elif details.pix_unavailable_reason:
        lines.append(f"PIX indisponivel: {details.pix_unavailable_reason}")

    if details.barcode is not None:
        lines.append("")
        lines.append(f"Linha digitavel: {details.barcode.formatted}")
        lines.append(f"Somente digitos: {details.barcode.digits}")

    return "\n".join(lines)


def format_moodle_courses(courses: tuple[MoodleCourse, ...]) -> str:
    """Format enrolled Moodle courses as plain text."""
    if not courses:
        return "Nenhum curso encontrado no Moodle."

    lines: list[str] = []
    for course in courses:
        prog = f" ({course.progress:.0f}%)" if course.progress is not None else ""
        lines.append(f"- [{course.course_id}] {course.fullname}{prog} -> {course.view_url}")
    return "\n".join(lines)


def format_moodle_events(events: tuple[MoodleActionEvent, ...]) -> str:
    """Format Moodle upcoming and overdue deadlines as plain text."""
    if not events:
        return "Nenhuma atividade pendente no Moodle."

    return "\n".join(
        f"- [{ev.deadline_state.value}] {ev.name} | {ev.course_name} | {ev.due_label} | {ev.url}"
        for ev in events
    )


def format_moodle_content(content: MoodleCourseContent) -> str:
    """Format sections and activities of a single Moodle course."""
    lines = [f"{content.title} (id={content.course_id})"]
    for section in content.sections:
        lines.append("")
        lines.append(f"## {section.title}")
        if not section.activities:
            lines.append("  (sem atividades)")
            continue
        for act in section.activities:
            lines.append(f"  - [{act.kind}] {act.name} -> {act.url}")
    return "\n".join(lines)


def format_moodle_activity(detail: MoodleActivityDetail) -> str:
    """Format a Moodle activity's instructions, attachments, status, and feedback."""
    lines = [f"[{detail.kind}] {detail.title}", f"URL: {detail.url}"]

    if detail.dates:
        lines.append("")
        lines.extend(f"- {d}" for d in detail.dates)

    if detail.body_markdown:
        lines.append("")
        lines.append("## Enunciado / Conteúdo")
        lines.append(detail.body_markdown)

    if detail.quiz_info:
        lines.append("")
        lines.append("## Regras / Tentativas")
        lines.extend(f"- {item}" for item in detail.quiz_info)

    if detail.status_rows:
        lines.append("")
        lines.append("## Envio e Avaliação")
        lines.extend(f"- **{label}:** {value}" for label, value in detail.status_rows)

    if detail.attachments:
        lines.append("")
        lines.append("## Arquivos")
        lines.extend(f"- [{att.area}] {att.name} -> {att.url}" for att in detail.attachments)

    return "\n".join(lines)


def format_moodle_quiz_review(review: MoodleQuizReview) -> str:
    """Format a completed Moodle quiz review for studying questions and feedback."""
    lines = [f"# {review.title}", f"URL: {review.url}"]

    if review.summary_rows:
        lines.append("")
        lines.extend(f"- **{label}:** {value}" for label, value in review.summary_rows)

    for q in review.questions:
        header_meta = " | ".join(part for part in (q.state, q.grade) if part)
        lines.append("")
        lines.append(f"## {q.number}" + (f" ({header_meta})" if header_meta else ""))
        if q.prompt_markdown:
            lines.append(q.prompt_markdown)
        if q.image_urls:
            lines.extend(f"![imagem]({img})" for img in q.image_urls)
        if q.choices:
            lines.append("")
            for ch in q.choices:
                mark = "[x]" if ch.selection is SelectionState.SELECTED else "[ ]"
                suffix = f" ({ch.verdict})" if ch.verdict else ""
                lines.append(f"- {mark} {ch.text}{suffix}")
        if q.feedback_markdown:
            lines.append("")
            lines.append(f"> {q.feedback_markdown}")

    return "\n".join(lines)


def format_moodle_book(book: MoodleBook) -> str:
    """Format a multi-chapter Moodle course book (apostila) as clean Markdown."""
    lines = [f"# {book.title}", f"URL: {book.url}"]
    for ch in book.chapters:
        lines.append("")
        lines.append(f"## {ch.title}")
        if ch.body_markdown:
            lines.append("")
            lines.append(ch.body_markdown)
    return "\n".join(lines)


def format_moodle_grades(grades: tuple[MoodleGradeRow, ...]) -> str:
    """Format Moodle overview grades as plain text."""
    if not grades:
        return "Nenhuma nota encontrada no Moodle."

    return "\n".join(f"- {row.course_name}: {row.grade}" for row in grades)


def format_moodle_notifications(notifications: tuple[MoodleNotification, ...]) -> str:
    """Format Moodle popup notifications as plain text."""
    if not notifications:
        return "Nenhuma notificacao encontrada no Moodle."

    return "\n".join(
        f"- [{n.read_state.value}] {n.subject} ({n.time_label})" for n in notifications
    )


def format_download(downloaded: DownloadedFile) -> str:
    """Format a completed file download summary."""
    return f"Saved {downloaded.size_bytes} bytes ({downloaded.content_type}) to {downloaded.path}"


def format_sync_outcome(outcome: SyncOutcome) -> str:
    """Format a sync run summary including detected diffs."""
    moodle_count = (
        len(outcome.snapshot.moodle.courses) if outcome.snapshot.moodle is not None else 0
    )
    lines = [
        f"Synced at {outcome.snapshot.synced_at}",
        f"Snapshot: {outcome.snapshot_path}",
        f"Portal: {len(outcome.snapshot.portal.home.subjects)} subjects, "
        f"{len(outcome.snapshot.portal.grades)} grades, "
        f"{len(outcome.snapshot.portal.messages)} messages, "
        f"{len(outcome.snapshot.portal.finance)} financial items",
        f"Moodle: {moodle_count} courses"
        + (f" (warning: {outcome.snapshot.moodle_error})" if outcome.snapshot.moodle_error else ""),
        f"Diffs: {len(outcome.diffs)} | Notifications sent: {outcome.notified_count}",
    ]

    for diff in outcome.diffs:
        lines.append(
            f"  - [{diff.category.value}/{diff.severity.value}] {diff.title}: {diff.detail}"
        )

    for err in outcome.notify_errors:
        lines.append(f"  ! Notify error: {err}")

    return "\n".join(lines)
