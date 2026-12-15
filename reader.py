import re
from collections import defaultdict
from dataclasses import dataclass
from functools import cache
from types import MappingProxyType

from langchain_core.documents import Document

from ingest import ROOT, WORKS
from parsers import G8_TITLES, G9_TITLES, parse_epub

# Only these new titles need speaker/section labels. Existing reader inputs stay identical.
LABELLED_TRANSLATION_TITLES = frozenset(G8_TITLES[key] for key in ('federalist', 'debates'))
LABELLED_TRANSLATION_TITLES |= frozenset(G9_TITLES[key] for key in (
    'cassius', 'agrippa', 'landholder', 'maryland_landholder', 'cato', 'caesar',
    'caution', 'plain_dealer', 'plebeian', 'federal_farmer', 'marcus',
))


@cache
def prep_cache_for_translation():
    """Every work's paragraphs by title, parsed once per process.

    The mapping and its tuples are read-only so no caller can change the cached
    corpus; the Documents themselves are shared, so do not edit them in place.
    """
    corpus = defaultdict(list)
    for source in WORKS:
        paragraphs = parse_epub(ROOT / source["file"], source["profile"])

        for paragraph in paragraphs:
            corpus[paragraph.metadata['work']].append(paragraph)

    return MappingProxyType({title: tuple(docs) for title, docs in corpus.items()})

def load_work(title:str):
    corpus = prep_cache_for_translation()
    if title not in corpus:
        raise LookupError(f"{title!r} is not a part of this corpus. Choose one of {sorted(corpus)}")
    return list(corpus[title])


# Default sizes for a translation request, in characters of source text.
MAX_TRANSLATION_CHARS = 30_000  # most text a single request will translate
BATCH_CHARS = 6_000             # most text sent to the model in one call
PARAGRAPHS_PER_RANGE = 40       # section size for works with no chapters (Burke)

# Works printed without headings that are cut at the author's own turns instead of every
# PARAGRAPHS_PER_RANGE paragraphs, so each section stays under MAX_TRANSLATION_CHARS.
# Each entry: (first paragraph, its opening words, label). The opening words guard the
# paragraph numbering: if a parser change shifts it, list_sections fails loudly.
READING_SECTIONS = {
    # Milton announces four heads in paragraph 7; each section opens at his own transition.
    "Areopagitica": (
        (1, "They, who to states and governors", "Address to Parliament, and the plan of the speech"),
        (8, "I deny not, but that it is of greatest concernment", "The inventors of licensing"),
        (27, "But some will say, what though the inventors were bad", "What is to be thought in general of reading"),
        (41, "It was the task which I began with", "That the Order avails nothing to suppress scandalous books"),
        (52, "I lastly proceed from the no good it can do", "The discouragement of all learning"),
        (72, "There is yet behind of what I purposed to lay open", "The stop of truth"),
        (85, "What would be best advised, then", "What Parliament should do"),
    ),
    # Paragraphs 32 and 40 open this edition's two section breaks (extra space before them).
    "On the Duty of Civil Disobedience": (
        (1, "I heartily accept the motto", "Government, conscience and unjust laws"),
        (25, "I meet this American government", "Meeting the State face to face: the tax-gatherer and the prison"),
        (32, "The night in prison was novel", "The night in prison"),
        (40, "I have never declined paying the highway tax", "Obedience, and the authority of government"),
    ),
}

# Metadata fields that mark a chapter-level division. Finer levels (§ numbers,
# subheadings inside a chapter) are deliberately left out so a chapter stays one section.
# Same order as the parser's locators ("Book II, Part I"), so labels read alike.
STRUCTURAL_FIELDS = ("division", "book", "part", "chapter")


def is_note(doc: Document) -> bool:
    return doc.metadata.get("content_type") == "note"


def place_notes(paragraphs: list[Document]) -> list[Document]:
    """Move each note so it follows the paragraph (or note) it belongs to.

    The parser emits a work's notes after its last paragraph. Notes keep their
    original relative order, and a note on a note follows that note.
    """
    notes_by_owner = defaultdict(list)
    for doc in paragraphs:
        if is_note(doc):
            notes_by_owner[doc.metadata["reference_block_id"]].append(doc)

    placed = []

    def emit(doc):
        placed.append(doc)
        for note in notes_by_owner.pop(doc.metadata["block_id"], []):
            emit(note)

    for doc in paragraphs:
        if not is_note(doc):
            emit(doc)

    if notes_by_owner:
        orphans = [note.metadata["locator"] for notes in notes_by_owner.values() for note in notes]
        raise ValueError(f"Notes whose paragraph is missing: {orphans}")
    return placed


@dataclass(frozen=True)
class Section:
    id: str            # "s1", "s2", ... in reading order
    label: str         # e.g. "Part I, Chapter 13: OF THE NATURAL CONDITION OF MANKIND"
    start: int         # index of the first paragraph in the placed list
    end: int           # index one past the last paragraph (slice end)
    chars: int         # characters of text, notes included
    unnumbered: bool   # outside the numbered chapters (dedication, introduction, conclusion)


def _section_key(metadata: dict) -> tuple:
    key = tuple((field, metadata[field]) for field in ("volume", *STRUCTURAL_FIELDS) if field in metadata)
    if not any(field in metadata for field in STRUCTURAL_FIELDS):
        key += (("heading", metadata.get("heading")),)
    return key


def _section_label(metadata: dict) -> str:
    parts = []
    for field in STRUCTURAL_FIELDS:
        if field in metadata:
            value = metadata[field]
            parts.append(f"Chapter {value}" if field == "chapter" else str(value))
    if not parts:
        return metadata.get("heading") or metadata["locator"]
    label = ", ".join(parts)
    title = metadata.get("chapter_title") if "chapter" in metadata else metadata.get("division_title")
    return f"{label}: {title}" if title else label


def list_sections(paragraphs: list[Document]) -> list[Section]:
    """Split a placed work (the output of place_notes) into sections in reading order.

    Consecutive paragraphs with the same chapter-level fields form one section. A
    work with no chapter-level fields at all (Burke) is cut into ranges of
    PARAGRAPHS_PER_RANGE paragraphs; where its printed numbering restarts under a
    new heading (Fuller's Preface and appendices), a new range starts and is
    labelled with that heading. Notes stay in their paragraph's section.
    """
    structured = any(field in doc.metadata for doc in paragraphs for field in STRUCTURAL_FIELDS)
    named = {} if structured or not paragraphs else {
        first: (opening, label) for first, opening, label in READING_SECTIONS.get(paragraphs[0].metadata.get("work"), ())}

    # Find where each section starts: a change of key, a named turn, or every Nth paragraph.
    starts, key, count = [], None, 0
    last_number, restarts = None, False
    for index, doc in enumerate(paragraphs):
        if is_note(doc):
            continue
        if structured:
            new_key = _section_key(doc.metadata)
            if new_key != key:
                starts.append(index)
            key = new_key
        elif named:
            if (number := doc.metadata["paragraph"]) in named:
                if not doc.page_content.startswith(named[number][0]):
                    raise ValueError(f"Paragraph {number} no longer opens {named[number][0]!r}")
                starts.append(index)
        else:
            number = doc.metadata["paragraph"]
            if last_number is not None and number <= last_number:
                count, restarts = 0, True  # a range never runs backwards or across two headings
            if count % PARAGRAPHS_PER_RANGE == 0:
                starts.append(index)
            count += 1
            last_number = number
    if named and len(starts) != len(named):
        raise ValueError("A named reading section is missing its first paragraph")
    if starts:
        starts[0] = 0  # leading notes, if any, belong to the first section

    sections, used_labels = [], set()
    for number, (start, end) in enumerate(zip(starts, starts[1:] + [len(paragraphs)]), 1):
        span = paragraphs[start:end]
        # starts[0] may be a leading note; name the section after its first paragraph.
        first = next((doc.metadata for doc in span if not is_note(doc)), span[0].metadata)
        if structured:
            label = _section_label(first)
            unnumbered = not any(field in first for field in STRUCTURAL_FIELDS)
            if number == 1 and unnumbered and not first.get("heading"):
                # untitled paragraphs before the first division (James's and Clifford's essays):
                # name the whole span, not just its first paragraph's locator
                numbers = [doc.metadata["paragraph"] for doc in span if not is_note(doc)]
                label = "Opening, " + (f"paragraph {numbers[0]}" if numbers[0] == numbers[-1]
                                       else f"paragraphs {numbers[0]}–{numbers[-1]}")
        else:
            numbers = [doc.metadata["paragraph"] for doc in span if not is_note(doc)]
            label, unnumbered = f"Paragraphs {numbers[0]}–{numbers[-1]}", False
            if restarts and first.get("heading"):
                span_label = f"paragraph {numbers[0]}" if numbers[0] == numbers[-1] else f"paragraphs {numbers[0]}–{numbers[-1]}"
                label = f"{first['heading']}, {span_label}"
            if named:
                label += ": " + named[numbers[0]][1]
        # A division can come back after its chapters (Smith's Book IV appendix,
        # Kant's Analytic appendix); name the heading so the labels stay distinct.
        if label in used_labels and first.get("heading"):
            label = f"{label}: {first['heading']}"
        if label in used_labels:
            label = f"{label} ({number})"
        used_labels.add(label)
        sections.append(Section(f"s{number}", label, start, end, _chars(span), unnumbered))
    return sections


def select_sections(paragraphs: list[Document], sections: list[Section], ids: list[str]) -> list[Document]:
    """Return the paragraphs of the chosen sections, in reading order."""
    by_id = {section.id: section for section in sections}
    unknown = [section_id for section_id in ids if section_id not in by_id]
    if unknown:
        raise LookupError(f"Unknown section ids {unknown}. Choose from {list(by_id)}")
    chosen = sorted({by_id[section_id] for section_id in ids}, key=lambda section: section.start)
    return [doc for section in chosen for doc in paragraphs[section.start:section.end]]


def select_numbered_sections(paragraphs: list[Document], first: int, last: int | None = None) -> list[Document]:
    """Keep the paragraphs whose § number (the 'section' field) is in first..last, with their notes.

    § numbers run through the whole work in Hume's Enquiry and Locke's Second
    Treatise, but restart in Locke's Essay, Wollstonecraft, and Kant's Critique, so
    for those pass in a single chapter's paragraphs. A request that matches § numbers
    on both sides of a restart raises ValueError rather than mixing chapters.
    """
    last = first if last is None else last
    if last < first:
        raise ValueError(f"Range §{first}–§{last} runs backwards")
    wanted = f"§{first}" + (f"–§{last}" if last != first else "")
    kept, kept_ids, runs = [], set(), set()
    run, previous, previous_key = 0, None, None
    for doc in paragraphs:
        if is_note(doc):
            keep = doc.metadata["reference_block_id"] in kept_ids
        else:
            number = doc.metadata.get("section")
            keep = isinstance(number, int) and first <= number <= last
            if isinstance(number, int):
                key = _section_key(doc.metadata)
                # A drop in number is a restart; so is the same number in a new chapter
                # (a chapter with only §1 followed by another starting at §1).
                if previous is not None and (number < previous or number == previous and key != previous_key):
                    run += 1
                previous, previous_key = number, key
            if keep:
                runs.add(run)
        if keep:
            kept.append(doc)
            kept_ids.add(doc.metadata["block_id"])
    if not kept:
        raise LookupError(f"No paragraphs numbered {wanted}")
    if len(runs) > 1:
        raise ValueError(f"{wanted} occurs in more than one place because § numbers restart; "
                         "pass in a single chapter's paragraphs")
    return kept


def _units(paragraphs: list[Document]) -> list[list[Document]]:
    """Group each paragraph with the notes that follow it, so the two are never split."""
    units = []
    for doc in paragraphs:
        if is_note(doc) and units:
            units[-1].append(doc)
        else:
            units.append([doc])
    return units


def _chars(docs: list[Document]) -> int:
    return sum(len(doc.page_content) for doc in docs)


def _pack(paragraphs: list[Document], max_chars: int):
    """Yield whole paragraphs (with notes) in groups of at most max_chars, lazily.

    A paragraph longer than max_chars gets a group to itself.
    """
    current, total = [], 0
    for unit in _units(paragraphs):
        size = _chars(unit)
        if current and total + size > max_chars:
            yield current
            current, total = [], 0
        current.extend(unit)
        total += size
    if current:
        yield current


def cap_selection(paragraphs: list[Document], max_chars: int = MAX_TRANSLATION_CHARS) -> tuple[list[Document], str | None]:
    """Keep whole paragraphs (with notes) up to max_chars.

    Returns the kept paragraphs and the locator where reading should resume, or
    None if everything fit. The first paragraph is always kept, even if it alone
    is longer than max_chars.
    """
    groups = _pack(paragraphs, max_chars)
    kept, rest = next(groups, []), next(groups, None)
    return kept, rest[0].metadata["locator"] if rest else None


def batch_paragraphs(paragraphs: list[Document], max_chars: int = BATCH_CHARS) -> list[list[Document]]:
    """Group whole paragraphs (with notes) into batches of at most max_chars.

    A paragraph longer than max_chars gets a batch to itself.
    """
    if not paragraphs or paragraphs[0].metadata.get('work') not in LABELLED_TRANSLATION_TITLES:
        return list(_pack(paragraphs, max_chars))
    batches, run, previous = [], [], None
    for unit in _units(paragraphs):
        metadata = unit[0].metadata
        key = tuple(metadata.get(field) for field in ('author', 'division', 'part'))
        if run and key != previous:
            batches.extend(_pack(run, max_chars))
            run = []
        run.extend(unit)
        previous = key
    batches.extend(_pack(run, max_chars))
    return batches


def translation_source(batch: list[Document]) -> str:
    """Source text for one model call; notes retain their owner's author and locator."""
    if not batch or batch[0].metadata.get('work') not in LABELLED_TRANSLATION_TITLES:
        return '\n\n'.join(document.page_content for document in batch)
    metadata = batch[0].metadata
    section = ', '.join(str(metadata[key]) for key in ('division', 'part') if key in metadata)
    label = f"[Source: {metadata['author']}; {section}]"
    if metadata.get('authorship'):
        label += f"\n[Attribution: {metadata['author_note']}]"
    pieces = [label]
    for doc in batch:
        if is_note(doc):
            pieces.append(f"[Note by {doc.metadata['author']}: {doc.metadata['locator']}]\n{doc.page_content}")
        else:
            if doc.metadata.get('voice'):
                pieces.append(f"[Source quotation in {doc.metadata['author']}'s text: {doc.metadata['locator']}]\n{doc.page_content}")
            else:
                pieces.append(doc.page_content)
    return '\n\n'.join(pieces)


# --- Cost warning for large translations ---

# Price of the translation model (gpt-5.4-mini in philosophy_query.translate), USD per million
# tokens, from OpenAI's model page on 2026-12-10. Update both if the model or its price changes.
TRANSLATION_PRICE_PER_MILLION = {"input": 0.75, "output": 4.50}
CHARS_PER_TOKEN = 4            # rough average for English prose
OUTPUT_TOKENS_PER_INPUT = 1.5  # a translation runs about as long as its source; the rest covers reasoning tokens
PROMPT_TOKENS_PER_CALL = 500   # the system prompt and wrapper sent with every batch

# Sending a request again with this phrase confirms a translation over MAX_TRANSLATION_CHARS.
CONFIRM_COST_PHRASE = "I accept the cost"


@dataclass(frozen=True)
class TranslationEstimate:
    chars: int
    words: int
    calls: int
    usd: float


def estimate_translation(paragraphs: list[Document], batch_chars: int = BATCH_CHARS) -> TranslationEstimate:
    """Estimate one base pass; flagged batches may need one additional correction."""
    chars = _chars(paragraphs)
    batches = batch_paragraphs(paragraphs, batch_chars)
    calls = len(batches)
    source_chars = sum(len(translation_source(batch)) - 2 * max(0, len(batch) - 1) for batch in batches)
    input_tokens = source_chars / CHARS_PER_TOKEN + calls * PROMPT_TOKENS_PER_CALL
    output_tokens = chars / CHARS_PER_TOKEN * OUTPUT_TOKENS_PER_INPUT
    usd = (input_tokens * TRANSLATION_PRICE_PER_MILLION["input"]
           + output_tokens * TRANSLATION_PRICE_PER_MILLION["output"]) / 1_000_000
    words = sum(len(doc.page_content.split()) for doc in paragraphs)
    return TranslationEstimate(chars, words, calls, usd)


def needs_cost_confirmation(paragraphs: list[Document], request: str,
                            max_chars: int = MAX_TRANSLATION_CHARS) -> bool:
    """True if the text is over max_chars and the request does not contain CONFIRM_COST_PHRASE."""
    confirmed = CONFIRM_COST_PHRASE.casefold() in " ".join(request.split()).casefold()
    return _chars(paragraphs) > max_chars and not confirmed


def cost_warning(title: str, portion: str, paragraphs: list[Document]) -> str:
    """The message shown instead of translating, so the reader can decide first."""
    est = estimate_translation(paragraphs)
    price = TRANSLATION_PRICE_PER_MILLION
    return (
        f"Translating {portion} of {title} is a large job: about {est.words:,} words of source text, "
        f"sent to the model in {est.calls} parts. Estimated cost: about ${est.usd:.2f} "
        f"(at ${price['input']:.2f} input and ${price['output']:.2f} output per million tokens; "
        f"the real cost can be higher). Some portions may need a second translation pass, increasing the cost.\n\n"
        f"To keep it small, ask for one chapter or section, for example "
        f"\"Translate the first chapter of {title}\".\n\n"
        f"To go ahead anyway, send your request again with the words "
        f"\"{CONFIRM_COST_PHRASE}\" added."
    )


# Labels a translator puts on notes of its own. A trailing paragraph that opens with one is
# dropped, unless the source itself has a paragraph opening the same way (an author's note).
ADDED_NOTE_LABELS = ("note:", "notes:", "translator's note", "translator’s note", "translation note",
                     "translator's notes", "translator’s notes", "[note", "(note")


def _note_label(paragraph: str) -> str | None:
    opening = paragraph.lstrip(" *_#>").casefold()
    return next((label for label in ADDED_NOTE_LABELS if opening.startswith(label)), None)


LIST_ITEM = re.compile(r"^\s*([-*•]|\d+[.)])\s")
SEPARATOR = re.compile(r"^\s*([-*_])\1{2,}\s*$")


def strip_added_notes(translation: str, source_text: str, *, source_has_notes: bool = False) -> str:
    """Remove a note the translator appended at the end that the source does not contain.

    Only a trailing block is removed: a paragraph opening with a note label, followed by
    nothing but list items, blank lines or a separator line. Text is never removed from the
    middle, and if removing the block would leave nothing, the translation is returned as is.
    When the source batch contains actual notes, an added-looking label may belong to
    one of them. Preserve it: text alone cannot distinguish it from invented commentary.
    """
    if source_has_notes:
        return translation
    source_labels = {_note_label(line.strip()) for line in source_text.splitlines()} - {None}
    # An author's "N.B." may come back as "Note:"; that is translated text, so keep it.
    if any(line.lstrip(" *_").casefold().startswith(("n.b", "nota bene")) for line in source_text.splitlines()):
        source_labels |= {"note:", "notes:", "[note", "(note"}
    paragraphs = [p.strip() for p in translation.strip().split("\n\n")]

    cut = len(paragraphs)
    for index in range(len(paragraphs) - 1, -1, -1):
        text = paragraphs[index]
        label = _note_label(text)
        if label is not None:
            if label in source_labels:
                break
            cut = index
            break
        if not (text == "" or LIST_ITEM.match(text) or SEPARATOR.match(text)):
            break
    if cut == len(paragraphs):
        return translation
    kept = paragraphs[:cut]
    while kept and (kept[-1] == "" or SEPARATOR.match(kept[-1])):
        kept.pop()
    if not kept:
        return translation
    return "\n\n".join(kept)
