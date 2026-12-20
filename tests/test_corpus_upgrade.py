"""Corpus safety checks and deliberately versioned offline snapshots."""
import json
from pathlib import Path

import pytest

import ingest
import parsers
from scripts.corpus_snapshot import record_hashes

G6_SOURCES = ('pg989:', 'pg990:', 'pg991:', 'pg992:', 'pg46333:', 'pg49726:',
              'pg3742:', 'pg3743:', 'pg67363:', 'pg58700:')
OLL_SOURCES = ('oll837:', 'oll838:')
G7_SOURCES = ('pg202:', 'pg15399:', 'pg16516:', 'pg10611:', 'pg608:', 'pg71:',
              'pg69485:', 'pg8642:', 'pg73404:', 'pg50189:', 'pg26659:')
G8_SOURCES = ('pg5:', 'pg2:', 'pg1404:', 'pg45205:', 'pg48364:', 'pg2653:', 'pg2654:',
              'pg2655:', 'pg2656:', 'pg2658:', 'pg2659:', 'pg16516:garnet_address:')
G9_SOURCES = ('pg31891:', 'pg47110:')


def test_works_profiles_agree_with_parser_profiles():
    """Each Gutenberg WORKS entry passes the profile parsers.PROFILES names for its source; OLL is Montesquieu."""
    gutenberg = [(w['file'].split('-')[0].removesuffix('.epub'), w['profile']) for w in ingest.WORKS
                 if w['file'].startswith('pg')]
    assert dict(gutenberg) == parsers.PROFILES and len(gutenberg) == len(parsers.PROFILES)
    assert {w['profile'] for w in ingest.WORKS if not w['file'].startswith('pg')} == {'montesquieu'}


def test_golden_corpus(require_epubs):
    expected = json.loads((Path(__file__).parent / 'golden/g9_hashes.json').read_text())
    chunks, _, _ = ingest.prepare_records()
    actual = record_hashes(chunks)
    assert actual == expected


def test_g5_keeps_every_g4_record(require_epubs):
    g4 = json.loads((Path(__file__).parent / 'golden/g4_hashes.json').read_text())
    actual = record_hashes(ingest.prepare_records()[0])
    assert {k: actual.get(k) for k in g4} == g4
    assert all(k.startswith(('pg10616:', 'pg4320:', 'pg5669:', *G6_SOURCES, *OLL_SOURCES, *G7_SOURCES, *G8_SOURCES, *G9_SOURCES))
               for k in set(actual) - set(g4))


def test_g6_keeps_every_g5_record(require_epubs):
    g5 = json.loads((Path(__file__).parent / 'golden/g5_hashes.json').read_text())
    actual = record_hashes(ingest.prepare_records()[0])
    assert {k: actual.get(k) for k in g5} == g5
    assert all(k.startswith((*G6_SOURCES, *OLL_SOURCES, *G7_SOURCES, *G8_SOURCES, *G9_SOURCES)) for k in set(actual) - set(g5))


def test_g7_keeps_every_montesquieu_record(require_epubs):
    """G7 only adds records: every record of the corpus before it (G1-G6 and Montesquieu) is unchanged."""
    before = json.loads((Path(__file__).parent / 'golden/montesquieu_hashes.json').read_text())
    actual = record_hashes(ingest.prepare_records()[0])
    assert {k: actual.get(k) for k in before} == before
    assert all(k.startswith((*G7_SOURCES, *G8_SOURCES, *G9_SOURCES)) for k in set(actual) - set(before))


@pytest.mark.parametrize('field', ['chapter', 'section'])
@pytest.mark.parametrize('value', [True, False, 1.0, 1.5, '1'])
def test_numeric_labels_are_integers(field, value):
    from langchain_core.documents import Document
    d = Document(page_content='Original text.', metadata={key: key for key in ingest.REQUIRED_METADATA})
    d.metadata['passage_id'] = 'test:c0'
    ids = ['test:c0']
    d.metadata[field] = value
    with pytest.raises(ValueError, match='whole number'):
        ingest.validate_records([d], ids[:1])


@pytest.mark.parametrize('field', ['DEFAULT_NAMESPACE', 'ACTIVE_NAMESPACE'])
def test_upload_protects_live_namespace(monkeypatch, field):
    monkeypatch.setattr(ingest, field, 'protected')
    monkeypatch.setattr(ingest, 'remote_index', lambda: pytest.fail('opened network client'))
    with pytest.raises(ValueError, match='default or active'):
        ingest.upload_records([], [], {'corpus_version': 'protected'}, 'protected')


def test_reports_are_write_once_and_partial_paths_differ(tmp_path):
    path = tmp_path / 'report.json'
    ingest.save_report(path, {'a': 1})
    ingest.save_report(path, {'a': 1})
    with pytest.raises(ValueError, match='overwrite'):
        ingest.save_report(path, {'a': 2})
    assert json.loads(path.read_text()) == {'a': 1}
    a = {'corpus_version': 'stage', 'selected_sources': [w['file'] for w in ingest.WORKS]}
    b = dict(a, selected_sources=[ingest.WORKS[0]['file']])
    assert ingest.report_path(a) != ingest.report_path(b)


def test_missing_question_fails_before_upload(monkeypatch, require_epubs):
    monkeypatch.delitem(ingest.QUESTIONS, 'pg11224')
    with pytest.raises(ValueError, match='No verification question'):
        ingest.prepare_records(['pg11224-images-3.epub'])
