"""Profile `milton`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4)."""

from .base import PASS


def after_heading(run, kind, element, raw, upper, href, position, last_doc):
    profile, exclude = run.profile, run.exclude
    if profile == 'milton' and element.name == 'pre' and 'EURIPID' in upper:
        exclude('epigraph', href, position, raw)  # Milton's English for Euripides on the title page
        return True


def heading(element, state, context, text, upper, chapter, clear, division):
    if upper == 'AREOPAGITICA':
        division()
    elif not context['active']:
        return
    elif upper in {'BY JOHN MILTON', 'A SPEECH FOR THE LIBERTY OF UNLICENSED PRINTING TO THE PARLIAMENT OF ENGLAND'}:
        pass
    else:
        raise ValueError(f'Unrecognised Milton heading: {text}')


def voice(profile, element, state, text, context):
    if profile == "milton" and element.name == "pre":
        # the Florentine and Roman imprimaturs he prints as exhibits (in English in this edition)
        return 'document'
    return PASS
