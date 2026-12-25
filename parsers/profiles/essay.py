"""Profile `essay`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: ESSAY_VOLUMES."""


# The Essay ships as two Gutenberg volumes that share the essay profile.
ESSAY_VOLUMES = {"pg10615": "Volume 1", "pg10616": "Volume 2"}


def init_state(state, source_id, collection):
    state["volume"] = ESSAY_VOLUMES[source_id]
