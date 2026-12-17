"""Minimal standard-library Markdown to HTML renderer for the user guide."""

from __future__ import annotations

import html
import re

HEADING_RE = re.compile(r"^(#{1,4})\s+(.*)$")
ORDERED_ITEM_RE = re.compile(r"^\d+\.\s+(.*)$")
UNORDERED_ITEM_RE = re.compile(r"^[-*]\s+(.*)$")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
CODE_RE = re.compile(r"`([^`]+)`")
LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
BARE_URL_RE = re.compile(r"(?<!href=\")(?<!>)(https?://[^\s<)]+)")


def render_inline(text: str) -> str:
    escaped = html.escape(text, quote=True)
    escaped = CODE_RE.sub(r"<code>\1</code>", escaped)
    escaped = BOLD_RE.sub(r"<strong>\1</strong>", escaped)
    escaped = LINK_RE.sub(
        r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>', escaped
    )
    escaped = BARE_URL_RE.sub(
        lambda match: _wrap_bare_url(match.group(1)),
        escaped,
    )
    return escaped


def _wrap_bare_url(url: str) -> str:
    trailing = ""
    while url and url[-1] in ".,;":
        trailing = url[-1] + trailing
        url = url[:-1]
    return f'<a href="{url}" target="_blank" rel="noopener noreferrer">{url}</a>{trailing}'


def render_markdown(markdown_text: str) -> str:
    """Convert headings, lists, paragraphs, and inline formatting into safe HTML."""
    output: list[str] = []
    paragraph_lines: list[str] = []
    active_list: str | None = None

    def flush_paragraph() -> None:
        if paragraph_lines:
            joined = " ".join(paragraph_lines)
            output.append(f"<p>{render_inline(joined)}</p>")
            paragraph_lines.clear()

    def close_list() -> None:
        nonlocal active_list
        if active_list is not None:
            output.append(f"</{active_list}>")
            active_list = None

    for raw_line in markdown_text.splitlines():
        line = raw_line.strip()
        if not line:
            flush_paragraph()
            close_list()
            continue

        heading_match = HEADING_RE.match(line)
        if heading_match:
            flush_paragraph()
            close_list()
            level = len(heading_match.group(1))
            output.append(f"<h{level}>{render_inline(heading_match.group(2))}</h{level}>")
            continue

        unordered_match = UNORDERED_ITEM_RE.match(line)
        if unordered_match:
            flush_paragraph()
            if active_list != "ul":
                close_list()
                output.append("<ul>")
                active_list = "ul"
            output.append(f"<li>{render_inline(unordered_match.group(1))}</li>")
            continue

        ordered_match = ORDERED_ITEM_RE.match(line)
        if ordered_match:
            flush_paragraph()
            if active_list != "ol":
                close_list()
                output.append("<ol>")
                active_list = "ol"
            output.append(f"<li>{render_inline(ordered_match.group(1))}</li>")
            continue

        close_list()
        paragraph_lines.append(line)

    flush_paragraph()
    close_list()
    return "\n".join(output)
