"""philosophy_query.py depends on two hand-kept lists, and both must match the corpus exactly.

- The Author Literal routes questions: a named author in it gets an author-filtered search; an indexed
  author missing from it lands in other_thinkers, which forces a web search instead.
- The classifier prompt's readable works: the classifier copies a title character for character
  (system_prompts/classify_request.md), and reader.load_work looks it up exactly.
"""
from pathlib import Path

import pytest

import reader
from scripts.check_activation import declared_authors

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.usefixtures("require_epubs")


def listed_works():
    prompt = (ROOT / 'system_prompts' / 'classify_request.md').read_text(encoding='utf-8')
    lines = prompt.split('Only these works can be read.', 1)[1].splitlines()
    works = []
    for line in lines[2:]:  # skip the rest of the header sentence
        line = line.strip()
        if not line.startswith('- '):
            break
        author, title = line[2:].split(': ', 1)
        works.append((author, title.split(' (', 1)[0]))
    return works


def corpus_authors():
    return {title: {d.metadata['author'] for d in docs} for title, docs in reader.prep_cache_for_translation().items()}


def test_every_corpus_author_is_an_author_choice():
    indexed = set().union(*corpus_authors().values())
    assert indexed - declared_authors() == set()


def test_every_listed_title_is_a_corpus_title_by_that_author():
    corpus = corpus_authors()
    works = listed_works()
    assert works, 'no readable works parsed from the prompt'
    for author, title in works:
        assert title in corpus, f'not a corpus title: {title!r}'
        matched = {name for name in declared_authors() if name in author}
        assert corpus[title] == matched, (title, corpus[title])
        remainder = author
        for name in sorted(matched, key=len, reverse=True):
            remainder = remainder.replace(name, '')
        assert not remainder.replace(',', '').replace(' and ', '').strip()


def test_every_corpus_work_is_listed():
    assert {title for _, title in listed_works()} == set(corpus_authors())
