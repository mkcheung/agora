"""Offline tests for the proposed Gettysburg scope/fetch repair."""
import copy
import json
import socket
from pathlib import Path
from types import SimpleNamespace

import pytest

import chapter_evidence as chapter
import gettysburg_evidence as evidence
import retrieval
from chunking import chunk_paragraphs
from embedding_input import embedding_hash
from reader import load_work, place_notes

ROOT = Path(__file__).resolve().parents[1]
LINCOLN = {'author': 'Abraham Lincoln'}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError('Network request in offline evidence test')
    monkeypatch.setattr(socket.socket, 'connect', blocked)
    monkeypatch.setattr(socket, 'create_connection', blocked)


@pytest.mark.parametrize('question,filters', [
    ('What does Lincoln mean by a new birth of freedom?', LINCOLN),
    ('What did Abraham Lincoln mean by “a new birth of freedom”?', LINCOLN),
    ("Explain Lincoln’s phrase ‘new birth of freedom’.", LINCOLN),
    ('Why did Lincoln call for a new birth of freedom?', LINCOLN),
    ('What does Lincoln say in the Gettysburg Address?', LINCOLN),
    ('Explain the Gettysburg Address.', None),
    ('What does Lincoln mean by a new birth of freedom?', None),
    ('What does Lincoln mean by a new birth of freedom?', {}),
])
def test_clear_positive_scope(question, filters):
    assert evidence.has_gettysburg_scope(question, filters)


@pytest.mark.parametrize('question,filters', [
    ('What does Lincoln mean by a new birth of freedom in the Peoria Speech?', LINCOLN),
    ('Compare the Gettysburg Address and the Second Inaugural Address.', LINCOLN),
    ('What does Lincoln NOT mean by a new birth of freedom?', LINCOLN),
    ('Explain the Gettysburg Address except paragraph 3.', LINCOLN),
    ('Explain paragraph 1 of the Gettysburg Address.', LINCOLN),
    ('Explain new birth of freedom in an unknown work.', LINCOLN),
    ('What does Lincoln say about the Constitution?', LINCOLN),
    ('What does John Locke mean by a new birth of freedom?', {'author':'John Locke'}),
    ('What does John Locke mean by a new birth of freedom?', None),
    ('What does Lincoln mean by a new birth of freedom?', {'author':'Abraham Lincoln','work_id':'pg2654:peoria'}),
    ('Explain a new birth of freedom.', None),
    (None, LINCOLN),
])
def test_ambiguous_conflicting_and_other_filters_defer_without_loading(monkeypatch, question, filters):
    monkeypatch.setattr(evidence, 'load_work', lambda title:pytest.fail('loaded source for ambiguous scope'))
    assert evidence.retrieve_gettysburg(question, filters=filters) is None


class Index:
    def __init__(self, chunks):
        self.namespace = chapter.ACTIVE_NAMESPACE
        self.calls = []
        self.records = {d.id:SimpleNamespace(id=d.id,metadata={**copy.deepcopy(d.metadata),
                        'text':d.page_content,'corpus_version':self.namespace,
                        'embedded_text_sha256':embedding_hash(d)}) for d in chunks}
    def fetch(self, *, ids, namespace):
        self.calls.append((ids,namespace))
        return SimpleNamespace(namespace=self.namespace,
            vectors={i:self.records[i] for i in reversed(ids) if i in self.records})


@pytest.fixture
def installed(monkeypatch):
    docs = place_notes(load_work(evidence.TITLE))
    chunks, ids = chunk_paragraphs(docs)
    index = Index(chunks)
    def similarity(*args, **kwargs):
        pytest.fail('embedded or used dense search for an unmistakable short work')
    monkeypatch.setattr(retrieval, 'get_vectorstore', lambda:SimpleNamespace(index=index,similarity_search=similarity))
    return docs,chunks,ids,index


def test_both_retrieval_routes_return_all_verified_remote_chunks_in_reading_order(installed):
    docs,chunks,ids,index = installed
    for filters in (LINCOLN,None):
        result = retrieval.retrieve('What does Lincoln mean by a new birth of freedom?', filters=filters)
        assert [d.id for d in result] == ids
        assert [d.page_content for d in result] == [d.page_content for d in chunks]
        assert {d.metadata['work_id'] for d in result} == {evidence.WORK_ID}
        assert all(d.metadata['corpus_version'] == chapter.ACTIVE_NAMESPACE for d in result)
        assert all('text' not in d.metadata for d in result)
    assert len(index.calls) == 2 and all(ns == chapter.ACTIVE_NAMESPACE for _,ns in index.calls)
    assert 'a new birth of freedom' in result[-1].page_content


@pytest.mark.parametrize('damage', ['namespace','missing','id','text','author','work_id','source_id','corpus_version','embedded_text_sha256','source_block'])
def test_bad_remote_evidence_fails_explicitly_without_local_or_dense_substitution(installed, damage):
    docs,chunks,ids,index = installed
    if damage == 'namespace':index.namespace='wrong'
    elif damage == 'missing':index.records.pop(ids[0])
    elif damage == 'id':index.records[ids[0]].id='wrong'
    else:index.records[ids[0]].metadata[damage]='wrong'
    with pytest.raises(chapter.ChapterEvidenceError):
        retrieval.retrieve('What does Lincoln mean by a new birth of freedom?', filters=LINCOLN)


def test_small_k_bound_keeps_existing_dense_search(monkeypatch):
    sent=[]
    expected=[object()]
    def similarity(q, **kwargs):sent.append(kwargs);return expected
    monkeypatch.setattr(retrieval,'get_vectorstore',lambda:SimpleNamespace(similarity_search=similarity))
    assert retrieval.retrieve('What does Lincoln mean by a new birth of freedom?',1,LINCOLN) is expected
    assert sent == [{'k':1,'filter':LINCOLN}]


def test_all_168_old_card_scopes_preserve_both_dense_routes():
    cards=json.loads((ROOT/'integrity_data/sheets/sheet-v007.json').read_text())['cards']
    assert len(cards)==168
    for card in cards:
        assert not evidence.has_gettysburg_scope(card['question'])
        assert not evidence.has_gettysburg_scope(card['question'], {'author':card['anchor']['author']})


def test_changed_local_selection_fails_closed(monkeypatch, installed):
    docs,*_=installed
    monkeypatch.setattr(evidence,'load_work',lambda title:docs[:-1])
    with pytest.raises(chapter.ChapterEvidenceError,match='source selection'):
        evidence.retrieve_gettysburg('What does Lincoln mean by a new birth of freedom?',filters=LINCOLN)


@pytest.mark.parametrize('max_chunks', [0, 1, 2, -1])
def test_a_bound_below_three_defers_before_the_corpus_is_parsed(monkeypatch, max_chunks):
    monkeypatch.setattr(evidence, 'load_work', lambda title: pytest.fail('parsed the corpus for a request that must defer'))
    assert evidence.retrieve_gettysburg('What does Lincoln say in the Gettysburg Address?', max_chunks, LINCOLN) is None


def test_a_bound_below_three_defers_even_when_the_selection_has_changed(monkeypatch):
    docs = place_notes(load_work('The Gettysburg Address'))
    monkeypatch.setattr(evidence, 'load_work', lambda title: docs[:-1])
    assert evidence.retrieve_gettysburg('What does Lincoln say in the Gettysburg Address?', 2, LINCOLN) is None
    with pytest.raises(chapter.ChapterEvidenceError, match='selection has changed'):
        evidence.retrieve_gettysburg('What does Lincoln say in the Gettysburg Address?', 3, LINCOLN)


def test_three_chunks_is_the_smallest_bound_that_reads_the_corpus(monkeypatch):
    assert evidence.CHUNKS == 3
    seen = []
    def load(title):
        seen.append(title)
        raise RuntimeError('stop after the corpus read')
    monkeypatch.setattr(evidence, 'load_work', load)
    with pytest.raises(RuntimeError, match='stop after'):
        evidence.retrieve_gettysburg('What does Lincoln say in the Gettysburg Address?', 3, LINCOLN)
    assert seen == [evidence.TITLE]
