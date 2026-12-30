from langchain_core.messages import AIMessage, HumanMessage

from agora_agents.evidence import evidence_from, make_report
from agora_agents.fakes import (
    GENERATION,
    FakeEmbeddings,
    FakeIndex,
    ScriptedModel,
    search_request,
)
from agora_agents.loop import build_agent
from agora_agents.search import RemoteSearch, make_search_tool

def demo_report(schema, prompt):
    return {
        "findings": [
            {
                "claim": "The practice passage asks for a public explanation.",
                "citations": [
                    {
                        "passage_id": "work-a:p1:c0",
                        "quote": "a fair rule needs a public explanation",
                    }
                ],
            }
        ],
        "limitations": "Synthetic exercise; this is not a quotation from a real philosopher.",
    }


def main():
    searcher = RemoteSearch(FakeIndex(), FakeEmbeddings(), GENERATION)
    model = ScriptedModel(
        [search_request(), AIMessage(content="Unvalidated draft")], demo_report
    )
    graph = build_agent(model, [make_search_tool(searcher)])
    result = graph.invoke(
        {
            "messages": [HumanMessage(content="What supports a fair rule?")],
            "rounds": 0,
            "stopped": False,
        },
        {"recursion_limit": 30},
    )
    print(result)
    for message in result["messages"]:
        print(type(message).__name__, message.content)
    report = make_report(
        model, "What supports a fair rule?", evidence_from(result["messages"], GENERATION)
    )
    print(report.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
