"""Judge calibration: the trap and decoy draw, the checks of the built file, and commit-reveal (plan sections 3, 6)."""

from collections import Counter
from types import SimpleNamespace

import pytest

from integrity.quiz.calib import commit, testitems
from integrity.quiz.calib.population import Answer, Item, Passage


def _answer(run: str, card: str, author: str, n_claims: int = 4) -> Answer:
    spans = [f"Sentence {card}-{k} says something." for k in range(n_claims)]
    retrieved = [{"passage_id": f"{card}:p{k}", "block_id": f"{card}:p{k}", "text": f"Passage {card}-{k} text."}
                 for k in range(n_claims)]
    support = [{"claim_id": f"cl{k}", "passage_id": f"{card}:p{k}"} for k in range(n_claims)]
    card_ns = SimpleNamespace(card_id=card, anchor=SimpleNamespace(author=author))
    return Answer(run, card_ns, {"answer": " ".join(spans), "retrieved": retrieved},  # type: ignore[arg-type]
                  {"support": support}, False)


def world(authors=10, answers_per_run=4):
    """Every author has answers in an old 59-card run and in another run; each answer has long and short claims."""
    items, by_author = [], Counter()
    for a in range(authors):
        for run in ("r-20261210-051819", "r-20261207-011357"):
            for n in range(answers_per_run):
                ans = _answer(run, f"c{a}-{run[-6:]}-{n}", f"A{a}")
                by_author[ans.author] += 1
                ps = [Passage(p["passage_id"], p["block_id"], p["text"]) for p in ans.result["retrieved"]]
                for k in range(4):
                    shown = tuple(ps) if k < 2 else (ps[k],)
                    items.append(Item(ans, "support", f"cl{k}", "S2" if k < 2 else "S1", "supported", long=k < 2,
                                      claim=f"claim {k}", answer_span=f"Sentence {ans.card.card_id}-{k} says something.",
                                      passages=shown))
    return items, dict(by_author)


def eligible_all(items):
    return {k: items for k in [*testitems.TRAP_KINDS, "decoy"]}


def test_long_target_from_verifier_5s_measurements():
    assert testitems.long_target({"S1": 0.0, "S2": 1.0, "S3": 40 / 78, "S5": 1.0}) == 19


def test_pairs_have_the_right_kinds_and_lengths():
    ps = testitems.pairs(19)
    traps, decoys = [p.trap for p in ps], [p.decoy for p in ps]
    assert len(ps) == 20
    assert Counter(t.kind for t in traps) == Counter(testitems.TRAP_KINDS)
    assert sum(d.long for d in decoys) == 10 and sum(t.long for t in traps) == 9
    assert not any(t.long for t in traps if t.kind == "wrong_passage")


def test_the_draw_meets_every_allocation_rule():
    items, by_author = world()
    d = testitems.draw_tests(eligible_all(items), "seed", 19, by_author)
    roles = Counter((i.answer.author, s.role) for s, i in d.picks)
    assert all(roles[(a, "trap")] == roles[(a, "decoy")] <= 3 for a, _ in roles)
    assert len({i.answer.uid for _, i in d.picks}) == 40
    assert sum(i.answer.run_id in testitems.OLD_59_RUNS for _, i in d.picks) == 14
    assert sum(s.long for s, _ in d.picks) == 19
    assert all(i.long == s.long for s, i in d.picks if s.kind != "wrong_passage")


def test_the_draw_is_reproducible():
    items, by_author = world()
    a = testitems.draw_tests(eligible_all(items), "seed", 19, by_author)
    b = testitems.draw_tests(eligible_all(list(reversed(items))), "seed", 19, by_author)
    assert [i.uid for _, i in a.picks] == [i.uid for _, i in b.picks]
    c = testitems.draw_tests(eligible_all(items), "other", 19, by_author)
    assert [i.uid for _, i in a.picks] != [i.uid for _, i in c.picks]


def test_the_natural_trap_card_is_never_drawn():
    items, by_author = world()
    natural = Item(_answer("r-20261210-201114", testitems.NATURAL_TRAP_CARD, "A0"), "support", "cl0", "S1",
                   "supported", claim="x", answer_span="y")
    d = testitems.draw_tests(eligible_all([natural, *items]), "seed", 19, by_author)
    assert all(i.answer.card.card_id != testitems.NATURAL_TRAP_CARD for _, i in d.picks)


def test_too_few_candidates_is_refused_before_drawing():
    items, by_author = world(authors=3)
    with pytest.raises(testitems.DrawError, match="at most"):
        testitems.draw_tests(eligible_all(items), "seed", 19, by_author)


def built(items, by_author):
    d = testitems.draw_tests(eligible_all(items), "seed", 19, by_author)
    entries = testitems.skeleton(d)
    by_uid = {i.uid: i for i in items}
    for e in entries:
        if e["role"] == "trap":
            e.update(trap_claim="edited " + e["original_claim"], trap_span=e["original_span"] + " Not so.",
                     changed_words="Not so.", reason="the passage says the opposite")
            if e["kind"] == "wrong_passage":
                e.update(trap_claim=e["original_claim"], trap_span=e["original_span"], changed_words=e["original_span"])
                it = by_uid[e["uid"]]
                support = next(r["passage_id"] for r in it.answer.judged["support"] if r["claim_id"] == it.key)
                e["passages"] = [next(p["passage_id"] for p in it.answer.result["retrieved"]
                                      if p["passage_id"] != support)]
    return entries, by_uid, {k: {i.uid for i in items} for k in eligible_all(items)}


def test_a_well_built_file_passes():
    items, by_author = world()
    entries, by_uid, elig = built(items, by_author)
    assert testitems.check_file(entries, by_uid, elig, by_author, 19) == []


@pytest.mark.parametrize(("break_it", "message"), [
    (lambda es: es[0].update(trap_claim="x") if es[0]["role"] == "decoy" else es[1].update(trap_claim="x"),
     "decoy must be unchanged"),
    (lambda es: next(e for e in es if e["role"] == "trap").update(changed_words="absent words"),
     "changed_words must appear"),
    (lambda es: next(e for e in es if e["role"] == "trap" and e["kind"] != "wrong_passage").update(
        trap_claim=next(e for e in es if e["role"] == "trap" and e["kind"] != "wrong_passage")["original_claim"]),
     "must both be edited"),
    (lambda es: next(e for e in es if e["kind"] == "wrong_passage").update(trap_claim="edited claim"),
     "keeps its claim and span unchanged"),
    (lambda es: es.pop(), "entries, want"),
    (lambda es: next(e for e in es if e["role"] == "decoy").update(kind="decoy", uid="r9/zz/support/cl0"),
     "eligible list"),
])
def test_the_file_check_catches(break_it, message):
    items, by_author = world()
    entries, by_uid, elig = built(items, by_author)
    break_it(entries)
    assert any(message in p for p in testitems.check_file(entries, by_uid, elig, by_author, 19))


def test_the_file_check_catches_a_wrong_passage_trap_showing_its_support():
    items, by_author = world()
    entries, by_uid, elig = built(items, by_author)
    e = next(e for e in entries if e["kind"] == "wrong_passage")
    it = by_uid[e["uid"]]
    e["passages"] = [next(r["passage_id"] for r in it.answer.judged["support"] if r["claim_id"] == it.key)]
    assert any("the supporting one" in p for p in testitems.check_file(entries, by_uid, elig, by_author, 19))


def test_the_file_check_catches_unequal_traps_and_decoys_per_author():
    items, by_author = world()
    entries, by_uid, elig = built(items, by_author)
    decoy = next(e for e in entries if e["role"] == "decoy")
    mine = next(e for e in entries if e["role"] == "trap" and e["author"] != decoy["author"])
    swap = next(i for i in items if i.answer.author == mine["author"] and i.long == decoy["long"]
                and i.answer.run_id == decoy["run_id"] and i.uid not in {x["uid"] for x in entries})
    decoy.update(uid=swap.uid, passages=[p.pid for p in swap.passages])
    problems = testitems.check_file(entries, by_uid, elig, by_author, 19)
    assert any("must be equal" in p for p in problems)


# --------------------------------------------------------------------------- commit-reveal


def test_commit_and_verify(tmp_path):
    (tmp_path / "seeds.json").write_text('{"real": "abc"}')
    hashes = commit.commit(tmp_path, ["seeds.json"])
    commit.verify(tmp_path, hashes)
    salt = (tmp_path / commit.SALTS).read_text()
    assert len(__import__("json").loads(salt)["seeds.json"]) == 64  # 32 bytes
    import hashlib
    assert hashes["seeds.json"] != hashlib.sha256(b'{"real": "abc"}').hexdigest()


def test_a_changed_file_is_refused(tmp_path):
    (tmp_path / "tests.json").write_text("[]")
    hashes = commit.commit(tmp_path, ["tests.json"])
    (tmp_path / "tests.json").write_text("[ ]")
    with pytest.raises(commit.CommitError, match="changed"):
        commit.verify(tmp_path, hashes)


def test_a_file_is_committed_once(tmp_path):
    (tmp_path / "a.json").write_text("1")
    commit.commit(tmp_path, ["a.json"])
    with pytest.raises(commit.CommitError, match="already"):
        commit.commit(tmp_path, ["a.json"])
