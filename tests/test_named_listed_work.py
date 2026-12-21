"""The deterministic read-request fallback: a plain read request naming a listed work by its exact title.

No model calls. A missed fill leaves today's honest "choose a work"; a wrong fill opens a book the reader
did not ask for, so every false positive an adversarial review found is kept here.
"""
import pytest
from test_query_routing import AUTHORS, decision

import query_routing
from query_routing import listed_works, named_listed_work, normalize_g9_routes

ROW2 = "Translate chapter 10, Life in Baltimore, of Frederick Douglass's My Bondage and My Freedom"


def read_request(**fields):
    """What the classifier returned in the misses: a read request with no work."""
    raw = decision()
    raw['is_translation_job'] = True
    raw.update(fields)
    return raw


def read(question, **fields):
    return normalize_g9_routes(question, read_request(**fields), corpus_authors=AUTHORS)


def test_the_listed_works_parse_and_every_author_is_declared():
    works = listed_works()
    assert len(works) == len({title for _, title in works}) > 80
    assert ('Frederick Douglass', 'My Bondage and My Freedom') in works
    for author_line, _ in works:
        assert any(name in author_line for name in AUTHORS), author_line


@pytest.mark.parametrize('sections', [['chapter 10, Life in Baltimore'], []])
def test_the_spot_check_miss_is_repaired(sections):
    fixed = read(ROW2, sections_to_translate=sections,
                 reason="... which is not one of the works that can be read here.")
    assert fixed['work_to_translate'] == ['My Bondage and My Freedom']
    assert fixed['authors'] == ['Frederick Douglass']
    assert fixed['sections_to_translate'] == sections  # untouched: the section rules re-read the message
    assert fixed['is_translation_job'] is True
    assert 'My Bondage and My Freedom' in fixed['reason']


@pytest.mark.parametrize('question,title', [
    (ROW2, 'My Bondage and My Freedom'),
    ('Read the third chapter of My Bondage and My Freedom by Frederick Douglass', 'My Bondage and My Freedom'),
    ('translate frederick douglass’s my bondage and my freedom, chapter 3', 'My Bondage and My Freedom'),
    ("Please translate Frederick Douglass's My Bondage and My Freedom into modern English.", 'My Bondage and My Freedom'),
    ("Read Thomas Paine's Rights of Man", 'Rights of Man'),
    ('Read the Rights of Man by Thomas Paine', 'Rights of Man'),
    ('Translate The Age of Reason by Thomas Paine', 'The Age of Reason'),
    ("Read William James's The Will to Believe", 'The Will to Believe'),
    ("Read William James's The Will to Believe, and Other Essays in Popular Philosophy",
     'The Will to Believe, and Other Essays in Popular Philosophy'),
    ('Translate Letter III of The Letters of Luther Martin by Luther Martin', 'The Letters of Luther Martin'),
    ("Translate chapters 13 to 15 of Thomas Hobbes's Leviathan", 'Leviathan'),
    ("Translate Thomas Hobbes's Leviathan, chapter xiii", 'Leviathan'),
    ("Translate Thomas Paine's Rights of Man, part ii", 'Rights of Man'),
    ("Read the last chapter of Thomas Paine's The Age of Reason", 'The Age of Reason'),
    ("Translate chapter 2, Bramhall on Hobbes, of Thomas Hobbes's Leviathan", 'Leviathan'),  # a title is just words
    # surname or no author: the whole-message match, not the author, keeps out titles inside other requests
    ('Translate My Bondage and My Freedom', 'My Bondage and My Freedom'),
    ("Translate Douglass's My Bondage and My Freedom, chapter 10", 'My Bondage and My Freedom'),
    ("Translate Douglass' My Bondage and My Freedom", 'My Bondage and My Freedom'),
    ('Please translate chapter 10, Life in Baltimore, of My Bondage and My Freedom into modern English',
     'My Bondage and My Freedom'),
    ('Translate Letter III of The Letters of Luther Martin', 'The Letters of Luther Martin'),
    ("Translate Mill's Enfranchisement of Women", 'Enfranchisement of Women'),
    ('Read The Will to Believe', 'The Will to Believe'),
    ("Translate Webster's The Weakness of Brutus Exposed", 'The Weakness of Brutus Exposed'),
    ("Read Montesquieu's The Spirit of Laws", 'The Spirit of Laws'),
    ("Read Yates's The Letters of Sydney", 'The Letters of Sydney'),
])
def test_a_plain_read_request_with_title_and_author_is_filled(question, title):
    assert read(question)['work_to_translate'] == [title]


FALSE_POSITIVES = [  # found by the adversarial review of the first version; each must stay unfilled
    "Translate Mary Wollstonecraft's reply to Edmund Burke's Reflections on the Revolution in France",
    "Translate William James's reply to William Kingdon Clifford's The Ethics of Belief",
    "Translate Horace Greeley's reply to Abraham Lincoln's Letter to Horace Greeley",
    "Translate Richard Watson's Apology for the Bible, a reply to Thomas Paine's The Age of Reason",
    "Translate Stephen Douglas's response to Abraham Lincoln's The House Divided Speech",
    "Translate John Bramhall's The Catching of Leviathan, his attack on Thomas Hobbes",
    "Translate W. H. Mallock's Is Life Worth Living?, the book William James answered",
    "Translate Jean-Jacques Rousseau's Geneva Manuscript of The Social Contract",
    "Translate the preliminary version of The Emancipation Proclamation by Abraham Lincoln",
    "Translate An Additional Number of Letters of the Federal Farmer to the Republican",
    "Translate John Stuart Mill's essay on Bentham from Utilitarianism, Liberty and Representative Government",
    "Translate The United States Constitution's Fourteenth Amendment, beyond what the Federal Convention of 1787 wrote",
    "Translate The First Inaugural Address by Thomas Jefferson, which Abraham Lincoln admired",
    "Translate Is Life Worth Living? by William James Sidis",
    "Read John Trenchard's Cato's Letters, which New York Cato echoed in The Letters of Cato to the Citizens of New York",
    "Read the Anti-Federalist Brutus, answered by Pelatiah Webster in The Weakness of Brutus Exposed",
]


FALSE_POSITIVES_2 = [  # found by the second adversarial review; each must stay unfilled
    "Translate Thomas Paine's Rights of Man, no, the age of reason",
    "Translate Thomas Paine's Rights of Man, actually no, common sense",
    "Read Thomas Paine's Rights of Man, oh no, the age of reason",
    "Read Immanuel Kant's The Critique of Pure Reason, no, the critique of practical reason",
    "Read Frederick Douglass's My Bondage and My Freedom, no, the narrative of the life of frederick douglass",
    "Read John Locke's Second Treatise of Government, no, first",
    "Read Jean-Jacques Rousseau's The Social Contract, no, emile",
    "Read Abraham Lincoln's The First Inaugural Address, no, jefferson",
    "Read Edmund Burke's Reflections on the Revolution in France, no, the reply by thomas paine",
    "Translate the chapter no, the age of reason, of Thomas Paine's Rights of Man",
    "Read Thomas Paine's Rights of Man, chapter 1, not this book",
    "Read John Locke's Second Treatise of Government, chapter 1, but from the first treatise instead",
    "Read Frederick Douglass's My Bondage and My Freedom, chapter 1, the same chapter in the narrative",
    "Read Abraham Lincoln's The Second Inaugural Address, chapter i, i mean the first inaugural",
    "Translate Thomas Hobbes's Leviathan, chapter 13, in the latin edition",
    "Read William James's The Will to Believe, the other essays",
    "Read William James's The Will to Believe, the whole volume",
    "Read William James's The Will to Believe essays",
    "Read William James's The Will to Believe volume",
    "Read Thomas Hobbes's Leviathan, chapter vivid",
    # its "plausible" list, now refused too
    "Read the unpublished preface of Abraham Lincoln's The Gettysburg Address",
    "Read the lost chapters of Thomas Paine's The Age of Reason",
    "Read Thomas Paine's Rights of Man, part ii, and common sense",
    # a section title before "of" that rejects or redirects the request
    "Translate chapter 1, not this one, of Thomas Paine's Rights of Man",
    "Translate chapter 2, the other edition, of Thomas Hobbes's Leviathan",
]


@pytest.mark.parametrize('question', FALSE_POSITIVES + FALSE_POSITIVES_2 + [
    'Read Frederick Douglass',                                   # author without a title
    "Translate Frederick Douglass's Narrative of the Life of Frederick Douglass",   # unavailable work
    "Read Henry James's The Will to Believe",                    # a namesake, not the work's author
    "Translate Stephen Douglas's My Bondage and My Freedom",     # Douglas is not Douglass
    "Translate Noah Webster's The Weakness of Brutus Exposed",   # the other Webster
    "Translate Douglas's My Bondage and My Freedom",             # a misspelt surname is left to the model
    'Translate Rights of Man by Edmund Burke',                   # an author who did not write it
    'Translate the Declaration of the Rights of Man, which Thomas Paine defended',
    "Translate Thomas Paine's Rights of Man and of the Citizen",
    "Read Thomas Paine's Rights of Man and The Age of Reason",   # two works
    "Read Thomas Paine's Common Sense",                          # an unlisted work by a listed author
    "Translate Edmund Burke's Reflections on the Revolution in France by Thomas Paine",  # wrong author slot
])
def test_anything_but_a_plain_read_request_is_left_as_the_model_returned_it(question):
    assert named_listed_work(question, AUTHORS) is None
    assert read(question)['work_to_translate'] == []


FALSE_POSITIVES_3 = [  # found by the third adversarial review (optional author); each must stay unfilled
    'Read the preface of The Will to Believe',          # only the volume has a preface
    'Read the tenth chapter of The Will to Believe',
    "Read William James's The Will to Believe, chapter 3",
    'Read the First Inaugural Address',                 # Jefferson's or Washington's as well
    'Read The Second Inaugural Address',
    'Read the letters of Caesar',                       # the Roman, or the New York Caesar
    'Read The Letters of Cassius',
    'Read the letters of Agrippa',
    'Read Is Life Worth Living?',                       # Mallock's book has the same title
    'Read a letter of caution',
    'Read the letters of a countryman',
    'Read Speech on the Federal Constitution',
    'Read Letter on the Federal Constitution',
    'Read Leviathan, chapter mix',                      # "mix" and "di" are words, not chapter numbers
    'Translate Rights of Man, number di',
]


@pytest.mark.parametrize('question', FALSE_POSITIVES_3)
def test_third_review_cases_are_left_to_the_model(question):
    assert named_listed_work(question, AUTHORS) is None


@pytest.mark.parametrize('question,title', [
    ("Read Abraham Lincoln's The First Inaugural Address", 'The First Inaugural Address'),
    ('Read Is Life Worth Living? by William James', 'Is Life Worth Living?'),
    ("Read the letters of Caesar by New York Caesar", 'The Letters of Caesar'),
    ("Read William James's The Will to Believe, and Other Essays in Popular Philosophy, the preface",
     'The Will to Believe, and Other Essays in Popular Philosophy'),
    ('Read the preface of The Will to Believe, and Other Essays in Popular Philosophy',
     'The Will to Believe, and Other Essays in Popular Philosophy'),
])
def test_named_authors_and_longer_titles_still_fill(question, title):
    assert named_listed_work(question, AUTHORS)[0] == title


def test_every_needs_author_title_is_listed():
    assert query_routing.NEEDS_AUTHOR <= {title for _, title in listed_works()}


def test_the_reason_does_not_claim_an_author_was_named():
    assert read('Translate My Bondage and My Freedom')['reason'] == \
        'A request to read My Bondage and My Freedom, named by its exact title.'


def test_the_model_authors_survive_when_nothing_is_filled():
    fixed = read(FALSE_POSITIVES[0], authors=['Mary Wollstonecraft'])
    assert fixed['authors'] == ['Mary Wollstonecraft']


def test_a_work_the_model_chose_is_never_replaced():
    fixed = read(ROW2, work_to_translate=['A Discourse on the Origin of Inequality'])
    assert fixed['work_to_translate'] == ['A Discourse on the Origin of Inequality']


QUESTIONS = [  # questions that mention a listed title are never read requests
    "What does Frederick Douglass say in My Bondage and My Freedom about Baltimore?",
    "Why did Thomas Paine write Rights of Man?",
    "Summarize Leviathan, chapter 13",
    "Read Leviathan? Is it worth it?",
    "Is Life Worth Living?",
    "Rights of Man",
]


@pytest.mark.parametrize('question', QUESTIONS)
def test_questions_are_untouched(question):
    raw = decision()  # is_translation_job False, as the model returns for a question
    assert normalize_g9_routes(question, raw, corpus_authors=AUTHORS)['is_translation_job'] is False
    assert named_listed_work(question, AUTHORS) is None


def test_a_plain_read_request_the_model_called_a_question_is_corrected():
    # Saved misses: "The user requests a modern English translation …" with is_translation_job false.
    raw = decision()
    fixed = normalize_g9_routes("Translate Douglass's My Bondage and My Freedom, chapter 10", raw, corpus_authors=AUTHORS)
    assert fixed['is_translation_job'] is True and fixed['work_to_translate'] == ['My Bondage and My Freedom']
    same_writer = decision(['Frederick Douglass'])
    fixed = normalize_g9_routes("Read My Bondage and My Freedom", same_writer, corpus_authors=AUTHORS)
    assert fixed['work_to_translate'] == ['My Bondage and My Freedom']


@pytest.mark.parametrize('raw', [decision(['Thomas Hobbes']), decision(outside=['Plato']),
                                 decision(['Frederick Douglass', 'Thomas Hobbes'])])
def test_a_non_read_decision_naming_another_thinker_is_left_alone(raw):
    assert normalize_g9_routes("Read My Bondage and My Freedom", raw, corpus_authors=AUTHORS) == raw


def test_questions_and_scope_denials_are_untouched():
    question = "What does Frederick Douglass say in My Bondage and My Freedom about Baltimore?"
    assert read(question, is_translation_job=False)['work_to_translate'] == []
    for message in ['Read Harry Potter', 'Translate the Declaration of the Rights of Man, which Thomas Paine defended',
                    *FALSE_POSITIVES, *FALSE_POSITIVES_2, *FALSE_POSITIVES_3]:
        for job in (True, False):
            denied = read_request(is_philosophical=False, is_translation_job=job)
            assert normalize_g9_routes(message, denied, corpus_authors=AUTHORS) == denied, message


def test_a_scope_denial_of_a_plain_read_request_for_a_listed_work_is_corrected():
    # A saved miss: the model called My Bondage and My Freedom unavailable and the request out of scope.
    fixed = read(ROW2, is_philosophical=False, sections_to_translate=['chapter 10, Life in Baltimore'],
                 reason='… which is not one of the works available for modern English reading.')
    assert fixed['is_philosophical'] is True
    assert fixed['work_to_translate'] == ['My Bondage and My Freedom']
    assert fixed['authors'] == ['Frederick Douglass']


def test_the_decision_passed_in_is_not_changed():
    raw = read_request()
    before = dict(raw)
    normalize_g9_routes(ROW2, raw, corpus_authors=AUTHORS)
    assert raw == before


def test_a_missing_list_fails_loudly(monkeypatch, tmp_path):
    empty = tmp_path / 'classify_request.md'
    empty.write_text('Only these works can be read.\nheader\n\nno list here\n', encoding='utf-8')
    monkeypatch.setattr(query_routing, 'PROMPT', empty)
    query_routing.listed_works.cache_clear()
    try:
        with pytest.raises(ValueError, match='No readable works listed'):
            named_listed_work(ROW2, AUTHORS)
    finally:
        query_routing.listed_works.cache_clear()
