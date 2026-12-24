"""Profile `rousseau`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: ROUSSEAU_PASS, ROUSSEAU_WORKS."""

import re

from ..common import set_chapter

ROUSSEAU_WORKS = {
    "THE SOCIAL CONTRACT": ("social_contract", "The Social Contract"),
    "HAS THE RESTORATION OF THE ARTS AND SCIENCES HAD A PURIFYING EFFECT UPON MORALS?":
        ("arts_and_sciences", "A Discourse on the Arts and Sciences"),
    "WHAT IS THE ORIGIN OF INEQUALITY AMONG MEN, AND IS IT AUTHORISED BY NATURAL LAW?":
        ("inequality", "A Discourse on the Origin of Inequality"),
    "A DISCOURSE ON POLITICAL ECONOMY": ("political_economy", "A Discourse on Political Economy"),
}

# Headings that are subtitles, epigraphs or imprint lines inside Rousseau's works.
ROUSSEAU_PASS = {"OR", "PRINCIPLES OF POLITICAL", "RIGHT", "FŒDERIS ÆQUAS", "DICAMUS LEGES. (VERGIL, ÆNEID XI.)",
                 "WHICH WON THE PRIZE AT THE ACADEMY OF DIJON IN 1750, ON THIS QUESTION PROPOSED BY THE ACADEMY:",
                 "BARBARAS HIS EGO SUM, QUI NON INTELLIGOR ILLIS.—OVID.", "DECIPIMUR SPECIE RECTI.—HORACE.",
                 "ON A SUBJECT PROPOSED BY THE ACADEMY OF DIJON:", "TO THE", "REPUBLIC OF GENEVA",
                 "ON THE ORIGIN AND FOUNDATION OF THE INEQUALITY OF MANKIND"}


def heading(element, state, context, text, upper, chapter, clear, division):
    if upper in ROUSSEAU_WORKS:
        division()
        work_key, work_title = ROUSSEAU_WORKS[upper]
        state.update(work=work_title, work_id=state['source_id'] + ':' + work_key)
        context['active'] = work_key == 'political_economy'  # the others open with a heading
    elif upper == 'A DISCOURSE':
        context['active'] = False  # the work-naming subtitle follows
    elif upper in {'FOREWORD', 'PREFACE', 'DEDICATION'} and state['work_id'] != state['source_id'] + ':main':
        division()
        state['heading'] = upper.title()
    elif not context['active']:
        return
    elif upper in ROUSSEAU_PASS:
        pass
    elif match := re.match(r'^BOOK\s+([IVX]+)$', upper):
        clear('chapter', 'chapter_title', 'heading')
        state['book'] = 'Book ' + match[1]
    elif chapter:
        clear('heading', 'chapter_title')
        set_chapter(state, chapter)
        context['await_title'] = True
    elif context.pop('await_title', False):
        state['chapter_title'] = text
    elif upper in {'THE FIRST PART', 'THE SECOND PART'}:
        clear('heading')
        state['part'] = 'Part I' if 'FIRST' in upper else 'Part II'
    elif upper == 'APPENDIX':
        clear('part')
        state['heading'] = 'Appendix'
    elif upper in {'MORAL EFFECTS OF THE ARTS AND SCIENCES', 'A DISSERTATION'}:
        state['heading'] = 'Moral Effects of the Arts and Sciences' if upper.startswith('MORAL') else 'A Dissertation'
    else:
        raise ValueError(f'Unrecognised Rousseau heading: {text}')
