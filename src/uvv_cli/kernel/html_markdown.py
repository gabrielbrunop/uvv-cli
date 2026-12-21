"""Pure HTML-to-Markdown converter for rich portal announcements and Word-exported HTML."""

import re
from dataclasses import dataclass
from enum import StrEnum

from bs4.element import Comment, Doctype, NavigableString, ProcessingInstruction, Tag

_WS_RE = re.compile(r"\s+")
_MULTI_SPACE_RE = re.compile(r" {2,}")
_SPACE_BEFORE_PUNCT_RE = re.compile(r" +([,.;:!?)\]])")
_SPACE_AFTER_OPEN_RE = re.compile(r"([(\[]) +")
_EMPTY_BOLD_RE = re.compile(r"\*\*\s*\*\*")
_ADJACENT_BOLD_RE = re.compile(r"\*\*(?=\*\*)")
_ALNUM_RE = re.compile(r"\w")

_SKIP_TAGS = frozenset({"script", "style", "xml", "noscript", "head", "meta", "link"})
_BLOCK_TAGS = frozenset(
    {
        "p",
        "div",
        "section",
        "article",
        "header",
        "footer",
        "main",
        "aside",
        "blockquote",
        "pre",
        "hr",
        "ul",
        "ol",
        "table",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
    }
)
_HEADING_TAGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})


class _InlineStyle(StrEnum):
    BOLD = "bold"
    ITALIC = "italic"


@dataclass(frozen=True, slots=True)
class _GridCell:
    cell_id: int
    text: str
    is_header: bool


def _normalize_ws(text: str) -> str:
    return _WS_RE.sub(" ", text.replace("\xa0", " ")).strip()


def _clean_inline_lines(raw: str) -> str:
    cleaned_lines: list[str] = []
    for raw_line in raw.split("\n"):
        line = _MULTI_SPACE_RE.sub(" ", raw_line)
        line = _ADJACENT_BOLD_RE.sub("", line)
        line = _EMPTY_BOLD_RE.sub(" ", line)
        line = _MULTI_SPACE_RE.sub(" ", line)
        line = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", line)
        line = _SPACE_AFTER_OPEN_RE.sub(r"\1", line)
        line = line.strip()
        if line:
            cleaned_lines.append(line)
    return "\n".join(cleaned_lines)


def _wrap_inline_style(text: str, marker: str) -> str:
    if not _ALNUM_RE.search(text):
        return text
    leading = " " if text.startswith(" ") else ""
    trailing = " " if text.endswith(" ") else ""
    core = text.strip()
    if not core:
        return text
    # Avoid colliding with trailing/leading literal asterisks (e.g. footnote `*` inside `<b>`).
    pre_stars = ""
    post_stars = ""
    if marker in {"*", "**"}:
        stripped_left = core.lstrip("* ")
        pre_stars = core[: len(core) - len(stripped_left)]
        core = stripped_left
        stripped_right = core.rstrip("* ")
        post_stars = core[len(stripped_right) :]
        core = stripped_right
    if not core:
        return text
    return f"{leading}{pre_stars}{marker}{core}{marker}{post_stars}{trailing}"


def _render_inline_node(node: object, active: frozenset[_InlineStyle]) -> str:
    if isinstance(node, (Comment, ProcessingInstruction, Doctype)):
        return ""
    if isinstance(node, NavigableString):
        text = str(node).replace("\xa0", " ")
        return _WS_RE.sub(" ", text)
    if not isinstance(node, Tag):
        return ""

    name = node.name.lower()
    if name in _SKIP_TAGS:
        return ""
    if name == "br":
        return "\n"
    if name == "a":
        inner = _clean_inline_lines("".join(_render_inline_node(c, active) for c in node.children))
        href = str(node.get("href") or "").strip()
        if href.startswith(("http://", "https://", "mailto:")):
            label = inner or href.removeprefix("mailto:")
            return f"[{label}]({href})"
        return inner
    if name in {"strong", "b"}:
        if _InlineStyle.BOLD in active:
            return "".join(_render_inline_node(c, active) for c in node.children)
        inner = "".join(_render_inline_node(c, active | {_InlineStyle.BOLD}) for c in node.children)
        return _wrap_inline_style(inner, "**")
    if name in {"em", "i"}:
        if _InlineStyle.ITALIC in active:
            return "".join(_render_inline_node(c, active) for c in node.children)
        inner = "".join(
            _render_inline_node(c, active | {_InlineStyle.ITALIC}) for c in node.children
        )
        return _wrap_inline_style(inner, "*")

    return "".join(_render_inline_node(c, active) for c in node.children)


def _render_inline(tag: Tag) -> str:
    raw = "".join(_render_inline_node(child, frozenset()) for child in tag.children)
    return _clean_inline_lines(raw)


def _parse_span(raw: object) -> int:
    if raw is None:
        return 1
    try:
        return max(1, int(str(raw).strip()))
    except ValueError:
        return 1


def _direct_table_rows(table: Tag) -> list[Tag]:
    rows: list[Tag] = []
    for child in table.children:
        if not isinstance(child, Tag):
            continue
        name = child.name.lower()
        if name == "tr":
            rows.append(child)
        elif name in {"thead", "tbody", "tfoot"}:
            rows.extend(
                sub for sub in child.children if isinstance(sub, Tag) and sub.name.lower() == "tr"
            )
    return rows


def _consume_active_spans(
    active_spans: dict[int, tuple[int, _GridCell]],
    row: list[_GridCell],
    current_col: int,
) -> int:
    while current_col in active_spans:
        rem, cell = active_spans[current_col]
        row.append(cell)
        if rem <= 1:
            del active_spans[current_col]
        else:
            active_spans[current_col] = (rem - 1, cell)
        current_col += 1
    return current_col


def _expand_table_grid(table: Tag) -> list[list[_GridCell]]:
    raw_rows = _direct_table_rows(table)
    grid: list[list[_GridCell]] = []
    active_spans: dict[int, tuple[int, _GridCell]] = {}
    next_cell_id = 1

    for tr in raw_rows:
        row: list[_GridCell] = []
        col = 0

        for cell_tag in tr.children:
            if not isinstance(cell_tag, Tag) or cell_tag.name.lower() not in {"td", "th"}:
                continue
            col = _consume_active_spans(active_spans, row, col)
            colspan = _parse_span(cell_tag.get("colspan"))
            rowspan = _parse_span(cell_tag.get("rowspan"))
            text = _normalize_ws(_render_inline(cell_tag).replace("\n", " "))
            cell = _GridCell(
                cell_id=next_cell_id,
                text=text,
                is_header=cell_tag.name.lower() == "th",
            )
            next_cell_id += 1
            for offset in range(colspan):
                row.append(cell)
                if rowspan > 1:
                    active_spans[col + offset] = (rowspan - 1, cell)
            col += colspan

        _consume_active_spans(active_spans, row, col)
        if any(c.text for c in row):
            grid.append(row)

    if not grid:
        return []

    max_cols = max(len(r) for r in grid)
    empty = _GridCell(cell_id=0, text="", is_header=False)
    return [r + [empty] * (max_cols - len(r)) for r in grid]


def _header_groups(row: list[_GridCell]) -> tuple[tuple[tuple[int, ...], ...], tuple[str, ...]]:
    groups: list[tuple[int, ...]] = []
    labels: list[str] = []
    col = 0
    while col < len(row):
        cid = row[col].cell_id
        end = col + 1
        while end < len(row) and row[end].cell_id == cid and cid != 0:
            end += 1
        groups.append(tuple(range(col, end)))
        labels.append(row[col].text)
        col = end
    return tuple(groups), tuple(labels)


def _is_banner_row(row: list[_GridCell]) -> str | None:
    non_empty = [c for c in row if c.text]
    if not non_empty:
        return None
    unique_ids = {c.cell_id for c in non_empty}
    if len(unique_ids) == 1 and len(non_empty) >= 2:
        return non_empty[0].text
    return None


def _is_repeated_header(row: list[_GridCell], current_labels: tuple[str, ...]) -> bool:
    if all(c.is_header for c in row if c.text):
        return True
    _, candidate_labels = _header_groups(row)
    if len(candidate_labels) != len(current_labels) or len(current_labels) < 3:
        return False
    trailing_cur = tuple(lbl.lower() for lbl in current_labels[1:])
    trailing_cand = tuple(lbl.lower() for lbl in candidate_labels[1:])
    return trailing_cur == trailing_cand


def _format_cell_md(text: str) -> str:
    return text.replace("|", "\\|").strip()


def _strip_emphasis(text: str) -> str:
    return _normalize_ws(text.replace("**", ""))


def _format_table_section(
    header_groups: tuple[tuple[int, ...], ...],
    header_labels: tuple[str, ...],
    data_rows: list[list[_GridCell]],
) -> str:
    clean_headers = tuple(_strip_emphasis(lbl) for lbl in header_labels)
    if not data_rows:
        joined = " | ".join(lbl for lbl in clean_headers if lbl)
        return f"**{joined}**" if joined else ""

    lines = [
        "| " + " | ".join(_format_cell_md(lbl) for lbl in clean_headers) + " |",
        "| " + " | ".join("---" for _ in clean_headers) + " |",
    ]
    for row in data_rows:
        seen_ids: set[int] = set()
        values: list[str] = []
        for group in header_groups:
            parts: list[str] = []
            spanned_from_prev = False
            for idx in group:
                cell = row[idx]
                if not cell.text:
                    continue
                if cell.cell_id in seen_ids:
                    spanned_from_prev = True
                    continue
                seen_ids.add(cell.cell_id)
                parts.append(cell.text)
            if parts:
                values.append(_format_cell_md(" — ".join(parts)))
            elif spanned_from_prev:
                values.append("—")
            else:
                values.append("")
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def _render_table(table: Tag) -> list[str]:
    grid = _expand_table_grid(table)
    if not grid:
        return []

    blocks: list[str] = []
    cur_groups: tuple[tuple[int, ...], ...] | None = None
    cur_labels: tuple[str, ...] = ()
    cur_rows: list[list[_GridCell]] = []

    def _flush() -> None:
        nonlocal cur_groups, cur_labels, cur_rows
        if cur_groups is not None:
            rendered = _format_table_section(cur_groups, cur_labels, cur_rows)
            if rendered:
                blocks.append(rendered)
        cur_groups = None
        cur_labels = ()
        cur_rows = []

    for row in grid:
        banner = _is_banner_row(row)
        if banner is not None:
            _flush()
            blocks.append(f"### {_strip_emphasis(banner)}")
            continue
        if cur_groups is None:
            cur_groups, cur_labels = _header_groups(row)
            continue
        if _is_repeated_header(row, cur_labels):
            _flush()
            cur_groups, cur_labels = _header_groups(row)
            continue
        cur_rows.append(row)

    _flush()
    return blocks


def _collect_list_items(list_tag: Tag) -> list[str]:
    items: list[str] = []
    for child in list_tag.children:
        if not isinstance(child, Tag):
            continue
        name = child.name.lower()
        if name in {"ul", "ol"}:
            items.extend(_collect_list_items(child))
        elif name == "li":
            text = _render_inline(child).replace("\n", " ")
            text = _MULTI_SPACE_RE.sub(" ", text).strip()
            if text:
                items.append(f"- {text}")
    return items


def _has_block_child(tag: Tag) -> bool:
    return any(isinstance(c, Tag) and c.name.lower() in _BLOCK_TAGS for c in tag.children)


def _render_block_tag(child: Tag, skip_title_norm: str) -> tuple[list[str], bool]:
    name = child.name.lower()
    if name == "hr":
        return ["---"], False
    if name in _HEADING_TAGS:
        heading_text = _normalize_ws(_render_inline(child).replace("**", ""))
        if not heading_text:
            return [], False
        if skip_title_norm and heading_text.lower() == skip_title_norm:
            return [], True
        return [f"### {heading_text}"], False
    if name in {"ul", "ol"}:
        list_items = _collect_list_items(child)
        return (["\n".join(list_items)] if list_items else []), False
    if name == "table":
        return _render_table(child), False
    if name == "p" and not _has_block_child(child):
        para = _render_inline(child)
        return ([para] if para else []), False
    nested, consumed = _render_blocks_with_state(child, skip_title_norm)
    return nested, consumed


def _render_blocks_with_state(container: Tag, skip_title_norm: str) -> tuple[list[str], bool]:
    blocks: list[str] = []
    inline_buf: list[str] = []
    skipped_title = False

    def _flush_inline() -> None:
        if not inline_buf:
            return
        text = _clean_inline_lines("".join(inline_buf))
        inline_buf.clear()
        if text:
            blocks.append(text)

    for child in container.children:
        if isinstance(child, (Comment, ProcessingInstruction, Doctype)):
            continue
        if isinstance(child, NavigableString):
            inline_buf.append(_render_inline_node(child, frozenset()))
            continue
        if not isinstance(child, Tag):
            continue

        name = child.name.lower()
        if name in _SKIP_TAGS:
            continue
        if name not in _BLOCK_TAGS:
            inline_buf.append(_render_inline_node(child, frozenset()))
            continue

        _flush_inline()
        child_blocks, consumed = _render_block_tag(child, "" if skipped_title else skip_title_norm)
        if consumed:
            skipped_title = True
        blocks.extend(child_blocks)

    _flush_inline()
    return blocks, skipped_title


def html_to_markdown(container: Tag, *, skip_title: str = "") -> str:
    """Convert an HTML fragment container into clean, readable Markdown."""
    blocks, _ = _render_blocks_with_state(container, _normalize_ws(skip_title).lower())
    return "\n\n".join(blocks)
