"""Walking a document body into atomic blocks, and resolving note links.
Moved verbatim from parsers/__init__.py."""

import posixpath
from urllib.parse import unquote, urlsplit

from bs4 import NavigableString, Tag
from bs4.element import PreformattedString

from .text import NOTE_LINK_PREFIXES, clean, href_fragment


def anchor_ids(element: Tag) -> list[str]:
    """IDs on the element and its descendants, outermost first."""
    return [a["id"] for a in [element, *element.find_all(id=True)] if a.get("id")]


def is_body(child: Tag, classes: set[str]) -> bool:
    if child.name in {"p", "pre", "table"} or "poem" in classes:
        return True
    if child.name == "div":
        return "pre" in classes
    return child.name == "li" and not child.find(["p", "table", "ul", "ol"])


def blocks(node: Tag):
    """Yield atomic blocks once, including non-paragraph verse and notes."""
    for child in node.children:
        if isinstance(child, PreformattedString):
            continue  # comments, CDATA and processing instructions are not text
        if isinstance(child, NavigableString):
            if clean(str(child)):
                yield "text", child
            continue
        classes = set(child.get("class", []))
        if child.name in {"script", "style", "nav", "header", "footer", "svg"} or classes & {
            "pg-boilerplate", "x-ebookmaker-cover", "x-ebookmaker-pageno", "pagenum"
        }:
            yield "excluded", child
        elif classes & {"footnote", "note"}:
            yield "note", child
        elif child.name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            yield "heading", child
        elif "xhtml_center" in classes:
            yield "title", child
        elif child.name == "a" and child.get("href") and href_fragment(child["href"]).startswith(NOTE_LINK_PREFIXES):
            yield "note_link", child
        elif is_body(child, classes):
            yield "body", child
        elif child.name in {"img", "hr", "br"}:
            yield "excluded", child
        else:
            yield from blocks(child)


def resolve_href(href: str, target: str) -> str | None:
    parsed = urlsplit(target)
    if parsed.scheme or not parsed.fragment:
        return None
    path = posixpath.normpath(posixpath.join(posixpath.dirname(href), unquote(parsed.path))) if parsed.path else href
    return path + "#" + unquote(parsed.fragment)
