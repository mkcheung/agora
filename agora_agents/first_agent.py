from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.prebuilt.tool_node import ToolInvocationError

@tool
def lookup_practice(topic:str) -> str:
    """Look up a topic in a tiny fictional practice library."""
    entries = {"justice": "A fair rule needs a public explanation."}
    return entries.get(topic.strip().lower(), "No practice entry for that topic.")

class FirstState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    calls:int 

def build_first_agent(model):
    bound = model.bind_tools([lookup_practice])

    def ask_model(state):
        if state.get("calls", 0) >= 2:
            return {"messages": [AIMessage(content="Practice budget reached")]}
        reply = bound.invoke(state["messages"])
        if len(reply.tool_calls) > 1:
            raise ValueError("This first exercise allows one tool call per response")
        return {"messages": [reply], "calls": state.get("calls", 0) + 1}
    
    def choose_next(state):
        return "tools" if state["messages"][-1].tool_calls else END

    graph = StateGraph(FirstState)
    graph.add_node("model", ask_model)
    graph.add_node(
        "tools",
        ToolNode([lookup_practice], handle_tool_errors=(ValueError, ToolInvocationError)),
    )
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", choose_next, ["tools", END])
    graph.add_edge("tools", "model")
    return graph.compile()

class DemoModel:
    """A scripted stand-in, not a real LLM. No internet or credentials."""
     
    def bind_tools(self, tools):
        return self
    
    def invoke(self, messages):
        if isinstance(messages[-1], ToolMessage):
            return AIMessage(content="The practice library says: " + messages[-1].content)
        return AIMessage(
            content="",
            tool_calls=[
                {
                    "name":"lookup_practice",
                    "args": {"topic":"justice"},
                    "id": "c1",
                    "type": "tool_call"
                }
            ]
        )

if __name__ == "__main__":
    graph = build_first_agent(DemoModel())
    result = graph.invoke({"messages":[HumanMessage(content="Explain justice")], "calls":0})
    print(result)