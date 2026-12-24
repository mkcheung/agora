"""Profile `paine`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: PAINE_END_LINES, PAINE_PRE_HEADINGS, PAINE_EDITOR_TAIL_RE, PAINE_EDITOR_NOTE_RE."""

import re

from ..common import set_chapter

# Conway's 1896 notes sit inline in square brackets, signed "—Editor." (Paine's own are signed
# "—Author." and stay); the redactor also left one bracketed remark.
PAINE_EDITOR_NOTE_RE = re.compile(r"\s*\[(?:Here Mr\. Paine includes[^\[\]]*|[^\[\]]*—\s*Editor\.(?:\s*\(Conway\))?)\]")

PAINE_EDITOR_TAIL_RE = re.compile(r"—\s*Editor\.(?:\s*\(Conway\))?\]$")

# Rights of Man prints these section titles as <pre> blocks rather than headings.
PAINE_PRE_HEADINGS = {"DECLARATION OF THE RIGHTS OF MAN AND OF CITIZENS BY THE NATIONAL ASSEMBLY OF FRANCE":
                          "Declaration of the Rights of Man and of Citizens",  # quoted by Paine, not his words
                      "MISCELLANEOUS CHAPTER": "Miscellaneous Chapter", "CONCLUSION": "Conclusion",
                      "TO M. DE LA FAYETTE": "Dedication to M. de la Fayette"}

PAINE_END_LINES = {"END OF PART I.", "-END OF PART II.-", "END OF PART II"}


def after_heading(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, context, exclude, reset = run.profile, run.state, run.context, run.exclude, run.reset
    if profile == 'paine' and element.name == 'pre' and upper in PAINE_PRE_HEADINGS:
        reset('chapter', 'chapter_title', 'part')
        state['part'] = PAINE_PRE_HEADINGS[upper]
        context['active'] = True  # the Lafayette dedication follows an unselected preface
        exclude('structural heading', href, position, raw)
        return True
    if profile == 'paine' and context['active'] and upper in PAINE_END_LINES:
        exclude('end marker', href, position, raw)
        return True
    if profile == 'paine' and context['active'] and upper in {'THOMAS PAINE', 'THOMAS PAINE.'}:
        exclude('author signature', href, position, raw)
        return True


def before_section(run, kind, element, raw, upper, href, position, last_doc):
    profile, exclude = run.profile, run.exclude
    if profile == 'paine' and PAINE_EDITOR_TAIL_RE.search(raw) and '[' not in raw:
        exclude('editor note', href, position, raw)  # the tail of a note opened earlier
        return True


def heading(element, state, context, text, upper, chapter, clear, division):
    # Part I/II are divisions and the prefaces and named sections are parts, so each is its own
    # translation section (reader.STRUCTURAL_FIELDS); the locators read the same as headings would.
    age = re.match(r'^THE AGE OF REASON\s*[—-]\s*PART (I|II)$', upper)
    if upper.startswith("PAINE'S PREFACE TO THE ENGLISH EDITION"):
        division('Part I')
        state['part'] = 'Preface to the English Edition'
    elif age:
        division('Part ' + age[1])
    elif upper.startswith('RIGHTS OF MAN. PART SECOND'):
        division('Part II')
        context['active'] = False  # the French translator's preface comes first
    elif upper == 'PREFACE' and state.get('division') == 'Part II':
        clear('chapter', 'chapter_title')
        state['part'] = 'Preface'
        context['active'] = True
    elif not context['active']:
        return
    elif upper.startswith("PAINE'S PREFACE TO THE FRENCH EDITION"):
        state['part'] = 'Preface to the French Edition'
    elif upper.startswith('RIGHTS OF MAN. PART THE FIRST'):
        clear('part')
    elif upper == 'OBSERVATIONS ON THE DECLARATION OF RIGHTS':
        state['part'] = 'Observations on the Declaration of Rights'
    elif upper in {'BY THOMAS PAINE.', '(1792)', 'RIGHTS OF MAN PART II.', 'INTERSPERSED WITH MISCELLANEOUS OBSERVATIONS'}:
        pass
    elif upper == "FRENCH TRANSLATOR'S PREFACE.":
        context['active'] = False
    elif upper in {'INTRODUCTION.', 'RECAPITULATION', 'APPENDIX'}:
        clear('chapter', 'chapter_title')
        state['part'] = upper.rstrip('.').title()
    elif chapter:
        clear('part')
        set_chapter(state, chapter)
        state['chapter_title'] = state.get('chapter_title', '').rstrip('.')
    elif upper.startswith("THE AUTHOR'S NOTES FOR PART ONE"):
        pass  # Paine's endnotes follow as p.foot blocks
    else:
        raise ValueError(f'Unrecognised Paine heading: {text}')


def text_after(element, profile, text):
    text = PAINE_EDITOR_NOTE_RE.sub('', text).strip()
    return text
