"""Fetch bounded, complete evidence for one explicitly named corpus chapter.

Local reader blocks identify the expected records. Answer text always comes
from those records in the active vector namespace, after round-trip checks.
"""

import re

from langchain_core.documents import Document

from chunking import chunk_paragraphs
from config import ACTIVE_NAMESPACE
from embedding_input import embedding_hash
from reader import is_note, list_sections, place_notes, prep_cache_for_translation
from translation_requests import resolve_section_request

MAX_CHARS = 30_000
MAX_CHUNKS = 100


class ChapterEvidenceError(RuntimeError):
    """The active index does not contain the exact expected chapter evidence."""


def _key(value: str) -> str:
    return " ".join(value.split()).casefold()


_ALIASES = {"The Spirit of Laws": ("The Spirit of the Laws",)}


def _names(title: str) -> list[str]:
    return [title, *_ALIASES.get(title, ())]


def _phrase(name: str) -> str:
    return r"\s+".join(re.escape(word) for word in name.split())


def _whole(name: str) -> str:
    return r"(?<!\w)" + _phrase(name) + r"(?!\w)"


def _title_in_question(title: str, question: str) -> bool:
    return any(re.search(_whole(name), question, flags=re.IGNORECASE) for name in _names(title))


_REFERENCE = r"\b(?:volumes?|books?|parts?|chapters?|sections?)\s+(?:\d+|[ivxlcdm]+)\b|\bfirst\s+chapter\b"
# "Book XI, Chapter 6" is one reference to a place in a work.
_REFERENCES = re.compile(rf"(?:{_REFERENCE})(?:\s*,?\s*(?:{_REFERENCE}))*", flags=re.IGNORECASE)


def _every_reference_is_of(question: str, author: str, title: str) -> bool:
    """Every numbered reference reads "<reference> of <title>", perhaps "of the <title>" or "of <author>'s <title>"."""
    titles = "|".join(_phrase(name) for name in _names(title))
    owner = "|".join(_phrase(name) for name in (author, author.split()[-1]))
    of_work = re.compile(rf"\s+of\s+(?:the\s+)?(?:(?:{owner})['’]s\s+)?(?:{titles})(?!\w)", flags=re.IGNORECASE)
    references = list(_REFERENCES.finditer(question))
    return bool(references) and all(of_work.match(question, reference.end()) for reference in references)


def _work_scope_is_clear(question: str, author: str, title: str) -> bool:
    """Accept only recognized work scopes; ambiguous wording uses ordinary search.

    A sole catalog work is not evidence that another requested work is that work.
    Mask known identities and numbered references, then check explicit work-name
    clauses instead of guessing what an unfamiliar title refers to.
    """
    text = question
    for name in _names(title):
        text = re.sub(_whole(name), "WORK", text, flags=re.IGNORECASE)
    for name in (author, author.split()[-1]):
        text = re.sub(_whole(name), "AUTHOR", text, flags=re.IGNORECASE)
    text = re.sub(_REFERENCE, "REF", text, flags=re.IGNORECASE)
    # Unknown possessive titles must not inherit the author's sole known work.
    for match in re.finditer(r"\b(\w+)['’]s\s+", text, flags=re.IGNORECASE):
        if match[1] != "AUTHOR" or re.match(r"(?:WORK|REF)\b", text[match.end():]) is None:
            return False
    # An explicit work label is supported only when its title was recognized.
    text = re.sub(r"\b(?:work|text|novel|treatise|essay|title)\s+"
                  r"(?:(?:called|named|entitled|titled)\s+)?WORK\b", "WORK", text,
                  flags=re.IGNORECASE)
    if re.search(r"\b(?:work|text|novel|treatise|essay|title)\s+\S", text, flags=re.IGNORECASE):
        return False
    if re.search(r"\b(?:compare|versus|vs)\b", text, flags=re.IGNORECASE):
        return False
    allowed = r"(?:the\s+)?(?:(?:AUTHOR['’]s\s+)?(?:WORK|REF)|AUTHOR|(?:this|the)\s+(?:work|text|book))\b"
    for match in re.finditer(r"\b(?:in|from|according\s+to)\s+|(?<=REF)\s+of\s+", text,
                             flags=re.IGNORECASE):
        if re.match(allowed, text[match.end():], flags=re.IGNORECASE) is None:
            return False
    return True


def retrieve_named_chapter(question: str, author: str) -> list[Document] | None:
    """Return complete verified remote chapter chunks, or defer with None.

    Ambiguous work/chapter requests, unsupported smaller portions, and chapters
    above the bounds keep the existing retrieval route. An eligible chapter's
    missing or inconsistent remote records fail explicitly instead of silently
    answering from incomplete evidence or local reader text.
    """
    if not isinstance(question, str) or not isinstance(author, str):
        return None
    if re.search(r"\bchapters?\s+(?:\d+|[ivxlcdm]+)\b|\bfirst\s+chapter\b",
                 question, flags=re.IGNORECASE) is None:
        return None
    catalog = prep_cache_for_translation()
    works = {title: docs for title, docs in catalog.items()
             if docs and all(_key(doc.metadata.get("author", "")) == _key(author) for doc in docs)}
    if not works:
        return None
    named = [title for title in catalog if _title_in_question(title, question)]
    # Another author's title can also be an ordinary phrase ("The Social Contract", "The Will to Believe"). Read it
    # that way only when every chapter reference in the question is "<reference> of <this author's work>". Any
    # other title keeps the ordinary search: the question may be about that work, or about its chapter
    # ("Does Locke answer Leviathan chapter 13 in the Second Treatise?").
    own = [title for title in named if title in works]
    if len(own) == 1 and _every_reference_is_of(question, author, own[0]):
        named = own
    if any(title not in works for title in named):
        return None
    if len(named) > 1 or (not named and len(works) != 1):
        return None
    title = named[0] if named else next(iter(works))
    if not _work_scope_is_clear(question, author, title):
        return None
    paragraphs = place_notes(list(works[title]))
    sections = list_sections(paragraphs)
    selection = resolve_section_request("", paragraphs, sections, original_question=question)
    if selection.status != "matched" or len(selection.section_ids) != 1:
        return None
    selected = next(section for section in sections if section.id == selection.section_ids[0])
    blocks = paragraphs[selected.start:selected.end]
    prose = [doc for doc in blocks if not is_note(doc)]
    if not prose or "chapter" not in prose[0].metadata:
        return None
    if selected.chars > MAX_CHARS:
        return None
    chunks, ids = chunk_paragraphs(blocks)
    if not chunks or len(chunks) > MAX_CHUNKS:
        return None

    return fetch_verified_chunks(chunks, ids)


def fetch_verified_chunks(chunks, ids):
    """Fetch bounded expected chunks, validating the complete remote evidence contract."""
    if (not chunks or len(chunks) != len(ids) or len(set(ids)) != len(ids)
            or len(chunks) > MAX_CHUNKS):
        raise ChapterEvidenceError("Invalid bounded evidence selection.")

    # Import and instantiate vector access only for an eligible bounded chapter.
    from retrieval import get_vectorstore

    response = get_vectorstore().index.fetch(ids=ids, namespace=ACTIVE_NAMESPACE)
    if response.namespace != ACTIVE_NAMESPACE:
        raise ChapterEvidenceError("Named chapter evidence came from the wrong corpus namespace.")
    if set(response.vectors) != set(ids):
        raise ChapterEvidenceError("The active corpus is missing expected named chapter evidence.")
    results = []
    for ident, expected in zip(ids, chunks):
        record = response.vectors[ident]
        metadata = dict(record.metadata)
        if record.id != ident or metadata.get("text") != expected.page_content:
            raise ChapterEvidenceError(f"Named chapter evidence text or ID mismatch: {ident}")
        if metadata.get("corpus_version") != ACTIVE_NAMESPACE:
            raise ChapterEvidenceError(f"Named chapter evidence corpus version mismatch: {ident}")
        if metadata.get("embedded_text_sha256") != embedding_hash(expected):
            raise ChapterEvidenceError(f"Named chapter evidence embedding input mismatch: {ident}")
        for key, value in expected.metadata.items():
            actual = metadata.get(key)
            if key not in metadata or actual != value or (isinstance(actual, bool) and not isinstance(value, bool)):
                raise ChapterEvidenceError(f"Named chapter evidence source metadata mismatch ({key}): {ident}")
        # Keep the remotely returned metadata; only separate its storage text field.
        text = metadata.pop("text")
        results.append(Document(id=record.id, page_content=text, metadata=metadata))
    return results
