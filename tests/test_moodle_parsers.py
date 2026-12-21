"""Unit tests for pure Moodle AJAX and HTML parsers."""

from conftest import SAMPLE_MOODLE_COURSE_HTML, SAMPLE_MOODLE_GRADES_HTML

from uvv_cli.features.moodle.core import (
    parse_moodle_activity,
    parse_moodle_course_page,
    parse_moodle_course_state,
    parse_moodle_courses,
    parse_moodle_events,
    parse_moodle_grades,
    parse_moodle_notifications,
    reconcile_closed_courses,
)
from uvv_cli.kernel.errors import ParseError
from uvv_cli.kernel.ids import MoodleCourseId
from uvv_cli.kernel.moodle import DeadlineState, NotificationReadState
from uvv_cli.kernel.portal import GradeRow


def test_parse_moodle_courses() -> None:
    payload = {
        "courses": [
            {
                "id": 917,
                "fullname": "Teoria da Computação",
                "shortname": "TC",
                "coursecategory": "2026/2",
                "progress": 60,
                "viewurl": "https://moodle.example/course/view.php?id=917",
            }
        ]
    }
    courses = parse_moodle_courses(payload)
    assert not isinstance(courses, ParseError)
    assert len(courses) == 1
    assert courses[0].course_id == MoodleCourseId(917)
    assert courses[0].progress == 60.0


def test_parse_moodle_events() -> None:
    payload = {
        "events": [
            {
                "id": 42,
                "activityname": "Quiz 1",
                "modulename": "quiz",
                "timesort": 1797000000,
                "overdue": True,
                "formattedtime": "<span>Ontem, 23:59</span>",
                "action": {"url": "https://moodle.example/mod/quiz/view.php?id=42"},
                "course": {"id": 917, "fullname": "Teoria da Computação"},
            }
        ]
    }
    events = parse_moodle_events(payload)
    assert not isinstance(events, ParseError)
    assert len(events) == 1
    assert events[0].deadline_state is DeadlineState.OVERDUE
    assert events[0].due_label == "Ontem, 23:59"


def test_parse_moodle_course_page_and_grades() -> None:
    content = parse_moodle_course_page(SAMPLE_MOODLE_COURSE_HTML, MoodleCourseId(917))
    assert not isinstance(content, ParseError)
    assert content.title == "Algoritmos"
    assert len(content.sections) == 1
    assert content.sections[0].activities[0].kind == "resource"

    grades = parse_moodle_grades(SAMPLE_MOODLE_GRADES_HTML)
    assert not isinstance(grades, ParseError)
    assert len(grades) == 1
    assert grades[0].grade == "9,50"


def test_reconcile_closed_courses_and_notifications() -> None:
    events = parse_moodle_events(
        {
            "events": [
                {
                    "id": 1,
                    "activityname": "Atividade 1",
                    "overdue": True,
                    "course": {"id": 836, "fullname": "Segurança da informação"},
                },
                {
                    "id": 2,
                    "activityname": "Atividade 2",
                    "overdue": False,
                    "course": {"id": 999, "fullname": "Compiladores"},
                },
            ]
        }
    )
    assert not isinstance(events, ParseError)
    grades = (
        GradeRow(
            period="2026/2",
            class_code="CC5",
            subject="Segurança da Informação",
            scores=(),
            final_grade="9,00",
            absences=None,
            result="Aprovado",
        ),
    )
    reconciled = reconcile_closed_courses(events, grades)
    assert reconciled[0].deadline_state is DeadlineState.CLOSED_COURSE
    assert reconciled[1].deadline_state is DeadlineState.UPCOMING

    notifs = parse_moodle_notifications(
        {
            "notifications": [
                {
                    "id": 77,
                    "subject": "Notas publicadas",
                    "smallmessage": "Confira o boletim",
                    "timecreatedpretty": "2 dias atrás",
                    "read": False,
                    "contexturl": "https://moodle.example/grade",
                }
            ]
        }
    )
    assert not isinstance(notifs, ParseError)
    assert len(notifs) == 1
    assert notifs[0].read_state is NotificationReadState.UNREAD


def test_parse_moodle_course_state_handles_remui_sections() -> None:
    payload = {
        "section": [
            {"id": "10", "number": 0, "title": " ", "cmlist": ["100"]},
            {
                "id": "11",
                "number": 1,
                "title": "Atividades &amp; Notas",
                "cmlist": ["101", "102"],
            },
        ],
        "cm": [
            {
                "id": "100",
                "module": "forum",
                "name": "Avisos",
                "url": "https://moodle.example/mod/forum/view.php?id=100",
            },
            {
                "id": "101",
                "module": "assign",
                "name": "Atividade Pontuada 01",
                "url": "https://moodle.example/mod/assign/view.php?id=101",
            },
            {
                "id": "102",
                "module": "quiz",
                "name": "Questionário &amp; Revisão",
                "url": "https://moodle.example/mod/quiz/view.php?id=102",
            },
        ],
    }
    content = parse_moodle_course_state(payload, MoodleCourseId(918), title="Teoria dos Grafos")
    assert not isinstance(content, ParseError)
    assert content.title == "Teoria dos Grafos"
    assert len(content.sections) == 2
    assert content.sections[0].title == "Geral"
    assert content.sections[1].title == "Atividades & Notas"
    assert [a.kind for a in content.sections[1].activities] == ["assign", "quiz"]
    assert content.sections[1].activities[1].name == "Questionário & Revisão"


def test_parse_moodle_activity_extracts_enunciado_attachments_and_full_feedback() -> None:
    assign_html = """
    <html><body class="path-mod-assign">
      <div class="page-header-headings"><h1>Atividade Online Pontuada 01</h1></div>
      <div id="region-main">
        <div class="activity-dates">
          <div>Aberto: 25 ago. 2026</div>
          <div>Vencimento: 08 set. 2026</div>
        </div>
        <div id="intro">
          <p>Resolva o <b>exercício</b> abaixo e envie em PDF.</p>
          <table>
            <tr><th>Caractere</th><th>Frequência</th></tr>
            <tr><td>a</td><td>10</td></tr>
          </table>
          <a href="https://moodle.example/pluginfile.php/1/mod_assign/introattachment/0/e.pdf">
            enunciado.pdf
          </a>
        </div>
        <table class="generaltable">
          <tr><th>Status de envio</th><td>Enviado para avaliação</td></tr>
          <tr><th>Comentários sobre o envio</th><td>
            <div class="commentscontainer">
              <div id="cmt-tmpl">___picture___ ___name___</div>
              <span class="comment-link-count">0</span>
            </div>
          </td></tr>
          <tr><th>Envios de arquivo</th><td>
            <a href="https://moodle.example/pluginfile.php/1/assignsubmission_file/2/out.pdf">
              entrega.pdf
            </a>
          </td></tr>
        </table>
        <table class="generaltable">
          <tr><th>Nota</th><td>3,00 / 3,00</td></tr>
          <tr><th>Comentários de feedback</th><td>
            <div class="plugincontentsummary"><p>Excelente trabalho, atendeu...</p></div>
            <div class="hidefull">
              <p>Excelente trabalho, atendeu integralmente todos os requisitos!</p>
            </div>
          </td></tr>
        </table>
      </div>
    </body></html>
    """
    detail = parse_moodle_activity(
        assign_html, "https://moodle.example/mod/assign/view.php?id=44303"
    )
    assert not isinstance(detail, ParseError)
    assert detail.kind == "assign"
    assert detail.title == "Atividade Online Pontuada 01"
    assert detail.dates == ("Aberto: 25 ago. 2026", "Vencimento: 08 set. 2026")
    assert "Resolva o **exercício** abaixo" in detail.body_markdown
    assert "| Caractere | Frequência |" in detail.body_markdown
    assert len(detail.attachments) == 2
    assert detail.attachments[0].area == "instruction"
    assert detail.attachments[1].area == "submission"
    rows = dict(detail.status_rows)
    assert rows["Nota"] == "3,00 / 3,00"
    assert "Comentários sobre o envio" not in rows
    assert (
        rows["Comentários de feedback"]
        == "Excelente trabalho, atendeu integralmente todos os requisitos!"
    )
