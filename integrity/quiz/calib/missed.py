"""Sentences the judge never support-checked (plan section 4, the missed-sentence block).

A sentence counts as checked when it overlaps the answer span of a claim that got a support verdict (judge
errors do not count). The rest are tagged by the owner and the reviewer; if either says substantive it is
substantive, and up to 10 of those (seeded) are graded against the answer's retrieved passages, less any passage
a trap or decoy showed (never shown again). A sentence with no passage left is not drawn.
"""

from __future__ import annotations

import random
import re
from typing import Any

from integrity.quiz.calib.population import Answer, Passage, keys_of, passages_of

LIMIT = 10
_ABBREV = re.compile(r"\b(?:vol|vols|no|nos|ch|chap|p|pp|para|sect|sec|art|bk|e\.g|i\.e|cf|mr|mrs|dr|st|viz|ibid)\.$",
                     re.IGNORECASE)
_END = re.compile(r"[.!?]+[\"'’”)\]]*(?=\s)|\n+")
_LIST_MARK = re.compile(r"^(?:\d+|[ivxlcdm]+|[a-z])[.)]$", re.IGNORECASE)  # "1." or "iv." starts a list item


def sentences(text: str) -> list[tuple[int, int]]:
    """Sentence spans: a break after . ! ? followed by space, or a newline. A common abbreviation ("Vol.") or a list
    number ("1.") is not a break."""
    spans, start = [], 0
    for m in _END.finditer(text):
        if m.group().startswith(".") and (_ABBREV.search(text[max(start, m.start() - 6):m.start() + 1])
                                          or _LIST_MARK.match(text[start:m.end()].strip())):
            continue
        spans.append((start, m.end()))
        start = m.end()
    spans.append((start, len(text)))
    return [(s + len(text[s:e]) - len(text[s:e].lstrip()), e) for s, e in spans if text[s:e].strip()]


def unchecked(answer: Answer) -> list[tuple[str, str]]:
    """(sentence id, sentence) for every sentence of the answer that no support-checked claim overlaps."""
    judged = {r["claim_id"] for r in answer.judged["support"] if r["status"] != "judge_error"}
    checked = [c["span"] for c in answer.judged["claims"]["items"] if c["claim_id"] in judged]
    text = answer.result["answer"]
    out = []
    for k, (s, e) in enumerate(sentences(text)):
        if not any(a < e and s < b for a, b in checked):
            out.append((f"{answer.uid}#{k}", text[s:e].strip()))
    return out


def tag_sheet(answers: list[Answer], seed: str) -> list[dict[str, Any]]:
    """The tagging sheet: every unchecked sentence of the stage's real answers, in a seeded order."""
    entries = [{"sid": sid, "answer_uid": a.uid, "display": {"kind": "tag", "sentence": text}}
               for a in answers for sid, text in unchecked(a)]
    entries.sort(key=lambda e: e["sid"])
    random.Random(f"{seed}:tags").shuffle(entries)
    return entries


TAGS = ("substantive", "framing")


def choose(owner: dict[str, str], reviewer: dict[str, str], seed: str, usable: set[str],
           limit: int = LIMIT) -> list[str]:
    """Up to ``limit`` usable sentence ids that either tagger called substantive, in a seeded choice."""
    if set(owner) != set(reviewer):
        raise ValueError("the owner and the reviewer must tag the same sentences")
    if bad := sorted(s for s, t in reviewer.items() if t not in TAGS):
        raise ValueError(f"reviewer tags must be one of {TAGS}: {bad[:3]}")
    substantive = sorted(s for s in owner if "substantive" in (owner[s], reviewer[s]) and s in usable)
    rng = random.Random(f"{seed}:missed")
    return sorted(rng.sample(substantive, min(limit, len(substantive))))


def shown_passages(answer: Answer, never_again: frozenset[str]) -> list[Passage]:
    """The answer's retrieved passages, less any a trap or decoy showed."""
    return [p for p in passages_of(answer).values() if not p.keys & never_again]


def missed_entry(answer: Answer, sid: str, sentence: str, never_again: frozenset[str]) -> dict[str, Any]:
    """A support item for one missed sentence, shown with the answer's passages (shown_passages)."""
    passages = shown_passages(answer, never_again)
    return {"sid": sid, "role": "missed", "answer_uid": answer.uid, "passage_keys": keys_of(passages),
            "display": {"kind": "support", "claim": sentence, "answer_span": sentence,
                        "passages": [p.text for p in passages], "long": len(passages) > 1}}
