"""G7: Frederick Douglass, My Bondage and My Freedom (pg202). The 1845 Narrative (pg23) is deferred."""
import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from ebooklib import epub

from parsers import DOUGLASS_APPENDIX, parse_epub

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.usefixtures("require_epubs")
BONDAGE = 'pg202'


def parse(source):
    return parse_epub(ROOT / f'{source}-images-3.epub', 'douglass')


def body(docs):
    return [d for d in docs if d.metadata['content_type'] != 'note']


def notes(docs):
    return [d for d in docs if d.metadata['content_type'] == 'note']


def owner_html(source, doc):
    """The raw XHTML of the paragraph a note belongs to."""
    book = epub.read_epub(str(ROOT / f'{source}-images-3.epub'))
    item = next(i for i in book.get_items() if i.file_name == doc.metadata['source_href'])
    return item.get_content().decode('utf-8')


def test_douglass_block_counts():
    """Pinned on the EPUBs of 2026-12-09: a regenerated Gutenberg file fails here first."""
    ds = parse(BONDAGE)
    assert (len(ds), len(notes(ds)), sum(d.metadata['content_type'] == 'verse' for d in ds)) == (579, 4, 13)


def test_douglass_locators_are_unique():
    pairs = [(d.metadata['work'], d.metadata['locator']) for d in parse(BONDAGE)]
    assert len(set(pairs)) == len(pairs)


def test_douglass_quoted_verse_says_so():
    """12 of the 13 verse blocks are songs, spirituals, hymns or poets; the 13th closes his own letter."""
    verse = [d for d in parse(BONDAGE) if d.metadata['content_type'] == 'verse']
    quoted = [d for d in verse if d.metadata.get('voice') == 'quotation']
    assert len(quoted) == 12 and all(d.metadata['locator'].startswith('Quoted in ') for d in quoted)
    [own] = [d for d in verse if 'voice' not in d.metadata]
    assert own.page_content == 'I am your fellow-man, but not your slave.'
    assert own.metadata['locator'] == 'Appendix, Letter to His Old Master, paragraph 11 (edition-specific)'
    # His prose is his own but for four paragraphs of others' text: the Methodist Discipline, Wendell Phillips, Psalm 137.
    quoted_prose = [d.metadata['locator'] for d in parse(BONDAGE)
                    if d.metadata['content_type'] == 'prose' and 'voice' in d.metadata]
    assert quoted_prose == ['Quoted in Life as a Slave, Chapter 14, paragraph 19 (edition-specific)',
                            'Quoted in Life as a Slave, Chapter 14, paragraph 20 (edition-specific)',
                            'Quoted in Appendix, Inhumanity of Slavery, paragraph 15 (edition-specific)',
                            'Quoted in Appendix, What to the Slave Is the Fourth of July?, paragraph 4 (edition-specific)']


def test_my_bondage_is_only_douglass():
    ds = parse(BONDAGE)
    assert {d.metadata['author'] for d in ds} == {'Frederick Douglass'}
    assert {d.metadata['work'] for d in ds} == {'My Bondage and My Freedom'}
    text = '\n'.join(d.page_content for d in ds)
    for other in ('If the volume now presented to the public',      # the editor's preface
                  'When a man raises himself from the lowest',      # McCune Smith's Introduction
                  'Hereditary bondmen! know ye not',                # ... and its Byron quotation
                  'The German physiologists',                       # McCune Smith's note 4
                  'We must see more of this man',                   # Dr. Campbell's reply
                  'Mr. Douglass’ published speeches',               # editor's note 10
                  'It is not often that chattels address',          # editor's note 11
                  'Know all men by these Presents',                 # Thomas Auld's bill of sale (note 8)
                  'Be it known, that I, Hugh Auld',                 # Hugh Auld's manumission (note 8)
                  '[After an eloquent',                             # editorial bracket in the Appendix
                  'rose amid loud cheers',                          # the reporter's lead
                  'By a principle essential to Christianity',       # Coleridge epigraph
                  'PLACE OF BIRTH—CHARACTER OF THE DISTRICT',       # chapter synopsis
                  '(sic)', 'no close'):                             # transcriber marks
        assert other not in text, other
    # Douglass's own letter inside the Editor's Preface is kept.
    assert any(d.page_content.startswith('DEAR FRIEND: I have long entertained') for d in ds)
    assert any('Not only is slavery on trial' in d.page_content for d in ds)


def test_my_bondage_structure():
    ds = body(parse(BONDAGE))
    assert ds[0].metadata['locator'] == 'Dedication, paragraph 1 (edition-specific)'
    assert ds[1].metadata['locator'] == "Letter in the Editor's Preface, paragraph 1 (edition-specific)"
    chapters = {d.metadata['division']: set() for d in ds if 'division' in d.metadata}
    for d in ds:
        if 'chapter' in d.metadata:
            chapters[d.metadata['division']].add(d.metadata['chapter'])
    assert chapters == {'Life as a Slave': set(range(1, 22)), 'Life as a Freeman': set(range(22, 26)), 'Appendix': set()}
    titles = {d.metadata['chapter']: d.metadata['chapter_title'] for d in ds if 'chapter' in d.metadata}
    assert titles[15] == 'Covey, the Negro Breaker' and titles[25] == 'Various Incidents'
    appendix = {d.metadata['part']: d.metadata['subheading'] for d in ds if d.metadata.get('division') == 'Appendix'}
    assert list(appendix) == [t for t in DOUGLASS_APPENDIX.values() if t]
    assert appendix['What to the Slave Is the Fourth of July?'] == 'Extract from an Oration, at Rochester, July 5, 1852'
    assert appendix['Reception Speech'] == 'At Finsbury Chapel, Moorfields, England, May 12, 1846'
    assert appendix['The Slavery Party'] == 'Extract from a Speech Delivered before the A. A. S. Society, in New York, May, 1853.'
    first = next(d for d in ds if d.metadata.get('part') == 'Reception Speech')
    assert first.page_content.startswith('I feel exceedingly glad of the opportunity')
    constitution = next(d for d in ds if 'an anti-slavery instrument' in d.page_content)
    assert constitution.metadata['locator'] == 'Life as a Freeman, Chapter 25, paragraph 6 (edition-specific)'


@pytest.mark.parametrize('source, numbers, backlink', [(BONDAGE, ['6', '7', '8', '9'], 'linknoteref-')])
def test_douglass_notes_follow_their_markers(source, numbers, backlink):
    ds = parse(source)
    by_id = {d.metadata['block_id']: d for d in ds}
    found = []
    for note in notes(ds):
        number = re.match(r'^Note (\d+) to ', note.metadata['locator'])[1]
        owner = by_id[note.metadata['reference_block_id']]
        soup = BeautifulSoup(owner_html(source, owner), 'html.parser')
        anchor = soup.find(id=f'{backlink}{number}')
        assert anchor is not None and owner.metadata.get('source_anchor')
        assert note.metadata['locator'] == f"Note {number} to {owner.metadata['locator']}"
        assert not re.match(r'^\[?\d', note.page_content), note.page_content[:20]  # printed number stripped
        found.append(number)
    assert found == numbers
    eight = next((n for n in notes(ds) if n.metadata['locator'].startswith('Note 8 ')), None)
    if source == BONDAGE:  # Douglass's sentence stays; the Aulds' documents after it do not
        assert eight.page_content.endswith('and from Hugh to myself:')
