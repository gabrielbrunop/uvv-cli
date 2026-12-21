"""Shared synthetic fixtures and fake Env builders for uvv-cli tests."""

from datetime import UTC, datetime
from pathlib import Path

from uvv_cli.kernel.env import Env
from uvv_cli.kernel.errors import (
    MoodleError,
    NotifyError,
    PortalError,
    StorageError,
)
from uvv_cli.kernel.ids import (
    BillKey,
    BlogToken,
    EnrollmentId,
    ExamId,
    MessageId,
    MoodleCourseId,
    MoodleEventId,
    MoodleToken,
    PostId,
    SubjectCode,
)
from uvv_cli.kernel.moodle import (
    DeadlineState,
    MoodleActionEvent,
    MoodleCourse,
    MoodleGradeRow,
    MoodleSession,
    MoodleSnapshot,
)
from uvv_cli.kernel.portal import (
    BillStatus,
    BlogPost,
    CalendarEvent,
    CurriculumEntry,
    Enrollment,
    ExamBooking,
    FinancialItem,
    GradeRow,
    MessageSummary,
    Modality,
    PortalHome,
    PortalLinks,
    PortalSnapshot,
    ReadState,
    Schedule,
    ScheduleLegend,
    Subject,
)
from uvv_cli.kernel.sync import DiffEvent, DownloadedFile, FullSnapshot, MissingSnapshot
from uvv_cli.platform.storage import read_snapshot_file, write_snapshot_file

SAMPLE_HOME_HTML = """
<!DOCTYPE html>
<html>
<body>
  <div class="perfil-aluno"><strong>ALUNO EXEMPLO</strong></div>
  <a href="?scid=100001">Ciência da Computação</a>
  <a href="/Boletim/Aluno/TOK_BOLETIM=">Boletins</a>
  <a href="/Calendario/Aluno/TOK_CAL=">Calendário</a>
  <a href="/DeclaracaoImpostoRenda/TOK_IR=">IR</a>
  <form method="get">
    <select name="y">
      <option value="2026/2" selected>2026/2</option>
      <option value="2026/1">2026/1</option>
    </select>
  </form>
  <div class="card-turma">
    <div class="card-turma-head">
      <span class="h3">CS101 - Algoritmos</span>
      <span class="alert-warning">Aula online</span>
      <p class="nome-professor">Prof. Ada Lovelace</p>
      <a href="#" class="linkMoodle" data-content="MOODLE_TOK_1" data-url="https://moodle.example/login/index.php">AVA</a>
    </div>
    <ul id="1" data-id="BLOG_TOK_1" class="blogPost"></ul>
  </div>
</body>
</html>
"""

SAMPLE_BOLETIM_HTML = """
<table class="table table-hover table-bordered school-report">
  <thead>
    <tr>
      <th>Período</th><th>Turma</th><th>Disciplina</th><th>AV1</th><th>MP</th><th>PF</th><th>Final</th><th>Faltas</th><th>Resultado</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>2026/2</td><td>CS101</td><td>Algoritmos</td><td>8,50</td><td>8,50</td><td>-</td><td>8,50</td><td>2</td><td>Aprovado</td>
    </tr>
  </tbody>
</table>
"""

SAMPLE_EXTRATO_HTML = """
<form method="get">
  <input type="hidden" name="year" value="2026" />
  <label><input type="radio" name="periodo" /> 2027</label>
  <label><input type="radio" name="periodo" /> 2026</label>
</form>
<table class="table table-striped">
  <thead>
    <tr>
      <th>Serviço</th><th>Parcela</th><th>Orig</th><th>Recalc</th>
      <th>Pagar</th><th>Pago</th><th>Venc</th><th>Situação</th><th></th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>Semestralidade_2026/2</td><td>1</td><td>R$ 700,00</td><td>R$ 600,00</td>
      <td>R$ 600,00</td><td>R$ 600,00</td><td>05/07/2026</td><td>Pago</td>
      <td><a href="https://nf.example/1">N.F</a></td>
    </tr>
    <tr>
      <td>Semestralidade_2026/2</td><td>2</td><td>R$ 700,00</td><td>R$ 600,00</td>
      <td>R$ 600,00</td><td>R$ 0,00</td><td>05/08/2026</td><td>Em aberto</td>
      <td><a href="/Aluno/Boleto/BOL_1=">Imprimir Boleto</a></td>
    </tr>
  </tbody>
</table>
"""

SAMPLE_EXTRATO_2027_HTML = """
<table class="table table-striped">
  <tbody>
    <tr>
      <td>RSemestralidade_2027/1</td><td>1</td><td>R$ 879,00</td><td>R$ 879,00</td>
      <td>R$ 703,20</td><td>R$ 0,00</td><td>05/01/2027</td><td>Aberto</td>
      <td><a href="/Aluno/Boleto/BOL_2027=">Imprimir Boleto</a></td>
    </tr>
  </tbody>
</table>
"""

SAMPLE_MENSAGENS_HTML = """
<div id="page-wrapper">
  <ul>
    <li>
      <a href="/Aluno/Mensagens/?mId=MSG1">
        <i class="fa fa-envelope"></i><h5>Aviso de Rematrícula</h5>
        <span class="pull-right">10 nov</span>
      </a>
    </li>
    <li>
      <a href="/Aluno/Mensagens/?mId=MSG2">
        <i class="fa fa-envelope-o"></i><h5>Horário da Biblioteca</h5>
        <span class="pull-right">01 nov</span>
      </a>
    </li>
  </ul>
  <div class="col-md-8 col-lg-8">
    <h3>Aviso de Rematrícula</h3>
    <p>O prazo abre dia 01/12.</p>
  </div>
</div>
"""

SAMPLE_HISTORICO_HTML = """
<h3>1º Período</h3>
<table class="table table-bordered">
  <thead>
    <tr>
      <th>Ano</th><th>Disciplina</th><th>Carga Horária</th>
      <th>Média Final</th><th>Situação</th>
    </tr>
  </thead>
  <tbody>
    <tr><td>2026/1</td><td>Cálculo I</td><td>80h</td><td>9.00</td><td>Aprovado</td></tr>
  </tbody>
</table>
"""

SAMPLE_HORARIOS_HTML = """
<h3>Período Acadêmico 2026/2</h3>
<div class="panel-body">ALG : Algoritmos COMP : Compiladores</div>
<table>
  <thead><tr><th>Horário</th><th>Segunda</th><th>Terça</th></tr></thead>
  <tbody><tr><td>19:00-20:40</td><td>ALG Lab-2</td><td>-</td></tr></tbody>
</table>
"""

SAMPLE_BLOG_JSON = """
[
  {
    "IdPostEncripto": "POST_1",
    "TituloPost": "Lista de Exercícios 1",
    "DataCriacaoJavascriptFormat": "2026,09,15",
    "UrlDownload": "/Aluno/Download/1",
    "FoiRemovido": false
  }
]
"""

SAMPLE_MOODLE_COURSE_HTML = """
<html>
<head><title>Curso: Algoritmos</title></head>
<body>
  <h1>Algoritmos</h1>
  <ul>
    <li class="section">
      <h3 class="sectionname">Unidade 1</h3>
      <ul>
        <li id="module-10" class="activity modtype_resource">
          <a href="https://moodle.example/mod/resource/view.php?id=10">Slides Aula 01</a>
        </li>
      </ul>
    </li>
  </ul>
</body>
</html>
"""

SAMPLE_MOODLE_GRADES_HTML = """
<table id="overview-grade">
  <tbody>
    <tr><td>Algoritmos</td><td>9,50</td></tr>
  </tbody>
</table>
"""


def sample_snapshot(synced_at: str = "2026-12-20T12:00:00+00:00") -> FullSnapshot:
    """Build a deterministic synthetic FullSnapshot for unit and property tests."""
    home = PortalHome(
        student_name="ALUNO EXEMPLO",
        active_period="2026/2",
        available_periods=("2026/2", "2026/1"),
        enrollments=(Enrollment(EnrollmentId("100001"), "Ciência da Computação"),),
        links=PortalLinks(
            boletim_path="/Boletim/Aluno/TOK_BOLETIM=",
            calendario_path="/Calendario/Aluno/TOK_CAL=",
            ir_path="/DeclaracaoImpostoRenda/TOK_IR=",
        ),
        subjects=(
            Subject(
                code=SubjectCode("CS101"),
                name="Algoritmos",
                professor="Prof. Ada Lovelace",
                modality=Modality.ONLINE,
                blog_token=BlogToken("BLOG_TOK_1"),
                moodle_token=MoodleToken("MOODLE_TOK_1"),
                moodle_url="https://moodle.example/login/index.php",
                recent_posts=(
                    BlogPost(
                        post_id=PostId("POST_1"),
                        title="Lista de Exercícios 1",
                        published_at="2026-09-15",
                        url="/Aluno/Download/1",
                    ),
                ),
            ),
        ),
    )
    portal = PortalSnapshot(
        home=home,
        grades=(
            GradeRow(
                period="2026/2",
                class_code="CS101",
                subject="Algoritmos",
                scores=(("AV1", "8,50"), ("Final", "8,50")),
                final_grade="8,50",
                absences="2",
                result="Aprovado",
            ),
        ),
        schedule=Schedule(
            period="2026/2",
            legend=(ScheduleLegend("ALG", "Algoritmos"),),
            slots=(),
        ),
        calendar=(
            CalendarEvent(
                event_id="1",
                title="Semana de Provas",
                start="2026-11-20",
                end="2026-11-25",
                category="Acadêmico",
                description="",
            ),
        ),
        messages=(
            MessageSummary(
                message_id=MessageId("MSG1"),
                title="Aviso de Rematrícula",
                date_label="10 nov",
                read_state=ReadState.UNREAD,
            ),
        ),
        finance=(
            FinancialItem(
                key=BillKey("Semestralidade_2026/2|1|05/07/2026"),
                service="Semestralidade_2026/2",
                installment="1",
                original_amount="R$ 700,00",
                recalculated_amount="R$ 600,00",
                amount_due="R$ 600,00",
                amount_paid="R$ 600,00",
                due_date="05/07/2026",
                status_label="Pago",
                status=BillStatus.PAID,
                invoice_url="https://nf.example/1",
            ),
        ),
        curriculum=(
            CurriculumEntry(
                term_group="1º Período",
                year_semester="2026/1",
                subject="Cálculo I",
                workload="80h",
                final_grade="9.00",
                status="Aprovado",
            ),
        ),
        exams=(
            ExamBooking(
                exam_id=ExamId("EX1"),
                subject="Algoritmos",
                exam_type="AV1",
                date_label="20/11/2026 19:00",
                location="Campus Sede",
                result="",
            ),
        ),
    )
    moodle = MoodleSnapshot(
        courses=(
            MoodleCourse(
                course_id=MoodleCourseId(917),
                fullname="Algoritmos",
                shortname="ALG",
                category="2026/2",
                progress=75.0,
                view_url="https://moodle.example/course/view.php?id=917",
            ),
        ),
        events=(
            MoodleActionEvent(
                event_id=MoodleEventId(500),
                name="Entrega Trabalho 1",
                course_id=MoodleCourseId(917),
                course_name="Algoritmos",
                module_name="assign",
                due_timestamp=1797000000,
                due_label="25 nov, 23:59",
                deadline_state=DeadlineState.UPCOMING,
                url="https://moodle.example/mod/assign/view.php?id=500",
            ),
        ),
        grades=(MoodleGradeRow(course_name="Algoritmos", grade="9,50"),),
    )
    return FullSnapshot(
        schema_version=1,
        synced_at=synced_at,
        portal=portal,
        moodle=moodle,
    )


def make_fake_env(
    tmp_path: Path,
    sent_alerts: list[tuple[DiffEvent, ...]] | None = None,
) -> Env:
    """Create a deterministic in-memory Env backed by tmp_path for snapshot storage."""
    snapshot_path = tmp_path / "snapshot.json"
    recorded_alerts = sent_alerts if sent_alerts is not None else []

    cal_json = (
        '{"Agenda": [{"id": 1, "title": "Semana de Provas", '
        '"subtitle": "Algoritmos", "start": "2026-11-20", "tipo": 1}]}'
    )
    exams_json = (
        '{"Sucesso": true, "agendamentosDoAluno": [{"IdAgendamentoProva": 7, '
        '"Descricao": "Algoritmos", "DescricaoTipoProva": "AV1", '
        '"DataProvaString": "20/11/2026", "DescricaoCompleta": "Lab 1", "Resultado": ""}]}'
    )
    pages: dict[str, str] = {
        "/Aluno/MinhasTurmas/": SAMPLE_HOME_HTML,
        "/Boletim/Aluno/TOK_BOLETIM=": SAMPLE_BOLETIM_HTML,
        "/Aluno/QuadroDeHorarios/": SAMPLE_HORARIOS_HTML,
        "/Calendario/ObterEventos": cal_json,
        "/Aluno/Mensagens/": SAMPLE_MENSAGENS_HTML,
        "/Aluno/Extrato/": SAMPLE_EXTRATO_HTML,
        "/Aluno/Historico/": SAMPLE_HISTORICO_HTML,
        "/AgendamentoProva/CarregarDisciplinasAgendamentoProva": exams_json,
        "/Ajax/GetTopPostsFromBlog": SAMPLE_BLOG_JSON,
        "/Pagamento/CalcularValorAPagar": (
            '{"Sucesso": true, "Valor": 703.2, "ValorFormatado": "R$ 703,20"}'
        ),
    }

    def portal_get(path: str, params: dict[str, str] | None) -> str | PortalError:
        if path == "/Aluno/Extrato/" and params and params.get("year") == "2027":
            return SAMPLE_EXTRATO_2027_HTML
        return pages[path]

    def portal_get_bytes(path: str, params: dict[str, str] | None) -> bytes | PortalError:
        _ = (path, params)
        return b""

    def portal_post_json(path: str, payload: dict[str, object]) -> str | PortalError:
        _ = payload
        if path == "/Pagamento/GerarPix":
            return '{"Sucesso": true, "QrCode": "000201PIXTEST", "Valor": "R$ 703,20"}'
        return '{"Sucesso": true, "Horarios": []}'

    def portal_post_form(path: str, form_data: dict[str, str]) -> str | PortalError:
        _ = (path, form_data)
        return '{"Success": true}'

    def moodle_establish(token: MoodleToken, login_url: str) -> MoodleSession | MoodleError:
        _ = (token, login_url)
        return MoodleSession(sesskey="FAKE_SESSKEY", user_id=42)

    def moodle_ajax(sesskey: str, method: str, args: dict[str, object]) -> object | MoodleError:
        assert sesskey == "FAKE_SESSKEY"
        _ = args
        if method == "core_course_get_enrolled_courses_by_timeline_classification":
            return {
                "courses": [
                    {
                        "id": 917,
                        "fullname": "Algoritmos",
                        "shortname": "ALG",
                        "coursecategory": "2026/2",
                        "progress": 75.0,
                        "viewurl": "https://moodle.example/course/view.php?id=917",
                    }
                ]
            }
        if method == "message_popup_get_popup_notifications":
            return {
                "notifications": [
                    {
                        "id": 9001,
                        "subject": "Feedback postado",
                        "smallmessage": "Nota publicada",
                        "timecreatedpretty": "1 hora atrás",
                        "read": False,
                        "contexturl": "https://moodle.example/mod/assign/view.php?id=1",
                    }
                ]
            }
        return {
            "events": [
                {
                    "id": 500,
                    "activityname": "Entrega Trabalho 1",
                    "modulename": "assign",
                    "timesort": 1797000000,
                    "overdue": False,
                    "formattedtime": "25 nov, 23:59",
                    "url": "https://moodle.example/mod/assign/view.php?id=500",
                    "course": {"id": 917, "fullname": "Algoritmos"},
                }
            ]
        }

    def moodle_get(path_or_url: str) -> str | MoodleError:
        if "overview" in path_or_url:
            return SAMPLE_MOODLE_GRADES_HTML
        return SAMPLE_MOODLE_COURSE_HTML

    def download_file(url: str, dest: str) -> DownloadedFile | PortalError | StorageError:
        target = Path(dest)
        target.write_bytes(b"pdf-bytes")
        return DownloadedFile(url=url, path=dest, size_bytes=9, content_type="application/pdf")

    def read_snapshot() -> FullSnapshot | MissingSnapshot | StorageError:
        return read_snapshot_file(snapshot_path)

    def write_snapshot(snapshot: FullSnapshot) -> str | StorageError:
        return write_snapshot_file(snapshot_path, snapshot)

    def send_alerts(events: tuple[DiffEvent, ...]) -> int | NotifyError:
        recorded_alerts.append(events)
        return 1

    return Env(
        portal_get=portal_get,
        portal_get_bytes=portal_get_bytes,
        portal_post_json=portal_post_json,
        portal_post_form=portal_post_form,
        moodle_establish=moodle_establish,
        moodle_ajax=moodle_ajax,
        moodle_get=moodle_get,
        download_file=download_file,
        read_snapshot=read_snapshot,
        write_snapshot=write_snapshot,
        send_alerts=send_alerts,
        now=lambda: datetime(2026, 12, 20, 15, 0, tzinfo=UTC),
        moodle_course_url=lambda cid: f"https://moodle.example/course/view.php?id={int(cid)}",
    )
