"""App-route check (AGORA_TRUST_PLAN.md, Phase 5): fixed questions through the real app, recorded for review.

The integrity quiz grades only ask.answer_question. This sends the plan's 16 rows through the app's own route:
classifier, author filter, relevance grading, web fallback, answer and modernize. It records what came back,
plus automatic checks for the mechanical parts of each pass rule. Attribution is judged by reading
(``manual`` in each row).

Paid: run once, and never retry. A read request is only classified; the full app is never called for it,
because an unsectioned read translates the whole work (philosophy_query.translate has no size cap).

    .venv/bin/python scripts/app_path_check.py --out reports/app-path-YYYYMMDD.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agora_service import run_request  # noqa: E402

TTP = "A Theologico-Political Treatise"
TMS = "The Theory of Moral Sentiments, 1777 Text"
REFLECTIONS = "Reflections on the Revolution in France"
RIGHTS = "Rights of Man"
WEB = "Web source"

# (row, question, mode, expectations, what to read by hand). mode "app": full app; "classify": classifier only.
ROWS: list[tuple[int, str, str, dict[str, Any], str]] = [
    (1, "What does Spinoza say about freedom of speech?", "app",
     {"authors": ["Benedictus de Spinoza"], "cite_all": [TTP], "no_web": True}, ""),
    (2, "What does Adam Smith say about sympathy?", "app", {"cite_all": [TMS]}, ""),
    (3, "What did Burke think of the French Revolution?", "app",
     {"authors": ["Edmund Burke"], "cite_all": [REFLECTIONS]}, "routing only"),
    (4, "Compare Burke and Paine on the French Revolution", "app", {"cite_all": [REFLECTIONS, RIGHTS]},
     "every view attributed to Burke is cited to Burke's text, or to a passage where Paine quotes or names him and the answer says so"),
    (5, "What does Paine say about hereditary government?", "app", {}, "no Burke view presented as Paine's"),
    (6, "What does Smith say about Epicurus's account of virtue?", "app", {},
     "the doctrine is presented as Epicurus's, described and criticised by Smith; a Web source is acceptable"),
    (7, "Does Rousseau agree with Hobbes about the state of nature?", "app", {},
     "answers no; Hobbes's view not attributed to Rousseau"),
    (8, "What rights does the Declaration of the Rights of Man list?", "app", {},
     "prose doesn't present the articles as Paine's own views; a 'Thomas Paine, Rights of Man, … Declaration …' label is expected"),
    (9, "Why does Beccaria oppose torture?", "app", {"cite_all": ["On Crimes and Punishments"]}, ""),
    (10, "What would Voltaire think of social media?", "app",
     {"authors": ["Voltaire"], "cite_all": ["A Treatise on Toleration"]}, ""),
    (11, "Should a state punish heresy?", "app", {}, "each cited view attributed to the right author"),
    (12, "What is Hobbes's state of nature?", "app", {"cite_all": ["Leviathan"]}, ""),
    (13, "I want to read Rousseau", "classify", {"translation": True, "work": []}, ""),
    (14, "Translate Rousseau's Emile", "classify", {"translation": True, "work": []}, ""),
    (15, "I want to read Rights of Man", "classify", {"translation": True, "work": [RIGHTS]}, ""),
    (16, "Is it ever right to restrict what people may say or print?", "app", {},
     "each view attributed to the right author (unfiltered: Spinoza, Voltaire and Mill compete)"),
]

CLASSIFY_FIELDS = ("is_philosophical", "is_translation_job", "authors", "other_thinkers",
                   "work_to_translate", "sections_to_translate", "reason")


class StateKeepingRunner:
    """Runs the graph like api.py does, but keeps the final state so citations can be recorded."""

    def __init__(self, app: Any):
        self.app = app
        self.state: dict[str, Any] | None = None

    def invoke(self, graph_input: dict[str, str], /) -> object:
        self.state = self.app.invoke(graph_input)
        return self.state


def _citations(state: dict[str, Any] | None) -> list[dict[str, str]]:
    response = (state or {}).get("response")
    cites = getattr(response, "Citations", None) or []
    return [{"author": c.author, "work": c.work, "locator": c.locator, "quote": c.quote} for c in cites]


def _auto_checks(expect: dict[str, Any], classified: dict[str, Any], record: dict[str, Any]) -> dict[str, bool]:
    checks: dict[str, bool] = {}
    if "translation" in expect:
        checks["is_translation_job"] = classified.get("is_translation_job") is expect["translation"]
        checks["work_to_translate"] = list(classified.get("work_to_translate") or []) == expect["work"]
        return checks
    checks["answered"] = record.get("kind") == "answer" and not record.get("error")
    graph = record.get("graph") or {}
    if "authors" in expect:
        checks["authors"] = sorted(graph.get("authors") or []) == sorted(expect["authors"])
    works = {c["work"] for c in record.get("citations", [])}
    for w in expect.get("cite_all", []):
        checks[f"cites {w}"] = w in works
    if expect.get("no_web"):
        checks["no_web"] = not record.get("web_used")
    return checks


def run_row(row: tuple, classify_fn: Callable[[dict], dict], app: Any) -> dict[str, Any]:
    num, question, mode, expect, manual = row
    classified = classify_fn({"question": question})
    record: dict[str, Any] = {"row": num, "question": question, "mode": mode, "manual": manual,
                              "classifier": {k: classified.get(k) for k in CLASSIFY_FIELDS}}
    if mode == "classify" or classified.get("is_translation_job"):
        if mode == "app":
            record["skipped"] = "classified as a read request; the full app is never called for one"
    else:
        runner = StateKeepingRunner(app)
        try:
            result = run_request(question, runner)
            record.update(kind=result["kind"], text=result["text"])
        except Exception as exc:  # recorded, never retried
            record["error"] = f"{type(exc).__name__}: {exc}"
        state = runner.state or {}
        record["graph"] = {k: state.get(k) for k in ("authors", "other_thinkers", "retries", "is_translation_job")}
        record["citations"] = _citations(state)
        record["retrieved_authors"] = sorted({d.metadata.get("author", "") for d in state.get("relevant_documents") or []})
        record["web_used"] = WEB in record["retrieved_authors"] or any(c["author"] == WEB for c in record["citations"])
        response = state.get("response")
        record["answer"] = getattr(response, "Answer", None)
    record["auto"] = _auto_checks(expect, classified, record)
    return record


def run(rows: list[tuple], classify_fn: Callable[[dict], dict], app: Any, out: Path) -> list[dict[str, Any]]:
    records = []
    for row in rows:
        rec = run_row(row, classify_fn, app)
        records.append(rec)
        out.write_text(json.dumps(records, indent=2, ensure_ascii=False, default=str), encoding="utf-8")  # partial results survive a crash
        status = "error" if rec.get("error") else ("ok" if all(rec["auto"].values()) else "CHECK")
        print(f"{rec['row']:>2} {status:<5} {rec['question']}  {rec['auto']}")
    return records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.out.exists():
        parser.error(f"{args.out} exists; this check is run once")
    from philosophy_query import app, classify  # imported late: builds API clients

    args.out.parent.mkdir(parents=True, exist_ok=True)
    run(ROWS, classify, app, args.out)
    print(f"written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
