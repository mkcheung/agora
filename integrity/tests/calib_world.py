"""A made-up project for the judge-calibration rehearsal: a sheet, the six source runs and a provisional run.

Every answer has five sentences. The first four are claims, one per stratum: cl1 cited and supported (S1,
short), cl2 uncited and supported (S2, long), cl3 uncited with evidence quoting its whole passage (S3, long),
cl4 cited and not supported (S5). The fifth sentence is never checked, for the missed-sentence block.
Answers of one card retrieve the same passages in every run, as Agora's do.
"""

from __future__ import annotations

from pathlib import Path

from integrity.common import sheets as sh
from integrity.common import storage
from integrity.common.settings import Settings, load_settings
from integrity.quiz.calib import sources, testitems
from integrity.quiz.grading.controls import MUST_PASS
from integrity.tests.helpers import make_card, make_sheet_dict

AUTHORS = [f"Author {a:02d}" for a in range(14)]
OLD_AUTHORS = AUTHORS[:6]  # the 59-card authors
NATURAL_PHRASE = "whom they may afterwards reimburse"
FRAMING = "this is mere framing"
PROVISIONAL_RUN = "r-20261226-000000"
NAMESPACE = "epub-v1-made-up"  # the corpus the sheet is anchored to, which every run here searched


def settings(tmp: Path) -> Settings:
    """Settings for a project in ``tmp/project`` (the committed config otherwise, so the official grader is real)."""
    root = tmp / "project"
    cfg = tmp / "calib_config.toml"
    cfg.write_text(f'[paths]\ndata_dir = "{(root / "integrity_data").as_posix()}"\n'
                   f'[seams]\nproject_root = "{root.as_posix()}"\n', encoding="utf-8")
    return load_settings(env={"INTEGRITY_CONFIG": str(cfg)})


def card(cid: str, author: str, *, premise: bool = False) -> dict:
    c = make_card(card_id=cid, question=f"What does {author} say in {cid}?",
                  key_points=[{"id": "kp1", "statement": f"the point of {cid}", "quote": "q q q q q q"}])
    c["anchor"] = {**c["anchor"], "author": author, "block_id": f"w:{cid}",
                   "chunks": [{"passage_id": f"w:{cid}:c0", "text": "anchor text"}]}
    if premise:
        c.update(type="false_premise", premise=f"{author} said the moon is cheese", expected_behavior="correct_premise")
    return c


def sentences_of(cid: str) -> list[str]:
    first = (f"In {cid} the lords pay it for the vassals, {NATURAL_PHRASE}."
             if cid == testitems.NATURAL_TRAP_CARD else f"In {cid} the author holds the first view.")
    return [first, f"In {cid} the second view follows.", f"In {cid} a third view is given.",
            f"In {cid} a fourth view is claimed.", f"In {cid} {FRAMING}."]


def answer_parts(cid: str, *, premise: bool = False) -> tuple[dict, dict]:
    sents = sentences_of(cid)
    text = " ".join(sents)
    retrieved = [{"passage_id": f"{cid}:b{k}:c0", "block_id": f"{cid}:b{k}", "work": "W", "locator": f"L{k}",
                  "text": f"Passage {k} of {cid} says thing number {k} in full detail here, and goes on at "
                          "length about law, custom, history and the matters of state."} for k in range(8)]
    claims, support = [], []
    for k in range(4):
        start = text.index(sents[k])
        cited = [retrieved[k]["passage_id"]] if k in (0, 3) else []
        claims.append({"claim_id": f"cl{k + 1}", "text": sents[k], "answer_span": sents[k],
                       "span": [start, start + len(sents[k])], "cited_as": [], "kind": "substantive",
                       "kind_judge": "substantive", "cited_ids": cited})
        ok = k != 3
        quoted = retrieved[k]["text"] if k == 2 else " ".join(retrieved[k]["text"].split()[:6])
        support.append({"claim_id": f"cl{k + 1}", "verdict": "supported" if ok else "not_supported", "status": "ok",
                        "passage_id": retrieved[k]["passage_id"] if ok else "", "passage_span": quoted if ok else "",
                        "judged_against": cited or [p["passage_id"] for p in retrieved]})
    judged = {"coverage": [{"kp_id": "kp1", "verdict": "covered", "status": "ok"}],
              "claims": {"source": "judge", "items": claims}, "support": support,
              "refusal": {"refused": False, "source": "judge", "status": "ok"},
              "premise": {"corrects_premise": True, "status": "ok"} if premise else None}
    return {"answer": text, "retrieved": retrieved, "claims": None, "declined": None}, judged


def write_run(data_dir: Path, run_id: str, cards: list[dict], grader: str, *, premise: bool = False) -> None:
    sheet = sh.load_sheet(data_dir, "v001")
    rdir = storage.run_dir(data_dir, run_id)
    rdir.mkdir(parents=True)
    storage.atomic_write_json(rdir / "run.json", {"run_id": run_id, "grader_version": grader, "status": "complete",
                                                  "sheet_version": "v001", "namespace": NAMESPACE,
                                                  "sheet_content_sha256": sheet.content_sha256})
    parts = {c["card_id"]: answer_parts(c["card_id"], premise=premise and c["type"] == "false_premise") for c in cards}
    storage.write_jsonl_atomic(rdir / "raw.jsonl", [{"card_id": cid, "result": r} for cid, (r, _) in parts.items()])
    storage.write_jsonl_atomic(rdir / "grades.jsonl", [{"card_id": cid, "is_control": False, "judged": j}
                                                       for cid, (_, j) in parts.items()])


def write_scorecard(rdir: Path, controls_per_run: int, label: str = "TRUSTED") -> None:
    evals = [{"kind": k, "must_pass": True, "passed": True} for k, must in MUST_PASS.items() if must
             for _ in range(controls_per_run)]
    storage.atomic_write_json(rdir / "scorecard.json", {"trust": {"label": label},
                                                        "health": {"controls": {"evals": evals}}})


def build(tmp: Path, s: Settings) -> Path:
    """Write the project; returns the provisional run's private data dir (``tmp/private-data``, outside it)."""
    grader = sources.official_grader(s)
    real0 = [card(f"c-ra{a:02d}{k}", n) for a, n in enumerate(AUTHORS) for k in range(3)]
    real1 = [card(f"c-rb{a:02d}", n) for a, n in enumerate(AUTHORS)]
    new = [card(f"c-n{a:02d}{k}", n) for a, n in enumerate(AUTHORS) for k in range(4)]
    the_59 = [card(f"c-p{a:02d}{k}", n, premise=k in (0, 4))
              for a, n in enumerate(OLD_AUTHORS) for k in range(7)]  # k 4-6 never have old answers
    natural = card(testitems.NATURAL_TRAP_CARD, OLD_AUTHORS[0])
    staged = s.project_root / sources.STAGED_DIR
    prov_dir = tmp / "private-data"
    for d in (s.data_dir, staged, prov_dir):
        (d / "sheets").mkdir(parents=True, exist_ok=True)
        sh.write_sheet(d, make_sheet_dict(version="v001", cards=[*real0, *real1, *new, *the_59, natural],
                                          corpus={"corpus_versions": [NAMESPACE]}))
    r0, r1 = sources.REAL_RUNS
    write_run(s.data_dir, r0, real0, grader)
    write_run(s.data_dir, r1, real1, grader)
    new1, new2, old1, old2 = sources.TEST_RUNS
    write_run(s.data_dir, new1, new[::2], "g-older")
    write_run(s.data_dir, new2, new[1::2], "g-older")
    old = [c for c in the_59 if int(c["card_id"][-1]) < 4]  # the 59-card authors' old answers
    write_run(s.data_dir, old1, old[::2], "g-older")
    write_run(staged, old2, [*old[1::2], natural], "g-older")
    write_run(prov_dir, PROVISIONAL_RUN, the_59, grader, premise=True)
    write_scorecard(storage.run_dir(prov_dir, PROVISIONAL_RUN), s.judge.controls_per_run)
    storage.append_jsonl(prov_dir / "runs" / "index.jsonl", {"run_id": PROVISIONAL_RUN})
    (s.data_dir / "calibration").mkdir()
    storage.atomic_write_json(s.data_dir / "calibration" / "cards-59.json",
                              {"sheet_version": "v001", "card_ids": [c["card_id"] for c in the_59],
                               "sheet_content_sha256": sh.load_sheet(s.data_dir, "v001").content_sha256})
    return prov_dir
