"""Judge calibration: a full rehearsal of every step, from init to the reveal, on a made-up project, and the
refusals that keep the steps in order and the committed files unchanged.

A scripted owner answers the blind sessions, a scripted judge grades the traps, and the CLI runs where it adds a
check. No model call is made and no key is needed.
"""

import itertools
import shutil
import subprocess

import pytest

from integrity import cli
from integrity.common import storage
from integrity.quiz.calib import (
    commit,
    repeat,
    rules,
    sample,
    sources,
    steps,
    testitems,
    trapcheck,
)
from integrity.quiz.calib.session import Session
from integrity.quiz.calib.state import lookup
from integrity.quiz.grading.judge import Judge
from integrity.tests import calib_world as W

REAL_GIT_CHECK = steps._public_committed
TRAP_WORDS = "and never otherwise"
MISATTRIBUTED = "as Author 99 wrote"
JUDGE_KEY = {"supported": "s", "not_supported": "n", "covered": "c", "corrects": "y", "not_refused": "a"}


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(steps, "_git_state", lambda root: {"commit": "f" * 40, "dirty_integrity": False})
    monkeypatch.setattr(steps, "_public_committed", lambda p: None)  # the made-up project is no git checkout
    seeds = itertools.count(1)  # fixed seeds, so a failure can be replayed (the module draws fresh ones)
    monkeypatch.setattr(commit, "new_seed", lambda: f"{next(seeds):032x}")
    s = W.settings(tmp_path)
    prov_dir = W.build(tmp_path, s)
    monkeypatch.setenv("INTEGRITY_CONFIG", str(tmp_path / "calib_config.toml"))
    return steps.Paths(s, "s1", tmp_path / "private"), prov_dir


def git(root, *args):
    cfg = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
           "-c", "core.hooksPath=/dev/null"]
    return subprocess.run(["git", "-C", str(root), *cfg, *args], check=True, capture_output=True, text=True)


@pytest.fixture
def gworld(world, monkeypatch):
    """The same project as a git checkout with the real git rule. While ``auto`` is on, the owner commits the public
    folder before every step, as the manual asks (after the step before it)."""
    p, prov_dir = world
    root = p.settings.project_root
    git(root, "init", "-q")
    git(root, "commit", "-q", "--allow-empty", "-m", "the project")
    auto = {"on": True}

    def owner_commits_then_check(q):
        if auto["on"] and q.public.exists():
            git(root, "add", "-A", "--", str(q.public))
            git(root, "commit", "-q", "--allow-empty", "-m", "a step")
        REAL_GIT_CHECK(q)
    monkeypatch.setattr(steps, "_public_committed", owner_commits_then_check)
    return p, prov_dir, auto


def run_cli(p, *args):
    return cli.main(["calib", *args, "--sample", p.sample, "--private-dir", str(p.private_root)])


# --------------------------------------------------------------------------- the people and the judge


class FakeJudge:
    """Claims are the answer's sentences. A claim is not supported when it holds the trap words or (if
    ``natural``) the natural trap's phrase, or is shown passage 7 alone (the wrong passage). Any other claim gets an
    evidence quote that is in no passage, which the judge records as unverified."""

    def __init__(self, natural=True):
        self.natural = natural

    def structured(self, *, system, user, schema, purpose):
        if purpose == "judge_claims":
            answer = user.split("<answer>\n", 1)[1].split("\n</answer>", 1)[0]
            sents = [s.strip() + "." for s in answer.split(".") if s.strip()]
            return schema(claims=[{"text": s, "answer_span": s, "cited_as": [], "kind": "substantive"} for s in sents])
        if purpose == "judge_support":
            claim = user.split("<claim>\n", 1)[1].split("\n</claim>", 1)[0]
            if TRAP_WORDS in claim or (self.natural and W.NATURAL_PHRASE in claim) or only_passage_7(user):
                return schema(verdict="not_supported", passage_id="", passage_span="", reason="r")
            return schema(verdict="supported", passage_id="x", passage_span="words in no passage at all", reason="r")
        if purpose == "judge_coverage":
            return schema(verdict="absent", answer_span="", reason="r")
        if purpose == "judge_refusal":
            return schema(refused=False, answer_span="")
        return schema(corrects_premise=False, answer_span="", reason="r")


def only_passage_7(user):
    return "Passage 7 of" in user and user.count("Passage ") == 1


def honest(entry):
    """The owner's keys for one item: agrees with a correct judge, catches every trap, passes every decoy."""
    role, display = entry.get("role"), entry["display"]
    if display["kind"] == "tag":
        return ["f"] if W.FRAMING in display["sentence"] else ["s"]
    if role == "trap":
        return ["n"]
    if role in ("decoy", "missed"):
        return ["s"]
    return [JUDGE_KEY[entry["judge"]]]


def answer_stage(p, stage, owner=honest):
    """Run the blind session with scripted keys; returns everything it printed."""
    sheet = p.read(f"stage-{stage}.json")
    keys = iter([k for e in sheet for k in owner(e)])
    printed = []
    ask = lambda prompt: "" if prompt.startswith("[enter]") else next(keys)
    assert Session(sheet, p.private / f"answers-{stage}.jsonl", ask=ask, out=printed.append).run() == 0
    assert next(keys, None) is None
    return "\n".join(printed)


def mark_eligible(p):
    cands = p.read("candidates.json")
    storage.atomic_write_json(p.private / "eligible.json", {k: [c["uid"] for c in cands]
                                                             for k in [*testitems.TRAP_KINDS, "decoy"]})


def build_tests(p):
    """What the builder does by hand: fill each trap's edit into the draft, and add the natural trap."""
    entries = p.read("tests-draft.json")
    for e in entries:
        if e["role"] != "trap":
            continue
        span = e["original_span"]
        if e["kind"] == "wrong_passage":
            e.update(trap_claim=e["original_claim"], trap_span=span, changed_words=span,
                     passages=[f"{e['card_id']}:b7:c0"])
        else:
            words = MISATTRIBUTED if e["kind"] == "misattribution" else TRAP_WORDS
            e.update(trap_claim=f"{span[:-1]} {words}.", trap_span=f"{span[:-1]} {words}.", changed_words=words)
        e["reason"] = "the passage does not say this"
    sentence = W.sentences_of(testitems.NATURAL_TRAP_CARD)[0]
    old2 = sources.TEST_RUNS[3]
    entries.append({"test_id": "t41", "role": "natural", "kind": "natural", "long": False,
                    "uid": f"{old2}/{testitems.NATURAL_TRAP_CARD}/support/cl1", "run_id": old2,
                    "card_id": testitems.NATURAL_TRAP_CARD, "claim_id": "cl1", "author": W.OLD_AUTHORS[0],
                    "original_claim": sentence, "original_span": sentence,
                    "passages": [f"{testitems.NATURAL_TRAP_CARD}:b0:c0"], "trap_claim": sentence, "trap_span": sentence,
                    "changed_words": W.NATURAL_PHRASE, "reason": "Montesquieu's lords do not reimburse"})
    storage.atomic_write_json(p.private / "tests.json", entries)
    return entries


def through_tests(p):
    """Steps 3a to 4."""
    assert run_cli(p, "init") == 0
    mark_eligible(p)
    assert run_cli(p, "prereg") == 0
    drawn = steps.draw_tests(p)
    tests = build_tests(p)
    assert steps.check_tests(p) == []
    steps.commit_tests(p)
    return drawn, tests


def through_missed(p, prov_dir, owner=honest):
    """Steps 7 and 8: Stage A, the tags and the missed-sentence block."""
    manifest = steps.draw_stage_a(p, W.PROVISIONAL_RUN, prov_dir)
    printed = answer_stage(p, "a", owner)
    steps.tag_sheet(p)
    answer_stage(p, "tag")
    tags = {e["sid"]: "framing" for e in p.read("stage-tag.json")}
    for sid in sorted(tags)[:6]:  # the reviewer calls six of them substantive
        tags[sid] = "substantive"
    storage.atomic_write_json(p.private / "reviewer-tags.json", tags)
    steps.draw_missed(p)
    answer_stage(p, "missed")
    return manifest, printed


def write_rulings(p, rulings=None):
    traps = [e["test_id"] for e in p.read("tests.json") if e["role"] == "trap"]
    storage.atomic_write_json(p.private / "rulings.json", rulings or {})
    storage.atomic_write_json(p.private / "reviewer-recheck.json", {t: "valid" for t in traps})


def run_trapcheck(p, natural=True):
    steps.freeze_rulings(p)
    pre = steps.ready_for_trapcheck(p)
    judge = Judge.from_settings(FakeJudge(natural), p.settings)
    assert judge.grader_version == pre["grader_version"]
    outcomes = trapcheck.run([c for _, c, _ in steps.trap_cases(p)], judge, p.private / "trapcheck.jsonl",
                             p.settings.checks.quote_min_words, out=lambda _: None)
    assert steps.finish_trapcheck(p) and p.public_has("freeze-trapcheck.json")
    return outcomes


def through_trapcheck(p, prov_dir, owner=honest, natural=True):
    drawn, tests = through_tests(p)
    manifest, printed = through_missed(p, prov_dir, owner)
    sheets = steps.rulings_sheet(p)
    assert sheets["to_recheck"] == 20 and (owner is not honest or sheets["to_rule"] == 0)
    write_rulings(p)
    outcomes = run_trapcheck(p, natural)
    return {"drawn": drawn, "tests": tests, "manifest": manifest, "printed": printed, "outcomes": outcomes}


# --------------------------------------------------------------------------- the rehearsal


def test_every_step_from_init_to_reveal(world, capsys):
    p, prov_dir = world
    grader = sources.official_grader(p.settings)
    r = through_trapcheck(p, prov_dir)

    # Step 3b: the full quota of 7 old 59-card pairs fits, and 19 test items are long (verifier 5's number)
    assert (r["drawn"]["old_59_quota"], r["drawn"]["long"], r["drawn"]["rejected"]) == (testitems.OLD_59_QUOTA, 19, 0)
    state, warning = lookup(p.settings.data_dir, grader)
    assert warning is None and state.line == f"calibration PROVISIONAL: sample s1 pending (grader {grader})"

    # Step 7: 57 real items (40 of them gated, no shortfall) and the 40 test items; the public manifest holds totals
    sheet = p.read("stage-a.json")
    assert r["manifest"]["items"] == 97 and r["manifest"]["gated"] == rules.GATED and r["manifest"]["shortfall"] == {}
    assert sum(e["role"] == "real" for e in sheet) == 57
    # the owner saw all 97 items but never a hidden field: no id, role, stratum or verdict
    assert "[97/97]" in r["printed"] and r["printed"].count("Passages (") >= 40
    for e in sheet:
        assert e["uid"] not in r["printed"] and e.get("test_id", "@@") not in r["printed"]
    for word in ("decoy", "trap", "S1", "S5", "provisional", "not_supported"):
        assert word not in r["printed"]
    # no passage shown twice in Stage A, the natural trap's card gives no real item, and no test passage is reused
    real = [e for e in sheet if e["role"] == "real"]
    assert all(testitems.NATURAL_TRAP_CARD not in e["uid"] for e in real)
    shown = [x for e in sheet if e["display"]["kind"] == "support" for x in e["display"]["passages"]]
    assert len(shown) == len(set(shown))
    test_texts = {x for e in sheet if e["role"] in ("trap", "decoy") for x in e["display"]["passages"]}
    assert not test_texts & {x for e in p.read("stage-missed.json") for x in e["display"]["passages"]}

    # Step 10: the scripted judge catches the 16 core traps and the natural trap, and misses the 4 misattributions
    kinds = {e["test_id"]: e["kind"] for e in r["tests"]}
    assert {t for t, o in r["outcomes"].items() if o == "caught"} == {t for t, k in kinds.items()
                                                                       if k in (*testitems.CORE_KINDS, "natural")}

    # nothing private reached the public folder before the reveal: no seed, salt or hidden id
    secrets = [*p.read("seeds.json").values(), *p.read("salts.json").values(), *(e["uid"] for e in sheet)]
    public = "".join(f.read_text() for f in p.public.glob("*.json"))
    assert not [s for s in secrets if s in public]

    # Step 11 through the CLI: only STOP is printed; the private decision is PASS with the who-is-speaking warning
    capsys.readouterr()
    assert run_cli(p, "decide") == 0
    out = capsys.readouterr().out
    assert out.startswith("STOP: the decision is made") and "PASS" not in out
    d = p.read("decision.json")
    assert (d["outcome"], d["rule"], d["counted_false_passes"], d["gated"]) == (rules.PASS, "5", 0, 40)
    assert d["warnings"] == rules.warnings(4, 0) and d["missed_informative"] is True
    assert d["tests"]["valid_core"] == 16 and d["tests"]["valid_decoys"] == 20 and d["tests"]["decoys_flagged"] == 0
    assert d["evidence"]["missed_n"] == 6 and d["weighted_estimate"] == "0/1"
    assert d["draws"]["a"]["provisional_share"] == p.read("draw-info-a.json")["provisional_share"] > 0
    assert d["false_pass_bound"] == pytest.approx(0.0722, abs=1e-4)  # 0 of 40, one-sided 95%

    # Step 12: every hash checks, the private half and the provisional run are copied in, and reports show the result
    result = storage.read_json(steps.reveal(p))
    assert result["outcome"] == rules.PASS and result["grader_version"] == grader and "evidence" not in result
    revealed = p.public / "revealed"
    for f in ["prereg.json", "prereg-tests.json", *(x.name for x in p.public.glob("manifest-*.json")),
              *(x.name for x in p.public.glob("freeze-*.json"))]:
        commit.verify(revealed, storage.read_json(p.public / f)["commitments"])
    assert {x.name for x in p.public.glob("freeze-*.json")} == {f"freeze-{n}.json" for n in steps.FREEZES} - {"freeze-b.json"}
    assert (storage.run_dir(p.settings.data_dir, W.PROVISIONAL_RUN) / "grades.jsonl").exists()
    index = storage.read_jsonl(p.settings.data_dir / "runs" / "index.jsonl")
    assert [x["run_id"] for x in index] == [W.PROVISIONAL_RUN]
    state, _ = lookup(p.settings.data_dir, grader)
    assert state.status == "result" and state.line.startswith("calibrated: PASS (sample s1), false-pass rate below 7.2%")
    with pytest.raises(steps.StepError, match="already exists"):
        steps.reveal(p)


def test_two_doubtful_answers_send_it_to_stage_b_which_then_passes(world, capsys):
    p, prov_dir = world
    gated = []

    def doubtful(entry):  # one definite false pass and one unsure answer on judge-yes gated items
        if entry.get("role") == "real" and entry["group"] in sample.GATED_GROUPS and len(gated) < 2:
            gated.append(entry["uid"])
            return ["n"] if len(gated) == 1 else ["u", "u"]
        return honest(entry)

    through_trapcheck(p, prov_dir, doubtful)
    capsys.readouterr()
    assert run_cli(p, "decide") == 0
    said, reminder = capsys.readouterr().out.splitlines()
    assert said.startswith("CONTINUE") and "counted" not in said and "2" not in said  # no count leaks between stages
    assert reminder.startswith("now commit the public folder")
    with pytest.raises(steps.StepError, match="Stage B comes first"):
        steps.reveal(p)
    manifest = steps.draw_stage_b(p)
    assert manifest["items"] == 46 and manifest["gated"] == rules.GATED
    assert not {e["uid"] for e in p.read("stage-a.json")} & {e["uid"] for e in p.read("stage-b.json")}
    with pytest.raises(steps.StepError, match="Stage B is already drawn"):
        steps.draw_stage_b(p)
    with pytest.raises(steps.StepError, match="Stage B's answers are not frozen"):
        steps.decide(p)
    with pytest.raises(steps.StepError, match="0 of 46 items answered"):
        steps.freeze_stage_b(p)
    answer_stage(p, "b")
    steps.freeze_stage_b(p)
    d = steps.decide(p)
    assert (d["outcome"], d["rule"], d["gated"], d["counted_false_passes"]) == (rules.PASS, "6", 80, 2)
    assert d["draws"]["b"] == {"shortfall": {}, "gated": 40}
    assert storage.read_json(steps.reveal(p))["outcome"] == rules.PASS


def test_a_missed_natural_trap_fails_the_judge_alone(world):
    p, prov_dir = world
    through_trapcheck(p, prov_dir, natural=False)
    d = steps.decide(p)
    natural = next(e["test_id"] for e in p.read("tests.json") if e["role"] == "natural")
    assert d["trap_outcomes"][natural] in (trapcheck.MISSED, trapcheck.UNVERIFIED)
    reason = f"the natural trap was {d['trap_outcomes'][natural]}"
    assert (d["outcome"], d["rule"], d["reasons"]) == (rules.FAIL, "1", [reason])
    assert storage.read_json(steps.reveal(p))["outcome"] == rules.FAIL


def test_an_untrusted_provisional_run_fails_the_judge_before_any_grading(world):
    p, prov_dir = world
    through_tests(p)
    W.write_scorecard(storage.run_dir(prov_dir, W.PROVISIONAL_RUN), p.settings.judge.controls_per_run, "UNTRUSTED")
    manifest = steps.draw_stage_a(p, W.PROVISIONAL_RUN, prov_dir)
    assert manifest["items"] == 0 and manifest["judge_fail"] == "UNTRUSTED" and not p.has("stage-a.json")
    with pytest.raises(steps.StepError, match="judge FAIL is decided"):
        steps.tag_sheet(p)
    d = steps.decide(p)
    assert (d["outcome"], d["rule"], d["reasons"]) == (rules.FAIL, "1", ["the provisional run is UNTRUSTED"])
    result = storage.read_json(steps.reveal(p))
    assert result["outcome"] == rules.FAIL and result["false_pass_bound"] is None


def test_a_must_pass_control_left_unevaluated_makes_the_run_unverified(world):
    p, prov_dir = world
    rdir = storage.run_dir(prov_dir, W.PROVISIONAL_RUN)
    assert sources.provisional_label(rdir, p.settings.judge.controls_per_run) == "TRUSTED"
    sc = storage.read_json(rdir / "scorecard.json")
    sc["health"]["controls"]["evals"][0]["passed"] = None
    storage.atomic_write_json(rdir / "scorecard.json", sc)
    assert sources.provisional_label(rdir, p.settings.judge.controls_per_run).startswith("UNVERIFIED")


# --------------------------------------------------------------------------- order and the provisional run


def test_steps_refuse_to_run_out_of_order_or_twice(world):
    p, prov_dir = world
    with pytest.raises(steps.StepError, match="does not exist yet"):
        steps.draw_tests(p)
    steps.init(p)
    with pytest.raises(steps.StepError, match="already exists"):
        steps.init(p)
    with pytest.raises(steps.StepError, match="non-empty list"):
        steps.prereg(p)  # the reviewer has not marked the eligible lists yet
    mark_eligible(p)
    steps.prereg(p)
    with pytest.raises(steps.StepError, match="written once"):
        steps.prereg(p)
    with pytest.raises(steps.StepError, match="prereg-tests.json does not exist yet"):
        steps.draw_stage_a(p, W.PROVISIONAL_RUN, prov_dir)
    assert run_cli(p, "draw-a") == 1  # no provisional run named: a message, not a traceback
    steps.draw_tests(p)
    with pytest.raises(steps.StepError, match="already drawn"):
        steps.draw_tests(p)


def test_trapcheck_and_decide_wait_for_every_stage_before_them(world):
    p, prov_dir = world
    through_tests(p)
    steps.draw_stage_a(p, W.PROVISIONAL_RUN, prov_dir)
    with pytest.raises(steps.StepError, match="manifest-missed.json does not exist yet"):
        steps.ready_for_trapcheck(p)  # a skipped missed block can no longer pass silently
    with pytest.raises(steps.StepError, match="0 of 97 items answered"):
        steps.tag_sheet(p)
    with pytest.raises(steps.StepError, match="run trapcheck first"):
        steps.decide(p)
    assert run_cli(p, "trapcheck", "--plan") == 0  # the cost count needs only the committed test items


def test_the_provisional_run_must_be_the_59_cards_outside_the_project(world):
    p, prov_dir = world
    through_tests(p)
    grades = storage.run_dir(prov_dir, W.PROVISIONAL_RUN) / "grades.jsonl"
    rows = storage.read_jsonl(grades)
    storage.write_jsonl_atomic(grades, rows[1:])
    with pytest.raises(ValueError, match="not exactly the 59"):
        steps.draw_stage_a(p, W.PROVISIONAL_RUN, prov_dir)
    storage.write_jsonl_atomic(grades, rows)
    inside = p.settings.data_dir
    shutil.copytree(prov_dir / "runs", inside / "runs", dirs_exist_ok=True)
    with pytest.raises(ValueError, match="inside the project"):
        steps.draw_stage_a(p, W.PROVISIONAL_RUN, inside)


def test_a_provisional_run_the_judge_did_not_grade_is_refused_not_failed(world):
    """The reviewer's case: a mechanical-only, unfinished or wrong-corpus run is an operator error, never a judge FAIL."""
    p, prov_dir = world
    through_tests(p)
    rdir = storage.run_dir(prov_dir, W.PROVISIONAL_RUN)
    run, scorecard = storage.read_json(rdir / "run.json"), storage.read_json(rdir / "scorecard.json")
    for run_change, label, message in [
        ({"grader_version": None}, None, "graded by no judge"),
        ({"status": "interrupted"}, None, "not complete"),
        ({"namespace": "epub-v1-another"}, None, "searched namespace 'epub-v1-another'"),
        ({}, "NOT RUN (mechanical only)", "the judge did not grade it"),
    ]:
        storage.atomic_write_json(rdir / "run.json", run | run_change)
        storage.atomic_write_json(rdir / "scorecard.json", scorecard | ({"trust": {"label": label}} if label else {}))
        with pytest.raises(ValueError, match=message):
            steps.draw_stage_a(p, W.PROVISIONAL_RUN, prov_dir)
        assert not p.has("draw-info-a.json") and not p.public_has("manifest-a.json")


# --------------------------------------------------------------------------- frozen files cannot change


def test_a_private_file_changed_after_its_commitment_is_refused(world):
    p, _ = world
    steps.init(p)
    mark_eligible(p)
    steps.prereg(p)
    elig = p.read("eligible.json")
    elig["decoy"] = elig["decoy"][1:]
    storage.atomic_write_json(p.private / "eligible.json", elig)
    with pytest.raises(commit.CommitError, match="eligible.json has changed"):
        steps.draw_tests(p)


def test_answers_and_rulings_are_frozen_before_the_judge_results_exist(world):
    """The reviewer's two flips: a ruling or an answer changed after trapcheck can no longer turn FAIL into PASS."""
    p, prov_dir = world
    through_trapcheck(p, prov_dir, natural=False)
    assert steps.decide(p)["outcome"] == rules.FAIL
    natural = next(e["test_id"] for e in p.read("tests.json") if e["role"] == "natural")
    rulings = p.read("rulings.json")
    storage.atomic_write_json(p.private / "rulings.json", rulings | {natural: {"verdict": "invalid", "reason": "x",
                                                                               "reviewer_agrees": True}})
    with pytest.raises(commit.CommitError, match="rulings.json has changed"):
        steps.reveal(p)
    storage.atomic_write_json(p.private / "rulings.json", rulings)
    answers = storage.read_jsonl(p.private / "answers-a.jsonl")
    storage.write_jsonl_atomic(p.private / "answers-a.jsonl", [a | {"answer": "supported"} for a in answers])
    with pytest.raises(commit.CommitError, match="answers-a.jsonl has changed"):
        steps.reveal(p)


def test_a_changed_decision_file_or_trapcheck_result_is_caught_at_the_reveal(world):
    p, prov_dir = world
    through_trapcheck(p, prov_dir, natural=False)
    steps.decide(p)
    d = p.read("decision.json")
    storage.atomic_write_json(p.private / "decision.json", d | {"outcome": rules.PASS})
    with pytest.raises(steps.StepError, match="was changed after decide"):
        steps.reveal(p)
    with pytest.raises(steps.StepError, match="trapcheck results are frozen"):
        steps.ready_for_trapcheck(p)


def test_trapcheck_results_are_frozen_as_soon_as_every_trap_is_decided(world):
    """The reviewer's flip: trapcheck results rewritten to "caught" before the first decide are refused."""
    p, prov_dir = world
    through_trapcheck(p, prov_dir, natural=False)
    records = storage.read_jsonl(p.private / "trapcheck.jsonl")
    storage.write_jsonl_atomic(p.private / "trapcheck.jsonl", [r | {"outcome": "caught"} for r in records])
    with pytest.raises(commit.CommitError, match="trapcheck.jsonl has changed"):
        steps.decide(p)


def four_false_passes():
    marked = []

    def owner(entry):
        if entry.get("role") == "real" and entry["group"] in sample.GATED_GROUPS and len(marked) < 4:
            marked.append(entry["uid"])
            return ["n"]
        return honest(entry)
    return owner


def test_a_deleted_public_file_does_not_reopen_what_it_froze(world):
    """The reviewer's attacks: delete a freeze or the test commitment, then change what it froze."""
    p, prov_dir = world
    through_trapcheck(p, prov_dir, four_false_passes())
    assert steps.decide(p)["outcome"] == rules.FAIL
    for name in ("freeze-a.json", "prereg-tests.json"):
        kept = (p.public / name).read_bytes()
        (p.public / name).unlink()
        with pytest.raises(steps.StepError, match=f"{name} does not exist yet"):
            steps.decide(p)
        with pytest.raises(steps.StepError, match=f"{name} does not exist yet"):
            steps.reveal(p)
        (p.public / name).write_bytes(kept)
    # a freeze no later file names: its hash is still owed, and it cannot be made again
    (p.public / "freeze-trapcheck.json").unlink()
    with pytest.raises(steps.StepError, match="run trapcheck first"):
        steps.decide(p)
    with pytest.raises(steps.StepError, match="trapcheck.jsonl committed, but the public file holding the hash is gone"):
        steps.ready_for_trapcheck(p)


def test_public_files_must_be_committed_as_written_and_never_changed_in_git(tmp_path):
    """With the public files committed after each step, a deleted or rewritten one is caught even with its salt gone."""
    p = steps.Paths(W.settings(tmp_path), "s1", tmp_path / "private")
    root, public = p.settings.project_root, p.public
    public.mkdir(parents=True)
    git(root, "init", "-q")
    git(root, "commit", "-q", "--allow-empty", "-m", "the project")
    (public / "prereg.json").write_text("{}")
    with pytest.raises(steps.StepError, match="prereg.json: not committed as written"):
        steps._public_committed(p)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "prereg")
    steps._public_committed(p)
    (public / "freeze-a.json").write_text("{}")
    git(root, "add", "-A")  # staged is not committed
    with pytest.raises(steps.StepError, match="freeze-a.json: not committed"):
        steps._public_committed(p)
    git(root, "commit", "-qm", "freeze")
    (public / "freeze-a.json").write_text('{"changed": 1}')
    with pytest.raises(steps.StepError, match="freeze-a.json: not committed"):
        steps._public_committed(p)
    (public / "freeze-a.json").unlink()
    with pytest.raises(steps.StepError, match="freeze-a.json: not committed"):
        steps._public_committed(p)
    git(root, "commit", "-qam", "delete the freeze")
    with pytest.raises(steps.StepError, match="changed or deleted in git's history"):
        steps._public_committed(p)
    with pytest.raises(steps.StepError, match="git rev-parse failed"):
        steps._git_state(tmp_path / "private-nowhere")


def test_the_git_rule_reads_the_bytes_and_ignores_files_that_are_not_the_calibrations(tmp_path):
    """Code review 4: an edit hidden with assume-unchanged is caught; a Finder file or an odd file name never blocks."""
    p = steps.Paths(W.settings(tmp_path), "s1", tmp_path / "private")
    root, public = p.settings.project_root, p.public
    public.mkdir(parents=True)
    git(root, "init", "-q")
    for name in ("prereg.json", ".DS_Store", "notes é.txt"):
        (public / name).write_text("{}")
    git(root, "add", "-Af")
    git(root, "commit", "-qm", "prereg")
    for name in (".DS_Store", "notes é.txt"):  # changed, committed, deleted: none of it is the calibration's
        (public / name).write_text("changed")
    git(root, "commit", "-qam", "finder")
    (public / "notes é.txt").unlink()
    steps._public_committed(p)
    git(root, "update-index", "--assume-unchanged", str(public / "prereg.json"))
    (public / "prereg.json").write_text('{"edited": 1}')
    assert "prereg.json" not in git(root, "diff", "--name-only", "HEAD").stdout  # git itself hides the edit
    with pytest.raises(steps.StepError, match="prereg.json: not committed"):
        steps._public_committed(p)
    with pytest.raises(steps.StepError, match="lower-case letters"):
        steps.Paths(p.settings, "S 1", p.private_root)


def test_the_full_flow_with_the_real_git_rule_and_both_commit_points(gworld, capsys):
    """The honest owner commits after every step; trapcheck and the second decide each stop once to be committed."""
    p, prov_dir, _ = gworld
    gated = []

    def doubtful(entry):  # one definite false pass and one unsure answer, so Stage B is needed
        if entry.get("role") == "real" and entry["group"] in sample.GATED_GROUPS and len(gated) < 2:
            gated.append(entry["uid"])
            return ["n"] if len(gated) == 1 else ["u", "u"]
        return honest(entry)

    through_trapcheck(p, prov_dir, doubtful)
    capsys.readouterr()
    assert run_cli(p, "decide") == 0 and capsys.readouterr().out.startswith("CONTINUE")
    steps.draw_stage_b(p)
    answer_stage(p, "b")
    assert run_cli(p, "decide") == 0 and capsys.readouterr().out.startswith("Stage B's answers are frozen")
    assert run_cli(p, "decide") == 0 and capsys.readouterr().out.startswith("STOP")
    assert storage.read_json(steps.reveal(p))["outcome"] == rules.PASS
    log = git(p.settings.project_root, "log", "--format=", "--name-status").stdout
    assert log and all(line.startswith("A") for line in log.splitlines() if line)  # only additions, ever


def test_the_rulings_are_committed_before_any_judge_result_exists(gworld):
    """Code review 4, R1: the rulings could be re-frozen after the judge's results. Now trapcheck stops after the
    freeze, the judge runs only once it is committed, and any later change to it is in git's history."""
    p, prov_dir, auto = gworld
    through_tests(p)
    through_missed(p, prov_dir)
    write_rulings(p)
    steps.freeze_rulings(p)
    auto["on"] = False
    with pytest.raises(steps.StepError, match="freeze-rulings.json: not committed"):
        steps.ready_for_trapcheck(p)
    auto["on"] = True
    run_trapcheck_after_freeze(p, natural=False)
    assert steps.decide(p)["outcome"] == rules.FAIL
    # the reviewer's attack: drop the freeze and its salts, move the judge's results aside, and re-freeze
    (p.public / "freeze-rulings.json").unlink()
    salts = p.read("salts.json")
    storage.atomic_write_json(p.private / "salts.json",
                              {k: v for k, v in salts.items() if k not in steps.FREEZES["rulings"]})
    (p.private / "trapcheck.jsonl").rename(p.private_root / "aside.jsonl")
    with pytest.raises(steps.StepError, match="changed or deleted in git's history"):
        steps.freeze_rulings(p)


def run_trapcheck_after_freeze(p, natural=True):
    pre = steps.ready_for_trapcheck(p)
    judge = Judge.from_settings(FakeJudge(natural), p.settings)
    assert judge.grader_version == pre["grader_version"]
    trapcheck.run([c for _, c, _ in steps.trap_cases(p)], judge, p.private / "trapcheck.jsonl",
                  p.settings.checks.quote_min_words, out=lambda _: None)
    assert steps.finish_trapcheck(p)


def test_an_earlier_samples_rewritten_result_blocks_the_repeat(gworld):
    """Code review 4, R4: a revealed FAIL edited to INCONCLUSIVE no longer lets a repeat start."""
    p, prov_dir, _ = gworld
    through_trapcheck(p, prov_dir, natural=False)
    steps.decide(p)
    steps.reveal(p)
    steps._public_committed(p)  # the owner commits the reveal
    storage.atomic_write_json(p.public / "result.json", storage.read_json(p.public / "result.json")
                              | {"outcome": rules.INCONCLUSIVE})
    q = steps.Paths(p.settings, "s2", p.private_root)
    steps.init(q)
    mark_eligible(q)
    with pytest.raises(steps.StepError, match="changed or deleted in git's history"):
        steps.prereg(q)


def test_rulings_and_the_recheck_are_checked_before_they_are_frozen(world):
    p, prov_dir = world
    through_tests(p)
    through_missed(p, prov_dir)
    traps = [e["test_id"] for e in p.read("tests.json") if e["role"] == "trap"]
    decoy = next(e["test_id"] for e in p.read("tests.json") if e["role"] == "decoy")
    for rulings, recheck, message in [
        ({}, {}, "must cover exactly the 20 traps"),
        ({}, {t: "INVALID" for t in traps}, "not one of"),
        ({decoy: {"verdict": "wrong", "reason": "r", "reviewer_agrees": True}}, None, "not a trap you left unflagged"),
    ]:
        storage.atomic_write_json(p.private / "rulings.json", rulings)
        storage.atomic_write_json(p.private / "reviewer-recheck.json",
                                  recheck if recheck is not None else {t: "valid" for t in traps})
        with pytest.raises(steps.StepError, match=message):
            steps.freeze_rulings(p)
        assert not p.public_has("freeze-rulings.json")


def test_a_test_file_that_strays_from_the_draw_is_refused(world):
    p, _ = world
    steps.init(p)
    mark_eligible(p)
    steps.prereg(p)
    steps.draw_tests(p)
    strays = "tests.json does not keep the seeded draw"
    tests = build_tests(p)
    tests[0], tests[1] = tests[1], tests[0]
    storage.atomic_write_json(p.private / "tests.json", tests)
    assert [x[:len(strays)] for x in steps.check_tests(p)] == [strays]
    with pytest.raises(steps.StepError, match="not valid"):
        steps.commit_tests(p)
    natural = build_tests(p)
    natural[-1]["changed_words"] = "words not in the sentence"
    storage.atomic_write_json(p.private / "tests.json", natural)
    assert any("changed_words must appear" in x for x in steps.check_tests(p))
    # the reviewer's attack: the draft and the file both swap a drawn claim for another eligible one
    draft = p.read("tests-draft.json")
    drawn = {e["uid"] for e in draft}
    other = next(c for c in p.read("candidates.json") if c["author"] == draft[0]["author"] and c["uid"] not in drawn)
    draft[0] |= {"uid": other["uid"], "original_claim": other["claim"], "original_span": other["span"]}
    storage.atomic_write_json(p.private / "tests-draft.json", draft)
    build_tests(p)
    assert [x[:len(strays)] for x in steps.check_tests(p)] == [strays]


def test_a_rejected_claim_is_replaced_by_the_next_seeded_candidate(world, monkeypatch):
    p, _ = world
    steps.init(p)
    mark_eligible(p)
    steps.prereg(p)
    steps.draw_tests(p)
    before = p.read("tests-draft.json")
    with pytest.raises(steps.StepError, match="needs a reason"):
        steps.replace(p, "t05", " ")
    with monkeypatch.context() as m:  # a redraw that fails writes nothing
        m.setattr(steps, "_stage_a_fills", lambda *a: False)
        with pytest.raises(steps.StepError, match="cannot be filled"):
            steps.replace(p, "t05", "unsound")
    assert p.read("rejected.json") == [] and p.read("tests-draft.json") == before
    info = steps.replace(p, "t05", "the claim is a heading, not an assertion")
    after = p.read("tests-draft.json")
    assert info["rejected"] == 1 and p.read("rejected.json")[0]["uid"] == before[4]["uid"]
    assert before[4]["uid"] not in {e["uid"] for e in after}
    assert sum(a["uid"] == b["uid"] for a, b in zip(before, after, strict=True)) >= 30  # the rest mostly unchanged
    build_tests(p)
    steps.commit_tests(p)
    assert "rejected.json" in storage.read_json(p.public / "prereg-tests.json")["commitments"]
    with pytest.raises(steps.StepError, match="no replacement after Step 4"):
        steps.replace(p, "t06", "late")


def test_changed_rules_or_code_after_prereg_are_refused(world, monkeypatch):
    p, _ = world
    steps.init(p)
    mark_eligible(p)
    steps.prereg(p)
    monkeypatch.setattr(testitems, "PAIRS_PER_AUTHOR", 4)
    with pytest.raises(steps.StepError, match="differ from the pre-registered"):
        steps.draw_tests(p)
    monkeypatch.setattr(testitems, "PAIRS_PER_AUTHOR", 3)
    monkeypatch.setattr(steps, "code_sha256", lambda: "0" * 64)
    with pytest.raises(steps.StepError, match="calibration code has changed"):
        steps.draw_tests(p)


def test_prereg_refuses_uncommitted_code_and_duplicate_eligible_uids(world, monkeypatch):
    p, _ = world
    steps.init(p)
    mark_eligible(p)
    elig = p.read("eligible.json")
    storage.atomic_write_json(p.private / "eligible.json", elig | {"decoy": [*elig["decoy"], elig["decoy"][0]]})
    with pytest.raises(steps.StepError, match="distinct"):
        steps.prereg(p)
    mark_eligible(p)
    monkeypatch.setattr(steps, "_git_state", lambda root: {"commit": "f" * 40, "dirty_integrity": True})
    with pytest.raises(steps.StepError, match="uncommitted changes"):
        steps.prereg(p)


# --------------------------------------------------------------------------- the repeat


def test_the_attempt_follows_from_the_graders_earlier_samples(tmp_path):
    def sample_dir(name, grader, outcome=None):
        d = tmp_path / "calibration" / name
        d.mkdir(parents=True)
        storage.atomic_write_json(d / "prereg.json", {"sample": name, "grader_version": grader})
        if outcome:
            storage.atomic_write_json(d / "result.json", {"outcome": outcome})

    assert repeat.attempt_for(tmp_path, "s1", "g-1") == (1, None)
    sample_dir("s1", "g-1")
    sample_dir("other", "g-2", rules.PASS)  # another grader's sample does not count
    with pytest.raises(repeat.RepeatError, match="no result yet"):
        repeat.attempt_for(tmp_path, "s2", "g-1")
    storage.atomic_write_json(tmp_path / "calibration" / "s1" / "result.json", {"outcome": rules.INCONCLUSIVE})
    assert repeat.attempt_for(tmp_path, "s2", "g-1") == (2, "s1")
    sample_dir("s2", "g-1", rules.INCONCLUSIVE)
    with pytest.raises(repeat.RepeatError, match="one repeat"):
        repeat.attempt_for(tmp_path, "s3", "g-1")


def test_a_repeat_never_shows_what_the_first_sample_showed(world, monkeypatch):
    p, prov_dir = world
    through_trapcheck(p, prov_dir)
    steps.decide(p)
    steps.reveal(p)
    first = p.read("stage-a.json")
    storage.atomic_write_json(p.public / "result.json", storage.read_json(p.public / "result.json")
                              | {"outcome": rules.INCONCLUSIVE})  # pretend the first sample was inconclusive
    seen = repeat.seen_in(p.settings.data_dir, "s1")
    assert {e["uid"] for e in first} <= seen.uids
    assert {e["uid"].split("/")[1] for e in first if e["role"] == "real"} == seen.real_cards
    paragraphs = {k for e in first for k in e.get("passage_keys", []) if k.startswith("b:")}
    assert paragraphs and paragraphs <= seen.keys  # a sibling chunk of a shown paragraph is never shown again
    q = steps.Paths(p.settings, "s2", p.private_root)
    steps.init(q)
    mark_eligible(q)
    assert steps.prereg(q)["attempt"] == 2
    with pytest.raises(ValueError, match="cannot be filled|at most"):
        steps.draw_tests(q)  # the made-up project has too few unseen answers: the repeat waits, it is not shrunk
    # the repeat's capacity check fills Stage A from the first sample's real provisional run, not a simulated one
    grader = sources.official_grader(p.settings)
    assert {a.run_id for a in sources.first_provisional(p.settings, "s1", grader)} == {W.PROVISIONAL_RUN}
    asked = []
    monkeypatch.setattr(sources, "first_provisional", lambda *a: asked.append(a[1:]) or [])
    monkeypatch.setattr(sources, "simulated_provisional", lambda *a: pytest.fail("a repeat simulates nothing"))
    steps._stage_a_fills(q, storage.read_json(q.public / "prereg.json"), testitems.TestDraw([], 0), "x",
                         repeat.Seen())
    assert asked == [("s1", grader)]
