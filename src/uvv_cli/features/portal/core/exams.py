"""Pure parsers and form builders for /AgendamentoProva endpoints."""

import re

import msgspec

from uvv_cli.kernel.errors import ParseError
from uvv_cli.kernel.ids import ExamId
from uvv_cli.kernel.portal import (
    ExamAction,
    ExamActionOutcome,
    ExamBooking,
    ExamKind,
    ExamScheduleOverview,
    ExamSlot,
    ExamSubject,
    SlotAvailability,
)

_WHITESPACE_RE = re.compile(r"\s+")


class _RawBlogSubject(msgspec.Struct, frozen=True):
    IdBlogPost: int = 0
    IdDisciplinasOferta: int = 0
    IdOfertaNoEAD: int = 0
    Sigla: str | None = None
    NomeDisciplina: str | None = None
    NomeDisciplinaOriginal: str | None = None
    NomeTurma: str | None = None
    NomesProfessores: str | None = None


class _RawBooking(msgspec.Struct, frozen=True):
    IdAgendamentoProva: str | int | None = None
    IdDisciplinaOferta: int = 0
    Descricao: str | None = None
    NomeDisciplina: str | None = None
    DescricaoTipoProva: str | None = None
    DataProvaString: str | None = None
    DescricaoCompleta: str | None = None
    Resultado: str | float | int | None = None


class _RawOverviewEnvelope(msgspec.Struct, frozen=True):
    Sucesso: bool = True
    IdPolo: int = 0
    blogLister: list[_RawBlogSubject] | None = None
    agendamentosDoAluno: list[_RawBooking] | None = None
    agendamentoProvas: list[_RawBooking] | None = None


class _RawSlot(msgspec.Struct, frozen=True):
    Key: str | None = None
    IdGestaoProvasAgendaConfiguracaoDeProvas: int = 0
    IdPolo: int = 0
    IdSubDisciplina: int | None = None
    DescricaoUnidade: str | None = None
    DescricaoLocal: str | None = None
    DescricaoCompleta: str | None = None
    DescricaoTipoProva: str | None = None
    DataFormatada: str | None = None
    Hora: str | None = None
    HoraFinal: str | None = None
    DataHoraAgendamento: str | None = None
    QuantidadeDeVagas: int = 0
    ProvaFinal: bool = False
    Ocupado: bool = False


class _RawSlotsEnvelope(msgspec.Struct, frozen=True):
    Sucesso: bool = True
    Horarios: list[_RawSlot] | None = None


class _RawActionResponse(msgspec.Struct, frozen=True):
    Success: bool = False
    ErrorMessage: str | None = None
    Message: str | None = None


_OVERVIEW_DECODER = msgspec.json.Decoder(_RawOverviewEnvelope)
_SLOTS_DECODER = msgspec.json.Decoder(_RawSlotsEnvelope)
_ACTION_DECODER = msgspec.json.Decoder(_RawActionResponse)


def _clean(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip()


def parse_exam_overview(raw_json: str, period: str) -> ExamScheduleOverview | ParseError:
    """Parse /AgendamentoProva/CarregarDisciplinasAgendamentoProva JSON."""
    stripped = raw_json.strip()
    if not stripped or stripped == "null":
        return ExamScheduleOverview(period=period, default_polo_id=0, subjects=(), bookings=())

    try:
        env = _OVERVIEW_DECODER.decode(stripped.encode("utf-8"))
    except msgspec.DecodeError as exc:
        return ParseError(
            source="/AgendamentoProva/CarregarDisciplinasAgendamentoProva",
            message=f"Invalid exam overview JSON: {exc}",
        )

    subjects: list[ExamSubject] = []
    for item in env.blogLister or ():
        name = _clean(item.NomeDisciplina or item.NomeDisciplinaOriginal or "")
        if not name or item.IdDisciplinasOferta <= 0:
            continue

        subjects.append(
            ExamSubject(
                blog_post_id=item.IdBlogPost,
                subject_offer_id=item.IdDisciplinasOferta,
                ead_offer_id=item.IdOfertaNoEAD,
                code=_clean(item.Sigla or ""),
                name=name,
                class_code=_clean(item.NomeTurma or ""),
                professor=_clean(item.NomesProfessores or ""),
            )
        )

    bookings: list[ExamBooking] = []
    raw_bookings = env.agendamentosDoAluno or env.agendamentoProvas or ()
    for idx, booking in enumerate(raw_bookings):
        subject = _clean(booking.Descricao or booking.NomeDisciplina or "")
        if not subject:
            continue

        exam_id = ExamId(
            str(booking.IdAgendamentoProva)
            if booking.IdAgendamentoProva is not None
            else f"exam-{idx}"
        )
        bookings.append(
            ExamBooking(
                exam_id=exam_id,
                subject=subject,
                exam_type=_clean(booking.DescricaoTipoProva or ""),
                date_label=_clean(booking.DataProvaString or ""),
                location=_clean(booking.DescricaoCompleta or ""),
                result=_clean(str(booking.Resultado) if booking.Resultado is not None else ""),
                subject_offer_id=booking.IdDisciplinaOferta,
            )
        )

    return ExamScheduleOverview(
        period=period,
        default_polo_id=env.IdPolo,
        subjects=tuple(subjects),
        bookings=tuple(bookings),
    )


def parse_exam_slots(raw_json: str) -> tuple[ExamSlot, ...] | ParseError:
    """Parse /AgendamentoProva/GetCalendario3 JSON into bookable ExamSlot records."""
    stripped = raw_json.strip()
    if not stripped or stripped == "null":
        return ()

    try:
        env = _SLOTS_DECODER.decode(stripped.encode("utf-8"))
    except msgspec.DecodeError as exc:
        return ParseError(source="/AgendamentoProva/GetCalendario3", message=str(exc))

    slots: list[ExamSlot] = []
    for item in env.Horarios or ():
        key = (item.Key or "").strip()
        if not key:
            continue

        kind = ExamKind.FINAL if item.ProvaFinal else ExamKind.REGULAR
        availability = SlotAvailability.OCCUPIED if item.Ocupado else SlotAvailability.AVAILABLE
        slots.append(
            ExamSlot(
                slot_key=key,
                config_id=item.IdGestaoProvasAgendaConfiguracaoDeProvas,
                polo_id=item.IdPolo,
                sub_discipline_id=item.IdSubDisciplina or 0,
                unit_name=_clean(item.DescricaoUnidade or ""),
                location=_clean(item.DescricaoLocal or item.DescricaoCompleta or ""),
                exam_type=_clean(item.DescricaoTipoProva or ""),
                date_formatted=_clean(item.DataFormatada or ""),
                start_time=_clean(item.Hora or ""),
                end_time=_clean(item.HoraFinal or ""),
                date_time_label=_clean(item.DataHoraAgendamento or ""),
                seats_available=item.QuantidadeDeVagas,
                exam_kind=kind,
                availability=availability,
            )
        )

    return tuple(slots)


def build_booking_form_data(
    subject: ExamSubject,
    slot: ExamSlot,
    period: str,
    existing_booking_id: int = 0,
) -> dict[str, str]:
    """Build the ASP.NET MVC form payload expected by /AgendamentoProva/Agendar."""
    start_dt = f"{slot.date_formatted} {slot.start_time}".strip()
    end_dt = f"{slot.date_formatted} {slot.end_time}".strip()
    is_final = "true" if slot.exam_kind is ExamKind.FINAL else "false"

    return {
        "model[IdGestaoProvasAgendaConfiguracaoDeProvas]": str(slot.config_id),
        "model[IdAgendamentoProva]": str(existing_booking_id),
        "model[IdDisciplinaOferta]": str(subject.subject_offer_id),
        "model[IdOfertaNoEAD]": str(subject.ead_offer_id),
        "model[DataProva]": start_dt,
        "model[HorarioProva]": start_dt,
        "model[HorarioTermino]": end_dt,
        "model[ProvaFinal]": is_final,
        "model[IdPolo]": str(slot.polo_id),
        "model[IdSubDisciplina]": str(slot.sub_discipline_id),
        "model[IdPeriodoGrupoDisciplinasOferta]": "0",
        "key": slot.slot_key,
        "selectedEnturmacao": period,
    }


def parse_exam_action_response(
    raw_json: str,
    action: ExamAction,
) -> ExamActionOutcome | ParseError:
    """Parse /AgendamentoProva/Agendar or ExcluirAgendamentoDeProva JSON response."""
    try:
        parsed = _ACTION_DECODER.decode(raw_json.encode("utf-8"))
    except msgspec.DecodeError as exc:
        return ParseError(source=f"/AgendamentoProva/{action.value}", message=str(exc))

    if not parsed.Success:
        return ParseError(
            source=f"/AgendamentoProva/{action.value}",
            message=parsed.ErrorMessage or parsed.Message or "Exam action failed.",
        )

    default_msg = (
        "Agendamento realizado com sucesso."
        if action is ExamAction.BOOKED
        else "Agendamento cancelado com sucesso."
    )
    return ExamActionOutcome(action=action, message=parsed.Message or default_msg)
