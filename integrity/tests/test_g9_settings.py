"""G9 cards keep probable attribution out of questions and flag reported views."""
import pytest

from integrity.builder.attribution import cue_phrases
from integrity.builder.card_validation import validate_card
from integrity.builder.drafter import render
from integrity.common.settings import load_settings
from integrity.tests.builder_helpers import mkpara, prose
from integrity.tests.builder_review_helpers import make_real_card


PEN_NAMES = {
    "James Winthrop": "Agrippa",
    "James Sullivan": "Cassius",
    "Oliver Ellsworth": "Landholder",
    "Melancton Smith": "Plebeian",
}


@pytest.mark.parametrize("author,pen_name", PEN_NAMES.items())
def test_probable_authors_are_drafted_and_reviewed_under_the_pen_name(author, pen_name):
    settings = load_settings()
    system, _ = render("passage", mkpara(prose(9), author=author), settings)
    assert f"It names the author as {pen_name}." in system
    card = make_real_card("27").model_copy(deep=True)
    card.anchor.author = author
    card.question = f"What does {pen_name} argue about ownership?"
    assert not any(f.check == "HC9" for f in validate_card(card, settings.author_rules(author)))
    card.question = f"What does {author} argue about ownership?"
    assert any(f.check == "HC9" for f in validate_card(card, settings.author_rules(author)))


@pytest.mark.parametrize("author", [
    "Abraham Yates Jr.", "Noah Webster", "Pelatiah Webster", "Luther Martin",
    "James Wilson", "William Williams", "Mercy Otis Warren", "Samuel Chase",
])
def test_ambiguous_surnames_require_the_full_name(author):
    rules = load_settings().author_rules(author)
    card = make_real_card("27").model_copy(deep=True)
    card.anchor.author = author
    card.question = f"What does {author} argue about ownership?"
    assert not any(f.check == "HC9" for f in validate_card(card, rules))
    card.question = f"What does {author.split()[-1]} argue about ownership?"
    assert any(f.check == "HC9" for f in validate_card(card, rules))


def test_g9_quoted_opponent_rules_and_name_cues():
    settings = load_settings()
    for author in ("Elbridge Gerry", "Luther Martin", "James Iredell", "Abraham Yates Jr.",
                   "Oliver Ellsworth", "Melancton Smith", "James Sullivan"):
        assert settings.author_rules(author)["quoted_text_is_other_speaker"] is True
    assert cue_phrases("The Landholder and Mr. Martin answer.", "Elbridge Gerry") == ["Landholder", "Mr. Martin"]
    assert cue_phrases("The Landholder objects.", "Luther Martin") == ["Landholder"]
    assert cue_phrases("Mason makes an objection.", "James Iredell") == ["Mason"]
    assert cue_phrases("Brutus has objected.", "Pelatiah Webster") == ["Brutus"]
    assert not cue_phrases("Landholder and Mason answer Brutus.", "Noah Webster")


def test_g9_only_disputed_and_unknown_work_denials_are_appended():
    entries = load_settings().eligibility.denylist
    assert entries[0].work_id == "pg7370:main"
    assert [(e.work_id, e.locator_regex) for e in entries[-4:]] == [
        ("pg31891:maryland_landholder", "^"), ("pg31891:cato", "^"),
        ("pg31891:caesar", "^"), ("pg47110:federal_farmer", "^"),
    ]
    assert not any(e.work_id in {"pg31891:agrippa", "pg31891:cassius", "pg31891:landholder",
                                "pg31891:caution", "pg31891:plain_dealer", "pg47110:plebeian"}
                   for e in entries)
