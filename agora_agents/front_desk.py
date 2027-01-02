# The front desk is a small graph that stands in front of the others. It looks at the first word
# of the question and sends it to the right place:
#
#   START -> guide -> END    the question starts with /guide
#   START -> read  -> END    the question starts with /read
#   START -> main  -> END    anything else, such as an ordinary question or a translation
#
# Only one of these paths is taken for each question. No model is used to choose, so choosing is
# free and an ordinary question can't be sent to an agent by mistake.
import logging
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

logger = logging.getLogger(__name__)
# the results of the main graph to pass on (agora_service.py looks for these same names)
SHOWN = ("response", "display_answer", "translation")

# The state shared by the nodes of the front desk. total=False means that any field can be
# missing: a command only fills in display_answer, and a finished translation only fills in
# translation.
#
#   question         what the user typed, including the command
#   response         the main graph's answer, with its citations (None if it can't be verified)
#   display_answer   the text to show the user
#   translation      the translated text
class DeskState(TypedDict, total=False):
    question: str
    response: object
    display_answer: str
    translation: str

# Separates the command from the rest of the text. Text that doesn't start with a slash isn't a
# command, so its name is left empty.
#
#   "/guide free speech"   ->  ("guide", "free speech")
#   "/Guide"               ->  ("guide", "")
#   "What is justice?"     ->  ("", "What is justice?")
#
# Args:
#     text (str): What the user typed
#
# Returns:
#     tuple: The name of the command, then the rest of the text
def split_command(text):
    # cut only once, at the first space or new line, so the rest of the text stays in one piece
    words = text.strip().split(maxsplit=1)
    # words is empty if nothing was typed. This is checked first, as words[0] would be an error
    if not words or not words[0].startswith("/"):
        return "", text.strip()
    request = words[1] if len(words) > 1 else ""
    # [1:] leaves out the first character, which is the slash
    return words[0][1:].lower(), request

# Turns a command into a node. The two don't fit together by themselves: a command takes text and
# returns text, but a node takes the state and returns a dictionary.
#
# This doesn't run the command. It makes a new function (node) and returns it, and LangGraph
# calls that function later, when a question arrives. node remembers which command it was made
# with, so as_node(guide) and as_node(read) are two separate nodes.
#
# Args:
#     command (function): The function to run, such as guide (the function, not its name)
#
# Returns:
#     function: The node, ready to be added to a graph
def as_node(command):
    # Runs the command on the text that came after its name. Problems that raise a ValueError,
    # such as a question that is too broad, become a message for the user. Any other error, such
    # as SourceMismatch, isn't caught here, as damaged data shouldn't look like an ordinary
    # answer.
    #
    # Returns:
    #     dict: The text to show the user
    def node(state):
        # [1] is the rest of the text; the name was already used to choose this node
        request = split_command(state["question"])[1]
        try:
            # the command runs here, so for /guide this is the same as guide(request)
            text = command(request)
        except ValueError as exc:
            # exc_info=True also prints the full error in the terminal (not on the web page)
            logger.warning("Agent request failed", exc_info=True)
            # "type(exc) is ValueError" is only true for a plain ValueError. That is what our own
            # code raises, so its message is easy to read. Pydantic's errors are a more specific
            # kind of ValueError with long messages, so they are replaced with a short one
            reason = str(exc) if type(exc) is ValueError else "the model's reply was malformed"
            text = f"I couldn't finish that request: {reason}"
        # an empty text counts as false, so "or" uses the message after it instead
        return {"display_answer": text.strip() or "The agent had nothing to show."}

    # no parentheses: this returns the function itself without running it
    return node

# Builds the front desk from the main graph and the commands (see the drawing at the top). This
# runs once, when the program starts. Nothing is answered until the graph is invoked.
#
# Args:
#     main_graph: The graph for everything that isn't a command (app in philosophy_query.py)
#     commands (dict): The name of each command -> the function that handles it
#
# Returns:
#     CompiledStateGraph: The front desk, ready to be invoked
def build_front_desk(main_graph, commands):
    # Runs the whole main graph as a single node. It is given only the question, the same as
    # when it is used without the front desk.
    #
    # Returns:
    #     dict: The results named in SHOWN, leaving out any that the main graph didn't produce
    def main(state):
        result = main_graph.invoke({"question": state["question"]})
        return {key: result[key] for key in SHOWN if key in result}

    # Determines where the question goes. This isn't a node; LangGraph calls it on the way out of
    # START. An unknown command, such as /hello, goes to main like any other text.
    #
    # Returns:
    #     str: The name of the next node (one of the commands, or main)
    def choose_desk(state):
        name = split_command(state["question"])[0]
        return name if name in commands else "main"

    graph = StateGraph(DeskState)
    graph.add_node("main", main)
    graph.add_edge("main", END)
    # add a node for each command. This only creates the places that a question could go to;
    # choose_desk picks one of them later
    for name, command in commands.items():
        graph.add_node(name, as_node(command))
        graph.add_edge(name, END)
    # the list has every place that choose_desk can pick. The * puts the names of the commands into
    # the list one by one, which makes it ["main", "guide", "read"]
    graph.add_conditional_edges(START, choose_desk, ["main", *commands])
    return graph.compile()