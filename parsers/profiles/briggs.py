"""Profile `briggs`: its arms, moved verbatim from core.py and dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: BRIGGS_GLOSS_RE."""

import re

from ..works import g8_work

BRIGGS_GLOSS_RE = re.compile(r"\s*\[(?:Southernmost Illinois|Senator Douglas|President Pierce|"
                             r"Chief Justice Taney|President Buchanan|[1-7])\]")


def text_line(run, kind, element, raw, upper, href, position, last_doc):
    profile, exclude = run.profile, run.exclude
    if kind == 'text' and profile == 'briggs' and raw == '*':
        exclude('omission marker (abridged by the editor)', href, position, raw)
        return True


def g8_heading(element, state, context, division, text, upper):
    if upper == 'COOPER INSTITUTE SPEECH':
        g8_work(state, context, 'cooper_union', 'Abraham Lincoln')
    elif upper == "LINCOLN'S FIRST INAUGURAL ADDRESS":
        g8_work(state, context, 'first_inaugural', 'Abraham Lincoln')
    elif upper.startswith('LINCOLN-DOUGLAS DEBATE FIRST JOINT DEBATE'):
        context['active'] = False
    elif upper == "DOUGLAS'S OPENING SPEECH":
        g8_work(state, context, 'debates', 'Stephen A. Douglas')
        state.update(division='First Joint Debate, at Ottawa, August 21, 1858',
                     part="Douglas's Opening Speech", dateline='August 21, 1858')
    elif element.name in ('h1', 'h2') or upper == "LINCOLN'S REPLY":
        context['active'] = False
    elif context['active']:
        raise ValueError(f'Unexpected Briggs heading: {text}')


def text_after(element, profile, text):
    text = BRIGGS_GLOSS_RE.sub('', text).strip()
    return text
