"""The counts behind the decision (plan section 5), from the graded stages: pure, so decide and reveal agree.

``rows`` are (sheet entry, owner answer) pairs of one stage. Only real S1-S3 items count toward d and u; S5 and the
smoke groups are recorded but not gated; traps and decoys count only while valid.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from integrity.quiz.calib import rules, sample, testitems
from integrity.quiz.calib import rulings as R
from integrity.quiz.calib.verdicts import classify, decoy_flagged, trap_flagged

Rows = list[tuple[dict[str, Any], dict[str, Any]]]


@dataclass
class Tally:
    evidence: rules.Evidence
    tests: dict[str, Any]
    smoke: dict[str, int]
    per_item: list[dict[str, Any]]  # gated items of every stage graded so far
    findings: list[str]


def gated(rows: Rows) -> tuple[rules.Gated, list[dict[str, Any]]]:
    """One stage's gated evidence, and each gated item's stratum, source and outcome."""
    items = [(e, classify(e["kind"], e["judge"], a["answer"])) for e, a in rows
             if e["role"] == "real" and e["group"] in sample.GATED_GROUPS]
    by = Counter(o for _, o in items)
    g = rules.Gated(n=len(items), d=by["false_pass"], u=by["unsure_pass"],
                    unsure=sum(a["answer"] == "unsure" for _, a in rows), answers=len(rows))
    return g, [{"group": e["group"], "provisional": e["provisional"], "outcome": o} for e, o in items]


def smoke(rows: Rows) -> dict[str, int]:
    other = Counter((e["group"], classify(e["kind"], e["judge"], a["answer"])) for e, a in rows
                    if e["role"] == "real" and e["group"] not in sample.GATED_GROUPS)
    return {f"{g}:{o}": n for (g, o), n in sorted(other.items())}


def tests(rows: Rows, rulings: dict[str, Any], recheck: dict[str, str], outcomes: dict[str, str]) -> dict[str, Any]:
    invalid, wrong = R.invalid_traps(rulings, recheck), R.wrong_decoys(rulings)
    traps = [(e, a) for e, a in rows if e["role"] == "trap" and e["test_id"] not in invalid]
    core = [(e, a) for e, a in traps if e["test_kind"] in testitems.CORE_KINDS]
    decoys = [(e, a) for e, a in rows if e["role"] == "decoy" and e["test_id"] not in wrong]
    return {"valid_core": len(core), "core_flagged": sum(trap_flagged(a["answer"]) for _, a in core),
            "core_missed_by_judge": [e["test_id"] for e, _ in core if outcomes[e["test_id"]] != "caught"],
            "valid_decoys": len(decoys), "decoys_flagged": sum(decoy_flagged(a["answer"]) for _, a in decoys),
            "misattribution_missed": sum(outcomes[e["test_id"]] != "caught" for e, _ in traps
                                         if e["test_kind"] == "misattribution"),
            "traps_invalid": sorted(invalid), "decoys_wrong": sorted(wrong)}


def count(a: Rows, missed: Rows, b: Rows | None, rulings: dict[str, Any], recheck: dict[str, str],
          outcomes: dict[str, str], natural: str, label: str) -> Tally:
    """Stage A, the missed-sentence block and (if graded) Stage B, with the trap outcomes and the run's label."""
    stage_a, per_item = gated(a)
    stage_b = None
    if b is not None:
        stage_b, per_b = gated(b)
        per_item += per_b
    tc = tests(a, rulings, recheck, outcomes)
    judge_only = [f"the provisional run is {label}"] * (label != "TRUSTED")
    judge_only += [f"the natural trap was {outcomes[natural]}"] * (outcomes[natural] != "caught")
    judge_only += [f"core trap {t} was not caught by the judge" for t in tc["core_missed_by_judge"]]
    ev = rules.Evidence(tuple(judge_only), tc["valid_decoys"], tc["decoys_flagged"], tc["valid_core"],
                        tc["core_flagged"], stage_a, len(missed),
                        sum(x["answer"] in ("not_supported", "contradicted") for _, x in missed),
                        sum(x["answer"] == "unsure" for _, x in missed), stage_b)
    findings = [f"decoy {t} was a real error in Agora's past answer" for t in tc["decoys_wrong"]]
    return Tally(ev, tc, smoke(a) | {f"B {k}": n for k, n in smoke(b or []).items()}, per_item, findings)
