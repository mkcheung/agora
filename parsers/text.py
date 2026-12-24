"""Text extraction shared by every profile: whitespace, inline and block text, tables,
navigation stripping and roman numerals. Moved verbatim from parsers/__init__.py."""

import textwrap
from copy import copy
from urllib.parse import urlsplit

from bs4 import Tag

ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
# Page numbers, note anchors and note backlinks are navigation, not prose.
NOISE_SELECTOR = ".x-ebookmaker-pageno, .pagenum, .fnanchor, .fnref, .label, .mnumtag"
NAV_LINK_PREFIXES = ("fnanchor", "ref_", "footnote", "linknote-", "linknoteref-")
NOTE_LINK_PREFIXES = ("fnanchor", "ref_")


def br_lines(element):
    """Text with a line break only where the source has <br>; source wrapping is collapsed."""
    node = strip_navigation(copy(element))
    for br in node.find_all("br"):
        br.replace_with("\x00")
    return "\n".join(line for line in (clean(part) for part in node.get_text().split("\x00")) if line)


def clean(text: str) -> str:
    return " ".join(text.split())


def clean_lines(text: str) -> str:
    """Normalise whitespace within each line and drop blank lines."""
    return "\n".join(line for line in map(clean, text.splitlines()) if line)


def href_fragment(href: str) -> str:
    return urlsplit(href).fragment.lower()


def is_verse(element: Tag) -> bool:
    return "poem" in element.get("class", []) or element.select_one(".poem") is not None


def strip_navigation(node: Tag) -> Tag:
    """Remove page numbers and note anchors/backlinks from ``node`` in place."""
    for noise in node.select(NOISE_SELECTOR):
        noise.decompose()
    for link in node.find_all("a", href=True):
        if link.decomposed:
            continue  # nested in a link removed above (html.parser keeps nested <a>)
        if href_fragment(link["href"]).startswith(NAV_LINK_PREFIXES):
            link.decompose()
    return node


def roman_to_int(numeral: str) -> int:
    if numeral.isdigit():
        return int(numeral)
    numeral = numeral.upper()
    return sum(-ROMAN[a] if ROMAN.get(b, 0) > ROMAN[a] else ROMAN[a]
               for a, b in zip(numeral, numeral[1:] + " "))


def table_text(table: Tag) -> str:
    """Label each data row so table chunks retain the column meanings."""
    rows = [[clean(c.get_text(" ")) for c in row.find_all(["td", "th"], recursive=False)]
            for row in table.find_all("tr")]
    if not rows:
        raise ValueError("Selected table has no rows")
    if any(int(c.get("colspan", 1)) != 1 or int(c.get("rowspan", 1)) != 1
           for c in table.find_all(["td", "th"])):
        raise ValueError("Selected table needs an explicit spanning-cell profile")
    if all(len(row) == 1 for row in rows):
        return "\n".join(row[0] for row in rows if row[0])
    headers = rows[0]
    if any(len(row) != len(headers) for row in rows):
        raise ValueError("Selected table has inconsistent column counts")
    return "\n".join(" | ".join(f"{headers[i] or 'Item'}: {value}"
                               for i, value in enumerate(row))
                     for row in rows[1:] if any(row))


def block_text(element: Tag) -> str:
    element = strip_navigation(copy(element))
    if element.name == "table":
        return table_text(element)
    if element.name == "pre":
        return preserved_lines(element)
    tables = element.find_all("table")
    for table in tables:
        table.replace_with("\n" + table_text(table) + "\n")
    verse = is_verse(element)
    if verse:
        for br in element.find_all("br"):
            br.replace_with("\n")
    if verse or tables:
        return clean_lines(element.get_text())
    return inline_text(element)


def inline_text(element, preserve_lines=False):
    """Keep inline words intact; separate only actual line/block boundaries."""
    node = strip_navigation(copy(element))
    for br in node.find_all('br'):
        br.replace_with('\n')
    for tag in node.find_all(['p', 'div', 'li']):
        tag.insert_before('\n')
        tag.insert_after('\n')
    return clean_lines(node.get_text()) if preserve_lines else clean(node.get_text())


def preserved_lines(element):
    if element.name == 'div' and element.find(True):
        raise ValueError('Selected div.pre contains markup')
    node = strip_navigation(copy(element))
    return '\n'.join(line.rstrip() for line in textwrap.dedent(node.get_text()).splitlines()).strip('\n')


def verse_or_inline(element):
    """A verse block keeps its lines; any other block is one line of inline text."""
    return block_text(element) if is_verse(element) else inline_text(element)


def roman_label(number):
    result = ''
    for value, label in ((1000, 'M'), (900, 'CM'), (500, 'D'), (400, 'CD'), (100, 'C'),
                         (90, 'XC'), (50, 'L'), (40, 'XL'), (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')):
        while number >= value:
            result += label
            number -= value
    return result
