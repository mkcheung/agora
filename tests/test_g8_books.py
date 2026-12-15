"""G8 selection, attribution and immutable G7 contracts; entirely offline."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import pytest

import ingest
import reader
from embedding_input import embedding_hash
from parsers import FEDERALIST_DISPUTED, G8_EXPECTED_PAIRS, G8_TITLES, parse_epub
from scripts.corpus_snapshot import record_hashes

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.usefixtures('require_epubs')
G9_PREFIXES = ('pg31891:', 'pg47110:')
NEW_PREFIXES = tuple(f'{sid}:' for sid in G8_EXPECTED_PAIRS if sid != 'pg16516') + ('pg16516:garnet_address:',) + G9_PREFIXES


@pytest.fixture(scope='module')
def prepared():
    return ingest.prepare_records()


def test_g8_keeps_every_g7_record_and_embedding(prepared):
    chunks, ids, _ = prepared
    old = json.loads((ROOT / 'tests/golden/g7_hashes.json').read_text())
    actual = record_hashes(chunks)
    assert len(old) == 23970
    assert {k: actual.get(k) for k in old} == old
    assert all(k.startswith(NEW_PREFIXES) for k in actual.keys() - old.keys())
    embeddings = json.loads((ROOT / 'tests/golden/g7_embedding_hashes.json').read_text())
    assert {d.metadata['passage_id']: embedding_hash(d) for d in chunks if d.metadata['passage_id'] in old} == embeddings
    assert len(ids) == len(set(ids))
    assert sum(not ident.startswith(G9_PREFIXES) for ident in ids) == 26911


def test_g7_exclusions_change_only_the_named_garnet_window(prepared):
    old = json.loads((ROOT / 'tests/golden/g7_exclusions.json').read_text())
    for source in prepared[2]['sources']:
        sid = source['source_id']
        if sid not in old:
            continue
        if sid != 'pg16516':
            assert source['excluded_locations'] == old[sid], sid
        else:
            indices = {93, 94, 95, 96, 98, 99, 100, 101, 102, *range(105, 125)}
            assert len(indices) == 29
            untouched = [e for i, e in enumerate(old[sid]) if i not in indices]
            assert len(untouched) == 98
            current = source['excluded_locations']
            assert [e for e in current if e in untouched] == untouched
            assert len(current) == 107  # twenty selected, nine reclassified, 98 unchanged


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def test_every_g7_reader_model_input_and_estimate_is_unchanged():
    old = json.loads((ROOT / 'tests/golden/g7_reader_hashes.json').read_text())
    assert len(old) == 49
    for title, expected in old.items():
        placed = reader.place_notes(reader.load_work(title))
        batches = reader.batch_paragraphs(placed)
        actual = {'documents': digest([(d.page_content, d.metadata) for d in placed]),
                  'sections': digest([vars(s) for s in reader.list_sections(placed)]),
                  'batches': digest([[d.metadata['block_id'] for d in b] for b in batches]),
                  'source_text': digest([reader.translation_source(b) for b in batches]),
                  'estimate': vars(reader.estimate_translation(placed))}
        assert actual == expected, title


def test_declared_pairs_no_integer_chapters_and_note_ownership():
    sources = json.loads((ROOT / 'tests/golden/g8_sources.json').read_text())
    assert len(sources) == 12
    assert {name: ingest.fingerprint(ROOT / name) for name in sources} == sources
    for sid, expected in G8_EXPECTED_PAIRS.items():
        spec = next(w for w in ingest.WORKS if w['file'].startswith(sid + '-'))
        docs = parse_epub(ROOT / spec['file'], spec['profile'])
        assert {(d.metadata['work_id'].split(':', 1)[1], d.metadata['author']) for d in docs} == expected
        by_id = {d.metadata['block_id']: d for d in docs}
        for doc in docs:
            if doc.metadata['work_id'] != 'pg16516:main':
                assert not {'chapter', 'section'} & doc.metadata.keys()
            if reader.is_note(doc):
                owner = by_id[doc.metadata['reference_block_id']]
                for key in ('work_id', 'author', 'authorship', 'author_candidates'):
                    assert doc.metadata.get(key) == owner.metadata.get(key)
                assert doc.metadata['locator'].startswith('Note ')


def test_constitution_bill_and_federalist_boundaries():
    constitution = reader.load_work(G8_TITLES['constitution'])
    assert len(constitution) == 86
    assert {d.metadata.get('division') for d in constitution} == {None, *(f'Article {n}' for n in ('I','II','III','IV','V','VI','VII'))}
    assert constitution[0].metadata['heading'] == 'Preamble'
    assert constitution[-1].metadata['heading'] == 'Attestation'
    assert not any('sig' == d.metadata.get('source_anchor') for d in constitution)
    bill = reader.load_work(G8_TITLES['bill_of_rights'])
    assert len(bill) == 10 and all(d.metadata['label_is_editorial'] for d in bill)
    fed = reader.load_work(G8_TITLES['federalist'])
    assert len({d.metadata['division'] for d in fed}) == 85
    assert sum(reader.is_note(d) for d in fed) == 66
    for d in fed:
        number = int(d.metadata['division'].split()[-1])
        expected = 'disputed' if number in FEDERALIST_DISPUTED else 'joint' if number in (18,19,20) else None
        assert d.metadata.get('authorship') == expected
        assert not re.search(r'\(\d+\)', d.page_content)
        if expected:
            assert d.metadata['author_candidates'] == 'James Madison; Alexander Hamilton'
            assert d.metadata['author'] == 'James Madison'
            assert ('authorship disputed:' if expected == 'disputed' else 'printed as by Madison, with Hamilton') in d.metadata['locator']


def test_lincoln_coverage_and_long_peoria_continuity():
    corpus = reader.prep_cache_for_translation()
    assert len([t for t, ds in corpus.items() if any(d.metadata['author'] == 'Abraham Lincoln' for d in ds)]) == 11
    debates = reader.place_notes(reader.load_work(G8_TITLES['debates']))
    assert debates[0].metadata['author'] == 'Stephen A. Douglas'
    assert sum(d.metadata['author'] == 'Stephen A. Douglas' for d in debates) == 16
    assert not any('[Senator Douglas]' in d.page_content or set(d.page_content.strip()) == {'*'} for d in debates)
    peoria = reader.place_notes(reader.load_work(G8_TITLES['peoria']))
    assert len(peoria) == 125
    batches = reader.batch_paragraphs(peoria)
    assert [d for b in batches for d in b] == peoria
    assert len(batches) == 17 and reader.needs_cost_confirmation(peoria, 'Translate the Peoria Speech')
    assert not reader.needs_cost_confirmation(peoria, 'Translate the Peoria Speech. I accept the cost')
    assert peoria[-1].page_content not in next(d.page_content for d in peoria if 'call us blessed' in d.page_content)
    for key, date in [('peoria','OCTOBER 16, 1854'), ('cooper_union','FEBRUARY 27, 1860'), ('first_inaugural','MARCH 4, 1861')]:
        assert {d.metadata.get('dateline') for d in reader.load_work(G8_TITLES[key])} == {date}


def test_labelled_model_inputs_never_mix_speakers_or_drop_notes():
    for key in ('debates', 'federalist'):
        placed = reader.place_notes(reader.load_work(G8_TITLES[key]))
        batches = reader.batch_paragraphs(placed)
        assert [d for b in batches for d in b] == placed
        assert reader.estimate_translation(placed).calls == len(batches)
        for batch in batches:
            assert len({(d.metadata['author'],d.metadata.get('division'),d.metadata.get('part')) for d in batch}) == 1
            text = reader.translation_source(batch)
            assert text.startswith(f"[Source: {batch[0].metadata['author']}; ")
            ids = {d.metadata['block_id'] for d in batch}
            for doc in batch:
                assert doc.page_content in text
                if reader.is_note(doc):
                    assert doc.metadata['reference_block_id'] in ids
                    assert f"[Note by {doc.metadata['author']}: {doc.metadata['locator']}]" in text
                elif doc.metadata.get('voice'):
                    assert '[Source quotation in ' in text


@pytest.mark.parametrize('phrase', list(G8_TITLES.values()))
def test_each_g8_title_used_as_a_phrase_keeps_an_existing_named_chapter(monkeypatch, phrase):
    import chapter_evidence
    import retrieval
    class Fetched(Exception):
        pass
    def get_store(*args, **kwargs):
        raise Fetched
    monkeypatch.setattr(retrieval, 'get_vectorstore', get_store)
    with pytest.raises(Fetched):
        chapter_evidence.retrieve_named_chapter(
            f'What does Hobbes say about {phrase.lower()} in Chapter 7 of Leviathan?', 'Thomas Hobbes')
