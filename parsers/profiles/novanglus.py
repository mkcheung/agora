"""Profile `novanglus`: its arms, moved verbatim from core.py and dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Its g8_body hook returns an exclusion reason, or PASS to fall through to the shared arms after it; it
must never return None (that would skip the shared lapsley/briggs arm). HOOKS.md §4, §8 item 12."""

import re
from collections import Counter

from ..works import g8_work
from .base import PASS


def after_heading(run, kind, element, raw, upper, href, position, last_doc):
    profile, exclude, notes, referencing_doc = run.profile, run.exclude, run.notes, run.referencing_doc
    if profile == 'novanglus' and kind == 'note':
        if referencing_doc(element, href) is not None:
            if 'NOTE BY THE PUBLISHERS' in upper:
                exclude('publisher note', href, position, raw)
            else:
                notes.append((element, href, position, None))
        else:
            exclude('unselected note', href, position, raw)
        return True


def finish(run):
    profile, context = run.profile, run.context
    if profile == 'novanglus' and context.get('letters') != {'novanglus': 12, 'massachusettensis': 17}:
        raise ValueError(f'Unexpected letter coverage: {context.get("letters")}')


def g8_heading(element, state, context, division, text, upper):
    if upper == 'PREFACE.':
        g8_work(state, context, 'novanglus', 'John Adams', heading='Preface (1819)')
    elif match := re.match(r'^ADDRESSED\s+TO THE INHABITANTS OF THE\s+(COLONY|PROVINCE)\b', upper):
        key, author = ('novanglus', 'John Adams') if match[1] == 'COLONY' else ('massachusettensis', 'Daniel Leonard')
        count = context.setdefault('letters', Counter())
        count[key] += 1
        g8_work(state, context, key, author)
        state.update(division=f'Letter {count[key]}', dateline=text, label_is_editorial=True)
    elif upper.startswith('LETTERS FROM THE HON. JOHN ADAMS'):
        context['active'] = False
        context['skip_reason'] = 'later letters (1818; deferred)'
    elif upper == 'MASSACHUSETTENSIS.':
        context['active'] = False
    elif context['active']:
        raise ValueError(f'Unexpected Novanglus heading: {text}')


def g8_body(profile, element, state, context, raw, upper):
    if profile == 'novanglus' and context['active']:
        if upper in {'NOVANGLUS.', 'MASSACHUSETTENSIS.', 'JOHN ADAMS.'}:
            signer = 'Daniel Leonard' if upper == 'MASSACHUSETTENSIS.' else 'John Adams'
            if signer != state.get('author'):
                raise ValueError(f'Signature {raw} disagrees with {state.get("author")}')
            return 'author signature'
        if upper in {'MY FRIENDS,', 'MY DEAR COUNTRYMEN,'}:
            return 'salutation'
    return PASS
