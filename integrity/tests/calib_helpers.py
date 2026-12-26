"""Small stand-ins for judge-calibration tests: items without real cards or runs."""

from __future__ import annotations

from types import SimpleNamespace

from integrity.quiz.calib.population import Answer, Item, Passage


def answer(card: str, author: str = "A", *, run: str = "r1", provisional: bool = False, text: str = "") -> Answer:
    card_ns = SimpleNamespace(card_id=card, anchor=SimpleNamespace(author=author))
    return Answer(run, card_ns, {"answer": text, "retrieved": []}, {}, provisional)  # type: ignore[arg-type]


def item(ans: Answer, key: str, group: str, *, passages: tuple[str, ...] = (), judge: str = "supported",
         long: bool = False, kind: str = "support") -> Item:
    ps = tuple(Passage(p, p, f"text of {p}") for p in passages)
    return Item(ans, kind, key, group, judge, long=long, claim=f"claim {key}", answer_span=f"span {key}", passages=ps)
