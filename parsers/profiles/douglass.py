"""Profile `douglass`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: DOUGLASS_DATELINES, DOUGLASS_PREFACE_LETTER, DOUGLASS_EXCLUDED_NOTES, DOUGLASS_OCCASION_TAILS, DOUGLASS_SIGNATURES, DOUGLASS_APPENDIX, DOUGLASS_PARTS, douglass_text, DOUGLASS_TRANSCRIBER_MARKS, DOUGLASS_REPORTER_LEAD."""

import re

from ..common import set_chapter
from ..text import verse_or_inline

# Douglass (pg202 My Bondage and My Freedom). pg202 prints no Part I heading; its
# chapters I-XXI are labelled with the book's own phrase ("my life as a slave", Ch. XXI synopsis).
DOUGLASS_PARTS = ("Life as a Slave", "Life as a Freeman")

# pg202's Appendix has no heading of its own: each speech or letter opens with an h2 whose printed
# title comes first. None marks Rev. Dr. Campbell's reply (his speech, not Douglass's).
DOUGLASS_APPENDIX = {"RECEPTION SPEECH": "Reception Speech", "DR. CAMPBELL’S REPLY": None,
                     "LETTER TO HIS OLD MASTER": "Letter to His Old Master",
                     "THE NATURE OF SLAVERY": "The Nature of Slavery",
                     "INHUMANITY OF SLAVERY": "Inhumanity of Slavery",
                     "WHAT TO THE SLAVE IS THE FOURTH OF JULY?": "What to the Slave Is the Fourth of July?",
                     "THE INTERNAL SLAVE TRADE": "The Internal Slave Trade",
                     "THE SLAVERY PARTY": "The Slavery Party",
                     "THE ANTI-SLAVERY MOVEMENT": "The Anti-Slavery Movement"}

# The occasion lines of seven Appendix headings (all but the letter) run on into the next <p>.
DOUGLASS_OCCASION_TAILS = {"1846", "December 1, 1850", "December 8, 1850", "Rochester, July 5, 1852",
                           "5, 1852", "Society, in New York, May, 1853.", "Anti-Slavery Bodies, in the Winter of 1855."}

# pg202's endnotes by printed number: 1-5 are James McCune Smith's (his Introduction is not selected);
# 10 and 11 speak of "Mr. Douglass" in the third person (the unnamed editor's).
DOUGLASS_EXCLUDED_NOTES = {1: "introduction note (James McCune Smith)", 2: "introduction note (James McCune Smith)",
                           3: "introduction note (James McCune Smith)", 4: "introduction note (James McCune Smith)",
                           5: "introduction note (James McCune Smith)", 10: "editor note", 11: "editor note"}

# Gutenberg transcriber marks, not the 1855 print: 30 "(sic)" and one missing-quote note.
DOUGLASS_TRANSCRIBER_MARKS = ("(sic)", " [“no close”].")

DOUGLASS_REPORTER_LEAD = "Mr. Douglass rose amid loud cheers, and said: "

DOUGLASS_PREFACE_LETTER = "Letter in the Editor's Preface"

DOUGLASS_DATELINES = {"ROCHESTER, N. Y. July 2, 1855."}

DOUGLASS_SIGNATURES = {"FREDERICK DOUGLASS", "FREDERICK DOUGLASS."}


def douglass_text(element):
    """Douglass's text without the transcriber's marks."""
    text = verse_or_inline(element)
    for mark in DOUGLASS_TRANSCRIBER_MARKS:
        text = text.replace(mark, '')
    return text.removeprefix(DOUGLASS_REPORTER_LEAD)


def before_excluded(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, context, exclude, reset = run.profile, run.state, run.context, run.exclude, run.reset
    if kind == 'body' and profile == 'douglass' and upper.startswith('TO HONORABLE GERRIT SMITH'):
        reset('division', 'part', 'chapter', 'chapter_title', 'heading', 'subheading')
        state['heading'] = 'Dedication'
        context['active'] = True
    if kind == 'body' and profile == 'douglass' and raw in DOUGLASS_DATELINES:
        # Douglass's letter in the Editor's Preface starts here.
        context['active'] = state.get('heading') == DOUGLASS_PREFACE_LETTER
        exclude('letter dateline', href, position, raw)
        return True


def before_section(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, context, exclude, notes = run.profile, run.state, run.context, run.exclude, run.notes
    if profile == 'douglass' and kind == 'body':
        if context.pop('occasion', False) and raw in DOUGLASS_OCCASION_TAILS:
            state['subheading'] = f"{state['subheading']} {raw}"
            exclude('heading continuation', href, position, raw)
            return True
        if context.pop('synopsis', False):
            if 'letter' not in element.get('class', []):
                raise ValueError(f'Douglass chapter without its synopsis: {href}:{position}')
            exclude('chapter synopsis', href, position, raw)
            return True
        if raw in DOUGLASS_SIGNATURES:
            if state.get('heading') == DOUGLASS_PREFACE_LETTER:
                context['active'] = False  # the editor closes the preface
            exclude('author signature', href, position, raw)
            return True
        if state.get('division') == 'Appendix' and raw.startswith('[') and raw.endswith(']'):
            exclude('editor note', href, position, raw)  # "[After an eloquent ... exposition ...]"
            return True
        if context.get('notes_area'):
            if 'foot' in element.get('class', []):
                if not (printed := re.match(r'\d+', raw)):
                    raise ValueError(f'Douglass note without its printed number at {href}:{position}: {raw[:60]}')
                context['open_note'] = number = int(printed[0])
                if number in DOUGLASS_EXCLUDED_NOTES:
                    exclude(DOUGLASS_EXCLUDED_NOTES[number], href, position, raw)
                else:
                    notes.append((element, href, position, None))  # owned through its backlink
                return True
            if context.get('open_note') == 8:
                # Note 8 copies Thomas Auld's bill of sale and Hugh Auld's deed of manumission.
                exclude('quoted legal documents (Thomas and Hugh Auld)', href, position, raw)
                return True
            raise ValueError(f'Unexpected paragraph among Douglass notes: {href}:{position}')


def note_label(run, element, href, position, ids):
    if not (printed := re.search(r'\d+', element.get_text())):
        raise ValueError(f'Douglass note without a printed number: {href}:{position}')
    return printed[0]  # the printed note number


def heading(element, state, context, text, upper, chapter, clear, division):
    appendix = next((key for key in DOUGLASS_APPENDIX if upper.startswith(key)), None)
    if upper in {'MY BONDAGE AND MY FREEDOM', 'BY FREDERICK DOUGLASS', 'CONTENTS'}:
        context['active'] = False  # title pages and contents
    elif upper == 'EDITOR’S PREFACE':
        division()
        state['heading'] = DOUGLASS_PREFACE_LETTER
        context['active'] = False  # the editor's words; Douglass's letter opens at its dateline
    elif upper == 'INTRODUCTION':
        context['active'] = False  # James McCune Smith's
    elif upper == 'LIFE AS A FREEMAN':
        division(DOUGLASS_PARTS[1])
        context['active'] = False  # until its first chapter
    elif chapter:
        if state.get('division') not in DOUGLASS_PARTS:
            division(DOUGLASS_PARTS[0])
        clear('heading', 'chapter_title')
        set_chapter(state, chapter)
        context['active'] = True
        context['synopsis'] = True  # every chapter opens with one
    elif appendix and DOUGLASS_APPENDIX[appendix] is None:
        division()
        context['active'] = False
    elif appendix:
        division('Appendix')
        state['part'] = DOUGLASS_APPENDIX[appendix]
        state['subheading'] = text[len(appendix):].lstrip(' .').strip()
        context['occasion'] = True  # the occasion line may run on into the next <p>
    elif upper == 'FOOTNOTES':
        context['notes_area'] = context['active'] = True
    elif not context['active']:
        return
    else:
        raise ValueError(f'Unrecognised Douglass heading: {text}')


def text_whole(element, profile):
    return douglass_text(element)
