"""Edition extraction and exact G6 preservation, with no network/model calls."""
import hashlib
import json
import re
import socket
import subprocess
from pathlib import Path
from zipfile import ZipFile

import pytest
from bs4 import BeautifulSoup

import ingest
import reader
from embedding_input import embedding_hash
from parsers import MONTESQUIEU_TITLE, parse_epub
from scripts.corpus_snapshot import record_hashes

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Network access in offline corpus tests")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


@pytest.fixture(scope="module")
def volumes():
    return [parse_epub(ROOT / f"oll{n}-spirit-of-laws-vol-{n-836}.epub") for n in (837, 838)]


@pytest.fixture(scope="module")
def prepared(require_epubs):
    return ingest.prepare_records()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def test_every_g6_record_and_embedding_is_unchanged(prepared):
    chunks, _, _ = prepared
    old = json.loads((ROOT / "tests/golden/g6_hashes.json").read_text())
    actual = record_hashes(chunks)
    assert {key: actual.get(key) for key in old} == old
    g7 = ("pg202:", "pg15399:", "pg16516:", "pg10611:", "pg608:", "pg71:",
          "pg69485:", "pg8642:", "pg73404:", "pg50189:", "pg26659:")
    from tests.test_corpus_upgrade import G8_SOURCES, G9_SOURCES
    assert all(key.startswith(("oll837:", "oll838:", *g7, *G8_SOURCES, *G9_SOURCES)) for key in actual.keys() - old.keys())
    inputs = json.loads((ROOT / "tests/golden/g6_embedding_hashes.json").read_text())
    assert {d.metadata['passage_id']: embedding_hash(d) for d in chunks if d.metadata['passage_id'] in old} == inputs


def test_every_g6_reader_input_and_batch_is_unchanged():
    old = json.loads((ROOT / "tests/golden/g6_reader_hashes.json").read_text())
    for title, expected in old.items():
        placed = reader.place_notes(reader.load_work(title))
        actual = {"documents": digest([(d.page_content, d.metadata) for d in placed]),
                      "sections": digest([vars(s) for s in reader.list_sections(placed)]),
                      "batches": digest([[d.metadata['block_id'] for d in batch] for batch in reader.batch_paragraphs(placed)]),
                      "estimate": vars(reader.estimate_translation(placed))}
        assert actual == expected, title


def test_translation_prompt_preserves_note_and_source_rules_with_quantifier_guard():
    baseline = subprocess.check_output(['git', 'show', '80b4490:system_prompts/translate_prose.md'], cwd=ROOT)
    current = (ROOT / 'system_prompts/translate_prose.md').read_bytes()
    addition = (b'\n    Preserve the strength of quantifiers and modal verbs: all is not some,\n'
                b'    universally is not generally, always is not sometimes, and must is not may.\n'
                b'    Keep these distinctions even when a weaker expression sounds more natural.\n'
                b'\n    Keep source paragraphs and separate source notes distinct. Do not introduce\n'
                b'    quotation marks that assign unmarked narration to a reported speaker.\n')
    # G7 adds one paragraph of its own, on period words, slurs and dialect (CORPUS_G7_PLAN.md)
    g7_addition = (b'    Keep the period\'s own words for peoples, such as "negro", "coloured",\n'
                   b'    "mulatto", "sable", "savage" or "Hottentot", even where a modern term\n'
                   b'    exists. Keep slurs exactly as printed, without softening, abbreviating\n'
                   b'    or starring them. Keep the wording of songs and dialect.\n\n')
    g8_addition = (b"\n    Keep supplied source, attribution and note label lines verbatim. Keep each\n"
                   b"    speaker's words attributed to that speaker, and keep quoted opponents as\n"
                   b"    quotations rather than presenting their words as the speaker's own position.\n")
    assert addition in current and g7_addition in current and g8_addition in current
    assert current.replace(addition, b'', 1).replace(g7_addition, b'', 1).replace(g8_addition, b'', 1) == baseline


def test_complete_ordered_structure_and_note_ownership(volumes):
    for docs, total in zip(volumes, (317, 287)):
        chapters = {(d.metadata['book'], d.metadata['chapter']) for d in docs if 'chapter' in d.metadata}
        assert len(chapters) == total
        by_id = {d.metadata['block_id']: d for d in docs}
        assert len(by_id) == len(docs)
        for doc in docs:
            if doc.metadata['content_type'] == 'note':
                owner = by_id[doc.metadata['reference_block_id']]
                assert doc.metadata.get('book') == owner.metadata.get('book')
                assert doc.metadata.get('chapter') == owner.metadata.get('chapter')
        placed = reader.place_notes(docs)
        sections = reader.list_sections(placed)
        assert reader.select_sections(placed, sections, [s.id for s in sections]) == placed
    joined = reader.place_notes(reader.load_work(MONTESQUIEU_TITLE))
    volumes_in_order = list(dict.fromkeys(d.metadata['volume'] for d in joined))
    assert volumes_in_order == ['Volume 1', 'Volume 2']
    exceptional = [d for d in volumes[1] if d.metadata.get('book') == 'Book XXVI'
                   and d.metadata.get('chapter') == 2 and d.metadata['content_type'] != 'note']
    assert len(exceptional) == 6


def test_body_text_is_not_lost_or_duplicated(volumes):
    for volume, docs in enumerate(volumes, 1):
        with ZipFile(ROOT / f'oll{volume+836}-spirit-of-laws-vol-{volume}.epub') as archive:
            soup = BeautifulSoup(archive.read(f'Montesquieu_0171-0{volume}.html'), 'html.parser')
        roots = soup.select('.type-preface') + soup.select('.type-part')
        for root in roots:
            for noise in root.select('h2, .pb, .trailer, a.footnote-link, a[href$="_ref"]'):
                noise.decompose()
        expected = ''.join(root.get_text() for root in roots)
        actual = ''.join(d.page_content for d in docs if d.metadata['content_type'] != 'note')
        assert re.sub(r'\s+', '', actual) == re.sub(r'\s+', '', expected)


def test_attribution_uncertainty_and_epigraph(volumes):
    first, second = volumes
    assert sum(d.metadata['content_type'] == 'note' for d in first) == 703
    assert sum(d.metadata['content_type'] == 'note' for d in second) == 1334
    uncertain = [d for d in first if d.metadata.get('textual_uncertainty')]
    assert len(uncertain) == 3 and all('illegible' in d.page_content for d in uncertain)
    assert any(d.metadata.get('source_anchor', '').endswith('nt_166') for d in second)
    assert not any(d.metadata.get('source_anchor', '').endswith('nt_1335') for d in second)
    epigraph = next(d for d in second if d.metadata.get('heading') == 'EPIGRAPH')
    assert epigraph.page_content.count('In nova fert') == 1
    assert epigraph.page_content.endswith('Ovid Metam.')
    placed = reader.place_notes(reader.load_work(MONTESQUIEU_TITLE))
    assert any(s.label == 'Book XXVIII: Epigraph' for s in reader.list_sections(placed))


def test_replay_never_accepts_zero_probes(monkeypatch):
    from scripts import replay_retrieval as replay
    with pytest.raises(ValueError, match='No author probes'):
        replay.probe_summary([])
    monkeypatch.setattr(replay, 'get_vectorstore', lambda *_: pytest.fail('Opened vector client'))
    with pytest.raises(ValueError, match='missing'):
        replay.author_probes('candidate', {'not-a-registered-source'})
