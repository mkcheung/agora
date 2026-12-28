"""Seam 2 adapter: loads the Agora entrypoint and validates every result (plan section 4.2).

This is the only quiz module that may call ``common.seams.load``.
"""

from __future__ import annotations

import ast
import functools
import hashlib
import inspect
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from integrity import CONTRACT_VERSION
from integrity.common import seams
from integrity.common.schema import AgoraResult
from integrity.quiz import graph_result

CONTRACT_SUMMARY = f"""Agora entrypoint contract, version {CONTRACT_VERSION}:
  def answer_question(question: str) -> dict      # synchronous, never prompts, raises on failure
Required result fields:
  answer     str    final answer text with inline (Author, Work, Locator) citations
  citations  list   items: passage_id, author, work, locator, quote (optional: chapter, section)
  retrieved  list   passages given to the answering model, in rank order;
                    items: passage_id, text, author, work, locator
                    (recommended: block_id, work_id, corpus_version, chapter, section; optional: score)
Optional fields: declined (bool), self_check [{{passage_id, quote, status}}], attempts (int),
                 claims [{{text, passage_ids}}], info {{model, namespace, k, filters, code_sha256}}.
A pydantic model is also accepted (model_dump() is called). Set seams.agora_entrypoint or pass --agora MOD:FUNC.
A compiled graph (an object with invoke(), such as philosophy_query:app) runs the whole app path instead, and the
quiz grades the text the app would show (integrity/quiz/graph_result.py)."""

# What the graph entrypoint needs from the app, loaded through the seam like the entrypoint itself
GRAPH_HELPERS = {
    "run_request": "agora_service:run_request",  # runs a question exactly as the app's API does
    "fields": "ask:RETRIEVED_FIELDS",             # the passage fields ask.answer_question reports
    "model": "ask:ANSWER_MODEL",                  # the model that writes the researched answer
    "namespace": "ask:ACTIVE_NAMESPACE",
}


def _module_path(module_name: str) -> Path | None:
    path = getattr(sys.modules.get(module_name), "__file__", None)
    return Path(path) if path else None


def _file_sha256(module_name: str) -> str | None:
    path = _module_path(module_name)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path else None


def _node_models(module_name: str) -> dict[str, str]:
    """The model each graph function names, as in ChatOpenAI(model="..."): modernize writes the text shown."""
    path = _module_path(module_name)
    if path is None:
        return {}
    models = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for call in ast.walk(node):
            if isinstance(call, ast.Call) and getattr(call.func, "id", None) == "ChatOpenAI":
                for keyword in call.keywords:
                    if keyword.arg == "model" and isinstance(keyword.value, ast.Constant):
                        models[node.name] = keyword.value.value
    return models


def _is_graph(obj: Any) -> bool:
    """A compiled LangGraph app: run with invoke(), and not callable itself (a callable is an entrypoint)."""
    return not callable(obj) and callable(getattr(obj, "invoke", None))


class AgoraLoadError(Exception):
    """The entrypoint is missing, cannot be imported, or is not callable (exit code 3)."""


class ContractViolation(Exception):
    """A result does not satisfy the contract."""


def _short(e: ValidationError) -> str:
    parts = []
    for err in e.errors()[:6]:
        loc = ".".join(str(x) for x in err["loc"])
        parts.append(f"{loc}: {err['msg']}")
    more = "" if len(e.errors()) <= 6 else f" (+{len(e.errors()) - 6} more)"
    return "; ".join(parts) + more


def validate_result(raw: Any) -> dict[str, Any]:
    """Validate against AgoraResult; return a JSON-ready dict (ints coerced, ranks filled, extra keys kept)."""
    if not isinstance(raw, Mapping) and callable(getattr(raw, "model_dump", None)):
        raw = raw.model_dump()
    if not isinstance(raw, Mapping):
        raise ContractViolation(f"result is {type(raw).__name__}, expected a mapping")
    try:
        res = AgoraResult.model_validate(dict(raw))
    except ValidationError as e:
        raise ContractViolation(_short(e)) from e
    try:
        return res.model_dump(mode="json")
    except Exception as e:
        raise ContractViolation(f"result is not JSON-serialisable: {e}") from e


class AgoraAdapter:
    def __init__(self, spec: str, project_root: Any, namespace: str | None = None):
        self.spec = spec
        self.project_root = project_root
        self.namespace = namespace
        self._fn: Callable[[str], Any] | None = None

    def load(self) -> Callable[[str], Any]:
        """Import the entrypoint lazily; the namespace override is applied before the import."""
        try:
            fn = seams.load(self.spec, project_root=self.project_root, namespace=self.namespace)
        except seams.SeamError as e:
            raise AgoraLoadError(str(e)) from e
        if _is_graph(fn):
            fn = self._graph_runner(fn)
        if not callable(fn):
            raise AgoraLoadError(f"{self.spec!r} is not callable")
        try:
            inspect.signature(fn).bind("question")
        except TypeError as e:
            raise AgoraLoadError(f"{self.spec!r} cannot be called with one question argument: {e}") from e
        except ValueError:
            pass  # no introspectable signature
        self._fn = fn
        return fn

    def _graph_runner(self, graph: Any) -> Callable[[str], dict[str, Any]]:
        """A one-argument entrypoint that runs the graph and reports what the app would show."""
        try:
            got = {name: seams.load(spec, project_root=self.project_root, namespace=self.namespace)
                   for name, spec in GRAPH_HELPERS.items()}
        except seams.SeamError as e:
            raise AgoraLoadError(f"{self.spec!r} is a graph, but the app helpers it needs cannot be loaded: {e}") from e
        graph_module = seams.parse_spec(self.spec)[0]
        info = {"model": got["model"], "node_models": _node_models(graph_module), "namespace": got["namespace"],
                "k": None, "filters": None, "entrypoint": self.spec, "code_sha256": _file_sha256(graph_module),
                "ask_sha256": _file_sha256("ask"), "service_sha256": _file_sha256("agora_service"),
                "display_guards_sha256": _file_sha256("display_guards")}
        return functools.partial(graph_result.run_graph, graph, run_request=got["run_request"],
                                 fields=tuple(got["fields"]), info=info)

    def __call__(self, question: str) -> dict[str, Any]:
        if self._fn is None:
            self.load()
        assert self._fn is not None
        return validate_result(self._fn(question))
