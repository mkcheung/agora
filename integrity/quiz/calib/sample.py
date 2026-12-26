"""The pre-registered draw of real items (plan section 4).

The gated groups are filled first, then the smoke groups (ORDER), each scarcest first and in a seeded order. A later
group can only reroute an earlier group's items, never reduce their count, so the smoke checks cannot cost the
gated 40 an item. In the gated groups (S1-S3) provisional items
come first, because the target is at least 60% of them from the 59 cards; in the other groups they come last, so
the smoke checks do not use up the provisional answers (1 item per answer). A max-flow keeps the caps (1 item per answer, at most 6 per
author) without dead-ending. Passages are never shown twice within a stage: on a clash the later item in
priority order is dropped and the draw is repeated, so the result stays deterministic.
"""

from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass, field

from integrity.quiz.calib.flow import SINK, SOURCE, Flow
from integrity.quiz.calib.population import Item

ORDER = ("S3", "S2", "S1", "PREM", "S5", "COV", "REF")
QUOTAS_A = {"PREM": 3, "S5": 6, "S3": 12, "S2": 10, "COV": 5, "REF": 3, "S1": 18}
QUOTAS_B = {"S5": 6, "S3": 12, "S2": 10, "S1": 18}
GATED_GROUPS = ("S1", "S2", "S3")
SPILL_TO_S1 = ("S3", "S2")  # an S3 or S2 shortfall goes to S1
AUTHOR_CAP = 6
PROVISIONAL_TARGET = 0.6


@dataclass
class Draw:
    items: list[Item]
    shortfall: dict[str, int]
    dropped_for_clash: list[str] = field(default_factory=list)

    @property
    def gated(self) -> list[Item]:
        return [i for i in self.items if i.group in GATED_GROUPS]

    @property
    def provisional_share(self) -> float | None:
        g = self.gated
        return sum(i.answer.provisional for i in g) / len(g) if g else None


def priority(items: Iterable[Item], seed: str) -> dict[str, list[Item]]:
    """Per group: provisional items first in the gated groups and last in the others; each part shuffled by its own
    seeded generator."""
    out: dict[str, list[Item]] = {}
    for g in ORDER:
        ranked: list[Item] = []
        for prov in ((True, False) if g in GATED_GROUPS else (False, True)):
            part = sorted((i for i in items if i.group == g and i.answer.provisional == prov), key=lambda i: i.uid)
            random.Random(f"{seed}:{g}:{'p' if prov else 'o'}").shuffle(part)
            ranked += part
        out[g] = ranked
    return out


def draw(items: list[Item], quotas: dict[str, int], seed: str, *, exclude_uids: Iterable[str] = (),
         exclude_keys: frozenset[str] = frozenset(), author_cap: int = AUTHOR_CAP) -> Draw:
    """Draw one stage. ``exclude_keys`` holds passages that may never be shown again (test items' passages)."""
    skip = set(exclude_uids)
    pool = [i for i in items if i.uid not in skip and not (i.passage_keys & exclude_keys)]
    dropped: list[str] = []
    while True:
        chosen, short = _pick(priority(pool, seed), quotas, author_cap)
        clash = _first_clash(chosen)
        if clash is None:
            return Draw(chosen, short, dropped)
        dropped.append(clash.uid)
        pool = [i for i in pool if i.uid != clash.uid]


def _pick(ranked: dict[str, list[Item]], quotas: dict[str, int], author_cap: int) -> tuple[list[Item], dict[str, int]]:
    """Fill the groups in ORDER; S1 also takes what S3 and S2 (filled before it) could not fill. Returns (chosen, shortfall),
    where the shortfall lists every group that got less than it wanted, spilled groups included."""
    f = _network(ranked, quotas, author_cap)
    groups = [g for g in ORDER if g in quotas]
    want, filled = dict(quotas), {}
    for g in groups:
        if g == "S1":
            spill = sum(want[s] - filled[s] for s in SPILL_TO_S1 if s in want)
            f.raise_cap(SOURCE, "S1", spill)
            want["S1"] += spill
        filled[g] = _fill(f, g, ranked[g])
    chosen = [i for g in groups for i in ranked[g] if f.used(g, i.uid)]
    return chosen, {g: want[g] - filled[g] for g in groups if filled[g] < want[g]}


def _network(ranked: dict[str, list[Item]], quotas: dict[str, int], author_cap: int) -> Flow:
    """SOURCE -> group (its quota) -> item -> answer (1 per answer) -> author (at most author_cap) -> SINK."""
    f = Flow()
    groups = [g for g in ORDER if g in quotas]
    answers = {i.answer.uid: i.answer.author for g in groups for i in ranked[g]}
    for g in groups:
        f.add(SOURCE, g, quotas[g])
        for i in ranked[g]:
            f.add(g, i.uid, 1)
            f.add(i.uid, ("answer", i.answer.uid), 1)
    for uid, author in answers.items():
        f.add(("answer", uid), ("author", author), 1)
    for author in sorted(set(answers.values())):
        f.add(("author", author), SINK, author_cap)
    return f


def _fill(f: Flow, group: str, ranked: list[Item]) -> int:
    """Augment through the group's items in priority order until the quota is met or nothing more fits."""
    filled, progress = 0, True
    while progress:
        progress = False
        for i in ranked:
            if not f.used(group, i.uid) and f.augment_via(group, i.uid):
                filled, progress = filled + 1, True
    return filled


def _first_clash(chosen: list[Item]) -> Item | None:
    """The first item, in priority order, that shows a passage an earlier item already shows."""
    seen: set[str] = set()
    for i in chosen:
        if i.passage_keys & seen:
            return i
        seen |= i.passage_keys
    return None
