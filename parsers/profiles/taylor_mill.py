"""Profile `taylor_mill`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4)."""

from .base import PASS


def after_inactive(run, kind, element, raw, upper, href, position, last_doc):
    profile, context, exclude, notes = run.profile, run.context, run.exclude, run.notes
    if profile == 'taylor_mill' and kind == 'body':
        if element.find_parent(class_='titlepage') is not None:
            exclude('title page', href, position, raw)  # "BY MRS. JOHN STUART MILL." and the imprint
            return True
        if context.get('notes'):
            notes.append((element, href, position, last_doc))
            return True


def heading(element, state, context, text, upper, chapter, clear, division):
    if upper == 'ENFRANCHISEMENT OF WOMEN':
        division()
    elif not context['active']:
        return
    elif upper == 'FOOTNOTES':
        context['notes'] = True  # her two notes, as plain paragraphs linked from the essay
    elif upper == 'WOMAN SUFFRAGE ASSOCIATION OF MISSOURI.':
        context['active'] = False  # the reprint's officers and petition form
    else:
        raise ValueError(f'Unrecognised Taylor Mill heading: {text}')


def voice(profile, element, state, text, context):
    # the Worcester resolutions and the Declaration of Independence
    if element.find_parent(class_="quote") is not None:
        return 'quotation'
    return PASS
