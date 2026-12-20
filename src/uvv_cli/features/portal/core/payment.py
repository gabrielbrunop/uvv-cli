"""Pure parsers for UVV PIX generation, payment calculation, and boleto PDFs."""

import io
import re

import msgspec
from pypdf import PdfReader

from uvv_cli.kernel.errors import ParseError
from uvv_cli.kernel.portal import BoletoBarcode, PaymentCalculation, PixCharge

_LINHA_DIGITAVEL_RE = re.compile(r"\b(\d{5}\.\d{5}\s+\d{5}\.\d{6}\s+\d{5}\.\d{6}\s+\d\s+\d{14})\b")
_PIX_EMV_RE = re.compile(r"(000201[0-9A-Za-z\-./:+@*=%$ ]{30,400}6304[0-9A-Fa-f]{4})")
_WHITESPACE_RE = re.compile(r"\s+")


class _RawCalculation(msgspec.Struct, frozen=True):
    Sucesso: bool = False
    ValorAPagar: float | int | None = None
    ValorAPagarFormatado: str | None = None
    Mensagem: str | None = None


class _RawPixPayload(msgspec.Struct, frozen=True):
    Url: str | None = None
    Expiracao: str | None = None
    Valor: float | int | str | None = None
    CopiaECola: str | None = None
    CodigoPix: str | None = None
    PixCopiaECola: str | None = None
    Emv: str | None = None
    QrCode: str | None = None
    TextoImagemQRCode: str | None = None
    Payload: str | None = None


class _RawPixResponse(msgspec.Struct, frozen=True):
    Sucesso: bool = False
    Mensagem: str | None = None
    Pix: _RawPixPayload | None = None


_CALC_DECODER = msgspec.json.Decoder(_RawCalculation)
_PIX_DECODER = msgspec.json.Decoder(_RawPixResponse)


def extract_boleto_token(url_or_token: str) -> str:
    """Normalize a /Aluno/Boleto/<token> URL or raw token string to its token."""
    cleaned = url_or_token.strip()
    marker = "/Boleto/"
    idx = cleaned.lower().find(marker.lower())
    if idx != -1:
        cleaned = cleaned[idx + len(marker) :]
    return cleaned.split("?", maxsplit=1)[0].strip("/")


def parse_payment_calculation(raw_json: str) -> PaymentCalculation | ParseError:
    """Parse /Pagamento/CalcularValorAPagar JSON into a PaymentCalculation."""
    try:
        parsed = _CALC_DECODER.decode(raw_json.encode("utf-8"))
    except msgspec.DecodeError as exc:
        return ParseError(source="/Pagamento/CalcularValorAPagar", message=str(exc))

    if not parsed.Sucesso:
        return ParseError(
            source="/Pagamento/CalcularValorAPagar",
            message=parsed.Mensagem or "Calculation unsuccessful.",
        )

    amount = float(parsed.ValorAPagar) if parsed.ValorAPagar is not None else 0.0
    formatted = (parsed.ValorAPagarFormatado or f"{amount:.2f}").strip()
    return PaymentCalculation(amount=amount, formatted_amount=formatted)


def parse_pix_response(raw_json: str) -> PixCharge | ParseError:
    """Parse /Pagamento/GerarPix JSON into a PixCharge or typed ParseError."""
    try:
        parsed = _PIX_DECODER.decode(raw_json.encode("utf-8"))
    except msgspec.DecodeError as exc:
        return ParseError(source="/Pagamento/GerarPix", message=str(exc))

    if not parsed.Sucesso or parsed.Pix is None:
        return ParseError(
            source="/Pagamento/GerarPix",
            message=parsed.Mensagem or "PIX not available for this installment.",
        )

    pix = parsed.Pix
    copy_paste = (
        pix.CopiaECola
        or pix.PixCopiaECola
        or pix.CodigoPix
        or pix.Emv
        or pix.QrCode
        or pix.TextoImagemQRCode
        or pix.Payload
    )
    amount = ""
    if isinstance(pix.Valor, (int, float)):
        amount = f"R$ {pix.Valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    elif isinstance(pix.Valor, str):
        amount = pix.Valor.strip()

    return PixCharge(
        copy_paste=copy_paste.strip() if copy_paste else None,
        qr_url=pix.Url.strip() if pix.Url else None,
        expires_at=(pix.Expiracao or "").strip(),
        amount=amount,
        message=(parsed.Mensagem or "").strip(),
    )


def parse_boleto_barcode_from_text(pdf_text: str) -> BoletoBarcode | None:
    """Extract a 47-digit Brazilian Linha Digitável from extracted PDF text."""
    match = _LINHA_DIGITAVEL_RE.search(pdf_text)
    if match is None:
        return None

    formatted = _WHITESPACE_RE.sub(" ", match.group(1)).strip()
    digits = re.sub(r"\D", "", formatted)
    return BoletoBarcode(formatted=formatted, digits=digits)


def extract_pix_emv_from_text(pdf_text: str) -> str | None:
    """Extract an inline PIX EMV copy-paste payload from PDF text when present."""
    match = _PIX_EMV_RE.search(pdf_text)
    return match.group(1).strip() if match is not None else None


def parse_boleto_pdf_bytes(
    pdf_bytes: bytes,
) -> tuple[BoletoBarcode | None, str | None] | ParseError:
    """Read text from a boleto PDF in memory and extract barcode and optional PIX EMV."""
    if not pdf_bytes:
        return ParseError(source="/Aluno/Boleto/", message="Empty PDF payload.")

    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        full_text = "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception as exc:
        return ParseError(source="/Aluno/Boleto/", message=f"Failed to read boleto PDF: {exc}")

    return parse_boleto_barcode_from_text(full_text), extract_pix_emv_from_text(full_text)
