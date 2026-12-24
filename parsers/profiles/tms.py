"""Profile `tms`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4)."""

import re

from ..text import roman_to_int


def text_line(run, kind, element, raw, upper, href, position, last_doc):
    profile, context, exclude = run.profile, run.context, run.exclude
    if kind == "text" and context['active'] and profile == 'tms':
        if upper in {'THE END.', 'THE END'}:
            context['active'] = False
        exclude('unmarked line (structure note or verse fragment)', href, position, raw)
        return True


def heading(element, state, context, text, upper, chapter, clear, division):
    if match := re.match(r'^PART\s+([IVX]+)\.\s*(.*?)\.?$', text):
        division('Part ' + match[1])
        state['division_title'] = match[2]
    elif not context['active']:
        return
    elif match := re.match(r'^SECTION\s+([IVX]+)\.', upper):
        clear('part', 'chapter', 'chapter_title', 'heading')
        state['part'] = 'Section ' + match[1]
    elif match := re.match(r'^CHAP\.\s+([IVX]+)\.\s*(.*?)\.?$', text):
        clear('heading')
        state['chapter'] = roman_to_int(match[1])
        state['chapter_title'] = match[2]
    elif upper == 'INTRODUCTION.':
        clear('chapter', 'chapter_title')
        state['heading'] = 'Introduction'
    elif upper.startswith('CONSIDERATIONS CONCERNING THE FIRST FORMATION OF LANGUAGES'):
        context['active'] = False  # a separate dissertation, not the Theory
    else:
        raise ValueError(f'Unrecognised Theory of Moral Sentiments heading: {text}')
