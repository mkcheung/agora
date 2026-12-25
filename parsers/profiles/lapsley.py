"""Profile `lapsley`: its arms, moved verbatim from dispatch.py into the hooks HOOKS.md §6 assigns (R1–R4). Its
g8_body hook returns an exclusion reason, or PASS to fall through to the shared arms after it; it must never
return None (that would skip the shared lapsley/briggs arm). HOOKS.md §4, §8 item 12."""

import re

from ..works import G8_TITLES, g8_work
from .base import PASS


def g8_heading(element, state, context, division, text, upper):
    source = state['source_id']
    wanted = {
        'pg2653': [('ADDRESS BEFORE THE YOUNG MEN', 'lyceum')],
        'pg2654': [('REPLY TO SENATOR DOUGLAS', 'peoria')],
        'pg2658': [('TO HORACE GREELEY.', 'greeley'),
                   ('EMANCIPATION PROCLAMATION, JANUARY 1, 1863.', 'proclamation')],
        'pg2659': [('ADDRESS AT GETTYSBURG', 'gettysburg'), ('TO A. G. HODGES.', 'hodges'),
                   ('SECOND INAUGURAL ADDRESS', 'second_inaugural')],
    }
    selected = next((key for prefix, key in wanted.get(source, ()) if upper.startswith(prefix)), None)
    debate = re.search(r'\b(FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|LAST)(?: JOINT)? DEBATE.*?\bAT\s+([A-Z]+)', upper)
    turn = re.fullmatch(r"(?:MR\.?\s*)?LINCOLN'S (REPLY|REJOINDER)\.?", upper)
    if selected:
        g8_work(state, context, selected, 'Abraham Lincoln')
        if date := re.search(r'[A-Z]+ \d+, 18\d\d', text, re.IGNORECASE):
            state['dateline'] = date[0]
    elif source == 'pg2655' and upper == 'THE LINCOLN-DOUGLAS DEBATES I':
        context.update(active=False, await_house=True)
    elif source in ('pg2655', 'pg2656') and debate:
        g8_work(state, context, 'debates', 'Abraham Lincoln')
        order, place = debate.groups()
        ordinal = 'Seventh' if order == 'LAST' else order.title()
        state.update(division=f'{ordinal} Joint Debate, at {place.title()}',
                     part="Lincoln's Reply" if order in ('FIRST', 'THIRD', 'FIFTH', 'LAST')
                     else "Lincoln's Opening Speech")
        if date := re.search(r'[A-Z]+ \d+, 1858', text, re.IGNORECASE):
            state['dateline'] = date[0]
            state['division'] += ', ' + date[0]
    elif context['active'] and turn and state.get('work') == G8_TITLES['debates']:
        state['part'] = "Lincoln's " + turn[1].title()
    elif context['active'] and upper in {'INTERROGATORIES:', "CAMPBELL'S REPLY."}:
        pass  # Lincoln reads these exhibits; G7's block-voice rules mark their quotations.
    elif context['active'] and element.name == 'h3':
        if re.search(r'\b18\d\d\b', text):
            state['dateline'] = text
            if state.get('work') == G8_TITLES['debates'] and re.fullmatch(r'[A-Z]+ \d+, 1858', upper):
                state['division'] += ', ' + text.title()
        elif not upper.startswith(('SPEECH AT PEORIA, ILLINOIS,', 'THE PRESIDENT OF THE UNITED STATES OF AMERICA:')):
            raise ValueError(f'Unexpected selected Lapsley subheading: {text}')
    elif element.name in ('h1', 'h2'):
        context['active'] = False
    elif context['active']:
        raise ValueError(f'Unexpected selected Lapsley heading: {text}')


def g8_body(profile, element, state, context, raw, upper):
    if state['source_id'] == 'pg2655' and context.get('await_house'):
        if upper.endswith('SPEECH AT SPRINGFIELD, JUNE 17, 1858'):
            g8_work(state, context, 'house_divided', 'Abraham Lincoln')
            state['dateline'] = 'June 17, 1858 (printed; delivered June 16, 1858)'
            context['await_house'] = False
            return 'speech title (printed date)'
    if context['active']:
        if state.get('work') == G8_TITLES['lyceum'] and raw == 'January 27, 1838.':
            state['dateline'] = raw
        if state.get('work') == G8_TITLES['peoria'] and raw.startswith('The audience signified their assent to the arrangement,'):
            return 'reporter narration'
        if re.fullmatch(r"MR\.? LINCOLN'S (REPLY|REJOINDER)\.?", upper):
            state['part'] = "Lincoln's " + ('Rejoinder' if 'REJOINDER' in upper else 'Reply')
            return 'speaker label'
        if upper.startswith(('POLITICAL SPEECHES & DEBATES', 'DELIVERED AT ')) or upper in {
                '(MR. DOUGLAS WAS NOT PRESENT.)', 'HON. S. A. DOUGLAS:', 'HON. HORACE GREELEY:',
                'HON. HORACE GREELEY.', 'A. G. HODGES, ESQ., FRANKFORT, KENTUCKY:',
                'YOURS,', 'YOURS TRULY,',
                'DEAR SIR:', 'MY DEAR SIR:', 'YOUR OBEDIENT SERVANT,', 'YOURS, VERY TRULY,',
                'VERY RESPECTFULLY, YOUR OBEDIENT SERVANT,'}:
            return 'title, dateline or salutation'
        if upper in {'A. LINCOLN.', 'ABRAHAM LINCOLN.', 'WILLIAM H. SEWARD, SECRETARY OF STATE.',
                     'BY THE PRESIDENT: WILLIAM H. SEWARD, SECRETARY OF STATE.'}:
            return 'author signature/countersignature'
    return PASS
