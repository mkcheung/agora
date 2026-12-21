import json
import socket
from types import SimpleNamespace

import langchain.chat_models
import pytest
from langchain_core.documents import Document

import ask
import retrieval
from scripts import run_live_checks as smoke
from scripts.run_live_checks import smoke_identity


def test_smoke_cache_cannot_reuse_another_namespace_model_or_code():
    original=smoke_identity('stage-a','model-a','code-a')[1]
    assert original!=smoke_identity('stage-b','model-a','code-a')[1]
    assert original!=smoke_identity('stage-a','model-b','code-a')[1]
    assert original!=smoke_identity('stage-a','model-a','code-b')[1]


# --- the evidence write: ask.verify_citations returns Citation objects, which json cannot write ---

@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError('Network access in an offline smoke-runner test')
    monkeypatch.setattr(socket.socket, 'connect', blocked)
    monkeypatch.setattr(socket, 'create_connection', blocked)


DOCS = [
    Document(page_content='Every man has a property in his own person.',
             metadata={'author': 'John Locke', 'work': 'Second Treatise', 'locator': 'ch. 5, sec. 27', 'passage_id': 'locke-1'}),
    Document(page_content='The sole end for which mankind are warranted in interfering is self-protection.',
             metadata={'author': 'John Stuart Mill', 'work': 'On Liberty', 'locator': 'ch. 1, para. 9', 'passage_id': 'mill-1'}),
]


def cite(doc, quote=None):
    m = doc.metadata
    return ask.Citation(author=m['author'], work=m['work'], locator=m['locator'], passage_id=m['passage_id'],
                        quote=quote or doc.page_content)


def test_checks_as_json_keeps_every_field_and_status():
    checks = ask.verify_citations(ask.build_verification_index(DOCS), [cite(DOCS[0]), cite(DOCS[1], 'not in the passage')])
    assert all(isinstance(r['citation'], ask.Citation) for r in checks)  # why json.dumps failed
    out = smoke.checks_as_json(checks)
    assert [r['status'] for r in out] == ['ok', 'quote not found']
    assert out[0]['citation'] == cite(DOCS[0]).model_dump()
    assert smoke.checks_as_json([{'citation': None, 'status': 'missing citations'}]) == [{'citation': None, 'status': 'missing citations'}]
    json.dumps(out)


def fake_run(monkeypatch, tmp_path, citations):
    """run() with the real ask verification and save_json; only the store and the model are fakes."""
    calls = []
    store = SimpleNamespace(similarity_search=lambda q, k, filter=None: calls.append('search') or list(DOCS))
    monkeypatch.setattr(retrieval, 'get_vectorstore', lambda namespace=None: store)
    answer = ask.ResearchedResponse(Answer='Locke (John Locke, Second Treatise, ch. 5, sec. 27); Mill (John Stuart Mill, On Liberty, ch. 1, para. 9).',
                                    Citations=citations)
    model = SimpleNamespace(with_structured_output=lambda schema, method=None: (lambda prompt_value: calls.append('model') or answer))
    monkeypatch.setattr(langchain.chat_models, 'init_chat_model', lambda name: model)
    return calls


def test_a_passing_run_writes_readable_evidence(monkeypatch, tmp_path, capsys):
    calls = fake_run(monkeypatch, tmp_path, [cite(DOCS[0]), cite(DOCS[1])])
    smoke.run('stage-ns', 'model-x', tmp_path)
    [path] = tmp_path.glob('smoke-*.json')
    report = json.loads(path.read_text(encoding='utf-8'))
    assert report['passed'] is True
    assert [r['case'] for r in report['qa']] == ['cross_author', 'mill', 'burke', 'locke']
    assert all(r['passed'] for r in report['qa'])
    assert report['qa'][0]['checks'][0] == {'citation': cite(DOCS[0]).model_dump(), 'status': 'ok'}
    assert calls.count('model') == 4  # one answer per case; no correction round
    assert 'Four Q&A cases passed for stage-ns / model-x' in capsys.readouterr().out
    smoke.run('stage-ns', 'model-x', tmp_path)  # cached evidence is read back and reused, not re-asked
    assert calls.count('model') == 4


def test_a_failing_case_still_writes_its_evidence_before_stopping(monkeypatch, tmp_path):
    calls = fake_run(monkeypatch, tmp_path, [cite(DOCS[0]), cite(DOCS[1], 'a quote the passage does not hold')])
    with pytest.raises(ValueError, match='Smoke check failed: cross_author'):
        smoke.run('stage-ns', 'model-x', tmp_path)
    [path] = tmp_path.glob('smoke-*.json')
    report = json.loads(path.read_text(encoding='utf-8'))
    assert report['passed'] is False
    [row] = report['qa']
    assert row['case'] == 'cross_author' and row['passed'] is False
    assert [c['status'] for c in row['checks']] == ['ok', 'quote not found']
    assert calls.count('model') == 2  # the answer and its one correction attempt
