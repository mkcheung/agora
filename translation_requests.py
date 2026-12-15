"""Conservative local validation for reading titles and numbered chapter requests.

These helpers select existing reader sections. They never change the corpus,
translate text, add cost confirmation, or guess a free-form section description.
"""

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import permutations
from typing import Literal

from parsers import G9_TITLES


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


def _split_final_parenthetical(text: str) -> tuple[str, str] | None:
    """("Author: Title", "other names") for "Author: Title (other names)"; None without one final group."""
    text = text.rstrip()
    start = text.rfind("(")
    if not text.endswith(")") or start < 0:
        return None
    inner = text[start + 1:-1]
    return None if "(" in inner or ")" in inner else (text[:start].rstrip(), inner)


def resolve_work_title(requested_title: object, catalog: Mapping | None = None) -> WorkResolution:
    """Accept catalog titles, their listed short names and author-prefixed aliases, never arbitrary prefixes.

    The classifier is asked for an exact title but sometimes returns a short name from the prompt's list, or the
    whole list line, "Author: Title (other names)". Both resolve. A final parenthetical is dropped only when the
    text does not resolve with it, and not when it names a book, part or volume the work's title lacks
    ("Locke's Essay (Books 3 and 4)" would otherwise open the first volume).
    """
    if catalog is None:
        from reader import prep_cache_for_translation
        catalog = prep_cache_for_translation()
    aliases: dict[str, set[str]] = defaultdict(set)
    for title, documents in catalog.items():
        names = {title, *_SHORT_NAMES.get(title, ())}
        authors = {d.metadata.get("author") for d in documents} - {None, ""}
        for name in names:
            aliases[_key(name)].add(title)
            if len(authors) > 1:
                for ordered in permutations(sorted(authors)):
                    joined = ', '.join(ordered[:-1]) + ' and ' + ordered[-1]
                    aliases[_key(f'{joined}: {name}')].add(title)
            for author in authors:
                aliases[_key(f"{author}: {name}")].add(title)
                aliases[_key(f"{author.split()[-1]}: {name}")].add(title)
    choices: set[str] = set()
    if isinstance(requested_title, str):
        choices = aliases.get(_key(requested_title), set())
        split = _split_final_parenthetical(requested_title) if len(choices) != 1 else None
        if split:
            found = aliases.get(_key(split[0]), set())
            if len(found) == 1 and all(match[0].casefold() in next(iter(found)).casefold()
                                       for match in _REFERENCE.finditer(split[1])):
                choices = found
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


def _resolve_numbered(request: str | None, paragraphs: Sequence, sections: Sequence,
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


_DASHES = re.compile(r"\s*[-\u2010-\u2015]\s*")
# The refusals a whole label can answer: its title uses words the numbered rules keep for smaller
# portions ("Paragraphs 8\u201326", "OF THE BEGINNING OF POLITICAL SOCIETIES") or for unnumbered
# structure ("Idea of this Book"), or a division they can't number makes its chapter number recur.
# A conflict with the question, a second portion, a malformed number or a range is never reconsidered.
_LABEL_REFUSALS = frozenset({
    "That request is narrower than a complete reader section.",
    "Please identify the requested section with an explicit book and chapter number.",
    "That chapter or section number occurs in more than one enclosing book or part.",
})
# All a question may say besides the label, the work's title and its author's name. Not "all", "whole" or
# "from": "all of the work from <label>" asks for more than the label.
_LABEL_FILLER = frozenset({
    "please", "translate", "read", "rewrite", "modernize", "show", "give", "put", "me", "i", "want",
    "would", "like", "to", "the", "this", "work", "book", "text", "into", "in", "modern", "plain",
    "contemporary", "english", "prose", "of", "it", "accept", "cost", "by", "section", "can", "could",
    "you", "for",
})
_NAMED = "\ue000"  # marks where the work's title or its author's name stood


def _label_key(text: object) -> str:
    """A label as a reader may retype it: case, spacing, dash style and enclosing quotes don't matter."""
    return _DASHES.sub("\u2013", " ".join(str(text).split())).casefold().strip(" \"'\u201c\u201d\u2018\u2019.,;:")


def _remove_phrase(phrase: str, text: str) -> tuple[str, bool]:
    """Remove the first occurrence of a whole phrase, never part of a longer word or number."""
    if not phrase:
        return text, False
    result, count = re.subn(rf"(?<!\w){re.escape(phrase)}(?!\w)", " ", text, count=1)
    return result, count > 0


# F0-1a: other names a reader gives a work, by catalogue title; picked by hand from the parentheses in
# system_prompts/classify_request.md (descriptions such as "Books 1 and 2 only" left out). A test keeps
# each name beside its work in that prompt. A name is removed only as a whole phrase and only for its own
# work; "Appeal" alone is not a name, since "Walker's Appeal" is.
_SHORT_NAMES: dict[str, tuple[str, ...]] = {
    'The United States Constitution': ('The Constitution', 'U.S. Constitution'),
    'The United States Bill of Rights': ('The Bill of Rights', 'the first ten amendments'),
    'The Federalist Papers': ('The Federalist', 'Federalist Papers'),
    'The Lincoln-Douglas Debates': ('The Lincoln-Douglas Debate',),
    'The Gettysburg Address': ('Gettysburg Address',),
    'An Address to the Slaves of the United States of America': ("Garnet's Address", 'Address to the Slaves'),
    "Second Treatise of Government": ("Second Treatise",),
    "An Essay Concerning Humane Understanding, Volume 1 / MDCXC, Based on the 2nd Edition, Books 1 and 2": (
        "An Essay Concerning Human Understanding", "Locke's Essay"),
    "Considerations on Representative Government": ("Representative Government",),
    "An Inquiry into the Nature and Causes of the Wealth of Nations": ("The Wealth of Nations",),
    "The Theory of Moral Sentiments, 1777 Text": ("The Theory of Moral Sentiments",),
    "Fundamental Principles of the Metaphysic of Morals": ("Groundwork of the Metaphysics of Morals", "Groundwork"),
    "An Enquiry Concerning Human Understanding": ("Hume's first Enquiry",),
    "An Enquiry Concerning the Principles of Morals": ("Hume's second Enquiry",),
    "A Theologico-Political Treatise": ("Tractatus Theologico-Politicus", "Theological-Political Treatise"),
    "The Social Contract": ("Of the Social Contract", "Du contrat social"),
    "A Discourse on the Arts and Sciences": ("First Discourse",),
    "A Discourse on the Origin of Inequality": ("Second Discourse", "Discourse on Inequality"),
    "A Treatise on Toleration": ("Treatise on Tolerance", "Traité sur la tolérance"),
    "Rights of Man": ("The Rights of Man",),
    "On Crimes and Punishments": ("Crimes and Punishments", "Dei delitti e delle pene"),
    "The Spirit of Laws": ("The Spirit of the Laws", "De l'esprit des lois"),
    # G7
    "The Interesting Narrative of the Life of Olaudah Equiano, or Gustavus Vassa, the African": (
        "The Interesting Narrative", "Equiano's Narrative", "the Life of Gustavus Vassa"),
    "Appeal to the Coloured Citizens of the World": (
        "Walker's Appeal", "David Walker's Appeal", "Appeal to the Colored Citizens of the World"),
    "An Essay on the Slavery and Commerce of the Human Species, Particularly the African": (
        "Clarkson's Essay on Slavery", "Essay on Slavery"),
    "Areopagitica": ("A Speech for the Liberty of Unlicensed Printing",),
    "On the Duty of Civil Disobedience": ("Civil Disobedience", "Resistance to Civil Government"),
    "Letters on the Equality of the Sexes, and the Condition of Woman": ("Letters on the Equality of the Sexes",),
    "Kindred Papers Relating to the Sphere, Condition and Duties of Woman": ("Fuller's Kindred Papers",),
    "Enfranchisement of Women": ("The Enfranchisement of Women",),
    "On the Scientific Basis of Morals": ("The Scientific Basis of Morals",),
    "Right and Wrong: The Scientific Ground of Their Distinction": ("Right and Wrong",),
}

# Readable aliases only: dates, attribution notes and scope restrictions stay in the
# classifier's catalogue prose, where they cannot hide a requested portion.
_G9_NAMES = {
    'cassius': ('Cassius',),
    'agrippa': ('Agrippa',),
    'gerry_replies': ("Gerry's Replies to the Landholder",),
    'landholder': ('the Landholder', 'A Landholder'),
    'maryland_landholder': ('the Maryland Landholder', "the Landholder's letter to Luther Martin"),
    'williams_letter': ("William Williams's Letter",),
    'countryman': ('A Countryman',),
    'citizen_of_new_haven': ('A Citizen of New Haven',),
    'cato': ('the New York Cato', 'Cato'),
    'caesar': ('the New York Caesar', 'Caesar', 'Cæsar'),
    'sydney': ('Sydney',),
    'caution': ("Chase's Letter of Caution",),
    'luther_martin': ("Luther Martin's letters",),
    'plain_dealer': ('A Plain Dealer',),
    'williamson_remarks': ("Williamson's Remarks",),
    'columbian_patriot': ('the Columbian Patriot',),
    'citizen_of_america': ('A Citizen of America', "Webster's Examination"),
    'jay_address': ("Jay's Address", 'A Citizen of New-York'),
    'plebeian': ('the Plebeian', 'A Plebeian', "the Plebeian's Address"),
    'weakness_of_brutus': ('A Citizen of Philadelphia', "Pelatiah Webster's reply to Brutus"),
    'american_citizen': ('An American Citizen', "Coxe's Examination"),
    'wilson_speech': ("Wilson's State House Yard Speech",),
    'fabius': ('Fabius',),
    'aristides': ('Aristides',),
    'randolph_letter': ("Randolph's Letter",),
    'federal_farmer': ('the Federal Farmer',),
    'mason_objections': ("Mason's Objections",),
    'marcus': ('Marcus', "Iredell's Answers"),
    'civis': ('Civis',),
}
_SHORT_NAMES.update({G9_TITLES[key]: names for key, names in _G9_NAMES.items()})


def _work_names(title: str, authors) -> list:
    """Patterns for the work's catalogue title and short names, longest first, each with and without a
    leading "The", "A" or "An". "Locke's Essay" is also read as "John Locke's Essay"."""
    keys = {_label_key(title)}
    for name in _SHORT_NAMES.get(title, ()):
        keys.add(_label_key(name))
        match = re.match(r"(.+?)['\u2019]s\s+(.+)", _label_key(name))
        if match:
            for author in authors:
                words = _label_key(author).split()
                if words[-len(match[1].split()):] == match[1].split():
                    keys.update(f"{' '.join(words[start:])}'s {match[2]}" for start in range(len(words)))
    for key in list(keys):
        keys.add(key.rstrip("?!."))
        keys.add(re.sub(r"^(?:the|a|an)\s+", "", key))
    keys.discard("")
    return [re.compile(r"(?<!\w)" + r"['\u2019]".join(re.escape(part) for part in re.split(r"['\u2019]", key)) + r"(?!\w)")
            for key in sorted(keys, key=len, reverse=True)]


def _whole_section_named(request, paragraphs, sections, original_question):
    """One complete reader section named by its whole label, or by the part before its ': ' title.

    Accepted only when the classifier's request is that label, the label belongs to exactly one
    section and heads no others, and the reader's question is that label, the work's title, its
    author's name and filler words, nothing else: no second portion, number or qualifier.
    """
    key = _label_key(request or "")
    question = _label_key(original_question or "")
    if not key or not question:
        return None

    def names(section):
        return {_label_key(section.label), _label_key(section.label.split(": ", 1)[0])}

    named = [section for section in sections if key in names(section)]
    if len(named) != 1:
        return None
    section = named[0]
    # A label that heads further sections ("Transcendental Analytic, Book I", then its chapters)
    # stands for the whole division, which one section can't give.
    heads = tuple(f"{name}," for name in names(section))
    if any(_label_key(other.label).startswith(heads) for other in sections if other is not section):
        return None
    rest, found = question, False
    for name in sorted(names(section), key=len, reverse=True):
        rest, removed = _remove_phrase(name, rest)
        found = found or removed
    if not found:
        return None
    title = next((d.metadata.get("work") for d in paragraphs if d.metadata.get("work")), "")
    authors = {d.metadata.get("author", "") for d in paragraphs} - {""}
    # The longest name of this work, and no other work's, that the question contains.
    for pattern in _work_names(title, authors):
        if pattern.search(rest):
            rest = pattern.sub(f" {_NAMED} ", rest, count=1)
            break
    for author in authors:
        # The name in full or by its last words ("Harriet Taylor Mill", "Taylor Mill", "Mill"), possessive or not.
        words = _label_key(author).split()
        for start in range(len(words)):
            name = re.escape(" ".join(words[start:]))
            rest = re.sub(rf"(?<!\w){name}(?:['\u2019]s)?(?!\w)", f" {_NAMED} ", rest)
    # "from" may introduce the work or its author ("from Burke's Reflections"), never the label.
    rest = re.sub(rf"(?<!\w)from\s+(?:the\s+)?(?={_NAMED})", " ", rest)
    # A numbered reference left over ("the Introduction of Book I") names a further scope.
    if _REFERENCE.search(rest) or _FIRST_CHAPTER.search(rest) or set(re.findall(r"\w+", rest)) - _LABEL_FILLER:
        return None
    return SectionResolution("matched", (section.id,))


def resolve_section_request(request: str | None, paragraphs: Sequence, sections: Sequence,
                            *, original_question: str | None = None) -> SectionResolution:
    """Resolve conservative numbered references; return defer for free-form descriptions.

    Three kinds of refusal (_LABEL_REFUSALS) are reconsidered, and only for a request that copies
    one whole reader section's label (_whole_section_named). Nothing the numbered rules accept or
    defer changes, and no other refusal does.
    """
    unit = _resolve_g8_unit(request, paragraphs, sections, original_question)
    if unit is not None:
        return unit
    unit = _resolve_g9_unit(request, paragraphs, sections, original_question)
    if unit is not None:
        return unit
    selection = _resolve_numbered(request, paragraphs, sections, original_question=original_question)
    if selection.status == "clarification_needed" and selection.reason in _LABEL_REFUSALS:
        return _whole_section_named(request, paragraphs, sections, original_question) or selection
    return selection


def _resolve_g8_unit(request, paragraphs, sections, original_question):
    """Resolve G8's printed units locally, before the older chapter/§ rules.

    Resolve both inputs independently so classification cannot change the reader's scope.
    Unknown or ambiguous units never fall through to an LLM that could broaden them.
    """
    from parsers import G8_TITLES
    title = paragraphs[0].metadata.get('work') if paragraphs else None
    keys = {'federalist', 'constitution', 'bill_of_rights', 'debates'}
    if title not in {G8_TITLES[k] for k in keys}:
        return None
    entries = [(s, next(d.metadata for d in paragraphs[s.start:s.end] if d.metadata.get('content_type') != 'note'))
               for s in sections]

    def parse(text):
        text = _label_key(text or '').replace('’', "'")
        matches, criterion, reason = [], None, ''
        if title == G8_TITLES['federalist']:
            pattern = r'\b(?:federalist\s+(?:no\.?\s*)?|no\.?\s*|number\s+)(\d+)\b|\b(?:the\s+)?(\d+)(?:st|nd|rd|th)\s+federalist\b'
            matches = list(re.finditer(pattern, text))
            if matches:
                number = _number(matches[0][1] or matches[0][2])
                if number is None:
                    return _clarify('Please use a valid Federalist paper number.')
                criterion = lambda m: m.get('division') == f'Federalist No. {number}'
                reason = 'The Federalist has Nos. 1–85.'
        elif title == G8_TITLES['constitution']:
            matches = list(re.finditer(r'\b(?:article\s+|art\.\s*)([ivxlcdm]+|\d+)\b(?:\s*,?\s*(?:section\s+|§\s*)(\d+)\b)?|\b(preamble|attestation)\b', text))
            if matches:
                match = matches[0]
                article, section, heading = match.groups()
                if heading:
                    criterion = lambda m: m.get('heading', '').casefold() == heading
                else:
                    number = _number(article)
                    if number is None or not 1 <= number <= 7:
                        return SectionResolution('not_found', reason='The Constitution here has Articles I–VII; that article is not present.')
                    section_number = _number(section) if section else None
                    if section and section_number is None:
                        return _clarify('Please use a valid section number within that article.')
                    criterion = lambda m: _number(m.get('division', '').removeprefix('Article ')) == number and (not section or m.get('part') == f'Section {section_number}')
                limits = {1: 10, 2: 4, 3: 3, 4: 4, 5: 0, 6: 0, 7: 0}
                roman = str(article or '').upper()
                reason = (f'Article {roman} has Sections 1–{limits[_number(article)]}.'
                          if article and section and limits.get(_number(article)) else
                          'The Constitution here has a Preamble, Articles I–VII and an Attestation; that unit is not present.')
        elif title == G8_TITLES['bill_of_rights']:
            matches = list(re.finditer(r'\bamendment\s+([ivxlcdm]+|\d+)\b|\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|\d+(?:st|nd|rd|th))\s+amendment\b', text))
            if matches:
                match = matches[0]
                ordinal = match[2]
                words = 'first second third fourth fifth sixth seventh eighth ninth tenth'.split()
                number = _number(match[1]) if match[1] else (words.index(ordinal) + 1 if ordinal in words else _number(re.sub(r'\D', '', ordinal)))
                criterion = lambda m: _number(m.get('division', '').removeprefix('Amendment ')) == number
                reason = 'This library has only Amendments I–X (the Bill of Rights); the Constitution here excludes later amendments.'
        else:
            places = ('ottawa', 'freeport', 'jonesboro', 'charleston', 'galesburgh', 'quincy', 'alton')
            locations = [p for p in places if re.search(rf'\b{p}\b', text)]
            turn = re.search(r"\b(lincoln|douglas)'s\s+(reply|rejoinder|opening speech)\b", text)
            if locations or turn:
                if len(locations) > 1:
                    return _clarify('Please choose one complete debate or speaker turn.')
                place = locations[0] if locations else None
                part = f"{turn[1].title()}'s {turn[2].title()}" if turn else None
                criterion = lambda m: (not place or place in m.get('division', '').casefold()) and (not part or m.get('part') == part)
                matches = [turn] if turn else list(re.finditer(rf'\b(?:the\s+)?{place}\s+debate\b', text))
                if not matches:
                    return _clarify('Please name a complete debate or speaker turn.')
                reason = 'That speaker turn is outside this library: Lincoln’s side of the debates and Douglas’s abridged Ottawa opening only.'
        if criterion is None:
            if (title == G8_TITLES['bill_of_rights'] and re.search(r'\bamendment\b', text)):
                return SectionResolution('not_found', reason='This library has only Amendments I–X (the Bill of Rights); the Constitution here excludes later amendments.')
            if (title == G8_TITLES['constitution'] and re.search(r'\b(?:article\b|art\.)', text)
                    or title == G8_TITLES['federalist'] and re.search(r'\b(?:no\.?|number)\b|\bfederalist(?:\s+(?!papers\b)\S+|\s*[–+\-]\d)', text)):
                return _clarify('Please use a valid printed unit number.')
            return None
        if len(matches) != 1 or _OMISSION.search(text):
            return _clarify('Please choose one complete G8 unit at a time.')
        selected = [(s, m) for s, m in entries if criterion(m)]
        if not selected:
            return SectionResolution('not_found', reason=reason)
        if title == G8_TITLES['debates'] and not locations:
            divisions = list(dict.fromkeys(m['division'] for _, m in selected))
            if len(divisions) > 1:
                return _clarify('That turn occurs in: ' + '; '.join(divisions) + '. Please name the place.')
        # A finer qualifier or another number must not silently broaden to a whole unit.
        rest = text
        for match in reversed(matches):
            rest = rest[:match.start()] + ' ' + rest[match.end():]
        if title == G8_TITLES['debates'] and locations:
            rest = re.sub(rf'\bat\s+{locations[0]}\b', ' ', rest)
        authors = {m['author'] for _, m in entries}
        for pattern in _work_names(title, authors):
            rest = pattern.sub(' ', rest)
        for author in sorted(authors, key=len, reverse=True):
            rest = re.sub(rf"\b{re.escape(author.casefold())}(?:'s)?\b", ' ', rest)
        if set(re.findall(r'\w+', rest)) - (_LABEL_FILLER | {'whole', 'entire', 'complete', 'all'}):
            for section, _ in selected:
                named = _whole_section_named(section.label, paragraphs, sections, text)
                if named is not None:
                    return named
            return _clarify('Please name one complete G8 unit without a narrower qualifier or range.')
        return SectionResolution('matched', tuple(s.id for s, _ in selected))

    original = parse(original_question)
    classified = parse(request)
    if original is not None:
        if original.status != 'matched':
            return original
        if classified is not None and (classified.status != 'matched' or classified.section_ids != original.section_ids):
            return _clarify('The classified section conflicts with the unit in your question.')
        return original
    return classified


_G9_ORDINALS = (
    'first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth '
    'thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth'
).split()
_G9_UNIT_WORD = r'(?:letters?|no\.?|numbers?|objections?|repl(?:y|ies)|essays?|papers?|answers?)'
_G9_NUMERAL = r'(?:[ivxlcdm]+|\d+)'
_G9_DIVISION = re.compile(r'^(.*?)\s+([IVXLCDM]+|\d+)(?:\s*\[.*\])?$')
_G9_AGRIPPA_XVI = (
    "This edition follows Ford's numbering, which has no XVI. The letter of 25 January "
    "is headed a second XV, and the essay modern editions number XVI is Ford's XVIII."
)


def _resolve_g9_unit(request, paragraphs, sections, original_question):
    """Resolve Ford's printed units without changing older works or guessing missing text.

    Units come from division metadata, not from the number of reader sections. A
    printed letter can therefore select several sections, whereas an exact copied
    section label selects only that section. The original question is authoritative.
    """
    title = paragraphs[0].metadata.get('work') if paragraphs else None
    key = next((key for key, value in G9_TITLES.items() if value == title), None)
    if key is None:
        return None
    entries = [(section, next(doc.metadata for doc in paragraphs[section.start:section.end]
                              if doc.metadata.get('content_type') != 'note'))
               for section in sections]
    authors = {doc.metadata.get('author', '') for doc in paragraphs} - {''}
    names = {_label_key(name).replace('æ', 'ae')
             for name in (title, *_G9_NAMES[key], *authors)}
    names |= {re.sub(r'^(?:the|a|an)\s+', '', name) for name in names}
    if key == 'luther_martin':
        names.add('martin')
    if key == 'marcus':
        names.add('iredell')
    series = '|'.join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    ordinals = '|'.join(_G9_ORDINALS) + r'|\d+(?:st|nd|rd|th)'
    forms = [
        rf"\b(?:(?:{series})(?:'s)?\s*,?\s*)?{_G9_UNIT_WORD}\s*,?\s*(?P<a>{_G9_NUMERAL})\b",
        rf"\b(?:{series})(?:'s)?\s*,?\s*(?P<b>{_G9_NUMERAL})\b",
        rf"\b(?P<c>{_G9_NUMERAL})\.?\s+objection\b",
        rf"\b(?:the\s+)?(?:(?:{series})'s\s+)?(?P<d>{ordinals})\s+(?:(?:{series})\s+)?{_G9_UNIT_WORD}\b",
        r'\b(?P<e>postscript|preface|to the candid reader)\b',
    ]
    units = []
    for section, metadata in entries:
        division = metadata.get('division', '')
        match = _G9_DIVISION.fullmatch(division)
        units.append((section, division, _number(match[2]) if match else None,
                      bool(metadata.get('label_is_editorial') or '[second,' in division.casefold())))

    def clarify(reason):
        return SectionResolution('clarification_needed', reason=reason)

    def absent():
        if key == 'federal_farmer':
            return SectionResolution('not_found', reason='This edition prints only Letters I–V of the Federal Farmer (1787).')
        numbered = list(dict.fromkeys(division for _, division, number, _ in units if number is not None))
        if numbered:
            return SectionResolution('not_found', reason='This edition prints only these units: ' + '; '.join(numbered) + '.')
        return SectionResolution('not_found', reason='That printed unit is not present in this work. Please choose one of its listed reader sections.')

    def remove_names(text):
        for pattern in _work_names(title, authors):
            text = pattern.sub(' ', text)
        removable = names | {_label_key(' '.join(author.split()[start:]))
                             for author in authors for start in range(len(author.split()))}
        for name in sorted(removable, key=len, reverse=True):
            text = re.sub(rf"(?<!\w){re.escape(name)}(?:'s)?(?!\w)", ' ', text)
        return text

    def parse(value):
        if not (value or '').strip():
            return None
        text = _label_key(value).replace('’', "'").replace('æ', 'ae')
        text = re.sub(r'\bi\s+accept\s+the\s+cost\b', ' ', text)
        if re.search(rf"\b(?:{series}|{_G9_UNIT_WORD})(?:'s)?\s+(?:zero|zeroth)\b|\b(?:zero|zeroth)\s+{_G9_UNIT_WORD}\b", text):
            return clarify('Please use a valid positive printed unit number; there is no unit zero.')
        if (key == 'fabius' and re.search(r'\b(?:introduction|preface|the editor to the public)\b', text)
                and not any(re.search(form, text) for form in forms[:4])):
            return SectionResolution('not_found', reason="This reading excludes the 1797 editor's preface; it contains Fabius Letters I–IX.")
        if key == 'cato':
            foreign = [match for match in re.finditer(r"\bcato's\s+letters\b", text)
                       if not re.search(r'\bnew\s+york\s+$', text[:match.start()])]
            if foreign:
                if (re.search(r'\bnew\s+york\s+cato\b', text)
                        or re.search(rf'\bcato\s+{_G9_NUMERAL}\b', text)
                        or _label_key(title) in text):
                    return clarify("Please choose one work. Cato's Letters is different from the New York Cato letters in this library.")
                return SectionResolution('not_found', reason="Cato's Letters is not in this library. The New York Cato letters are a different work.")
        if key == 'weakness_of_brutus':
            words = set(re.findall(r'\w+', text)) - _LABEL_FILLER - {'letters', 'essays', 'writings', 'works', 's'}
            if words == {'brutus'}:
                return SectionResolution('not_found', reason="Brutus's own writings are not in this library. The Weakness of Brutus Exposed is Pelatiah Webster's reply, a different work.")
        if re.fullmatch(_G9_NUMERAL, text.strip()):
            return clarify('Please name one complete printed unit, not a bare number.')
        # Exact labels are checked before letter numbers: Martin III, Number I is
        # one reader section, even if Martin III later spans more than one section.
        for section, _ in entries:
            exact = _whole_section_named(section.label, paragraphs, sections, text)
            if exact is not None:
                return exact

        spans, found = [], set()
        second_agrippa = False
        if key == 'agrippa':
            special = (
                r'\b(?:the\s+)?second\s+agrippa\s+xv\b|'
                r'\bagrippa\s+xv\s*,?\s*second\b|'
                r'\bagrippa\s+(?:of\s+)?25(?:th)?\s+(?:of\s+)?january(?:\s*,?\s*1788)?\b'
            )
            for match in re.finditer(special, text):
                spans.append((match.start(), match.end()))
                found.add(15)
                second_agrippa = True
        for form in forms:
            for match in re.finditer(form, text):
                if any(match.start() < end and start < match.end() for start, end in spans):
                    continue
                field, raw = next((field, raw) for field, raw in match.groupdict().items() if raw)
                if field == 'd':
                    number = _G9_ORDINALS.index(raw) + 1 if raw in _G9_ORDINALS else _number(re.sub(r'\D', '', raw))
                else:
                    number = raw if field == 'e' else _number(raw)
                if number is None:
                    return clarify('Please use a valid positive printed unit number.')
                found.add(number)
                spans.append((match.start(), match.end()))
                if _ADDITIONAL_NUMBER.match(text[match.end():]):
                    return clarify('Please choose one complete printed unit at a time.')
        rest = text
        for start, end in sorted(spans, reverse=True):
            rest = rest[:start] + ' ' + rest[end:]
        rest = remove_names(rest)
        words = set(re.findall(r'\w+', re.sub(r"'s\b", ' ', rest)))
        if key == 'marcus':
            words -= {'answer', 'answers', 'reply', 'to', 'mason', 'george', 'mr'}
        if not found:
            # Preserve F0's paragraph-range selection for undivided pamphlets.
            if _FINE_SCOPE.search(text):
                return None
            if re.search(rf'\b(?:translate|read|rewrite|modernize)\s+{_G9_NUMERAL}\b', text):
                return clarify('Please name one complete printed unit, not a bare number.')
            if not words - (_LABEL_FILLER | {'whole', 'entire', 'complete', 'all', 'letters', 'series'}):
                return SectionResolution('whole')
            if any(word.isdigit() or _number(word) is not None for word in words - _LABEL_FILLER):
                return clarify('Please name one complete printed unit and its valid number.')
            return None
        if len(found) != 1 or _OMISSION.search(text):
            return clarify('Please choose one complete printed unit without an omission or range.')
        number = next(iter(found))
        if key == 'agrippa' and number == 16:
            return clarify(_G9_AGRIPPA_XVI)
        if isinstance(number, str):
            chosen = [section for section, division, _, _ in units if _label_key(division) == number]
        else:
            chosen = [section for section, _, present, editorial in units
                      if present == number and (key != 'agrippa' or number != 15 or editorial == second_agrippa)]
        if not chosen:
            return absent()
        if words - (_LABEL_FILLER | {'whole', 'entire', 'complete', 'all'}):
            return clarify('Please name one complete printed unit without a narrower qualifier or range.')
        return SectionResolution('matched', tuple(section.id for section in chosen))

    original = parse(original_question)
    classified = parse(request)
    if original is not None and original.status == 'matched' and re.fullmatch(_G9_NUMERAL, _label_key(request or '')):
        # A bare classifier number is not a unit by itself. It may confirm the
        # explicit unit in the question, but may neither replace nor broaden it.
        requested_number = _number(request)
        original_numbers = {number for section, _, number, _ in units if section.id in original.section_ids}
        if requested_number is not None and original_numbers == {requested_number}:
            classified = None
    if original is not None:
        if original.status != 'matched':
            return original
        if classified is not None and (classified.status != 'matched' or classified.section_ids != original.section_ids):
            return clarify('The classified section conflicts with the printed unit in your question.')
        return original
    if (original_question or '').strip() and classified is not None and classified.status == 'matched':
        return clarify('Please name the complete printed unit in your question; the classified unit would change its scope.')
    return None if classified is not None and classified.status == 'whole' else classified
