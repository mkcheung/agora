"""Profile `bill_of_rights`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4)."""

import re

from ..text import roman_to_int


def g8_heading(element, state, context, division, text, upper):
    if upper.startswith(('PASSED BY CONGRESS', 'RATIFIED')):
        context.setdefault('document_dates', []).append(text)
    elif element.name == 'h3' and re.fullmatch(r'[IVX]+', upper):
        number = roman_to_int(upper)
        if not 1 <= number <= 10:
            raise ValueError(f'Unexpected Bill of Rights amendment: {text}')
        if 'document_dates' not in context:
            raise ValueError(f'Bill of Rights amendment before its passed/ratified dates: {text}')
        division('Amendment ' + upper)
        state.update(label_is_editorial=True, dateline='; '.join(context['document_dates']))
    elif context['active']:
        raise ValueError(f'Unexpected Bill of Rights heading: {text}')
