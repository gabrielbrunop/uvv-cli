"""Unit tests for pure Hercules portal HTML and JSON parsers."""

from conftest import (
    SAMPLE_BLOG_JSON,
    SAMPLE_BOLETIM_HTML,
    SAMPLE_EXTRATO_HTML,
    SAMPLE_HISTORICO_HTML,
    SAMPLE_HOME_HTML,
    SAMPLE_HORARIOS_HTML,
    SAMPLE_MENSAGENS_HTML,
)

from uvv_cli.features.portal.core import (
    parse_blog_posts,
    parse_calendar_events,
    parse_curriculum,
    parse_exams,
    parse_finance,
    parse_finance_years,
    parse_grades,
    parse_message_detail,
    parse_messages,
    parse_portal_home,
    parse_schedule,
)
from uvv_cli.kernel.errors import ParseError
from uvv_cli.kernel.ids import MessageId
from uvv_cli.kernel.portal import BillStatus, Modality, ReadState


def test_parse_portal_home() -> None:
    home = parse_portal_home(SAMPLE_HOME_HTML)
    assert not isinstance(home, ParseError)
    assert home.student_name == "ALUNO EXEMPLO"
    assert home.active_period == "2026/2"
    assert home.available_periods == ("2026/2", "2026/1")
    assert len(home.enrollments) == 1
    assert home.links.boletim_path == "/Boletim/Aluno/TOK_BOLETIM="
    assert len(home.subjects) == 1
    subj = home.subjects[0]
    assert subj.name == "Algoritmos"
    assert subj.modality is Modality.ONLINE
    assert subj.moodle_token == "MOODLE_TOK_1"


def test_parse_blog_posts_and_invalid_json() -> None:
    posts = parse_blog_posts(SAMPLE_BLOG_JSON)
    assert not isinstance(posts, ParseError)
    assert len(posts) == 1
    assert posts[0].published_at == "2026-09-15"

    err = parse_blog_posts("{bad json")
    assert isinstance(err, ParseError)


def test_parse_grades_extracts_scores_and_absences() -> None:
    rows = parse_grades(SAMPLE_BOLETIM_HTML)
    assert not isinstance(rows, ParseError)
    assert len(rows) == 1
    assert rows[0].subject == "Algoritmos"
    assert rows[0].final_grade == "8,50"
    assert rows[0].absences == "2"
    assert rows[0].result == "Aprovado"


def test_parse_finance_normalizes_bill_statuses() -> None:
    items = parse_finance(SAMPLE_EXTRATO_HTML)
    assert not isinstance(items, ParseError)
    assert len(items) == 2
    assert items[0].status is BillStatus.PAID
    assert items[0].invoice_url == "https://nf.example/1"
    assert items[0].boleto_url is None
    assert items[1].status is BillStatus.OPEN
    assert items[1].invoice_url is None
    assert items[1].boleto_url == "/Aluno/Boleto/BOL_1="

    current_year, years = parse_finance_years(SAMPLE_EXTRATO_HTML)
    assert current_year == "2026"
    assert years == ("2027", "2026")


def test_parse_messages_and_detail() -> None:
    msgs = parse_messages(SAMPLE_MENSAGENS_HTML)
    assert not isinstance(msgs, ParseError)
    assert len(msgs) == 2
    assert msgs[0].read_state is ReadState.UNREAD
    assert msgs[1].read_state is ReadState.READ

    detail = parse_message_detail(SAMPLE_MENSAGENS_HTML, MessageId("MSG1"))
    assert not isinstance(detail, ParseError)
    assert detail.title == "Aviso de Rematrícula"
    assert "01/12" in detail.body_text


def test_parse_schedule_curriculum_calendar_exams() -> None:
    sched = parse_schedule(SAMPLE_HORARIOS_HTML)
    assert not isinstance(sched, ParseError)
    assert sched.period == "2026/2"
    assert len(sched.legend) == 2
    assert len(sched.slots) == 1
    assert sched.slots[0].day == "Segunda"

    curr = parse_curriculum(SAMPLE_HISTORICO_HTML)
    assert not isinstance(curr, ParseError)
    assert len(curr) == 1
    assert curr[0].term_group == "1º Período"

    cal = parse_calendar_events(
        '{"Agenda": [{"id": 1, "title": "Feriado", "subtitle": "Geral", '
        '"start": "2026-11-15", "tipo": 1}]}'
    )
    assert not isinstance(cal, ParseError)
    assert len(cal) == 1
    assert cal[0].description == "Geral"

    exams = parse_exams(
        '{"Sucesso": true, "agendamentosDoAluno": [{"IdAgendamentoProva": 5, '
        '"Descricao": "Grafos", "DataProvaString": "10/11/2026"}]}'
    )
    assert not isinstance(exams, ParseError)
    assert len(exams) == 1
