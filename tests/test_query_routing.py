"""Deterministic routing behavior; these tests make no model-quality claim."""
import ast
from copy import deepcopy
from pathlib import Path

import pytest

from query_routing import normalize_g9_routes
from scripts.classifier_check import G9_CHECKS


ROOT = Path(__file__).resolve().parents[1]
# Read the declared type without importing the executable graph/API clients.
_tree = ast.parse((ROOT / 'philosophy_query.py').read_text())
AUTHORS = tuple(next(
    ast.literal_eval(node.value.slice)
    for node in _tree.body if isinstance(node, ast.Assign)
    and any(isinstance(target, ast.Name) and target.id == 'Author' for target in node.targets)
))


def decision(authors=(), outside=(), **extra):
    return dict(is_philosophical=True, is_translation_job=False,
                authors=list(authors), other_thinkers=list(outside),
                work_to_translate=[], sections_to_translate=[],
                reason='Original topic', retries=0, **extra)


def normalize(question, raw):
    return normalize_g9_routes(question, raw, corpus_authors=AUTHORS)


@pytest.mark.parametrize('message,raw', [
    # Minimal routing fields copied from the three stopped provider receipts.
    ("What does Cato's Letters say about liberty?", decision()),
    ('How did Webster answer Brutus?', decision(['Noah Webster', 'Pelatiah Webster'], ['Brutus'])),
    ('Did Hamilton write the Caesar letters?', decision(['New York Caesar'], ['Alexander Hamilton'])),
])
def test_actual_saved_provider_failure_is_repaired(message, raw):
    fixed = normalize(message, raw)
    if "Cato's Letters" in message:
        assert fixed['authors'] == [] and fixed['other_thinkers'] == ["Cato's Letters"]
    elif 'Webster' in message:
        assert set(fixed['authors']) == {'Noah Webster', 'Pelatiah Webster'}
        assert fixed['other_thinkers'] == []
    else:
        assert set(fixed['authors']) == {'New York Caesar', 'Alexander Hamilton'}
        assert fixed['other_thinkers'] == []


BAD_ROUTES = [
    ([], ['Agrippa']), (['New York Cato'], []), (['New York Caesar'], []),
    (['Abraham Yates Jr.'], []), (['Luther Martin'], []),
    (['Abraham Yates Jr.'], []), (['Noah Webster'], ['Brutus']),
    (['New York Caesar'], ['Alexander Hamilton']), (['James Madison'], ['Anti-Federalists']),
    (['Maryland Landholder'], []), (['Pelatiah Webster'], ['Brutus']),
    (['Melancton Smith'], []),
]


@pytest.mark.parametrize('row,bad', list(zip(G9_CHECKS, BAD_ROUTES)))
def test_all_twelve_public_contracts_repair_confusable_routes(row, bad):
    message, kind, expected, other = row
    raw = decision(*bad)
    fixed = normalize(message, raw)
    assert fixed['is_philosophical']
    assert fixed['is_translation_job'] == (kind == 'read')
    if kind == 'q':
        assert set(fixed['authors']) == expected
    elif kind == 'none':
        assert fixed['authors'] == []
    else:
        assert fixed['work_to_translate'] == expected
    assert fixed['other_thinkers'] == ([other] if other else [])
    if message == 'Read Landholder X':
        assert fixed['sections_to_translate'] == ['Letter X']


@pytest.mark.parametrize('question,expected', [
    ('How did Noah Webster answer Brutus?', {'Noah Webster'}),
    ('How did Pelatiah Webster refute Brutus?', {'Pelatiah Webster'}),
    ('What does The Weakness of Brutus Exposed say?', {'Pelatiah Webster'}),
    ('How did Webster respond to Brutus?', {'Noah Webster', 'Pelatiah Webster'}),
])
def test_named_webster_and_reply_title_take_precedence(question, expected):
    fixed = normalize(question, decision(['Noah Webster', 'Pelatiah Webster'], ['Brutus']))
    assert set(fixed['authors']) == expected and fixed['other_thinkers'] == []


@pytest.mark.parametrize('question', [
    "How did Webster answer Brutus, and what did Brutus argue about courts?",
    "Compare Webster and Brutus on courts",
    "Compare Webster's response with Brutus's own argument",
    "How did Webster answer Brutus and explain Brutus's view?",
    "Compare Webster's response to Brutus with Brutus's original argument",
    "Explain Brutus's view and how Webster answered him",
    "Compare Webster's reply to Brutus with the arguments of Brutus",
])
def test_brutus_own_views_are_not_erased(question):
    fixed = normalize(question, decision(['Noah Webster'], ['Brutus', 'Plato']))
    assert set(fixed['authors']) == {'Noah Webster', 'Pelatiah Webster'}
    assert fixed['other_thinkers'] == ['Brutus', 'Plato']


def test_reply_target_rule_does_not_erase_other_external_or_named_corpus_author():
    fixed = normalize('Compare Hobbes with how Pelatiah Webster answered Brutus and Plato',
                      decision(['Noah Webster', 'Pelatiah Webster', 'Thomas Hobbes'], ['Brutus', 'Plato']))
    assert set(fixed['authors']) == {'Thomas Hobbes', 'Pelatiah Webster'}
    assert fixed['other_thinkers'] == ['Plato']


@pytest.mark.parametrize('question', [
    "Compare Cato’s Letters with Locke on liberty",
    "What do John Locke and Cato's Letters say about liberty?",
])
def test_external_work_preserves_named_corpus_writer(question):
    fixed = normalize(question, decision(['New York Cato'], ['Plato']))
    assert fixed['authors'] == ['John Locke']
    assert fixed['other_thinkers'] == ['Plato', "Cato's Letters"]


def test_distinct_cato_work_and_new_york_cato_both_explicit_are_retained():
    fixed = normalize("Compare New York Cato and Cato's Letters", decision(['New York Cato']))
    assert fixed['authors'] == ['New York Cato'] and fixed['other_thinkers'] == ["Cato's Letters"]


def test_hamilton_search_target_never_asserts_he_wrote_caesar():
    raw = decision(['New York Caesar'], ['Alexander Hamilton', 'Plato'])
    raw['reason'] = 'Hamilton wrote Caesar.'
    fixed = normalize('Were the Caesar letters written by Hamilton? Compare with Locke.', raw)
    assert set(fixed['authors']) == {'New York Caesar', 'Alexander Hamilton', 'John Locke'}
    assert fixed['other_thinkers'] == ['Plato']
    assert 'disputed authorship' in fixed['reason'] and fixed['reason'] != raw['reason']


@pytest.mark.parametrize('question,wrong,outside', [
    ('Marcus Vipsanius Agrippa on the republic', 'James Winthrop', 'Marcus Vipsanius Agrippa'),
    ('Herod Agrippa on religion', 'James Winthrop', 'Herod Agrippa'),
    ('Julius Caesar on government', 'New York Caesar', 'Julius Caesar'),
    ('Philip Sidney on liberty', 'Abraham Yates Jr.', 'Philip Sidney'),
    ('Martin Luther King on conscience', 'Luther Martin', 'Martin Luther King Jr.'),
])
def test_namesakes_do_not_become_ratification_writers(question, wrong, outside):
    fixed = normalize(question, decision([wrong]))
    assert not fixed['authors'] and outside in fixed['other_thinkers']


@pytest.mark.parametrize('question', ["Read Cato's Letters", 'Please translate Brutus',
                                      "Could you read Brutus's writings?"])
def test_unavailable_read_does_not_substitute_or_route_to_web(question):
    raw = decision(['New York Cato'] if 'Cato' in question else ['Pelatiah Webster'], ['Brutus'])
    raw['work_to_translate'] = ['The Weakness of Brutus Exposed']
    fixed = normalize(question, raw)
    assert fixed['is_translation_job'] and not fixed['work_to_translate']
    assert not fixed['sections_to_translate'] and not fixed['authors'] and not fixed['other_thinkers']


@pytest.mark.parametrize('question', [
    'Read New York Cato III', "Read Webster's reply to Brutus", 'Translate The Weakness of Brutus Exposed',
    'Explain Leviathan', 'Read Locke', 'Translate Federalist No. 10',
    'What did Sir William Hamilton say about logic?', 'What did John Smith say?',
    'How did Daniel Webster respond to Calhoun?', 'What did Luther Martin argue about the Senate?',
    'How did James Iredell answer Mason?', 'What do the Grimké sisters argue?',
])
def test_unrelated_existing_decisions_are_unchanged(question):
    raw = decision(['Thomas Hobbes'], ['Plato'])
    assert normalize(question, raw) == raw


def test_denied_scope_is_never_promoted_and_input_is_not_mutated():
    raw = decision(['New York Cato'])
    raw['is_philosophical'] = False
    before = deepcopy(raw)
    fixed = normalize("Write code about Cato's Letters", raw)
    assert fixed == before and fixed is not raw
    fixed['authors'].append('John Locke')
    assert raw == before


def test_normal_correction_does_not_mutate_lists_or_extra_fields():
    raw = decision(['New York Cato'])
    raw['extra'] = {'nested': ['keep']}
    before = deepcopy(raw)
    fixed = normalize("What does Cato's Letters say?", raw)
    assert raw == before and fixed['extra'] == raw['extra']
    fixed['extra']['nested'].append('new')
    assert raw == before


def test_no_unknown_corpus_label_is_invented():
    fixed = normalize_g9_routes('Did Hamilton write the Caesar letters?', decision(), corpus_authors=())
    assert fixed['authors'] == []


@pytest.mark.parametrize('question,external', [
    ('Compare Julius Caesar with Milton Friedman', ['Julius Caesar', 'Milton Friedman']),
    ("Compare Cato's Letters with Henry James", ["Cato's Letters", 'Henry James']),
    ('Compare Julius Caesar with Alice Walker', ['Julius Caesar', 'Alice Walker']),
    ("Compare Cato's Letters with Samuel Adams", ["Cato's Letters", 'Samuel Adams']),
    ("Compare Cato's Letters with William James Smith", ["Cato's Letters", 'William James Smith']),
])
def test_other_namesakes_do_not_gain_a_corpus_surname_match(question, external):
    fixed = normalize(question, decision(outside=external))
    assert fixed['authors'] == [] and fixed['other_thinkers'] == external


@pytest.mark.parametrize('question', [
    'How did Webster and Brutus respond to the Constitution?',
    'Did Webster answer Brutus, and did Brutus agree?',
    'Compare Brutus and Webster on whether kings should answer to the people.',
])
def test_response_verb_elsewhere_does_not_erase_brutus_own_views(question):
    fixed = normalize(question, decision(['Noah Webster'], ['Brutus']))
    assert 'Brutus' in fixed['other_thinkers']


def test_reply_to_brutus_argument_is_still_only_a_reply_request():
    fixed = normalize('How did Webster reply to Brutus’s arguments?',
                      decision(['Pelatiah Webster'], ['Brutus']))
    assert set(fixed['authors']) == {'Noah Webster', 'Pelatiah Webster'}
    assert fixed['other_thinkers'] == []


@pytest.mark.parametrize('question', ['Read The Weakness of Brutus Exposed and Cato\'s Letters',
                                     'Read Landholder X and Brutus', 'Read Leviathan and Brutus'])
def test_unavailable_later_work_does_not_clear_valid_first_work(question):
    raw = decision(['Thomas Hobbes'])
    raw.update(is_translation_job=True, work_to_translate=['Leviathan'])
    assert normalize(question, raw) == raw


@pytest.mark.parametrize('question', ['How did Hamilton answer Brutus?', 'How did Madison criticize Brutus?'])
def test_other_writers_reply_does_not_force_brutus_external(question):
    raw = decision(['Alexander Hamilton'])
    assert normalize(question, raw) == raw


@pytest.mark.parametrize('question', ['What did Agrippa do for Augustus?',
                                     'What did Agrippa believe about Renaissance magic?',
                                     'What did Agrippa say about Roman government?'])
def test_clear_bare_agrippa_namesake_context_does_not_become_winthrop(question):
    raw = decision(outside=['Marcus Vipsanius Agrippa'])
    assert normalize(question, raw) == raw


def test_first_unavailable_brutus_is_not_replaced_by_later_valid_reply():
    raw = decision(['Pelatiah Webster'])
    raw.update(is_translation_job=True, work_to_translate=['The Weakness of Brutus Exposed'])
    fixed = normalize('Read Brutus and The Weakness of Brutus Exposed', raw)
    assert fixed['work_to_translate'] == [] and fixed['is_translation_job']
    assert normalize('Read The Weakness of Brutus Exposed and Brutus', raw) == raw


@pytest.mark.parametrize('question,name', [
    ("Compare Cato’s Letters with Alexander Hamilton Smith", 'Alexander Hamilton Smith'),
    ('Did Lewis Hamilton write the Caesar letters?', 'Lewis Hamilton'),
    ("Compare Cato's Letters with Alice Hobbes", 'Alice Hobbes'),
])
def test_explicit_resolved_namesake_is_not_a_bare_corpus_alias(question, name):
    raw = decision(outside=[name])
    fixed = normalize(question, raw)
    assert fixed['authors'] == [] and name in fixed['other_thinkers']
