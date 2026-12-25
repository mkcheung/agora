"""Profile `fuller`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: FULLER_DATELINE_RE, FULLER_WOMAN, FULLER_EXTRACTS, FULLER_PAPERS, FULLER_PAPERS_WORK, FULLER_EDITOR_NOTE_RE, fuller_quotation, FULLER_OWN_VOICE, FULLER_UNMARKED_QUOTES."""

import re

from bs4 import Tag

from ..common import double_quoted_share
from ..text import inline_text, preserved_lines
from .base import PASS

# The 1855 volume: Fuller's own preface and essay (with its Appendix A-H) form the first work. Of
# Part II's Tribune papers, five on woman's condition form the second; the rest, Part III's letters,
# the editor's preface and Greeley's introduction are not selected.
FULLER_WOMAN = ("woman_in_the_nineteenth_century", "Woman in the Nineteenth Century")

FULLER_PAPERS_WORK = ("kindred_papers", "Kindred Papers Relating to the Sphere, Condition and Duties of Woman")

FULLER_PAPERS = {"THE WRONGS OF AMERICAN WOMEN. THE DUTY OF AMERICAN WOMEN.":
                     "The Wrongs of American Women. The Duty of American Women",
                 "EVER-GROWING LIVES.": "Ever-Growing Lives", "HOUSEHOLD NOBLENESS.": "Household Nobleness",
                 "WOMAN IN POVERTY.": "Woman in Poverty",
                 "EDUCATE MEN AND WOMEN AS SOULS.": "Educate Men and Women as Souls"}

# Appendix extracts Fuller introduces by another writer's name: Petrarch's canzone (B), Spinoza's
# Tractatus Politicus (D), W. E. Channing's "Reverence" and Bailey's "Festus" (D). Each is one block.
FULLER_EXTRACTS = {"LODI E PREGHIERE A MARIA.", "SPINOZA. TRACTATUS POLITICI DE DEMOCRATIA. CAPUT XI.",
                   "REVERENCE.", 'DESCRIPTION OF ANGELA, FROM "FESTUS."'}

# Other speakers' and writers' words that the 90% rule below misses: Ovid's verse, printed without
# quotation marks (the essay's paragraph 7), and blocks a speech tag or an aside pulls under 90%: the
# other side's reply (61), Fuller's extract from Xenophon (238) and the parents' exchange (345-346,
# whose first line, 344, the rule marks).
FULLER_UNMARKED_QUOTES = ("Siquis tamen, Hercule", '"That can never be necessary," cry the other side',
                          '"\'Tigranes,\' said he', '"Surely," said his wife', '"No," he persisted')

# Fuller's own lines in the dialogues the essay stages, which open with a quotation mark like the
# quotations around them: her replies to the "irritated trader" (paragraphs 43-49), then Miranda, her
# portrait of herself, and Fuller (74-86). The trader's lines, and Miranda's quotations of others
# (78, 80, 84), stay quotations.
FULLER_OWN_VOICE = ("Have you asked her whether she was satisfied", "'Consent—you?'",
                    "You are not the head of your wife", "God grant you play true to one another",
                    "This is the fault of Man, who is still vain", "No; because the position I early",
                    "Once I thought that men would help", "But early I perceived that men never",
                    "Another used as highest praise", "So in the noble passage of Ben Jonson",
                    'Me thinks," said I', 'And yet," said she')

# Arthur B. Fuller's 1855 note inside the essay, and his bracketed paragraphs signed "—ED.]".
FULLER_EDITOR_NOTE_RE = re.compile(r"\s*\[Footnote: A note appended by my sister[^\[\]]*—\[ED\.\]\]")

FULLER_DATELINE_RE = re.compile(r"^[A-Z][a-z]+,? \d{4}\.$")


def fuller_quotation(element: Tag, text: str, context: dict) -> bool:
    text = text.strip()  # verse keeps its indentation
    if context.pop("extract", False) or text.startswith(FULLER_UNMARKED_QUOTES):
        return True
    if text.lstrip('"“').startswith(FULLER_OWN_VOICE):
        return False
    if text.startswith(("'", "‘")):  # single quotes also open "'Tis"; require the closing mark
        return text.rstrip('"”').endswith(("'", "’"))
    if not text.startswith(('"', "“")):
        return False
    return element.name == "pre" or double_quoted_share(text) >= 0.9


def after_inactive(run, kind, element, raw, upper, href, position, last_doc):
    state, context, exclude = run.state, run.context, run.exclude
    if kind == 'title':
        if state['work_id'].endswith(FULLER_WOMAN[0]) and 'heading' not in state and element.find('pre'):
            element, kind = element.find('pre'), 'body'  # the essay's two epigraph couplets
        else:
            if state.get('heading', '').startswith('Appendix'):
                context['extract'] = True  # "From Lockhart's Spanish ballads." heads Appendix C
            exclude('caption/subtitle', href, position, raw)
            return True
    if FULLER_DATELINE_RE.match(raw):
        exclude('dateline', href, position, raw)
        return True
    if raw.startswith('[') and raw.endswith('—ED.]'):
        exclude('editor note', href, position, raw)
        return True
    return element, kind


def heading(element, state, context, text, upper, chapter, clear, division):
    def work(key, title):
        division()
        state.update(work=title, work_id=state['source_id'] + ':' + key)
    if upper == 'PREFACE TO WOMAN IN THE NINETEENTH CENTURY.':
        work(*FULLER_WOMAN)
        state['heading'] = 'Preface'
    elif upper == 'WOMAN IN THE NINETEENTH CENTURY.' and element.name == 'h2':
        work(*FULLER_WOMAN)  # the essay has no divisions: paragraphs only
    elif upper == 'PART II.' and element.name == 'h1':
        work(*FULLER_PAPERS_WORK)
        context['active'] = False  # until a selected paper
    elif upper == 'PART III.' and element.name == 'h1':
        context['active'] = False  # extracts from her journal and letters, with the editor's notes
    elif upper == 'APPENDIX.' and element.name == 'h1':
        work(*FULLER_WOMAN)  # the essay's own Appendix, printed at the end of the volume
        state['heading'] = 'Appendix'
    elif state.get('work') == FULLER_PAPERS_WORK[1] and element.name == 'h2':
        if upper in FULLER_PAPERS:
            division(FULLER_PAPERS[upper])
        else:
            context['active'] = False
    elif not context['active']:
        return
    elif state.get('heading', '').startswith('Appendix') and (match := re.match(r'^([A-H])\.$', upper)):
        state['heading'] = 'Appendix ' + match[1]
    elif upper in FULLER_EXTRACTS:
        context['extract'] = True  # the next block is that writer's text
    elif upper in {'THE FLYING PIGEON.', 'REPLY OF MR. ADAMS.', 'EURIPIDES. SOPHOCLES.', 'THE SACRED MARRIAGE.'}:
        pass  # captions inside the essay and Appendix G and H, not divisions
    else:
        raise ValueError(f'Unrecognised Fuller heading: {text}')


def text_pre(element, profile):
    if element.name == 'pre' and profile == 'fuller':
        # Fuller's quoted poems: the chunker strips the first line's indentation, so the block does too.
        return preserved_lines(element).lstrip()
    return PASS


def text_inline(element, profile):
    return FULLER_EDITOR_NOTE_RE.sub('', inline_text(element))


def voice_late(profile, element, state, text, context):
    if profile == "fuller" and fuller_quotation(element, text, context):
        return 'quotation'
    return PASS
