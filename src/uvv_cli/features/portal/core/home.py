"""Pure HTML and JSON parsers for /Aluno/MinhasTurmas/ and subject blog posts."""

import re
from urllib.parse import parse_qs, urlparse

import msgspec
from bs4 import BeautifulSoup, Tag

from uvv_cli.kernel.errors import ParseError
from uvv_cli.kernel.ids import BlogToken, EnrollmentId, MoodleToken, PostId, SubjectCode
from uvv_cli.kernel.portal import BlogPost, Enrollment, Modality, PortalHome, PortalLinks, Subject

_WHITESPACE_RE = re.compile(r"\s+")
_SUBJECT_SPLIT_RE = re.compile(r"^\s*([^\-\u2013]+?)\s*[-\u2013]\s*(.+?)\s*$")


class _RawBlogPost(msgspec.Struct, frozen=True):
    IdPostEncripto: str | None = None
    TituloPost: str | None = None
    DataCriacaoJavascriptFormat: str | None = None
    UrlDownload: str | None = None
    FoiRemovido: bool = False


_BLOG_DECODER = msgspec.json.Decoder(list[_RawBlogPost])


def _clean(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip()


def _parse_subject_title(raw_title: str) -> tuple[SubjectCode, str]:
    cleaned = _clean(raw_title)
    match = _SUBJECT_SPLIT_RE.match(cleaned)
    if match is None:
        return SubjectCode(cleaned), cleaned
    return SubjectCode(match.group(1).strip()), match.group(2).strip()


def _extract_enrollments(soup: BeautifulSoup) -> tuple[Enrollment, ...]:
    seen: set[str] = set()
    enrollments: list[Enrollment] = []

    for link in soup.select("a[href*='scid=']"):
        href = str(link.get("href") or "")
        scid_values = parse_qs(urlparse(href).query).get("scid")
        if not scid_values:
            continue

        scid = scid_values[0].strip()
        if not scid or scid in seen:
            continue

        seen.add(scid)
        label = _clean(link.get_text(" ", strip=True)) or f"Enrollment {scid}"
        enrollments.append(Enrollment(enrollment_id=EnrollmentId(scid), course_name=label))

    return tuple(enrollments)


def _extract_links(soup: BeautifulSoup) -> PortalLinks:
    boletim_path: str | None = None
    calendario_path: str | None = None
    ir_path: str | None = None

    for link in soup.select("a[href]"):
        href = str(link.get("href") or "").strip()
        if boletim_path is None and "/Boletim/Aluno/" in href:
            boletim_path = href
        elif calendario_path is None and "/Calendario/Aluno/" in href:
            calendario_path = href
        elif ir_path is None and "/DeclaracaoImpostoRenda/" in href:
            ir_path = href

    return PortalLinks(
        boletim_path=boletim_path,
        calendario_path=calendario_path,
        ir_path=ir_path,
    )


def _extract_periods(soup: BeautifulSoup) -> tuple[str, tuple[str, ...]]:
    select = soup.select_one("select[name='y']")
    if select is None:
        return "", ()

    active = ""
    periods: list[str] = []

    for option in select.select("option"):
        value = _clean(str(option.get("value") or option.get_text(" ", strip=True)))
        if not value:
            continue

        periods.append(value)
        if option.has_attr("selected") and not active:
            active = value

    if not active and periods:
        active = periods[0]

    return active, tuple(periods)


def _extract_student_name(soup: BeautifulSoup) -> str:
    for selector in (".perfil-aluno strong", ".perfil-aluno .font-bold", ".perfil-aluno span"):
        node = soup.select_one(selector)
        if node is not None:
            text = _clean(node.get_text(" ", strip=True))
            if text and len(text) > 2:
                return text
    return ""


def _parse_subject_card(card: Tag) -> Subject | None:
    title_el = card.select_one(".card-turma-head .h3, .card-turma-head h3")
    if title_el is None:
        return None

    code, name = _parse_subject_title(title_el.get_text(" ", strip=True))

    prof_el = card.select_one(".nome-professor")
    professor = _clean(prof_el.get_text(" ", strip=True)) if prof_el is not None else ""

    is_online = card.select_one(".alert-warning, .icone-card-ead, a.linkMoodle") is not None
    modality = Modality.ONLINE if is_online else Modality.IN_PERSON

    blog_ul = card.select_one("ul.blogPost[data-id]")
    blog_raw = str(blog_ul.get("data-id") or "").strip() if blog_ul is not None else ""
    blog_token = BlogToken(blog_raw) if blog_raw else None

    moodle_link = card.select_one("a.linkMoodle[data-content]")
    moodle_raw = (
        str(moodle_link.get("data-content") or "").strip() if moodle_link is not None else ""
    )
    moodle_url_raw = (
        str(moodle_link.get("data-url") or "").strip() if moodle_link is not None else ""
    )
    moodle_token = MoodleToken(moodle_raw) if moodle_raw else None
    moodle_url = moodle_url_raw or None

    return Subject(
        code=code,
        name=name,
        professor=professor,
        modality=modality,
        blog_token=blog_token,
        moodle_token=moodle_token,
        moodle_url=moodle_url,
    )


def parse_portal_home(html: str) -> PortalHome | ParseError:
    """Parse /Aluno/MinhasTurmas/ HTML into a typed PortalHome record."""
    if not html.strip():
        return ParseError(source="/Aluno/MinhasTurmas/", message="Empty HTML response.")

    soup = BeautifulSoup(html, "html.parser")
    student_name = _extract_student_name(soup)
    active_period, available_periods = _extract_periods(soup)
    enrollments = _extract_enrollments(soup)
    links = _extract_links(soup)

    subjects: list[Subject] = []
    for card in soup.select(".card-turma"):
        parsed = _parse_subject_card(card)
        if parsed is not None:
            subjects.append(parsed)

    return PortalHome(
        student_name=student_name,
        active_period=active_period,
        available_periods=available_periods,
        enrollments=enrollments,
        links=links,
        subjects=tuple(subjects),
    )


def parse_blog_posts(raw_json: str) -> tuple[BlogPost, ...] | ParseError:
    """Parse /Ajax/GetTopPostsFromBlog JSON into typed BlogPost records."""
    if not raw_json.strip():
        return ()

    try:
        items = _BLOG_DECODER.decode(raw_json.encode("utf-8"))
    except msgspec.DecodeError as exc:
        return ParseError(source="/Ajax/GetTopPostsFromBlog", message=f"Invalid blog JSON: {exc}")

    posts: list[BlogPost] = []
    for item in items:
        if item.FoiRemovido:
            continue
        if not item.TituloPost or not item.IdPostEncripto:
            continue

        url = item.UrlDownload or f"/Aluno/Post/{item.IdPostEncripto}"
        published = _format_js_date(item.DataCriacaoJavascriptFormat or "")
        posts.append(
            BlogPost(
                post_id=PostId(item.IdPostEncripto),
                title=_clean(item.TituloPost),
                published_at=published,
                url=url,
            )
        )

    return tuple(posts)


def _format_js_date(raw: str) -> str:
    parts = [part.strip() for part in raw.split(",") if part.strip()]
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
        if year > 1900 and 1 <= month <= 12 and 1 <= day <= 31:
            return f"{year:04d}-{month:02d}-{day:02d}"
    return raw
