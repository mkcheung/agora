"""Where a quote sits in its passage, and the text around it that the checkers read (SENTENCE_CHECK_PLAN.md §3.2).

A quote is found with the same normalising as ask.verify_citations (curly quotes folded, runs of whitespace made one
space, lower case), but it must also start and end at word boundaries. Positions are reported in the original
passage text, so the window and the exact-quote line are cut from the text as printed.

Pure code: no models, no network.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

MIN_WINDOW_WORDS = 60
MAX_WINDOW_WORDS = 150
QUOTE_FOLD = {"\u201c": '"', "\u201d": '"', "\u2019": "'", "\u2018": "'"}
# a full stop after one of these does not end a sentence (also: short words with no vowel, such as Mr, Dr, St, pp;
# dotted words, such as U.S. and A.D.; and short words before a number, such as No. 5 and Isa. 53)
ABBREVIATIONS = {"messrs", "esq", "viz", "vol", "ibid", "ed", "etc", "cf", "i.e", "e.g", "sect", "chap", "art", "cor",
                 "col", "mat", "matt", "eph", "ephes", "rom", "gen", "deut", "heb", "rev", "capt", "gov", "prof",
                 "hon", "lieut", "sir", "mrs"}
SENTENCE_END = re.compile(r"[.!?]+[\"'\u201d\u2019)\]]*(?=\s+(\S)|\s*$)")
SENTENCE_OPENERS = "\"'\u201c\u2018\u2019([\u00ab"
PASSAGE_END = re.compile(r"[.!?][\"'\u201d\u2019)\]]*\s*$")
APOSTROPHE = "'"  # after normalising, every single quotation mark is a straight one


def word_count(text: str) -> int:
    return len(text.split())


def normalize_with_map(text: str) -> tuple[str, list[int]]:
    """ask.normalize(text), with the index in ``text`` of every character of the result."""
    chars: list[str] = []
    origin: list[int] = []
    for i, c in enumerate(text):
        c = QUOTE_FOLD.get(c, c)
        if re.match(r"\s", c):
            if chars and chars[-1] == " ":
                continue
            c = " "
        chars.append(c)
        origin.append(i)
    while chars and chars[0] == " ":
        chars.pop(0)
        origin.pop(0)
    while chars and chars[-1] == " ":
        chars.pop()
        origin.pop()
    joined = "".join(chars)
    lowered = joined.lower()
    if len(lowered) == len(joined):  # one character in, one out: the map holds (also for a final sigma)
        return lowered, origin
    # rare letters (such as a dotted capital I) lower-case to two characters: repeat their index
    out_origin = [i for c, i in zip(chars, origin, strict=True) for _ in c.lower()]
    assert len(out_origin) == len(lowered)
    return lowered, out_origin


@dataclass(frozen=True)
class QuoteMatch:
    start: int        # in the original passage text
    end: int
    ambiguous: bool   # the quote occurs more than once; the first occurrence is used


def _inside_word(text: str, i: int, step: int) -> bool:
    """True when position ``i`` (the character just outside a match) continues the word: a letter or digit, or an
    apostrophe followed by one (the "s" of "farmer's" is not a word of its own)."""
    if not 0 <= i < len(text):
        return False
    if text[i] == APOSTROPHE:
        i += step
        return 0 <= i < len(text) and text[i].isalnum()
    return text[i].isalnum()


def find_quote(passage: str, quote: str) -> QuoteMatch | None:
    """The first occurrence of ``quote`` in ``passage`` that starts and ends at word boundaries, or None."""
    haystack, origin = normalize_with_map(passage)
    needle, _ = normalize_with_map(quote)
    if not needle:
        return None
    found = []
    at = haystack.find(needle)
    while at != -1:
        end = at + len(needle)
        open_ok = not needle[0].isalnum() or not _inside_word(haystack, at - 1, -1)
        close_ok = not needle[-1].isalnum() or not _inside_word(haystack, end, 1)
        if open_ok and close_ok:
            found.append(at)
        at = haystack.find(needle, at + 1)
    if not found:
        return None
    first = found[0]
    return QuoteMatch(origin[first], origin[first + len(needle) - 1] + 1, ambiguous=len(found) > 1)


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """(start, end) of each sentence of ``text``, without surrounding spaces. Every character outside them is space."""
    spans = []
    start = len(text) - len(text.lstrip())
    for m in SENTENCE_END.finditer(text):
        if m.end() <= start:
            continue
        following = m.group(1)
        if following is not None and not (following.isupper() or following.isdigit()
                                          or following in SENTENCE_OPENERS):
            continue
        if m.group(0) == "." and _abbreviation(text[start:m.start()], following):
            continue
        spans.append((start, m.end()))
        rest = text[m.end():]
        start = m.end() + len(rest) - len(rest.lstrip())
    if start < len(text.rstrip()):
        spans.append((start, len(text.rstrip())))
    return spans


def _abbreviation(before: str, following: str | None) -> bool:
    """True when the full stop after ``before`` ends an abbreviation or an initial, not a sentence."""
    word = re.search(r"([\w.]+)$", before)
    if not word:
        return False
    word = word.group(1).lower()
    if word in ABBREVIATIONS or (word.isalpha() and len(word) == 1):
        return True
    if word.isalpha() and len(word) <= 4 and not re.search(r"[aeiouy]", word):
        return True   # Mr, Dr, St, pp, ch
    if "." in word:
        return True   # U.S., A.D., e.g.
    return following is not None and following.isdigit() and word.isalpha() and len(word) <= 4   # No. 5, Isa. 53


def _covering(spans: list[tuple[int, int]], start: int, end: int) -> tuple[int, int]:
    """Indexes of the first and last sentence that overlap [start, end)."""
    hit = [k for k, (a, b) in enumerate(spans) if a < end and b > start]
    return hit[0], hit[-1]


def holding_span(passage: str, match: QuoteMatch) -> tuple[int, int]:
    """The passage sentence or sentences that hold the quote: the text an exact-quote line shows."""
    spans = sentence_spans(passage)
    lo, hi = _covering(spans, match.start, match.end)
    return spans[lo][0], spans[hi][1]


def cut_by_chunk_edge(passage: str, span: tuple[int, int], starts_cut: bool = False, ends_cut: bool = False) -> bool:
    """True when the span runs into an edge where the passage may have been cut mid-sentence.

    ``starts_cut`` and ``ends_cut`` say what is known (a later or earlier chunk of the same paragraph, or a web
    excerpt). Without that, a passage that starts in lower case or ends without a full stop counts as cut too.
    """
    stripped = passage.strip()
    lead = len(passage) - len(passage.lstrip())
    at_start = span[0] <= lead
    at_end = span[1] >= len(passage.rstrip())
    start_cut = starts_cut or (bool(stripped) and stripped[0].islower())
    end_cut = ends_cut or not PASSAGE_END.search(stripped)
    return (at_start and start_cut) or (at_end and end_cut)


@dataclass(frozen=True)
class Window:
    start: int     # in the original passage text
    end: int
    cut: bool      # a holding sentence over the word limit was cut around the quote

    def text(self, passage: str) -> str:
        return passage[self.start:self.end]


def _words_between(text: str, start: int, end: int) -> int:
    return word_count(text[start:end])


def _cut_long_holding(passage: str, span: tuple[int, int], match: QuoteMatch) -> Window:
    """MAX_WINDOW_WORDS words of an over-long holding sentence, centred on the quote, ending at a comma or semicolon
    when one is near. Quotes are at most 20 words (the hard checks), so the quote always fits."""
    words = [(m.start() + span[0], m.end() + span[0]) for m in re.finditer(r"\S+", passage[span[0]:span[1]])]
    first = next(k for k, (a, b) in enumerate(words) if b > match.start)
    last = max(k for k, (a, b) in enumerate(words) if a < match.end)
    if last - first + 1 > MAX_WINDOW_WORDS:
        raise ValueError("a quote longer than the window")
    room = MAX_WINDOW_WORDS - (last - first + 1)
    lo = max(0, first - room // 2)
    hi = min(len(words) - 1, lo + MAX_WINDOW_WORDS - 1)
    lo = max(0, hi - MAX_WINDOW_WORDS + 1)
    near = 20
    for k in range(lo, min(first, lo + near)):      # start just after a comma or semicolon near the left edge
        if passage[words[k][1] - 1] in ",;":
            lo = k + 1
            break
    for k in range(hi, max(last, hi - near), -1):   # end on a comma or semicolon near the right edge
        if passage[words[k][1] - 1] in ",;":
            hi = k
            break
    return Window(words[lo][0], words[hi][1], cut=True)


def window_for(passage: str, match: QuoteMatch) -> Window:
    """The evidence window of one quote (§3.2)."""
    body_start = len(passage) - len(passage.lstrip())
    body_end = len(passage.rstrip())
    if word_count(passage) <= MAX_WINDOW_WORDS:
        return Window(body_start, body_end, cut=False)
    spans = sentence_spans(passage)
    lo, hi = _covering(spans, match.start, match.end)
    if _words_between(passage, spans[lo][0], spans[hi][1]) > MAX_WINDOW_WORDS:
        return _cut_long_holding(passage, (spans[lo][0], spans[hi][1]), match)
    prefer_before = True  # widen one sentence at a time, alternating, starting before the quote (where "Some say" sits)
    while _words_between(passage, spans[lo][0], spans[hi][1]) < MIN_WINDOW_WORDS:
        options = [(lo - 1, hi), (lo, hi + 1)] if prefer_before else [(lo, hi + 1), (lo - 1, hi)]
        grown = next(((a, b) for a, b in options if a >= 0 and b < len(spans)
                      and _words_between(passage, spans[a][0], spans[b][1]) <= MAX_WINDOW_WORDS), None)
        if grown is None:
            break
        lo, hi = grown
        prefer_before = not prefer_before
    return Window(spans[lo][0], spans[hi][1], cut=False)


def merge_windows(passage: str, windows: list[Window]) -> list[Window]:
    """One passage's windows, with windows that overlap or touch (only spaces between) joined into one.

    The word limit holds for each quote's window; a merged window can be longer. Windows of one passage that do not
    touch stay separate: the premise built from them marks the gap between them.
    """
    merged: list[Window] = []
    for w in sorted(windows, key=lambda w: (w.start, w.end)):
        if merged and not passage[merged[-1].end:w.start].strip():
            last = merged.pop()
            w = Window(last.start, max(last.end, w.end), cut=last.cut or w.cut)
        merged.append(w)
    return merged


def trim_to_fit(text: str, keep: tuple[int, int], fits: Callable[[str], bool]) -> tuple[str, bool]:
    """``text`` with the fewest words taken from its ends, alternately from the start and the end, never from inside
    ``keep`` (character positions in ``text``), so that ``fits`` accepts it.

    ``fits`` must accept any shorter trim of a text it accepts (a token count does), so a binary search finds the
    fewest. Returns the text and whether anything was trimmed. If even the kept part does not fit, the kept part is
    returned and the caller decides (check A treats a premise that does not fit as a failure).
    """
    if fits(text):
        return text, False
    words = [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]
    if not words:
        return text, False
    before = next((k for k, (a, b) in enumerate(words) if b > keep[0]), 0)                     # words left of keep
    after = len(words) - 1 - max((k for k, (a, b) in enumerate(words) if a < keep[1]), default=len(words) - 1)

    def trimmed(steps: int) -> str:
        right = min(after, steps // 2)
        left = min(before, steps - right)
        right = min(after, steps - left)
        return text[words[left][0]:words[len(words) - 1 - right][1]]

    low, high = 1, before + after          # trimmed(high) is the kept part
    while low < high:
        middle = (low + high) // 2
        if fits(trimmed(middle)):
            high = middle
        else:
            low = middle + 1
    result = trimmed(high)
    return result, result != text.strip()
