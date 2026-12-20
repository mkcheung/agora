"""ingest.verify_namespace against a fake index and vector store: no API clients, no EPUBs."""
import socket
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

import ingest
import retrieval
from chunking import chunk_paragraphs
from embedding_input import embedding_hash

NAMESPACE = "epub-v1-offline-test"
REPORT = {"corpus_version": NAMESPACE, "selected_sources": [w["file"] for w in ingest.WORKS]}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Network access in an offline verification test")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


def prepared():
    """Two works' records, stamped as prepare_records stamps them."""
    paragraphs = [Document(page_content=f"Paragraph {n} of {work}.", metadata={
        "author": author, "work": work, "source_id": source, "work_id": f"{source}:main",
        "block_id": f"{source}:main:b{n}", "locator": f"Chapter 1, paragraph {n}", "source_href": "text.xhtml",
        "source_block": n, "content_type": "paragraph", "chapter": 1})
        for source, author, work in (("pg11224", "John Stuart Mill", "Utilitarianism"),
                                     ("pg3207", "Thomas Hobbes", "Leviathan")) for n in (1, 2)]
    chunks, ids = chunk_paragraphs(paragraphs)
    for chunk in chunks:
        chunk.metadata.update(corpus_version=NAMESPACE, embedded_text_sha256=embedding_hash(chunk))
    return chunks, ids


class Remote:
    """Pinecone as verify_namespace sees it: every stored number comes back as a float."""

    def __init__(self, chunks, ids, counts=None):
        self.records = {i: {k: float(v) if isinstance(v, int) and not isinstance(v, bool) else v
                            for k, v in dict(d.metadata, text=d.page_content).items()} for d, i in zip(chunks, ids)}
        self.counts = list(counts or [len(ids)])
        self.searches = []

    def describe_index_stats(self):  # the last count stays
        count = self.counts.pop(0) if len(self.counts) > 1 else self.counts[0]
        return SimpleNamespace(namespaces={NAMESPACE: SimpleNamespace(vector_count=count)})

    def fetch(self, ids, namespace):
        assert namespace == NAMESPACE
        return SimpleNamespace(vectors={i: SimpleNamespace(metadata=dict(self.records[i])) for i in ids if i in self.records})

    def similarity_search(self, question, k, filter):
        self.searches.append((question, k, filter))
        found = [dict(m) for m in self.records.values() if m["work_id"] == filter["work_id"]][:k]
        return [Document(page_content=m.pop("text"), metadata=m) for m in found]


@pytest.fixture
def remote(monkeypatch):
    chunks, ids = prepared()
    fake = Remote(chunks, ids)
    sleeps = []
    monkeypatch.setattr(ingest, "remote_index", lambda: fake)
    monkeypatch.setattr(retrieval, "get_vectorstore", lambda namespace: fake if namespace == NAMESPACE else None)
    monkeypatch.setattr(ingest.time, "sleep", sleeps.append)
    return chunks, ids, fake, sleeps


def test_a_complete_staging_namespace_returns_the_verification_report(remote):
    chunks, ids, fake, sleeps = remote
    result = ingest.verify_namespace(chunks, ids, REPORT, NAMESPACE, attempts=1)
    assert result == {"namespace": NAMESPACE, "verified_records": 4, "retrieval": [
        {"work_id": f"{source}:main", "question": ingest.QUESTIONS[source],
         "passages": [{"id": f"{source}:main:b{n}:c0", "locator": f"Chapter 1, paragraph {n}",
                       "text": f"Paragraph {n} of {work}."} for n in (1, 2)]}
        for source, work in (("pg11224", "Utilitarianism"), ("pg3207", "Leviathan"))]}
    assert [(k, f) for _, k, f in fake.searches] == [(3, {"work_id": "pg11224:main"}), (3, {"work_id": "pg3207:main"})]
    assert sleeps == []


def test_a_short_count_waits_and_an_extra_or_final_short_count_fails(remote):
    chunks, ids, fake, sleeps = remote
    fake.counts = [3, 4]
    assert ingest.verify_namespace(chunks, ids, REPORT, NAMESPACE, attempts=2, interval=7)["verified_records"] == 4
    assert sleeps == [7]
    for counts, attempts in (([5], 3), ([3, 3], 2)):
        fake.counts = counts
        with pytest.raises(ValueError, match=rf"^Staged count {counts[-1]} != prepared count 4$"):
            ingest.verify_namespace(chunks, ids, REPORT, NAMESPACE, attempts=attempts, interval=7)
    assert sleeps == [7, 7]


@pytest.mark.parametrize("damage, message", [
    (lambda records, ident: records.pop(ident), "Staging is missing prepared vector IDs"),
    (lambda records, ident: records[ident].update(text="changed"), "Round-trip metadata/text mismatch: {ident}"),
    (lambda records, ident: records[ident].update(locator="moved"), "Round-trip metadata/text mismatch: {ident}"),
])
def test_round_trip_differences_fail_before_any_retrieval(remote, damage, message):
    chunks, ids, fake, _ = remote
    damage(fake.records, ids[2])
    with pytest.raises(ValueError, match="^" + message.format(ident=ids[2]) + "$"):
        ingest.verify_namespace(chunks, ids, REPORT, NAMESPACE, attempts=1)
    assert fake.searches == []


def test_misattributed_or_fractional_retrieval_fails(remote, monkeypatch):
    chunks, ids, fake, _ = remote
    search = fake.similarity_search
    monkeypatch.setattr(fake, "similarity_search", lambda q, k, filter: search(q, k, {"work_id": "pg3207:main"}))
    with pytest.raises(ValueError, match="^No correctly attributed retrieval for pg11224:main$"):
        ingest.verify_namespace(chunks, ids, REPORT, NAMESPACE, attempts=1)
    monkeypatch.setattr(fake, "similarity_search",
                        lambda q, k, filter: [Document(page_content=d.page_content, metadata=dict(d.metadata, chapter=1.5))
                                              for d in search(q, k, filter)])
    with pytest.raises(ValueError, match=f"^chapter must be a whole number: {ids[0]}$"):
        ingest.verify_namespace(chunks, ids, REPORT, NAMESPACE, attempts=1)


@pytest.mark.parametrize("namespace, report, attempts, message", [
    ("other", REPORT, 1, "Verification target does not match the prepared corpus"),
    (NAMESPACE, dict(REPORT, selected_sources=REPORT["selected_sources"][:1]), 1, "Verify the full corpus before activation"),
    (NAMESPACE, REPORT, 0, "Verification needs at least one count attempt"),
])
def test_invalid_requests_fail_before_opening_a_client(monkeypatch, namespace, report, attempts, message):
    monkeypatch.setattr(ingest, "remote_index", lambda: pytest.fail("opened the index"))
    chunks, ids = prepared()
    with pytest.raises(ValueError, match=f"^{message}$"):
        ingest.verify_namespace(chunks, ids, report, namespace, attempts=attempts)
