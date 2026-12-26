"""Step 9 (plan section 5): the validity rulings and the reviewer's blind re-check, made after Stage A is frozen
and frozen themselves before trapcheck runs.

- The owner sees only the traps they did not flag and the decoys they flagged, and may rule a trap invalid or a
  decoy wrong, with a reason. A ruling stands only if the reviewer agrees (``reviewer_agrees``).
- The reviewer re-checks every trap blind (no owner answer is on the sheet): ``valid`` or ``invalid``.
"""

from __future__ import annotations

from typing import Any

from integrity.quiz.calib.verdicts import decoy_flagged, trap_flagged

RULING = {"trap": "invalid", "decoy": "wrong"}
RECHECK = ("valid", "invalid")


def to_rule(rows: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, str]:
    """{test_id: role} for the traps the owner did not flag and the decoys they flagged."""
    out = {}
    for e, a in rows:
        if (e["role"] == "trap" and not trap_flagged(a["answer"])) or (e["role"] == "decoy" and decoy_flagged(a["answer"])):
            out[e["test_id"]] = e["role"]
    return out


def owner_view(rows: list[tuple[dict[str, Any], dict[str, Any]]], tests: dict[str, dict[str, Any]]) -> list[dict]:
    """What the owner sees for the rulings: each such item as shown, with the builder's edit and reason for a trap."""
    allowed, out = to_rule(rows), []
    for e, a in rows:
        role = allowed.get(e.get("test_id", ""))
        if role is None:
            continue
        t = tests[e["test_id"]]
        view = {"test_id": e["test_id"], "role": role, "your_answer": a["answer"], "shown": e["display"]}
        if role == "trap":
            view |= {"original_span": t["original_span"], "changed_words": t["changed_words"], "reason": t["reason"]}
        out.append(view)
    return out


def recheck_sheet(tests: list[dict[str, Any]], shown: dict[str, list[str]]) -> list[dict[str, Any]]:
    """Every trap for the reviewer's blind re-check: the original and the edit, the reason and the passages shown."""
    return [{"test_id": t["test_id"], "kind": t["kind"], "original_span": t["original_span"],
             "trap_span": t["trap_span"], "changed_words": t["changed_words"], "reason": t["reason"],
             "passages": shown[t["test_id"]]} for t in tests if t["role"] == "trap"]


def problems(rows: list[tuple[dict[str, Any], dict[str, Any]]], rulings: dict[str, Any],
             recheck: dict[str, Any]) -> list[str]:
    """Everything wrong with the two files; an empty list means they can be frozen."""
    allowed = to_rule(rows)
    out = []
    for t, r in rulings.items():
        if t not in allowed:
            out.append(f"rulings.json: {t} is not a trap you left unflagged or a decoy you flagged")
        elif (not isinstance(r, dict) or r.get("verdict") != RULING[allowed[t]] or not str(r.get("reason", "")).strip()
              or not isinstance(r.get("reviewer_agrees"), bool)):
            out.append(f"rulings.json: {t} needs verdict {RULING[allowed[t]]!r}, a reason and reviewer_agrees true/false")
    traps = {e["test_id"] for e, _ in rows if e["role"] == "trap"}
    if set(recheck) != traps:
        out.append(f"reviewer-recheck.json must cover exactly the {len(traps)} traps")
    out += [f"reviewer-recheck.json: {t} is {v!r}, not one of {RECHECK}" for t, v in recheck.items() if v not in RECHECK]
    return out


def invalid_traps(rulings: dict[str, Any], recheck: dict[str, str]) -> set[str]:
    """Traps out of the count: the reviewer's re-check said invalid, or an owner ruling the reviewer agreed with."""
    ruled = {t for t, r in rulings.items() if r["verdict"] == RULING["trap"] and r["reviewer_agrees"]}
    return ruled | {t for t, v in recheck.items() if v == "invalid"}


def wrong_decoys(rulings: dict[str, Any]) -> set[str]:
    return {t for t, r in rulings.items() if r["verdict"] == RULING["decoy"] and r["reviewer_agrees"]}
