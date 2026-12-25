"""Profile `federalist`: its arms, moved verbatim from core.py and dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: FEDERALIST_DISPUTED, FEDERALIST_JOINT, FEDERALIST_MARKER_RE.
FEDERALIST_AUTHORS stays in common.py, because G8_EXPECTED_PAIRS there reads it. Its g8_body hook returns an
exclusion reason, or PASS to fall through to the shared arms after it; it must never return None (that would skip
the shared lapsley/briggs arm). HOOKS.md §4, §8 item 12."""

import re

from ..common import FEDERALIST_AUTHORS
from ..works import ATTRIBUTION_KEYS
from .base import PASS

FEDERALIST_DISPUTED = (*range(49, 59), 62, 63)

FEDERALIST_JOINT = (18, 19, 20)

FEDERALIST_MARKER_RE = re.compile(r"\(E?\d{1,2}\)")


def before_g8_body(run, kind, element, raw, upper, href, position, last_doc):
    profile, context, exclude, federalist_markers, federalist_note_labels, notes = (
        run.profile, run.context, run.exclude, run.federalist_markers, run.federalist_note_labels, run.notes)
    if profile == 'federalist' and context['active']:
        if raw.startswith('PUBLIUS '):
            context['federalist_notes'] = True
            owner = federalist_markers.get((context['paper'], 1))
            federalist_note_labels[href, position] = 1
            notes.append((element, href, position, owner))
            return True
        if context.get('federalist_notes'):
            number = re.match(r'^(E)?(\d+)\.?\s', raw)
            if not number:
                raise ValueError(f'Unrecognised Federalist note at {href}:{position}: {raw[:70]}')
            if number[1]:
                exclude("editor's note (textual variant)", href, position, raw)
            else:
                n = int(number[2])
                federalist_note_labels[href, position] = n
                notes.append((element, href, position, federalist_markers.get((context['paper'], n))))
            return True


def after_doc(run, raw, doc):
    context, federalist_markers = run.context, run.federalist_markers
    for marker in re.findall(r'\((\d{1,2})\)', raw):
        key = context['paper'], int(marker)
        if key in federalist_markers:
            raise ValueError(f'Duplicate Federalist note marker: {key}')
        federalist_markers[key] = doc


def note_label(run, element, href, position, ids):
    federalist_note_labels = run.federalist_note_labels
    if (href, position) not in federalist_note_labels:
        raise ValueError(f'Federalist note outside the numbered notes after PUBLIUS: {href}:{position}')
    return str(federalist_note_labels[href, position])


def finish(run):
    profile, context = run.profile, run.context
    if profile == 'federalist' and context.get('papers') != set(range(1, 86)):
        raise ValueError('Federalist coverage is not exactly Nos. 1-85')


def g8_heading(element, state, context, division, text, upper):
    if match := re.match(r'^FEDERALIST NO\. (\d+)\.\s*(.*?)\.?$', upper):
        number = int(match[1])
        if not 1 <= number <= 85 or number in context.setdefault('papers', set()):
            raise ValueError(f'Duplicate or invalid Federalist paper: {number}')
        context['papers'].add(number)
        division(f'Federalist No. {number}')
        for field in ('author', 'section_title', *ATTRIBUTION_KEYS):
            state.pop(field, None)
        title = re.sub(r'^FEDERALIST No\. \d+\.\s*', '', text).rstrip('.')
        state['division_title'] = state['section_title'] = title
        context.update(paper=number, federalist_notes=False)
    elif context['active'] and element.name == 'h3':
        state['dateline'] = text
    elif context['active']:
        raise ValueError(f'Unexpected Federalist heading: {text}')


def g8_body(profile, element, state, context, raw, upper):
    if upper in FEDERALIST_AUTHORS:
        if 'paper' not in context:
            raise ValueError(f'Federalist author line before any paper: {raw}')
        if state.get('author'):
            raise ValueError('Duplicate Federalist author line')
        paper = context['paper']
        author = FEDERALIST_AUTHORS[upper]
        if ((upper == 'MADISON, WITH HAMILTON') != (paper in FEDERALIST_JOINT)
                or paper in FEDERALIST_DISPUTED and author != 'James Madison'):
            raise ValueError(f'Federalist No. {paper}: author line disagrees with attribution map')
        state['author'] = author
        if paper in FEDERALIST_DISPUTED or paper in FEDERALIST_JOINT:
            joint = paper in FEDERALIST_JOINT
            state.update(authorship='joint' if joint else 'disputed',
                         author_candidates='James Madison; Alexander Hamilton',
                         author_note='Printed as by Madison, with Hamilton.' if joint else
                         'Authorship disputed between Hamilton and Madison; modern studies '
                         '(Adair 1944; Mosteller and Wallace 1963) favour Madison; this edition prints Madison.')
        return 'author line'
    if upper.startswith('TO THE PEOPLE OF THE STATE OF NEW YORK'):
        return 'salutation'
    if upper == 'PUBLIUS':
        context['federalist_notes'] = True
        return 'author signature'
    return PASS


def text_after(element, profile, text):
    text = FEDERALIST_MARKER_RE.sub('', text).strip()
    return text


def note_text_late(element, profile, source_id, text):
    text = re.sub(r'^(?:PUBLIUS\s+)?\d*\.?\s*', '', text, count=1)
    return text


def locator_note(profile, state):
    if profile == 'federalist' and state.get('authorship'):
        return ('printed as by Madison, with Hamilton' if state['authorship']=='joint'
                else 'authorship disputed: Madison or Hamilton')
    return PASS
