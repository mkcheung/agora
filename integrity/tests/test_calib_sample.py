"""Judge calibration: the seeded draw of real items (plan section 4)."""

from collections import Counter

from integrity.quiz.calib import sample
from integrity.tests.calib_helpers import answer, item


def pool(n_answers=60, authors=10, *, provisional_every=2):
    """Each answer has one item in every group; passages are unique per item."""
    out = []
    for n in range(n_answers):
        a = answer(f"c{n}", f"A{n % authors}", provisional=n % provisional_every == 0)
        for g in sample.ORDER:
            out.append(item(a, f"{g}-{n}", g, passages=(f"p-{g}-{n}",) if g.startswith("S") else ()))
    return out


def test_quotas_and_caps_hold():
    d = sample.draw(pool(), sample.QUOTAS_A, "seed")
    assert Counter(i.group for i in d.items) == Counter(sample.QUOTAS_A)
    assert len({i.answer.uid for i in d.items}) == len(d.items)  # 1 item per answer
    assert max(Counter(i.answer.author for i in d.items).values()) <= sample.AUTHOR_CAP
    assert d.shortfall == {}
    assert len(d.gated) == 40


def test_same_seed_same_draw_and_another_seed_differs():
    p = pool()
    a = [i.uid for i in sample.draw(p, sample.QUOTAS_A, "s1").items]
    assert a == [i.uid for i in sample.draw(list(reversed(p)), sample.QUOTAS_A, "s1").items]
    assert a != [i.uid for i in sample.draw(p, sample.QUOTAS_A, "s2").items]


def test_the_flow_reroutes_instead_of_dead_ending():
    x, y = answer("x", "A"), answer("y", "B")
    items = [item(x, "x-s5", "S5"), item(y, "y-s5", "S5"), item(x, "x-s1", "S1")]
    for seed in ("a", "b", "c", "d"):  # whichever S5 item comes first, both groups fill
        d = sample.draw(items, {"S5": 1, "S1": 1}, seed)
        assert {i.uid for i in d.items} == {"r1/y/support/y-s5", "r1/x/support/x-s1"}, seed
        assert d.shortfall == {}


def test_an_s3_or_s2_shortfall_goes_to_s1():
    items = [it for it in pool() if it.group != "S3" or it.answer.card.card_id in ("c0", "c1")]
    d = sample.draw(items, sample.QUOTAS_A, "seed")
    counts = Counter(i.group for i in d.items)
    assert counts["S3"] == 2 and counts["S1"] == 28 and len(d.gated) == 40
    assert d.shortfall == {"S3": 10}


def test_a_real_shortfall_is_reported_and_falls_on_the_smoke_group_not_the_gated_one():
    items = [it for it in pool(n_answers=20) if it.group in ("S1", "S5")]
    d = sample.draw(items, {"S5": 6, "S1": 18}, "seed")
    assert d.shortfall == {"S5": 4}  # 20 answers, 1 item each: the gated S1 is filled first
    assert len(d.items) == 20 and len(d.gated) == 18


def test_author_cap_binds():
    items = pool(n_answers=60, authors=3)  # 3 authors x 6 = 18 items at most
    d = sample.draw(items, sample.QUOTAS_A, "seed")
    assert len(d.items) == 18
    assert set(Counter(i.answer.author for i in d.items).values()) == {6}


def test_no_passage_twice_within_a_stage():
    a, b, c = answer("a", "A"), answer("b", "B"), answer("c", "C")
    items = [item(a, "a1", "S1", passages=("shared",)), item(b, "b1", "S1", passages=("shared",)),
             item(c, "c1", "S1", passages=("own",))]
    d = sample.draw(items, {"S1": 3}, "seed")  # only 2 can be shown without repeating a passage
    assert len(d.items) == 2 and len(d.dropped_for_clash) == 1 and d.shortfall == {"S1": 1}
    keys = [k for i in d.items for k in i.passage_keys]
    assert len(keys) == len(set(keys))


def test_same_text_in_another_paragraph_id_still_clashes():
    from integrity.quiz.calib.population import Item, Passage
    a, b = answer("a", "A"), answer("b", "B")
    p1, p2 = Passage("old:x:c0", "old:x", "The same words."), Passage("new:y:c0", "new:y", "The  same words.")
    items = [Item(a, "support", "k1", "S1", "supported", passages=(p1,)),
             Item(b, "support", "k2", "S1", "supported", passages=(p2,))]
    assert len(sample.draw(items, {"S1": 2}, "seed").items) == 1


def test_excluded_passages_and_items_are_never_drawn():
    p = pool()
    first = sample.draw(p, sample.QUOTAS_A, "seed")
    banned = frozenset().union(*(i.passage_keys for i in first.items[:5]))
    second = sample.draw(p, sample.QUOTAS_B, "seed", exclude_uids=[i.uid for i in first.items], exclude_keys=banned)
    assert not {i.uid for i in second.items} & {i.uid for i in first.items}
    assert not any(i.passage_keys & banned for i in second.items)
    assert len(second.gated) == 40


def test_gated_groups_take_provisional_answers_and_smoke_groups_leave_them():
    d = sample.draw(pool(n_answers=60, provisional_every=2), sample.QUOTAS_A, "seed")  # 30 provisional answers
    assert sum(i.answer.provisional for i in d.gated) == 30  # every provisional answer went to a gated item
    assert not any(i.answer.provisional for i in d.items if i.group not in sample.GATED_GROUPS)
    assert d.provisional_share == 30 / 40


def test_an_edge_added_twice_is_refused():
    import pytest

    from integrity.quiz.calib.flow import Flow
    f = Flow()
    f.add("a", "b", 1)
    with pytest.raises(ValueError):
        f.add("a", "b", 1)


def test_one_item_per_answer_even_when_an_answer_has_items_in_every_group():
    assert sum(sample.QUOTAS_A.values()) == 57  # Stage A's real items: 40 gated + 6 S5 + 5 COV + 3 PREM + 3 REF
    d = sample.draw(pool(n_answers=50), sample.QUOTAS_A, "seed")
    assert len(d.items) == 50 and len({i.answer.uid for i in d.items}) == 50
    assert len(d.gated) == 40 and d.shortfall == {"COV": 4, "REF": 3}  # the smoke groups come last
