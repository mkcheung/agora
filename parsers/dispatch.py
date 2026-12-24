"""The functions that will hold hook points (HOOKS.md §5). Moved verbatim from parsers/__init__.py."""

import re
from collections import Counter
from copy import copy

from bs4 import Tag

from .common import (
    BRIGGS_GLOSS_RE,
    CHAPTER_RE,
    CLARKSON_CHAPTER_RE,
    CLARKSON_PARTS,
    CLIFFORD_WORKS,
    DOUGLASS_APPENDIX,
    DOUGLASS_OWN_VERSE,
    DOUGLASS_PARTS,
    DOUGLASS_PREFACE_LETTER,
    EQUIANO_CHAPTER_RE,
    EQUIANO_OTHER_HANDS,
    FEDERALIST_AUTHORS,
    FEDERALIST_DISPUTED,
    FEDERALIST_JOINT,
    FEDERALIST_MARKER_RE,
    FULLER_EDITOR_NOTE_RE,
    FULLER_EXTRACTS,
    FULLER_PAPERS,
    FULLER_PAPERS_WORK,
    FULLER_WOMAN,
    G8_PROFILES,
    G9_PROFILES,
    GRIMKE_LETTER_RE,
    HUME_NOTE_OPEN,
    JAMES_UNSELECTED,
    JAMES_WORKS,
    MILL_ENDNOTE_OPEN,
    NEW_PROFILES,
    PAINE_EDITOR_NOTE_RE,
    QUOTED_OPENINGS,
    QUOTED_VERSE_PROFILES,
    ROUSSEAU_PASS,
    ROUSSEAU_WORKS,
    SPINOZA_BARE_MARKERS,
    SPINOZA_MARKER_RE,
    SPINOZA_NOTE_RE,
    SPINOZA_NUMBER_RE,
    SPINOZA_SECTION_RE,
    WALKER_OWN_VERSE,
    WOLLSTONECRAFT_NOTE_RE,
    double_quoted_share,
    douglass_text,
    fuller_quotation,
    g7_text,
    g9_heading,
    g9_text,
    is_wollstonecraft_verse,
    set_chapter,
    set_critique_section,
)
from .profiles import hooks_for
from .profiles.base import PASS
from .text import (
    block_text,
    br_lines,
    inline_text,
    is_verse,
    preserved_lines,
    roman_label,
    roman_to_int,
)
from .works import ATTRIBUTION_KEYS, G8_TITLES, G9_ATTRIBUTION, LOCATOR_FORMATS, g8_work


def new_text(element, profile):
    hooks = hooks_for(profile)
    # shared: ford_essays, ford_pamphlets (G9)
    if profile in G9_PROFILES:
        return g9_text(element, profile)
    if (hook := hooks.text_whole) is not None and (whole := hook(element, profile)) is not PASS:
        return whole
    if profile == 'douglass':
        return douglass_text(element)
    # shared: clifford, james
    if profile in ('clifford', 'james'):
        return g7_text(element, profile)
    if (hook := hooks.text_element) is not None:
        element = hook(element, profile)
    if profile == 'walker':
        # Walker's small capitals are emphasis ("are we MEN?"), typed in lower case in the EPUB.
        element = copy(element)
        for caps in element.select('.smcap'):
            caps.replace_with(caps.get_text().upper())
    if element.name == 'table':
        return block_text(element)
    if (hook := hooks.text_pre) is not None and (whole := hook(element, profile)) is not PASS:
        return whole
    if element.name == 'pre' and profile == 'fuller':
        # Fuller's quoted poems: the chunker strips the first line's indentation, so the block does too.
        return preserved_lines(element).lstrip()
    # shared: critique, paine (with a generic test)
    if element.name == 'pre' and profile in ('critique', 'paine') or 'pre' in element.get('class', []):
        return preserved_lines(element)
    if (hook := hooks.text_br) is not None and (whole := hook(element, profile)) is not PASS:
        return whole
    if profile == 'clarkson' and (element.name == 'blockquote' or is_verse(element)) and element.find('br'):
        # Verse, and notes quoting verse, several sources or the colour diagram: the source
        # also wraps long lines, so only <br> may break a line.
        return br_lines(element)
    if is_verse(element):
        return block_text(element)
    if (hook := hooks.text_inline) is not None and (whole := hook(element, profile)) is not PASS:
        return whole
    if profile == 'grimke' and 'poetry' in element.get('class', []):
        return inline_text(element, preserve_lines=True)
    if profile == 'fuller':
        return FULLER_EDITOR_NOTE_RE.sub('', inline_text(element))
    text = inline_text(element, preserve_lines=is_wollstonecraft_verse(profile, element))
    if (hook := hooks.text_after) is not None:
        text = hook(element, profile, text)
    if profile == 'wollstonecraft':
        if WOLLSTONECRAFT_NOTE_RE.match(text):
            # Drop the "(*Footnote." opener and only its matching closing parenthesis.
            text = WOLLSTONECRAFT_NOTE_RE.sub('', text, count=1).removesuffix(')')
        text = text.replace('*', '').replace('>From', 'From')
    if profile == 'groundwork':
        text = text.replace('*', '').strip()
    if profile == 'hume':
        text = re.sub(r'^Footnote\s+\d+:\s*(?:\(return\))?\s*', '', text)
    if profile == 'spinoza':
        text = SPINOZA_NOTE_RE.sub('', text, count=1)
        for marker in SPINOZA_BARE_MARKERS:
            text = text.replace(marker, marker.split('(')[0].rstrip())
        text = text.replace(', [Endnore 6],', ',')  # a misspelt, misplaced copy of note 6's marker
        text = SPINOZA_SECTION_RE.sub('', SPINOZA_MARKER_RE.sub('', text))
        text = SPINOZA_NUMBER_RE.sub('', text).strip()
    if profile == 'voltaire':
        text = text.replace('\u00ad', '')
    if profile == 'paine':
        text = PAINE_EDITOR_NOTE_RE.sub('', text).strip()
    if profile == 'federalist':
        text = FEDERALIST_MARKER_RE.sub('', text).strip()
    if profile == 'briggs':
        text = BRIGGS_GLOSS_RE.sub('', text).strip()
    return text


def g8_heading(profile, element, state, context, division, text):
    """Interpret only the bounded, reviewed selections in the G8 editions."""
    upper = text.upper().replace('’', "'")
    if (hook := hooks_for(profile).g8_heading) is not None:
        hook(element, state, context, division, text, upper)
    elif profile == 'constitution':
        if upper.startswith('THE CONSTITUTION OF THE UNITED STATES'):
            division()
            state.update(heading='Preamble', label_is_editorial=True)
        elif match := re.fullmatch(r'ARTICLE\s+([IVX]+)', upper):
            division('Article ' + match[1])
            state.pop('label_is_editorial', None)
        elif context['active']:
            raise ValueError(f'Unexpected Constitution heading: {text}')
    elif profile == 'bill_of_rights':
        if upper.startswith(('PASSED BY CONGRESS', 'RATIFIED')):
            context.setdefault('document_dates', []).append(text)
        elif element.name == 'h3' and re.fullmatch(r'[IVX]+', upper):
            number = roman_to_int(upper)
            if not 1 <= number <= 10:
                raise ValueError(f'Unexpected Bill of Rights amendment: {text}')
            if 'document_dates' not in context:
                raise ValueError(f'Bill of Rights amendment before its passed/ratified dates: {text}')
            division('Amendment ' + upper)
            state.update(label_is_editorial=True, dateline='; '.join(context['document_dates']))
        elif context['active']:
            raise ValueError(f'Unexpected Bill of Rights heading: {text}')
    elif profile == 'federalist':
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
    elif profile == 'novanglus':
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
    elif profile == 'briggs':
        if upper == 'COOPER INSTITUTE SPEECH':
            g8_work(state, context, 'cooper_union', 'Abraham Lincoln')
        elif upper == "LINCOLN'S FIRST INAUGURAL ADDRESS":
            g8_work(state, context, 'first_inaugural', 'Abraham Lincoln')
        elif upper.startswith('LINCOLN-DOUGLAS DEBATE FIRST JOINT DEBATE'):
            context['active'] = False
        elif upper == "DOUGLAS'S OPENING SPEECH":
            g8_work(state, context, 'debates', 'Stephen A. Douglas')
            state.update(division='First Joint Debate, at Ottawa, August 21, 1858',
                         part="Douglas's Opening Speech", dateline='August 21, 1858')
        elif element.name in ('h1', 'h2') or upper == "LINCOLN'S REPLY":
            context['active'] = False
        elif context['active']:
            raise ValueError(f'Unexpected Briggs heading: {text}')
    elif profile == 'lapsley':
        source = state['source_id']
        wanted = {
            'pg2653': [('ADDRESS BEFORE THE YOUNG MEN', 'lyceum')],
            'pg2654': [('REPLY TO SENATOR DOUGLAS', 'peoria')],
            'pg2658': [('TO HORACE GREELEY.', 'greeley'),
                       ('EMANCIPATION PROCLAMATION, JANUARY 1, 1863.', 'proclamation')],
            'pg2659': [('ADDRESS AT GETTYSBURG', 'gettysburg'), ('TO A. G. HODGES.', 'hodges'),
                       ('SECOND INAUGURAL ADDRESS', 'second_inaugural')],
        }
        selected = next((key for prefix, key in wanted.get(source, ()) if upper.startswith(prefix)), None)
        debate = re.search(r'\b(FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|LAST)(?: JOINT)? DEBATE.*?\bAT\s+([A-Z]+)', upper)
        turn = re.fullmatch(r"(?:MR\.?\s*)?LINCOLN'S (REPLY|REJOINDER)\.?", upper)
        if selected:
            g8_work(state, context, selected, 'Abraham Lincoln')
            if date := re.search(r'[A-Z]+ \d+, 18\d\d', text, re.IGNORECASE):
                state['dateline'] = date[0]
        elif source == 'pg2655' and upper == 'THE LINCOLN-DOUGLAS DEBATES I':
            context.update(active=False, await_house=True)
        elif source in ('pg2655', 'pg2656') and debate:
            g8_work(state, context, 'debates', 'Abraham Lincoln')
            order, place = debate.groups()
            ordinal = 'Seventh' if order == 'LAST' else order.title()
            state.update(division=f'{ordinal} Joint Debate, at {place.title()}',
                         part="Lincoln's Reply" if order in ('FIRST', 'THIRD', 'FIFTH', 'LAST')
                         else "Lincoln's Opening Speech")
            if date := re.search(r'[A-Z]+ \d+, 1858', text, re.IGNORECASE):
                state['dateline'] = date[0]
                state['division'] += ', ' + date[0]
        elif context['active'] and turn and state.get('work') == G8_TITLES['debates']:
            state['part'] = "Lincoln's " + turn[1].title()
        elif context['active'] and upper in {'INTERROGATORIES:', "CAMPBELL'S REPLY."}:
            pass  # Lincoln reads these exhibits; G7's block-voice rules mark their quotations.
        elif context['active'] and element.name == 'h3':
            if re.search(r'\b18\d\d\b', text):
                state['dateline'] = text
                if state.get('work') == G8_TITLES['debates'] and re.fullmatch(r'[A-Z]+ \d+, 1858', upper):
                    state['division'] += ', ' + text.title()
            elif not upper.startswith(('SPEECH AT PEORIA, ILLINOIS,', 'THE PRESIDENT OF THE UNITED STATES OF AMERICA:')):
                raise ValueError(f'Unexpected selected Lapsley subheading: {text}')
        elif element.name in ('h1', 'h2'):
            context['active'] = False
        elif context['active']:
            raise ValueError(f'Unexpected selected Lapsley heading: {text}')


def g8_body(profile, element, state, context, raw):
    """Recognise G8 run-in labels/signatures without altering older selections."""
    upper = raw.upper().replace('’', "'")
    # shared: lapsley, briggs
    if profile in {'lapsley', 'briggs'} and context['active']:
        # These editions print some datelines as paragraphs, rather than headings.
        date = re.fullmatch(r'(?:DELIVERED AT COOPER INSTITUTE, NEW YORK, )?([A-Z]+ \d+, 18\d\d)\.?', upper)
        if date:
            state['dateline'] = date[1]
    if (hook := hooks_for(profile).g8_body) is not None:
        if (reason := hook(profile, element, state, context, raw, upper)) is not PASS:
            return reason
    elif profile == 'constitution':
        if element.name == 'pre':
            return "transcriber's note"
        if element.find_parent(id='sig') is not None:
            return 'signatures'
        if upper.startswith('DONE IN CONVENTION'):
            for key in LOCATOR_FORMATS:
                state.pop(key, None)
            state.update(heading='Attestation', label_is_editorial=True)
        elif match := re.match(r'^SECTION\s+(\d+)\.', upper):
            state['part'] = 'Section ' + match[1]
    elif profile == 'federalist':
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
    elif profile == 'novanglus' and context['active']:
        if upper in {'NOVANGLUS.', 'MASSACHUSETTENSIS.', 'JOHN ADAMS.'}:
            signer = 'Daniel Leonard' if upper == 'MASSACHUSETTENSIS.' else 'John Adams'
            if signer != state.get('author'):
                raise ValueError(f'Signature {raw} disagrees with {state.get("author")}')
            return 'author signature'
        if upper in {'MY FRIENDS,', 'MY DEAR COUNTRYMEN,'}:
            return 'salutation'
    elif profile == 'lapsley':
        if state['source_id'] == 'pg2655' and context.get('await_house'):
            if upper.endswith('SPEECH AT SPRINGFIELD, JUNE 17, 1858'):
                g8_work(state, context, 'house_divided', 'Abraham Lincoln')
                state['dateline'] = 'June 17, 1858 (printed; delivered June 16, 1858)'
                context['await_house'] = False
                return 'speech title (printed date)'
        if context['active']:
            if state.get('work') == G8_TITLES['lyceum'] and raw == 'January 27, 1838.':
                state['dateline'] = raw
            if state.get('work') == G8_TITLES['peoria'] and raw.startswith('The audience signified their assent to the arrangement,'):
                return 'reporter narration'
            if re.fullmatch(r"MR\.? LINCOLN'S (REPLY|REJOINDER)\.?", upper):
                state['part'] = "Lincoln's " + ('Rejoinder' if 'REJOINDER' in upper else 'Reply')
                return 'speaker label'
            if upper.startswith(('POLITICAL SPEECHES & DEBATES', 'DELIVERED AT ')) or upper in {
                    '(MR. DOUGLAS WAS NOT PRESENT.)', 'HON. S. A. DOUGLAS:', 'HON. HORACE GREELEY:',
                    'HON. HORACE GREELEY.', 'A. G. HODGES, ESQ., FRANKFORT, KENTUCKY:',
                    'YOURS,', 'YOURS TRULY,',
                    'DEAR SIR:', 'MY DEAR SIR:', 'YOUR OBEDIENT SERVANT,', 'YOURS, VERY TRULY,',
                    'VERY RESPECTFULLY, YOUR OBEDIENT SERVANT,'}:
                return 'title, dateline or salutation'
            if upper in {'A. LINCOLN.', 'ABRAHAM LINCOLN.', 'WILLIAM H. SEWARD, SECRETARY OF STATE.',
                         'BY THE PRESIDENT: WILLIAM H. SEWARD, SECRETARY OF STATE.'}:
                return 'author signature/countersignature'
    # shared: lapsley, briggs
    if profile in {'lapsley', 'briggs'} and context['active'] and raw.startswith('[') and raw.endswith(']'):
        return 'interjection/editorial note'
    return None


def attribution_locator_note(profile, state):
    if (hook := hooks_for(profile).locator_note) is not None and (note := hook(profile, state)) is not PASS:
        return note
    if profile == 'federalist' and state.get('authorship'):
        return ('printed as by Madison, with Hamilton' if state['authorship']=='joint'
                else 'authorship disputed: Madison or Hamilton')
    # shared: ford_essays, ford_pamphlets (G9)
    if profile in G9_PROFILES and state.get('authorship'):
        if not state.get('division'):
            raise ValueError(f'Attributed G9 work has no division: {state["work_id"]}')
        return G9_ATTRIBUTION[state['work_id'].split(':',1)[1]][3]
    return None
# ----------------------------------- end G9 profiles -----------------------------------------


def profile_heading(profile, element, state, context, text):
    """Interpret only the printed structures supported by each source edition (text: its inline_text)."""
    upper = text.upper()
    def clear(*keys):
        for key in keys:
            state.pop(key, None)
    def division(label=None):
        clear('division', 'division_title', 'book', 'part', 'chapter', 'chapter_title',
              'heading', 'section', 'subheading', 'dateline')
        if label:
            state['division'] = label
        context['base'] = None
        context['active'] = True
    hooks = hooks_for(profile)
    # shared: constitution, bill_of_rights, federalist, novanglus, lapsley, briggs (G8)
    if profile in G8_PROFILES:
        return g8_heading(profile, element, state, context, division, text)
    # shared: ford_essays, ford_pamphlets (G9)
    if profile in G9_PROFILES:
        return g9_heading(profile, element, state, context, division, text)
    if (hook := hooks.heading_first) is not None and hook(profile, element, state, context, text, upper, clear, division):
        return
    if profile == 'walker' and context.get('garnet'):
        if upper == 'ADDRESS TO THE SLAVES OF THE U.S.':
            division()
            state['heading'] = 'Address'
        elif context['active']:
            raise ValueError(f'Unexpected Garnet heading: {text}')
        return
    if (hook := hooks.heading_text) is not None:
        text, upper = hook(text, upper)
    if profile == 'voltaire':
        text = text.replace('\u00ad', '')
        upper = text.upper()
    chapter = CHAPTER_RE.match(text)
    if (hook := hooks.heading) is not None:
        hook(element, state, context, text, upper, chapter, clear, division)
    elif profile == 'spinoza':
        match = re.match(r'^(?:\[\d+:\d+\]\s*)?CHAPTER\s+([IVXL]+)\b\.?\s*(?:-\s*)?(.*?)\.?$', text, re.IGNORECASE)
        if upper.startswith('PREFACE'):
            division()
            state['heading'] = 'Preface'
        elif match:
            division()
            state['chapter'] = roman_to_int(match[1])
            if match[2]:
                state['chapter_title'] = match[2]
        elif upper.startswith("AUTHOR'S ENDNOTES"):
            context['endnotes'] = True  # the paragraphs that follow are notes, not prose
        elif not context['active']:
            return
        else:
            raise ValueError(f'Unrecognised Spinoza heading: {text}')
    elif profile == 'rousseau':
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
    elif profile == 'voltaire':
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
    elif profile == 'paine':
        # Part I/II are divisions and the prefaces and named sections are parts, so each is its own
        # translation section (reader.STRUCTURAL_FIELDS); the locators read the same as headings would.
        age = re.match(r'^THE AGE OF REASON\s*[—-]\s*PART (I|II)$', upper)
        if upper.startswith("PAINE'S PREFACE TO THE ENGLISH EDITION"):
            division('Part I')
            state['part'] = 'Preface to the English Edition'
        elif age:
            division('Part ' + age[1])
        elif upper.startswith('RIGHTS OF MAN. PART SECOND'):
            division('Part II')
            context['active'] = False  # the French translator's preface comes first
        elif upper == 'PREFACE' and state.get('division') == 'Part II':
            clear('chapter', 'chapter_title')
            state['part'] = 'Preface'
            context['active'] = True
        elif not context['active']:
            return
        elif upper.startswith("PAINE'S PREFACE TO THE FRENCH EDITION"):
            state['part'] = 'Preface to the French Edition'
        elif upper.startswith('RIGHTS OF MAN. PART THE FIRST'):
            clear('part')
        elif upper == 'OBSERVATIONS ON THE DECLARATION OF RIGHTS':
            state['part'] = 'Observations on the Declaration of Rights'
        elif upper in {'BY THOMAS PAINE.', '(1792)', 'RIGHTS OF MAN PART II.', 'INTERSPERSED WITH MISCELLANEOUS OBSERVATIONS'}:
            pass
        elif upper == "FRENCH TRANSLATOR'S PREFACE.":
            context['active'] = False
        elif upper in {'INTRODUCTION.', 'RECAPITULATION', 'APPENDIX'}:
            clear('chapter', 'chapter_title')
            state['part'] = upper.rstrip('.').title()
        elif chapter:
            clear('part')
            set_chapter(state, chapter)
            state['chapter_title'] = state.get('chapter_title', '').rstrip('.')
        elif upper.startswith("THE AUTHOR'S NOTES FOR PART ONE"):
            pass  # Paine's endnotes follow as p.foot blocks
        else:
            raise ValueError(f'Unrecognised Paine heading: {text}')
    elif profile == 'tms':
        if match := re.match(r'^PART\s+([IVX]+)\.\s*(.*?)\.?$', text):
            division('Part ' + match[1])
            state['division_title'] = match[2]
        elif not context['active']:
            return
        elif match := re.match(r'^SECTION\s+([IVX]+)\.', upper):
            clear('part', 'chapter', 'chapter_title', 'heading')
            state['part'] = 'Section ' + match[1]
        elif match := re.match(r'^CHAP\.\s+([IVX]+)\.\s*(.*?)\.?$', text):
            clear('heading')
            state['chapter'] = roman_to_int(match[1])
            state['chapter_title'] = match[2]
        elif upper == 'INTRODUCTION.':
            clear('chapter', 'chapter_title')
            state['heading'] = 'Introduction'
        elif upper.startswith('CONSIDERATIONS CONCERNING THE FIRST FORMATION OF LANGUAGES'):
            context['active'] = False  # a separate dissertation, not the Theory
        else:
            raise ValueError(f'Unrecognised Theory of Moral Sentiments heading: {text}')
    elif profile == 'beccaria':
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
    elif profile == 'douglass':
        appendix = next((key for key in DOUGLASS_APPENDIX if upper.startswith(key)), None)
        if upper in {'MY BONDAGE AND MY FREEDOM', 'BY FREDERICK DOUGLASS', 'CONTENTS'}:
            context['active'] = False  # title pages and contents
        elif upper == 'EDITOR’S PREFACE':
            division()
            state['heading'] = DOUGLASS_PREFACE_LETTER
            context['active'] = False  # the editor's words; Douglass's letter opens at its dateline
        elif upper == 'INTRODUCTION':
            context['active'] = False  # James McCune Smith's
        elif upper == 'LIFE AS A FREEMAN':
            division(DOUGLASS_PARTS[1])
            context['active'] = False  # until its first chapter
        elif chapter:
            if state.get('division') not in DOUGLASS_PARTS:
                division(DOUGLASS_PARTS[0])
            clear('heading', 'chapter_title')
            set_chapter(state, chapter)
            context['active'] = True
            context['synopsis'] = True  # every chapter opens with one
        elif appendix and DOUGLASS_APPENDIX[appendix] is None:
            division()
            context['active'] = False
        elif appendix:
            division('Appendix')
            state['part'] = DOUGLASS_APPENDIX[appendix]
            state['subheading'] = text[len(appendix):].lstrip(' .').strip()
            context['occasion'] = True  # the occasion line may run on into the next <p>
        elif upper == 'FOOTNOTES':
            context['notes_area'] = context['active'] = True
        elif not context['active']:
            return
        else:
            raise ValueError(f'Unrecognised Douglass heading: {text}')
    elif profile == 'equiano':
        # The dedication, subscriber list, volume and verse markers are body blocks or bare text;
        # parse_epub handles them. Headings mark only chapters and note areas.
        if match := EQUIANO_CHAPTER_RE.match(upper):
            clear('chapter', 'chapter_title', 'heading')
            state['chapter'] = roman_to_int(match[1])
            context['active'] = True
            context['await_argument'] = True  # the chapter's argument paragraph comes next
        elif upper == 'FOOTNOTES:':
            pass
        elif not context['active']:
            if upper == 'CONTENTS':
                context['skip_reason'] = 'contents'
            return  # title page, contents, "THE LIFE, &c."
        else:
            raise ValueError(f'Unrecognised Equiano heading: {text}')
    elif profile == 'walker':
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
    elif profile == 'clarkson':
        if upper.startswith('TO THE RIGHT HONOURABLE WILLIAM CHARLES COLYEAR'):
            division()
            state['heading'] = 'Dedication'
        elif upper == 'THE PREFACE.':
            division()
            state['heading'] = 'Preface'
        elif upper.startswith(("PUBLISHER'S COMMENDATIONS", 'CONTENTS.', 'ERRATA.')):
            context['active'] = False  # the bookseller's list, the Contents and the errata
        elif upper.startswith('AN ESSAY ON THE SLAVERY') and upper.endswith('IN THREE PARTS.'):
            context['text'] = True  # the half-title: Part headings from here on open the text
        elif upper in CLARKSON_PARTS and context.get('text'):
            division(CLARKSON_PARTS[upper][0])
            state['division_title'] = CLARKSON_PARTS[upper][1]
            context['await_title'] = True
        elif not context['active']:
            return
        elif context.get('await_title') and 'division_title' not in state:
            raise ValueError(f'Clarkson Part title awaited after its Part was closed: {text}')
        elif context.pop('await_title', False) and upper.rstrip('.') == state['division_title'].upper():
            pass  # the Part's title, already set from CLARKSON_PARTS
        elif match := CLARKSON_CHAPTER_RE.match(upper):
            state['chapter'] = roman_to_int(match[1])
            state['chapter_title'] = context['clarkson_titles'][state['division'], state['chapter']]
        elif upper in {'FINIS.', 'FOOTNOTES:'}:
            pass  # Clarkson's notes follow; each resolves to its paragraph by link
        else:
            raise ValueError(f'Unrecognised Clarkson heading: {text}')
    elif profile == 'milton':
        if upper == 'AREOPAGITICA':
            division()
        elif not context['active']:
            return
        elif upper in {'BY JOHN MILTON', 'A SPEECH FOR THE LIBERTY OF UNLICENSED PRINTING TO THE PARLIAMENT OF ENGLAND'}:
            pass
        else:
            raise ValueError(f'Unrecognised Milton heading: {text}')
    elif profile == 'thoreau':
        if upper == 'ON THE DUTY OF CIVIL DISOBEDIENCE':
            division()
        elif not context['active']:
            return
        elif upper == 'BY HENRY DAVID THOREAU' or upper.startswith('1849, ORIGINAL TITLE'):
            pass  # byline, and a note added by Gutenberg
        else:
            raise ValueError(f'Unrecognised Thoreau heading: {text}')
    elif profile == 'grimke':
        # Fifteen letters to Mary S. Parker; each heading is "LETTER N. TITLE." and a dateline follows.
        if match := GRIMKE_LETTER_RE.match(text):
            division('Letter ' + match[1])
            state['division_title'] = match[2]
            context['await_dateline'] = True
        elif not context['active']:
            return  # the title page and the "LETTERS." heading
        elif upper in {'DUTIES OF WOMEN.', 'CONCLUSION.'}:
            state['heading'] = 'Duties of Women' if upper.startswith('DUTIES') else 'Conclusion'  # in Letter XV
        elif upper == 'FOOTNOTES:':
            pass  # her notes follow as div.footnote blocks and resolve by link
        elif upper.startswith('TRANSCRIBER'):
            context['active'] = False
        else:
            raise ValueError(f'Unrecognised Grimke heading: {text}')
    elif profile == 'fuller':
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
    elif profile == 'taylor_mill':
        if upper == 'ENFRANCHISEMENT OF WOMEN':
            division()
        elif not context['active']:
            return
        elif upper == 'FOOTNOTES':
            context['notes'] = True  # her two notes, as plain paragraphs linked from the essay
        elif upper == 'WOMAN SUFFRAGE ASSOCIATION OF MISSOURI.':
            context['active'] = False  # the reprint's officers and petition form
        else:
            raise ValueError(f'Unrecognised Taylor Mill heading: {text}')
    elif profile == 'clifford':
        if upper in CLIFFORD_WORKS:
            division()
            work_key, work_title = CLIFFORD_WORKS[upper]
            state.update(work=work_title, work_id=state['source_id'] + ':' + work_key)
        elif not context['active']:
            return  # the title pages and the publisher's catalogue
        elif upper.startswith('THE SCIENTIFIC GROUND OF THEIR DISTINCTION'):
            pass  # Right and Wrong's subtitle
        elif upper == 'CONTENTS.':
            context['active'] = False  # the contents, advertisements and colophon follow the essays
        else:
            raise ValueError(f'Unrecognised Clifford heading: {text}')
    elif profile == 'james':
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
    elif profile == 'smith':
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
    elif profile == 'wollstonecraft':
        if upper == 'TO' and element.name == 'h4':
            state['heading'] = 'Dedication'
            context['active'] = True
        elif not context['active']:
            return
        elif upper == 'INTRODUCTION.':
            clear('chapter', 'chapter_title', 'section')
            state['heading'] = 'Introduction'
        elif chapter and element.name == 'h4':
            clear('heading', 'chapter_title', 'section')
            state['chapter'] = roman_to_int(chapter[1])
        elif match := re.match(r'^SECTION\s+(\d+)\.(\d+)', upper):
            if int(match[1]) != state.get('chapter'):
                raise ValueError('Wollstonecraft section outside its chapter')
            state['section'] = int(match[2])
        elif (state.get('heading') == 'Dedication' and element.name == 'h5') or upper.startswith(('A VINDICATION OF THE RIGHTS OF WOMAN', 'VINDICATION OF THE RIGHTS OF WOMAN')):
            pass
        elif element.name == 'h5' and 'chapter' in state and 'chapter_title' not in state:
            state['chapter_title'] = text
        else:
            raise ValueError(f'Unrecognised Wollstonecraft heading: {text}')
    elif profile == 'groundwork':
        if upper == 'PREFACE':
            division('Preface')
        elif not context['active']:
            return
        elif match := re.match(r'^(FIRST|SECOND|THIRD) SECTION[—.-]+(.*)', text, re.IGNORECASE):
            division(match[1].title() + ' Section')
            state['division_title'] = match[2]
        elif upper == 'THE END':
            context['active'] = False
        elif element.name == 'h2':
            state['subheading'] = text
        else:
            raise ValueError(f'Unrecognised Groundwork heading: {text}')
    elif profile == 'hume':
        if match := re.match(r'^SECTION\s+([IVX]+|\d+)\.?(?:\s+(.+?))?\.?$', upper):
            division('Section ' + roman_label(roman_to_int(match[1])))
            if match[2]:  # pg4320 prints the title on the SECTION line itself
                state['division_title'] = match[2]
        elif not context['active']:
            return
        elif match := re.match(r'^APPENDIX\s+([IVX]+)\.\s+(.+?)\.?$', upper):
            division('Appendix ' + roman_label(roman_to_int(match[1])))
            state['division_title'] = match[2]
        elif upper == 'INDEX.':
            context['active'] = False
        elif upper == 'FOOTNOTES.':
            pass
        elif element.name == 'h3':
            state['division_title'] = text.rstrip('.')
        elif match := re.match(r'^PART\s+([IVX]+)\.?$', upper):
            state['part'] = 'Part ' + match[1]
        else:
            raise ValueError(f'Unrecognised Hume heading: {text}')
    elif profile == 'critique':
        section = re.search(r'§\s*([IVX]+|\d+)\b', text)
        if match := re.match(r'^PREFACE TO THE (FIRST|SECOND) EDITION', upper):
            division('Preface to the ' + match[1].title() + ' Edition')
        elif not context['active']:
            return
        elif upper == 'INTRODUCTION' and element.name == 'h2':
            division('Introduction')
        elif re.match(r'^(I|II)\. TRANSCENDENTAL DOCTRINE OF (ELEMENTS|METHOD)', upper):
            # The Doctrine of Elements has no label of its own; its Parts name the division.
            division('Doctrine of Method' if 'METHOD' in upper else None)
        elif re.match(r'^(FIRST|SECOND) PART', upper):
            division('Transcendental Aesthetic' if 'ÆSTHETIC' in upper else 'Transcendental Logic')
        elif re.match(r'^(FIRST|SECOND) DIVISION', upper):
            division('Transcendental Analytic' if upper.startswith('FIRST') else 'Transcendental Dialectic')
        elif match := re.search(r'\bBOOK\s+([IVX]+)\b', upper):
            clear('chapter', 'chapter_title', 'heading', 'section')
            state['book'] = 'Book ' + match[1]
            context['base'] = None
        elif chapter:
            clear('heading', 'section')
            set_chapter(state, chapter)
            context['base'] = None
        elif upper.startswith('APPENDIX'):
            clear('book', 'chapter', 'chapter_title', 'section')
            state['heading'] = context['base'] = 'Appendix'
        elif match := re.match(r'^SECTION\s+([IVX]+)\b', upper):
            clear('section')
            state['heading'] = context['base'] = 'Section ' + match[1]
        elif re.match(r'^(TRANSCENDENTAL DIALECTIC\W+)?INTRODUCTION\b', upper):
            clear('section')
            state['heading'] = context['base'] = 'Introduction'
        elif section:
            pass
        elif match := re.match(r'^([IVX]+)\.\s+(.*)', text):
            clear('section')
            base = context.get('base')
            if base == 'Introduction':
                state['heading'] = 'Introduction, Section ' + match[1]
            elif base and base.startswith('Section ') and match[2].startswith('Solution'):
                state['heading'] = base + ', Solution ' + match[1]
            elif state.get('division') == 'Introduction':
                state['heading'] = 'Section ' + match[1]
            else:
                raise ValueError(f'Numbered Critique heading without parent: {text}')
        elif upper == 'TRANSCENDENTAL DOCTRINE OF THE FACULTY OF JUDGEMENT OR, ANALYTIC OF PRINCIPLES':
            clear('heading', 'section')
            context['base'] = None
        else:
            raise ValueError(f'Unrecognised Critique heading: {text}')
        if section:
            set_critique_section(state, roman_to_int(section[1]))


def selected_text(element, profile):
    # shared: NEW_PROFILES
    return new_text(element, profile) if profile in NEW_PROFILES else block_text(element)


def content_type(element, profile):
    if is_verse(element) or is_wollstonecraft_verse(profile, element):
        return "verse"
    # shared: fuller, grimke
    if profile == "fuller" and element.name == "pre" or profile == "grimke" and "poetry" in element.get("class", []):
        return "verse"
    # shared: critique, hobbes, paine (with a generic test)
    if (element.name == "table" or "pre" in element.get("class", [])
            or element.name == "pre" and profile in {"critique", "hobbes", "paine"}):
        return "table"
    return "prose"


def block_voice(profile: str, element: Tag, state: dict, text: str, context: dict) -> str | None:
    """The G7 voice of a selected block (VOICE_PREFIXES), or None for the author's own words.
    Every profile before G7 returns None."""
    hooks = hooks_for(profile)
    # shared: constitution, bill_of_rights, federalist, novanglus, lapsley, briggs (G8)
    if profile in G8_PROFILES and (element.find_parent('blockquote') is not None
                                 or text.startswith(('"', '“')) and double_quoted_share(text) >= 0.9):
        return 'quotation'
    # shared: ford_essays, ford_pamphlets (G9)
    if profile in G9_PROFILES and state.get('work_id')=='pg47110:aristides' and text.startswith(('“Art. I, sect. 4.', 'Art. I, sec. 8, par. the last.')):
        return 'quotation'
    # shared: ford_essays, ford_pamphlets (G9)
    if profile in G9_PROFILES and (element.find_parent(class_='tei-quote') is not None
                                 or 'tei-quote' in element.get('class', [])
                                 or double_quoted_share(text) >= 0.9):
        return 'quotation'
    if (hook := hooks.voice) is not None and (voice := hook(profile, element, state, text, context)) is not PASS:
        return voice
    if profile == 'walker':
        if element.find_parent('blockquote') is not None:
            return 'quotation'
        if is_verse(element) and not inline_text(element).startswith(WALKER_OWN_VERSE):
            return 'quotation'
    if profile == 'equiano':
        if is_verse(element):  # every verse but his own "Miscellaneous Verses" is quoted
            return None if state.get('heading') == 'Miscellaneous Verses' else 'quotation'
        box = element.find_parent(class_='blockquot')
        if box is not None and any(marker in inline_text(box) for marker in EQUIANO_OTHER_HANDS):
            return 'document'
    if profile == "grimke":  # block quotations, and verse wholly inside her single quotation marks
        if (element.find_parent(class_="blockquot") is not None
                or "poetry" in element.get("class", []) and text.startswith("‘")):
            return 'quotation'
    if profile == "milton" and element.name == "pre":
        # the Florentine and Roman imprimaturs he prints as exhibits (in English in this edition)
        return 'document'
    if profile == "taylor_mill":  # the Worcester resolutions and the Declaration of Independence
        if element.find_parent(class_="quote") is not None:
            return 'quotation'
    if text.lstrip().startswith(QUOTED_OPENINGS.get(profile, ())):
        return 'quotation'
    if (hook := hooks.voice_late) is not None and (voice := hook(profile, element, state, text, context)) is not PASS:
        return voice
    if profile == "fuller" and fuller_quotation(element, text, context):
        return 'quotation'
    # shared: douglass, clarkson, thoreau, james (QUOTED_VERSE_PROFILES)
    if profile in QUOTED_VERSE_PROFILES and content_type(element, profile) == "verse" and text != DOUGLASS_OWN_VERSE:
        return 'quotation'
    return None


def note_text(element, profile, source_id):
    """A note's selected text without its printed number or the brackets around it."""
    hooks = hooks_for(profile)
    text = selected_text(element, profile)
    # shared: tms, voltaire
    if profile in ('tms', 'voltaire'):
        text = re.sub(r'^\d+\.?\s+', '', text, count=1)  # the printed note number
    if (hook := hooks.note_text_early) is not None:
        text = hook(element, profile, source_id, text)
    if profile == 'mill':
        text = text.removeprefix(': ')
    # shared: mill, paine, douglass
    if profile in ('mill', 'paine', 'douglass') and 'foot' in element.get('class', []):
        text = MILL_ENDNOTE_OPEN.sub('', text, count=1).removesuffix(']').rstrip()
    if (hook := hooks.note_text_late) is not None:
        text = hook(element, profile, source_id, text)
    if profile == 'hume' and source_id == 'pg4320':
        text = HUME_NOTE_OPEN.sub('', text, count=1).removesuffix(']').rstrip()
    if profile == 'federalist':
        text = re.sub(r'^(?:PUBLIUS\s+)?\d*\.?\s*', '', text, count=1)
    return text
