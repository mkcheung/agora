"""G7: Clifford's four essays; the Preface and six essays of James's Will to Believe collection.
Bury's History of Freedom of Thought moved to G9."""
import re
from pathlib import Path

import pytest

from parsers import CLIFFORD_RUN_INS, parse_epub

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.usefixtures("require_epubs")


def parse(source, profile):
    return parse_epub(ROOT / f'{source}-images-3.epub', profile)


def body(docs):
    return [d for d in docs if d.metadata['content_type'] != 'note']


def notes(docs):
    return [d for d in docs if d.metadata['content_type'] == 'note']


@pytest.mark.parametrize('source, profile, n_blocks, n_notes', [
    ('pg50189', 'clifford', 228, 6), ('pg26659', 'james', 397, 40)])
def test_g7_block_counts(source, profile, n_blocks, n_notes):
    """Pinned on the EPUBs of 2026-12-09: a regenerated Gutenberg file fails here first."""
    ds = parse(source, profile)
    assert (len(ds), len(notes(ds))) == (n_blocks, n_notes)


@pytest.mark.parametrize('source, profile', [('pg50189', 'clifford'), ('pg26659', 'james')])
def test_g7_locators_are_unique_and_free_of_note_marks(source, profile):
    ds = parse(source, profile)
    pairs = [(d.metadata['work'], d.metadata['locator']) for d in ds]
    assert len(set(pairs)) == len(pairs)
    assert not any(re.search(r'\[\d*\]|↑', d.page_content) for d in ds)  # note references, page numbers, backlinks


def test_clifford_four_essays_and_the_parts_of_the_ethics_of_belief():
    ds = parse('pg50189', 'clifford')
    assert {d.metadata['author'] for d in ds} == {'William Kingdon Clifford'}
    assert [w for w in dict.fromkeys(d.metadata['work'] for d in ds)] == [
        'On the Scientific Basis of Morals', 'Right and Wrong: The Scientific Ground of Their Distinction',
        'The Ethics of Belief', 'The Ethics of Religion']
    belief = [d for d in ds if d.metadata['work'] == 'The Ethics of Belief']
    assert list(dict.fromkeys(d.metadata['part'] for d in belief)) == list(CLIFFORD_RUN_INS[-3:])
    assert belief[0].page_content.startswith('I. The Duty of Inquiry.—A shipowner')
    assert any(d.page_content == 'To sum up: it is wrong always, everywhere and for any one, to believe '
               'anything upon insufficient evidence.' for d in belief)
    assert belief[-1].page_content.endswith('there it is worse than presumption to believe.')
    text = ' '.join(d.page_content for d in ds)
    assert not re.search(r'HUMBOLDT|Price, 15|VITALIZED|SOHMER|HENRY GEORGE|Sunday Lecture Society', text)
    # Notes 3 (Merivale, three paragraphs) and 4 (Finlay) mark the same paragraph; every
    # paragraph of note 3 must follow it, including the two with no number or link.
    same_mark = [n for n in notes(ds) if n.metadata['reference_block_id'] == notes(ds)[1].metadata['reference_block_id']]
    assert [n.page_content[:12] for n in same_mark] == ['Compare thes', '‘Much candor', '‘Even at Rom', 'Finlay, ‘Gre']


def test_james_preface_and_six_essays():
    ds = parse('pg26659', 'james')
    assert {d.metadata['author'] for d in ds} == {'William James'}
    works = list(dict.fromkeys(d.metadata['work'] for d in ds))
    assert works == ['The Will to Believe, and Other Essays in Popular Philosophy', 'The Will to Believe',
                     'Is Life Worth Living?', 'The Sentiment of Rationality', 'Reflex Action and Theism',
                     'The Dilemma of Determinism', 'The Moral Philosopher and the Moral Life']
    assert body(ds)[0].metadata['locator'] == 'Preface, paragraph 1 (edition-specific)'
    will = body([d for d in ds if d.metadata['work'] == 'The Will to Believe'])
    assert list(dict.fromkeys(d.metadata.get('part') for d in will)) == [None] + [
        f'Section {n}' for n in ('I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X')]
    firsts = {}
    for d in body(ds):
        firsts.setdefault(d.metadata['work'], d.metadata['locator'])
    assert list(firsts.values()) == ['Preface, paragraph 1 (edition-specific)'] + ['paragraph 1 (edition-specific)'] * 6
    assert sum(d.page_content.count('Clifford') for d in ds) == 13  # every reference in the seven works is kept
    text = ' '.join(d.page_content for d in ds)
    assert "Clifford's veto, 8" not in text and 'ABSOLUTISM, 12, 30.' not in text  # contents and index
    assert not any(n.page_content.startswith('[') for n in notes(ds))
    verse = [d for d in ds if d.metadata['content_type'] == 'verse']
    assert len(verse) == 33  # quoted poems, none by James
    assert all(d.metadata['voice'] == 'quotation' and d.metadata['locator'].startswith('Quoted in ') for d in verse)
    # The four essays outside G7 (history, Hegel, psychical research) are not selected.
    assert not any(d.metadata['work_id'].endswith(('great_men', 'importance_of_individuals', 'some_hegelisms',
                                                   'psychical_research')) for d in ds)


def test_untitled_openings_are_named_as_a_span_of_paragraphs():
    """Paragraphs before an essay's first numbered division form one reading section, named for all of them."""
    from reader import list_sections, load_work, place_notes
    firsts = {title: list_sections(place_notes(load_work(title)))[0].label for title in (
        'Is Life Worth Living?', 'On the Scientific Basis of Morals', 'The Moral Philosopher and the Moral Life',
        'The Will to Believe')}
    assert firsts == {'Is Life Worth Living?': 'Opening, paragraphs 1–3',
                      'On the Scientific Basis of Morals': 'Opening, paragraphs 1–8',
                      'The Moral Philosopher and the Moral Life': 'Opening, paragraphs 1–3',
                      'The Will to Believe': 'Opening, paragraphs 1–2'}
