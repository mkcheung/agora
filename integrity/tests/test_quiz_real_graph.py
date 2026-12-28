"""The real philosophy_query graph as the quiz entrypoint, offline.

Models, retrieval, web search and the library are fakes, and the network is blocked; the graph, its routing, the
real citation check (ask.verify_citations), agora_service.run_request and the quiz seam are real. On every route
the quiz must grade exactly the text the app would show.
"""

from __future__ import annotations

import importlib
import socket
from pathlib import Path

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage

from integrity.quiz.agora import AgoraAdapter

ROOT = Path(__file__).resolve().parents[2]
QUOTE = "custom is the great guide of human life"
DOCS = [Document(page_content=f"Passage {i}: {QUOTE}, says the author in part {i}.",
                 metadata={"author": "David Hume", "work": "An Enquiry Concerning Human Understanding",
                           "locator": f"5.{i}", "passage_id": f"p{i}", "block_id": f"b{i}", "work_id": "w-enq",
                           "corpus_version": "cv1", "chapter": 5.0, "section": float(i)}) for i in range(1, 7)]


def add_rendering(answer):
    return answer.replace('life"', 'life" (In Modern Prose: habit steers our lives)', 1)


SCENARIOS = {
    "answer": {},
    "author route": {"authors": ["David Hume"]},
    "changed word": {"modernize": lambda a: add_rendering(a).replace("writes", "proves")},
    "bad quote": {"quote": "custom is the only guide of all human life"},
    "deny": {"philosophical": False},
    "translate": {"translate": True, "works": ["An Enquiry Concerning Human Understanding"]},
    "two works": {"translate": True, "works": ["A", "B"]},
    "web": {"others": ["Some Thinker"]},
    "rewrite": {"relevant": (2, 2)},  # too few relevant passages, so one rewrite finds two more
}


@pytest.fixture
def real_graph(monkeypatch):
    def blocked(*args, **kwargs):
        raise RuntimeError("network blocked in this test")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    # philosophy_query builds a TavilySearch at import, which only checks the key is present
    monkeypatch.setenv("TAVILY_API_KEY", "test-placeholder-not-a-key")
    monkeypatch.syspath_prepend(str(ROOT))
    pq = importlib.import_module("philosophy_query")
    ask = importlib.import_module("ask")
    from translation_requests import WorkResolution

    current = {"q": None, "round": 0}
    grades = []

    class FakeLLM:
        def __init__(self, model=None, **kwargs):
            self.model = model

        def __call__(self, prompt_value):
            human = prompt_value.to_messages()[-1].content
            if "<responseAnswer>" in human:  # modernize
                answer = human.split("<responseAnswer>\n", 1)[1].rsplit("\n</responseAnswer>", 1)[0]
                return AIMessage(content=SCENARIOS[current["q"]].get("modernize", add_rendering)(answer))
            if "Perform the translation" in human:
                return AIMessage(content="MODERN RENDERING of the section.")
            if "Formulate an improved question" in human:
                current["round"] += 1
                grades.clear()
                return AIMessage(content="improved question")
            raise AssertionError("unexpected model call: " + human[:80])

        def with_structured_output(self, schema, **kwargs):
            def reply(prompt_value):
                s = SCENARIOS[current["q"]]
                if schema.__name__ == "GateDecision":
                    return schema(reason="a topic", is_philosophical=s.get("philosophical", True),
                                  is_translation_job=s.get("translate", False), work_to_translate=s.get("works", []),
                                  sections_to_translate=[], authors=s.get("authors", []),
                                  other_thinkers=s.get("others", []))
                if schema.__name__ == "GradeDocuments":
                    grades.append(current["q"])
                    relevant = s.get("relevant", (4, 4))[current["round"]]
                    return schema(reason="about custom", binary_score=grades.count(current["q"]) <= relevant)
                raise AssertionError("unexpected schema " + schema.__name__)
            return reply

    def fake_answer(question, docs):
        quote = SCENARIOS[current["q"]].get("quote", QUOTE)
        d = docs[0]
        citation = ask.Citation(author=d.metadata["author"], work=d.metadata["work"], chapter=5, section=1,
                                quote=quote, passage_id=d.metadata["passage_id"], locator=d.metadata["locator"])
        answer = f'The author writes that "{quote}" ({d.metadata["author"]}, {d.metadata["work"]}, {d.metadata["locator"]}).'
        response = ask.ResearchedResponse(Answer=answer, Citations=[citation])
        return response, ask.verify_citations(ask.build_verification_index(docs), response.Citations), 1

    class FakeWeb:
        def invoke(self, payload):
            return {"results": [{"content": f"A web page saying {QUOTE}.", "title": "Web page",
                                 "url": "https://example.org/hume"}]}

    monkeypatch.setattr(pq, "ChatOpenAI", FakeLLM)
    # the rewritten question finds two new passages (the graph grades each passage once)
    monkeypatch.setattr(pq, "retrieve", lambda question=None, **kwargs:
                        DOCS[4:] if question == "improved question" else DOCS[:4])
    monkeypatch.setattr(pq, "retrieve_named_chapter", lambda question, author: None)
    monkeypatch.setattr(pq, "answer_from_documents", fake_answer)
    monkeypatch.setattr(pq, "web_search_tool", FakeWeb())
    monkeypatch.setattr(pq, "resolve_work_title", lambda title: WorkResolution(title))
    monkeypatch.setattr(pq, "load_work", lambda title: [Document(
        page_content="Old text of the section.",
        metadata={"content_type": "paragraph", "passage_id": "t1", "block_id": "tb1", "locator": "1.1",
                  "chapter": 1, "paragraph": 1, "work": title})])

    def run(question):
        current.update(q=question, round=0)
        grades.clear()
        return question

    return pq, run, current


EXPECTED = {  # route, declined reason
    "answer": ("answer", None), "author route": ("answer", None), "changed word": ("answer", None),
    "bad quote": ("message", "unverified"), "deny": ("message", "deny"), "translate": ("translation", "translation"),
    "two works": ("message", "ambiguous"), "web": ("answer", None), "rewrite": ("answer", None),
}


@pytest.mark.parametrize("question", list(SCENARIOS))
def test_the_quiz_grades_exactly_what_the_app_shows(real_graph, question):
    import agora_service
    pq, run, current = real_graph
    shown = agora_service.run_request(run(question), pq.app)
    record = AgoraAdapter("philosophy_query:app", ROOT)(run(question))  # also checks the result contract
    assert record["answer"] == shown["text"]
    assert current["round"] == (1 if question == "rewrite" else 0)  # the rewrite route really ran
    info = record["info"]
    assert (info["route"], info.get("declined_reason")) == EXPECTED[question]
    assert record.get("declined") is (True if EXPECTED[question][1] else None)
    assert info["node_models"]["modernize"] and len(info["code_sha256"]) == 64
    if info["route"] == "answer":
        assert [c["passage_id"] for c in record["citations"]] and record["retrieved"]
        assert info["web"] is (question == "web")
        assert info["relevant"] == (5 if question == "web" else 4)  # web adds one page


def test_a_changed_word_shows_the_checked_answer_once_the_guard_is_in(real_graph):
    pq, run, _current = real_graph
    record = AgoraAdapter("philosophy_query:app", ROOT)(run("changed word"))
    if not hasattr(pq, "modernized_or_checked"):
        pytest.skip("philosophy_query does not use the modernize guard yet")
    assert "proves" not in record["answer"] and "writes" in record["answer"]
    assert record["info"]["shown_modernized"] is False
