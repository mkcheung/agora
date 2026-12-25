"""Profile `constitution`: its arms, moved verbatim from dispatch.py into the hooks HOOKS.md §6 assigns (R1–R4). Its
g8_body hook returns an exclusion reason, or PASS to fall through to the shared arms after it; it must never
return None (that would skip the shared lapsley/briggs arm). HOOKS.md §4, §8 item 12."""

import re

from ..works import LOCATOR_FORMATS
from .base import PASS


def g8_heading(element, state, context, division, text, upper):
    if upper.startswith('THE CONSTITUTION OF THE UNITED STATES'):
        division()
        state.update(heading='Preamble', label_is_editorial=True)
    elif match := re.fullmatch(r'ARTICLE\s+([IVX]+)', upper):
        division('Article ' + match[1])
        state.pop('label_is_editorial', None)
    elif context['active']:
        raise ValueError(f'Unexpected Constitution heading: {text}')


def g8_body(profile, element, state, context, raw, upper):
    if element.name == 'pre':
        return "transcriber's note"
    if element.find_parent(id='sig') is not None:
        return 'signatures'
    if upper.startswith('DONE IN CONVENTION'):
        for key in LOCATOR_FORMATS:
            state.pop(key, None)
        state.update(heading='Attestation', label_is_editorial=True)
    elif match := re.match(r'^SECTION\s+(\d+)\.', upper):
        state['part'] = 'Section ' + match[1]
    return PASS
