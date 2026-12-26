"""Real items from saved runs (plan section 4): answers, strata, passages and exclusions.

A source run must have the expected grader, be complete and match its sheet's hash. Never items: holdouts,
controls, judge errors, judge-free verdicts (Agora's own ``declined``), claims with no retrieved passages.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

from integrity.common import sheets, storage, textnorm
from integrity.common.schema import Card, sha256_hex

S3_SHARE = 0.5  # an evidence quote over half its passage puts a supported claim in S3


def text_key(text: str) -> str:
    """A passage's identity by its normalised text (test items come from older namespaces)."""
    return f"t:{sha256_hex(textnorm.skeleton(text))}"


def _nonws(text: str) -> int:
    return sum(not ch.isspace() for ch in text)


class SourceError(ValueError):
    """A source run cannot be used as given."""


@dataclass(frozen=True)
class Source:
    run_id: str
    data_dir: Path
    provisional: bool = False


@dataclass(frozen=True)
class Passage:
    pid: str
    block: str
    text: str

    @cached_property
    def keys(self) -> frozenset[str]:
        """Identity for "never shown twice": the source paragraph, or the same normalised text (older namespaces)."""
        return frozenset({f"b:{self.block}", text_key(self.text)})


def keys_of(passages: tuple[Passage, ...] | list[Passage]) -> list[str]:
    """Every identity key (paragraph and text) of the passages a stage entry shows: never shown again in a repeat."""
    return sorted(set().union(*(p.keys for p in passages)))


@dataclass(frozen=True, eq=False)
class Answer:
    """One graded, non-holdout answer of a source run."""
    run_id: str
    card: Card
    result: dict[str, Any]
    judged: dict[str, Any]
    provisional: bool

    @property
    def uid(self) -> str:
        return f"{self.run_id}/{self.card.card_id}"

    @property
    def author(self) -> str:
        return self.card.anchor.author


@dataclass(frozen=True, eq=False)
class Item:
    """One gradable real item. Hidden fields (judge, group, ids) never reach the blind display."""
    answer: Answer
    kind: str   # support | coverage | premise | refusal
    key: str    # claim id, key point id, "premise" or "refusal"
    group: str  # S1 | S2 | S3 | S5 | COV | PREM | REF
    judge: str  # the judge's verdict, as verdicts.JUDGE_YES / JUDGE_NO spell it
    long: bool = False
    claim: str = ""
    answer_span: str = ""
    passages: tuple[Passage, ...] = ()

    @property
    def uid(self) -> str:
        return f"{self.answer.uid}/{self.kind}/{self.key}"

    @property
    def passage_keys(self) -> frozenset[str]:
        return frozenset().union(*(p.keys for p in self.passages))


def load_answers(src: Source, grader: str | None) -> list[Answer]:
    """Graded non-holdout answers of one run, after the run checks. ``grader=None`` accepts any grader."""
    rdir = storage.run_dir(src.data_dir, src.run_id)
    run = storage.read_json(rdir / "run.json")
    check_run(src, run, grader)
    sheet = sheets.load_sheet(src.data_dir, run["sheet_version"])
    if sheet.content_sha256 != run.get("sheet_content_sha256"):
        raise SourceError(f"{src.run_id}: its sheet {run['sheet_version']} no longer matches the run's hash")
    cards = {c.card_id: c for c in sheet.cards if not c.holdout}
    raw = {r["card_id"]: r.get("result") for r in storage.read_jsonl(rdir / "raw.jsonl")}
    out = []
    for g in storage.read_jsonl(rdir / "grades.jsonl"):
        card, result = cards.get(g["card_id"]), raw.get(g["card_id"])
        if g.get("is_control") or card is None or not g.get("judged") or not result:
            continue
        out.append(Answer(src.run_id, card, result, g["judged"], src.provisional))
    return out


def check_run(src: Source, run: dict[str, Any], grader: str | None) -> None:
    """The run was graded by ``grader`` (any grader if None) and finished."""
    if grader is not None and run.get("grader_version") != grader:
        raise SourceError(f"{src.run_id}: graded by {run.get('grader_version') or 'no judge'}, not {grader}")
    if run.get("status") != "complete":
        raise SourceError(f"{src.run_id}: status {run.get('status')!r}, not complete")


def lineage_root(data_dir: Path, run_id: str) -> str:
    """Follow ``source_run`` (regrades) back to the run whose answers were first saved."""
    seen = {run_id}
    while True:
        src = storage.read_json(storage.run_dir(data_dir, run_id) / "run.json").get("source_run")
        if not src:
            return run_id
        if src in seen:
            raise SourceError(f"{run_id}: source_run loop")
        seen.add(src)
        run_id = src


def check_lineage(sources: list[Source]) -> None:
    """Two sources may not share saved answers (a run and its regrade)."""
    roots: dict[tuple[Path, str], str] = {}
    for s in sources:
        root = (s.data_dir.resolve(), lineage_root(s.data_dir, s.run_id))
        if root in roots:
            raise SourceError(f"{s.run_id} and {roots[root]} share saved answers ({root[1]})")
        roots[root] = s.run_id


def items_of(answer: Answer) -> list[Item]:
    jd = answer.judged
    return [*_support_items(answer), *_coverage_items(answer, jd["coverage"]), *_premise_items(answer, jd.get("premise")),
            *_refusal_items(answer, jd["refusal"])]


def passages_of(answer: Answer) -> dict[str, Passage]:
    """Every passage retrieved for the answer, by passage id."""
    return {it["passage_id"]: Passage(it["passage_id"], it.get("block_id") or it["passage_id"].rpartition(":c")[0],
                                      it["text"]) for it in answer.result.get("retrieved") or []}


def support_group(rec: dict[str, Any], claim: dict[str, Any], passages: dict[str, Passage]) -> str:
    """S3: supported with evidence over half its passage; S2: supported and uncited; S1: other supported; S5: no."""
    if rec["verdict"] != "supported":
        return "S5"
    quoted = passages.get(rec["passage_id"])
    if quoted and _nonws(rec["passage_span"]) > S3_SHARE * _nonws(quoted.text):
        return "S3"
    return "S2" if not claim.get("cited_ids") else "S1"


def _support_items(answer: Answer) -> list[Item]:
    claims = {c["claim_id"]: c for c in answer.judged["claims"]["items"]}
    passages = passages_of(answer)
    out = []
    for rec in answer.judged["support"]:
        shown = tuple(passages[p] for p in rec.get("judged_against") or [] if p in passages)
        if rec["status"] == "judge_error" or not shown:
            continue
        claim = claims[rec["claim_id"]]
        long = len(passages) > 1 and len(shown) == len(passages)
        out.append(Item(answer, "support", rec["claim_id"], support_group(rec, claim, passages), rec["verdict"],
                        long=long, claim=claim["text"], answer_span=claim["answer_span"], passages=shown))
    return out


def _coverage_items(answer: Answer, coverage: list[dict[str, Any]]) -> list[Item]:
    return [Item(answer, "coverage", c["kp_id"], "COV", c["verdict"]) for c in coverage if c["status"] != "judge_error"]


def _premise_items(answer: Answer, premise: dict[str, Any] | None) -> list[Item]:
    if not premise or premise["corrects_premise"] is None:
        return []
    return [Item(answer, "premise", "premise", "PREM", "corrects" if premise["corrects_premise"] else "does_not_correct")]


def _refusal_items(answer: Answer, refusal: dict[str, Any]) -> list[Item]:
    if refusal.get("source") != "judge" or refusal["refused"] is None:
        return []
    return [Item(answer, "refusal", "refusal", "REF", "refused" if refusal["refused"] else "not_refused")]


def load_items(sources: list[Source], grader: str | None) -> list[Item]:
    check_lineage(sources)
    return [it for s in sources for a in load_answers(s, grader) for it in items_of(a)]
