"""Profile `beccaria`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4)."""

from ..common import set_chapter


def heading(element, state, context, text, upper, chapter, clear, division):
    if upper == 'DEI DELITTI E DELLE PENE.':
        division()
        context['active'] = False  # title-page lines and Bacon's epigraph come first
    elif upper == 'TO THE READER.':
        state['heading'] = 'To the Reader'
        context['active'] = True
    elif not context['active']:
        return  # Farrer's preface, essays and their footnotes
    elif chapter:
        clear('heading')
        set_chapter(state, chapter)
        state['chapter_title'] = state.get('chapter_title', '').rstrip('.')
    elif upper == 'FOOTNOTES':
        pass
    else:
        raise ValueError(f'Unrecognised Beccaria heading: {text}')
