"""Pure HTML parsers for /Aluno/Mensagens/ and /Aluno/Extrato/."""

import re
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup

from uvv_cli.features.portal.core.html_markdown import html_to_markdown
from uvv_cli.kernel.errors import ParseError
from uvv_cli.kernel.ids import BillKey, MessageId
from uvv_cli.kernel.portal import (
    BillStatus,
    FinancialItem,
    MessageDetail,
    MessageSummary,
    ReadState,
)

_WHITESPACE_RE = re.compile(r"\s+")


def _clean(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip()


def _normalize_bill_status(label: str) -> BillStatus:
    low = label.lower()
    if "pago" in low or "quitado" in low or "baixado" in low:
        return BillStatus.PAID
    if "vencid" in low or "atras" in low:
        return BillStatus.OVERDUE
    if "aberto" in low or "a vencer" in low or "pendente" in low:
        return BillStatus.OPEN
    if "acordo" in low:
        return BillStatus.AGREEMENT
    return BillStatus.OTHER


def parse_messages(html: str) -> tuple[MessageSummary, ...] | ParseError:
    """Parse the inbox sidebar from /Aluno/Mensagens/ into MessageSummary records."""
    if not html.strip():
        return ParseError(source="/Aluno/Mensagens/", message="Empty HTML response.")

    soup = BeautifulSoup(html, "html.parser")
    seen: set[str] = set()
    messages: list[MessageSummary] = []

    for link in soup.select("a[href*='mId=']"):
        href = str(link.get("href") or "")
        mid_values = parse_qs(urlparse(href).query).get("mId")
        if not mid_values:
            continue

        mid = mid_values[0].strip()
        if not mid or mid in seen:
            continue

        seen.add(mid)
        title_node = link.select_one("h5, h4, strong")
        title = (
            _clean(title_node.get_text(" ", strip=True))
            if title_node is not None
            else _clean(link.get_text(" ", strip=True))
        )
        date_node = link.select_one(".data-atendimento, .pull-right, small")
        date_label = _clean(date_node.get_text(" ", strip=True)) if date_node is not None else ""

        # fa-envelope (closed) marks unread; fa-envelope-o (open) marks read.
        is_unread = link.select_one("i.fa-envelope:not(.fa-envelope-o)") is not None
        read_state = ReadState.UNREAD if is_unread else ReadState.READ

        messages.append(
            MessageSummary(
                message_id=MessageId(mid),
                title=title,
                date_label=date_label,
                read_state=read_state,
            )
        )

    return tuple(messages)


def parse_message_detail(html: str, message_id: MessageId) -> MessageDetail | ParseError:
    """Parse the active message body from /Aluno/Mensagens/?mId=<id>."""
    if not html.strip():
        return ParseError(source="/Aluno/Mensagens/", message="Empty HTML response.")

    soup = BeautifulSoup(html, "html.parser")
    container = soup.select_one("#page-wrapper .col-md-8.col-lg-8") or soup.select_one(".col-md-8")
    if container is None:
        return ParseError(source="/Aluno/Mensagens/", message="Message content pane not found.")

    title_el = container.select_one("h2, h3, h4")
    title = _clean(title_el.get_text(" ", strip=True)) if title_el is not None else ""

    date_label = ""
    for link in soup.select("a[href*='mId=']"):
        href = str(link.get("href") or "")
        if f"mId={message_id}" in href:
            date_node = link.select_one(".data-atendimento, .pull-right, small")
            if date_node is not None:
                date_label = _clean(date_node.get_text(" ", strip=True))
            if not title:
                t_node = link.select_one("h5, h4")
                if t_node is not None:
                    title = _clean(t_node.get_text(" ", strip=True))
            break

    body_text = html_to_markdown(container, skip_title=title)
    return MessageDetail(
        message_id=message_id,
        title=title,
        date_label=date_label,
        body_text=body_text,
    )


def parse_finance(html: str) -> tuple[FinancialItem, ...] | ParseError:
    """Parse /Aluno/Extrato/ financial table into FinancialItem records."""
    if not html.strip():
        return ParseError(source="/Aluno/Extrato/", message="Empty HTML response.")

    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table.table-striped")
    if table is None:
        return ()

    rows = table.select("tbody tr") or table.select("tr")[1:]
    items: list[FinancialItem] = []

    for row in rows:
        cells = row.select("td")
        if len(cells) < 8:
            continue

        service = _clean(cells[0].get_text(" ", strip=True))
        installment = _clean(cells[1].get_text(" ", strip=True))
        original_amount = _clean(cells[2].get_text(" ", strip=True))
        recalculated_amount = _clean(cells[3].get_text(" ", strip=True))
        amount_due = _clean(cells[4].get_text(" ", strip=True))
        amount_paid = _clean(cells[5].get_text(" ", strip=True))
        due_date = _clean(cells[6].get_text(" ", strip=True))
        status_label = _clean(cells[7].get_text(" ", strip=True))

        invoice_url: str | None = None
        boleto_url: str | None = None
        if len(cells) >= 9:
            for link in cells[8].select("a[href]"):
                href = str(link.get("href") or "").strip()
                if not href or href == "#":
                    continue

                link_text = _clean(link.get_text(" ", strip=True)).lower()
                if "/boleto/" in href.lower() or "boleto" in link_text:
                    boleto_url = href
                else:
                    invoice_url = href

        key = BillKey(f"{service}|{installment}|{due_date}")
        items.append(
            FinancialItem(
                key=key,
                service=service,
                installment=installment,
                original_amount=original_amount,
                recalculated_amount=recalculated_amount,
                amount_due=amount_due,
                amount_paid=amount_paid,
                due_date=due_date,
                status_label=status_label,
                status=_normalize_bill_status(status_label),
                invoice_url=invoice_url,
                boleto_url=boleto_url,
            )
        )

    return tuple(items)


def parse_finance_years(html: str) -> tuple[str, tuple[str, ...]]:
    """Extract the currently selected year and all available years on /Aluno/Extrato/."""
    soup = BeautifulSoup(html, "html.parser")
    hidden_year = soup.select_one("form input[name='year']")
    current_year = str(hidden_year.get("value") or "").strip() if hidden_year is not None else ""

    years: list[str] = []
    seen: set[str] = set()

    for radio in soup.select("form input[type='radio'][name='periodo']"):
        parent = radio.parent
        text = _clean(parent.get_text(" ", strip=True)) if parent is not None else ""
        match = re.search(r"\b(20\d{2})\b", text)
        if match is None:
            continue

        year = match.group(1)
        if year not in seen:
            seen.add(year)
            years.append(year)

    if current_year and current_year not in seen:
        years.append(current_year)

    return current_year, tuple(years)
