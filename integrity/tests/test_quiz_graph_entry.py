"""The full app path as the quiz entrypoint (integrity/quiz/graph_result.py, quiz/agora.py graph mode)."""

from __future__ import annotations

from pathlib import Path

import pytest

import agora_service
from integrity.quiz import agora
from integrity.quiz.agora import AgoraAdapter, AgoraLoadError
from integrity.tests import quiz_fake_graph as fg

ROOT = Path(__file__).resolve().parents[2]
FAKE = "integrity.tests.quiz_fake_graph"


@pytest.fixture
def adapter(monkeypatch):
    monkeypatch.setattr(agora, "GRAPH_HELPERS", {
        **agora.GRAPH_HELPERS, "fields": f"{FAKE}:RETRIEVED_FIELDS",
        "model": f"{FAKE}:ANSWER_MODEL", "namespace": f"{FAKE}:ACTIVE_NAMESPACE"})
    fg.app.states.clear()
    fg.app.calls.clear()
    return AgoraAdapter(f"{FAKE}:app", ROOT)


def test_an_answer_is_graded_as_shown_with_its_evidence(adapter):
    fg.app.states["What guides life?"] = fg.answer_state()
    out = adapter("  What guides life?  ")
    assert fg.app.calls == [{"question": "What guides life?"}]
    assert out["answer"] == fg.MODERN  # the modernized copy the reader sees, not the checked draft
    assert out["declined"] is None  # the refusal judge decides, as for ask.answer_question
    assert [c["passage_id"] for c in out["citations"]] == ["p1"]
    assert out["citations"][0]["quote"] == fg.CITATION.quote
    assert [(r["rank"], r["passage_id"]) for r in out["retrieved"]] == [(1, "p1"), (2, "p2")]  # graded passages only
    assert out["retrieved"][0]["chapter"] == 5 and isinstance(out["retrieved"][0]["chapter"], int)
    assert out["retrieved"][0]["score"] is None  # the fields ask.answer_question reports, no more
    assert out["self_check"] == [{"passage_id": "p1", "quote": fg.CITATION.quote, "status": "ok"}]
    info = out["info"]
    assert (info["model"], info["namespace"], info["route"]) == (fg.ANSWER_MODEL, fg.ACTIVE_NAMESPACE, "answer")
    assert (info["retrieved_total"], info["relevant"], info["web"], info["shown_modernized"]) == (3, 2, False, True)
    assert info["entrypoint"] == f"{FAKE}:app" and len(info["code_sha256"]) == 64
    assert len(info["service_sha256"]) == 64 and "declined_reason" not in info


def test_an_unmodernized_answer_is_graded_as_the_checked_answer(adapter):
    fg.app.states["q"] = fg.answer_state(display_answer="")
    out = adapter("q")
    assert out["answer"] == fg.CHECKED and out["info"]["shown_modernized"] is False


ROUTED = {"is_philosophical": True, "is_translation_job": False}


@pytest.mark.parametrize("state, text, reason", [
    ({**ROUTED, "response": None, "display_answer": "I couldn't verify this answer against the sources."},
     "I couldn't verify this answer against the sources.", "unverified"),   # modernize's citation check failed
    ({**ROUTED, "is_philosophical": False, "display_answer": "Agora only answers questions about philosophy."},
     "Agora only answers questions about philosophy.", "deny"),
    ({**ROUTED, "is_translation_job": True, "display_answer": "Please choose one available work."},
     "Please choose one available work.", "translate_message"),            # translate asked a question
    ({**ROUTED, "is_translation_job": True, "translation": "MODERN TEXT"}, "MODERN TEXT", "translation"),
])
def test_a_message_instead_of_an_answer_counts_as_declined(adapter, state, text, reason):
    fg.app.states["q"] = state
    out = adapter("q")
    assert (out["answer"], out["declined"], out["citations"]) == (text, True, [])
    assert out["info"]["declined_reason"] == reason


def test_the_ambiguous_work_error_is_the_apps_message_and_is_not_retried(adapter):
    fg.app.states["q"] = ValueError(agora_service.AMBIGUOUS_WORK_ERROR)
    out = adapter("q")
    assert (out["answer"], out["declined"]) == (agora_service.AMBIGUOUS_WORK_MESSAGE, True)
    assert (out["info"]["route"], out["info"]["declined_reason"], out["retrieved"]) == ("message", "ambiguous", [])
    assert fg.app.calls == [{"question": "q"}]


def test_other_errors_are_raised_as_the_app_raises_them(adapter):
    fg.app.states["q"] = ValueError("something else")
    with pytest.raises(ValueError, match="something else"):
        adapter("q")
    fg.app.states["q"] = {"documents": []}  # nothing readable
    with pytest.raises(agora_service.AgoraServiceError, match="Readable response not returned"):
        adapter("q")
    fg.app.states["q"] = ["not", "a", "state"]
    with pytest.raises(agora_service.AgoraServiceError, match="unexpected result format"):
        adapter("q")


def test_web_passages_are_reported_and_marked(adapter):
    web = fg.doc("web:1", "A web page.", author="Web source", work="Some page", locator="https://example.org")
    for key in ("block_id", "work_id", "corpus_version", "chapter", "section"):
        del web.metadata[key]
    fg.app.states["q"] = fg.answer_state(relevant_documents=[fg.doc("p1", "Custom is the guide."), web])
    out = adapter("q")
    assert out["retrieved"][1] == {"rank": 2, "author": "Web source", "work": "Some page",
                                   "locator": "https://example.org", "passage_id": "web:1", "text": "A web page.",
                                   "block_id": None, "work_id": None, "corpus_version": None, "chapter": None,
                                   "section": None, "score": None}
    assert out["info"]["web"] is True


def test_an_empty_question_is_refused_before_the_graph_runs(adapter):
    with pytest.raises(agora_service.AgoraServiceError, match="Please enter a question"):
        adapter("   ")
    assert fg.app.calls == []


def test_a_graph_whose_helpers_cannot_be_loaded_is_a_load_error(adapter, monkeypatch):
    monkeypatch.setitem(agora.GRAPH_HELPERS, "run_request", f"{FAKE}:no_such_helper")
    with pytest.raises(AgoraLoadError, match="app helpers"):
        AgoraAdapter(f"{FAKE}:app", ROOT).load()


def test_an_object_that_is_neither_callable_nor_a_graph_is_a_load_error():
    with pytest.raises(AgoraLoadError, match="not callable"):
        AgoraAdapter(f"{FAKE}:CITATION", ROOT).load()


def test_only_a_non_callable_object_with_invoke_is_a_graph():
    from unittest.mock import MagicMock

    def entry(question):
        return {"answer": "a", "citations": [], "retrieved": []}
    entry.invoke = lambda graph_input: None
    assert agora._is_graph(fg.app) is True
    assert agora._is_graph(entry) is False and agora._is_graph(MagicMock()) is False
