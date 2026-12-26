"""Where the calibration's answers come from (plan section 4): the fixed source runs, the checks on the provisional
run, and the simulated provisional run that the Step 3b capacity check uses.
"""

from __future__ import annotations

import random
from collections import Counter
from pathlib import Path
from typing import Any

from integrity.common import sheets, storage
from integrity.common.settings import Settings
from integrity.quiz.calib import population as P
from integrity.quiz.calib import testitems

REAL_RUNS = ("r-20261215-053714", "r-20261213-174909")
TEST_RUNS = ("r-20261207-011357", "r-20261212-061319", "r-20261210-051819", "r-20261210-201114")
STAGED_DIR = "reports/montesquieu-integration/staged-validation/integrity-candidate"  # holds r-20261210-201114
TRUSTED = "TRUSTED"
JUDGE_FAIL_LABELS = ("UNTRUSTED", "UNVERIFIED")  # a graded run with one of these labels is a judge FAIL (plan D2)
SIMULATION = ("each non-holdout card of cards-59.json, minus the natural-trap card and the cards whose old answers "
              "are test items, reuses its own old answer from the 59-card runs, or else a seeded answer by the same "
              "author from the test-source runs, with its passages renamed so it is a new answer (verifier 4's model); "
              "a repeat uses the first sample's real provisional run instead, less everything the first sample showed")


def official_grader(settings: Settings) -> str:
    from integrity.quiz.grading.judge import (
        Judge,  # here, so the blind session never imports the judge
    )
    return Judge.from_settings(None, settings).grader_version  # type: ignore[arg-type]  # hashing needs no client


def data_dir_for(settings: Settings, run_id: str) -> Path:
    return settings.project_root / STAGED_DIR if run_id == "r-20261210-201114" else settings.data_dir


def test_answers(settings: Settings) -> list[P.Answer]:
    return [a for r in TEST_RUNS for a in P.load_answers(P.Source(r, data_dir_for(settings, r)), None)]


def real_answers(settings: Settings) -> list[P.Answer]:
    grader = official_grader(settings)
    return [a for r in REAL_RUNS for a in P.load_answers(P.Source(r, settings.data_dir), grader)]


def answers_by_author(answers: list[P.Answer]) -> dict[str, int]:
    return dict(Counter(a.author for a in answers))


def long_shares(settings: Settings) -> dict[str, float]:
    """Measured long share per support stratum over the v2 runs (pooled)."""
    items = [i for a in real_answers(settings) for i in P.items_of(a) if i.kind == "support"]
    total, long = Counter(i.group for i in items), Counter(i.group for i in items if i.long)
    return {g: long[g] / total[g] for g in testitems.REAL_SUPPORT if total[g]}


def cards_59(settings: Settings) -> dict[str, Any]:
    return storage.read_json(settings.data_dir / "calibration" / "cards-59.json")


# --------------------------------------------------------------------------- the provisional run


def check_provisional_run(settings: Settings, run_id: str, data_dir: Path, grader: str) -> None:
    """The provisional run is a finished quiz, by the pre-registered grader, of exactly the 59 frozen cards on their
    sheet and that sheet's corpus, saved outside the project."""
    rdir = storage.run_dir(data_dir, run_id).resolve()
    if settings.project_root.resolve() in rdir.parents:
        raise P.SourceError(f"{rdir} is inside the project: the provisional run belongs in a private data folder")
    run, the_59 = storage.read_json(rdir / "run.json"), cards_59(settings)
    P.check_run(P.Source(run_id, data_dir, provisional=True), run, grader)
    if (run.get("sheet_version"), run.get("sheet_content_sha256")) != (the_59["sheet_version"],
                                                                        the_59["sheet_content_sha256"]):
        raise P.SourceError(f"{run_id} used sheet {run.get('sheet_version')}, not the 59 cards' "
                            f"{the_59['sheet_version']} (or its hash differs)")
    corpus = sheets.load_sheet(settings.data_dir, the_59["sheet_version"]).corpus.corpus_versions
    namespace = run.get("namespace") or (run.get("agora_info") or {}).get("namespace")
    if namespace not in corpus:
        raise P.SourceError(f"{run_id} searched namespace {namespace!r}, not the 59 cards' corpus {corpus}")
    quizzed = {g["card_id"] for g in storage.read_jsonl(rdir / "grades.jsonl") if not g.get("is_control")}
    if quizzed != set(the_59["card_ids"]):
        raise P.SourceError(f"{run_id} quizzed {len(quizzed)} cards, not exactly the 59 of cards-59.json")


def provisional_label(run_dir: Path, controls_per_run: int) -> str:
    """TRUSTED only if the scorecard says so and every must-pass control was evaluated (plan D2)."""
    from integrity.quiz.grading.controls import MUST_PASS
    sc = storage.read_json(run_dir / "scorecard.json")
    label = sc["trust"]["label"]
    must = [e for e in sc["health"]["controls"]["evals"] if e["must_pass"]]
    if label == TRUSTED and (len(must) != sum(MUST_PASS.values()) * controls_per_run
                             or any(e["passed"] is None for e in must)):
        return "UNVERIFIED (a must-pass control was not evaluated)"
    if label != TRUSTED and not label.startswith(JUDGE_FAIL_LABELS):
        raise P.SourceError(f"the provisional run's label is {label!r}: the judge did not grade it")
    return label


def simulated_provisional(settings: Settings, old: list[P.Answer], used_cards: set[str], seed: str) -> list[P.Answer]:
    """The provisional run as the capacity check models it (SIMULATION): one provisional answer per card."""
    the_59 = cards_59(settings)
    sheet = sheets.load_sheet(settings.data_dir, the_59["sheet_version"])
    wanted = set(the_59["card_ids"]) - used_cards - {testitems.NATURAL_TRAP_CARD}
    own = {a.card.card_id: a for a in old if a.run_id in testitems.OLD_59_RUNS}
    by_author: dict[str, list[P.Answer]] = {}
    for a in sorted(old, key=lambda a: a.uid):
        by_author.setdefault(a.author, []).append(a)
    rng = random.Random(f"{seed}:simulated")
    out = []
    for card in sorted((c for c in sheet.cards if c.card_id in wanted and not c.holdout), key=lambda c: c.card_id):
        if card.card_id in own:
            out.append(P.Answer("simulated", card, own[card.card_id].result, own[card.card_id].judged, True))
        elif pool := by_author.get(card.anchor.author):
            src = rng.choice(pool)
            out.append(P.Answer("simulated", card, _renamed(src.result, card.card_id), src.judged, True))
    return out


def first_provisional(settings: Settings, first_sample: str, grader: str) -> list[P.Answer]:
    """A repeat's provisional answers: the first sample's real run, copied into the project at its reveal."""
    info = storage.read_json(settings.data_dir / "calibration" / first_sample / "revealed" / "draw-info-a.json")
    return P.load_answers(P.Source(info["provisional_run"], settings.data_dir, provisional=True), grader)


def _renamed(result: dict[str, Any], card_id: str) -> dict[str, Any]:
    """A copy whose passages count as new ones (block and text), keeping the passage ids the grades refer to."""
    return {**result, "retrieved": [{**it, "block_id": f"simulated:{card_id}:{it.get('block_id') or it['passage_id']}",
                                     "text": f"{it['text']} [{card_id}]"} for it in result.get("retrieved") or []]}
