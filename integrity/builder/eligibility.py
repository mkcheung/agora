"""Eligibility filters EL-* (plan section 7.2). Every excluded paragraph records every reason that applies."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from integrity.builder.corpus import Paragraph
from integrity.common import sheets, storage, textnorm
from integrity.common.schema import skeleton_sha256
from integrity.common.settings import Settings

STOPWORDS = frozenset(
    ["a", "about", "after", "all", "also", "an", "and", "any", "are", "as", "at", "be", "been", "but", "by", "can", "could", "did", "do", "does", "for", "from", "had", "has", "have", "he", "her", "him", "his", "how", "i", "if", "in", "into", "is", "it", "its", "me", "more", "my", "no", "not", "of", "on", "one", "or", "our", "out", "she", "so", "some", "such", "than", "that", "the", "their", "them", "then", "there", "these", "they", "this", "those", "to", "up", "was", "we", "were", "what", "when", "which", "who", "will", "with", "would", "you", "your"]
)
LATIN_MARKERS = frozenset(["et", "est", "quod", "enim", "atque", "vel", "nec", "esse"])

OPENERS = ('"', "“", "(*", "(**")
INTRODUCER_RE = re.compile(
    r"(?:his words are|where he says|tells them thus|these words|a little after|in english thus|runs thus)"
    r"\s*[,:]?\s*$",
    re.IGNORECASE,
)
GAP_RE = re.compile(r"\[[^\]]*(?:Greek|dropped|lost|missing)", re.IGNORECASE)
END_CHARS = set(".?!:;\"'”’)]—")
MONEY_RE = re.compile(r"\bl\.\s|\blacs?\b|\bpagodas?\b|\bper cent\b|\blivres\b|\bsterling\b|£", re.IGNORECASE)
BIBLE_BOOKS = (
    "Gen|Exod|Ex|Lev|Num|Deut|Josh|Judg|Ruth|Sam|Kings|Chron|Ezra|Neh|Esth|Job|Psal|Ps|Prov|Eccl|Cant|Isa|Jer|"
    "Lam|Ezek|Dan|Hos|Joel|Amos|Obad|Jon|Mic|Nah|Hab|Zeph|Hag|Zech|Mal|Matt|Mat|Mark|Luke|John|Acts|Rom|Cor|"
    "Gal|Eph|Phil|Col|Thess|Tim|Tit|Heb|Jam|Pet|Jude|Rev"
)
BIBLE_RE = re.compile(r"\(\s*(?:[123]\s*)?(?:" + BIBLE_BOOKS + r")\.?\s+\d+")
# Chapter and verse with no bracket before them ("Gen. 9: 6", "1 John iii. 15"); counted only for
# authors with unbracketed_bible_refs, because Hobbes, Spinoza and Locke cite this way too.
UNBRACKETED_BIBLE_RE = re.compile(
    r"(?<![\w(])(?:[123]\s*)?(?:" + BIBLE_BOOKS + r")\.?\s+[ivxlcIVXLC\d]+\s*[:.,]\s*\d+")
EDITORIAL_RE = re.compile(r"^N\.B\.|\bthe editor\b|^Mr\. (?:Fox|Sheridan|Pitt)\b")

REASON_IDS = (
    "EL-type", "EL-len", "EL-rebuild", "EL-lang", "EL-quote-led", "EL-quoted", "EL-introducer", "EL-ibid",
    "EL-gap", "EL-midsentence", "EL-questions", "EL-money", "EL-bible", "EL-editorial", "EL-deny", "EL-used",
    "EL-voice",
)

_OPEN_CLOSE = {"“": "”", "‘": None}


def single_quoted_ranges(text: str) -> list[tuple[int, int]]:
    """Character ranges inside curly single quotation marks, for editions that quote with them.

    ‘ opens; the first later ’ that is not followed by a letter closes, so the apostrophes in
    "don’t" and "men’s" do not. An unclosed opening quote runs to the end of the paragraph.
    """
    ranges: list[tuple[int, int]] = []
    i = text.find("‘")
    while i != -1:
        j = text.find("’", i + 1)
        while j != -1 and j + 1 < len(text) and text[j + 1].isalpha():
            j = text.find("’", j + 1)
        end = len(text) if j == -1 else j + 1
        ranges.append((i, end))
        i = text.find("‘", end)
    return ranges


def _merged(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for s, e in sorted(ranges):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def quoted_ranges(text: str, single_quotes: bool = False) -> list[tuple[int, int]]:
    """Character ranges inside double quotation marks (curly pairs and straight toggles).

    An unclosed opening quote runs to the end of the paragraph. Single quotes are ignored
    (apostrophes) unless single_quotes is set (author setting single_quotes_are_quotations):
    then ‘…’ ranges are added and overlapping ranges merged. Straight quotes toggle; curly
    marks open and close.
    """
    ranges: list[tuple[int, int]] = []
    start: int | None = None
    for i, ch in enumerate(text):
        if ch == "“":
            if start is None:
                start = i
        elif ch == "”":
            if start is not None:
                ranges.append((start, i + 1))
                start = None
        elif ch == '"':
            if start is None:
                start = i
            else:
                ranges.append((start, i + 1))
                start = None
    if start is not None:
        ranges.append((start, len(text)))
    if single_quotes:
        ranges = _merged(ranges + single_quoted_ranges(text))
    return ranges


def quoted_fraction(text: str, single_quotes: bool = False) -> float:
    if not text:
        return 0.0
    return sum(e - s for s, e in quoted_ranges(text, single_quotes)) / len(text)


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-zÀ-ɏ']+", text.lower())


def stopword_ratio(text: str) -> float:
    w = _words(text)
    return sum(1 for x in w if x in STOPWORDS) / len(w) if w else 0.0


def latin_markers(text: str) -> int:
    return sum(1 for x in _words(text) if x in LATIN_MARKERS)


def question_fraction(text: str) -> float:
    sentences = [s for s in re.split(r"(?<=[.?!])[\"”’)]*\s+", text.strip()) if s.strip()]
    if not sentences:
        return 0.0
    return sum(1 for s in sentences if s.rstrip("\"”’) ").endswith("?")) / len(sentences)


def ends_with_introducer(text: str) -> bool:
    t = text.rstrip().rstrip("\"“”'‘’ ")
    return bool(INTRODUCER_RE.search(t))


# --------------------------------------------------------------------------- used paragraphs (EL-used)


@dataclass
class UsedIndex:
    """Block ids and skeleton hashes already used by published sheets (incl. retired) and live drafts."""

    block_ids: set[str] = field(default_factory=set)
    skeleton_hashes: set[str] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)

    def add(self, block_id: str | None, skel: str | None) -> None:
        if block_id:
            self.block_ids.add(block_id)
        if skel:
            self.skeleton_hashes.add(skel)


def _raw_sheet_anchors(path: Path) -> tuple[int, list[tuple[str | None, str | None, str | None]]] | None:
    """(number of cards, [(block_id, skeleton_sha256, hash of the anchor text)] for each card with a usable
    anchor) from a sheet file, read with no verification at all; None unless it is a regular file holding
    JSON with a cards list. For EL-used only: a sheet that fails to load still records which paragraphs
    were used."""
    if not path.is_file():  # a FIFO or device would block or never end; sheets.resolve rejects these too
        return None
    try:
        raw = storage.read_json(path)
    except (OSError, ValueError):
        return None
    cards = raw.get("cards") if isinstance(raw, dict) else None
    if not isinstance(cards, list):
        return None
    out: list[tuple[str | None, str | None, str | None]] = []
    for c in cards:
        a = c.get("anchor") if isinstance(c, dict) else None
        if not isinstance(a, dict):
            continue
        bid, sk, text = a.get("block_id"), a.get("skeleton_sha256"), a.get("text")
        row = (bid if isinstance(bid, str) and bid.strip() else None,
               sk if isinstance(sk, str) and sk.strip() else None,
               # text with no letters or digits ("* * *") has an empty skeleton: its hash identifies nothing
               skeleton_sha256(text) if isinstance(text, str) and textnorm.skeleton(text) else None)
        if any(row):
            out.append(row)
    return len(cards), out


def _fallback_warning(v: str, why: str, n_cards: int, n_anchors: int) -> str:
    if n_anchors == 0:
        detail = ("it lists no cards" if n_cards == 0 else
                  "its only card has no readable anchor" if n_cards == 1 else
                  f"none of its {n_cards} cards has a readable anchor")
        return f"sheet {v} skipped: {why} ({detail}); its paragraphs are NOT excluded (EL-used)"
    head = f"sheet {v} failed to load ({why}); EL-used still counts "
    if n_anchors == n_cards:
        return head + ("the anchor of its only card" if n_cards == 1 else f"the anchors of all {n_cards} of its cards")
    rest = n_cards - n_anchors
    return head + (f"the anchors of {n_anchors} of its {n_cards} cards; "
                   + ("1 card without a readable anchor is" if rest == 1 else
                      f"{rest} cards without a readable anchor are") + " NOT excluded")


def collect_used(data_dir: Path, exclude_batch: str | None = None) -> UsedIndex:
    """Scan every published sheet (retired cards stay in older versions) and every pending/approved draft.

    A sheet that fails strict loading (an edit, a later schema) still excludes its paragraphs: its anchors
    are read straight from the JSON, with a warning. Only a sheet that cannot be read at all, or has no
    readable anchor, is skipped (the warning says its paragraphs are NOT excluded); publish refuses to run
    while a sheet that cannot be read exists."""
    used = UsedIndex()
    for v in sheets.list_versions(data_dir):
        try:
            sheet = sheets.load_sheet(data_dir, v)
        except sheets.SheetError as e:
            why = str(e).splitlines()[0] if str(e) else type(e).__name__
            found = _raw_sheet_anchors(sheets.sheet_path(data_dir, v))
            if found is None:
                used.warnings.append(f"sheet {v} skipped: {why}; its paragraphs are NOT excluded (EL-used)")
                continue
            n_cards, anchors = found
            for bid, sk, text_sk in anchors:
                used.add(bid, sk)
                used.add(None, text_sk)
            used.warnings.append(_fallback_warning(v, why, n_cards, len(anchors)))
            continue
        for c in sheet.cards:
            used.add(c.anchor.block_id, c.anchor.skeleton_sha256)
    drafts = Path(data_dir) / "drafts"
    if drafts.is_dir():
        for bdir in sorted(p for p in drafts.iterdir() if p.is_dir()):
            if exclude_batch and bdir.name == exclude_batch:
                continue
            try:
                rows = storage.read_jsonl(bdir / "cards.jsonl")
            except (OSError, ValueError) as e:
                used.warnings.append(f"draft batch {bdir.name} skipped: {e}")
                continue
            for row in rows:
                if (row.get("review") or {}).get("status", "pending") in ("pending", "approved"):
                    a = row.get("anchor") or {}
                    used.add(a.get("block_id"), a.get("skeleton_sha256"))
    return used


def used_positions(paragraphs: list[Paragraph], used: UsedIndex, neighbor: int) -> set[str]:
    """block_ids excluded by EL-used: used paragraphs and their +-neighbor positions in the same work."""
    by_work: dict[str, list[Paragraph]] = {}
    for p in paragraphs:
        by_work.setdefault(p.work_id, []).append(p)
    out: set[str] = set()
    for plist in by_work.values():
        plist.sort(key=lambda p: p.position)
        for i, p in enumerate(plist):
            if p.block_id in used.block_ids or skeleton_sha256(p.text) in used.skeleton_hashes:
                for j in range(max(0, i - neighbor), min(len(plist), i + neighbor + 1)):
                    out.add(plist[j].block_id)
    return out


# --------------------------------------------------------------------------- evaluation


@dataclass
class Verdict:
    paragraph: Paragraph
    reasons: list[str]
    detail: dict[str, str] = field(default_factory=dict)

    @property
    def eligible(self) -> bool:
        return not self.reasons


def deny_reason(p: Paragraph, settings: Settings) -> str | None:
    for e in settings.eligibility.denylist:
        if e.work_id and e.work_id != p.work_id:
            continue
        if e.block_id and e.block_id != p.block_id:
            continue
        if e.locator_regex and not re.search(e.locator_regex, p.locator):
            continue
        if not (e.work_id or e.block_id or e.locator_regex):
            continue
        return e.reason or "denylist"
    return None


def evaluate(
    paragraphs: list[Paragraph], settings: Settings, used: UsedIndex | None = None
) -> list[Verdict]:
    """Verdict (all applicable reasons) for every paragraph, in corpus order."""
    by_block = {p.block_id: p for p in paragraphs}
    by_work: dict[str, list[Paragraph]] = {}
    for p in paragraphs:
        by_work.setdefault(p.work_id, []).append(p)
    prev: dict[str, Paragraph | None] = {}
    for plist in by_work.values():
        plist.sort(key=lambda p: p.position)
        for i, p in enumerate(plist):
            prev[p.block_id] = plist[i - 1] if i else None
    excluded_used = used_positions(paragraphs, used, settings.build.neighbor_exclusion) if used else set()
    rules_cache: dict[str, dict[str, Any]] = {}
    out: list[Verdict] = []
    for p in paragraphs:
        r = rules_cache.setdefault(p.author, settings.author_rules(p.author))
        text = p.text
        reasons: list[str] = []
        detail: dict[str, str] = {}

        def hit(rid: str, why: str = "", _r: list[str] = reasons, _d: dict[str, str] = detail) -> None:
            _r.append(rid)
            if why:
                _d[rid] = why

        if p.content_type not in r["content_types"]:
            hit("EL-type", p.content_type)
        if not (r["min_chars"] <= len(text) <= r["max_chars"]):
            hit("EL-len", str(len(text)))
        if p.rebuild_uncertain:
            hit("EL-rebuild")
        sr, lm = stopword_ratio(text), latin_markers(text)
        if sr < r["min_stopword_ratio"] or lm > r["max_latin_markers"]:
            hit("EL-lang", f"stopwords={sr:.2f} latin={lm}")
        single = r["single_quotes_are_quotations"]
        if text.lstrip().startswith(OPENERS + (("‘",) if single else ())):
            hit("EL-quote-led")
        qf = quoted_fraction(text, single)
        if qf > r["max_quoted_fraction"]:
            hit("EL-quoted", f"{qf:.2f}")
        pv = prev.get(p.block_id)
        if pv is not None and ends_with_introducer(pv.text):
            hit("EL-introducer")
        if text.rstrip().endswith("Ibid.)"):
            hit("EL-ibid")
        if GAP_RE.search(text):
            hit("EL-gap")
        stripped = text.rstrip()
        if stripped and stripped[-1] not in END_CHARS:
            hit("EL-midsentence", stripped[-20:])
        qfr = question_fraction(text)
        if qfr > r["max_question_fraction"]:
            hit("EL-questions", f"{qfr:.2f}")
        n_money = len(MONEY_RE.findall(text))
        if n_money > r["max_money_terms"]:
            hit("EL-money", str(n_money))
        n_bible = len(BIBLE_RE.findall(text))
        if r["unbracketed_bible_refs"]:
            n_bible += len(UNBRACKETED_BIBLE_RE.findall(text))
        if n_bible > r["max_bible_refs"]:
            hit("EL-bible", str(n_bible))
        if EDITORIAL_RE.search(text):
            hit("EL-editorial")
        d = deny_reason(p, settings)
        if d is not None:
            hit("EL-deny", d)
        if p.block_id in excluded_used:
            hit("EL-used")
        if p.meta.get("voice"):
            # the parser marks words by other hands (quotation, document): never the author's claim
            hit("EL-voice", p.meta["voice"])
        out.append(Verdict(p, reasons, detail))
    del by_block
    return out


def eligible_paragraphs(verdicts: list[Verdict]) -> list[Paragraph]:
    return [v.paragraph for v in verdicts if v.eligible]


def reason_counts(verdicts: list[Verdict]) -> Counter:
    c: Counter = Counter()
    for v in verdicts:
        c.update(v.reasons)
    return c


def normalize_reason(name: str) -> str:
    n = name.strip()
    if n.upper().startswith("EL-"):
        n = n[3:]
    for rid in REASON_IDS:
        if rid[3:].lower() == n.lower():
            return rid
    raise ValueError(f"unknown reason {name!r}; known: {', '.join(REASON_IDS)}")


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)
