"""F0-1 (CORPUS_G7_PLAN.md): a request naming one whole reader section by its label. No model or network."""
import inspect
import re
from pathlib import Path

import pytest
from langchain_core.documents import Document

import translation_requests as tr
from reader import list_sections, load_work, place_notes, prep_cache_for_translation
from translation_requests import SectionResolution, resolve_section_request

REFUSED = ("clarification_needed", "not_found")
REFLECTIONS = "Reflections on the Revolution in France"
KANT = "The Critique of Pure Reason"


def sections_of(title):
    paragraphs = place_notes(load_work(title))
    return paragraphs, list_sections(paragraphs)


def resolve(request, original, title=REFLECTIONS):
    paragraphs, sections = sections_of(title)
    return resolve_section_request(request, paragraphs, sections, original_question=original), sections


def unchanged(request, original, title):
    """F0-1 leaves this request exactly as the numbered rules decide it."""
    paragraphs, sections = sections_of(title)
    before = tr._resolve_numbered(request, paragraphs, sections, original_question=original)
    after = resolve_section_request(request, paragraphs, sections, original_question=original)
    return after == before and after.status in REFUSED


def heads_others(section, sections):
    names = {section.label, section.label.split(": ", 1)[0]}
    return any(other.label.startswith(tuple(f"{name}," for name in names)) for other in sections if other is not section)


def spellings(title):
    """The catalogue title and each short name of the work, each also without a leading The, A or An."""
    names = [title, *tr._SHORT_NAMES.get(title, ())]
    return list(dict.fromkeys(names + [re.sub(r"^(?:the|a|an)\s+", "", name, flags=re.I) for name in names]))


@pytest.mark.usefixtures("require_epubs")
def test_a_label_copied_whole_opens_its_own_section_and_nothing_else_changes():
    """Labels that use the numbered rules' words were refused when copied: Burke's paragraph ranges,
    chapter titles such as 'OF THE BEGINNING OF POLITICAL SOCIETIES' or 'Idea of this Book', and Kant's
    chapters under divisions the rules can't number. A label that heads other sections stays refused.
    The work's short names (F0-1a) open and refuse exactly the same labels as its catalogue title."""
    accepted = containers = 0
    for title in prep_cache_for_translation():
        from parsers import G8_TITLES, G9_TITLES
        if title in G8_TITLES.values() or title in G9_TITLES.values():
            continue  # G8/G9 have their own printed-unit and full-label coverage.
        paragraphs, sections = sections_of(title)
        author = next(d.metadata["author"] for d in paragraphs if d.metadata.get("author"))
        for section in sections:
            asked = [(section.label, f"Translate {section.label} of {title}", True),
                     (section.label, f"Please translate {section.label} from {title} by {author}", False),
                     (section.label, f"Please translate {section.label} of {author}’s {title}", False),
                     (section.label, (f"Could you translate {section.label} of "
                                      f"{' '.join(author.split()[-2:])}'s {title}?"), False),
                     ("", f"Translate {section.label} of {title}", False)]
            for name in spellings(title)[1:]:
                asked += [(section.label, f"Translate {section.label} of {name}", False),
                          (section.label, f"Please translate {section.label} from {name} by {author}", False),
                          (section.label, f"Could you translate {section.label} of {author.split()[-1]}'s {name}?", False),
                          (section.label, f"Translate {section.label} of {author}’s {name}", False)]
            for request, question, counted in asked:
                before = tr._resolve_numbered(request, paragraphs, sections, original_question=question)
                after = resolve_section_request(request, paragraphs, sections, original_question=question)
                reconsidered = (request and before.status == "clarification_needed"
                                and before.reason in tr._LABEL_REFUSALS)
                if reconsidered and not heads_others(section, sections):
                    assert after == SectionResolution("matched", (section.id,)), (title, section.label, question, after)
                    accepted += counted
                else:
                    containers += counted and bool(reconsidered)
                    assert after == before, (title, section.label, question)
    assert (accepted, containers) == (65 + 61, 3)  # 48 in G1-G6, 17 in The Spirit of Laws, 61 in the G7 works; three of Kant's divisions


@pytest.mark.usefixtures("require_epubs")
@pytest.mark.parametrize("request_text", ["Paragraphs 41–80", "paragraphs 41-80", "  “PARAGRAPHS 41 - 80”. "])
def test_case_spacing_dashes_and_quotes_do_not_matter(request_text):
    result, sections = resolve(request_text, f"Translate paragraphs 41-80 of {REFLECTIONS}")
    assert result.status == "matched" and [s.label for s in sections if s.id in result.section_ids] == ["Paragraphs 41–80"]


@pytest.mark.usefixtures("require_epubs")
@pytest.mark.parametrize("question", [
    f"Translate the first two sentences of paragraphs 41–80 of {REFLECTIONS}",
    f"Translate paragraphs 41–80 of {REFLECTIONS} without the notes",
    f"Translate paragraphs 41–80 and Chapter 2 of {REFLECTIONS}",
    f"Translate paragraphs 41–80 and 81–120 of {REFLECTIONS}",
    f"Translate paragraphs 41–80, the part about the Queen, of {REFLECTIONS}",
    f"Translate paragraphs 41–80 of Burke's {REFLECTIONS} and Paine's reply",
    f"Translate all of {REFLECTIONS} from Paragraphs 41-80",
    f"Translate it all from paragraphs 41–80 of {REFLECTIONS}",
    f"Translate the whole of paragraphs 41–80 of {REFLECTIONS}",
    f"Translate paragraphs 41–800 of {REFLECTIONS}",
    f"Translate the opening of {REFLECTIONS}",
    f"Translate {REFLECTIONS}",
    None,
])
def test_anything_more_or_less_in_the_question_keeps_the_refusal(question):
    """The classifier may drop words, or name the label on its own: the reader's question decides."""
    result, _ = resolve("Paragraphs 41–80", question)
    assert result.status in REFUSED


@pytest.mark.usefixtures("require_epubs")
@pytest.mark.parametrize("question", [
    f"Translate paragraphs 41–80 of Edmund Burke's {REFLECTIONS}",
    f"Translate paragraphs 41–80 of Burke’s {REFLECTIONS}, I accept the cost",
    f"Please translate paragraphs 41–80 of {REFLECTIONS} by Edmund Burke into modern English",
    f"Translate paragraphs 41–80 from Burke’s {REFLECTIONS}",
])
def test_the_author_may_be_named_in_full_or_by_surname_possessive_or_not(question):
    result, sections = resolve("Paragraphs 41–80", question)
    assert result.status == "matched" and [s.label for s in sections if s.id in result.section_ids] == ["Paragraphs 41–80"]


@pytest.mark.usefixtures("require_epubs")
@pytest.mark.parametrize("request_text, question, title", [
    ("Chapter 1", "Translate Chapter 1 and 3 of Utilitarianism", "Utilitarianism"),
    ("Chapter 1", "Translate Chapter 1.2 of Utilitarianism", "Utilitarianism"),
    ("Book I, Chapter 1", "Translate Book I, Chapter 1 and 2 of The Spirit of Laws", "The Spirit of Laws"),
    ("Book III, Chapter 1", "Translate Book III, Chapter 10 of The Spirit of Laws", "The Spirit of Laws"),
])
def test_a_second_portion_or_a_conflict_is_never_reconsidered(request_text, question, title):
    """Only the three refusals a whole label can answer are reconsidered: never a second portion, a
    malformed number, or a classified section that conflicts with the question."""
    assert unchanged(request_text, question, title)


@pytest.mark.usefixtures("require_epubs")
def test_a_numbered_reference_left_in_the_question_keeps_the_refusal():
    """The classifier may drop the enclosing book: Kant's general Introduction is not 'the Introduction of Book I'."""
    assert unchanged("Introduction", f"Translate the Introduction of Book I of {KANT}", KANT)


@pytest.mark.usefixtures("require_epubs")
def test_a_label_that_heads_other_sections_is_not_taken_for_its_preamble():
    for label in ("Transcendental Analytic, Book I", "Transcendental Analytic, Book II", "Transcendental Dialectic, Book II"):
        assert unchanged(label, f"Translate {label} of {KANT}", KANT), label
    chapter = "Transcendental Analytic, Book II, Chapter 1: Of the Schematism at of the Pure Conceptions of the Understanding"
    result, sections = resolve(chapter, f"Translate {chapter} of {KANT}", KANT)
    assert result.status == "matched" and [s.label for s in sections if s.id in result.section_ids] == [chapter]


@pytest.mark.usefixtures("require_epubs")
def test_a_range_that_is_not_one_whole_section_is_still_refused():
    for request in ("Paragraphs 41–79", "Paragraphs 41", "paragraph 41"):
        result, _ = resolve(request, f"Translate {request.lower()} of {REFLECTIONS}")
        assert result.status in REFUSED, request


def test_a_label_two_sections_share_is_not_guessed():
    def doc(n, heading):
        return Document(page_content=f"Text {n}.", metadata={
            "work": "A Work", "author": "An Author", "content_type": "prose", "block_id": f"b{n}",
            "paragraph": n, "locator": f"paragraph {n}", "heading": heading})
    sections = [SimpleSection("s1", "Paragraphs 1–2: Of the end of government"),
                SimpleSection("s2", "Paragraphs 1–2: Of the end of laws")]
    docs = [doc(1, None), doc(2, None)]
    assert tr._whole_section_named("Paragraphs 1–2", docs, sections, "Translate paragraphs 1–2 of A Work") is None
    assert tr._whole_section_named("Paragraphs 1–2: Of the end of laws", docs, sections,
                                   "Translate Paragraphs 1–2: Of the end of laws of A Work") == SectionResolution("matched", ("s2",))


def test_the_refusals_reconsidered_are_still_the_ones_the_rules_give():
    """If the numbered rules' wording changes, F0-1 must be told, or it silently stops applying."""
    source = inspect.getsource(tr._references) + inspect.getsource(tr._select)
    assert all(reason in source for reason in tr._LABEL_REFUSALS)


class SimpleSection:
    def __init__(self, id, label):
        self.id, self.label = id, label


SPIRIT_LABEL = "Book III, Chapter 11: Reflections on the preceding Chapters."
CRITIQUE_LABEL = "Doctrine of Method, Chapter 1: The Discipline of Pure Reason"


@pytest.mark.usefixtures("require_epubs")
@pytest.mark.parametrize("title, label, question", [
    ("The Spirit of Laws", "Book V, Chapter 1", "Translate Book V, Chapter 1 of The Spirit of the Laws"),
    ("The Spirit of Laws", SPIRIT_LABEL, f"Translate {SPIRIT_LABEL} of The Spirit of the Laws"),
    ("The Spirit of Laws", SPIRIT_LABEL, f"Please translate {SPIRIT_LABEL} of Montesquieu’s De l'esprit des lois"),
    ("The Critique of Pure Reason", CRITIQUE_LABEL, f"Translate {CRITIQUE_LABEL} of Kant's Critique of Pure Reason"),
    ("The Critique of Pure Reason", CRITIQUE_LABEL, f"Translate {CRITIQUE_LABEL} of Critique of Pure Reason by Immanuel Kant"),
    ("The Social Contract", "Book I, Chapter 1: SUBJECT OF THE FIRST BOOK",
     "Translate Book I, Chapter 1: SUBJECT OF THE FIRST BOOK of Rousseau's Du contrat social"),
    ("An Inquiry into the Nature and Causes of the Wealth of Nations", "Book I, Chapter 6: OF THE COMPONENT PART OF THE PRICE OF COMMODITIES.",
     "Translate Book I, Chapter 6: OF THE COMPONENT PART OF THE PRICE OF COMMODITIES. of The Wealth of Nations"),
    ("Fundamental Principles of the Metaphysic of Morals",
     "First Section: TRANSITION FROM THE COMMON RATIONAL KNOWLEDGE OF MORALITY TO THE PHILOSOPHICAL",
     "Translate First Section: TRANSITION FROM THE COMMON RATIONAL KNOWLEDGE OF MORALITY TO THE PHILOSOPHICAL of the Groundwork"),
])
def test_a_work_may_be_named_by_a_short_name(title, label, question):
    result, sections = resolve(label, question, title)
    assert result.status == "matched" and [s.label for s in sections if s.id in result.section_ids][0].startswith(label.split(":")[0])


@pytest.mark.usefixtures("require_epubs")
def test_another_works_short_name_keeps_the_refusal():
    """Only the requested work's own names are removed: every name in the table, asked of any other work."""
    for title, label in (("The Spirit of Laws", SPIRIT_LABEL), ("The Critique of Pure Reason", CRITIQUE_LABEL),
                         (REFLECTIONS, "Paragraphs 41–80")):
        for other, names in tr._SHORT_NAMES.items():
            if other == title:
                continue
            for name in names:
                assert unchanged(label, f"Translate {label} of {name}", title), (title, name)


@pytest.mark.usefixtures("require_epubs")
@pytest.mark.parametrize("template", [
    "Translate {label} of {name} and Chapter 2",
    "Translate {label} and 81–120 of {name}",
    "Translate {label} of {name} without the notes",
    "Translate the first two sentences of {label} of {name}",
    "Translate all of {name} from {label}",
    "Translate the whole of {label} of {name}",
    "Translate {label} of {name} and Paine's reply",
    "Translate {label} of {name}, the part about the Queen",
])
def test_a_short_name_plus_any_extra_scope_keeps_the_refusal(template):
    for title, label in (("The Spirit of Laws", SPIRIT_LABEL), ("The Critique of Pure Reason", CRITIQUE_LABEL)):
        for name in spellings(title):
            assert unchanged(label, template.format(label=label, name=name), title), (title, name, template)


@pytest.mark.usefixtures("require_epubs")
def test_a_short_name_beside_a_conflicting_section_is_decided_as_before():
    assert unchanged("Book III, Chapter 1", "Translate Book III, Chapter 10 of The Spirit of the Laws", "The Spirit of Laws")
    assert unchanged("Book I, Chapter 1", "Translate Book I, Chapter 1 and 2 of De l'esprit des lois", "The Spirit of Laws")


PROMPT = (Path(__file__).resolve().parent.parent / "system_prompts" / "classify_request.md").read_text(encoding="utf-8")


def test_every_short_name_is_listed_beside_its_work_in_the_classifier_prompt():
    """The table is picked by hand from the parentheses in classify_request.md; it isn't read from there at run time."""
    lines = [line for line in PROMPT.splitlines() if line.strip().startswith("- ")]
    for title, names in tr._SHORT_NAMES.items():
        line = [line for line in lines if f": {title}" in line]
        assert len(line) == 1, title
        parenthetical = line[0].split(f": {title}", 1)[1].casefold()
        assert parenthetical.lstrip().startswith("("), title
        for name in names:
            assert name.casefold() in parenthetical, (title, name)


@pytest.mark.usefixtures("require_epubs")
def test_every_table_title_is_a_catalogue_title():
    assert set(tr._SHORT_NAMES) <= set(prep_cache_for_translation())


def test_no_short_name_holds_a_scope_word_or_a_number():
    """A name is taken out of the question whole; if it held "all" or "from" it could hide a wider request."""
    scope = {"all", "whole", "entire", "complete", "from", "paragraph", "paragraphs"}
    for title, names in tr._SHORT_NAMES.items():
        for name in names:
            assert not set(re.findall(r"\w+", name.casefold())) & scope, (title, name)
            assert not (tr._FINE_SCOPE.search(name) or tr._OMISSION.search(name) or tr._REFERENCE.search(name)
                        or tr._FIRST_CHAPTER.search(name) or re.search(r"\d", name)), (title, name)
    assert set(re.findall(r"\w+", "all of the laws")) & scope  # the check can fail


@pytest.mark.usefixtures("require_epubs")
@pytest.mark.parametrize("title, label, question", [
    ("On the Duty of Civil Disobedience", "Paragraphs 1–24: Government, conscience and unjust laws",
     "Translate Paragraphs 1–24: Government, conscience and unjust laws of Civil Disobedience"),
    ("On the Duty of Civil Disobedience", "Paragraphs 1–24", "Translate Paragraphs 1–24 of Civil Disobedience"),
    ("On the Duty of Civil Disobedience", "Paragraphs 1–24", "Please translate Paragraphs 1–24 of Thoreau's Resistance to Civil Government"),
    ("An Essay on the Slavery and Commerce of the Human Species, Particularly the African",
     "Part II, Chapter 3: Liberty a natural right.-That of government adventitious.-Government, its nature.-Its end",
     "Translate Part II, Chapter 3: Liberty a natural right.-That of government adventitious.-Government, its nature.-Its end of Clarkson's Essay on Slavery"),
    ("Enfranchisement of Women", "Paragraphs 1–40", "Translate Paragraphs 1–40 of Harriet Taylor Mill's The Enfranchisement of Women"),
    ("Enfranchisement of Women", "Paragraphs 1–40", "Translate Paragraphs 1–40 of Mill's Enfranchisement of Women"),
    ("Right and Wrong: The Scientific Ground of Their Distinction", "Paragraphs 1–40", "Translate Paragraphs 1–40 of Clifford's Right and Wrong"),
    ("On the Scientific Basis of Morals", "Opening, paragraphs 1–8",
     "Translate Opening, paragraphs 1–8 of The Scientific Basis of Morals"),
    ("The Dilemma of Determinism", "Paragraphs 1–40", "Translate Paragraphs 1–40 of Dilemma of Determinism"),
    ("Areopagitica", "Paragraphs 1–7", "Translate Paragraphs 1–7 of Milton's A Speech for the Liberty of Unlicensed Printing"),
])
def test_a_g7_work_may_be_named_by_a_short_name(title, label, question):
    result, sections = resolve(label, question, title)
    assert result.status == "matched" and [s.label for s in sections if s.id in result.section_ids][0].startswith(label), question
    assert tr._resolve_numbered(label, *sections_of(title), original_question=question).status != "matched"


@pytest.mark.usefixtures("require_epubs")
def test_a_g7_short_name_keeps_the_refusal_for_another_work_and_for_extra_scope():
    thoreau = "On the Duty of Civil Disobedience"
    label = "Paragraphs 1–24"
    for question in ("Translate Paragraphs 1–24 of Walker's Appeal", "Translate Paragraphs 1–24 of Right and Wrong",
                     "Translate Paragraphs 1–24 of Civil Disobedience and Chapter 2",
                     "Translate all of Civil Disobedience from Paragraphs 1–24",
                     "Translate the whole of Paragraphs 1–24 of Civil Disobedience"):
        assert unchanged(label, question, thoreau), question
    assert unchanged("Paragraphs 1–40", "Translate Paragraphs 1–40 of Civil Disobedience", "Enfranchisement of Women")


@pytest.mark.usefixtures("require_epubs")
def test_walkers_appeal_is_a_name_but_appeal_alone_is_not():
    """'Walker's Appeal' is listed, so 'David Walker's Appeal' reads as it too; a bare 'Appeal' is not a name."""
    title, author = "Appeal to the Coloured Citizens of the World", "David Walker"
    for text, named in (("translate walker's appeal", True), ("translate david walker’s appeal", True),
                        ("translate appeal to the colored citizens of the world", True),
                        ("translate the appeal", False), ("translate appeal", False)):
        assert any(p.search(text) for p in tr._work_names(title, {author})) == named, text
    equiano = "The Interesting Narrative of the Life of Olaudah Equiano, or Gustavus Vassa, the African"
    assert any(p.search("translate olaudah equiano's narrative") for p in tr._work_names(equiano, {"Olaudah Equiano"}))
