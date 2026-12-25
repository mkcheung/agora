"""The legacy heading path (treatise, essay, hobbes, mill, burke): the E5 `heading_block` hook
(HOOKS.md §5.7). Moved verbatim from parse_epub; its 3 `continue` lines became `return`."""

from .common import BURKE_WORKS, CHAPTER_RE, DIVISION_RE, set_chapter


def heading_block(run, kind, element, raw, upper, href, position, last_doc):
    profile, source_id, state, context, exclude, reset = run.profile, run.source_id, run.state, run.context, run.exclude, run.reset
    if profile == 'essay' and upper == 'MY LORD,' and state.get('heading') != 'THE EPISTLE DEDICATORY':
        reset('chapter', 'chapter_title', 'heading', 'section', 'section_title')
        state['heading'] = 'THE EPISTLE DEDICATORY'
        context['active'] = True
        exclude('dedication address', href, position, raw)
        return
    # profiles/mill.py (before_excluded) sets this heading at Mill's dedication
    if profile == 'mill' and state.get('heading') == 'DEDICATION':
        state.pop('heading')
        context['active'] = False  # Courtney's introduction follows Mill's dedication.
    if profile == 'essay' and state.get('heading') == 'THE EPISTLE DEDICATORY' and upper == 'JOHN LOCKE':
        exclude('author signature', href, position, raw)
        return
    chapter, division = CHAPTER_RE.match(raw), DIVISION_RE.match(raw)
    anchor = element.get("id")
    if profile == "burke" and anchor in BURKE_WORKS:
        reset("chapter", "section", "heading", "chapter_title")
        state.update(work=BURKE_WORKS[anchor], work_id=source_id + ":" + anchor.lower())
        context['active'] = anchor != "NABOB_OF_ARCOTS_PRIVATE_DEBTS"
    elif profile == "burke" and upper == "SPEECH.":
        context['active'] = True
    elif profile == "burke" and (anchor == "APPENDIX" or upper == "ADVERTISEMENT."):
        context['active'] = False
    elif chapter:
        reset("section", "section_title", "heading")
        set_chapter(state, chapter)
        context['active'] = True
    elif division:
        reset("chapter", "chapter_title", "section", "section_title", "heading")
        state[division.group(1).lower()] = division.group(1).title() + " " + division.group(2).upper()
        context['active'] = False
    elif upper in {"PREFACE", "THE EPISTLE TO THE READER", "THE INTRODUCTION", "A REVIEW, AND CONCLUSION"}:
        reset("chapter", "chapter_title", "section", "section_title", "heading", "part")
        state["heading"] = raw
        context['active'] = True
    elif upper.startswith(("FINIS", "END OF VOL", "THE FULL PROJECT GUTENBERG", "CONTENTS")):
        context['active'] = False
    elif context['active'] and not upper.startswith(("FOOTNOTE", "READER,")):
        if profile == "treatise" and "chapter" in state and element.name == "h3":
            state["chapter_title"] = raw
        # shared: hobbes, burke
        elif profile == "hobbes" and element.name == "h3" or profile == "burke":
            state["heading"] = raw
    exclude("structural heading", href, position, raw)
    return
