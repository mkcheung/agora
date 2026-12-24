"""Profile `critique`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: is_run_in, set_critique_section."""

import re

from ..common import set_chapter
from ..text import roman_to_int


def set_critique_section(state, number):
    """A § number replaces a 'Section N' heading as the finer locator."""
    state['section'] = number
    if state.get('heading', '').startswith('Section '):
        state.pop('heading')


def is_run_in(element, raw):
    classes = set(element.get('class', []))
    return element.name == 'p' and not classes & {'poem', 'letter', 'noindent', 'footnote'} and (
        'center' in classes or raw.isupper() and len(raw.split()) <= 12)


def before_section(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, run_ins = run.profile, run.state, run.run_ins
    if profile == 'critique' and element.name == 'p':
        if section_mark := re.fullmatch(r'§\s*(\d+)\.?', raw):
            set_critique_section(state, int(section_mark[1]))
            return True
        if is_run_in(element, raw):
            run_ins.append((element, href, position))
            return True


def heading(element, state, context, text, upper, chapter, clear, division):
    section = re.search(r'§\s*([IVX]+|\d+)\b', text)
    if match := re.match(r'^PREFACE TO THE (FIRST|SECOND) EDITION', upper):
        division('Preface to the ' + match[1].title() + ' Edition')
    elif not context['active']:
        return
    elif upper == 'INTRODUCTION' and element.name == 'h2':
        division('Introduction')
    elif re.match(r'^(I|II)\. TRANSCENDENTAL DOCTRINE OF (ELEMENTS|METHOD)', upper):
        # The Doctrine of Elements has no label of its own; its Parts name the division.
        division('Doctrine of Method' if 'METHOD' in upper else None)
    elif re.match(r'^(FIRST|SECOND) PART', upper):
        division('Transcendental Aesthetic' if 'ÆSTHETIC' in upper else 'Transcendental Logic')
    elif re.match(r'^(FIRST|SECOND) DIVISION', upper):
        division('Transcendental Analytic' if upper.startswith('FIRST') else 'Transcendental Dialectic')
    elif match := re.search(r'\bBOOK\s+([IVX]+)\b', upper):
        clear('chapter', 'chapter_title', 'heading', 'section')
        state['book'] = 'Book ' + match[1]
        context['base'] = None
    elif chapter:
        clear('heading', 'section')
        set_chapter(state, chapter)
        context['base'] = None
    elif upper.startswith('APPENDIX'):
        clear('book', 'chapter', 'chapter_title', 'section')
        state['heading'] = context['base'] = 'Appendix'
    elif match := re.match(r'^SECTION\s+([IVX]+)\b', upper):
        clear('section')
        state['heading'] = context['base'] = 'Section ' + match[1]
    elif re.match(r'^(TRANSCENDENTAL DIALECTIC\W+)?INTRODUCTION\b', upper):
        clear('section')
        state['heading'] = context['base'] = 'Introduction'
    elif section:
        pass
    elif match := re.match(r'^([IVX]+)\.\s+(.*)', text):
        clear('section')
        base = context.get('base')
        if base == 'Introduction':
            state['heading'] = 'Introduction, Section ' + match[1]
        elif base and base.startswith('Section ') and match[2].startswith('Solution'):
            state['heading'] = base + ', Solution ' + match[1]
        elif state.get('division') == 'Introduction':
            state['heading'] = 'Section ' + match[1]
        else:
            raise ValueError(f'Numbered Critique heading without parent: {text}')
    elif upper == 'TRANSCENDENTAL DOCTRINE OF THE FACULTY OF JUDGEMENT OR, ANALYTIC OF PRINCIPLES':
        clear('heading', 'section')
        context['base'] = None
    else:
        raise ValueError(f'Unrecognised Critique heading: {text}')
    if section:
        set_critique_section(state, roman_to_int(section[1]))
