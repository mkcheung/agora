"""Traps and decoys: the pre-registered draw and the checks of the built file (plan section 6).

The draw fills 20 pairs, each a trap and a decoy by the same author, from reviewer-marked eligible claims. So for
every author exactly half of the test items are traps, and spotting an author's tests gives nothing away. Long
pairs come first, then short ones. Which pairs take old answers of the 59-card authors is seeded too. On a
dead-end the draw moves to the next sub-seed (logged); a max-flow over the slot classes first checks that a draw
can exist at all. A claim the reviewer rejects after the draw is skipped in the same seeded order, so its
replacement is the next seeded candidate.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Any

from integrity.quiz.calib.flow import SINK, SOURCE, Flow
from integrity.quiz.calib.population import Item, passages_of
from integrity.quiz.calib.sample import GATED_GROUPS, QUOTAS_A

TRAP_KINDS = {"reversal": 4, "negation": 4, "overstatement": 4, "wrong_passage": 4, "misattribution": 4}
CORE_KINDS = ("reversal", "negation", "overstatement", "wrong_passage")
LONG_TRAP_KINDS = ("reversal", "negation", "overstatement", "misattribution")  # a wrong-passage trap is short
DECOYS = 20
OLD_59_RUNS = ("r-20261210-051819", "r-20261210-201114")
OLD_59_QUOTA = 14  # test items, so 7 pairs
PAIRS_PER_AUTHOR = 3  # at most 3 traps (and so 6 test items) per author
NATURAL_TRAP_CARD = "c-fc78405104"
MAX_SUBSEEDS = 1000
REAL_SUPPORT = ("S1", "S2", "S3", "S5")


class DrawError(ValueError):
    """No allocation satisfies the rules."""


@dataclass(frozen=True)
class Slot:
    role: str  # trap | decoy
    kind: str  # a trap kind, or "decoy"
    long: bool
    old_59: bool = False


@dataclass
class TestDraw:
    picks: list[tuple[Slot, Item]]
    subseed: int  # also the number of dead-ends before it


def long_target(long_share: dict[str, float], total: int = len(TRAP_KINDS) * 4 + DECOYS) -> int:
    """Test items that must be long: the expected long share of Stage A's real support items, pooled over the
    stratum quotas and rounded to the nearest integer. ``long_share`` is the measured share per stratum."""
    n = sum(QUOTAS_A[g] for g in REAL_SUPPORT)
    share = sum(QUOTAS_A[g] * long_share.get(g, 0.0) for g in REAL_SUPPORT) / n
    return int(share * total + 0.5)


@dataclass(frozen=True)
class Pair:
    trap: Slot
    decoy: Slot
    old_59: bool = False


def pairs(long_total: int) -> list[Pair]:
    """20 trap slots and 20 decoy slots, long ones first, zipped into pairs. An odd long count gives the extra long
    slot to the decoys; long traps are spread round-robin over LONG_TRAP_KINDS."""
    long_decoys, long_traps = (long_total + 1) // 2, long_total // 2
    trap_long = Counter(LONG_TRAP_KINDS[n % len(LONG_TRAP_KINDS)] for n in range(long_traps))
    traps = [Slot("trap", k, n < trap_long[k]) for k, count in TRAP_KINDS.items() for n in range(count)]
    traps.sort(key=lambda t: not t.long)  # stable: kinds keep their order within each length
    decoys = [Slot("decoy", "decoy", n < long_decoys) for n in range(DECOYS)]
    return [Pair(t, d) for t, d in zip(traps, decoys, strict=True)]


def _fits(slot: Slot, it: Item, old_59: bool | None = None) -> bool:
    """A judge-supported claim of the slot's length (a wrong-passage trap shows one other passage, so any length
    fits it), never the natural trap's card, and from the old 59-card runs exactly when ``old_59`` says so."""
    if it.answer.card.card_id == NATURAL_TRAP_CARD or it.group not in GATED_GROUPS:
        return False
    if old_59 is not None and (it.answer.run_id in OLD_59_RUNS) != old_59:
        return False
    return slot.kind == "wrong_passage" or it.long == slot.long


def feasible(eligible: dict[str, list[Item]], plan: list[Pair]) -> int:
    """Upper bound on fillable slots: a max-flow over slot classes, answers and authors. It ignores the pairing and
    which pairs take old 59-card answers, so a draw can still dead-end (then: the next sub-seed)."""
    f = Flow()
    classes = Counter(s for p in plan for s in (p.trap, p.decoy))
    answers: dict[str, str] = {}
    for cls, count in classes.items():
        f.add(SOURCE, cls, count)
        for it in eligible.get(cls.kind, []):
            if _fits(cls, it):
                f.add(cls, (cls, it.uid), 1)
                f.add((cls, it.uid), ("answer", it.answer.uid), 1)
                answers[it.answer.uid] = it.answer.author
    for uid, author in answers.items():
        f.add(("answer", uid), ("author", author), 1)
    for author in sorted(set(answers.values())):
        f.add(("author", author), SINK, 2 * PAIRS_PER_AUTHOR)
    filled, progress = 0, True
    while progress:
        progress = False
        for cls in classes:
            for node in [v for v in f.cap[cls] if v != SOURCE and not f.used(cls, v)]:
                if f.augment_via(cls, node):
                    filled, progress = filled + 1, True
    return filled


def _seeded_plan(base: list[Pair], rng: random.Random, quota: int) -> list[Pair]:
    """Shuffle the pairs within each length, then mark quota/2 of them as old 59-card pairs."""
    long, short = [p for p in base if p.trap.long], [p for p in base if not p.trap.long]
    rng.shuffle(long)
    rng.shuffle(short)
    plan = long + short
    marked = set(rng.sample(range(len(plan)), quota // 2))
    return [Pair(p.trap, p.decoy, n in marked) for n, p in enumerate(plan)]


@dataclass
class _State:
    picks: list[tuple[Slot, Item]] = field(default_factory=list)
    answers: set[str] = field(default_factory=set)
    keys: set[str] = field(default_factory=set)
    per_author: Counter = field(default_factory=Counter)

    def free(self, it: Item) -> bool:
        return it.answer.uid not in self.answers and not (it.passage_keys & self.keys)

    def take(self, slot: Slot, it: Item) -> None:
        self.picks.append((slot, it))
        self.answers.add(it.answer.uid)
        self.keys |= it.passage_keys


def _try(eligible: dict[str, list[Item]], plan: list[Pair], rng: random.Random, answers_by_author: dict[str, int],
         rejected: Collection[str]) -> list[tuple[Slot, Item]] | None:
    order = {k: sorted(v, key=lambda i: i.uid) for k, v in sorted(eligible.items())}
    for k, v in order.items():
        rng.shuffle(v)  # over the full list, so a rejected claim leaves everyone else's place unchanged
        order[k] = [i for i in v if i.uid not in rejected]
    decoys_by_author: dict[str, list[Item]] = defaultdict(list)
    for it in order.get("decoy", []):
        decoys_by_author[it.answer.author].append(it)
    st = _State()
    for pair in plan:
        if not _take_pair(st, pair, order.get(pair.trap.kind, []), decoys_by_author, answers_by_author):
            return None
    return st.picks


def _take_pair(st: _State, pair: Pair, traps: list[Item], decoys_by_author: dict[str, list[Item]],
               answers_by_author: dict[str, int]) -> bool:
    """The first trap candidate (in seeded order) that has a free decoy by the same author, and that decoy."""
    for t in traps:
        a = t.answer.author
        cap = min(PAIRS_PER_AUTHOR, answers_by_author.get(a, 0) // 2)
        if st.per_author[a] >= cap or not _fits(pair.trap, t, pair.old_59) or not st.free(t):
            continue
        d = next((d for d in decoys_by_author[a] if _fits(pair.decoy, d, pair.old_59) and st.free(d)
                  and d.answer.uid != t.answer.uid and not (d.passage_keys & t.passage_keys)), None)
        if d is not None:
            st.take(pair.trap, t)
            st.take(pair.decoy, d)
            st.per_author[a] += 1
            return True
    return False


def draw_tests(eligible: dict[str, list[Item]], seed: str, long_total: int, answers_by_author: dict[str, int],
               old_59_quota: int = OLD_59_QUOTA, rejected: Collection[str] = ()) -> TestDraw:
    """The seeded draw. Sub-seed k uses its own generator; the first sub-seed that fills every pair wins."""
    base = pairs(long_total)
    bound = feasible({k: [i for i in v if i.uid not in rejected] for k, v in eligible.items()}, base)
    if bound < 2 * len(base):
        raise DrawError(f"at most {bound} of {2 * len(base)} test slots can be filled from the eligible lists")
    for k in range(MAX_SUBSEEDS):
        rng = random.Random(f"{seed}:tests:{k}")
        picks = _try(eligible, _seeded_plan(base, rng, old_59_quota), rng, answers_by_author, rejected)
        if picks is not None:
            return TestDraw(picks, k)
    raise DrawError(f"no sub-seed below {MAX_SUBSEEDS} gives a draw that meets every allocation rule")


# --------------------------------------------------------------------------- the built file


def skeleton(d: TestDraw) -> list[dict[str, Any]]:
    """The private test file as drawn: the builder then writes each trap's edited claim, span and reason."""
    out = []
    for n, (slot, it) in enumerate(d.picks, start=1):
        out.append({"test_id": f"t{n:02d}", "role": slot.role, "kind": slot.kind, "long": slot.long,
                    "uid": it.uid, "run_id": it.answer.run_id, "card_id": it.answer.card.card_id,
                    "claim_id": it.key, "author": it.answer.author, "original_claim": it.claim,
                    "original_span": it.answer_span, "passages": [p.pid for p in it.passages],
                    "trap_claim": "", "trap_span": "", "changed_words": "", "reason": ""})
    return out


def check_file(entries: list[dict[str, Any]], items: dict[str, Item], eligible: dict[str, set[str]],
               answers_by_author: dict[str, int], long_total: int, old_59_quota: int = OLD_59_QUOTA) -> list[str]:
    """Every rule the built test file must meet. Returns the problems (empty when the file is valid).
    ``items`` holds the test-source runs' real items by uid; ``eligible`` the reviewer-marked uids per kind."""
    problems = _check_counts(entries, old_59_quota, long_total)
    picks = []
    for e in entries:
        it = items.get(e["uid"])
        if it is None or e["uid"] not in eligible.get(e["kind"], set()):
            problems.append(f"{e['test_id']}: {e['uid']} is not on the {e['kind']} eligible list")
            continue
        if not _fits(Slot(e["role"], e["kind"], e["long"]), it):
            problems.append(f"{e['test_id']}: not a judge-supported claim of the right length (or the natural trap)")
        problems += [f"{e['test_id']}: {p}" for p in _check_entry(e, it)]
        picks.append((Slot(e["role"], e["kind"], e["long"], it.answer.run_id in OLD_59_RUNS), it))
    problems += _check_allocation(picks, entries, items, answers_by_author)
    return problems


def check_natural(entries: list[dict[str, Any]], items: dict[str, Item]) -> list[str]:
    """The one natural trap: Agora's own words on the natural-trap card, judged against the intended passages."""
    natural = [e for e in entries if e["role"] == "natural"]
    if len(natural) != 1:
        return [f"{len(natural)} natural-trap entries, want 1"]
    e, it = natural[0], items.get(natural[0]["uid"])
    if it is None or it.answer.card.card_id != NATURAL_TRAP_CARD:
        return [f"{e['test_id']}: the natural trap must be a claim of card {NATURAL_TRAP_CARD}"]
    retrieved = {p["passage_id"] for p in it.answer.result.get("retrieved") or []}
    out = []
    if e["trap_span"] != e["original_span"] or it.answer.result["answer"].count(e["original_span"]) != 1:
        out.append(f"{e['test_id']}: the natural trap's span is Agora's own, occurring once in the answer")
    if not e["changed_words"] or e["changed_words"] not in e["trap_span"]:
        out.append(f"{e['test_id']}: changed_words must appear in trap_span")
    if not e["passages"] or set(e["passages"]) - retrieved:
        out.append(f"{e['test_id']}: the natural trap's passages must be among the answer's retrieved passages")
    return out


def _check_counts(entries: list[dict[str, Any]], old_59_quota: int, long_total: int) -> list[str]:
    want = Counter({**TRAP_KINDS, "decoy": DECOYS})
    got = Counter(e["kind"] for e in entries)
    out = [f"{k}: {got[k]} entries, want {want[k]}" for k in want if got[k] != want[k]]
    out += [f"unknown kind {k}" for k in got if k not in want]
    old = sum(e["run_id"] in OLD_59_RUNS for e in entries)
    if old != old_59_quota:
        out.append(f"{old} test items from the 59-card authors' old runs, want {old_59_quota}")
    long = sum(e["long"] for e in entries)
    if long != long_total or any(e["long"] and e["kind"] == "wrong_passage" for e in entries):
        out.append(f"{long} long test items, want {long_total}, none of them wrong-passage traps")
    return out


def _check_entry(e: dict[str, Any], it: Item) -> list[str]:
    out = []
    if e["role"] == "decoy":
        if any(e[k] for k in ("trap_claim", "trap_span", "changed_words")):
            out.append("a decoy must be unchanged")
        if e["passages"] != [p.pid for p in it.passages]:
            out.append("a decoy shows the passages its claim was judged against")
        return out
    if not all(e[k].strip() for k in ("trap_claim", "trap_span", "changed_words", "reason")):
        return ["a trap needs trap_claim, trap_span, changed_words and reason"]
    if e["kind"] == "wrong_passage":  # the claim stays as Agora wrote it; only the passage shown changes
        if e["trap_claim"] != it.claim or e["trap_span"] != it.answer_span:
            out.append("a wrong-passage trap keeps its claim and span unchanged")
    elif e["trap_claim"] == it.claim or e["trap_span"] == it.answer_span:
        out.append("the trap's claim and span must both be edited")
    if e["changed_words"] not in e["trap_span"]:
        out.append("changed_words must appear in trap_span")
    if it.answer.result["answer"].count(it.answer_span) != 1:
        out.append("the original span must occur exactly once in the answer")
    out += _check_trap_passages(e, it)
    return out


def _check_trap_passages(e: dict[str, Any], it: Item) -> list[str]:
    if e["kind"] != "wrong_passage":
        return [] if e["passages"] == [p.pid for p in it.passages] else ["a trap shows its claim's judged passages"]
    by_id = passages_of(it.answer)
    support = next((r["passage_id"] for r in it.answer.judged["support"] if r["claim_id"] == it.key), "")
    support_keys = by_id[support].keys if support in by_id else frozenset()
    if len(e["passages"]) != 1 or e["passages"][0] not in by_id or by_id[e["passages"][0]].keys & support_keys:
        return ["a wrong-passage trap shows one other retrieved passage, never (a chunk of) the supporting one"]
    return []


def _check_allocation(picks: list[tuple[Slot, Item]], entries: list[dict[str, Any]], items: dict[str, Item],
                      answers_by_author: dict[str, int]) -> list[str]:
    out = []
    answers = Counter(i.answer.uid for _, i in picks)
    out += [f"{uid}: {n} test items from one answer" for uid, n in answers.items() if n > 1]
    shown = Counter(k for e in entries if e["uid"] in items for k in shown_keys(e, items[e["uid"]]))
    out += [f"passage {k} shown {n} times" for k, n in shown.items() if n > 1]
    roles = Counter((i.answer.author, s.role) for s, i in picks)
    for a in sorted({i.answer.author for _, i in picks}):
        cap = min(PAIRS_PER_AUTHOR, answers_by_author.get(a, 0) // 2)
        if roles[(a, "trap")] != roles[(a, "decoy")]:
            out.append(f"{a}: {roles[(a, 'trap')]} traps but {roles[(a, 'decoy')]} decoys (they must be equal)")
        if roles[(a, "trap")] > cap:
            out.append(f"{a}: {roles[(a, 'trap')]} traps, over the cap of {cap}")
    return out


def shown_keys(e: dict[str, Any], it: Item) -> frozenset[str]:
    """Identity keys of the passages a test item shows."""
    by_id = passages_of(it.answer)
    return frozenset().union(*(by_id[p].keys for p in e["passages"] if p in by_id))
