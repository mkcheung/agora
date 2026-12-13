"""G7's works on the code Montesquieu brought: titles, section labels, named chapters, citation locators.

Offline: no model, embedding or vector call. The named-chapter test serves the records ingest would upload.
"""
import copy
import socket
from types import SimpleNamespace

import pytest

import ask
import chapter_evidence as evidence
import ingest
import reader
from chunking import chunk_paragraphs
from translation_requests import resolve_section_request, resolve_work_title

G7 = ("pg202", "pg15399", "pg16516", "pg10611", "pg608", "pg71", "pg69485", "pg8642", "pg73404", "pg50189", "pg26659")
pytestmark = pytest.mark.usefixtures("require_epubs")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("network access in an offline test")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


@pytest.fixture(scope="module")
def prepared():
    chunks, ids, report = ingest.prepare_records()
    return dict(zip(ids, chunks)), report["corpus_version"]


@pytest.fixture(scope="module")
def g7_works():
    return {title: docs for title, docs in reader.prep_cache_for_translation().items()
            if docs and docs[0].metadata["source_id"] in G7}


def test_every_g7_title_resolves_as_translate_reads_it(g7_works):
    catalog = reader.prep_cache_for_translation()
    assert len(g7_works) == 22  # Walker's file now also contains Garnet's own title.
    for title, docs in g7_works.items():
        author = docs[0].metadata["author"]
        for asked in (title, f"{author}: {title}", f"{author.split()[-1]}: {title}"):
            assert resolve_work_title(asked, catalog).title == title, asked


def test_every_g7_section_label_copied_whole_opens_that_section(g7_works):
    for title, docs in g7_works.items():
        paragraphs = reader.place_notes(list(docs))
        sections = reader.list_sections(paragraphs)
        for section in sections:
            result = resolve_section_request(section.label, paragraphs, sections,
                                             original_question=f"Translate {section.label} of {title}")
            assert result.status == "defer" or result.section_ids == (section.id,), (title, section.label, result)


def test_every_g7_section_is_exactly_the_records_ingest_uploads(g7_works, prepared):
    """chapter_evidence fetches a named chapter by the reader's chunk IDs and refuses any record whose
    text or metadata differs, so the two routes must agree for every section, voice prefixes included."""
    records, _ = prepared
    for title, docs in g7_works.items():
        paragraphs = reader.place_notes(list(docs))
        for section in reader.list_sections(paragraphs):
            chunks, ids = chunk_paragraphs(paragraphs[section.start:section.end])
            for ident, chunk in zip(ids, chunks):
                record = records[ident]
                assert record.page_content == chunk.page_content, ident
                assert {k: record.metadata.get(k) for k in chunk.metadata} == chunk.metadata, ident


class IngestIndex:
    """Serves the records ingest would upload, as Pinecone returns them."""

    def __init__(self, records, namespace):
        self.records, self.namespace, self.fetched = records, namespace, 0

    def fetch(self, *, ids, namespace):
        self.fetched += 1
        return SimpleNamespace(namespace=namespace, vectors={
            i: SimpleNamespace(id=i, metadata={**copy.deepcopy(self.records[i].metadata), "text": self.records[i].page_content})
            for i in ids if i in self.records})


@pytest.mark.parametrize("question", ["What does Douglass describe in Chapter 10 of My Bondage and My Freedom?",
                                      "Explain Chapter 10 of My Bondage and My Freedom"])
def test_a_named_g7_chapter_is_fetched_whole_from_the_uploaded_records(monkeypatch, prepared, question):
    import retrieval
    records, namespace = prepared
    index = IngestIndex(records, namespace)
    monkeypatch.setattr(retrieval, "get_vectorstore", lambda *a, **k: SimpleNamespace(index=index))
    monkeypatch.setattr(evidence, "ACTIVE_NAMESPACE", namespace)
    docs = evidence.retrieve_named_chapter(question, "Frederick Douglass")
    assert docs and index.fetched == 1
    assert {d.metadata["locator"].split(", paragraph")[0] for d in docs if d.metadata["content_type"] != "note"} == {
        "Life as a Slave, Chapter 10"}


def test_a_quoted_block_keeps_its_voice_in_the_verified_locator(prepared):
    """The answer model sees 'Quoted in ...' as the locator, and the citation check accepts only that locator:
    an answer that drops the prefix fails verification (and modernize then withholds it)."""
    records, _ = prepared
    quoted = next(d for d in records.values() if d.metadata.get("voice") == "quotation"
                  and d.metadata["source_id"] == "pg202" and d.metadata["content_type"] == "prose")
    assert quoted.metadata["locator"].startswith("Quoted in ")
    context = ask.assemble_context([quoted])
    assert f'"locator": "{quoted.metadata["locator"]}"' in context
    index = ask.build_verification_index([quoted])
    words = " ".join(quoted.page_content.split()[:8])
    fields = {k: quoted.metadata[k] for k in ("author", "work", "passage_id")}
    fields.update({k: int(quoted.metadata[k]) if k in quoted.metadata else None for k in ("chapter", "section")})
    exact = ask.Citation(**fields, quote=words, locator=quoted.metadata["locator"])
    stripped = ask.Citation(**fields, quote=words, locator=quoted.metadata["locator"].removeprefix("Quoted in "))
    assert [r["status"] for r in ask.verify_citations(index, [exact])] == ["ok"]
    assert [r["status"] for r in ask.verify_citations(index, [stripped])] != ["ok"]


def test_the_answer_prompt_still_asks_for_the_whole_locator():
    """G7's "Quoted in" and "Document in" voices reach the reader only through the locator the answer
    model copies; this is the instruction that makes it copy the prefix."""
    assert "Copy the ENTIRE locator" in ask.sys_message_input


class Reached(Exception):
    """The question passed every check of retrieve_named_chapter and asked the index for the chapter."""


@pytest.mark.parametrize("question, author, expected", [
    # G7 titles that are also ordinary phrases, in questions that name the author's own work (F0-3)
    ("What does Hobbes say about the ethics of belief in Chapter 7 of Leviathan?", "Thomas Hobbes", "fetched"),
    ("What does Hobbes say about the dilemma of determinism in Chapter 21 of Leviathan?", "Thomas Hobbes", "fetched"),
    ("What does Spinoza say about the ethics of religion in Chapter 14 of A Theologico-Political Treatise?",
     "Benedictus de Spinoza", "fetched"),
    ("What does Voltaire say about the will to believe in Chapter 6 of A Treatise on Toleration?", "Voltaire", "fetched"),
    ("What does Douglass say about the will to believe in Chapter 10 of My Bondage and My Freedom?",
     "Frederick Douglass", "fetched"),
    # without the author's own work named, another title still means the ordinary search
    ("What does Hobbes say about the will to believe in Chapter 13?", "Thomas Hobbes", None),
    ("What does Hobbes say in Chapter 10 of My Bondage and My Freedom?", "Thomas Hobbes", None),
    # a chapter number that belongs to another title is never given to the author's own work
    ("Does Douglass answer Leviathan chapter 13 in My Bondage and My Freedom?", "Frederick Douglass", None),
    (("Does My Bondage and My Freedom chapter 7 echo The Interesting Narrative of the Life of Olaudah Equiano, "
      "or Gustavus Vassa, the African?"), "Olaudah Equiano", None),
])
def test_g7_titles_used_as_phrases_keep_the_named_chapter(monkeypatch, question, author, expected):
    import retrieval

    def fetch_attempted(*args, **kwargs):
        raise Reached
    monkeypatch.setattr(retrieval, "get_vectorstore", fetch_attempted)
    try:
        result = evidence.retrieve_named_chapter(question, author)
    except Reached:
        result = "fetched"
    assert result == expected
