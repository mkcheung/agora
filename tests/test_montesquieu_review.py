"""Independent review checks for source dispatch, extraction and old-corpus safety."""

import ast
import hashlib
import json
import re
import socket
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from bs4 import BeautifulSoup
from ebooklib import epub

import parsers

ROOT = Path(__file__).resolve().parents[1]
AUTHOR = "Charles Louis de Secondat, Baron de Montesquieu"
VOLUMES = (
    ("oll837", "oll837-spirit-of-laws-vol-1.epub", "Montesquieu_0171-01.html"),
    ("oll838", "oll838-spirit-of-laws-vol-2.epub", "Montesquieu_0171-02.html"),
)
pytestmark = pytest.mark.usefixtures("require_epubs")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def reject(*_args, **_kwargs):
        pytest.fail("Independent Montesquieu tests must not use the network")
    monkeypatch.setattr(socket, "create_connection", reject)
    monkeypatch.setattr(socket.socket, "connect", reject)


def substituted_book(monkeypatch, replacement=None):
    book = epub.read_epub(str(ROOT / VOLUMES[0][1]))
    original = book.get_metadata
    replacement = replacement or {}
    monkeypatch.setattr(book, "get_metadata", lambda ns, name: replacement.get((ns, name), original(ns, name)))
    monkeypatch.setattr(parsers.epub, "read_epub", lambda _path: book)
    return book


def test_oll_dispatch_uses_audited_metadata_not_a_misleading_filename(monkeypatch, tmp_path):
    substituted_book(monkeypatch)
    docs = parsers.parse_epub(tmp_path / "pg7370.epub", "montesquieu")
    assert {d.metadata["source_id"] for d in docs} == {"oll837"}
    assert {d.metadata["author"] for d in docs} == {AUTHOR}


def test_oll_source_rejects_wrong_registered_profile(monkeypatch):
    substituted_book(monkeypatch)
    with pytest.raises(ValueError, match="Conflicting"):
        parsers.parse_epub(ROOT / VOLUMES[0][1], "mill")


def test_oll_source_rejects_unknown_identifier_despite_familiar_filename(monkeypatch):
    substituted_book(monkeypatch, {("DC", "identifier"): [("unknown-oll-edition", {})]})
    with pytest.raises(ValueError, match="source identifier"):
        parsers.parse_epub(ROOT / VOLUMES[0][1], "montesquieu")


def test_oll_source_rejects_wrong_publisher(monkeypatch):
    substituted_book(monkeypatch, {("DC", "publisher"): [("not-liberty-fund.example", {})]})
    with pytest.raises(ValueError, match="publisher"):
        parsers.parse_epub(ROOT / VOLUMES[0][1], "montesquieu")


def test_oll_source_rejects_conflicting_identifiers(monkeypatch):
    ids = [(value, {}) for value in parsers.OLL_EDITIONS]
    substituted_book(monkeypatch, {("DC", "identifier"): ids})
    with pytest.raises(ValueError, match="Conflicting"):
        parsers.parse_epub(ROOT / VOLUMES[0][1], "montesquieu")


def test_oll_source_rejects_missing_registered_body(monkeypatch):
    book = substituted_book(monkeypatch)
    book.spine = [(key, linear) for key, linear in book.spine
                  if book.get_item_with_id(key).file_name != VOLUMES[0][2]]
    with pytest.raises(ValueError, match="exactly one"):
        parsers.parse_epub(ROOT / VOLUMES[0][1], "montesquieu")


@pytest.fixture(scope="module")
def volumes():
    return {source: parsers.parse_epub(ROOT / filename, "montesquieu")
            for source, filename, _body in VOLUMES}


def test_chapter_variant_and_titleless_chapter_have_correct_boundaries(volumes):
    second = volumes["oll838"]
    variant = [d for d in second if d.metadata.get("book") == "Book XXVI"
               and d.metadata.get("chapter") == 2 and d.metadata["content_type"] != "note"]
    assert len(variant) == 6
    assert any("human" in d.page_content.lower() for d in variant)
    titleless = [d for d in second if d.metadata.get("book") == "Book XXVII"
                 and d.metadata.get("chapter") == 1 and d.metadata["content_type"] != "note"]
    assert titleless and all(not d.metadata.get("chapter_title") for d in titleless)


def test_chapters_and_text_are_not_polluted_by_pagination(volumes):
    chapters = {(d.metadata["book"], d.metadata["chapter"])
                for docs in volumes.values() for d in docs if "chapter" in d.metadata}
    assert len(chapters) == 604
    assert len({book for book, _chapter in chapters}) == 31
    assert all("Edition: current; Page:" not in d.page_content
               for docs in volumes.values() for d in docs)


def test_every_retained_note_attaches_to_its_actual_source_reference(volumes):
    for source, filename, body in VOLUMES:
        docs = volumes[source]
        book = epub.read_epub(str(ROOT / filename))
        item = next(item for item in book.get_items() if item.file_name == body)
        soup = BeautifulSoup(item.get_content(), "html.parser")
        positions = {id(node): number for number, node in enumerate(soup.descendants, 1)}
        doc_by_position = {d.metadata["source_block"]: d for d in docs}
        doc_by_id = {d.metadata["block_id"]: d for d in docs}
        links = {urlsplit(a["href"]).fragment: a for a in soup.select("a.footnote-link[href]")}
        for note in (d for d in docs if d.metadata["content_type"] == "note"):
            ref = links[note.metadata["source_anchor"]]
            parent = next(node for node in ref.parents if positions.get(id(node)) in doc_by_position)
            actual_owner = doc_by_position[positions[id(parent)]]
            assert note.metadata["reference_block_id"] == actual_owner.metadata["block_id"]
            assert note.metadata["reference_block_id"] in doc_by_id


def test_verse_and_bibliographical_closers_survive(volumes):
    text = "\n".join(d.page_content for docs in volumes.values() for d in docs)
    assert "Ut esse Phœbi dulcius lumen solet\nJamjam cadentis." in text
    assert "Mart. lib. 4, ep. 55." in text
    assert "DELIGHT of human kind" in text
    assert "Ovid Metam." in text
    assert "In nova fert animus mutatas dicere formas" in text
    assert "Virgil." in text
    assert "Tacit. in Agric." not in text  # belongs to the excluded D'Alembert eulogium
    assert "Edition: current; Page:" not in text


def test_every_retained_note_preserves_its_source_text(volumes):
    for source, filename, body in VOLUMES:
        book = epub.read_epub(str(ROOT / filename))
        item = next(item for item in book.get_items() if item.file_name == body)
        soup = BeautifulSoup(item.get_content(), "html.parser")
        for note in (d for d in volumes[source] if d.metadata["content_type"] == "note"):
            original = soup.find(id=note.metadata["source_anchor"])
            for noise in original.select(".pb, a.footnote-link, a[href$='_ref']"):
                noise.decompose()
            expected = re.sub(r"\s+", "", original.get_text())
            assert re.sub(r"\s+", "", note.page_content) == expected, note.metadata["source_anchor"]


def _graph_wiring_dumps(current_source):
    baseline = subprocess.check_output(["git", "show", "80b4490:philosophy_query.py"], cwd=ROOT, text=True)
    expected = ast.parse(baseline)
    current = ast.parse(current_source)
    from g9_graph_scope import remove_approved_routing_connection, remove_display_guards
    if not remove_approved_routing_connection(current):
        return 'Unapproved classifier routing connection',ast.dump(expected)
    if not remove_display_guards(current):
        return 'Unapproved display guards',ast.dump(expected)
    # G7's accepted changes (CORPUS_G7_PLAN.md): its eleven authors, and two scope strings.
    g7_authors = {"Frederick Douglass", "Olaudah Equiano", "David Walker", "Thomas Clarkson", "John Milton",
                  "Henry David Thoreau", "Sarah Grimké", "Margaret Fuller", "Harriet Taylor Mill",
                  "William Kingdon Clifford", "William James"}
    g7_authors |= {"Alexander Hamilton", "James Madison", "John Jay", "Abraham Lincoln",
                   "Stephen A. Douglas", "John Adams", "Daniel Leonard", "Henry Highland Garnet",
                   "Federal Convention of 1787", "First Federal Congress"}
    g7_authors |= {"James Sullivan", "James Winthrop", "Elbridge Gerry", "Oliver Ellsworth", "Maryland Landholder",
                   "William Williams", "Roger Sherman", "New York Cato", "New York Caesar", "Abraham Yates Jr.",
                   "Samuel Chase", "Luther Martin", "Spencer Roane", "Hugh Williamson", "Mercy Otis Warren",
                   "Noah Webster", "Melancton Smith", "Pelatiah Webster", "Tench Coxe", "James Wilson",
                   "John Dickinson", "Alexander Contee Hanson", "Edmund Randolph", "Federal Farmer",
                   "George Mason", "James Iredell", "David Ramsay"}
    g7_strings = {
        "Authors from the corpus that the questions names or clearly refers to; empty if none":
            "Authors from the corpus that the questions names; empty if none",
        "True if the question is in scope as the system prompt defines it: philosophy, the history of moral, "
        "political and religious ideas, or the listed authors, their works and their lives":
            "True if the question is philosophical",
        "Agora only answers questions about philosophy and the history of moral and political ideas. ":
            "Agora only answer questions related to philosophy. ",
    }
    for node in ast.walk(current):
        if isinstance(node, ast.Constant) and node.value in g7_strings:
            node.value = g7_strings[node.value]
    for node in current.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "Author" for t in node.targets):
            values = node.value.slice.elts
            node.value.slice.elts = [v for v in values if not (isinstance(v, ast.Constant)
                                                               and (v.value == AUTHOR or v.value in g7_authors))]
        if isinstance(node, ast.ImportFrom) and node.module == "ask":
            node.names = [alias for alias in node.names if alias.name != "citations_verified"]
        if isinstance(node, ast.ImportFrom) and node.module == "reader":
            node.names = [alias for alias in node.names if alias.name != "translation_source"]
    current.body = [node for node in current.body
                    if not (isinstance(node, ast.ImportFrom) and node.module in {"translation_requests", "chapter_evidence", "translation_strength"})]
    for node in expected.body:
        if isinstance(node, ast.ImportFrom) and node.module == "reader":
            node.names = [alias for alias in node.names if alias.name != "strip_added_notes"]
        # Owner decision of 2026-12-11: "Sam Harris" is off the Author list for now. Only this one
        # name is removed, and only from the baseline's Author list.
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "Author" for t in node.targets):
            node.value.slice.elts = [v for v in node.value.slice.elts
                                     if not (isinstance(v, ast.Constant) and v.value == "Sam Harris")]
    # Owner subsequently authorized guards inside these two existing nodes.
    # All graph edges, state fields, other node bodies and model chains outside them stay fixed.
    originals = {node.name: node for node in expected.body if isinstance(node, ast.FunctionDef)}
    current.body = [originals[node.name] if isinstance(node, ast.FunctionDef)
                    and node.name in {"translate", "modernize", "retrieve_author"} else node for node in current.body]
    return ast.dump(current, include_attributes=False), ast.dump(expected, include_attributes=False)


def test_graph_wiring_state_and_other_nodes_are_preserved_after_authorized_guards():
    current, expected = _graph_wiring_dumps((ROOT / "philosophy_query.py").read_text())
    assert current == expected


def test_graph_wiring_guard_still_fails_when_another_author_is_dropped():
    source = (ROOT / "philosophy_query.py").read_text()
    dropped = source.replace('"Voltaire",', "", 1)
    assert dropped != source
    current, expected = _graph_wiring_dumps(dropped)
    assert current != expected


def test_graph_wiring_guard_still_fails_when_sam_harris_is_re_added_or_another_line_changes():
    source = (ROOT / "philosophy_query.py").read_text()
    readded = source.replace('"Adam Smith",', '"Adam Smith", "Sam Harris",', 1)
    changed = source.replace("max_results=3", "max_results=4", 1)
    for mutated in (readded, changed):
        assert mutated != source
        current, expected = _graph_wiring_dumps(mutated)
        assert current != expected


def test_existing_g6_text_and_embedding_inputs_match_the_frozen_baseline():
    from embedding_input import embedding_hash
    from ingest import prepare_records
    from scripts.corpus_snapshot import record_hashes

    prepared = prepare_records()[0]
    golden = json.loads((ROOT / "tests/golden/g6_hashes.json").read_text())
    actual = record_hashes(prepared)
    assert len(golden) == 14956
    assert {key: actual.get(key) for key in golden} == golden
    old_embedding_code = subprocess.check_output(["git", "show", "80b4490:embedding_input.py"], cwd=ROOT)
    assert (ROOT / "embedding_input.py").read_bytes() == old_embedding_code
    # The tracked golden and unchanged embedding code provide the portable check.
    # The local full SHA-256 manifest adds a direct check during this implementation.
    baseline_path = ROOT / "reports/montesquieu-baseline.json"
    if not baseline_path.is_file():
        return
    baseline = json.loads(baseline_path.read_text())["records"]
    chunks = {d.metadata["passage_id"]: d for d in prepared}
    assert len(baseline) == 14956 and set(baseline) <= set(chunks)
    for passage_id, old in baseline.items():
        doc = chunks[passage_id]
        assert hashlib.sha256(doc.page_content.encode()).hexdigest() == old["text"], passage_id
        assert embedding_hash(doc) == old["embedding"], passage_id
