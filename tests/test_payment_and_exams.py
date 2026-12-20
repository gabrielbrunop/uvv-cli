"""Unit and flow tests for PIX Copia e Cola, boleto barcode extraction, and exam scheduling."""

from dataclasses import replace
from pathlib import Path

from conftest import make_fake_env

from uvv_cli.features.portal import (
    book_exam,
    cancel_exam,
    fetch_exam_overview,
    fetch_exam_slots,
    fetch_payment_details,
    fetch_pix,
)
from uvv_cli.features.portal.core import (
    build_booking_form_data,
    extract_boleto_token,
    parse_boleto_barcode_from_text,
    parse_exam_action_response,
    parse_exam_overview,
    parse_exam_slots,
    parse_payment_calculation,
    parse_pix_response,
)
from uvv_cli.kernel.errors import ParseError, PortalError
from uvv_cli.kernel.ids import ExamId
from uvv_cli.kernel.portal import (
    ExamAction,
    ExamActionOutcome,
    ExamKind,
    ExamScheduleOverview,
    PaymentDetails,
    PixCharge,
    PixMode,
    SlotAvailability,
)


def test_payment_parsers_pix_calc_and_barcode() -> None:
    assert extract_boleto_token("/Aluno/Boleto/ABC123=") == "ABC123="
    assert extract_boleto_token("https://aluno.uvv.br/Aluno/Boleto/XYZ=") == "XYZ="
    assert extract_boleto_token("RAW_TOK") == "RAW_TOK"

    calc = parse_payment_calculation(
        '{"Sucesso": true, "ValorAPagar": 703.2, "ValorAPagarFormatado": "703,20"}'
    )
    assert not isinstance(calc, ParseError)
    assert calc.amount == 703.2
    assert calc.formatted_amount == "703,20"

    pix_ok = parse_pix_response(
        '{"Sucesso": true, "Pix": {"CopiaECola": "00020126330014BR.GOV.BCB.PIX", '
        '"Url": "https://qr.example/1.png", "Expiracao": "2027-01-05T23:59:59", "Valor": 703.2}}'
    )
    assert isinstance(pix_ok, PixCharge)
    assert pix_ok.copy_paste == "00020126330014BR.GOV.BCB.PIX"
    assert pix_ok.amount == "R$ 703,20"

    pix_err = parse_pix_response(
        '{"Sucesso": false, "Mensagem": "Chave pix do recebedor inválida"}'
    )
    assert isinstance(pix_err, ParseError)
    assert "Chave pix" in pix_err.message

    barcode = parse_boleto_barcode_from_text(
        "Banco 341\n34191.09008 63571.277308 71444.640008 8 99990000070320\nVencimento"
    )
    assert barcode is not None
    assert barcode.digits == "34191090086357127730871444640008899990000070320"


def test_exam_parsers_and_booking_form() -> None:
    overview_json = (
        '{"Sucesso": true, "IdPolo": 13, '
        '"blogLister": [{"IdBlogPost": 100, "IdDisciplinasOferta": 168377, '
        '"IdOfertaNoEAD": 8743, "Sigla": "COMP", "NomeDisciplina": "Teoria da Computação", '
        '"NomeTurma": "CC5Ead", "NomesProfessores": "Prof. Turing"}], '
        '"agendamentosDoAluno": [{"IdAgendamentoProva": 312277, "IdDisciplinaOferta": 168377, '
        '"Descricao": "Teoria da Computação", "DescricaoTipoProva": "AV1", '
        '"DataProvaString": "10/10/2026", "DescricaoCompleta": "Polo Sede", "Resultado": "8,8"}]}'
    )
    overview = parse_exam_overview(overview_json, period="2026/2")
    assert isinstance(overview, ExamScheduleOverview)
    assert overview.default_polo_id == 13
    assert len(overview.subjects) == 1
    assert len(overview.bookings) == 1

    slots_json = (
        '{"Sucesso": true, "Horarios": [{"Key": "SLOT_1", '
        '"IdGestaoProvasAgendaConfiguracaoDeProvas": 500, "IdPolo": 13, "IdSubDisciplina": 0, '
        '"DescricaoUnidade": "Polo Sede", "DescricaoLocal": "Lab 2", '
        '"DescricaoTipoProva": "AV1", "DataFormatada": "15/03/2027", '
        '"Hora": "19:00", "HoraFinal": "21:00", "DataHoraAgendamento": "15/03/2027 19:00", '
        '"QuantidadeDeVagas": 12, "ProvaFinal": false, "Ocupado": false}]}'
    )
    slots = parse_exam_slots(slots_json)
    assert not isinstance(slots, ParseError)
    assert len(slots) == 1
    assert slots[0].exam_kind is ExamKind.REGULAR
    assert slots[0].availability is SlotAvailability.AVAILABLE

    form = build_booking_form_data(overview.subjects[0], slots[0], period="2026/2")
    assert form["model[IdDisciplinaOferta]"] == "168377"
    assert form["model[IdOfertaNoEAD]"] == "8743"
    assert form["model[DataProva]"] == "15/03/2027 19:00"
    assert form["model[HorarioTermino]"] == "15/03/2027 21:00"
    assert form["key"] == "SLOT_1"
    assert form["selectedEnturmacao"] == "2026/2"

    ok = parse_exam_action_response('{"Success": true}', ExamAction.BOOKED)
    assert isinstance(ok, ExamActionOutcome)
    assert ok.action is ExamAction.BOOKED

    fail = parse_exam_action_response(
        '{"Success": false, "ErrorMessage": "Sem vagas"}',
        ExamAction.BOOKED,
    )
    assert isinstance(fail, ParseError)


def test_pix_payment_and_exam_booking_flows(tmp_path: Path) -> None:
    base_env = make_fake_env(tmp_path)
    posted_forms: list[tuple[str, dict[str, str]]] = []

    def portal_get(path: str, params: dict[str, str] | None) -> str | PortalError:
        if path == "/Pagamento/CalcularValorAPagar":
            return '{"Sucesso": true, "ValorAPagar": 703.2, "ValorAPagarFormatado": "703,20"}'
        if path == "/AgendamentoProva/CarregarDisciplinasAgendamentoProva":
            return (
                '{"Sucesso": true, "IdPolo": 13, '
                '"blogLister": [{"IdBlogPost": 100, "IdDisciplinasOferta": 168377, '
                '"IdOfertaNoEAD": 8743, "Sigla": "COMP", '
                '"NomeDisciplina": "Teoria da Computação"}], '
                '"agendamentosDoAluno": []}'
            )
        return base_env.portal_get(path, params)

    def portal_post_json(path: str, payload: dict[str, object]) -> str | PortalError:
        _ = payload
        if path == "/Pagamento/GerarPix":
            return (
                '{"Sucesso": true, "Pix": {"CopiaECola": "000201PIXTEST", '
                '"Url": "https://qr.example/p.png", "Valor": 703.2}}'
            )
        if path == "/AgendamentoProva/GetCalendario3":
            return (
                '{"Sucesso": true, "Horarios": [{"Key": "SLOT_1", '
                '"IdGestaoProvasAgendaConfiguracaoDeProvas": 500, "IdPolo": 13, '
                '"DescricaoUnidade": "Polo Sede", "DescricaoLocal": "Lab 2", '
                '"DataFormatada": "15/03/2027", "Hora": "19:00", "HoraFinal": "21:00", '
                '"QuantidadeDeVagas": 5}]}'
            )
        return base_env.portal_post_json(path, payload)

    def portal_post_form(path: str, form_data: dict[str, str]) -> str | PortalError:
        posted_forms.append((path, form_data))
        return '{"Success": true}'

    env = replace(
        base_env,
        portal_get=portal_get,
        portal_post_json=portal_post_json,
        portal_post_form=portal_post_form,
    )

    # Auto-resolves the first open bill from Extrato (BOL_2027=)
    pix_res = fetch_pix(env, mode=PixMode.REUSE)
    assert isinstance(pix_res, PixCharge)
    assert pix_res.copy_paste == "000201PIXTEST"

    pay_res = fetch_payment_details(env)
    assert isinstance(pay_res, PaymentDetails)
    assert pay_res.boleto_token == "BOL_2027="
    assert pay_res.calculation is not None
    assert pay_res.calculation.formatted_amount == "703,20"

    overview = fetch_exam_overview(env)
    assert isinstance(overview, ExamScheduleOverview)
    assert len(overview.subjects) == 1

    slots = fetch_exam_slots(env, subject_offer_id=168377, polo_id=13)
    assert not isinstance(slots, (ParseError,))
    assert isinstance(slots, tuple)
    assert len(slots) == 1

    booked = book_exam(env, subject_offer_id=168377, slot_key="SLOT_1")
    assert isinstance(booked, ExamActionOutcome)
    assert booked.action is ExamAction.BOOKED
    assert posted_forms[0][0] == "/AgendamentoProva/Agendar"
    assert posted_forms[0][1]["key"] == "SLOT_1"

    cancelled = cancel_exam(env, ExamId("312277"))
    assert isinstance(cancelled, ExamActionOutcome)
    assert cancelled.action is ExamAction.CANCELLED
    assert posted_forms[1] == (
        "/AgendamentoProva/ExcluirAgendamentoDeProva",
        {"idAgendamentoProva": "312277"},
    )
