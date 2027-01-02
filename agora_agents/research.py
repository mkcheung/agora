import json
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, Field

from agora_agents.evidence import make_report
from agora_agents.search import SourceMismatch

class SearchPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    queries: list[str] = Field(min_length=1, max_length=3)

class ResearchState(TypedDict):
    question: str
    queries: list[str]
    bank: dict
    report: dict

def build_researcher(model, searcher, author=""):
    def plan(state):
        if not state["question"].strip() or len(state["question"]) > 4000:
            raise ValueError("Use a question of 1..4000 characters")
        raw = model.with_structured_output(SearchPlan).invoke(
            "Write 1..3 short searches to investigate this question; do not answer it. "
            + json.dumps(
                {"question": state["question"], "assigned_author": author}, ensure_ascii=False
            )
        )
        planned = SearchPlan.model_validate(raw)
        if any(not q.strip() or len(q) > 1500 for q in planned.queries):
            raise ValueError("Planner produced an invalid query")
        return {"queries": planned.queries}

    def collect(state):
        bank = {}
        for query in state["queries"]:
            for doc in searcher.search(query, author=author, k=3):
                if doc.metadata["corpus_version"] != searcher.generation:
                    raise SourceMismatch("Research evidence has a different generation")
                if author and doc.metadata["author"] != author:
                    raise SourceMismatch("Research evidence has the wrong author")
                pid = doc.metadata["passage_id"]
                if pid in bank and bank[pid] != doc:
                    raise ValueError("Evidence changed between searches")
                bank[pid] = doc.model_copy(deep=True)
        return {"bank": bank}

    def write(state):
        report = make_report(model, state["question"], state["bank"])
        return {"report": report.model_dump()}

    graph = StateGraph(ResearchState)
    graph.add_node("plan", plan)
    graph.add_node("collect", collect)
    graph.add_node("write", write)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "collect")
    graph.add_edge("collect", "write")
    graph.add_edge("write", END)
    return graph.compile()