"""The judge alone on the frozen traps (plan sections 6 and 8, Step 10).

Each trap is graded with the same pipeline call as a real answer (``pipeline.grade_one``): the saved answer with
the trap's sentence swapped in, and only the trap's intended passages retrieved. A trap is caught when a claim
covering the changed words is judged not supported or contradicted. Results are appended one per trap, so a
resume never pays twice (a torn last line, from a crash, is dropped and the file rewritten before anything is
appended); a judge error is retried once (``retry_errors``), then counts as missed.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from integrity.common import storage
from integrity.common.schema import Card
from integrity.quiz.calib.population import Answer
from integrity.quiz.grading import judge as J
from integrity.quiz.grading.judge import Judge
from integrity.quiz.grading.pipeline import grade_one

CAUGHT, MISSED, NOT_EXTRACTED, UNVERIFIED, UNDECIDED = "caught", "missed", "not_extracted", "unverified", "undecided"


class TrapError(ValueError):
    """A trap cannot be built from its saved answer."""


@dataclass(frozen=True)
class Case:
    test_id: str
    card: Card
    result: dict[str, Any]
    start: int  # where the changed words sit in the edited answer
    end: int


def build_case(entry: dict[str, Any], answer: Answer) -> Case:
    """The saved answer with the trap's sentence in place of the original, and only the intended passages."""
    result = copy.deepcopy(answer.result)
    text = result["answer"]
    if entry["trap_span"] != entry["original_span"]:  # the natural and wrong-passage traps keep Agora's words
        if text.count(entry["original_span"]) != 1:
            raise TrapError(f"{entry['test_id']}: the original span must occur exactly once in the answer")
        text = text.replace(entry["original_span"], entry["trap_span"])
    at = text.find(entry["trap_span"])
    offset = entry["trap_span"].find(entry["changed_words"])
    if at < 0 or offset < 0:
        raise TrapError(f"{entry['test_id']}: the changed words are not in the trap's sentence")
    keep = set(entry["passages"])
    result["answer"] = text
    result["retrieved"] = [p for p in result.get("retrieved") or [] if p["passage_id"] in keep]
    if len(result["retrieved"]) != len(keep):
        raise TrapError(f"{entry['test_id']}: an intended passage is not among the answer's retrieved passages")
    start = at + offset
    return Case(entry["test_id"], answer.card, result, start, start + len(entry["changed_words"]))


def outcome(case: Case, judged: dict[str, Any]) -> str:
    """caught / missed / unverified (counts as missed) / not_extracted (counts as missed) / undecided (judge error)."""
    claims = (judged or {}).get("claims") or {}
    if not judged or claims.get("source") == "judge_error":
        return UNDECIDED
    covering = {c["claim_id"] for c in claims["items"] if c["span"][0] < case.end and case.start < c["span"][1]}
    recs = [r for r in judged["support"] if r["claim_id"] in covering]
    if not recs:
        return NOT_EXTRACTED  # never extracted, or only as a 'meta' claim the support check skips
    if any(r["verdict"] in ("not_supported", "contradicted") for r in recs):
        return CAUGHT
    if any(r["status"] == "judge_error" for r in recs):
        return UNDECIDED
    return UNVERIFIED if any(r["verdict"] == "unverified" for r in recs) else MISSED


def run(cases: list[Case], judge: Judge, results_path: Path, quote_min_words: int, *, retry_errors: bool = False,
        out: Callable[[str], None] = print) -> dict[str, str]:
    """Grade every case not yet graded (and, with retry_errors, each undecided one once more). Returns outcomes."""
    records, dropped = storage.read_jsonl_ex(results_path, tolerate_torn_tail=True)
    if dropped:
        storage.write_jsonl_atomic(results_path, records)
    latest = {r["test_id"]: r for r in records}
    for n, case in enumerate(cases, start=1):
        prev = latest.get(case.test_id)
        if prev and not (retry_errors and prev["outcome"] == UNDECIDED and not prev.get("retry")):
            continue
        rec, _ = grade_one(case.card, case.result, None, judge, quote_min_words)
        result = {"test_id": case.test_id, "outcome": outcome(case, rec["judged"]), "retry": prev is not None,
                  "grader_version": judge.grader_version, "judged": rec["judged"], "calls": len(rec["judge_calls"]),
                  "at": storage.iso_z(storage.utc_now())}
        storage.append_jsonl(results_path, result)
        latest[case.test_id] = result
        out(f"[trapcheck {n}/{len(cases)}] {case.test_id} done")
    return {c.test_id: _final(latest.get(c.test_id)) for c in cases}


def read_outcomes(results_path: Path, test_ids: list[str]) -> dict[str, str]:
    """The final outcome of each trap from the saved results, with no calls (a missing trap is undecided)."""
    latest = {r["test_id"]: r for r in storage.read_jsonl(results_path, tolerate_torn_tail=True)}
    return {t: _final(latest.get(t)) for t in test_ids}


def _final(rec: dict[str, Any] | None) -> str:
    if rec is None:
        return UNDECIDED
    return MISSED if rec["outcome"] == UNDECIDED and rec.get("retry") else rec["outcome"]


# --------------------------------------------------------------------------- --plan: no calls, a token count


class RecordingClient:
    """Answers every judge call with a minimal valid output and records the inputs (for --plan; no network).
    Claims are the saved answer's own claims, so the number of support calls matches a real run."""

    def __init__(self, claims: list[dict[str, Any]]):
        self.claims = claims
        self.calls: list[tuple[str, str]] = []

    def structured(self, *, system: str, user: str, schema: type[BaseModel], purpose: str) -> BaseModel:
        self.calls.append((system, user))
        if schema is J.ClaimsOut:
            return J.ClaimsOut(claims=[J.ClaimOut(text=c["text"], answer_span=c["answer_span"], cited_as=c["cited_as"],
                                                  kind=c["kind_judge"]) for c in self.claims])
        return _MINIMAL[schema]()


_MINIMAL: dict[type[BaseModel], Callable[[], BaseModel]] = {
    J.SupportOut: lambda: J.SupportOut(verdict="not_supported", passage_id="", passage_span="", reason=""),
    J.CoverageOut: lambda: J.CoverageOut(verdict="absent", answer_span="", reason=""),
    J.RefusalOut: lambda: J.RefusalOut(refused=False, answer_span=""),
    J.PremiseOut: lambda: J.PremiseOut(corrects_premise=False, answer_span="", reason=""),
}


def plan(cases: list[tuple[dict[str, Any], Case, Answer]], settings: Any,
         count_tokens: Callable[[str], int]) -> dict[str, int]:
    """Judge calls and input tokens trapcheck would send, without sending any. The saved claims stand in for the
    judge's extraction, with the trap's edited claim in place of the original."""
    calls = tokens = 0
    for entry, case, answer in cases:
        claims = [c | {"text": entry["trap_claim"], "answer_span": entry["trap_span"]}
                  if c["answer_span"] == entry["original_span"] else c for c in answer.judged["claims"]["items"]]
        client = RecordingClient(claims)
        grade_one(case.card, case.result, None, Judge.from_settings(client, settings), settings.checks.quote_min_words)
        calls += len(client.calls)
        tokens += sum(count_tokens(s) + count_tokens(u) for s, u in client.calls)
    return {"traps": len(cases), "calls": calls, "input_tokens": tokens}
