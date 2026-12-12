"""G7: Clarkson's Essay on the Slavery and Commerce of the Human Species, Milton's Areopagitica, Thoreau's Civil Disobedience."""
import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup, Tag
from ebooklib import epub

from parsers import blocks, clarkson_prepare, parse_epub
from reader import MAX_TRANSLATION_CHARS, READING_SECTIONS, list_sections, place_notes

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.usefixtures("require_epubs")
CLARKSON_TITLE = 'An Essay on the Slavery and Commerce of the Human Species, Particularly the African'


def parse(source):
    return parse_epub(ROOT / f'{source}-images-3.epub')


def body(docs):
    return [d for d in docs if d.metadata['content_type'] != 'note']


def notes(docs):
    return [d for d in docs if d.metadata['content_type'] == 'note']


@pytest.mark.parametrize('source, n_blocks, n_notes, n_verse', [
    ('pg10611', 465, 118, 6), ('pg608', 96, 0, 0), ('pg71', 51, 0, 4)])
def test_g7_block_counts(source, n_blocks, n_notes, n_verse):
    """Pinned on the EPUBs of 2026-12-09: a regenerated Gutenberg file fails here first."""
    ds = parse(source)
    assert (len(ds), len(notes(ds)), sum(d.metadata['content_type'] == 'verse' for d in ds)) == (n_blocks, n_notes, n_verse)


@pytest.mark.parametrize('source, author, title', [
    ('pg10611', 'Thomas Clarkson', CLARKSON_TITLE), ('pg608', 'John Milton', 'Areopagitica'),
    ('pg71', 'Henry David Thoreau', 'On the Duty of Civil Disobedience')])
def test_g7_author_title_and_unique_locators(source, author, title):
    ds = parse(source)
    assert {(d.metadata['author'], d.metadata['work'], d.metadata['work_id']) for d in ds} == {(author, title, source + ':main')}
    assert len({d.metadata['locator'] for d in ds}) == len(ds)
    assert all('(' not in d.metadata['work'] for d in ds)  # the classifier reads parentheses as other names


def test_clarkson_parts_chapters_and_titles():
    ds = body(parse('pg10611'))
    chapters = {(d.metadata.get('division'), d.metadata.get('chapter')) for d in ds}
    assert chapters == {(None, None)} | {('Part I', n) for n in range(1, 9)} | {
        ('Part II', n) for n in range(1, 10)} | {('Part III', n) for n in range(1, 12)}
    assert {d.metadata['heading'] for d in ds if 'heading' in d.metadata} == {'Dedication', 'Preface'}
    first = next(d for d in ds if d.metadata.get('division') == 'Part III')
    assert first.metadata['chapter_title'].startswith('Imaginary scene in Africa.-Imaginary conversation')
    assert first.metadata['locator'] == 'Part III, Chapter 1, paragraph 1 (edition-specific)'


def test_clarkson_leaves_out_contents_errata_signatures_and_the_booksellers_list():
    text = '\n'.join(d.page_content for d in parse('pg10611'))
    for absent in ('Books Printed and Sold by J. PHILLIPS', 'Chap. I. Introduction.-Division', 'read Domingue',
                   'MY LORD,', 'obedient servant', 'THOMAS CLARKSON.', 'London, June 1st 1786', 'Neque premendo'):
        assert absent not in text, absent
    assert not re.search(r'\[\d{3}\]', text)  # note markers and backlinks are navigation
    # Note 107 as printed; the transcriber's errata insertion is gone.
    assert 'See errata' not in text and 'St. Dominique, published by authority in 1777.' in text


def test_clarkson_notes_belong_to_the_block_that_carries_their_marker():
    book = epub.read_epub(str(ROOT / 'pg10611-images-3.epub'))
    raw = {}
    for ident, _ in book.spine:
        item = book.get_item_with_id(ident)
        soup = BeautifulSoup(item.get_content(), 'html.parser')
        clarkson_prepare(soup, {})
        for position, (_, element) in enumerate(blocks(soup.body or soup), 1):
            raw[item.file_name, position] = element
    ds = parse('pg10611')
    by_id = {d.metadata['block_id']: d for d in ds}
    numbers = set()
    for note in notes(ds):
        number = re.match(r'^Note Footnote_(\d+) to ', note.metadata['locator'])[1]
        owner = by_id[note.metadata['reference_block_id']]
        element = raw[owner.metadata['source_href'], owner.metadata['source_block']]
        assert isinstance(element, Tag) and element.find('a', href=re.compile(f'#Footnote_{number}$')), number
        numbers.add(int(number))
    assert numbers == set(range(1, 119))  # note 119 is the publisher's list, keyed to a front-matter heading


def test_clarkson_verse_is_whole_and_line_broken_only_at_br():
    verse = [d for d in parse('pg10611') if d.metadata['content_type'] == 'verse']
    assert [d.metadata['locator'].split(', paragraph')[0] for d in verse] == [
        'Quoted in Part I, Chapter 3', 'Quoted in Part I, Chapter 5', 'Quoted in Part I, Chapter 6'] + [
        'Quoted in Part III, Chapter 7'] * 3  # Pope's Homer, then Phillis Wheatley
    assert all(d.metadata['voice'] == 'quotation' for d in verse)
    assert 'While you to Ægypt or to Cyprus steer;' in verse[2].page_content.splitlines()
    assert [d.page_content.splitlines()[0] for d in verse[3:]] == [
        'From an Hymn to the Evening.', 'From an Hymn to the Morning.', 'From Thoughts on Imagination.']


def test_milton_is_the_speech_with_its_imprimaturs_as_documents():
    ds = parse('pg608')
    assert [d.metadata['paragraph'] for d in ds] == list(range(1, 97))
    # The six licences he prints as exhibits, after "For example:" and "the Roman stamp:", are by other hands.
    documents = [d for d in ds if d.metadata.get('voice') == 'document']
    assert [d.metadata['paragraph'] for d in documents] == [18, 19, 20, 21, 23, 24]
    assert all(d.metadata['locator'].startswith('Document in paragraph ') for d in documents)
    assert documents[0].page_content.startswith('Let the Chancellor Cini be pleased')
    assert documents[-1].page_content == 'Imprimatur, Friar Nicolo Rodolphi, Master of the Holy Palace.'
    assert ds[16].page_content.endswith('For example:') and ds[21].page_content.endswith('the Roman stamp:')
    assert not any('voice' in d.metadata for d in ds if d not in documents)
    assert ds[0].metadata['locator'] == 'paragraph 1 (edition-specific)'
    assert ds[0].page_content.startswith('They, who to states and governors of the Commonwealth')
    assert ds[-1].page_content.startswith('But of these sophisms and elenchs of merchandise')
    text = '\n'.join(d.page_content for d in ds)
    for absent in ('Euripid.  Hicetid', 'Hicetid', 'This is true liberty, when free-born men', 'Project Gutenberg'):
        assert absent not in text, absent


def test_thoreau_is_the_essay_with_its_quoted_verse():
    ds = parse('pg71')
    assert ds[0].page_content.startswith('I heartily accept the motto')
    assert ds[-1].page_content.startswith('The authority of government')
    assert [d.metadata['paragraph'] for d in ds if d.metadata['content_type'] == 'verse'] == [5, 7, 13, 45]
    assert [d.metadata['paragraph'] for d in ds if d.metadata.get('voice') == 'quotation'] == [5, 7, 13, 45]
    assert not any('original title' in d.page_content for d in ds)  # Gutenberg's added note


@pytest.mark.parametrize('source, title', [('pg608', 'Areopagitica'), ('pg71', 'On the Duty of Civil Disobedience')])
def test_unheaded_works_read_in_named_sections_under_the_cap(source, title):
    paragraphs = place_notes(parse(source))
    sections = list_sections(paragraphs)
    assert [s.label.split(': ', 1)[1] for s in sections] == [label for _, _, label in READING_SECTIONS[title]]
    assert sections[0].start == 0 and sections[-1].end == len(paragraphs)
    assert all(a.end == b.start for a, b in zip(sections, sections[1:]))
    assert max(s.chars for s in sections) < MAX_TRANSLATION_CHARS


def test_clarkson_reading_sections():
    sections = list_sections(place_notes(parse('pg10611')))
    assert len(sections) == 30
    assert [s.label.split(':')[0] for s in sections if s.chars > MAX_TRANSLATION_CHARS] == ['Part III, Chapter 8']
