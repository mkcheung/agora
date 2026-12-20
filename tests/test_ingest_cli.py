"""ingest.main's argument rules and the write-once report files: no EPUBs, no API clients, no network."""
import json
import os
import socket

import pytest

import ingest

NAMESPACE = 'epub-v1-offline-cli-test'


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError('Network access in an offline ingest test')
    monkeypatch.setattr(socket.socket, 'connect', blocked)
    monkeypatch.setattr(socket, 'create_connection', blocked)


@pytest.fixture
def cli(monkeypatch, tmp_path):
    """ingest.main with a fake preparation, a fake upload and verify, and reports/ inside tmp_path."""
    report = {'corpus_version': NAMESPACE, 'selected_sources': [w['file'] for w in ingest.WORKS],
              'logical_works': 1, 'sources': [{'file': 'a.epub', 'blocks': 1, 'chunks': 1, 'content_types': {'prose': 1}}]}
    calls = {'upload': [], 'verify': []}
    state = {'retrieval': [{'passage': 'first'}]}
    monkeypatch.setattr(ingest, 'ROOT', tmp_path)
    monkeypatch.setattr(ingest, 'prepare_records', lambda sources=None, **kw: (['chunk'], ['id'], dict(report)))
    monkeypatch.setattr(ingest, 'upload_records', lambda chunks, ids, rep, ns, batch: calls['upload'].append((ns, batch)))
    def verify(chunks, ids, rep, ns):
        calls['verify'].append(ns)
        return {'namespace': ns, 'verified_records': 1, 'retrieval': state['retrieval']}
    monkeypatch.setattr(ingest, 'verify_namespace', verify)

    def run(*argv):
        monkeypatch.setattr('sys.argv', ['ingest.py', *argv])
        ingest.main()
    run.calls, run.state, run.reports = calls, state, tmp_path / 'reports'
    return run


@pytest.mark.parametrize('argv', [['--namespace', NAMESPACE], ['--namespace', NAMESPACE, '--batch-size', '10']])
def test_a_namespace_without_upload_or_verify_is_refused(cli, argv, capsys):
    with pytest.raises(SystemExit) as stop:
        cli(*argv)
    assert stop.value.code == 2
    assert '--namespace is only used with --upload or --verify' in capsys.readouterr().err
    assert cli.calls == {'upload': [], 'verify': []}


@pytest.mark.parametrize('argv', [['--upload'], ['--verify'], ['--upload', '--verify']])
def test_upload_and_verify_still_require_a_namespace(cli, argv, capsys):
    with pytest.raises(SystemExit) as stop:
        cli(*argv)
    assert stop.value.code == 2
    assert 'require an explicit --namespace' in capsys.readouterr().err


def test_an_offline_run_still_prepares_without_a_namespace(cli, capsys):
    cli()
    assert 'Offline preparation only' in capsys.readouterr().out
    assert cli.calls == {'upload': [], 'verify': []}


def test_report_with_upload_also_writes_the_canonical_preparation_receipt(cli, tmp_path):
    copy = tmp_path / 'elsewhere' / 'copy.json'
    cli('--upload', '--namespace', NAMESPACE, '--report', str(copy))
    canonical = cli.reports / f'{NAMESPACE}-preparation.json'
    assert canonical.is_file() and copy.is_file()
    assert canonical.read_bytes() == copy.read_bytes()
    assert cli.calls['upload'] == [(NAMESPACE, 50)]


def test_upload_without_report_writes_the_canonical_receipt(cli):
    cli('--upload', '--namespace', NAMESPACE)
    assert (cli.reports / f'{NAMESPACE}-preparation.json').is_file()


def test_report_alone_writes_only_the_requested_file(cli, tmp_path):
    copy = tmp_path / 'copy.json'
    cli('--report', str(copy))
    assert copy.is_file() and not cli.reports.exists()


def test_a_changed_report_blocks_the_upload_before_any_paid_call(cli):
    cli.reports.mkdir()
    (cli.reports / f'{NAMESPACE}-preparation.json').write_text('{"different": true}\n', encoding='utf-8')
    with pytest.raises(ValueError, match='Refusing to overwrite different report'):
        cli('--upload', '--namespace', NAMESPACE)
    assert cli.calls['upload'] == []


def test_a_verify_rerun_that_differs_is_still_refused(cli):
    # Owner decision A3(a): the first receipt is write-once, even if only the retrieved passages changed.
    cli('--verify', '--namespace', NAMESPACE)
    cli('--verify', '--namespace', NAMESPACE)  # identical rerun: accepted
    cli.state['retrieval'] = [{'passage': 'swapped rank'}]
    with pytest.raises(ValueError, match='Refusing to overwrite different report'):
        cli('--verify', '--namespace', NAMESPACE)
    receipt = json.loads((cli.reports / f'{NAMESPACE}-verification.json').read_text(encoding='utf-8'))
    assert receipt['retrieval'] == [{'passage': 'first'}]


@pytest.mark.parametrize('size,ok', [(0, False), (-5, False), (1, True), (64, True), (65, False), (100, False)])
def test_batch_size_is_between_one_and_sixty_four(cli, size, ok, capsys):
    argv = ['--upload', '--namespace', NAMESPACE, '--batch-size', str(size)]
    if ok:
        cli(*argv)
        assert cli.calls['upload'] == [(NAMESPACE, size)]
    else:
        with pytest.raises(SystemExit) as stop:
            cli(*argv)
        assert stop.value.code == 2 and 'between 1 and 64' in capsys.readouterr().err
        assert cli.calls['upload'] == []


# --- save_report / save_json (A4) ---

def test_save_report_writes_once_and_accepts_an_identical_rerun(tmp_path):
    path = tmp_path / 'r.json'
    ingest.save_report(path, {'a': 1})
    before = path.read_bytes()
    ingest.save_report(path, {'a': 1})
    assert path.read_bytes() == before == b'{\n  "a": 1\n}\n'
    with pytest.raises(ValueError, match='Refusing to overwrite different report'):
        ingest.save_report(path, {'a': 2})
    assert path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ['r.json']


def test_a_leftover_temp_hard_linked_to_the_report_cannot_make_a_different_report_replace_it(tmp_path):
    path = tmp_path / 'r.json'
    ingest.save_report(path, {'a': 1})
    before = path.read_bytes()
    # What a crash between link and unlink leaves behind: a temp that IS the published report.
    for stale_name in ('r.json.tmp', 'r.json.deadbeef.tmp'):
        os.link(path, tmp_path / stale_name)
    with pytest.raises(ValueError, match='Refusing to overwrite different report'):
        ingest.save_report(path, {'a': 2})
    assert path.read_bytes() == before
    assert (tmp_path / 'r.json.tmp').read_bytes() == before


def test_save_report_leaves_no_temp_file_and_keeps_mode_0644(tmp_path):
    old = os.umask(0o022)
    try:
        path = tmp_path / 'sub' / 'r.json'
        ingest.save_report(path, {'a': 1})
        ingest.save_json(tmp_path / 'j.json', {'b': 2})
    finally:
        os.umask(old)
    assert sorted(p.name for p in tmp_path.rglob('*') if p.is_file()) == ['j.json', 'r.json']
    assert path.stat().st_mode & 0o777 == 0o644
    assert (tmp_path / 'j.json').stat().st_mode & 0o777 == 0o644


@pytest.mark.parametrize('writer', [ingest.save_report, ingest.save_json])
def test_a_failed_write_leaves_no_temp_and_no_report(tmp_path, writer):
    with pytest.raises(UnicodeEncodeError):
        writer(tmp_path / 'r.json', {'lone surrogate': '\ud800'})
    assert list(tmp_path.iterdir()) == []


def test_save_json_replaces_and_a_failed_replace_leaves_no_temp(tmp_path, monkeypatch):
    ingest.save_json(tmp_path / 'j.json', {'a': 1})
    ingest.save_json(tmp_path / 'j.json', {'a': 2})
    assert json.loads((tmp_path / 'j.json').read_text(encoding='utf-8')) == {'a': 2}
    (tmp_path / 'blocked').mkdir()
    with pytest.raises(OSError):
        ingest.save_json(tmp_path / 'blocked', {'a': 3})  # replacing a directory with a file fails
    assert sorted(p.name for p in tmp_path.iterdir()) == ['blocked', 'j.json']
