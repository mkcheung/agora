"""G7: the curated voice lists in parsers.py. Each entry is a block's opening words and must name
exactly one block, so a regenerated EPUB or a parser change that moves text fails here."""
from pathlib import Path

import pytest

from parsers import FULLER_OWN_VOICE, FULLER_UNMARKED_QUOTES, QUOTED_OPENINGS, parse_epub

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.usefixtures("require_epubs")
SOURCES = {'douglass': 'pg202', 'clarkson': 'pg10611', 'grimke': 'pg69485', 'clifford': 'pg50189',
           'james': 'pg26659', 'fuller': 'pg8642'}


def parse(profile):
    return parse_epub(ROOT / f'{SOURCES[profile]}-images-3.epub', profile)


@pytest.mark.parametrize('profile', sorted(QUOTED_OPENINGS))
def test_each_quoted_opening_names_one_prose_block_and_quotes_it(profile):
    ds = parse(profile)
    for opening in QUOTED_OPENINGS[profile]:
        matches = [d for d in ds if d.page_content.lstrip().startswith(opening)]
        assert len(matches) == 1, opening
        assert matches[0].metadata['content_type'] == 'prose' and matches[0].metadata['voice'] == 'quotation'
        assert matches[0].metadata['locator'].startswith('Quoted in ')


def test_each_fuller_own_line_names_one_block_and_keeps_her_voice():
    ds = parse('fuller')
    for opening in FULLER_OWN_VOICE:
        matches = [d for d in ds if d.page_content.strip().lstrip('"“').startswith(opening)]
        assert len(matches) == 1, opening
        assert 'voice' not in matches[0].metadata and not matches[0].metadata['locator'].startswith('Quoted in ')


def test_each_fuller_listed_quotation_names_one_block_and_quotes_it():
    ds = parse('fuller')
    for opening in FULLER_UNMARKED_QUOTES:
        matches = [d for d in ds if d.page_content.strip().startswith(opening)]
        assert len(matches) == 1, opening
        assert matches[0].metadata['voice'] == 'quotation' and matches[0].metadata['locator'].startswith('Quoted in ')
