"""Pure parsers for read-only Moodle study aids: finished quiz reviews and course books."""

import re
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup
from bs4.element import Tag

from uvv_cli.kernel.errors import ParseError
from uvv_cli.kernel.html_markdown import html_to_markdown
from uvv_cli.kernel.moodle import (
    MoodleBook,
    MoodleBookChapter,
    MoodleQuizChoice,
    MoodleQuizQuestionReview,
    MoodleQuizReview,
    SelectionState,
)

_WS_RE = re.compile(r"\s+")
_IGNORED_QUE_CLASSES = frozenset(
    {
        "que",
        "deferredfeedback",
        "immediatefeedback",
        "interactive",
        "adaptive",
        "correct",
        "incorrect",
        "partiallycorrect",
        "complete",
        "notanswered",
        "answersaved",
        "invalidanswer",
        "gaveup",
        "notyetanswered",
        "requiresgrading",
    }
)


def _clean(text: str) -> str:
    return _WS_RE.sub(" ", text.replace("\xa0", " ")).strip()


def build_book_print_url(url_or_id: str) -> str:
    """Normalize a book cmid or /mod/book/view.php URL into the single-request print view URL."""
    raw = url_or_id.strip()
    if raw.isdigit():
        return f"/mod/book/tool/print/index.php?id={raw}"
    if "/mod/book/tool/print/" in raw:
        return raw

    parsed = urlparse(raw)
    cmid = (parse_qs(parsed.query).get("id") or [""])[0].strip()
    if cmid.isdigit() and "/mod/book/" in parsed.path:
        return f"/mod/book/tool/print/index.php?id={cmid}"
    return raw


def _detect_question_kind(qdiv: Tag) -> str:
    raw_classes = qdiv.get("class")
    classes: list[str] = raw_classes if isinstance(raw_classes, list) else []
    for cls in classes:
        if cls not in _IGNORED_QUE_CLASSES:
            return cls
    return "question"


def _parse_quiz_choices(qdiv: Tag) -> tuple[MoodleQuizChoice, ...]:
    choices: list[MoodleQuizChoice] = []
    for opt in qdiv.select(".answer > div"):
        inp = opt.select_one("input[type='radio'], input[type='checkbox']")
        selected = inp is not None and inp.has_attr("checked")
        raw_classes = opt.get("class")
        classes: list[str] = raw_classes if isinstance(raw_classes, list) else []
        verdict = ""
        if "correct" in classes:
            verdict = "correct"
        elif "incorrect" in classes:
            verdict = "incorrect"

        text = _clean(opt.get_text(" ", strip=True))
        if not text:
            continue
        choices.append(
            MoodleQuizChoice(
                text=text,
                selection=SelectionState.SELECTED if selected else SelectionState.UNSELECTED,
                verdict=verdict,
            )
        )
    return tuple(choices)


def _extract_pluginfile_images(node: Tag) -> tuple[str, ...]:
    seen: set[str] = set()
    urls: list[str] = []
    for img in node.select("img[src*='pluginfile.php']"):
        src = str(img.get("src") or "").strip()
        if src and src not in seen:
            seen.add(src)
            urls.append(src)
    return tuple(urls)


def parse_moodle_quiz_review(html: str, url: str) -> MoodleQuizReview | ParseError:
    """Parse a finished Moodle /mod/quiz/review.php page into structured study Q&A."""
    if not html.strip():
        return ParseError(source=url, message="Empty HTML response.")

    soup = BeautifulSoup(html, "html.parser")
    heading = soup.select_one(".page-header-headings h1, #page-header h1, h1")
    title = _clean(heading.get_text(" ", strip=True)) if heading is not None else "Quiz Review"

    summary_rows: list[tuple[str, str]] = []
    for tr in soup.select("table.quizreviewsummary tr"):
        th = tr.select_one("th")
        td = tr.select_one("td")
        if th is None or td is None:
            continue
        label = _clean(th.get_text(" ", strip=True))
        value = _clean(td.get_text(" ", strip=True))
        if label and value:
            summary_rows.append((label, value))

    qdivs = soup.select(".que")
    if not qdivs:
        return ParseError(
            source=url,
            message="No quiz review questions found (attempt may not be reviewable).",
        )

    questions: list[MoodleQuizQuestionReview] = []
    for idx, qdiv in enumerate(qdivs, start=1):
        no_el = qdiv.select_one(".info .no")
        state_el = qdiv.select_one(".info .state")
        grade_el = qdiv.select_one(".info .grade")
        qtext_el = qdiv.select_one(".qtext")
        outcome_el = qdiv.select_one(".outcome")

        number = _clean(no_el.get_text(" ", strip=True)) if no_el is not None else f"Questão {idx}"
        state = _clean(state_el.get_text(" ", strip=True)) if state_el is not None else ""
        grade = _clean(grade_el.get_text(" ", strip=True)) if grade_el is not None else ""
        prompt_md = html_to_markdown(qtext_el) if qtext_el is not None else ""
        feedback_md = (
            html_to_markdown(outcome_el, skip_title="Feedback") if outcome_el is not None else ""
        )

        questions.append(
            MoodleQuizQuestionReview(
                number=number,
                kind=_detect_question_kind(qdiv),
                state=state,
                grade=grade,
                prompt_markdown=prompt_md,
                choices=_parse_quiz_choices(qdiv),
                feedback_markdown=feedback_md,
                image_urls=_extract_pluginfile_images(qdiv),
            )
        )

    return MoodleQuizReview(
        url=url,
        title=title,
        summary_rows=tuple(summary_rows),
        questions=tuple(questions),
    )


def parse_moodle_book(html: str, url: str) -> MoodleBook | ParseError:
    """Parse a Moodle book print view (all chapters) or single chapter page into Markdown."""
    if not html.strip():
        return ParseError(source=url, message="Empty HTML response.")

    soup = BeautifulSoup(html, "html.parser")
    heading = soup.select_one(".page-header-headings h1, #page-header h1, h1")
    title = _clean(heading.get_text(" ", strip=True)) if heading is not None else "Livro"

    chapters: list[MoodleBookChapter] = []
    chapter_nodes = soup.select(".book_chapter")
    for idx, ch in enumerate(chapter_nodes, start=1):
        ch_head = ch.select_one("h2, h3, h4, .book_chapter_title")
        ch_title = (
            _clean(ch_head.get_text(" ", strip=True)) if ch_head is not None else f"Capítulo {idx}"
        )
        body_md = html_to_markdown(ch, skip_title=ch_title)
        if body_md or ch_title:
            chapters.append(MoodleBookChapter(title=ch_title, body_markdown=body_md))

    if not chapters:
        single = soup.select_one(".book_content, #region-main .generalbox")
        if single is not None:
            body_md = html_to_markdown(single, skip_title=title)
            if body_md:
                chapters.append(MoodleBookChapter(title=title, body_markdown=body_md))

    if not chapters:
        return ParseError(source=url, message="No book chapters found in Moodle page.")

    return MoodleBook(url=url, title=title, chapters=tuple(chapters))
