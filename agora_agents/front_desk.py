import logging
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

logger = logging.getLogger(__name__)
SHOWN = ("response", "display_answer", "translation")

class DeskState(TypedDict, total=False):
    question: str
    response: object
    display_answer: str
    translation: str

def split_command(text):
    words = text.strip().split(maxsplit=1)
    if not words or not words[0].startswith("/"):
        return "", text.strip()
    request = words[1] if len(words) > 1 else ""
    return words[0][1:].lower(), request

def as_node(command):
    def node(state):
        request = split_command(state["question"])[1]
        try:
            text = command(request)
        except ValueError as exc:
            logger.warning("Agent request failed", exc_info=True)
            reason = str(exc) if type(exc) is ValueError else "the model's reply was malformed"
            text = f"I couldn't finish that request: {reason}"
        return {"display_answer": text.strip() or "The agent had nothing to show."}

    return node

def build_front_desk(main_graph, commands):
    def main(state):
        result = main_graph.invoke({"question": state["question"]})
        return {key: result[key] for key in SHOWN if key in result}

    def choose_desk(state):
        name = split_command(state["question"])[0]
        return name if name in commands else "main"

    graph = StateGraph(DeskState)
    graph.add_node("main", main)
    graph.add_edge("main", END)
    for name, command in commands.items():
        graph.add_node(name, as_node(command))
        graph.add_edge(name, END)
    graph.add_conditional_edges(START, choose_desk, ["main", *commands])
    return graph.compile()