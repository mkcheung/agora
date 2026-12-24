"""Profile `james`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: JAMES_UNSELECTED, JAMES_WORKS."""

import re

# G7. James's collection (Longmans, 1912 impression of the 1897 book): the Preface and each of the
# ten essays is its own work. The Preface keeps the collection's title (None).
JAMES_WORKS = {
    "PREFACE": ("preface", None),
    "THE WILL TO BELIEVE": ("will_to_believe", "The Will to Believe"),
    "IS LIFE WORTH LIVING?": ("is_life_worth_living", "Is Life Worth Living?"),
    "THE SENTIMENT OF RATIONALITY": ("sentiment_of_rationality", "The Sentiment of Rationality"),
    "REFLEX ACTION AND THEISM": ("reflex_action_and_theism", "Reflex Action and Theism"),
    "THE DILEMMA OF DETERMINISM": ("dilemma_of_determinism", "The Dilemma of Determinism"),
    "THE MORAL PHILOSOPHER AND THE MORAL LIFE": ("moral_philosopher", "The Moral Philosopher and the Moral Life"),
    "GREAT MEN AND THEIR ENVIRONMENT": ("great_men", "Great Men and Their Environment"),
    "THE IMPORTANCE OF INDIVIDUALS": ("importance_of_individuals", "The Importance of Individuals"),
    "ON SOME HEGELISMS": ("some_hegelisms", "On Some Hegelisms"),
    "WHAT PSYCHICAL RESEARCH HAS ACCOMPLISHED": ("psychical_research", "What Psychical Research Has Accomplished"),
}

# G7 selects the Preface and the six essays on belief, freedom and ethics; these four (history,
# Hegel and psychical research) are not selected.
JAMES_UNSELECTED = {"great_men", "importance_of_individuals", "some_hegelisms", "psychical_research"}


def text_line(run, kind, element, raw, upper, href, position, last_doc):
    profile, context, exclude = run.profile, run.context, run.exclude
    if kind == "text" and context['active'] and profile == 'james' and not raw.strip('* '):
        exclude('asterisks (break in a quoted poem)', href, position, raw)
        return True


def after_heading(run, kind, element, raw, upper, href, position, last_doc):
    profile, context, exclude = run.profile, run.context, run.exclude
    if profile == 'james' and context['active'] and upper.startswith('HARVARD UNIVERSITY, CAMBRIDGE'):
        exclude('place and date line', href, position, raw)  # under the Preface
        return True


def heading(element, state, context, text, upper, chapter, clear, division):
    context.setdefault('collection', state['work'])
    title = re.sub(r'\[\d+\]', '', upper).strip().rstrip('.')
    if element.name == 'h3' and title in JAMES_WORKS:
        division()
        work_key, work_title = JAMES_WORKS[title]
        state.update(work=work_title or context['collection'], work_id=state['source_id'] + ':' + work_key)
        if work_key == 'preface':
            state['heading'] = 'Preface'
        if work_key in JAMES_UNSELECTED:
            context['active'] = False
        context['skip_reason'] = 'James essay not selected in G7' if work_key in JAMES_UNSELECTED else None
    elif not context['active']:
        return  # the title page, dedication, contents and the "Essays in Popular Philosophy" half-title
    elif re.fullmatch(r'[IVX]+\.?', upper):
        if state['work_id'].endswith(':sentiment_of_rationality'):
            pass  # the essay's only numeral: James prints "I." and no "II."
        else:
            state['part'] = 'Section ' + upper.rstrip('.')
    elif upper.startswith('MEMBERS OF THE MINISTERS'):
        pass  # the salutation of Reflex Action and Theism
    elif upper in {'CONTENTS.', 'INDEX.'}:
        context['active'] = False
        context['skip_reason'] = None
    else:
        raise ValueError(f'Unrecognised James heading: {text}')
