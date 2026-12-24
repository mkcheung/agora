"""Profile `groundwork`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4)."""

import re


def before_foot_notes(run, kind, element, raw, upper, href, position, last_doc):
    profile, notes = run.profile, run.notes
    if profile == 'groundwork' and element.name == 'pre' and raw.startswith('*'):
        notes.append((element, href, position, last_doc))
        return True


def heading(element, state, context, text, upper, chapter, clear, division):
    if upper == 'PREFACE':
        division('Preface')
    elif not context['active']:
        return
    elif match := re.match(r'^(FIRST|SECOND|THIRD) SECTION[—.-]+(.*)', text, re.IGNORECASE):
        division(match[1].title() + ' Section')
        state['division_title'] = match[2]
    elif upper == 'THE END':
        context['active'] = False
    elif element.name == 'h2':
        state['subheading'] = text
    else:
        raise ValueError(f'Unrecognised Groundwork heading: {text}')


def text_after(element, profile, text):
    text = text.replace('*', '').strip()
    return text
