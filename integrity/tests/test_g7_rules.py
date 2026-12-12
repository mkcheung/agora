"""F0 rules for G7: single-quote quotations, unbracketed scripture references, voice blocks, the name a
question must use (HC9), and ambiguous surnames. Each is off unless an author setting turns it on, so the
G1-G6 verdicts don't move (test_builder_real_corpus checks that on the real corpus)."""

import pytest

from integrity.builder import card_validation as cv
from integrity.builder import checks
from integrity.builder import eligibility as E
from integrity.builder.build import BuildError, resolve_authors
from integrity.builder.drafter import DraftCard, DraftKeyPoint, render
from integrity.common import textnorm
from integrity.common.llm import Prompt
from integrity.common.schema import Anchor, Card, KeyPoint
from integrity.common.settings import load_settings
from integrity.quiz.preflight import ambiguous_authors, author_hits, select_cards
from integrity.tests.builder_helpers import mkpara, prose

GOOD = prose(1)


def settings_with(**authors):
    return load_settings({"authors": authors})


def reasons(p, s):
    return E.evaluate([p], s)[0].reasons


# --- single quotes ---

def test_single_quoted_ranges_skip_apostrophes_and_run_on_when_unclosed():
    text = "She said ‘the men’s rule is not God’s law,’ and then ‘it goes on"
    (a, b), (c, d) = E.single_quoted_ranges(text)
    assert text[a:b] == "‘the men’s rule is not God’s law,’"
    assert text[c:d] == "‘it goes on" and d == len(text)
    assert E.single_quoted_ranges("No quotation, only the slaves’ cabins.") == []


def test_quoted_ranges_ignore_single_quotes_unless_asked():
    text = "He wrote “a ‘nested’ phrase” and ‘a single one.’"
    assert E.quoted_ranges(text) == [(9, 28)]
    assert E.quoted_ranges(text, single_quotes=True) == [(9, 28), (33, len(text))]


def test_single_quotes_count_toward_el_quoted_only_for_flagged_authors():
    text = GOOD[:200] + " ‘" + GOOD[200:] + "’"
    s = settings_with(**{"Sarah Grimké": {"single_quotes_are_quotations": True}})
    assert "EL-quoted" in reasons(mkpara(text, author="Sarah Grimké"), s)
    assert "EL-quoted" not in reasons(mkpara(text, author="John Locke"), s)
    assert "EL-quote-led" in reasons(mkpara("‘" + GOOD, author="Sarah Grimké"), s)
    assert "EL-quote-led" not in reasons(mkpara("‘" + GOOD, author="John Locke"), s)


def test_hc10_sees_single_quotes_in_both_validators():
    text = GOOD[:300] + " ‘" + GOOD[300:700] + "’ " + GOOD[700:]
    author = "Sarah Grimké"
    s = settings_with(**{author: {"single_quotes_are_quotations": True, "quoted_text_is_other_speaker": True}})
    p = mkpara(text, author=author, work="W", work_id="w", block_id="w:1")
    inside = " ".join(text[320:600].split()[1:12])
    outside = " ".join(text[:250].split()[1:12])
    draft = DraftCard(status="ok", question=f"What does {author} say?", key_points=[
        DraftKeyPoint(statement="s", quote=inside, speaker="author_sincere"),
        DraftKeyPoint(statement="s", quote=outside, speaker="author_sincere")])
    a = [f for f in checks.run_hard_checks(draft, p, s).failures if f.check == "HC10"]
    kps = []
    for i, q in enumerate((inside, outside), 1):
        sp = textnorm.find_span(q, text)
        kps.append(KeyPoint(id=f"kp{i}", statement="s", quote=text[sp[0]:sp[1]], span=list(sp), chunk_ids=["w:1:c0"]))
    card = Card(card_id="c", question=f"What does {author} say?", key_points=kps,
                anchor=Anchor(author=author, work="W", work_id="w", block_id="w:1", locator="L", text=text,
                              chunks=[{"passage_id": "w:1:c0", "text": text}]))
    b = [f for f in cv.validate_card(card, s.author_rules(author)) if f.check == "HC10"]
    assert [f.detail[:3] for f in a] == [f.detail[:3] for f in b] == ["kp1"]


# --- scripture references without brackets ---

def test_unbracketed_bible_refs_count_only_for_flagged_authors():
    text = GOOD + " See Gen. 9: 6, Ex. 21: 15 and Eph. 5: 23."
    s = settings_with(**{"Sarah Grimké": {"unbracketed_bible_refs": True}})
    assert "EL-bible" in reasons(mkpara(text, author="Sarah Grimké"), s)
    assert "EL-bible" not in reasons(mkpara(text, author="Thomas Hobbes"), s)
    assert len(E.UNBRACKETED_BIBLE_RE.findall("(Gen. 9: 6) and 1 John iii. 15")) == 1  # bracketed ones stay BIBLE_RE's


# --- voice ---

def test_voice_blocks_are_never_anchors():
    s = load_settings()
    p = mkpara(GOOD)
    assert reasons(p, s) == []
    p.meta["voice"] = "quotation"
    assert reasons(p, s) == ["EL-voice"]
    assert E.normalize_reason("voice") == "EL-voice"


# --- the name a question must contain ---

def test_question_name_replaces_the_surname_in_hc9():
    s = settings_with(**{"Harriet Taylor Mill": {"question_name": "Harriet Taylor Mill"}})
    rules = s.author_rules("Harriet Taylor Mill")
    assert not checks.surname_in("What does Mill say of women's votes?", "Harriet Taylor Mill", rules["question_name"])
    assert checks.surname_in("What does Harriet Taylor Mill say?", "Harriet Taylor Mill", rules["question_name"])
    assert checks.surname_in("What does Mill say?", "John Stuart Mill")  # unchanged without the setting
    assert checks.hc9_detail("John Stuart Mill", load_settings().author_rules("John Stuart Mill")) == \
        "question does not contain the author's surname (Mill)"


@pytest.mark.parametrize("question, fails", [("What does Mill argue here?", True),
                                             ("What does Harriet Taylor Mill argue here?", False)])
def test_hc9_question_name_agrees_in_both_validators(question, fails):
    author = "Harriet Taylor Mill"
    s = settings_with(**{author: {"question_name": author}})
    text = GOOD * 2
    p = mkpara(text, author=author, work="W", work_id="w", block_id="w:1")
    quotes = [" ".join(text.split()[2:12]), " ".join(text.split()[40:50])]
    draft = DraftCard(status="ok", question=question,
                      key_points=[DraftKeyPoint(statement="s", quote=q, speaker="author_sincere") for q in quotes])
    a = any(f.check == "HC9" for f in checks.run_hard_checks(draft, p, s).failures)
    kps = []
    for i, q in enumerate(quotes, 1):
        sp = textnorm.find_span(q, text)
        kps.append(KeyPoint(id=f"kp{i}", statement="s", quote=text[sp[0]:sp[1]], span=list(sp), chunk_ids=["w:1:c0"]))
    card = Card(card_id="c", question=question, key_points=kps,
                anchor=Anchor(author=author, work="W", work_id="w", block_id="w:1", locator="L", text=text,
                              chunks=[{"passage_id": "w:1:c0", "text": text}]))
    b = any(f.check == "HC9" for f in cv.validate_card(card, s.author_rules(author)))
    assert a == b == fails


def test_drafter_gets_the_question_name():
    s = settings_with(**{"Harriet Taylor Mill": {"question_name": "Harriet Taylor Mill"}})
    prompt = Prompt(name="t", text="Name {question_name}; author {author}.", sha256="x")
    system, _ = render("passage", mkpara(GOOD, author="Harriet Taylor Mill"), s, prompt)
    assert system == "Name Harriet Taylor Mill; author Harriet Taylor Mill."
    system, _ = render("passage", mkpara(GOOD, author="John Locke"), s, prompt)
    assert system == "Name John Locke; author John Locke."


# --- ambiguous surnames ---

class FakeCorpus:
    def authors(self):
        return ["John Stuart Mill", "Harriet Taylor Mill", "Thomas Hobbes"]


def test_build_refuses_an_ambiguous_surname():
    corpus = FakeCorpus()
    with pytest.raises(BuildError, match="could mean"):
        resolve_authors(["Mill"], corpus)
    assert resolve_authors(["Taylor Mill"], corpus) == ["Harriet Taylor Mill"]
    assert resolve_authors(["john stuart mill", "Hobbes"], corpus) == ["John Stuart Mill", "Thomas Hobbes"]
    with pytest.raises(BuildError, match="unknown author"):
        resolve_authors(["Stuart"], corpus)


def _card(cid, author):
    return Card(card_id=cid, question=f"What does {author} say?", key_points=[],
                anchor=Anchor(author=author, work="W", work_id="w", block_id=f"w:{cid}", locator="L", text="t",
                              chunks=[{"passage_id": "p", "text": "t"}]))


class FakeSheet:
    def __init__(self, *authors):
        self.cards = [_card(f"c{i}", a) for i, a in enumerate(authors)]


def test_quiz_author_filter_names_whole_words_and_flags_ambiguity():
    both = FakeSheet("John Stuart Mill", "Harriet Taylor Mill", "Adam Smith")
    assert ambiguous_authors(both, ["Mill"]) == {"Mill": ["Harriet Taylor Mill", "John Stuart Mill"]}
    assert ambiguous_authors(both, ["Harriet Taylor Mill", "Smith"]) == {}
    assert [c.anchor.author for c in select_cards(both, ["stuart"], None)] == ["John Stuart Mill"]  # old substring use
    assert author_hits("Taylor Mill", {"John Stuart Mill", "Harriet Taylor Mill"}) == ["Harriet Taylor Mill"]
    only_jsm = FakeSheet("John Stuart Mill", "Adam Smith")
    assert ambiguous_authors(only_jsm, ["Mill"]) == {}
    assert [c.anchor.author for c in select_cards(only_jsm, ["Mill"], None)] == ["John Stuart Mill"]


def test_settings_defaults_and_validation():
    rules = load_settings().author_rules("John Locke")
    assert rules["single_quotes_are_quotations"] is False and rules["unbracketed_bible_refs"] is False
    assert rules["question_name"] is None
    from integrity.common.settings import ConfigError
    with pytest.raises(ConfigError):
        settings_with(**{"John Locke": {"single_quote": True}})
