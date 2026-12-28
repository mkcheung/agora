"""The full app path as a quiz entrypoint: what a reader would be shown, in the result contract.

By default the quiz calls ``ask.answer_question``, which skips most of the app: classify, document grading, the
question rewrite, the web fallback and the modernize step that rewrites the answer readers see. With a compiled
graph as the entrypoint (``--agora philosophy_query:app``) the quiz runs the whole path instead, through the
app's own ``agora_service.run_request``, and grades the text the app itself would show.

Pure code: the graph and the app's helpers are handed in by ``quiz/agora.py``, the only quiz module that loads
main-program code.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any


def retrieved_items(docs: Sequence[Any] | None, fields: Sequence[str]) -> list[dict[str, Any]]:
    """The passages the answering model was given, in order, as ``ask.answer_question`` reports them."""
    items = []
    for rank, doc in enumerate(docs or [], start=1):
        meta = getattr(doc, "metadata", None) or {}
        item = {key: meta[key] for key in fields if key in meta}
        # Pinecone returns numbers as floats (chapter 2.0); the contract wants integers. Unlike ask.py, an empty
        # chapter is left out rather than raising.
        item.update({key: int(meta[key]) for key in ("chapter", "section") if meta.get(key) is not None})
        items.append({"rank": rank, **item, "text": doc.page_content})
    return items


def self_check_items(checks: Sequence[Mapping[str, Any]] | None) -> list[dict[str, str]]:
    """The answer's own quote checks, as ``ask.answer_question`` reports them."""
    out = []
    for check in checks or []:
        citation = check.get("citation")
        out.append({"passage_id": getattr(citation, "passage_id", "") if citation is not None else "",
                    "quote": getattr(citation, "quote", "") if citation is not None else "",
                    "status": check.get("status", "")})
    return out


class _Recorder:
    """Hands the app's own request runner the graph, and keeps the state the graph returned."""

    def __init__(self, graph: Any) -> None:
        self.graph = graph
        self.state: Any = None

    def invoke(self, graph_input: dict[str, str], /) -> Any:
        self.state = self.graph.invoke(graph_input)
        return self.state


def declined_reason(state: Mapping[str, Any] | None, kind: str) -> str:
    """Why the app showed no researched answer, from the route the graph took."""
    if kind == "translation":
        return "translation"
    if state is None:
        return "ambiguous"  # run_request turned translate's one-work error into a message
    if state.get("is_translation_job"):
        return "translate_message"  # translate asked which work or section, or to confirm the cost, or failed
    if not state.get("is_philosophical"):
        return "deny"
    return "unverified"  # modernize found the citations unverified


def run_graph(graph: Any, question: str, *, run_request: Callable[[str, Any], Mapping[str, str]],
              fields: Sequence[str], info: Mapping[str, Any]) -> dict[str, Any]:
    """Run the question through the app's own ``agora_service.run_request`` and grade what it shows.

    A researched answer is graded as shown: the modernized copy when the app shows that. A denial, a failed
    citation check, a request for clarification or a translation shows something other than an answer, so it
    counts as declined. The app's errors (an empty question, an unexpected result) are raised as the app raises
    them.
    """
    recorder = _Recorder(graph)
    shown = run_request(question, recorder)
    state = recorder.state if isinstance(recorder.state, Mapping) else None
    retrieved = retrieved_items((state or {}).get("relevant_documents"), fields)
    # "route" is the kind of text shown (answer, message or translation); "relevant" includes any web pages
    meta = {**info, "route": shown["kind"], "retrieved_total": len((state or {}).get("documents") or []),
            "relevant": len(retrieved),
            "web": any(str(item.get("passage_id", "")).startswith("web:") for item in retrieved)}
    if shown["kind"] != "answer":
        meta["declined_reason"] = declined_reason(state, shown["kind"])
        return {"answer": shown["text"], "citations": [], "retrieved": retrieved, "declined": True, "info": meta}

    response = state["response"]
    meta["shown_modernized"] = shown["text"] != response.Answer
    return {"answer": shown["text"],
            "citations": [citation.model_dump() for citation in response.Citations],
            "retrieved": retrieved,
            "self_check": self_check_items(state.get("checks")),
            "info": meta}
