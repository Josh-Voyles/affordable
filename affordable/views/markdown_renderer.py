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


def _match_list_item(line: str) -> tuple[str, str] | None:
    unordered_match = UNORDERED_ITEM_RE.match(line)
    if unordered_match:
        return ("ul", unordered_match.group(1))
    ordered_match = ORDERED_ITEM_RE.match(line)
    if ordered_match:
        return ("ol", ordered_match.group(1))
    return None


class _MarkdownBlockBuilder:
    def __init__(self) -> None:
        self.output: list[str] = []
        self.paragraph_lines: list[str] = []
        self.active_list: str | None = None

    def flush_paragraph(self) -> None:
        if self.paragraph_lines:
            joined = " ".join(self.paragraph_lines)
            self.output.append(f"<p>{render_inline(joined)}</p>")
            self.paragraph_lines.clear()

    def close_list(self) -> None:
        if self.active_list is not None:
            self.output.append(f"</{self.active_list}>")
            self.active_list = None

    def append_list_item(self, list_tag: str, text: str) -> None:
        self.flush_paragraph()
        if self.active_list != list_tag:
            self.close_list()
            self.output.append(f"<{list_tag}>")
            self.active_list = list_tag
        self.output.append(f"<li>{render_inline(text)}</li>")

    def append_line(self, raw_line: str) -> None:
        line = raw_line.strip()
        if not line:
            self.flush_paragraph()
            self.close_list()
            return

        heading_match = HEADING_RE.match(line)
        if heading_match:
            self.flush_paragraph()
            self.close_list()
            level = len(heading_match.group(1))
            self.output.append(
                f"<h{level}>{render_inline(heading_match.group(2))}</h{level}>"
            )
            return

        list_item = _match_list_item(line)
        if list_item is not None:
            self.append_list_item(*list_item)
            return

        self.close_list()
        self.paragraph_lines.append(line)

    def render(self) -> str:
        self.flush_paragraph()
        self.close_list()
        return "\n".join(self.output)


def render_markdown(markdown_text: str) -> str:
    """Convert headings, lists, paragraphs, and inline formatting into safe HTML."""
    builder = _MarkdownBlockBuilder()
    for raw_line in markdown_text.splitlines():
        builder.append_line(raw_line)
    return builder.render()
