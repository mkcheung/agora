"""Profile `wollstonecraft`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: WOLLSTONECRAFT_NOTE_RE."""

import re

from ..text import roman_to_int

WOLLSTONECRAFT_NOTE_RE = re.compile(r"^\(\*?Footnote\.\s*")


def before_foot_notes(run, kind, element, raw, upper, href, position, last_doc):
    exclude, notes = run.exclude, run.notes
    if raw == 'M. W.' or not raw.replace('*', '').strip():
        exclude('signature/asterisk rule', href, position, raw)
        return True
    if WOLLSTONECRAFT_NOTE_RE.match(raw):
        notes.append((element, href, position, last_doc))
        return True


def heading(element, state, context, text, upper, chapter, clear, division):
    if upper == 'TO' and element.name == 'h4':
        state['heading'] = 'Dedication'
        context['active'] = True
    elif not context['active']:
        return
    elif upper == 'INTRODUCTION.':
        clear('chapter', 'chapter_title', 'section')
        state['heading'] = 'Introduction'
    elif chapter and element.name == 'h4':
        clear('heading', 'chapter_title', 'section')
        state['chapter'] = roman_to_int(chapter[1])
    elif match := re.match(r'^SECTION\s+(\d+)\.(\d+)', upper):
        if int(match[1]) != state.get('chapter'):
            raise ValueError('Wollstonecraft section outside its chapter')
        state['section'] = int(match[2])
    elif (state.get('heading') == 'Dedication' and element.name == 'h5') or upper.startswith(('A VINDICATION OF THE RIGHTS OF WOMAN', 'VINDICATION OF THE RIGHTS OF WOMAN')):
        pass
    elif element.name == 'h5' and 'chapter' in state and 'chapter_title' not in state:
        state['chapter_title'] = text
    else:
        raise ValueError(f'Unrecognised Wollstonecraft heading: {text}')


def text_after(element, profile, text):
    if WOLLSTONECRAFT_NOTE_RE.match(text):
        # Drop the "(*Footnote." opener and only its matching closing parenthesis.
        text = WOLLSTONECRAFT_NOTE_RE.sub('', text, count=1).removesuffix(')')
    text = text.replace('*', '').replace('>From', 'From')
    return text
