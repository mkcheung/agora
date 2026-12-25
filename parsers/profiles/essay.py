"""Profile `essay`: its arms, moved verbatim from core.py into the hooks HOOKS.md §6 assigns (R1–R4). Also its own
definitions from common.py: ESSAY_VOLUMES. Its heading-path arms (the Epistle Dedicatory) stay in legacy.py
(HOOKS.md D6)."""

import re

# The Essay ships as two Gutenberg volumes that share the essay profile.
ESSAY_VOLUMES = {"pg10615": "Volume 1", "pg10616": "Volume 2"}


def init_state(state, source_id, collection):
    state["volume"] = ESSAY_VOLUMES[source_id]


def section_line(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, exclude = run.profile, run.state, run.exclude
    essay_section = re.match(r'^(\d+)\.(?:\s+(.*))?$', raw) if profile == 'essay' else None
    if essay_section and int(essay_section[1]) > state.get('section', 0):
        state['section'] = int(essay_section[1])
        state.pop('section_title', None)
        if len(raw) < 200:
            if essay_section[2]:
                state['section_title'] = essay_section[2]
            exclude('section heading', href, position, raw)
            return True
