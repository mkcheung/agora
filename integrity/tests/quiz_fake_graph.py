"""A fake compiled graph and ask.py constants for the graph-entrypoint tests (importable as
integrity.tests.quiz_fake_graph:<name>). The app's real agora_service.run_request runs it."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

RETRIEVED_FIELDS = ("author", "work", "locator", "passage_id", "block_id", "work_id", "corpus_version")
ANSWER_MODEL = "anthropic:claude-sonnet-5-5"
ACTIVE_NAMESPACE = "ns-graph-test"


class Citation(SimpleNamespace):
    def model_dump(self) -> dict[str, Any]:
        return dict(vars(self))


def doc(pid: str, text: str, **meta: Any) -> SimpleNamespace:
    base = {"author": "David Hume", "work": "Enquiry", "locator": "5.1", "passage_id": pid, "block_id": "b-" + pid,
            "work_id": "w1", "corpus_version": "v1", "chapter": 5.0, "section": 1.0, "score": 0.9}
    return SimpleNamespace(page_content=text, metadata={**base, **meta})


CITATION = Citation(author="David Hume", work="Enquiry", chapter=5, section=1,
                    quote="custom is the great guide of human life", passage_id="p1", locator="5.1")
CHECKED = 'Hume writes that "custom is the great guide of human life" (David Hume, Enquiry, 5.1).'
MODERN = CHECKED.replace('life"', 'life" (In Modern Prose: habit steers our lives)')


def answer_state(**over: Any) -> dict[str, Any]:
    docs = [doc("p1", "Custom, then, is the great guide of human life."), doc("p2", "Another passage.")]
    state = {"question": "q", "documents": docs + [doc("p3", "Graded out.")], "relevant_documents": docs,
             "response": SimpleNamespace(Answer=CHECKED, Citations=[CITATION]),
             "checks": [{"citation": CITATION, "status": "ok"}], "display_answer": MODERN}
    return {**state, **over}


class FakeGraph:
    """Returns the state registered for a question, or raises what is registered."""

    def __init__(self) -> None:
        self.states: dict[str, Any] = {}
        self.calls: list[dict[str, str]] = []

    def invoke(self, graph_input: dict[str, str]) -> Any:
        self.calls.append(graph_input)
        out = self.states[graph_input["question"]]
        if isinstance(out, Exception):
            raise out
        return out


app = FakeGraph()

