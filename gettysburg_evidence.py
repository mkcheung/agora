"""Conservative scope resolution for the short, verified Gettysburg Address.

Only unmistakable requests take this route. Everything else keeps vector search.
Citation evidence always comes from the active index, never local reader text.
"""
import re

from chapter_evidence import ChapterEvidenceError, fetch_verified_chunks
from chunking import chunk_paragraphs
from reader import load_work, place_notes

AUTHOR = "Abraham Lincoln"
TITLE = "The Gettysburg Address"
WORK_ID = "pg2659:gettysburg"
CHUNKS = 3  # the verified selection; also the smallest evidence bound this route can honour
_TITLE = re.compile(r"\b(?:the\s+)?gettysburg\s+address\b", re.I)
_PHRASE = re.compile(r"\b(?:a\s+)?new\s+birth\s+of\s+freedom\b", re.I)
_AUTHOR = re.compile(r"\b(?:abraham\s+)?lincoln(?:['’]s)?\b", re.I)
# A small vocabulary accepts question framing, not another topic, work or restriction.
_FRAMING = frozenset("what does did do mean means meant meaning by explain please the a an "
                     "in of at on about say said saying argue argued argument message tell me us "
                     "is was how why should we understand interpret idea phrase words sentence "
                     "main central point significance his call called for can could would you".split())


def has_gettysburg_scope(question, filters=None):
    """Recognise clear positive scope without consuming conflicting filters or qualifiers."""
    if not isinstance(question, str):
        return False
    if filters not in (None, {}, {"author": AUTHOR}):
        return False
    question = " ".join(question.split())
    title, phrase = _TITLE.search(question), _PHRASE.search(question)
    if not (title or phrase):
        return False
    # Unfiltered search needs an explicit identity, not just a phrase used in everyday speech.
    if not filters and not (title or _AUTHOR.search(question)):
        return False
    rest = _AUTHOR.sub(" ", _PHRASE.sub(" ", _TITLE.sub(" ", question)))
    return not (set(re.findall(r"\w+", rest.casefold())) - _FRAMING)


def retrieve_gettysburg(question, max_chunks=8, filters=None):
    """Fetch all three remote chunks for a recognized request, or defer without I/O."""
    if not has_gettysburg_scope(question, filters):
        return None
    if max_chunks < CHUNKS:
        return None  # preserve a caller's requested evidence bound, before parsing the corpus
    blocks = place_notes(load_work(TITLE))
    if (len(blocks) != 3 or sum(len(d.page_content) for d in blocks) > 2000
            or any(d.metadata.get('author') != AUTHOR or d.metadata.get('work_id') != WORK_ID for d in blocks)):
        raise ChapterEvidenceError("Gettysburg's bounded source selection has changed.")
    chunks, ids = chunk_paragraphs(blocks)
    if len(chunks) != CHUNKS:
        raise ChapterEvidenceError("Gettysburg's expected three-chunk selection has changed.")
    return fetch_verified_chunks(chunks, ids)
