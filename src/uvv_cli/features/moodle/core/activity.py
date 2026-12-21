"""Pure parser for Moodle activity detail pages (assign, quiz, page, folder, forum, book)."""

import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from bs4.element import Tag

from uvv_cli.kernel.errors import ParseError
from uvv_cli.kernel.html_markdown import html_to_markdown
from uvv_cli.kernel.moodle import MoodleActivityDetail, MoodleAttachment

_WS_RE = re.compile(r"\s+")
_MOD_URL_RE = re.compile(r"/mod/([a-z0-9_]+)/", re.IGNORECASE)


def _clean(text: str) -> str:
    return _WS_RE.sub(" ", text.replace("\xa0", " ")).strip()


def _detect_kind(url: str, soup: BeautifulSoup) -> str:
    match = _MOD_URL_RE.search(urlparse(url).path)
    if match is not None:
        return match.group(1).lower()

    body = soup.body
    if body is not None:
        raw_classes = body.get("class")
        classes: list[str] = raw_classes if isinstance(raw_classes, list) else []
        for cls in classes:
            if cls.startswith("path-mod-"):
                return cls.removeprefix("path-mod-")
    return "activity"


def _extract_title(soup: BeautifulSoup, main: Tag, kind: str) -> str:
    for selector in (
        ".page-header-headings h1",
        "#page-header h1",
        "#region-main h1",
        "#region-main h2",
    ):
        node = soup.select_one(selector)
        if node is not None:
            text = _clean(node.get_text(" ", strip=True))
            if text:
                return text

    heading = main.select_one("h1, h2")
    if heading is not None:
        text = _clean(heading.get_text(" ", strip=True))
        if text:
            return text

    if soup.title is not None:
        text = _clean(soup.title.get_text(" ", strip=True))
        if text:
            return text
    return kind.title()


def _extract_dates(main: Tag) -> tuple[str, ...]:
    dates_box = main.select_one(".activity-dates, [data-region='activity-dates']")
    if dates_box is None:
        return ()

    items: list[str] = []
    for child in dates_box.find_all("div", recursive=False):
        text = _clean(child.get_text(" ", strip=True))
        if text:
            items.append(text)
    if not items:
        fallback = _clean(dates_box.get_text(" ", strip=True))
        if fallback:
            items.append(fallback)
    return tuple(items)


def _extract_forum_markdown(main: Tag) -> str:
    posts = main.select("article.forum-post-container")
    if posts:
        blocks: list[str] = []
        for post in posts:
            subj_el = post.select_one("h3, .subject")
            body_el = post.select_one(".post-content-container, .posting")
            subj = _clean(subj_el.get_text(" ", strip=True)) if subj_el is not None else ""
            body = html_to_markdown(body_el, skip_title=subj) if body_el is not None else ""
            if subj and body:
                blocks.append(f"### {subj}\n\n{body}")
            elif body:
                blocks.append(body)
        if blocks:
            return "\n\n---\n\n".join(blocks)

    seen_urls: set[str] = set()
    discussions: list[str] = []
    for link in main.select("a[href*='discuss.php?d=']"):
        href = str(link.get("href") or "").strip()
        if not href or "&parent=" in href or href in seen_urls:
            continue
        seen_urls.add(href)
        label = _clean(link.get_text(" ", strip=True))
        if label:
            discussions.append(f"- [{label}]({href})")
    return "\n".join(discussions)


def _extract_body_markdown(main: Tag, kind: str, title: str) -> str:
    if kind == "folder":
        intro = main.select_one("#intro, .activity-description")
        return html_to_markdown(intro, skip_title=title) if intro is not None else ""
    if kind == "forum":
        forum_md = _extract_forum_markdown(main)
        if forum_md:
            return forum_md

    selectors = (
        "#intro",
        ".activity-description",
        ".book_content",
        ".box.generalbox.centerclearfix",
        ".box.generalbox",
    )
    for selector in selectors:
        node = main.select_one(selector)
        if node is not None:
            rendered = html_to_markdown(node, skip_title=title)
            if rendered:
                return rendered
    return ""


def _classify_attachment_area(href: str) -> str:
    low = href.lower()
    if "assignsubmission_" in low:
        return "submission"
    if "assignfeedback_" in low:
        return "feedback"
    if "introattachment" in low or "/intro/" in low:
        return "instruction"
    return "resource"


def _extract_attachments(main: Tag) -> tuple[MoodleAttachment, ...]:
    seen: set[str] = set()
    attachments: list[MoodleAttachment] = []
    for link in main.select("a[href*='pluginfile.php']"):
        href = str(link.get("href") or "").strip()
        if not href or href in seen:
            continue
        seen.add(href)
        name = _clean(link.get_text(" ", strip=True))
        if not name:
            name = urlparse(href).path.rsplit("/", 1)[-1]
        attachments.append(
            MoodleAttachment(
                name=name,
                url=href,
                area=_classify_attachment_area(href),
            )
        )
    return tuple(attachments)


def _extract_table_cell_value(cell: Tag) -> str | None:
    if cell.select_one(".commentscontainer") is not None:
        count_node = cell.select_one(".comment-link-count")
        count = _clean(count_node.get_text(" ", strip=True)) if count_node is not None else "0"
        return None if count == "0" else f"{count} comentário(s)"

    full_node = cell.select_one(".hidefull")
    if full_node is not None:
        text = html_to_markdown(full_node)
        if text:
            return text

    summary_node = cell.select_one(".plugincontentsummary")
    if summary_node is not None:
        text = html_to_markdown(summary_node)
        if text:
            return text

    return _clean(cell.get_text(" ", strip=True))


def _extract_status_rows(main: Tag) -> tuple[tuple[str, str], ...]:
    rows: list[tuple[str, str]] = []
    seen_keys: set[tuple[str, str]] = set()
    for table in main.select("table.generaltable"):
        for tr in table.select("tr"):
            th = tr.select_one("th")
            td = tr.select_one("td")
            if th is None or td is None:
                continue
            label = _clean(th.get_text(" ", strip=True))
            if not label:
                continue
            value = _extract_table_cell_value(td)
            if not value or value == "-":
                continue
            pair = (label, value)
            if pair not in seen_keys:
                seen_keys.add(pair)
                rows.append(pair)
    return tuple(rows)


def _extract_quiz_info(main: Tag, kind: str) -> tuple[str, ...]:
    if kind != "quiz":
        return ()

    items: list[str] = []
    for p in main.select(".quizinfo p, #feedback h3"):
        text = _clean(p.get_text(" ", strip=True))
        if text and text not in items:
            items.append(text)
    for link in main.select("a[href*='review.php']"):
        href = str(link.get("href") or "").strip()
        if href:
            entry = f"Revisão de tentativa: {href}"
            if entry not in items:
                items.append(entry)
    return tuple(items)


def parse_moodle_activity(html: str, url: str) -> MoodleActivityDetail | ParseError:
    """Parse a Moodle activity view page (/mod/assign, /mod/quiz, /mod/page, /mod/folder, etc.)."""
    if not html.strip():
        return ParseError(source=url, message="Empty HTML response.")

    soup = BeautifulSoup(html, "html.parser")
    main = soup.select_one("#region-main") or soup.body
    if main is None:
        return ParseError(source=url, message="Moodle main region not found.")

    kind = _detect_kind(url, soup)
    title = _extract_title(soup, main, kind)
    dates = _extract_dates(main)
    body_markdown = _extract_body_markdown(main, kind, title)
    attachments = _extract_attachments(main)
    status_rows = _extract_status_rows(main)
    quiz_info = _extract_quiz_info(main, kind)

    return MoodleActivityDetail(
        url=url,
        kind=kind,
        title=title,
        dates=dates,
        body_markdown=body_markdown,
        attachments=attachments,
        status_rows=status_rows,
        quiz_info=quiz_info,
    )
