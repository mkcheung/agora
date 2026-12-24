"""Profile `equiano`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: EQUIANO_LINES, EQUIANO_PAUSES, EQUIANO_SIGNATURES, EQUIANO_CHAPTER_RE, EQUIANO_OTHER_HANDS."""

import re

from ..text import inline_text, is_verse, roman_to_int
from .base import PASS

# Equiano's arguments head each chapter in his own (third-person) words; their first clause titles it.
EQUIANO_CHAPTER_RE = re.compile(r'^CHAP(?:TER)?\.?\s+([IVXL]+)\.?$')

# The six papers by other hands that Equiano prints in full, each in its own div.blockquot;
# a marker found in the container's text labels all of its blocks.
EQUIANO_OTHER_HANDS = ("I Robert King, of the parish of St. Anthony",   # deed of manumission, 1766
                       "The bearer hereof, Gustavus Vassa, was my slave",  # Robert King's certificate, 1767
                       "The bearer, Gustavus Vassa, has served me",  # Charles Irving's certificate, 1776
                       "I have resided near seven years on the coast of Africa",  # Matthew Macnamara, 1779
                       "I have resided near five years on Senegambia",  # Thomas Wallace, 1779
                       "Whereas you were directed, by our warrant")  # the Navy Board's warrant, 1787

# Bare text lines (no element) and the exclusion reason recorded for each.
EQUIANO_LINES = {"LIST of SUBSCRIBERS.": "subscriber list", "END OF THE FIRST VOLUME.": "end marker",
                 "VOLUME II": "structural heading", "MISCELLANEOUS VERSES,": "structural heading",
                 "or": "structural heading", ".": "stray punctuation",
                 "THE END.": "end marker",  # stays selected: Chapter XII's notes follow
                 "Transcriber’s Notes": "transcriber note"}

# The lines after which selection pauses, and the reason recorded for what is skipped.
EQUIANO_PAUSES = {"LIST of SUBSCRIBERS.": "subscriber list",
                  "END OF THE FIRST VOLUME.": "Volume II title-page epigraphs (scripture)",
                  "Transcriber’s Notes": "transcriber note"}

EQUIANO_SIGNATURES = {"I am, My Lords and Gentlemen, Your most obedient, And devoted humble servant, "
                      "Olaudah Equiano, or Gustavus Vassa.", "GUSTAVUS VASSA.",
                      "Gustavus Vassa, The Oppressed Ethiopean."}


def init_state(state, source_id, collection):
    state["volume"] = "Volume I"  # "VOLUME II" (bare text) switches it


def before_excluded(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, context, exclude, reset = run.profile, run.state, run.context, run.exclude, run.reset
    if kind == 'body' and profile == 'equiano' and upper.startswith('TO THE LORDS SPIRITUAL AND TEMPORAL'):
        reset('chapter', 'chapter_title', 'heading')
        state['heading'] = 'Dedication to the Parliament of Great Britain'
        context['active'] = True
        exclude('dedication address', href, position, raw)
        return True


def text_line(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, context, exclude = run.profile, run.state, run.context, run.exclude
    if kind == "text" and profile == 'equiano' and raw in EQUIANO_LINES:
        if raw in EQUIANO_PAUSES:
            context['active'] = False
            context['skip_reason'] = EQUIANO_PAUSES[raw]
        elif raw == 'VOLUME II':
            state['volume'] = 'Volume II'
        elif raw == 'MISCELLANEOUS VERSES,':
            state['heading'] = 'Miscellaneous Verses'  # its "or" and subtitle follow
            context['verse_title'] = True
        exclude(EQUIANO_LINES[raw], href, position, raw)
        return True


def after_inactive(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, context, exclude = run.profile, run.state, run.context, run.exclude
    if profile == 'equiano' and kind == 'body':
        if raw in EQUIANO_SIGNATURES:
            exclude('author signature', href, position, raw)
            return True
        if context.pop('verse_title', False):
            if not raw.startswith('Reflections on the State of my mind'):
                raise ValueError(f'Expected the subtitle of the Miscellaneous Verses: {raw[:60]}')
            exclude('structural heading', href, position, raw)
            return True
        if context.pop('await_argument', False):
            state['chapter_title'] = raw.split('—', 1)[0].rstrip('.')  # the argument stays as text


def heading(element, state, context, text, upper, chapter, clear, division):
    # The dedication, subscriber list, volume and verse markers are body blocks or bare text;
    # parse_epub handles them. Headings mark only chapters and note areas.
    if match := EQUIANO_CHAPTER_RE.match(upper):
        clear('chapter', 'chapter_title', 'heading')
        state['chapter'] = roman_to_int(match[1])
        context['active'] = True
        context['await_argument'] = True  # the chapter's argument paragraph comes next
    elif upper == 'FOOTNOTES:':
        pass
    elif not context['active']:
        if upper == 'CONTENTS':
            context['skip_reason'] = 'contents'
        return  # title page, contents, "THE LIFE, &c."
    else:
        raise ValueError(f'Unrecognised Equiano heading: {text}')


def voice(profile, element, state, text, context):
    if is_verse(element):  # every verse but his own "Miscellaneous Verses" is quoted
        return None if state.get('heading') == 'Miscellaneous Verses' else 'quotation'
    box = element.find_parent(class_='blockquot')
    if box is not None and any(marker in inline_text(box) for marker in EQUIANO_OTHER_HANDS):
        return 'document'
    return PASS
