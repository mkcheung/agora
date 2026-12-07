"""G5: Locke's Essay vol. 2, Hume's Enquiry on Morals and Mill's Representative Government."""
import re
from pathlib import Path

import pytest

from parsers import parse_epub

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.usefixtures("require_epubs")


def body(docs):
    return [d for d in docs if d.metadata['content_type'] != 'note']


def test_locke_volume_two_labels():
    ds = parse_epub(ROOT / 'pg10616-images-3.epub', 'essay')
    assert len(ds) == 598 and all(d.metadata['volume'] == 'Volume 2' for d in ds)
    assert {d.metadata['book'] for d in ds} == {'Book III', 'Book IV'}
    chapters = lambda book: {d.metadata['chapter'] for d in ds if d.metadata['book'] == book}
    assert chapters('Book III') == set(range(1, 12))
    assert chapters('Book IV') == set(range(1, 22)) - {19}  # XIX is marked '[not in early editions]'
    assert len({d.metadata['locator'] for d in ds}) == len(ds)
    assert all(d.metadata['volume'] == 'Volume 1' for d in parse_epub(ROOT / 'pg10615-images-3.epub', 'essay'))


def test_hume_morals_sections_and_appendices():
    ds = parse_epub(ROOT / 'pg4320-images-3.epub', 'hume')
    notes = [d for d in ds if d.metadata['content_type'] == 'note']
    assert len(ds) == 347 and len(notes) == 31
    # No block may start with a bracketed opener, however it is spelled or cased:
    # the EPUB has '[FOOTNOTE:' (a <p>) and the typo '[Footenote:' besides '[Footnote:'.
    assert not any(re.match(r'^\s*\[\s*foot', d.page_content, re.I) for d in ds)
    by_start = {n.page_content[:25]: n for n in notes}
    assert by_start['It is needless to push ou'].metadata['locator'].endswith('to Section V, Part II, paragraph 2 (edition-specific)')
    assert by_start['All men are equally liabl'].metadata['locator'].endswith('to Section VI, Part II, paragraph 6 (edition-specific)')
    assert not any(n.page_content.endswith(']') for n in notes)
    cicero = [n.metadata['reference_block_id'] for n in notes if n.page_content.startswith(
        ('The following passage of', "'Virtus autem", 'I suppose, if Cicero'))]
    assert len(cicero) == 3 and len(set(cicero)) == 1
    ds = body(ds)
    divisions = ['Section ' + n for n in ('I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX')]
    divisions += ['Appendix ' + n for n in ('I', 'II', 'III', 'IV')]
    assert list(dict.fromkeys(d.metadata['division'] for d in ds)) == divisions
    titles = {d.metadata['division']: d.metadata['division_title'] for d in ds}
    assert titles['Section V'] == 'WHY UTILITY PLEASES' and titles['Section IV'] == 'OF POLITICAL SOCIETY'
    assert titles['Appendix I'] == 'CONCERNING MORAL SENTIMENT'
    assert {d.metadata['division'] for d in ds if 'part' in d.metadata} == {
        'Section ' + n for n in ('II', 'III', 'V', 'VI', 'IX')}
    assert len({d.metadata['locator'] for d in ds}) == len(ds)


def test_mill_representative_government_endnotes():
    ds = parse_epub(ROOT / 'pg5669-images-3.epub', 'mill')
    notes = [d for d in ds if d.metadata['content_type'] == 'note']
    assert len(ds) == 301 and len(notes) == 13
    assert not any(re.match(r'^\d+\s*\(\)', d.page_content) for d in ds)
    assert not any(n.page_content.endswith(']') or n.page_content.startswith('[') for n in notes)
    owners = [n.metadata['reference_block_id'] for n in notes if 'Committee of the House' in n.page_content
              or n.page_content.startswith(('A more substantial difficulty', 'The principle of making'))]
    assert len(owners) == 3 and len(set(owners)) == 1
    assert {d.metadata['chapter'] for d in body(ds) if 'chapter' in d.metadata} == set(range(1, 19))
    assert len({d.metadata['locator'] for d in body(ds)}) == len(body(ds))
