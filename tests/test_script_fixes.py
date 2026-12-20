"""scripts/probe_generations.py and scripts/replay_retrieval.py against fake vector stores: no network, no EPUBs."""
import json
import socket
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

import ingest
import parsers
import retrieval
from scripts import probe_generations as probes
from scripts import replay_retrieval as rr


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError('Network access in an offline script test')
    monkeypatch.setattr(socket.socket, 'connect', blocked)
    monkeypatch.setattr(socket, 'create_connection', blocked)


# --- A6: probe_generations embeds each question once ---

class Store:
    """Each embedding differs slightly, as real ones do; a near-tie then swaps with the vector."""
    def __init__(self, tally, namespace_effect):
        self.tally = tally
        self.namespace_effect = namespace_effect
        self.embeddings = SimpleNamespace(embed_query=self.embed)

    def embed(self, question):
        self.tally['embeds'] += 1
        return [self.tally['embeds']]

    def results(self, vector, namespace):
        return [(Document(page_content='x', metadata={'passage_id': f'p{vector[0] % 2}-{self.namespace_effect(namespace)}'}), 1.0)]

    def similarity_search_by_vector_with_score(self, vector, k, filter=None, namespace=None):
        self.tally['searches'] += 1
        return self.results(vector, namespace)

    def similarity_search(self, question, k, filter=None):  # the pre-fix call: embeds inside, once per namespace
        self.tally['searches'] += 1
        return [d for d, _ in self.results(self.embed(question), None)]


def run_probes_script(monkeypatch, tmp_path, effect):
    tally = {'embeds': 0, 'searches': 0}
    monkeypatch.setattr(retrieval, 'get_vectorstore', lambda namespace=None: Store(tally, effect))
    out = tmp_path / 'probe.json'
    monkeypatch.setattr('sys.argv', ['probe_generations.py', 'old-ns', 'new-ns', '--report', str(out)])
    probes.main()
    return json.loads(out.read_text(encoding='utf-8')), tally


def test_identical_namespaces_report_no_change_despite_embedding_noise(monkeypatch, tmp_path):
    report, tally = run_probes_script(monkeypatch, tmp_path, lambda namespace: 'same')
    assert len(report['probes']) == 16
    assert [p['same_set'] for p in report['probes']] == [True] * 16
    assert tally['embeds'] == 16  # was 32: once per namespace
    assert tally['searches'] == 32


def test_a_real_difference_between_namespaces_is_still_reported(monkeypatch, tmp_path):
    report, _ = run_probes_script(monkeypatch, tmp_path, lambda namespace: namespace)
    assert [p['same_set'] for p in report['probes']] == [False] * 16
    assert report['probes'][0]['older'] != report['probes'][0]['newer']


# --- A17: replay_retrieval checks every free argument before the first paid call ---

FAKE_WORKS = [{'file': 'a.epub', 'profile': 'p'}, {'file': 'b.epub', 'profile': 'p'}]
FAKE_DOCS = {'a.epub': [('srcA', 'srcA:main', 'Author A')], 'b.epub': [('srcB', 'srcB:one', 'Author B'), ('srcB', 'srcB:two', 'Author B')]}


@pytest.fixture
def replay_env(monkeypatch, tmp_path):
    monkeypatch.setattr(ingest, 'WORKS', FAKE_WORKS)
    monkeypatch.setattr(ingest, 'verification_question', lambda ref: None if ref['work_id'] == 'srcB:two' else f"question for {ref['work_id']}")
    monkeypatch.setattr(parsers, 'parse_epub', lambda path, profile: [
        Document(page_content='t', metadata={'source_id': s, 'work_id': w, 'author': a}) for s, w, a in FAKE_DOCS[path.name]])
    paid = []
    monkeypatch.setattr(rr, 'replay', lambda *a: paid.append('replay') or [])
    monkeypatch.setattr(rr, 'summary', lambda rows: 'summary')
    monkeypatch.setattr(rr, 'run_probes', lambda ns, specs: paid.append('probes') or [])
    monkeypatch.setattr(rr, 'probe_summary', lambda p: 'probe summary')
    sheet = tmp_path / 'sheet.json'
    sheet.write_text(json.dumps({'cards': []}), encoding='utf-8')

    def run(*argv):
        monkeypatch.setattr('sys.argv', ['replay_retrieval.py', 'old', 'new', '--sheet', str(sheet), *argv])
        rr.main()
    run.paid = paid
    return run


@pytest.mark.parametrize('argv,message', [
    (['--new-sources', 'srcA,typo'], 'New source probes missing'),
    (['--new-sources', 'srcA', '--new-work-ids', 'srcA:main,srcA:nope'], 'New work probes missing'),
    (['--new-sources', 'srcA', '--expected-new-works', '5'], 'Unexpected new-work author probe count'),
    (['--new-sources', 'srcB'], 'Missing author-probe question for srcB:two'),
    (['--new-sources', 'nosuchsource'], 'New source probes missing'),
])
def test_a_bad_argument_fails_before_any_paid_replay(replay_env, argv, message):
    with pytest.raises(ValueError, match=message):
        replay_env(*argv)
    assert replay_env.paid == []


def test_valid_arguments_run_the_replay_then_the_probes(replay_env, tmp_path):
    out = tmp_path / 'out.json'
    replay_env('--new-sources', 'srcA', '--expected-new-works', '1', '--out', str(out))
    assert replay_env.paid == ['replay', 'probes']
    assert json.loads(out.read_text(encoding='utf-8')) == {'cards': [], 'author_probes': []}


def test_probe_specs_content_and_work_filter(replay_env):
    assert rr.probe_specs({'srcA'}) == [('srcA:main', 'Author A', 'question for srcA:main')]
    assert rr.probe_specs({'srcA', 'srcB'}, ['srcB:one']) == [('srcB:one', 'Author B', 'question for srcB:one')]


def test_the_sheet_and_new_sources_are_required(monkeypatch, tmp_path, capsys):
    for argv in (['old', 'new', '--new-sources', 'srcA'], ['old', 'new', '--sheet', str(tmp_path / 's.json')]):
        monkeypatch.setattr('sys.argv', ['replay_retrieval.py', *argv])
        with pytest.raises(SystemExit) as stop:
            rr.main()
        assert stop.value.code == 2
    assert 'required' in capsys.readouterr().err
