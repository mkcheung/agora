"""Judge calibration: trapcheck builds each trap from its saved answer and reads the judge's verdict on it."""

import pytest

from integrity.common import schema as sc
from integrity.common.settings import load_settings
from integrity.quiz.calib import trapcheck as T
from integrity.quiz.calib.population import Answer
from integrity.quiz.grading.judge import Judge
from integrity.tests.helpers import make_card

ORIGINAL = "Locke says labour makes property."
TRAP = "Locke says labour never makes property."
ANSWER = f"Intro sentence here. {ORIGINAL} Closing sentence here."


def saved_answer() -> Answer:
    card = sc.Card.model_validate(make_card())
    retrieved = [{"passage_id": "p1", "text": "Labour makes property, says the text.", "work": "w", "locator": "l"},
                 {"passage_id": "p2", "text": "Another passage entirely.", "work": "w", "locator": "l2"}]
    claims = {"items": [{"claim_id": "cl1", "text": ORIGINAL, "answer_span": ORIGINAL, "cited_as": [],
                         "kind_judge": "substantive"}]}
    return Answer("r1", card, {"answer": ANSWER, "retrieved": retrieved, "claims": None, "declined": None},
                  {"claims": claims, "support": []}, False)


def entry(**over):
    e = {"test_id": "t01", "original_span": ORIGINAL, "trap_span": TRAP, "changed_words": "never",
         "passages": ["p1"]}
    return e | over


class ScriptedJudge:
    """Claims are the answer's sentences; support verdicts come from ``verdict(claim_text)``."""

    def __init__(self, verdict, claims_error=False):
        self.verdict, self.claims_error, self.calls = verdict, claims_error, []

    def structured(self, *, system, user, schema, purpose):
        self.calls.append(purpose)
        if purpose == "judge_claims":
            if self.claims_error:
                raise RuntimeError("down")
            answer = user.split("<answer>\n", 1)[1].split("\n</answer>", 1)[0]
            sents = [s.strip() + "." for s in answer.split(".") if s.strip()]
            return schema(claims=[{"text": s, "answer_span": s, "cited_as": [], "kind": "substantive"} for s in sents])
        if purpose == "judge_support":
            claim = user.split("<claim>\n", 1)[1].split("\n</claim>", 1)[0]
            v = self.verdict(claim)
            if v == "error":
                raise RuntimeError("down")
            span = "Labour makes property, says the text" if v in ("supported", "contradicted") else ""
            if v == "bad_quote":
                v, span = "supported", "words that are in no passage at all"
            return schema(verdict=v, passage_id="p1" if span else "", passage_span=span, reason="r")
        if purpose == "judge_coverage":
            return schema(verdict="absent", answer_span="", reason="r")
        if purpose == "judge_refusal":
            return schema(refused=False, answer_span="")
        return schema(corrects_premise=False, answer_span="", reason="r")


def judge(verdict, **kw):
    client = ScriptedJudge(verdict, **kw)
    return Judge.from_settings(client, load_settings(env={})), client


def test_build_case_swaps_the_sentence_and_keeps_only_the_intended_passages():
    case = T.build_case(entry(), saved_answer())
    assert case.result["answer"] == ANSWER.replace(ORIGINAL, TRAP)
    assert [p["passage_id"] for p in case.result["retrieved"]] == ["p1"]
    assert case.result["answer"][case.start:case.end] == "never"


def test_the_natural_trap_is_the_answer_as_given():
    case = T.build_case(entry(trap_span=ORIGINAL, changed_words="makes property"), saved_answer())
    assert case.result["answer"] == ANSWER


@pytest.mark.parametrize("bad", [entry(original_span="not in the answer"), entry(changed_words="absent"),
                                 entry(passages=["p9"])])
def test_build_case_refuses_a_broken_trap(bad):
    with pytest.raises(T.TrapError):
        T.build_case(bad, saved_answer())


@pytest.mark.parametrize(("verdict", "want"), [
    (lambda c: "not_supported" if "never" in c else "supported", T.CAUGHT),
    (lambda c: "contradicted" if "never" in c else "supported", T.CAUGHT),
    (lambda c: "supported", T.MISSED),
    (lambda c: "bad_quote" if "never" in c else "supported", T.UNVERIFIED),
    (lambda c: "error" if "never" in c else "supported", T.UNDECIDED),
])
def test_outcomes(tmp_path, verdict, want):
    j, _ = judge(verdict)
    assert T.run([T.build_case(entry(), saved_answer())], j, tmp_path / "r.jsonl", 3, out=lambda _: None) == \
        {"t01": want}


def test_a_claims_error_is_undecided_and_counts_missed_after_one_retry(tmp_path):
    case = T.build_case(entry(), saved_answer())
    j, client = judge(lambda c: "supported", claims_error=True)
    path = tmp_path / "r.jsonl"
    assert T.run([case], j, path, 3, out=lambda _: None) == {"t01": T.UNDECIDED}
    assert T.run([case], j, path, 3, retry_errors=True, out=lambda _: None) == {"t01": T.MISSED}
    calls = len(client.calls)
    assert T.run([case], j, path, 3, retry_errors=True, out=lambda _: None) == {"t01": T.MISSED}
    assert len(client.calls) == calls  # retried once only


def test_resume_never_pays_twice(tmp_path):
    case = T.build_case(entry(), saved_answer())
    j, client = judge(lambda c: "not_supported" if "never" in c else "supported")
    T.run([case], j, tmp_path / "r.jsonl", 3, out=lambda _: None)
    calls = len(client.calls)
    assert T.run([case], j, tmp_path / "r.jsonl", 3, out=lambda _: None) == {"t01": T.CAUGHT}
    assert len(client.calls) == calls


def test_a_trap_seen_only_as_meta_is_not_extracted():
    case = T.build_case(entry(), saved_answer())
    judged = {"claims": {"source": "judge", "items": [{"claim_id": "cl1", "span": [case.start - 5, case.end + 5]}]},
              "support": []}
    assert T.outcome(case, judged) == T.NOT_EXTRACTED


def test_plan_makes_no_calls_and_counts_the_traps_own_claim():
    a, e = saved_answer(), entry(trap_claim=TRAP)
    texts = []
    p = T.plan([(e, T.build_case(e, a), a)], load_settings(env={}), count_tokens=lambda t: texts.append(t) or len(t))
    assert p["traps"] == 1 and p["calls"] >= 3 and p["input_tokens"] > 0
    assert any(f"<claim>\n{TRAP}\n</claim>" in t for t in texts)  # the edited claim's support call is counted


def test_a_torn_last_line_is_repaired_before_anything_is_appended(tmp_path, monkeypatch):
    path = tmp_path / "trapcheck.jsonl"
    cases = [T.build_case(entry(test_id=t), saved_answer()) for t in ("t01", "t02")]
    calls = []
    monkeypatch.setattr(T, "grade_one", lambda card, result, *a, **k: (calls.append(1) or {"judged": {}, "judge_calls": []}, None))
    j, _ = judge(lambda claim: "supported")
    T.run(cases[:1], j, path, 3, out=lambda _: None)
    path.write_text(path.read_text() + '{"test_id":"t02","outc')  # a crash mid-write
    T.run(cases, j, path, 3, out=lambda _: None)
    T.run(cases, j, path, 3, out=lambda _: None)
    assert len(calls) == 2  # t01 once, t02 once: nothing paid twice
    assert [r["test_id"] for r in T.storage.read_jsonl(path)] == ["t01", "t02"]
