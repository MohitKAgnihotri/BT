"""Safe, local-only Markdown rendering and data-only textual diffs."""
from difflib import SequenceMatcher
from html import escape

import bleach
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt


_PARSER = MarkdownIt("commonmark", {"html": False}).enable("table")
_PARSER.renderer.rules["image"] = lambda tokens, idx, options, env: escape(
    tokens[idx].content, quote=False)
_TAGS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "strong",
         "em", "a", "pre", "code", "blockquote", "hr", "br", "table", "thead",
         "tbody", "tr", "th", "td"}


def render_fragment(markdown: str) -> tuple[str, str]:
    html = bleach.clean(_PARSER.render(markdown), tags=_TAGS,
                        attributes={"a": ["href", "title"], "ol": ["start"]},
                        protocols={"http", "https", "mailto"}, strip=True)
    return html, BeautifulSoup(html, "html.parser").get_text().replace("\r\n", "\n")


def prose_text(markdown: str) -> str:
    return " ".join(child.content if child.type == "text" else " "
                    for token in _PARSER.parse(markdown) if token.type == "inline"
                    for child in token.children or [])


def render_document(document) -> list[dict]:
    if getattr(document, "kind", None) == "rich":
        from .rich_rendering import render_rich_document
        return render_rich_document(document)
    return [{"section_id": s.id, "order": s.order, "html": render_fragment(
        document.markdown[s.start:s.end])[0], "text": s.text}
        for s in document.sections]


def diff_text(before: str, after: str) -> list[dict]:
    old, new = before.splitlines(keepends=True), after.splitlines(keepends=True)
    result = []
    for tag, a, b, c, d in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag in {"replace", "delete"}:
            result.append({"op": "delete", "text": "".join(old[a:b])})
        if tag == "equal":
            result.append({"op": "equal", "text": "".join(old[a:b])})
        if tag in {"replace", "insert"}:
            result.append({"op": "insert", "text": "".join(new[c:d])})
    return result
