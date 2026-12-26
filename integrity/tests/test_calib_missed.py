"""Judge calibration: finding the sentences the judge never support-checked."""

import pytest

from integrity.quiz.calib import missed
from integrity.tests.calib_helpers import answer


def test_sentences_split_on_ends_but_not_on_abbreviations():
    text = "First claim (Smith, Vol. 2, p. 4). Second claim! Is it third?\nA heading\nLast one"
    got = [text[s:e] for s, e in missed.sentences(text)]
    assert got == ["First claim (Smith, Vol. 2, p. 4).", "Second claim!", "Is it third?", "A heading\n", "Last one"]
    listed = "He names:\n1. No government at first.\n2. A weak constitution."
    assert [listed[s:e].strip() for s, e in missed.sentences(listed)] == [
        "He names:", "1. No government at first.", "2. A weak constitution."]


def judged_answer(text, claims, support):
    a = answer("c1", text=text)
    a.judged.update(claims={"items": claims}, support=support)
    return a


def test_only_sentences_no_checked_claim_overlaps_are_unchecked():
    text = "Checked sentence. Meta sentence. Errored sentence. Plain sentence."
    claims = [{"claim_id": "cl1", "span": [0, 17]}, {"claim_id": "cl2", "span": [18, 32]},
              {"claim_id": "cl3", "span": [33, 50]}]
    support = [{"claim_id": "cl1", "status": "ok"}, {"claim_id": "cl3", "status": "judge_error"}]  # cl2 was meta
    a = judged_answer(text, claims, support)
    assert [s for _, s in missed.unchecked(a)] == ["Meta sentence.", "Errored sentence.", "Plain sentence."]


def test_choose_takes_either_taggers_substantive_and_is_seeded():
    owner = {f"s{k}": "framing" for k in range(20)} | {"s1": "substantive"}
    reviewer = {f"s{k}": ("substantive" if k % 2 else "framing") for k in range(20)}
    every = set(owner)
    chosen = missed.choose(owner, reviewer, "seed", every)
    assert len(chosen) == 10 and set(chosen) <= {f"s{k}" for k in range(1, 20, 2)}
    assert chosen == missed.choose(owner, reviewer, "seed", every)
    assert missed.choose({"a": "framing"}, {"a": "framing"}, "seed", {"a"}) == []
    assert "s1" not in missed.choose(owner, reviewer, "seed", every - {"s1"})  # no passage left to show it with


@pytest.mark.parametrize(("owner", "reviewer"), [({"a": "framing"}, {"b": "framing"}),
                                                  ({"a": "framing"}, {"a": "Substantive"})])
def test_choose_refuses_different_sentence_sets_or_unknown_tags(owner, reviewer):
    with pytest.raises(ValueError):
        missed.choose(owner, reviewer, "seed", {"a", "b"})


def test_a_missed_item_shows_the_retrieved_passages_but_never_a_test_items():
    a = answer("c1", text="x")
    a.result["retrieved"] = [{"passage_id": "p1:c0", "text": "one"}, {"passage_id": "p2:c0", "text": "two"}]
    e = missed.missed_entry(a, "r1/c1#0", "A sentence.", frozenset())
    assert e["display"]["passages"] == ["one", "two"] and e["display"]["long"]
    shown = missed.missed_entry(a, "r1/c1#0", "A sentence.", frozenset({"b:p2"}))["display"]
    assert shown["passages"] == ["one"] and not shown["long"]
