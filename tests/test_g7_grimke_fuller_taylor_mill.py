"""G7: Sarah Grimké's Letters, Margaret Fuller's Woman in the Nineteenth Century, Harriet Taylor Mill's essay."""
from collections import Counter
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from ebooklib import epub

from parsers import QUOTED_OPENINGS, blocks, parse_epub

ROOT = Path(__file__).resolve().parents[1]
G7 = {'pg69485': 'grimke', 'pg8642': 'fuller', 'pg73404': 'taylor_mill'}
pytestmark = pytest.mark.skipif(not all((ROOT / f'{s}-images-3.epub').is_file() for s in G7),
                                reason='Downloaded Gutenberg EPUBs are ignored local integration inputs')
WOMAN = 'pg8642:woman_in_the_nineteenth_century'


def parse(source):
    return parse_epub(ROOT / f'{source}-images-3.epub', G7[source])


def body(docs):
    return [d for d in docs if d.metadata['content_type'] != 'note']


def notes(docs):
    return [d for d in docs if d.metadata['content_type'] == 'note']


def elements(source):
    """Every parser block element, keyed by (href, position), as the parser numbers them."""
    book, found = epub.read_epub(str(ROOT / f'{source}-images-3.epub')), {}
    for ident, _ in book.spine:
        item = book.get_item_with_id(ident)
        soup = BeautifulSoup(item.get_content(), 'html.parser')
        for position, (_, element) in enumerate(blocks(soup.body or soup), 1):
            found[item.file_name, position] = element
    return found


@pytest.mark.parametrize('source, counts', [
    ('pg69485', {('prose', None): 190, ('prose', 'quotation'): 52, ('verse', 'quotation'): 6, ('note', None): 4}),
    ('pg8642', {('prose', None): 650, ('prose', 'quotation'): 73, ('verse', 'quotation'): 85, ('verse', None): 6}),
    ('pg73404', {('prose', None): 35, ('prose', 'quotation'): 10, ('note', None): 2})])
def test_g7_block_counts(source, counts):
    """Pinned on the EPUBs of 2026-12-09: a regenerated Gutenberg file fails here first.
    content_type is the form; voice says whose words they are."""
    assert Counter((d.metadata['content_type'], d.metadata.get('voice')) for d in parse(source)) == counts


@pytest.mark.parametrize('source', G7)
def test_g7_locators_are_unique_and_quotations_say_so(source):
    ds = parse(source)
    pairs = [(d.metadata['work'], d.metadata['locator']) for d in ds]
    assert len(set(pairs)) == len(pairs)
    for d in body(ds):
        assert d.metadata['locator'].startswith('Quoted in ') == (d.metadata.get('voice') == 'quotation')
    for d in notes(ds):  # a note is the author's own; its locator names the owner without the prefix
        assert 'voice' not in d.metadata and 'Quoted in' not in d.metadata['locator']


def test_grimke_letters():
    ds = parse('pg69485')
    assert {d.metadata['author'] for d in ds} == {'Sarah Grimké'}
    assert {d.metadata['work'] for d in ds} == {'Letters on the Equality of the Sexes, and the Condition of Woman'}
    letters = list(dict.fromkeys(d.metadata['division'] for d in body(ds)))
    assert letters == ['Letter ' + n for n in ('I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X',
                                              'XI', 'XII', 'XIII', 'XIV', 'XV')]
    titles = {d.metadata['division']: d.metadata['division_title'] for d in body(ds)}
    assert titles['Letter XII'] == 'LEGAL DISABILITIES OF WOMEN'
    assert {d.metadata.get('heading') for d in body(ds) if d.metadata['division'] == 'Letter XV'} == {
        None, 'Duties of Women', 'Conclusion'}
    datelines = {d.metadata['division']: d.metadata['dateline'] for d in body(ds)}
    assert len(datelines) == 15 and datelines['Letter I'] == 'Amesbury, 7th Mo. 11th, 1837.'
    # Datelines, closings, signatures and the transcriber's notes are not her prose.
    assert not any(d.page_content.startswith(('Thine ', 'Sarah M. Grimk', 'Amesbury', 'Errors in punctuation'))
                   for d in ds)
    assert body(ds)[0].page_content.startswith('My Dear Friend,—In attempting to comply')


def test_grimke_quotations_are_the_block_quotes_and_quoted_verse():
    ds, raw = parse('pg69485'), elements('pg69485')
    for d in body(ds):
        element = raw[d.metadata['source_href'], d.metadata['source_block']]
        set_off = element.find_parent(class_='blockquot') is not None or 'poetry' in element.get('class', [])
        run_in = d.page_content.startswith(QUOTED_OPENINGS['grimke'])  # Letter XV quotes "a living author" entire
        assert (set_off or run_in) == (d.metadata.get('voice') == 'quotation'), d.metadata['locator']
    verse = [d for d in ds if d.metadata['content_type'] == 'verse']
    assert len(verse) == 6 and all('\n' in d.page_content and d.metadata['voice'] == 'quotation' for d in verse)
    blackstone = next(d for d in ds if d.page_content.startswith('‘By marriage, the husband and wife are one person'))
    assert blackstone.metadata['locator'] == 'Quoted in Letter XII, paragraph 2 (edition-specific)'


@pytest.mark.parametrize('source, expected', [('pg69485', 4), ('pg73404', 2)])
def test_g7_notes_follow_their_anchors(source, expected):
    ds, raw = parse(source), elements(source)
    by_id = {d.metadata['block_id']: d for d in ds}
    for note in notes(ds):
        owner = by_id[note.metadata['reference_block_id']]
        anchors = {a['href'].split('#')[1] for a in
                   raw[owner.metadata['source_href'], owner.metadata['source_block']].select('a.fnanchor')}
        assert note.metadata['source_anchor'] in anchors, note.metadata['locator']
    assert len(notes(ds)) == expected


def test_fuller_selects_her_essay_and_five_papers():
    ds = parse('pg8642')
    assert {d.metadata['author'] for d in ds} == {'Margaret Fuller'}
    assert {(d.metadata['work_id'], d.metadata['work']) for d in ds} == {
        (WOMAN, 'Woman in the Nineteenth Century'),
        ('pg8642:kindred_papers', 'Kindred Papers Relating to the Sphere, Condition and Duties of Woman')}
    woman = [d for d in ds if d.metadata['work_id'] == WOMAN]
    assert list(dict.fromkeys(d.metadata.get('heading') for d in woman)) == [
        'Preface', None] + ['Appendix ' + c for c in 'ABCDEFGH']
    assert woman[0].page_content.startswith('The following essay is a reproduction')
    papers = [d for d in ds if d.metadata['work_id'] == 'pg8642:kindred_papers']
    assert list(dict.fromkeys(d.metadata['division'] for d in papers)) == [
        'The Wrongs of American Women. The Duty of American Women', 'Ever-Growing Lives',
        'Household Nobleness', 'Woman in Poverty', 'Educate Men and Women as Souls']
    # Not hers: the editor's preface, notes and bridge paragraph, Greeley's introduction, Cass's letter.
    text = '\n'.join(d.page_content for d in ds)
    for marker in ('It has been thought desirable', 'A. B. F.', 'H. GREELEY', 'appended by my sister',
                   '—ED.]', 'Perhaps one of the most perplexing problems', 'LEWIS CASS', 'Aglauron'):
        assert marker not in text, marker


def test_fuller_labels_other_writers():
    ds = parse('pg8642')
    def by_start(start):
        return next(d for d in ds if d.page_content.strip().startswith(start))
    for start in ('Perhaps some one will here ask', 'Vergine bella che di sol vesti', 'Siquis tamen, Hercule, siquis',
                  '"This is the first instance in', '"Ratchewaine was chaste, mild,', '"Scarcely had I closed my eyes'):
        assert by_start(start).metadata.get('voice') == 'quotation', start  # Spinoza, Petrarch, Ovid, Adams ...
    mine = by_start('Frailty, thy name is MAN.')  # her inversion
    assert mine.metadata['content_type'] == 'verse' and 'voice' not in mine.metadata
    assert by_start('"Frailty, thy name is WOMAN."').metadata.get('voice') == 'quotation'
    assert sum(d.metadata.get('voice') == 'quotation' for d in ds if d.metadata['work_id'] == WOMAN) == 143


def test_fuller_dialogue_lines_are_hers_and_her_interlocutors_are_quoted():
    """The essay's two dialogues: the trader's lines are quoted, her replies are hers (42-49); Miranda,
    her portrait of herself, speaks in Fuller's voice, except where she quotes others (78, 80) and Ben Jonson (84).
    Between them, the other side's reply to the reformers (61) is quoted too."""
    essay = {d.metadata['paragraph']: d for d in parse('pg8642')
             if d.metadata['work_id'] == WOMAN and d.metadata.get('heading') is None}
    quoted = [n for n in range(42, 87) if essay[n].metadata.get('voice') == 'quotation']
    assert quoted == [42, 44, 46, 48, 61, 78, 80, 84]


def test_taylor_mill_essay_only():
    ds = parse('pg73404')
    assert {d.metadata['author'] for d in ds} == {'Harriet Taylor Mill'}
    assert {d.metadata['work'] for d in ds} == {'Enfranchisement of Women'}
    assert body(ds)[0].metadata['locator'] == 'paragraph 1 (edition-specific)'
    assert body(ds)[0].page_content.startswith('Most of our readers will probably learn')
    quoted = [d.page_content for d in ds if d.metadata.get('voice') == 'quotation']
    assert sum(q.startswith('Resolved, That') for q in quoted) == 6 and quoted[-1].startswith('“We hold these truths')
    text = '\n'.join(d.page_content for d in ds)
    for marker in ('MRS. JOHN STUART MILL', 'WESTMINSTER AND FOREIGN', 'General Assembly of the State of Missouri',
                   'FRANCIS MINOR', 'digitized version'):
        assert marker not in text, marker


def test_fuller_preface_and_appendices_are_their_own_reading_sections():
    from reader import MAX_TRANSLATION_CHARS, list_sections, load_work, place_notes
    sections = list_sections(place_notes(load_work('Woman in the Nineteenth Century')))
    labels = [s.label for s in sections]
    assert labels[:3] == ['Preface, paragraphs 1–5', 'Paragraphs 1–40', 'Paragraphs 41–80']
    assert [label.split(',')[0] for label in labels if label.startswith('Appendix')] == [
        'Appendix A', 'Appendix B', 'Appendix C', 'Appendix D', 'Appendix E', 'Appendix F',
        'Appendix G', 'Appendix G', 'Appendix G', 'Appendix H']
    assert len(sections) == 26 and max(s.chars for s in sections) <= MAX_TRANSLATION_CHARS
