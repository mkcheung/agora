"""G6: Spinoza, Rousseau, Voltaire, Paine, Smith's Theory of Moral Sentiments (1777 text), Beccaria."""
import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup, Tag
from ebooklib import epub

from parsers import SPINOZA_BARE_MARKERS, blocks, inline_text, parse_epub

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.usefixtures("require_epubs")
SPINOZA = ('pg989', 'pg990', 'pg991', 'pg992')


def parse(source, profile):
    return parse_epub(ROOT / f'{source}-images-3.epub', profile)


def body(docs):
    return [d for d in docs if d.metadata['content_type'] != 'note']


def notes(docs):
    return [d for d in docs if d.metadata['content_type'] == 'note']


def source_text(source):
    """Raw text of every block, keyed by (href, position), as the parser numbers them."""
    book, raw = epub.read_epub(str(ROOT / f'{source}-images-3.epub')), {}
    for ident, _ in book.spine:
        item = book.get_item_with_id(ident)
        soup = BeautifulSoup(item.get_content(), 'html.parser')
        for position, (_, element) in enumerate(blocks(soup.body or soup), 1):
            raw[item.file_name, position] = inline_text(element) if isinstance(element, Tag) else str(element)
    return raw


@pytest.mark.parametrize('source, profile, n_blocks, n_notes', [
    ('pg989', 'spinoza', 223, 5), ('pg990', 'spinoza', 241, 20), ('pg991', 'spinoza', 119, 2),
    ('pg992', 'spinoza', 195, 10), ('pg46333', 'rousseau', 846, 66), ('pg49726', 'voltaire', 435, 65),
    ('pg3742', 'paine', 978, 58), ('pg3743', 'paine', 557, 0), ('pg67363', 'tms', 478, 27),
    ('pg58700', 'beccaria', 197, 6)])
def test_g6_block_counts(source, profile, n_blocks, n_notes):
    """Pinned on the EPUBs of 2026-12-09: a regenerated Gutenberg file fails here first."""
    ds = parse(source, profile)
    assert (len(ds), len(notes(ds))) == (n_blocks, n_notes)


def test_g6_locators_are_unique_per_title():
    """Citations name a title and a locator, so the pair must be unique; Spinoza's four files share a title."""
    files = [(s, 'spinoza') for s in SPINOZA] + [('pg46333', 'rousseau'), ('pg49726', 'voltaire'),
             ('pg3742', 'paine'), ('pg3743', 'paine'), ('pg67363', 'tms'), ('pg58700', 'beccaria')]
    pairs = [(d.metadata['work'], d.metadata['locator']) for s, p in files for d in parse(s, p)]
    assert len(set(pairs)) == len(pairs)


def test_spinoza_endnotes_follow_their_markers():
    seen = set()
    for source in SPINOZA:
        ds, raw = parse(source, 'spinoza'), source_text(source)
        by_id = {d.metadata['block_id']: d for d in ds}
        for note in notes(ds):
            number = re.match(r'^\[?Endnote (\d+)', raw[note.metadata['source_href'], note.metadata['source_block']])
            if not number:
                continue  # a note's second paragraph, owned like the paragraph before it
            owner = by_id[note.metadata['reference_block_id']]
            owner_raw = raw[owner.metadata['source_href'], owner.metadata['source_block']]
            marker = f'[Endnote {number[1]}]'
            bare = next((m for m, n in SPINOZA_BARE_MARKERS.items() if n == int(number[1])), None)
            assert marker in owner_raw or (bare and bare in owner_raw), (source, number[1])
            seen.add(int(number[1]))
    assert seen == set(range(1, 34))


def test_spinoza_text_is_free_of_volunteer_numbering():
    for source in SPINOZA:
        ds = parse(source, 'spinoza')
        assert all(d.metadata['work'] == 'A Theologico-Political Treatise' for d in ds)
        for d in ds:
            text = d.page_content
            assert not re.search(r'\[Endno[rt]e|\[\d+:\w+\]', text), d.metadata['locator']
            assert not re.search(r'(?<!\w)\(\d+(?::\d+)?\)\s*[A-Z"“]', text), d.metadata['locator']
    chapters = {d.metadata.get('chapter') for s in SPINOZA for d in body(parse(s, 'spinoza'))}
    assert chapters - {None} == set(range(1, 21))
    # Elwes' own enumerations are text, not sentence numbers.
    assert any('enunciate (1), that wisdom' in d.page_content for d in parse('pg989', 'spinoza'))


def test_rousseau_volume_holds_four_works():
    ds = parse('pg46333', 'rousseau')
    assert {d.metadata['work_id'] for d in ds} == {
        'pg46333:social_contract', 'pg46333:arts_and_sciences', 'pg46333:inequality', 'pg46333:political_economy'}
    contract = body([d for d in ds if d.metadata['work'] == 'The Social Contract'])
    assert {d.metadata['book'] for d in contract if 'book' in d.metadata} == {'Book I', 'Book II', 'Book III', 'Book IV'}
    assert len(notes(ds)) == 66
    assert not any(n.page_content.startswith('Here I am, a barbarian') for n in notes(ds))  # Cole's epigraph note
    assert all(len({d.metadata['locator'] for d in body(ds) if d.metadata['work_id'] == w})
               == sum(d.metadata['work_id'] == w for d in body(ds)) for w in {d.metadata['work_id'] for d in ds})


def test_voltaire_treatise_without_editorial_notes():
    ds = parse('pg49726', 'voltaire')
    assert {d.metadata['chapter'] for d in body(ds)} == set(range(1, 26))
    assert len(notes(ds)) == 65
    assert not any(n.metadata.get('source_anchor') in {'fn05', 'fn14', 'fn29', 'fn51'} for n in notes(ds))
    assert not any('­' in d.page_content or 'MAID OF OR' in d.page_content for d in ds)
    assert not any(d.metadata['source_href'].endswith('-h-22.htm.xhtml') for d in ds)  # transcriber's notes


def test_paine_keeps_his_notes_and_drops_conways():
    reason = parse('pg3743', 'paine')
    assert not any(re.search(r'Editor\.(?:\s*\(Conway\))?\]', d.page_content) for d in reason)
    assert sum(d.page_content.count('—Author.]') for d in reason) == 25
    assert not any('This Bishop Faustus' in d.page_content for d in reason)
    rights = parse('pg3742', 'paine')
    labels = {(d.metadata.get('division'), d.metadata.get('part')) for d in body(rights)}
    assert {('Part I', 'Miscellaneous Chapter'), ('Part I', 'Conclusion'),
            ('Part II', 'Dedication to M. de la Fayette')} <= labels
    assert sum(d.metadata['content_type'] == 'table' for d in rights) == 18
    assert len(notes(rights)) == 58
    assert not any(d.page_content.strip(' .-') in {'END OF PART I', 'END OF PART II', 'THOMAS PAINE'} for d in rights + reason)


def test_theory_of_moral_sentiments_is_the_1777_text():
    ds = parse('pg67363', 'tms')
    assert {d.metadata['work'] for d in ds} == {'The Theory of Moral Sentiments, 1777 Text'}
    assert {d.metadata['author'] for d in ds} == {'Adam Smith'}
    assert {d.metadata['division'] for d in body(ds)} == {f'Part {n}' for n in ('I', 'II', 'III', 'IV', 'V', 'VI')}
    assert len(notes(ds)) == 27


def test_beccaria_is_the_author_and_farrer_is_left_out():
    ds = parse('pg58700', 'beccaria')
    assert {d.metadata['author'] for d in ds} == {'Cesare Beccaria'}
    assert body(ds)[0].metadata['locator'].startswith('To the Reader, paragraph 1')
    assert {d.metadata['chapter'] for d in body(ds) if 'chapter' in d.metadata} == set(range(1, 43))
    assert not any(d.page_content.startswith('In the original manuscript') for d in ds)
    assert len(notes(ds)) == 6
