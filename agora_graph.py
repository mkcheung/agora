from agora_agents.front_desk import build_front_desk
from agora_agents.guide_command import guide, read
from philosophy_query import app as main_graph
COMMANDS = {
    "guide": guide,
    "read": read,
}
app = build_front_desk(main_graph, COMMANDS)