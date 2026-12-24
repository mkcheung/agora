"""Profile `spinoza`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: SPINOZA_NOTE_RE, SPINOZA_BARE_MARKERS, SPINOZA_MARKER_RE, SPINOZA_NUMBER_RE, SPINOZA_SECTION_RE."""

import re

from ..text import roman_to_int

# Volunteer sentence numbers "(12)" / "(16:31)" open a sentence; Elwes' own "(1)," enumerations do not.
SPINOZA_NUMBER_RE = re.compile(r"(?<!\w)\((?:\d+:)?\d+\)\s*(?=[A-Z0-9\"“‘'(\[])")

SPINOZA_MARKER_RE = re.compile(r"\s*\[Endnote (\d+)\]")

SPINOZA_NOTE_RE = re.compile(r"^\[?Endnote (\d+)\]?\.?\s*")  # "[Endnote 32]" has no period

# Three endnotes are marked in the body only by a bare "(N)"; found by hand in pg989/pg990.
SPINOZA_BARE_MARKERS = {"constancy(3)": 3, "self-evident (6)": 6, "writings (17)": 17}

# Volunteer section markers "[16:1]" (pg992) are not Spinoza's text either.
SPINOZA_SECTION_RE = re.compile(r"\s*\[\d+:\w+\]")


def before_section(run, kind, element, raw, upper, href, position, last_doc):
    profile, context, exclude, notes, spinoza_markers = run.profile, run.context, run.exclude, run.notes, run.spinoza_markers
    if profile == 'spinoza' and context.get('endnotes'):
        if number := SPINOZA_NOTE_RE.match(raw):
            owner = spinoza_markers.get(int(number[1]))  # None leaves the note unresolved: loud
            notes.append((element, href, position, owner))
            run.spinoza_last_note_owner = owner
        elif re.match(r'^\((?:\d+:)?\d+\)', raw) and run.spinoza_last_note_owner is not None:
            notes.append((element, href, position, run.spinoza_last_note_owner))  # a note's next paragraph
        else:
            exclude('endnote area label', href, position, raw)
        return True


def after_doc(run, raw, doc):
    spinoza_markers = run.spinoza_markers
    for marker in SPINOZA_MARKER_RE.findall(raw):
        spinoza_markers.setdefault(int(marker), doc)
    for marker, number in SPINOZA_BARE_MARKERS.items():
        if marker in raw:
            spinoza_markers.setdefault(number, doc)


def heading(element, state, context, text, upper, chapter, clear, division):
    match = re.match(r'^(?:\[\d+:\d+\]\s*)?CHAPTER\s+([IVXL]+)\b\.?\s*(?:-\s*)?(.*?)\.?$', text, re.IGNORECASE)
    if upper.startswith('PREFACE'):
        division()
        state['heading'] = 'Preface'
    elif match:
        division()
        state['chapter'] = roman_to_int(match[1])
        if match[2]:
            state['chapter_title'] = match[2]
    elif upper.startswith("AUTHOR'S ENDNOTES"):
        context['endnotes'] = True  # the paragraphs that follow are notes, not prose
    elif not context['active']:
        return
    else:
        raise ValueError(f'Unrecognised Spinoza heading: {text}')


def text_after(element, profile, text):
    text = SPINOZA_NOTE_RE.sub('', text, count=1)
    for marker in SPINOZA_BARE_MARKERS:
        text = text.replace(marker, marker.split('(')[0].rstrip())
    text = text.replace(', [Endnore 6],', ',')  # a misspelt, misplaced copy of note 6's marker
    text = SPINOZA_SECTION_RE.sub('', SPINOZA_MARKER_RE.sub('', text))
    text = SPINOZA_NUMBER_RE.sub('', text).strip()
    return text
