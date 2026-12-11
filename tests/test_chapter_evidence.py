"""Offline contracts for bounded chapter fetches; no embeddings or provider calls."""

import copy
import socket
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

import chapter_evidence as evidence
from chunking import chunk_paragraphs
from embedding_input import embedding_hash
from reader import list_sections, load_work, place_notes, prep_cache_for_translation
from translation_requests import resolve_section_request

TITLE = "The Spirit of Laws"
AUTHOR = "Charles Louis de Secondat, Baron de Montesquieu"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("No network allowed in chapter evidence tests")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


def paragraph(number, *, chapter=1, book="Book I", work=TITLE, author=AUTHOR, text=None):
    return Document(page_content=text or f"Verbatim paragraph {number}.", metadata={
        "author": author, "work": work, "source_id": "source", "work_id": "work",
        "block_id": f"block-{number}", "source_href": "chapter.xhtml", "source_block": number,
        "locator": f"{book}, Chapter {chapter}, paragraph {number}", "content_type": "prose",
        "book": book, "chapter": chapter, "paragraph": number,
    })


class FakeIndex:
    def __init__(self, chunks):
        self.calls = []
        self.namespace = evidence.ACTIVE_NAMESPACE
        self.records = {doc.id: SimpleNamespace(id=doc.id, metadata={
            **copy.deepcopy(doc.metadata), "text": doc.page_content,
            "corpus_version": evidence.ACTIVE_NAMESPACE, "embedded_text_sha256": embedding_hash(doc),
        }) for doc in chunks}

    def fetch(self, *, ids, namespace):
        self.calls.append({"ids": list(ids), "namespace": namespace})
        # Deliberately reverse transport order: the helper must restore reader order.
        return SimpleNamespace(namespace=self.namespace,
                               vectors={ident: self.records[ident] for ident in reversed(ids) if ident in self.records})


def install(monkeypatch, docs, *, catalog=None):
    import retrieval
    chunks, ids = chunk_paragraphs(place_notes(list(docs)))
    index = FakeIndex(chunks)
    monkeypatch.setattr(evidence, "prep_cache_for_translation", lambda: catalog or {TITLE: tuple(docs)})
    monkeypatch.setattr(retrieval, "get_vectorstore", lambda: SimpleNamespace(index=index))
    return index, chunks, ids


def test_fetches_remote_records_in_reader_order_with_notes_and_without_cache_mutation(monkeypatch):
    docs = [paragraph(1, text="x" * 2300), paragraph(2)]
    docs.append(Document(page_content="An author's actual note.", metadata={
        **docs[0].metadata, "content_type": "note", "block_id": "note-1", "reference_block_id": "block-1"}))
    before = copy.deepcopy(docs)
    index, chunks, ids = install(monkeypatch, docs)
    index.records[ids[0]].metadata["remote_only"] = "preserved"
    result = evidence.retrieve_named_chapter("Explain Book I Chapter I", AUTHOR)
    assert [doc.id for doc in result] == ids
    assert [doc.page_content for doc in result] == [doc.page_content for doc in chunks]
    assert result[0].metadata["remote_only"] == "preserved"
    assert docs == before
    assert index.calls == [{"ids": ids, "namespace": evidence.ACTIVE_NAMESPACE}]


@pytest.mark.parametrize("question", ["What does liberty mean?", "Explain Chapter I", "Explain Book I",
    "Explain Book I Chapter I paragraph 1", "Explain Book I Chapter I §1", "Explain Book I chapters I to II"])
def test_ineligible_requests_never_fetch(monkeypatch, question):
    docs = [paragraph(1), paragraph(2, chapter=2), paragraph(3, book="Book II")]
    index, _, _ = install(monkeypatch, docs)
    assert evidence.retrieve_named_chapter(question, AUTHOR) is None
    assert not index.calls


def test_single_chapter_container_is_not_an_explicit_chapter_request(monkeypatch):
    index, _, _ = install(monkeypatch, [paragraph(1)])
    assert evidence.retrieve_named_chapter("Explain Book I", AUTHOR) is None
    assert evidence.retrieve_named_chapter("Explain Book I Chapter I", "Unknown Author") is None
    assert not index.calls


def test_public_similarity_retrieval_contract_is_unchanged(monkeypatch):
    import retrieval
    calls = []
    documents = [paragraph(1)]
    def similarity_search(question, *, k, filter):
        calls.append((question, k, filter))
        return documents
    monkeypatch.setattr(retrieval, "get_vectorstore", lambda: SimpleNamespace(similarity_search=similarity_search))
    assert retrieval.retrieve("A public question") is documents
    assert calls == [("A public question", 8, None)]


def test_multiple_author_works_require_one_exact_known_title(monkeypatch):
    docs = [paragraph(1)]
    other = [paragraph(2, work="Another Work")]
    index, _, ids = install(monkeypatch, docs, catalog={TITLE: docs, "Another Work": other})
    assert evidence.retrieve_named_chapter("Explain Book I Chapter I", AUTHOR) is None
    assert evidence.retrieve_named_chapter(f"Explain Book I Chapter I of {TITLE}", AUTHOR)[0].id == ids[0]
    assert evidence.retrieve_named_chapter(f"Compare {TITLE} and Another Work, Book I Chapter I", AUTHOR) is None
    assert len(index.calls) == 1


@pytest.mark.parametrize("question", [
    "Explain Book I Chapter I of Montesquieu's Persian Letters",
    "Explain Montesquieu's Arbitrary Unlisted Work, Book I Chapter I",
    "Explain Book I Chapter I of Arbitrary Unlisted Work",
    "Explain Book I Chapter I from arbitrary unlisted work",
    "Explain Book I Chapter I in Arbitrary Unlisted Work",
    "In Arbitrary Unlisted Work, explain Book I Chapter I",
    "Explain Book I Chapter I of a work called Unlisted Ideas",
    "Explain the work Arbitrary Unlisted Title, Book I Chapter I",
    "Explain Book I Chapter I of Locke's work",
])
def test_unknown_explicit_work_scopes_do_not_inherit_the_authors_only_work(monkeypatch, question):
    index, _, _ = install(monkeypatch, [paragraph(1)])
    assert evidence.retrieve_named_chapter(question, AUTHOR) is None
    assert not index.calls


def test_known_work_by_another_author_does_not_inherit_selected_authors_work(monkeypatch):
    docs = [paragraph(1)]
    other = [paragraph(2, work="On Liberty", author="John Stuart Mill")]
    index, _, _ = install(monkeypatch, docs, catalog={TITLE: docs, "On Liberty": other})
    assert evidence.retrieve_named_chapter("Explain Book I Chapter I of On Liberty", AUTHOR) is None
    assert not index.calls


@pytest.mark.parametrize("limit", ["chars", "chunks"])
def test_above_either_bound_never_fetches(monkeypatch, limit):
    docs = [paragraph(1, text="x" * (evidence.MAX_CHARS + 1))] if limit == "chars" else [paragraph(n) for n in range(101)]
    index, _, _ = install(monkeypatch, docs)
    assert evidence.retrieve_named_chapter("Explain Book I Chapter I", AUTHOR) is None
    assert not index.calls


@pytest.mark.parametrize("damage", ["namespace", "missing", "id", "text", "source", "corpus", "embedding"])
def test_remote_integrity_failures_are_explicit_without_local_substitution(monkeypatch, damage):
    index, _, ids = install(monkeypatch, [paragraph(1)])
    record = index.records[ids[0]]
    if damage == "namespace":
        index.namespace = "wrong-namespace"
    elif damage == "missing":
        index.records.clear()
    elif damage == "id":
        record.id = "wrong-id"
    else:
        key = {"text": "text", "source": "source_id", "corpus": "corpus_version", "embedding": "embedded_text_sha256"}[damage]
        record.metadata[key] = "wrong"
    with pytest.raises(evidence.ChapterEvidenceError):
        evidence.retrieve_named_chapter("Explain Book I Chapter I", AUTHOR)


def test_old_hume_section_request_defers_but_smith_actual_chapter_can_fetch(monkeypatch):
    catalog = prep_cache_for_translation()
    monkeypatch.setattr(evidence, "prep_cache_for_translation", lambda: catalog)
    import retrieval
    monkeypatch.setattr(retrieval, "get_vectorstore", lambda: pytest.fail("Fetched a section without chapter metadata"))
    assert evidence.retrieve_named_chapter("Explain Section IV, Part I of An Enquiry Concerning Human Understanding", "David Hume") is None
    title = "The Theory of Moral Sentiments, 1777 Text"
    paragraphs = place_notes(load_work(title))
    sections = list_sections(paragraphs)
    portion = "Part I, Section I, Chapter I"
    selected = resolve_section_request(portion, paragraphs, sections)
    section = next(s for s in sections if s.id == selected.section_ids[0])
    chunks, ids = chunk_paragraphs(paragraphs[section.start:section.end])
    index = FakeIndex(chunks)
    monkeypatch.setattr(retrieval, "get_vectorstore", lambda: SimpleNamespace(index=index))
    result = evidence.retrieve_named_chapter(f"Explain {portion} of {title}", "Adam Smith")
    assert [doc.id for doc in result] == ids


@pytest.mark.parametrize("portion", ["Book XI Chapter VI", "Book XX Chapter II", "Book XV Chapter V"])
def test_real_named_chapters_fetch_every_expected_block_and_chunk(monkeypatch, portion):
    import retrieval
    paragraphs = place_notes(load_work(TITLE))
    before = copy.deepcopy(paragraphs)
    sections = list_sections(paragraphs)
    selection = resolve_section_request(portion, paragraphs, sections)
    section = next(s for s in sections if s.id == selection.section_ids[0])
    blocks = paragraphs[section.start:section.end]
    chunks, ids = chunk_paragraphs(blocks)
    if portion == "Book XI Chapter VI":
        assert len(chunks) == 74
    index = FakeIndex(chunks)
    monkeypatch.setattr(retrieval, "get_vectorstore", lambda: SimpleNamespace(index=index))
    result = evidence.retrieve_named_chapter(f"Explain {portion} of {TITLE}", AUTHOR)
    assert [doc.id for doc in result] == ids
    assert [doc.page_content for doc in result] == [doc.page_content for doc in chunks]
    assert {doc.metadata["block_id"] for doc in result} == {doc.metadata["block_id"] for doc in blocks}
    assert paragraphs == before


@pytest.mark.parametrize("question", [
    "Why does Montesquieu separate legislative, executive and judicial power in Book XI, Chapter VI?",
    "According to Montesquieu's Book XX, Chapter II, how does commerce encourage peace, and what qualification does he make?",
    "In Book XV, Chapter V, does Montesquieu sincerely endorse the arguments for enslaving Africans, or is he exposing their absurdity?",
])
def test_planned_named_chapter_questions_remain_eligible(monkeypatch, question):
    import retrieval
    paragraphs = place_notes(load_work(TITLE))
    sections = list_sections(paragraphs)
    selection = resolve_section_request("", paragraphs, sections, original_question=question)
    section = next(s for s in sections if s.id == selection.section_ids[0])
    chunks, ids = chunk_paragraphs(paragraphs[section.start:section.end])
    index = FakeIndex(chunks)
    monkeypatch.setattr(retrieval, "get_vectorstore", lambda: SimpleNamespace(index=index))
    assert [doc.id for doc in evidence.retrieve_named_chapter(question, AUTHOR)] == ids
