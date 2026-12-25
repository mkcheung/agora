"""Profile `burke`: its arms, moved verbatim from core.py into the hooks HOOKS.md §6 assigns (R1–R4). Also its own
definitions from common.py: BURKE_OTHER_SPEAKERS. BURKE_WORKS stays in common.py, because legacy.py reads it too;
its heading-path arms stay in legacy.py (D6)."""

from ..common import BURKE_WORKS

BURKE_OTHER_SPEAKERS = (
    "MR. BURKE'S SPEECH ON THE REPORT OF THE ARMY ESTIMATES",
    "MR. FOX THEN ROSE", "MR. SHERIDAN THEN ROSE",
    "N.B. AS TO THE PARTICULAR GENTLEMEN", "MR. PITT CONCLUDED THE DEBATE",
)


def init_state(state, source_id, collection):
    state.update(collection=collection, volume="Volume III")


def before_section(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, exclude = run.profile, run.state, run.exclude
    if (profile == 'burke' and state['work'] == BURKE_WORKS['SUBSTANCE_OF_THE_SPEECH']
            and upper.startswith(BURKE_OTHER_SPEAKERS)):
        exclude('editor/other speaker', href, position, raw)
        return True
