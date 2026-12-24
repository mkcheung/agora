"""Profile `grimke`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: GRIMKE_LETTER_RE."""

import re

from ..text import inline_text
from .base import PASS

GRIMKE_LETTER_RE = re.compile(r"^LETTER\s+([IVXL]+)\.\s*(.*?)\.?$")


def after_inactive(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, context, exclude = run.profile, run.state, run.context, run.exclude
    if profile == 'grimke' and kind == 'body' and element.find_parent(class_='blockquot') is None:
        classes = set(element.get('class', []))
        if context.pop('await_dateline', False) and 'right' in classes:
            state['dateline'] = raw  # where and when the letter was written; metadata only
            exclude('dateline', href, position, raw)
            return True
        if 'center' in classes and raw.startswith('Thine') or 'right' in classes and raw.startswith('Sarah M. Grimk'):
            exclude('letter closing/signature', href, position, raw)
            return True


def heading(element, state, context, text, upper, chapter, clear, division):
    # Fifteen letters to Mary S. Parker; each heading is "LETTER N. TITLE." and a dateline follows.
    if match := GRIMKE_LETTER_RE.match(text):
        division('Letter ' + match[1])
        state['division_title'] = match[2]
        context['await_dateline'] = True
    elif not context['active']:
        return  # the title page and the "LETTERS." heading
    elif upper in {'DUTIES OF WOMEN.', 'CONCLUSION.'}:
        state['heading'] = 'Duties of Women' if upper.startswith('DUTIES') else 'Conclusion'  # in Letter XV
    elif upper == 'FOOTNOTES:':
        pass  # her notes follow as div.footnote blocks and resolve by link
    elif upper.startswith('TRANSCRIBER'):
        context['active'] = False
    else:
        raise ValueError(f'Unrecognised Grimke heading: {text}')


def text_inline(element, profile):
    if profile == 'grimke' and 'poetry' in element.get('class', []):
        return inline_text(element, preserve_lines=True)
    return PASS


def voice(profile, element, state, text, context):
    # block quotations, and verse wholly inside her single quotation marks
    if (element.find_parent(class_="blockquot") is not None
            or "poetry" in element.get("class", []) and text.startswith("‘")):
        return 'quotation'
    return PASS
