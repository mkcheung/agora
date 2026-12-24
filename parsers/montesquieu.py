"""Montesquieu's Spirit of Laws from the audited OLL edition (oll837, oll838).
Moved verbatim from parsers/__init__.py."""

import re
from collections import Counter
from copy import copy

from bs4 import BeautifulSoup, NavigableString, Tag
from bs4.element import PreformattedString
from langchain_core.documents import Document

from .metadata import BLOCK_ONLY_METADATA, block_metadata, locator
from .text import clean, href_fragment, roman_to_int, table_text

MONTESQUIEU_AUTHOR = "Charles Louis de Secondat, Baron de Montesquieu"
MONTESQUIEU_TITLE = "The Spirit of Laws"
OLL_EDITIONS = {
    "montesquieu-complete-works-vol-1-the-spirit-of-laws": ("oll837", 1, "Montesquieu_0171-01.html", 1, 19),
    "montesquieu-complete-works-vol-2-the-spirit-of-laws": ("oll838", 2, "Montesquieu_0171-02.html", 20, 31),
}
OLL_BOOK_RE = re.compile(r"^BOOK\s+([IVXLCDM]+)\s*\.?\s*:?\s*(.*)$")
OLL_CHAPTER_RE = re.compile(r"^CHAP\.?\s+([IVXLCDM]+)\s*\.?\s*:?\s*(.*)$")


def _parse_montesquieu(book, edition, report):
    """Read the audited OLL edition without changing Gutenberg traversal or cleanup."""
    source_id, volume, href, first_book, last_book = edition
    creators = book.get_metadata("DC", "creator")
    if len(creators) != 1 or clean(creators[0][0]) != MONTESQUIEU_AUTHOR:
        raise ValueError("Unexpected Montesquieu edition author")
    if [clean(v) for v, _ in book.get_metadata("DC", "publisher")] != ["oll.libertyfund.org"]:
        raise ValueError("Unexpected Montesquieu edition publisher")
    pages = [book.get_item_with_id(ident) for ident, linear in book.spine if linear != "no"]
    bodies = [item for item in pages if item is not None and item.file_name == href]
    if len(bodies) != 1:
        raise ValueError("Expected exactly one registered OLL body in the reading spine")
    soup = BeautifulSoup(bodies[0].get_content(), "html.parser")
    positions = {id(node): n for n, node in enumerate(soup.descendants, 1)}
    documents, owners, exclusions = [], {}, []
    base = {"author": MONTESQUIEU_AUTHOR, "work": MONTESQUIEU_TITLE,
            "source_id": source_id, "work_id": source_id + ":main", "volume": f"Volume {volume}"}

    def excluded(reason, element):
        exclusions.append({"reason": reason, "source_href": href,
                           "source_block": positions[id(element)], "preview": clean(element.get_text())[:100]})

    def blocks_in(node, headings=False):
        # Yield each visible block once; poems retain their line breaks and attribution closers.
        for child in node.children:
            if isinstance(child, PreformattedString):
                continue  # comments, CDATA and processing instructions are not text (as in blocks())
            if isinstance(child, NavigableString):
                if clean(str(child)):
                    yield child
                continue
            classes = set(child.get("class", []))
            if child.name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
                if headings:
                    yield child
                continue
            if classes & {"pb", "trailer"} or {"type-footnote", "note"} <= classes:
                continue
            if child.name == "a" and ("footnote-link" in classes or child.get("href", "").endswith("_ref")):
                continue
            if child.name in {"p", "table"} or "bibl" in classes or child.name == "ul" and "poem" in classes:
                yield child
            else:
                yield from blocks_in(child, headings)

    def text_of(element):
        if isinstance(element, NavigableString):
            return clean(str(element))
        node = copy(element)
        for noise in node.select(".pb, a.footnote-link, a[href$='_ref']"):
            noise.decompose()
        if node.name == "ul" and "poem" in node.get("class", []):
            lines = []
            for line in node.find_all("li"):
                own = copy(line)
                for nested in own.find_all("ul"):
                    nested.decompose()
                if text := clean(own.get_text()):
                    lines.append(text)
            return "\n".join(lines)
        if node.name == "table":
            return table_text(node)
        # Inline markup must not introduce spaces into a word or before punctuation.
        return clean(node.get_text())

    def make_doc(element, text, meta, kind):
        anchor = element.get("id") if isinstance(element, Tag) else None
        doc = Document(page_content=text, metadata=block_metadata(meta, href, positions[id(element)], kind, anchor))
        if isinstance(element, Tag):
            for link in element.select("a.footnote-link[href]"):
                target = href_fragment(link["href"])
                if target in owners:
                    raise ValueError(f"Repeated selected OLL note reference: {target}")
                owners[target] = doc
        return doc

    prefaces = soup.select(".type-preface") if volume == 1 else []
    if volume == 1 and len(prefaces) != 1:
        raise ValueError("Expected exactly one Montesquieu preface")
    chapters = soup.select(".type-chapter")
    if len(chapters) != (317 if volume == 1 else 287):
        raise ValueError("Unexpected OLL chapter coverage")
    parts = [part for part in soup.select(".type-part") if any(
        clean(h.get_text()) == "THE SPIRIT OF LAWS." for h in part.find_all("h2", recursive=False))]
    if len(parts) != 1:
        raise ValueError("Expected exactly one OLL work body")
    coverage = {}
    for root in [*prefaces, *parts]:
        meta = dict(base)
        if any(root is preface for preface in prefaces):
            meta["heading"] = "PREFACE"
        paragraph = 0
        for element in blocks_in(root, headings=True):
            if isinstance(element, Tag) and element.name.startswith("h"):
                heading = clean(element.get_text())
                if book_heading := OLL_BOOK_RE.fullmatch(heading):
                    meta = dict(base, book="Book " + book_heading[1])
                    paragraph = 0
                elif chapter := OLL_CHAPTER_RE.fullmatch(heading):
                    if "book" not in meta:
                        raise ValueError("OLL chapter without book")
                    number = roman_to_int(meta["book"].split()[1])
                    chapter_number = roman_to_int(chapter[1])
                    coverage.setdefault(number, []).append(chapter_number)
                    meta.pop("chapter_title", None)
                    meta.update(chapter=chapter_number)
                    if chapter[2].strip():
                        meta["chapter_title"] = chapter[2].strip()
                    paragraph = 0
                elif heading not in {"PREFACE.", "THE SPIRIT OF LAWS."}:
                    raise ValueError(f"Unrecognized selected OLL heading: {heading}")
                continue
            text = text_of(element)
            if not text:
                raise ValueError("Empty selected OLL block")
            paragraph += 1
            metadata = dict(meta, paragraph=paragraph)
            metadata["locator"] = locator(metadata, paragraph)
            kind = "verse" if isinstance(element, Tag) and "poem" in element.get("class", []) else "prose"
            if kind == "verse" and "chapter" not in metadata and "heading" not in metadata:
                metadata.update(heading="EPIGRAPH", division_title="Epigraph")
            if isinstance(element, Tag) and element.name == "table":
                kind = "table"
            documents.append(make_doc(element, text, metadata, kind))
    if sorted(coverage) != list(range(first_book, last_book + 1)) or any(
            values != list(range(1, len(values) + 1)) for values in coverage.values()):
        raise ValueError("Missing, repeated or unordered OLL book/chapter")

    pending = list(soup.select("div.type-footnote.note"))
    expected_notes = 707 if volume == 1 else 1335
    if len(pending) != expected_notes:
        raise ValueError("Unexpected OLL note coverage")
    excluded_ids = ({f"lf0171-01_footnote_nt_{n:03}" for n in range(1, 5)} if volume == 1
                    else {"lf0171-02_footnote_nt_1335"})
    uncertain = {"lf0171-01_footnote_nt_150", "lf0171-01_footnote_nt_484", "lf0171-01_footnote_nt_651"}
    selected_notes = []
    for note in pending:
        if note.get("id") in excluded_ids:
            excluded("other author/editor note", note)
        else:
            selected_notes.append(note)
    pending = selected_notes
    while pending:
        unresolved = []
        for note in pending:
            owner = owners.get(note.get("id"))
            if owner is None:
                unresolved.append(note)
                continue
            parts = [text_of(part) for part in blocks_in(note)]
            text = "\n".join(part for part in parts if part)
            if not text:
                raise ValueError("Empty selected OLL note")
            meta = {k: v for k, v in owner.metadata.items() if k not in BLOCK_ONLY_METADATA}
            meta.update(reference_block_id=owner.metadata["block_id"],
                        locator=f"Note {note['id']} to {owner.metadata['locator']}")
            if note["id"] in uncertain:
                meta["textual_uncertainty"] = True
            if note.select_one(".poem") is not None:
                meta["literary_form"] = "verse"
            documents.append(make_doc(note, text, meta, "note"))
        if len(unresolved) == len(pending):
            raise ValueError(f"Unresolved selected OLL notes: {[note.get('id') for note in unresolved]}")
        pending = unresolved
    for element in soup.select(".type-toc, .pb, .trailer"):
        excluded("navigation/pagination/end marker", element)
    eulogium = soup.find(id="lf0171-01_head_001")
    if eulogium is not None:
        excluded("D'Alembert eulogium", eulogium.parent)
    if report is not None:
        report.update(source_id=source_id, profile="montesquieu", blocks=len(documents),
                      works=[MONTESQUIEU_TITLE], chapter_counts=coverage,
                      exclusions=dict(Counter(loc["reason"] for loc in exclusions)), excluded_locations=exclusions)
    return documents
