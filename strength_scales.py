"""The strength ladder: does a sentence say something holds more often, of more, or more surely than its evidence?

A word of the sentence that ranks above every word of the same scale in the evidence ("often" -> "always", "many" ->
"most", "may" -> "must") marks the sentence as high risk (SENTENCE_CHECK_PLAN.md §3.4). It never passes or fails a
sentence by itself. Words the sentence puts in quotation marks are the evidence's own wording and are not counted.

Moved from the judge-fix branch (integrity/quiz/grading/strength.py), where it was tuned offline on 3,702 sound
claims (0 false fires) and caught 42 of 90 overstatement traps; on the 936 practice claims it fires on none. The
word lists and rules are unchanged; only its hash helper is now hashlib, so the main program needs no integrity code.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

# weak -> strong; the words of one rung are of equal strength
SCALES: dict[str, list[list[str]]] = {
    "frequency": [["rarely", "seldom", "hardly ever", "scarcely ever"],
                  ["sometimes", "occasionally", "at times", "now and then"],
                  ["often", "frequently", "not unfrequently", "not infrequently"],
                  ["usually", "generally", "commonly", "mostly", "ordinarily", "as a rule", "for the most part"],
                  ["always", "invariably"]],
    "quantity": [["some", "a few"], ["many", "a great many", "numerous"], ["most", "the greater part", "the majority"],
                 ["all", "every", "each", "everyone", "everybody", "everything"]],
    "certainty": [["may", "might", "possibly", "perhaps"], ["probably", "likely"],
                  ["must", "necessarily", "certainly", "inevitably", "undoubtedly"]],
    "denial": [["rarely", "seldom", "hardly", "scarcely"], ["never", "nothing", "none", "no one", "nobody"]],
}
# passage side only, at the given rung: words that say as much as that rung (they can only stop a firing)
PASSAGE_EQUIVALENTS: dict[str, dict[int, list[str]]] = {
    "frequency": {3: ["common", "commonly", "usual", "ordinary", "general", "in general", "frequent"],
                  4: ["constantly", "continually", "perpetually", "ever", "uniformly", "at all times",
                      "without exception", "in every case", "universally", "whatsoever", "whatever"]},
    "quantity": {3: ["universal", "universally", "entire", "whole", "every one", "without exception"]},
    "certainty": {2: ["ought", "obliged", "obligation", "bound to", "are to", "were to", "has to", "have to", "had to",
                      "necessary", "necessity", "duty", "required", "requires", "behoves", "behooves", "belongeth",
                      "belongs to", "cannot but", "could not but", "can not but", "certain"]},
    "denial": {1: ["no man", "no person", "nobody", "not any", "not one", "impossible"]},
}
# blanked on both sides before matching; "re:" marks a regular expression
EXCLUDE = ["after all", r"re:\bat all\b(?!\s+times)", "first of all", "above all", "all but", "for all that",
           "all the more", "all along", "once and for all", "all in all", "all of a sudden",
           r"re:\b(?:the|a|at|at the)\s+most\b(?!\s+part)", r"re:(?:'s|\b(?:his|her|its|their|our|my|your))\s+most\b",
           r"re:\bmay\s+\d", r"re:\bmost\s+\w+ly\b", "each other", "every now and then", "every so often",
           "might have been", "may well", "never mind", "nothing but", "nothing less than", "nothing more than",
           "little by little", "might is right"]

NEG_NEAR = re.compile(r"\b(?:not|cannot|nor|never)\s+(?:\w+\s+){0,2}$|n't\s+(?:\w+\s+){0,2}$")
NEG_CLAUSE = re.compile(r"\b(?:not|cannot|doubts?|doubted|den(?:y|ies|ied)|rejects?|rejected)\b|n't\b")
NEG_PASSAGE_PRE = re.compile(r"\b(?:not|nor|never)\s+(?:\w+\s+){0,1}$|n't\s+$")
NEG_PASSAGE_POST = re.compile(r"^\s+(?:not|never)\b")

# the whole module (data and logic), recorded with each checked answer
LADDER_SHA = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]


def _entries(side: str) -> list[tuple[str, str, int, re.Pattern]]:
    """(phrase, scale, rung, pattern), longest phrases first, so "for the most part" is matched before "most"."""
    out = [(w, scale, rung) for scale, rungs in SCALES.items() for rung, words in enumerate(rungs) for w in words]
    if side == "passage":
        out += [(w, scale, rung) for scale, by in PASSAGE_EQUIVALENTS.items()
                for rung, words in by.items() for w in words]
    return [(w, scale, rung, re.compile(r"(?<![\w'])" + re.escape(w) + r"(?![\w'])"))
            for w, scale, rung in sorted(out, key=lambda e: -len(e[0]))]


_CLAIM, _PASSAGE = _entries("claim"), _entries("passage")
_EXCLUDE = [re.compile(p[3:] if p.startswith("re:") else r"(?<![\w'])" + re.escape(p) + r"(?![\w'])") for p in EXCLUDE]


def _blank(text: str, m: re.Match) -> str:
    return text[:m.start()] + " " * (m.end() - m.start()) + text[m.end():]


def _prepare(text: str, side: str) -> str:
    low = text.lower()
    if side == "claim":  # words inside quotation marks are the passage's own wording, not the claim's
        low = re.sub(r"\u2018[^\u2019]{1,300}\u2019", lambda m: " " * len(m.group(0)), low)
    low = low.replace("\u2019", "'")
    if side == "claim":
        low = re.sub(r'["\u201c][^"\u201d]{0,300}["\u201d]', lambda m: " " * len(m.group(0)), low)
        low = re.sub(r"(?<![\w])'[^']{1,300}'(?![\w])", lambda m: " " * len(m.group(0)), low)
    for pat in _EXCLUDE:
        for m in list(pat.finditer(low)):
            low = _blank(low, m)
    return low


def words(text: str, side: str) -> list[tuple[str, str, int]]:
    """The ladder words of a sentence ("claim") or its evidence ("passage"): (phrase, scale, rung). Each stretch of
    text belongs to the longest phrase that covers it. A negated use is skipped: its scale can flip."""
    low = _prepare(text, side)
    taken: list[str | None] = [None] * len(low)
    hits = []
    for w, scale, rung, pattern in _CLAIM if side == "claim" else _PASSAGE:
        for m in pattern.finditer(low):
            # held by a longer phrase (a match never half-overlaps an earlier match of itself)
            if set(taken[m.start():m.end()]) - {None, w}:
                continue
            before = low[max(0, m.start() - 40):m.start()]
            if side == "claim":
                if NEG_NEAR.search(before) or NEG_CLAUSE.search(re.split(r"[.;:!?]", low[:m.start()])[-1]):
                    continue
            elif NEG_PASSAGE_PRE.search(before) or NEG_PASSAGE_POST.search(low[m.end():m.end() + 8]):
                continue
            hits.append((w, scale, rung))
            taken[m.start():m.end()] = [w] * (m.end() - m.start())
    return hits


def stronger(claim: str, span: str) -> str | None:
    """Why the sentence (claim) says more than its evidence (span), or None: a word of the sentence ranks above every
    word of its scale in the evidence, and the evidence has at least one."""
    in_span = words(span, "passage")
    for w, scale, rung in words(claim, "claim"):
        same = [(r, x) for x, s, r in in_span if s == scale]
        if same and rung > max(same)[0]:
            return f"{scale}: the claim's {w!r} is stronger than the span's {', '.join(sorted({x for _, x in same}))}"
    return None
