"""Answers written as checked sentences (SENTENCE_CHECK_PLAN.md §3; wording and layout in ANSWER_FORMAT_SPEC.md).

The writer returns sentences, each with the quotes that support it. Code checks each sentence, and code alone
writes the text readers see: the marks, the exact-quote lines and the fixed lines. So nothing the writer types can
pose as a mark, a rendering or a checked quotation.

This module holds the pure parts: the wire schema, the hard checks, the decision, the fail-safe wording and the
layout. The model calls live elsewhere and are passed in as results.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from display_guards import FALLBACK_MARKER, contains_reserved_phrase
from evidence_window import (
    MAX_WINDOW_WORDS,
    cut_by_chunk_edge,
    find_quote,
    holding_span,
    word_count,
)
from strength_scales import stronger

NO_EVIDENCE = "The provided passages do not answer this question."  # the same text as ask.INSUFFICIENT_EVIDENCE_ANSWER
OUTAGE = "I couldn't check this answer right now. Please try again."
NOTHING_CHECKED = "I couldn't check any part of this answer against the texts."
COULDNT_CHECK = "I couldn't check this point against the text."
LEFT_OUT = "Some points were left out because they could not be checked."
GAPS = "The passages provided do not answer every part of this question."

WEB_AUTHOR = "Web source"
WEB_PREFIX = "web:"
WEB_TITLE_CHARS = 80
SPEAKERS = {
    "own": "{author} writes",
    "quotation": "{author} quotes another writer",
    "document": "{author} reproduces a document",
}

QUOTE_WORDS = (4, 20)
MAX_SUPPORTS = 3
MAX_SENTENCE_WORDS = 60
HIGH_RISK_WORDS = 40

# quotation marks that pair in order: " “ ” « » „ ‹ › ‚
PAIRED_QUOTES = "\"\u201c\u201d\u00ab\u00bb\u201e\u2039\u203a\u201a"
SINGLE_OPEN = "'\u2018"     # ' ‘ (’ before a word is an elision, as in ’tis)
SINGLE_CLOSE = "'\u2019"    # ' ’
EDGE_PUNCTUATION = " .,;:!?\"'\u201c\u201d\u2018\u2019\u00ab\u00bb\u201e\u2039\u203a\u201a\u2026-\u2013\u2014[]"
BRACKETS_ALLOWED = "[]{}\u201e\u201a"   # opening and closing punctuation that is not a parenthesis
# kinds of paired quotation mark; one sentence may use only one kind, so nested or mixed marks cannot hide words
QUOTE_KINDS = ("\"", "\u201c\u201d", "\u00ab\u00bb", "\u2039\u203a", "\u201e\u201a")
OTHER_QUOTES = "\u201f\u201b\u275b\u275c\u275d\u275e`\u00b4\u2032\u2033"   # ‟ ‛ ❛ ❜ ❝ ❞ ` ´ ′ ″

# what the hard checks find; which group a problem is in decides where its sentence goes
EVIDENCE = {"unknown passage", "quote not found"}           # correction, then the whole answer is refused
FORM = {"quoted words not found", "unusual quotation marks",  # correction, then the exact-quote step
        "parentheses", "reserved phrase"}
SHAPE = {"quote length", "support count", "no text"}         # the exact-quote step
LENGTH = {"too long"}                                        # one rewrite, then the exact-quote step
LEFT_OUT_KIND = "no support"                                 # left out


# ---- the writer's wire schema ----

class SupportWire(BaseModel):
    passage_id: str = Field(description="Passage ID copied exactly from the passage header")
    quote: str = Field(description="4 to 20 consecutive words copied verbatim from that passage, with no parentheses")


class SentenceWire(BaseModel):
    id: int = Field(description="1, 2, 3 ... in order")
    text: str = Field(description="One sentence, without citation marks or parentheses")
    support: list[SupportWire] = Field(description="1 to 3 quotes that together state everything the sentence says")


class AnswerWire(BaseModel):
    sentences: list[SentenceWire] = Field(description="The answer, one sentence at a time; empty if the passages "
                                                      "do not answer the question")
    leaves_gaps: bool = Field(description="True if the passages do not answer every part of the question")


def numbered(answer: AnswerWire) -> AnswerWire:
    """The answer with its sentences numbered 1, 2, 3 ... by position; the writer's own ids are not trusted."""
    sentences = [s.model_copy(update={"id": i}) for i, s in enumerate(answer.sentences, start=1)]
    return answer.model_copy(update={"sentences": sentences})


# ---- sources ----

def clean(text: str) -> str:
    """The one spacing rule for text from outside the code: any run of whitespace becomes one space."""
    return " ".join(text.split())


def _is_parenthesis(c: str) -> bool:
    """A parenthesis or a look-alike (full-width, small, superscript, ornamental)."""
    return unicodedata.category(c) in ("Ps", "Pe") and c not in BRACKETS_ALLOWED


def has_parentheses(text: str) -> bool:
    return any(_is_parenthesis(c) for c in unicodedata.normalize("NFKC", text))


def clean_web_title(title: str) -> str | None:
    """A web title safe to print, or None when nothing is left of it (spec §2)."""
    title = "".join(" " if _is_parenthesis(c) or c in PAIRED_QUOTES else c for c in title)
    title = re.sub(r"(?<!\w)['\u2018\u2019]|['\u2018\u2019](?!\w)", " ", title)  # apostrophes inside words stay
    title = re.sub(r"quoted\s*exactly\s*,\s*not\s*paraphrased", " ", title, flags=re.IGNORECASE)
    title = clean(title)[:WEB_TITLE_CHARS].strip()
    if not title or contains_reserved_phrase(title) or has_parentheses(title):
        return None
    return title


@dataclass(frozen=True)
class Source:
    """A retrieved passage and who is speaking in it, from the document's own metadata."""

    passage_id: str
    text: str
    author: str
    work: str
    locator: str
    chapter: int | None = None
    section: int | None = None
    voice: str = "own"            # own, quotation, document or web
    title: str | None = None      # web pages only
    starts_cut: bool = False      # an earlier chunk of the same paragraph exists, or the text is a web excerpt
    ends_cut: bool = False        # a later chunk exists, or a web excerpt

    @classmethod
    def from_document(cls, document) -> Source:
        meta = document.metadata
        passage_id = meta["passage_id"]
        common = {"passage_id": passage_id, "text": document.page_content, "author": meta["author"],
                  "work": meta["work"], "locator": meta["locator"], "chapter": meta.get("chapter"),
                  "section": meta.get("section")}
        if passage_id.startswith(WEB_PREFIX):
            raw = meta.get("work") or ""   # web_search falls back to the address when a page has no title
            title = None if clean(raw) == clean(meta["locator"]) else clean_web_title(raw)
            return cls(**common, voice="web", title=title, starts_cut=True, ends_cut=True)
        voice = meta.get("voice") or "own"
        if voice not in SPEAKERS:
            raise ValueError(f"passage {passage_id} has an unknown voice: {voice!r}")
        chunk, count = meta.get("chunk"), meta.get("chunk_count")   # floats when read back from Pinecone
        return cls(**common, voice=voice, starts_cut=chunk is not None and int(chunk) > 0,
                   ends_cut=chunk is not None and count is not None and int(chunk) < int(count) - 1)


def mark(source: Source) -> str:
    if source.voice == "web":
        address = clean(source.locator)
        return f"({WEB_AUTHOR}, {source.title}, {address})" if source.title else f"({WEB_AUTHOR}, {address})"
    return f"({clean(source.author)}, {clean(source.work)}, {clean(source.locator)})"


def citation_fields(source: Source, quote: str) -> dict:
    """The fields of an ask.Citation for a shown quote, copied from the passage so verify_citations accepts it."""
    return {"author": source.author, "work": source.work, "chapter": source.chapter, "section": source.section,
            "quote": quote, "passage_id": source.passage_id, "locator": source.locator}


# ---- hard checks (plan §3.3) ----

@dataclass(frozen=True)
class Problem:
    kind: str
    detail: str = ""


def quoted_stretches(text: str) -> list[str] | None:
    """The words a sentence puts in quotation marks; None when its paired quotation marks do not pair up.

    Double marks and guillemets pair in order. Single marks count only as a pair that opens before a word and
    closes after one, so apostrophes (don't, the farmers' rule, ’tis) are not taken for quotation marks.
    ``text`` is in NFKC form (sentence_problems makes it so).
    """
    paired = [i for i, c in enumerate(text) if c in PAIRED_QUOTES]
    if len(paired) % 2:
        return None
    stretches = [text[a + 1:b] for a, b in zip(paired[::2], paired[1::2], strict=True)]
    opened = None
    for i, c in enumerate(text):
        before = text[i - 1] if i else " "
        after = text[i + 1] if i + 1 < len(text) else " "
        if opened is None and c in SINGLE_OPEN and not before.isalnum() and after.isalnum():
            opened = i
        elif opened is not None and c in SINGLE_CLOSE and not before.isspace() and not after.isalnum():
            stretches.append(text[opened + 1:i])
            opened = None
    return stretches


def sentence_problems(sentence: SentenceWire, sources: dict[str, Source]) -> list[Problem]:
    """Every hard-check problem of one sentence (an empty list means it may go on to checks A and B)."""
    if not sentence.support:
        return [Problem(LEFT_OUT_KIND)]
    problems = []
    cited = []
    for support in sentence.support:
        source = sources.get(support.passage_id)
        if source is None:
            problems.append(Problem("unknown passage", support.passage_id))
            continue
        cited.append(source)
        if find_quote(source.text, support.quote) is None:
            problems.append(Problem("quote not found", f"{support.passage_id}: {support.quote}"))
        if not QUOTE_WORDS[0] <= word_count(support.quote) <= QUOTE_WORDS[1]:
            problems.append(Problem("quote length", support.quote))
    if len(sentence.support) > MAX_SUPPORTS:
        problems.append(Problem("support count", str(len(sentence.support))))
    text = unicodedata.normalize("NFKC", sentence.text)   # look-alike marks become the plain ones
    if not any(c.isalnum() for c in text):
        problems.append(Problem("no text"))
    if any(c in OTHER_QUOTES for c in text) or sum(any(c in kind for c in text) for kind in QUOTE_KINDS) > 1:
        problems.append(Problem("unusual quotation marks"))
    if has_parentheses(text):
        problems.append(Problem("parentheses"))
    if contains_reserved_phrase(text):
        problems.append(Problem("reserved phrase"))
    stretches = quoted_stretches(text)
    if stretches is None:
        problems.append(Problem("quoted words not found", "unpaired quotation marks"))
    else:
        for stretch in stretches:
            words = stretch.strip(EDGE_PUNCTUATION)
            if words and not any(find_quote(source.text, words) for source in cited):
                problems.append(Problem("quoted words not found", words))
    if word_count(text) > MAX_SENTENCE_WORDS:
        problems.append(Problem("too long", str(word_count(text))))
    return problems


def needs_correction(problems: dict[int, list[Problem]]) -> bool:
    """True when the writer gets its one correction: a problem with the evidence or the form of a sentence."""
    return any(p.kind in EVIDENCE | FORM for found in problems.values() for p in found)


def refused(problems: dict[int, list[Problem]]) -> bool:
    """True when the whole answer is refused: a quote or passage is still fake (after the correction)."""
    return any(p.kind in EVIDENCE for found in problems.values() for p in found)


def route(problems: list[Problem], rewritten: bool = False) -> str:
    """Where a sentence goes after its hard checks: refuse (the whole answer), left_out, exact (§3.8 step 2),
    rewrite (step 1; a sentence already rewritten goes to exact instead) or check (on to checks A and B).

    Call it once the one correction is spent (needs_correction decides whether the writer gets it). A rewrite gets
    no correction: its form problems send it straight to exact.
    """
    kinds = {p.kind for p in problems}
    if kinds & EVIDENCE:
        return "refuse"
    if LEFT_OUT_KIND in kinds:
        return "left_out"
    if kinds & (FORM | SHAPE):
        return "exact"
    if kinds & LENGTH:
        return "exact" if rewritten else "rewrite"
    return "check"


# ---- triggers and the decision (plan §3.4 to §3.7) ----

def high_risk(text: str, window: str) -> bool:
    """A sentence needs check A's stricter threshold (the ladder finds a stronger word, or it is long)."""
    return stronger(text, window) is not None or word_count(text) > HIGH_RISK_WORDS


@dataclass(frozen=True)
class Thresholds:
    normal: float
    strict: float        # for high-risk sentences
    drift: float = 0.0   # raised on a machine other than the one the thresholds were tuned on (plan §3.5)


def check_a_passes(score: float, risky: bool, thresholds: Thresholds) -> bool:
    return score >= (thresholds.strict if risky else thresholds.normal) + thresholds.drift


def check_b_passes(answers: list[bool] | None, questions: int = 6) -> bool:
    """Check B passes only on a reply that parsed and answers "no" to every question."""
    return answers is not None and len(answers) == questions and not any(answers)


def same_supports(original: SentenceWire, rewrite: SentenceWire) -> bool:
    """A rewrite keeps exactly the supports of the sentence it replaces (plan §3.8 step 1)."""
    return [(s.passage_id, s.quote) for s in original.support] == [(s.passage_id, s.quote) for s in rewrite.support]


# ---- the exact-quote step (plan §3.8 step 2) ----

@dataclass(frozen=True)
class ExactLine:
    source: Source
    start: int                 # the holding text, in the passage
    end: int
    quotes: tuple[str, ...]    # the sentence's quotes that this line shows

    @property
    def holding(self) -> str:
        return clean(self.source.text[self.start:self.end])

    def checkable(self) -> bool:
        """False when the reader would see more or less than the checker saw: the holding text is over the word
        limit or runs into a cut edge of the passage. Such a line goes straight to "couldn't check"."""
        source = self.source
        return (word_count(self.holding) <= MAX_WINDOW_WORDS
                and not cut_by_chunk_edge(source.text, (self.start, self.end), source.starts_cut, source.ends_cut))

    def text(self) -> str:
        source = self.source
        if source.voice == "web":
            speaker = f"A web page titled {source.title} says" if source.title else "A web page says"
        else:
            speaker = SPEAKERS[source.voice].format(author=clean(source.author))
        return f'{speaker} {FALLBACK_MARKER} "{self.holding}" {mark(source)}'


@dataclass
class _Span:
    start: int
    end: int
    first: int                                   # the position of its first quote in the sentence
    quotes: list[tuple[int, str]]                # (position in the sentence, quote)


def exact_lines(sentence: SentenceWire, sources: dict[str, Source]) -> list[ExactLine]:
    """One line for each quote of a sentence, quotes of one passage whose holding texts overlap or touch sharing a
    line; in the order of the sentence's quotes. Quotes that cannot be found give no line."""
    by_passage: dict[str, list[_Span]] = {}
    for position, support in enumerate(sentence.support):
        source = sources.get(support.passage_id)
        match = find_quote(source.text, support.quote) if source else None
        if match:
            start, end = holding_span(source.text, match)
            by_passage.setdefault(support.passage_id, []).append(
                _Span(start, end, position, [(position, support.quote)]))
    lines = []
    for passage_id, spans in by_passage.items():
        text = sources[passage_id].text
        merged: list[_Span] = []
        for span in sorted(spans, key=lambda s: (s.start, s.end)):
            last = merged[-1] if merged else None
            if last and (span.start <= last.end or not text[last.end:span.start].strip()):
                last.end = max(last.end, span.end)
                last.first = min(last.first, span.first)
                last.quotes += span.quotes
            else:
                merged.append(span)
        for span in merged:
            quotes = tuple(quote for _, quote in sorted(span.quotes))
            lines.append((span.first, ExactLine(sources[passage_id], span.start, span.end, quotes)))
    return [line for _, line in sorted(lines, key=lambda pair: pair[0])]


# ---- layout (spec §2) ----

def checked_sentence(text: str, cited: list[Source]) -> str:
    """A checked sentence with one mark per passage, before a final full stop or after a space."""
    text = clean(text)
    marks = " ".join(mark(source) for source in cited)
    if text.endswith(".") and text[-2:-1] not in (".", "\u2026"):
        return f"{text[:-1].rstrip()} {marks}."
    return f"{text} {marks}"


def couldnt_check_line(failed: list[Source]) -> str:
    return " ".join([COULDNT_CHECK] + [mark(source) for source in failed])


def cited_sources(sentence: SentenceWire, sources: dict[str, Source]) -> list[Source]:
    """The passages a sentence cites, each once, in the order they first appear in its quotes."""
    seen = dict.fromkeys(s.passage_id for s in sentence.support)
    return [sources[passage_id] for passage_id in seen]


@dataclass(frozen=True)
class Outcome:
    """What became of one sentence: shown as checked, turned into exact-quote lines, or left out."""

    sentence: SentenceWire                                     # as finally checked (a matched rewrite, if any)
    kind: str                                                  # checked, exact or left_out
    lines: tuple[tuple[ExactLine, bool], ...] = ()             # exact only: each line and whether it passed
    rewritten: bool = False


@dataclass(frozen=True)
class Rendered:
    text: str
    status: str                                                # checked, nothing_checked or no_evidence
    citations: list[dict] = field(default_factory=list)        # ask.Citation fields of the shown quotes


def _validate(answer: AnswerWire, outcomes: list[Outcome], sources: dict[str, Source]) -> None:
    """Refuse outcomes that do not fit the answer, so a mistake in the caller cannot show unchecked text."""
    if [o.sentence.id for o in outcomes] != [s.id for s in answer.sentences]:
        raise ValueError("one outcome per sentence, in order, is required")
    for original, outcome in zip(answer.sentences, outcomes, strict=True):
        if not same_supports(original, outcome.sentence) or (
                not outcome.rewritten and outcome.sentence.text != original.text):
            raise ValueError(f"sentence {original.id} changed without a matched rewrite")
        problems = sentence_problems(outcome.sentence, sources)
        kind = outcome.kind
        if kind == "left_out" and outcome.sentence.support:
            raise ValueError(f"sentence {outcome.sentence.id} has supports and cannot be left out")
        if kind == "checked" and route(problems, outcome.rewritten) != "check":
            raise ValueError(f"sentence {outcome.sentence.id} did not pass its hard checks")
        if kind == "exact" and route(problems, outcome.rewritten) in ("refuse", "left_out"):
            raise ValueError(f"sentence {outcome.sentence.id} cannot become exact-quote lines")
        if kind == "exact" and tuple(line for line, _ in outcome.lines) != tuple(exact_lines(outcome.sentence,
                                                                                           sources)):
            raise ValueError(f"sentence {outcome.sentence.id} has exact-quote lines that are not its own")
        if kind not in ("checked", "exact", "left_out"):
            raise ValueError(f"unknown outcome: {kind!r}")


def render(answer: AnswerWire, outcomes: list[Outcome], sources: dict[str, Source]) -> Rendered:
    """The text readers see, and the citations behind it (spec §2). ``outcomes`` has one entry per sentence."""
    _validate(answer, outcomes, sources)
    if not outcomes:
        return Rendered(NO_EVIDENCE, "no_evidence")
    paragraphs: list[str] = []
    running: list[str] = []          # consecutive checked sentences, one paragraph
    shown: dict[tuple[str, str], Source] = {}
    left_out = 0

    def add_line(line: str) -> None:
        if running:
            paragraphs.append(" ".join(running))
            running.clear()
        elif paragraphs and paragraphs[-1] == line:
            return                   # the same line just above is not shown twice
        paragraphs.append(line)

    for outcome in outcomes:
        if outcome.kind == "left_out":
            left_out += 1
        elif outcome.kind == "checked":
            running.append(checked_sentence(outcome.sentence.text, cited_sources(outcome.sentence, sources)))
            for support in outcome.sentence.support:
                shown.setdefault((support.passage_id, support.quote), sources[support.passage_id])
        else:
            failed: dict[str, Source] = {}
            for line, passed in outcome.lines:
                if passed and line.checkable():
                    add_line(line.text())
                    for quote in line.quotes:
                        shown.setdefault((line.source.passage_id, quote), line.source)
                else:
                    failed.setdefault(line.source.passage_id, line.source)
            if failed:
                add_line(couldnt_check_line(list(failed.values())))
    if running:
        paragraphs.append(" ".join(running))
    if not shown:
        return Rendered(NOTHING_CHECKED, "nothing_checked")
    if left_out:
        paragraphs.append(LEFT_OUT)
    if answer.leaves_gaps:
        paragraphs.append(GAPS)
    citations = [citation_fields(source, quote) for (_, quote), source in shown.items()]
    return Rendered("\n\n".join(paragraphs), "checked", citations)
