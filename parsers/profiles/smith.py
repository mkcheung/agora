"""Profile `smith`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4)."""

import re

from ..common import set_chapter


def heading(element, state, context, text, upper, chapter, clear, division):
    if upper == 'INTRODUCTION AND PLAN OF THE WORK.':
        state['heading'] = 'Introduction and Plan of the Work'
        context['active'] = True
    elif not context['active']:
        return
    elif match := re.match(r'^BOOK\s+([IVX]+)\.', upper):
        clear('chapter', 'chapter_title', 'heading')
        state['book'] = 'Book ' + match[1]
    elif chapter and element.name == 'h2':
        clear('heading')
        set_chapter(state, chapter)
    elif match := re.match(r'^PART[.\s]+([IVX]+)\b', upper):
        if 'chapter' not in state:
            raise ValueError('Smith PART outside chapter')
        state['heading'] = 'Part ' + match[1]
    elif upper == 'INTRODUCTION.':
        clear('chapter', 'chapter_title')
        state['heading'] = 'Introduction'
    elif upper == 'APPENDIX TO BOOK IV':
        clear('chapter', 'chapter_title')
        state['heading'] = 'Appendix'
    elif upper in {'CONCLUSION.', 'CONCLUSION OF THE CHAPTER.'}:
        state['heading'] = 'Conclusion'
    elif upper.startswith(('CONCLUSION OF THE DIGRESSION', 'APPENDIX TO ARTICLES')):
        pass
    else:
        raise ValueError(f'Unrecognised Smith heading: {text}')
