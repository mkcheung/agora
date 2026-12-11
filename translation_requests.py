"""Conservative local validation for reading titles and numbered chapter requests.

These helpers select existing reader sections. They never change the corpus,
translate text, add cost confirmation, or guess a free-form section description.
"""

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class WorkResolution:
    title: str | None
    message: str = ""


@dataclass(frozen=True)
class SectionResolution:
    status: Literal["matched", "clarification_needed", "not_found", "defer", "whole"]
    section_ids: tuple[str, ...] = ()
    reason: str = ""
    clarification: str = ""


def _key(value: str) -> str:
    return " ".join(value.split()).casefold()


def resolve_work_title(requested_title: object, catalog: Mapping | None = None) -> WorkResolution:
    """Accept catalog titles and known author-prefixed aliases, never arbitrary prefixes."""
    if catalog is None:
        from reader import prep_cache_for_translation
        catalog = prep_cache_for_translation()
    aliases: dict[str, set[str]] = defaultdict(set)
    for title, documents in catalog.items():
        names = {title}
        if title == "The Spirit of Laws":
            names.add("The Spirit of the Laws")
        authors = {d.metadata.get("author") for d in documents} - {None, ""}
        for name in names:
            aliases[_key(name)].add(title)
            for author in authors:
                aliases[_key(f"{author}: {name}")].add(title)
                aliases[_key(f"{author.split()[-1]}: {name}")].add(title)
    choices = aliases.get(_key(requested_title), set()) if isinstance(requested_title, str) else set()
    if len(choices) == 1:
        return WorkResolution(next(iter(choices)))
    return WorkResolution(None, "I couldn't match that request to one readable work. Please choose one exact title from the library.")


_ROMAN = re.compile(r"M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})", re.IGNORECASE)
_REFERENCE = re.compile(
    r"\b(?P<field>volumes?|books?|parts?|chapters?|sections?)\s+(?P<first>\d+|[ivxlcdm]+)\b"
    r"(?:\s*(?:[-–—]|to|through)\s*(?P<last>\d+|[ivxlcdm]+)\b)?", re.IGNORECASE,
)
_FINE_SCOPE = re.compile(
    r"§|\b(?:paragraphs?|sentences?|lines?|verses?|pages?|excerpts?|subsections?|"
    r"passages?|words?|halves|half|quarters?|middle|opening|closing|beginning|ending|start|end)\b", re.IGNORECASE,
)
_OMISSION = re.compile(r"\b(?:without|omit(?:ting)?|exclud(?:e|ing)|except|leav(?:e|ing)\s+out|skip(?:ping)?)\b", re.IGNORECASE)
_FIRST_CHAPTER = re.compile(r"\b(?:the\s+)?first\s+chapter\b", re.IGNORECASE)
_ADDITIONAL_NUMBER = re.compile(r"^\s*(?:,|and|or|&)\s*(?:\d+|[ivxlcdm]+)\b", re.IGNORECASE)


def _number(token: object) -> int | None:
    if isinstance(token, bool):
        return None
    text = str(token).strip().upper()
    if len(text) > 12:
        return None
    if text.isascii() and text.isdigit():
        number = int(text)
        return number if number > 0 else None
    if not text or _ROMAN.fullmatch(text) is None:
        return None
    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    return sum(-values[a] if values.get(b, 0) > values[a] else values[a]
               for a, b in zip(text, text[1:] + " "))


def _references(text: str):
    if _FINE_SCOPE.search(text) or _OMISSION.search(text):
        return {}, False, "That request is narrower than a complete reader section."
    if re.search(r"\b(?:chapter|book|part|volume|section)s?\s+-\s*\d|\d+\.\d", text, re.IGNORECASE):
        return {}, False, "Please use a positive whole book, part, volume, or chapter number."
    references = {}
    for match in _REFERENCE.finditer(text):
        field = match["field"].lower().removesuffix("s")
        first, last = _number(match["first"]), _number(match["last"] or match["first"])
        if first is None or last is None or last < first:
            return {}, False, "That numbered reference or range is not valid."
        if field != "chapter" and first != last:
            return {}, False, "Please name one enclosing book, part, or volume at a time."
        if match["last"] is None and re.match(r"^\s*(?:[-–—]|to\b|through\b)", text[match.end():], re.IGNORECASE):
            return {}, False, "Please give both ends of the chapter range."
        if _ADDITIONAL_NUMBER.match(text[match.end():]):
            return {}, False, "Please name one chapter or one contiguous chapter range."
        if field in references and references[field] != (first, last):
            return {}, False, "Please name one chapter or one contiguous chapter range within one book."
        references[field] = first, last
    first_chapter = bool(_FIRST_CHAPTER.search(text))
    unresolved = _FIRST_CHAPTER.sub("", _REFERENCE.sub("", text))
    unresolved = re.sub(r"\b(?:whole|entire|complete)\s+(?:work|book|text)\b", "", unresolved, flags=re.IGNORECASE)
    if re.search(r"\b(?:chapters?|books?|parts?|volumes?|sections?)\b", unresolved, re.IGNORECASE):
        return {}, False, "Please identify the requested section with an explicit book and chapter number."
    if first_chapter and "chapter" in references:
        return {}, False, "Please clarify whether you mean the first chapter or the numbered chapter."
    return references, first_chapter, None


_HIERARCHY = ("volume", "division", "book", "part", "chapter")


def _structural_numbers(metadata):
    """Use actual labels: Smith's 'Part I' is stored in division, not part."""
    result = {}
    for rank, key in enumerate(_HIERARCHY):
        value = metadata.get(key)
        if key == "chapter" and _number(value) is not None:
            result["chapter"] = (_number(value), rank)
        elif isinstance(value, str):
            match = re.fullmatch(r"(Volume|Book|Part|Section)\s+(\d+|[IVXLCDM]+)", value, re.IGNORECASE)
            if match and _number(match[2]) is not None:
                result[match[1].lower()] = (_number(match[2]), rank)
    return result


def _metadata_number(metadata, field):
    return _structural_numbers(metadata).get(field, (None, None))[0]


def _clarify(reason: str) -> SectionResolution:
    return SectionResolution("clarification_needed", reason=reason,
                             clarification="Please name the book or part and one complete chapter or chapter range.")


def _select(references, first_chapter, paragraphs, sections):
    if not references and not first_chapter:
        return SectionResolution("defer")
    candidates = []
    for section in sections:
        metadata = next((d.metadata for d in paragraphs[section.start:section.end]
                         if d.metadata.get("content_type") != "note"), None)
        if metadata is None:
            continue
        if (all(first <= (_metadata_number(metadata, field) or 0) <= last
                for field, (first, last) in references.items())
                and (not first_chapter or _metadata_number(metadata, "chapter") is not None)):
            candidates.append((section, metadata))
    if not candidates:
        return SectionResolution("not_found", reason="That numbered section is not present in this work.")
    if first_chapter and not references:
        # 'The first chapter' means the earliest numbered chapter, not every chapter numbered I.
        return SectionResolution("matched", (min(candidates, key=lambda pair: pair[0].start)[0].id,))
    paths = set()
    for _, metadata in candidates:
        numbers = _structural_numbers(metadata)
        rank = max(numbers[field][1] for field in references)
        paths.add(tuple(metadata.get(field) for field in _HIERARCHY[:rank]))
    if len(paths) > 1:
        return _clarify("That chapter or section number occurs in more than one enclosing book or part.")
    if first_chapter:
        return SectionResolution("matched", (min(candidates, key=lambda pair: pair[0].start)[0].id,))
    if "chapter" in references:
        chapters = [_metadata_number(metadata, "chapter") for _, metadata in candidates]
        first, last = references["chapter"]
        if len(chapters) != last - first + 1 or len(set(chapters)) != len(chapters):
            return _clarify("The requested chapter range is incomplete or occurs more than once.")
    return SectionResolution("matched", tuple(section.id for section, _ in sorted(candidates, key=lambda pair: pair[0].start)))


def resolve_section_request(request: str | None, paragraphs: Sequence, sections: Sequence,
                            *, original_question: str | None = None) -> SectionResolution:
    """Resolve conservative numbered references; return defer for free-form descriptions.

    The original question takes precedence so classification cannot silently drop
    a book, chapter range, or requested portion and broaden a translation.
    """
    # Some exact titles themselves contain 'Volume 1' and 'Books 1 and 2'.
    # Those words identify the work, not an additional requested section.
    title = next((d.metadata.get("work") for d in paragraphs if d.metadata.get("work")), "")
    def without_title(text):
        pattern = r"\s+".join(re.escape(word) for word in title.split())
        return re.sub(pattern, "", text, flags=re.IGNORECASE) if title else text
    requested, requested_first, requested_error = _references(without_title(request or ""))
    original, original_first, original_error = _references(without_title(original_question or ""))
    if original_error:
        return _clarify(original_error)
    if original or original_first:
        if requested_error:
            return _clarify(requested_error)
        if any(field in requested and requested[field] != numbers for field, numbers in original.items()):
            return _clarify("The classified section conflicts with the numbered reference in your question.")
        selected = _select(original, original_first, paragraphs, sections)
        if original_first and requested:
            classified = _select(requested, requested_first, paragraphs, sections)
            if classified.status == "matched" and classified.section_ids != selected.section_ids:
                return _clarify("The classified section conflicts with your request for the first chapter.")
        return selected
    if requested_error:
        return _clarify(requested_error)
    selected = _select(requested, requested_first, paragraphs, sections)
    if selected.status == "defer" and not (request or "").strip():
        remaining = without_title(original_question or "")
        for author in {d.metadata.get("author", "") for d in paragraphs} - {""}:
            remaining = re.sub(re.escape(author), "", remaining, flags=re.IGNORECASE)
            remaining = re.sub(rf"\b{re.escape(author.split()[-1])}(?:'s|’s)?\b", "", remaining, flags=re.IGNORECASE)
        words = set(re.findall(r"\w+", remaining.casefold()))
        whole_words = {"please", "translate", "read", "rewrite", "modernize", "show", "give", "put",
                       "me", "i", "want", "would", "like", "to", "the", "this", "work", "book", "text",
                       "into", "in", "modern", "plain", "contemporary", "english", "prose", "whole",
                       "entire", "complete", "all", "of", "it", "accept", "cost"}
        if not words - whole_words:
            return SectionResolution("whole")
    return selected
