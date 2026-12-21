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


# --- Track B 5.0: --no-new-sources, for a re-upload that adds no books ---

CARD = {'card_id': 'c1', 'expected_behavior': 'answer', 'question': 'q?',
        'anchor': {'author': 'Author A', 'block_id': 'b1', 'corpus_version': 'v', 'text': 't'}, 'key_points': []}


def one_card_sheet(tmp_path):
    (tmp_path / 'sheet.json').write_text(json.dumps({'cards': [CARD, dict(CARD, card_id='h', holdout=True)]}), encoding='utf-8')


def test_no_new_sources_runs_the_replay_without_probes(replay_env, monkeypatch, tmp_path, capsys):
    one_card_sheet(tmp_path)
    seen = []
    monkeypatch.setattr(rr, 'replay', lambda cards, old, new, sources: seen.append(([c['card_id'] for c in cards], old, new, sources)) or [])
    monkeypatch.setattr(rr, 'summary', lambda rows, new_books=True: f'summary new_books={new_books}')
    monkeypatch.setattr(rr, 'probe_specs', lambda *a, **k: pytest.fail('probe_specs called'))
    monkeypatch.setattr(rr, 'probe_summary', lambda p: pytest.fail('probe_summary called'))
    out = tmp_path / 'out.json'
    replay_env('--no-new-sources', '--out', str(out))
    assert seen == [(['c1'], 'old', 'new', set())]  # the holdout card is not replayed
    assert replay_env.paid == []  # run_probes was never called
    assert json.loads(out.read_text(encoding='utf-8')) == {'no_new_sources': True, 'cards': [], 'author_probes': []}
    printed = capsys.readouterr().out
    assert 'summary new_books=False' in printed and 'author probes: skipped' in printed


def test_no_new_sources_accepts_zero_expected_works(replay_env, monkeypatch, tmp_path):
    one_card_sheet(tmp_path)
    monkeypatch.setattr(rr, 'replay', lambda *a: replay_env.paid.append('replay') or [])
    monkeypatch.setattr(rr, 'summary', lambda rows, new_books=True: 'summary')
    replay_env('--no-new-sources', '--expected-new-works', '0')
    assert replay_env.paid == ['replay']


def test_no_new_sources_refuses_a_sheet_with_no_cards_to_replay(replay_env, monkeypatch, tmp_path):
    monkeypatch.setattr(rr, 'replay', lambda *a: replay_env.paid.append('replay') or [])
    with pytest.raises(ValueError, match='No non-holdout answer cards'):
        replay_env('--no-new-sources')  # the fixture's sheet has no cards
    (tmp_path / 'sheet.json').write_text(json.dumps({'cards': [dict(CARD, holdout=True)]}), encoding='utf-8')
    with pytest.raises(ValueError, match='No non-holdout answer cards'):
        replay_env('--no-new-sources')
    assert replay_env.paid == []


def test_no_new_sources_summary_says_new_book_count_is_not_measured():
    row = {'card_id': 'c1', **{f'{l}_{r}{s}': 1 for l in ('old', 'new') for r in ('all', 'author') for s in ('', '_same_text')},
           'new_all_new_books': 0, 'new_author_new_books': 0}
    assert rr.summary([row]).count('new-book chunks in these top-8s: 0') == 2  # --new-sources output unchanged
    unmeasured = rr.summary([row], new_books=False)
    assert unmeasured.count('new-book chunks in these top-8s: n/a (--no-new-sources)') == 2
    assert ': 0' not in unmeasured


@pytest.mark.parametrize('argv,message', [
    (['--no-new-sources', '--new-work-ids', 'srcA:main'], '--new-work-ids needs --new-sources'),
    (['--no-new-sources', '--new-work-ids', ''], '--new-work-ids needs --new-sources'),
    (['--no-new-sources', '--expected-new-works', '1'], '--expected-new-works must be 0 or absent'),
    (['--no-new-sources', '--expected-new-works', '-1'], '--expected-new-works must be 0 or absent'),
    (['--no-new-sources', '--new-sources', 'srcA'], 'not allowed with argument'),
    (['--new-sources', 'srcA', '--no-new-sources'], 'not allowed with argument'),
])
def test_no_new_sources_conflicts_exit_2_before_any_paid_call(replay_env, capsys, argv, message):
    with pytest.raises(SystemExit) as stop:
        replay_env(*argv)
    assert stop.value.code == 2
    assert replay_env.paid == []
    assert message in capsys.readouterr().err


def test_neither_new_sources_flag_exits_2(replay_env, capsys):
    with pytest.raises(SystemExit) as stop:
        replay_env()
    assert stop.value.code == 2
    assert replay_env.paid == []
    assert 'one of the arguments --new-sources --no-new-sources is required' in capsys.readouterr().err


@pytest.mark.parametrize('value', ['', ',', ' '])
def test_an_empty_new_sources_value_still_raises(replay_env, value):
    with pytest.raises(ValueError, match='New source probes missing'):
        replay_env('--new-sources', value)
    assert replay_env.paid == []


def test_no_new_sources_end_to_end_with_the_real_replay(monkeypatch, tmp_path, capsys):
    """The real replay() and summary() on a fake store whose hits all come from a book no one declared new."""
    calls = []
    hit = Document(page_content='t', metadata={'block_id': 'b1', 'corpus_version': 'v', 'source_id': 'pgUNDECLARED'})
    store = SimpleNamespace(embeddings=SimpleNamespace(embed_query=lambda q: calls.append('embed') or [0.0]),
                            similarity_search_by_vector_with_score=lambda v, k, filter=None, namespace=None:
                                calls.append(namespace) or [(hit, 1.0)] * k)
    monkeypatch.setattr(rr, 'get_vectorstore', lambda namespace=None: store)
    monkeypatch.setattr(rr, 'run_probes', lambda *a: pytest.fail('run_probes called'))
    sheet, out = tmp_path / 'sheet.json', tmp_path / 'out.json'
    sheet.write_text(json.dumps({'cards': [CARD]}), encoding='utf-8')
    monkeypatch.setattr('sys.argv', ['replay_retrieval.py', 'old', 'new', '--sheet', str(sheet), '--no-new-sources', '--out', str(out)])
    rr.main()
    assert calls == ['embed', 'old', 'old', 'new', 'new']  # one embedding, two routes per namespace
    printed = capsys.readouterr().out
    assert printed.count('found 1/1 -> 1/1') == 2 and printed.count('lost []') == 2
    assert printed.count('new-book chunks in these top-8s: n/a (--no-new-sources)') == 2
    report = json.loads(out.read_text(encoding='utf-8'))
    assert report['no_new_sources'] is True and report['author_probes'] == []
    assert [r['card_id'] for r in report['cards']] == ['c1']
