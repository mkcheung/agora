"""G7 settings: the per-author rules in integrity.toml, the name cues, and the v2 drafter prompts."""

import re
import unicodedata

from integrity.builder.attribution import NAME_CUES, cue_phrases
from integrity.builder.drafter import DRAFTER_PROMPTS, prompt_for, render
from integrity.common.settings import load_settings
from integrity.tests.builder_helpers import mkpara, prose

G7_QUOTING = ["Frederick Douglass", "Olaudah Equiano", "David Walker", "Thomas Clarkson", "Sarah Grimké",
              "Margaret Fuller", "Harriet Taylor Mill", "William Kingdon Clifford", "William James"]


def test_g7_author_rules():
    s = load_settings()
    for author in G7_QUOTING:
        assert s.author_rules(author)["quoted_text_is_other_speaker"] is True, author
    assert {a for a in G7_QUOTING if s.author_rules(a)["single_quotes_are_quotations"]} == {
        "Sarah Grimké", "William Kingdon Clifford"}
    assert {a for a in G7_QUOTING if s.author_rules(a)["unbracketed_bible_refs"]} == {"Sarah Grimké"}
    assert s.author_rules("Harriet Taylor Mill")["question_name"] == "Harriet Taylor Mill"
    assert s.author_rules("William James")["question_name"] == "William James"
    assert s.author_rules("John Stuart Mill")["question_name"] is None
    for author in ("John Milton", "Henry David Thoreau"):
        assert s.author_rules(author)["quoted_text_is_other_speaker"] is False


def test_author_names_are_nfc():
    s = load_settings()
    for name in list(s.authors) + list(NAME_CUES):
        assert unicodedata.normalize("NFC", name) == name, name


def test_g7_name_cues_fire():
    assert cue_phrases("Mr. Covey said so, and Auld agreed.", "Frederick Douglass") == ["Covey", "Auld"]
    assert cue_phrases("the Pastoral Letter of the clergy", "Sarah Grimké") == ["Pastoral Letter"]
    assert cue_phrases("Professor Clifford and Huxley", "William James") == ["Clifford", "Huxley"]
    assert cue_phrases("Professor Clifford and Huxley", "John Locke") == []


def test_v2_drafter_prompts_name_the_author_and_date_every_author():
    assert DRAFTER_PROMPTS == {"passage": "drafter_v2", "false_premise": "drafter_false_premise_v2"}
    s = load_settings()
    for kind in DRAFTER_PROMPTS:
        system, user = render(kind, mkpara(prose(1), author="Harriet Taylor Mill"), s)
        assert "It names the author as Harriet Taylor Mill." in system
        assert "Harriet Taylor Mill 1851" in system and "William James 1879-97" in system
        assert not re.search(r"\{[a-z_]+\}", system + user)
        system, _ = render(kind, mkpara(prose(1), author="John Locke"), s)
        assert "It names the author as John Locke." in system
        assert prompt_for(kind).name.endswith("_v2")
