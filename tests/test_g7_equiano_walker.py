"""G7 Equiano and Walker contracts; Walker's own work stays separate from G8's Garnet selection."""
from collections import Counter
from pathlib import Path

import pytest
from bs4 import BeautifulSoup, Tag
from ebooklib import epub

from parsers import blocks, parse_epub

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.usefixtures("require_epubs")
EQUIANO_TITLE = 'The Interesting Narrative of the Life of Olaudah Equiano, or Gustavus Vassa, the African'
WALKER_TITLE = 'Appeal to the Coloured Citizens of the World'


def parse(source, profile, report=None):
    docs = parse_epub(ROOT / f'{source}-images-3.epub', profile, report)
    return [d for d in docs if d.metadata['work_id'] == 'pg16516:main'] if profile == 'walker' else docs


def body(docs):
    return [d for d in docs if d.metadata['content_type'] != 'note']


def notes(docs):
    return [d for d in docs if d.metadata['content_type'] == 'note']


def note_links(source):
    """The note targets linked from every block, keyed by (href, position), as the parser numbers them."""
    book, links = epub.read_epub(str(ROOT / f'{source}-images-3.epub')), {}
    for ident, _ in book.spine:
        item = book.get_item_with_id(ident)
        soup = BeautifulSoup(item.get_content(), 'html.parser')
        for position, (_, element) in enumerate(blocks(soup.body or soup), 1):
            if isinstance(element, Tag):
                links[item.file_name, position] = {a['href'].split('#')[-1] for a in element.find_all('a', href=True)}
    return links


@pytest.mark.parametrize('source, profile, n_blocks, n_notes', [
    ('pg15399', 'equiano', 276, 26), ('pg16516', 'walker', 183, 30)])
def test_g7_block_counts(source, profile, n_blocks, n_notes):
    """Pinned on the EPUBs of 2026-12-09: a regenerated Gutenberg file fails here first."""
    ds = parse(source, profile)
    assert (len(ds), len(notes(ds))) == (n_blocks, n_notes)
    pairs = [(d.metadata['work'], d.metadata['locator']) for d in ds]
    assert len(set(pairs)) == len(pairs)


def test_equiano_volumes_chapters_and_front_matter():
    ds = parse('pg15399', 'equiano')
    assert {(d.metadata['author'], d.metadata['work']) for d in ds} == {('Olaudah Equiano', EQUIANO_TITLE)}
    chapters = {d.metadata['chapter']: d.metadata['volume'] for d in body(ds) if 'chapter' in d.metadata}
    assert chapters == {n: 'Volume I' if n <= 6 else 'Volume II' for n in range(1, 13)}
    first = body(ds)[0]
    assert first.metadata['locator'] == 'Volume I, Dedication to the Parliament of Great Britain, paragraph 1 (edition-specific)'
    assert first.page_content == 'My Lords and Gentlemen,'
    titles = {d.metadata['chapter']: d.metadata['chapter_title'] for d in body(ds) if 'chapter' in d.metadata}
    assert titles[2] == "The author's birth and parentage" and titles[12].startswith('Different transactions')
    # Each chapter's argument is its paragraph 1, in Equiano's words.
    assert next(d for d in body(ds) if d.metadata.get('chapter') == 2).page_content.startswith(
        "The author's birth and parentage—His being kidnapped with his sister")
    text = '\n'.join(d.page_content for d in ds)
    for absent in ('His Royal Highness the Prince of Wales',  # subscriber list
                   'Printed for and sold by the Author',  # imprint
                   'They ran the ship aground',  # Volume II title-page epigraph
                   'He commences merchant with threepence 129',  # contents
                   'Gustavus Vassa, The Oppressed Ethiopean.', 'GUSTAVUS VASSA.',  # signatures
                   'New original cover art', 'END OF THE FIRST VOLUME'):
        assert absent not in text, absent
    assert 'Gustavus Vassa, The Oppressed Ethiopean' not in text


def test_equiano_voices_verse_and_notes():
    ds = parse('pg15399', 'equiano')
    voices = Counter(d.metadata.get('voice') for d in ds)
    assert voices == {None: 241, 'document': 24, 'quotation': 11}
    verse = [d for d in ds if d.metadata['content_type'] == 'verse']
    own = [d for d in verse if 'voice' not in d.metadata]
    assert len(verse) == 12 and len(own) == 1
    assert own[0].metadata['heading'] == 'Miscellaneous Verses' and own[0].page_content.startswith('Well may I say my life has been')
    documents = [d for d in ds if d.metadata.get('voice') == 'document']
    assert sum(d.page_content == 'Robert King.' for d in documents) == 2  # deed and certificate keep their signer
    assert any(d.page_content.startswith('Montserrat.—To all men unto whom these presents') for d in documents)
    # Notes keep their own (Equiano's) voice and resolve to the paragraph with their marker.
    links = note_links('pg15399')
    by_id = {d.metadata['block_id']: d for d in ds}
    for note in notes(ds):
        assert 'voice' not in note.metadata
        owner = by_id[note.metadata['reference_block_id']]
        target = note.metadata['source_anchor']  # e.g. Footnote_A_1
        assert target in links[owner.metadata['source_href'], owner.metadata['source_block']], note.metadata['locator']


def test_walker_without_garnet():
    report = {}
    ds = parse('pg16516', 'walker', report)
    assert {d.metadata['author'] for d in ds} == {'David Walker'}
    assert {d.metadata['work'] for d in ds} == {WALKER_TITLE}
    assert [d.metadata['division'] for d in body(ds)][0] == 'Preamble'
    divisions = {d.metadata['division']: d.metadata.get('division_title') for d in body(ds)}
    assert divisions == {'Preamble': None,
                         'Article I': 'Our Wretchedness in Consequence of Slavery',
                         'Article II': 'Our Wretchedness in Consequence of Ignorance',
                         'Article III': 'Our Wretchedness in Consequence of the Preachers of the Religion of Jesus Christ',
                         'Article IV': 'Our Wretchedness in Consequence of the Colonizing Plan'}
    text = '\n'.join(d.page_content for d in ds)
    for absent in ('Return to Table of Contents', 'Troy, N.Y.', 'Mr. Walker was born in Wilmington',  # Garnet's sketch
                   'Such is the very high esteem',  # Garnet's 1848 preface
                   'Let your motto be resistance',  # Garnet's Address
                   'The following Address was first read', 'SECOND EDITION', 'PART II.'):
        assert absent not in text, absent
    assert "Garnet's 1843 Address and its 1848 preface (other author)" not in report['exclusions']
    assert report['exclusions']["Garnet's 1848 preface and sketch of Walker (other author)"] == 15
    assert body(ds)[-1].page_content.endswith("Wesley's Collection.")


def test_walker_voices_typography_and_notes():
    ds = parse('pg16516', 'walker')
    quoted = [d for d in ds if d.metadata.get('voice') == 'quotation']
    assert len(quoted) == 49 and all(d.metadata['content_type'] != 'note' for d in quoted)
    own_hymn = next(d for d in ds if d.page_content.startswith('Oh! thou Alpha and Omega!'))
    assert 'voice' not in own_hymn.metadata and own_hymn.metadata['content_type'] == 'verse'
    text = '\n'.join(d.page_content for d in ds)
    # Meaning-bearing typography survives: pointing hands, exclamation runs, small capitals as capitals.
    assert (text.count('☞'), text.count('☜')) == (9, 3)
    assert text.count('!') == 297 and '!!!!!!!!' in text
    assert 'are we MEN?' in text and 'ought to be SLAVES to the American people' in text
    assert len(notes(ds)) == 30
    assert all(n.metadata['reference_block_id'] in {d.metadata['block_id'] for d in ds} for n in notes(ds))
