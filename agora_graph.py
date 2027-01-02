# Joins the agents to the main Agora graph. This file is the only bridge between the two: nothing
# in agora_agents imports philosophy_query.py, and philosophy_query.py doesn't know about the
# agents.
#
# To add another agent, import its command and give it an entry in COMMANDS. Only import files
# that exist, as a failed import stops everything here, including ordinary questions.
from agora_agents.front_desk import build_front_desk
from agora_agents.guide_command import guide, read
# both graphs are called app, so the main one is renamed here to keep them apart
from philosophy_query import app as main_graph

# the word typed after the slash -> the function that handles it. There are no parentheses after
# guide and read, because this stores the functions without running them
COMMANDS = {
    "guide": guide,
    "read": read,
}

# the finished graph: commands go to the agents, and everything else goes to the main graph
app = build_front_desk(main_graph, COMMANDS)