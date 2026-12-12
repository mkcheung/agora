"""Offline tests for scripts/replay_retrieval.py: the anchor rule and the lost/gained summary. No API calls."""
from langchain_core.documents import Document

from scripts import replay_retrieval as rr

OLD, NEW = "epub-v1-old", "epub-v1-new"
TEXT = "The first sentence of the anchor paragraph. The second sentence, which holds no key point."
SECOND = "The second sentence, which holds no key point."
CARD = {"card_id": "c-1", "anchor": {"block_id": "b1", "corpus_version": OLD, "text": TEXT},
        "key_points": [{"quote": "The first sentence of the anchor paragraph"}]}


def chunk(text, version, block="b1"):
    return Document(page_content=text, metadata={"block_id": block, "corpus_version": version})


def test_the_quiz_rule_trusts_the_block_id_only_in_the_anchor_namespace():
    assert rr.anchor_rank([chunk(SECOND, OLD)], CARD) == 1
    assert rr.anchor_rank([chunk(SECOND, NEW)], CARD) is None  # identical text, another namespace
    assert rr.anchor_rank([chunk(SECOND, NEW)], CARD, same_text=True) == 1


def test_same_text_ignores_spacing_but_not_changed_words_or_another_block():
    assert rr.anchor_rank([chunk("The second  sentence ,which holds no key point.", NEW)], CARD, same_text=True) == 1
    assert rr.anchor_rank([chunk("The second sentence, which holds a key point.", NEW)], CARD, same_text=True) is None
    assert rr.anchor_rank([chunk(SECOND, NEW, block="b2")], CARD, same_text=True) is None


def test_a_key_point_quote_finds_the_card_in_any_namespace_and_block():
    hit = chunk("Quoted elsewhere: The first sentence of the anchor paragraph.", NEW, block="b9")
    assert rr.anchor_rank([chunk("Unrelated.", NEW, block="b9"), hit], CARD) == 2


def row(card_id, old, new, old_same, new_same):
    r = {"card_id": card_id}
    for route in ("all", "author"):
        r.update({f"old_{route}": old, f"new_{route}": new, f"old_{route}_same_text": old_same,
                  f"new_{route}_same_text": new_same, f"new_{route}_new_books": 0})
    return r


def test_summary_counts_a_card_lost_only_by_the_version_rule_apart():
    text = rr.summary([row("c-version", 1, None, 1, 1), row("c-lost", 2, None, 2, None), row("c-kept", 1, 1, 1, 1)])
    for line in text.splitlines():
        assert "found 3/3 -> 1/3 (quiz rule)" in line
        assert "lost ['c-lost']" in line and "lost to the quiz's version rule only ['c-version']" in line
