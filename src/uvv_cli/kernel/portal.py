"""Pure domain models for the UVV Hercules/Phidelis student portal."""

from dataclasses import dataclass
from enum import Enum

from uvv_cli.kernel.ids import (
    BillKey,
    BlogToken,
    EnrollmentId,
    ExamId,
    MessageId,
    MoodleToken,
    PostId,
    SubjectCode,
)


class Modality(Enum):
    """Teaching modality of an enrolled subject."""

    ONLINE = "online"
    IN_PERSON = "in_person"


class ReadState(Enum):
    """Read status of an institutional message."""

    UNREAD = "unread"
    READ = "read"


class BillStatus(Enum):
    """Normalized settlement state of a financial installment."""

    PAID = "paid"
    OPEN = "open"
    OVERDUE = "overdue"
    AGREEMENT = "agreement"
    OTHER = "other"


class PixMode(Enum):
    """Whether to reuse an existing PIX charge or force generating a new one."""

    REUSE = "reuse"
    RECREATE = "recreate"


class ExamKind(Enum):
    """Whether an exam slot is a regular exam or a final exam."""

    REGULAR = "regular"
    FINAL = "final"


class SlotAvailability(Enum):
    """Whether a candidate exam slot is free or already occupied."""

    AVAILABLE = "available"
    OCCUPIED = "occupied"


class ExamAction(Enum):
    """Write operation completed on exam scheduling."""

    BOOKED = "booked"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class Enrollment:
    """Selectable student enrollment/course entry from the sidebar."""

    enrollment_id: EnrollmentId
    course_name: str


@dataclass(frozen=True, slots=True)
class PortalLinks:
    """Dynamic per-session encrypted paths extracted from the home sidebar."""

    boletim_path: str | None
    calendario_path: str | None
    ir_path: str | None


@dataclass(frozen=True, slots=True)
class BlogPost:
    """Publication or file shared by a professor on a subject blog."""

    post_id: PostId
    title: str
    published_at: str
    url: str


@dataclass(frozen=True, slots=True)
class Subject:
    """Enrolled subject card shown on MinhasTurmas."""

    code: SubjectCode
    name: str
    professor: str
    modality: Modality
    blog_token: BlogToken | None
    moodle_token: MoodleToken | None
    moodle_url: str | None
    recent_posts: tuple[BlogPost, ...] = ()


@dataclass(frozen=True, slots=True)
class PortalHome:
    """Parsed contents of /Aluno/MinhasTurmas/."""

    student_name: str
    active_period: str
    available_periods: tuple[str, ...]
    enrollments: tuple[Enrollment, ...]
    links: PortalLinks
    subjects: tuple[Subject, ...]


@dataclass(frozen=True, slots=True)
class GradeRow:
    """One subject row from the Boletim report."""

    period: str
    class_code: str
    subject: str
    scores: tuple[tuple[str, str], ...]
    final_grade: str
    absences: str | None
    result: str


@dataclass(frozen=True, slots=True)
class ScheduleSlot:
    """Class schedule item from QuadroDeHorarios."""

    day: str
    time_range: str
    subject_code: str
    subject_name: str
    location: str


@dataclass(frozen=True, slots=True)
class ScheduleLegend:
    """Abbreviation-to-subject entry shown in QuadroDeHorarios."""

    code: str
    subject_name: str


@dataclass(frozen=True, slots=True)
class Schedule:
    """Parsed QuadroDeHorarios view."""

    period: str
    legend: tuple[ScheduleLegend, ...]
    slots: tuple[ScheduleSlot, ...]


@dataclass(frozen=True, slots=True)
class CalendarEvent:
    """Academic calendar event from /Calendario/ObterEventos."""

    event_id: str
    title: str
    start: str
    end: str
    category: str
    description: str


@dataclass(frozen=True, slots=True)
class MessageSummary:
    """Inbox entry from /Aluno/Mensagens/."""

    message_id: MessageId
    title: str
    date_label: str
    read_state: ReadState
    body_text: str = ""


@dataclass(frozen=True, slots=True)
class MessageDetail:
    """Full content of an institutional message."""

    message_id: MessageId
    title: str
    date_label: str
    body_text: str


@dataclass(frozen=True, slots=True)
class FinancialItem:
    """Single installment row from /Aluno/Extrato/."""

    key: BillKey
    service: str
    installment: str
    original_amount: str
    recalculated_amount: str
    amount_due: str
    amount_paid: str
    due_date: str
    status_label: str
    status: BillStatus
    invoice_url: str | None
    boleto_url: str | None = None
    barcode_formatted: str | None = None
    barcode_digits: str | None = None
    pix_code: str | None = None


@dataclass(frozen=True, slots=True)
class CurriculumEntry:
    """One curriculum/transcript row from /Aluno/Historico/."""

    term_group: str
    year_semester: str
    subject: str
    workload: str
    final_grade: str
    status: str


@dataclass(frozen=True, slots=True)
class ExamBooking:
    """Scheduled or available exam entry from /AgendamentoProva."""

    exam_id: ExamId
    subject: str
    exam_type: str
    date_label: str
    location: str
    result: str
    subject_offer_id: int = 0


@dataclass(frozen=True, slots=True)
class ExamSubject:
    """Subject eligible for exam scheduling in a semester."""

    blog_post_id: int
    subject_offer_id: int
    ead_offer_id: int
    code: str
    name: str
    class_code: str
    professor: str


@dataclass(frozen=True, slots=True)
class ExamSlot:
    """Bookable date/time slot returned by /AgendamentoProva/GetCalendario3."""

    slot_key: str
    config_id: int
    polo_id: int
    sub_discipline_id: int
    unit_name: str
    location: str
    exam_type: str
    date_formatted: str
    start_time: str
    end_time: str
    date_time_label: str
    seats_available: int
    exam_kind: ExamKind
    availability: SlotAvailability


@dataclass(frozen=True, slots=True)
class ExamScheduleOverview:
    """All exam-eligible subjects and current student bookings for a semester."""

    period: str
    default_polo_id: int
    subjects: tuple[ExamSubject, ...]
    bookings: tuple[ExamBooking, ...]


@dataclass(frozen=True, slots=True)
class ExamActionOutcome:
    """Confirmation returned after booking or cancelling an exam."""

    action: ExamAction
    message: str


@dataclass(frozen=True, slots=True)
class PaymentCalculation:
    """Recalculated payable amount returned by /Pagamento/CalcularValorAPagar."""

    amount: float
    formatted_amount: str


@dataclass(frozen=True, slots=True)
class PixCharge:
    """PIX charge payload returned by /Pagamento/GerarPix."""

    copy_paste: str | None
    qr_url: str | None
    expires_at: str
    amount: str
    message: str


@dataclass(frozen=True, slots=True)
class BoletoBarcode:
    """Digitable line extracted from a UVV boleto PDF."""

    formatted: str
    digits: str


@dataclass(frozen=True, slots=True)
class PaymentDetails:
    """Combined payment data (amount, PIX if available, and boleto barcode)."""

    boleto_token: str
    calculation: PaymentCalculation | None
    pix: PixCharge | None
    pix_unavailable_reason: str | None
    barcode: BoletoBarcode | None


@dataclass(frozen=True, slots=True)
class PortalSnapshot:
    """Complete point-in-time snapshot of the UVV Hercules portal."""

    home: PortalHome
    grades: tuple[GradeRow, ...]
    schedule: Schedule
    calendar: tuple[CalendarEvent, ...]
    messages: tuple[MessageSummary, ...]
    finance: tuple[FinancialItem, ...]
    curriculum: tuple[CurriculumEntry, ...]
    exams: tuple[ExamBooking, ...]
