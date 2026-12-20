"""Unit tests for the standard-library Markdown renderer."""

from __future__ import annotations

import unittest

from views.markdown_renderer import render_inline, render_markdown


class TestMarkdownRenderer(unittest.TestCase):
    def test_headings_h1_through_h4_and_non_heading_h5(self) -> None:
        rendered = render_markdown(
            "# Heading 1\n"
            "## Heading 2\n"
            "### Heading 3\n"
            "#### Heading 4\n"
            "##### Not a heading"
        )
        self.assertEqual(
            rendered,
            "\n".join(
                [
                    "<h1>Heading 1</h1>",
                    "<h2>Heading 2</h2>",
                    "<h3>Heading 3</h3>",
                    "<h4>Heading 4</h4>",
                    "<p>##### Not a heading</p>",
                ]
            ),
        )

    def test_unordered_and_ordered_lists_and_transitions(self) -> None:
        rendered = render_markdown(
            "Intro line 1\n"
            "Intro line 2\n"
            "- Bullet dash\n"
            "* Bullet star\n"
            "1. First ordered\n"
            "2. Second ordered\n"
            "Trailing paragraph"
        )
        self.assertEqual(
            rendered,
            "\n".join(
                [
                    "<p>Intro line 1 Intro line 2</p>",
                    "<ul>",
                    "<li>Bullet dash</li>",
                    "<li>Bullet star</li>",
                    "</ul>",
                    "<ol>",
                    "<li>First ordered</li>",
                    "<li>Second ordered</li>",
                    "</ol>",
                    "<p>Trailing paragraph</p>",
                ]
            ),
        )

    def test_block_transitions_with_headings_blank_lines_and_eof_lists(self) -> None:
        rendered = render_markdown(
            "Paragraph before heading\n"
            "## Mid Heading\n"
            "- List item before heading\n"
            "### Another Heading\n\n"
            "1. Item before blank line\n\n"
            "- Final item at EOF"
        )
        self.assertEqual(
            rendered,
            "\n".join(
                [
                    "<p>Paragraph before heading</p>",
                    "<h2>Mid Heading</h2>",
                    "<ul>",
                    "<li>List item before heading</li>",
                    "</ul>",
                    "<h3>Another Heading</h3>",
                    "<ol>",
                    "<li>Item before blank line</li>",
                    "</ol>",
                    "<ul>",
                    "<li>Final item at EOF</li>",
                    "</ul>",
                ]
            ),
        )

    def test_inline_formatting_and_html_escaping(self) -> None:
        rendered = render_inline(
            'Use **bold**, `code`, and <script>alert("x")</script> & <b>tag</b>.'
        )
        self.assertEqual(
            rendered,
            "Use <strong>bold</strong>, <code>code</code>, and "
            "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; "
            "&lt;b&gt;tag&lt;/b&gt;.",
        )

    def test_markdown_links_and_bare_urls_with_trailing_punctuation(self) -> None:
        rendered = render_markdown(
            "Read [Affordable](https://example.com/docs) or visit "
            "https://example.com/a.,; and (https://example.org/path)."
        )
        self.assertEqual(
            rendered,
            '<p>Read <a href="https://example.com/docs" target="_blank" '
            'rel="noopener noreferrer">Affordable</a> or visit '
            '<a href="https://example.com/a" target="_blank" '
            'rel="noopener noreferrer">https://example.com/a</a>.,; and ('
            '<a href="https://example.org/path" target="_blank" '
            'rel="noopener noreferrer">https://example.org/path</a>).</p>',
        )

    def test_non_http_markdown_link_is_not_converted_to_anchor(self) -> None:
        rendered = render_inline("[bad](javascript:alert(1))")
        self.assertNotIn("<a ", rendered)
        self.assertEqual(rendered, "[bad](javascript:alert(1))")

    def test_empty_and_whitespace_only_input(self) -> None:
        self.assertEqual(render_markdown(""), "")
        self.assertEqual(render_markdown("   \n\n\t\n"), "")


if __name__ == "__main__":
    unittest.main()
