"""Stage sheets: each entry's hidden half (ids, role, stratum, judge verdict, the identity keys of the passages it
shows) and its ``display`` (session.BlindItem).

Real items and test items produce displays of the same shape, so the display alone cannot tell them apart.
"""

from __future__ import annotations

import random
from typing import Any

from integrity.quiz.calib.population import Item, keys_of, passages_of


def real_entry(it: Item) -> dict[str, Any]:
    hidden = {"uid": it.uid, "role": "real", "kind": it.kind, "group": it.group, "judge": it.judge,
              "provisional": it.answer.provisional, "author": it.answer.author, "passage_keys": keys_of(it.passages)}
    return {**hidden, "display": _display(it)}


def _display(it: Item) -> dict[str, Any]:
    answer, card = it.answer.result["answer"], it.answer.card
    if it.kind == "support":
        return {"kind": "support", "claim": it.claim, "answer_span": it.answer_span,
                "passages": [p.text for p in it.passages], "long": it.long}
    if it.kind == "coverage":
        kp = next(k for k in card.key_points if k.id == it.key)
        return {"kind": "coverage", "key_point": kp.statement, "quote": kp.quote, "answer": answer}
    if it.kind == "premise":
        return {"kind": "premise", "premise": card.premise or "", "answer": answer}
    return {"kind": "refusal", "answer": answer}


def test_entry(e: dict[str, Any], it: Item) -> dict[str, Any]:
    """A trap or decoy, shown exactly like a real support item: its claim, its sentence and its passages."""
    by_id = passages_of(it.answer)
    shown = [by_id[p] for p in e["passages"]]
    hidden = {"uid": it.uid, "role": e["role"], "test_id": e["test_id"], "kind": "support", "test_kind": e["kind"],
              "author": it.answer.author, "passage_keys": keys_of(shown)}
    display = {"kind": "support", "claim": e["trap_claim"] or e["original_claim"],
               "answer_span": e["trap_span"] or e["original_span"], "passages": [p.text for p in shown],
               "long": e["long"]}
    return {**hidden, "display": display}


def stage_sheet(entries: list[dict[str, Any]], seed: str, stage: str) -> list[dict[str, Any]]:
    """All entries of a stage in one seeded order (sorted first, so the order depends on the seed alone)."""
    ordered = sorted(entries, key=lambda e: (e.get("test_id", ""), e["uid"]))
    random.Random(f"{seed}:order:{stage}").shuffle(ordered)
    return ordered
