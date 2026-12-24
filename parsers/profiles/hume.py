"""Profile `hume`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: HUME_NOTE_OPEN."""

import re

from ..text import roman_label, roman_to_int

# pg4320 prints Hume's longer notes as standalone blocks between paragraphs, usually
# <pre>[Footnote: ...]</pre>, once as a <p>[FOOTNOTE: ...] and once misspelled
# "[Footenote:". One note runs on through two <p>s and closes with "]".
HUME_NOTE_OPEN = re.compile(r"^\[\s*Foot(?:e)?note\b[^:]*:\s*", re.IGNORECASE)


def before_section(run, kind, element, raw, upper, href, position, last_doc):
    profile, source_id, state, notes = run.profile, run.source_id, run.state, run.notes
    if profile == 'hume' and source_id == 'pg4320' and (run.hume_note_open or HUME_NOTE_OPEN.match(raw)):
        notes.append((element, href, position, last_doc))
        run.hume_note_open = not raw.rstrip().endswith((']', '].'))
        return True
    if profile == 'hume' and (number := element.select_one('.mnum')):
        if not (digits := re.search(r'\d+', number.get_text())):
            raise ValueError(f'Hume section marker without a number at {href}:{position}: {raw[:60]}')
        state['section'] = int(digits[0])


def note_fallback_owner(run, element, owner, preceding):
    profile, source_id = run.profile, run.source_id
    if owner is None and profile == 'hume' and source_id == 'pg4320':
        owner = preceding
    return owner


def heading(element, state, context, text, upper, chapter, clear, division):
    if match := re.match(r'^SECTION\s+([IVX]+|\d+)\.?(?:\s+(.+?))?\.?$', upper):
        division('Section ' + roman_label(roman_to_int(match[1])))
        if match[2]:  # pg4320 prints the title on the SECTION line itself
            state['division_title'] = match[2]
    elif not context['active']:
        return
    elif match := re.match(r'^APPENDIX\s+([IVX]+)\.\s+(.+?)\.?$', upper):
        division('Appendix ' + roman_label(roman_to_int(match[1])))
        state['division_title'] = match[2]
    elif upper == 'INDEX.':
        context['active'] = False
    elif upper == 'FOOTNOTES.':
        pass
    elif element.name == 'h3':
        state['division_title'] = text.rstrip('.')
    elif match := re.match(r'^PART\s+([IVX]+)\.?$', upper):
        state['part'] = 'Part ' + match[1]
    else:
        raise ValueError(f'Unrecognised Hume heading: {text}')


def text_after(element, profile, text):
    text = re.sub(r'^Footnote\s+\d+:\s*(?:\(return\))?\s*', '', text)
    return text


def note_text_late(element, profile, source_id, text):
    if profile == 'hume' and source_id == 'pg4320':
        text = HUME_NOTE_OPEN.sub('', text, count=1).removesuffix(']').rstrip()
    return text
