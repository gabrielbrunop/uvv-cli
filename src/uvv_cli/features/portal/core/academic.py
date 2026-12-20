"""Pure HTML and JSON parsers for Boletim, Historico, Horarios, Calendario, and Provas."""

import re

import msgspec
from bs4 import BeautifulSoup

from uvv_cli.kernel.errors import ParseError
from uvv_cli.kernel.ids import ExamId
from uvv_cli.kernel.portal import (
    CalendarEvent,
    CurriculumEntry,
    ExamBooking,
    GradeRow,
    Schedule,
    ScheduleLegend,
    ScheduleSlot,
)

_WHITESPACE_RE = re.compile(r"\s+")
_LEGEND_RE = re.compile(r"([A-Z0-9]{2,12})\s*:\s*([^:]+?)(?=(?:\s+[A-Z0-9]{2,12}\s*:)|$)")


class _RawCalendarEvent(msgspec.Struct, frozen=True):
    id: str | int | None = None
    title: str | None = None
    subtitle: str | None = None
    start: str | None = None
    end: str | None = None
    tipo: str | int | None = None
    descricao: str | None = None
    description: str | None = None


class _RawCalendarEnvelope(msgspec.Struct, frozen=True):
    Agenda: list[_RawCalendarEvent] | None = None


class _RawExamBooking(msgspec.Struct, frozen=True):
    IdAgendamentoProva: str | int | None = None
    Descricao: str | None = None
    NomeDisciplina: str | None = None
    DescricaoTipoProva: str | None = None
    DataProvaString: str | None = None
    DescricaoCompleta: str | None = None
    Resultado: str | float | int | None = None


class _RawExamsEnvelope(msgspec.Struct, frozen=True):
    agendamentosDoAluno: list[_RawExamBooking] | None = None
    agendamentoProvas: list[_RawExamBooking] | None = None


_CALENDAR_LIST_DECODER = msgspec.json.Decoder(list[_RawCalendarEvent])
_CALENDAR_ENVELOPE_DECODER = msgspec.json.Decoder(_RawCalendarEnvelope)
_EXAMS_LIST_DECODER = msgspec.json.Decoder(list[_RawExamBooking])
_EXAMS_ENVELOPE_DECODER = msgspec.json.Decoder(_RawExamsEnvelope)


def _clean(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip()


def parse_grades(html: str) -> tuple[GradeRow, ...] | ParseError:
    """Parse /Boletim/Aluno/<id> HTML tables into typed GradeRow records."""
    if not html.strip():
        return ParseError(source="/Boletim/Aluno/", message="Empty HTML response.")

    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table.school-report") or soup.select_one("table.table-bordered")
    if table is None:
        return ()

    headers = [_clean(th.get_text(" ", strip=True)) for th in table.select("thead th")]
    body_rows = table.select("tbody tr")
    if not headers:
        all_rows = table.select("tr")
        if not all_rows:
            return ()
        headers = [_clean(cell.get_text(" ", strip=True)) for cell in all_rows[0].select("th, td")]
        body_rows = all_rows[1:]

    lower_headers = [h.lower() for h in headers]
    grades: list[GradeRow] = []

    for row in body_rows:
        cells = [_clean(td.get_text(" ", strip=True)) for td in row.select("td")]
        if len(cells) < 3:
            continue

        mapped = dict(zip(headers, cells, strict=False))
        lower_map = dict(zip(lower_headers, cells, strict=False))

        period = lower_map.get("período") or lower_map.get("periodo") or ""
        class_code = lower_map.get("turma") or ""
        subject = lower_map.get("disciplina") or ""
        if not subject:
            continue

        final_grade = (
            lower_map.get("final") or lower_map.get("média final") or lower_map.get("mp") or ""
        )
        absences = lower_map.get("faltas") or lower_map.get("faltas (%)")
        result = lower_map.get("resultado") or lower_map.get("situação") or ""

        ignored = {"período", "periodo", "turma", "disciplina", "resultado", "situação"}
        scores = tuple((k, v) for k, v in mapped.items() if k.lower() not in ignored)

        grades.append(
            GradeRow(
                period=period,
                class_code=class_code,
                subject=subject,
                scores=scores,
                final_grade=final_grade,
                absences=absences,
                result=result,
            )
        )

    return tuple(grades)


def parse_schedule(html: str) -> Schedule | ParseError:
    """Parse /Aluno/QuadroDeHorarios/ HTML into period, legend, and timetable slots."""
    if not html.strip():
        return ParseError(source="/Aluno/QuadroDeHorarios/", message="Empty HTML response.")

    soup = BeautifulSoup(html, "html.parser")
    period = ""
    for heading in soup.select("h2, h3, h4"):
        text = _clean(heading.get_text(" ", strip=True))
        if "Período Acadêmico" in text:
            period = text.replace("Período Acadêmico", "").strip()
            break

    legend: list[ScheduleLegend] = []
    for panel in soup.select(".panel-body"):
        text = _clean(panel.get_text(" ", strip=True))
        for match in _LEGEND_RE.finditer(text):
            code = match.group(1).strip()
            subj = match.group(2).strip(" -;,")
            if code and subj:
                legend.append(ScheduleLegend(code=code, subject_name=subj))

    legend_map = {item.code: item.subject_name for item in legend}
    slots: list[ScheduleSlot] = []

    for table in soup.select("table"):
        headers = [_clean(th.get_text(" ", strip=True)) for th in table.select("thead th")]
        if len(headers) < 2:
            continue

        for row in table.select("tbody tr"):
            cells = [_clean(td.get_text(" ", strip=True)) for td in row.select("td")]
            if len(cells) < 2:
                continue

            time_range = cells[0]
            for idx, cell in enumerate(cells[1:], start=1):
                if not cell or cell == "-":
                    continue

                day = headers[idx] if idx < len(headers) else f"Dia {idx}"
                parts = cell.split(" ", maxsplit=1)
                subj_code = parts[0]
                location = parts[1] if len(parts) > 1 else ""
                subj_name = legend_map.get(subj_code, cell)
                slots.append(
                    ScheduleSlot(
                        day=day,
                        time_range=time_range,
                        subject_code=subj_code,
                        subject_name=subj_name,
                        location=location,
                    )
                )

    return Schedule(period=period, legend=tuple(legend), slots=tuple(slots))


def parse_curriculum(html: str) -> tuple[CurriculumEntry, ...] | ParseError:
    """Parse /Aluno/Historico/ curriculum tables grouped by term heading."""
    if not html.strip():
        return ParseError(source="/Aluno/Historico/", message="Empty HTML response.")

    soup = BeautifulSoup(html, "html.parser")
    entries: list[CurriculumEntry] = []

    for table in soup.select("table.table-bordered"):
        heading = table.find_previous(["h2", "h3", "h4"])
        term_group = _clean(heading.get_text(" ", strip=True)) if heading is not None else "Geral"

        rows = table.select("tbody tr") or table.select("tr")[1:]
        for row in rows:
            cells = [_clean(td.get_text(" ", strip=True)) for td in row.select("td")]
            if len(cells) < 5:
                continue

            entries.append(
                CurriculumEntry(
                    term_group=term_group,
                    year_semester=cells[0],
                    subject=cells[1],
                    workload=cells[2],
                    final_grade=cells[3],
                    status=cells[4],
                )
            )

    return tuple(entries)


def parse_calendar_events(raw_json: str) -> tuple[CalendarEvent, ...] | ParseError:
    """Parse /Calendario/ObterEventos JSON (envelope or list) into CalendarEvent records."""
    stripped = raw_json.strip()
    if not stripped or stripped == "null":
        return ()

    encoded = stripped.encode("utf-8")
    try:
        if stripped.startswith("{"):
            envelope = _CALENDAR_ENVELOPE_DECODER.decode(encoded)
            items = envelope.Agenda or []
        else:
            items = _CALENDAR_LIST_DECODER.decode(encoded)
    except msgspec.DecodeError as exc:
        return ParseError(
            source="/Calendario/ObterEventos", message=f"Invalid calendar JSON: {exc}"
        )

    events: list[CalendarEvent] = []
    for idx, item in enumerate(items):
        title = _clean(item.title or "")
        if not title:
            continue

        event_id = str(item.id) if item.id is not None else f"cal-{idx}"
        category = str(item.tipo).strip() if item.tipo is not None else ""
        description = _clean(item.subtitle or item.descricao or item.description or "")
        events.append(
            CalendarEvent(
                event_id=event_id,
                title=title,
                start=_clean(item.start or ""),
                end=_clean(item.end or ""),
                category=category,
                description=description,
            )
        )

    return tuple(events)


def parse_exams(raw_json: str) -> tuple[ExamBooking, ...] | ParseError:
    """Parse /AgendamentoProva JSON (envelope or list) into ExamBooking records."""
    stripped = raw_json.strip()
    if not stripped or stripped == "null":
        return ()

    encoded = stripped.encode("utf-8")
    try:
        if stripped.startswith("{"):
            envelope = _EXAMS_ENVELOPE_DECODER.decode(encoded)
            items = envelope.agendamentosDoAluno or envelope.agendamentoProvas or []
        else:
            items = _EXAMS_LIST_DECODER.decode(encoded)
    except msgspec.DecodeError as exc:
        return ParseError(
            source="/AgendamentoProva/CarregarDisciplinasAgendamentoProva",
            message=f"Invalid exam JSON: {exc}",
        )

    bookings: list[ExamBooking] = []
    for idx, item in enumerate(items):
        subject = _clean(item.Descricao or item.NomeDisciplina or "")
        if not subject:
            continue

        exam_id = ExamId(
            str(item.IdAgendamentoProva) if item.IdAgendamentoProva is not None else f"exam-{idx}"
        )
        bookings.append(
            ExamBooking(
                exam_id=exam_id,
                subject=subject,
                exam_type=_clean(item.DescricaoTipoProva or ""),
                date_label=_clean(item.DataProvaString or ""),
                location=_clean(item.DescricaoCompleta or ""),
                result=_clean(str(item.Resultado) if item.Resultado is not None else ""),
            )
        )

    return tuple(bookings)
