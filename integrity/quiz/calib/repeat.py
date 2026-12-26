"""The one repeat after INCONCLUSIVE (plan section 5): which attempt a new sample is, and what it may never show.

The repeat never shows an item or a passage the owner has already graded, and never makes a trap or decoy from a
card the owner saw as a real item. Everything the first sample showed is read from its revealed stage sheets.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from integrity.common import storage
from integrity.quiz.calib import rules
from integrity.quiz.calib.population import Item, text_key


class RepeatError(ValueError):
    """A new sample is not allowed for this grader."""


@dataclass(frozen=True)
class Seen:
    uids: frozenset[str] = frozenset()
    keys: frozenset[str] = frozenset()        # passage identities (paragraph and normalised text)
    real_cards: frozenset[str] = frozenset()  # cards whose answers were real items

    def hides(self, it: Item) -> bool:
        """True if a test item may not come from ``it``."""
        return it.uid in self.uids or it.answer.card.card_id in self.real_cards or bool(it.passage_keys & self.keys)


def attempt_for(data_dir: Path, sample: str, grader: str) -> tuple[int, str | None]:
    """(1, None) for a first sample, or (2, the first sample) for the one repeat after INCONCLUSIVE."""
    earlier = []
    for path in sorted((data_dir / "calibration").glob("*/prereg.json")):
        pre = storage.read_json(path)
        if pre["sample"] == sample or pre["grader_version"] != grader:
            continue
        if not (path.parent / "result.json").exists():
            raise RepeatError(f"sample {pre['sample']} for grader {grader} has no result yet")
        earlier.append((pre["sample"], storage.read_json(path.parent / "result.json")["outcome"]))
    if not earlier:
        return 1, None
    if len(earlier) > 1 or earlier[0][1] != rules.INCONCLUSIVE:
        raise RepeatError(f"grader {grader} already has {earlier}: the plan allows one repeat, only after INCONCLUSIVE")
    return 2, earlier[0][0]


def seen_in(data_dir: Path, sample: str | None) -> Seen:
    """What the given (revealed) sample showed the owner; nothing for a first attempt."""
    if sample is None:
        return Seen()
    revealed = data_dir / "calibration" / sample / "revealed"
    if not revealed.is_dir():
        raise RepeatError(f"sample {sample} is not revealed")
    uids, keys, cards = set(), set(), set()
    for path in sorted(revealed.glob("stage-*.json")):
        for e in storage.read_json(path):
            uids.add(e["uid"])
            if e.get("role") == "real":
                cards.add(e["uid"].split("/")[1])
            keys |= {*e.get("passage_keys", ()), *(text_key(t) for t in e["display"].get("passages", []))}
    return Seen(frozenset(uids), frozenset(keys), frozenset(cards))
