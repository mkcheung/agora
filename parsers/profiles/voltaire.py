"""Profile `voltaire`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4)."""

from ..common import set_chapter


def text_line(run, kind, element, raw, upper, href, position, last_doc):
    profile, context, exclude = run.profile, run.context, run.exclude
    if kind == "text" and profile == 'voltaire' and element.find_parent(class_='caption') is not None:
        exclude('illustration caption', href, position, raw)
        return True
    if kind == "text" and profile == 'voltaire' and element.find_parent(class_='transnote') is not None:
        context['active'] = False  # the transcriber's notes close the volume
        exclude('transcriber note', href, position, raw)
        return True


def heading_text(text, upper):
    text = text.replace('\u00ad', '')
    upper = text.upper()
    return text, upper


def heading(element, state, context, text, upper, chapter, clear, division):
    if upper == 'A TREATISE ON TOLERATION.':
        division()
    elif not context['active']:
        return
    elif chapter:
        clear('heading')
        set_chapter(state, chapter)
        state['chapter_title'] = state.get('chapter_title', '').rstrip('.')
    elif upper.startswith('FOOTNOTES TO A TREATISE ON TOLERATION'):
        pass  # Voltaire's notes follow; they resolve to their paragraphs by link
    elif element.name in {'h1', 'h2'}:
        context['active'] = False  # the next work in the volume
    else:
        raise ValueError(f'Unrecognised Voltaire heading: {text}')


def text_after(element, profile, text):
    text = text.replace('\u00ad', '')
    return text
