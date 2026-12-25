"""Profile `walker`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: WALKER_ARTICLE_TITLES, WALKER_OWN_VERSE."""

import re
from copy import copy

from ..text import inline_text, is_verse
from ..works import g8_work
from .base import PASS

# Walker's Article subtitles are set in small capitals from lower-case text.
WALKER_ARTICLE_TITLES = {
    "our wretchedness in consequence of slavery.": "Our Wretchedness in Consequence of Slavery",
    "our wretchedness in consequence of ignorance.": "Our Wretchedness in Consequence of Ignorance",
    "our wretchedness in consequence of the preachers of the religion of jesus christ.":
        "Our Wretchedness in Consequence of the Preachers of the Religion of Jesus Christ",
    "our wretchedness in consequence of the colonizing plan.": "Our Wretchedness in Consequence of the Colonizing Plan",
}

# Walker closes with his own hymn, then two hymns he quotes ("—Common Prayer Book.", "Wesley's Collection.").
WALKER_OWN_VERSE = "Oh! thou Alpha and Omega!"


def before_excluded(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, context, exclude = run.profile, run.state, run.context, run.exclude
    if kind == 'body' and profile == 'walker' and context['active'] and upper == 'AN ADDRESS':
        g8_work(state, context, 'garnet_address', 'Henry Highland Garnet')
        context['active'] = False
        context.pop('skip_reason', None)
        context['garnet'] = True
        exclude('Garnet title block', href, position, raw)
        return True
    if kind == 'body' and profile == 'walker' and context.get('garnet'):
        if upper == 'PREFACE.':
            state['heading'] = 'Preface (1848)'
            context['active'] = True
            exclude('structural heading', href, position, raw)
            return True
        if upper in {'H.H.G.', 'TROY, N.Y., APRIL 15, 1848.', 'BRETHREN AND FELLOW CITIZENS:'}:
            exclude('salutation' if upper.startswith('BRETHREN') else 'signature/dateline', href, position, raw)
            return True
    if kind == 'body' and profile == 'walker' and not context['active'] and raw == "WALKER'S" and context.get('skip_reason'):
        context['skip_reason'] = "the Appeal's title page"  # after Garnet's sketch


def after_inactive(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, context, exclude = run.profile, run.state, run.context, run.exclude
    if profile == 'walker' and kind == 'body':
        if 'returnTOC' in element.get('class', []):
            exclude('navigation (transcriber)', href, position, raw)
            return True
        if context.pop('await_title', False):
            if 'heading' not in element.get('class', []) or raw.lower() not in WALKER_ARTICLE_TITLES:
                raise ValueError(f'Expected a Walker article subtitle: {raw[:60]}')
            state['division_title'] = WALKER_ARTICLE_TITLES[raw.lower()]
            exclude('structural heading', href, position, raw)
            return True
        if raw == 'PART II.':
            exclude('structural heading (quoted hymn)', href, position, raw)
            return True


def heading_first(profile, element, state, context, text, upper, clear, division):
    if profile == 'walker' and context.get('garnet'):
        if upper == 'ADDRESS TO THE SLAVES OF THE U.S.':
            division()
            state['heading'] = 'Address'
        elif context['active']:
            raise ValueError(f'Unexpected Garnet heading: {text}')
        return True


def heading(element, state, context, text, upper, chapter, clear, division):
    if upper == 'PREAMBLE.':
        division('Preamble')
    elif match := re.match(r'^ARTICLE\s+([IVX]+)\.$', upper):
        division('Article ' + match[1])
        context['await_title'] = True  # the subtitle is a p.heading
    elif upper == 'FOOTNOTES:':
        pass
    elif not context['active']:
        if upper == 'PREFACE.':
            context['skip_reason'] = "Garnet's 1848 preface and sketch of Walker (other author)"
        return  # the TOC, Garnet's texts, the Appeal's title page, "APPEAL. &c."
    else:
        raise ValueError(f'Unrecognised Walker heading: {text}')


def text_element(element, profile):
    # Walker's small capitals are emphasis ("are we MEN?"), typed in lower case in the EPUB.
    element = copy(element)
    for caps in element.select('.smcap'):
        caps.replace_with(caps.get_text().upper())
    return element


def voice(profile, element, state, text, context):
    if element.find_parent('blockquote') is not None:
        return 'quotation'
    if is_verse(element) and not inline_text(element).startswith(WALKER_OWN_VERSE):
        return 'quotation'
    return PASS
