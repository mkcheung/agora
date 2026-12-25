"""The G9 family: ford_essays (pg31891) and ford_pamphlets (pg47110), Paul Leicester Ford's editions of Essays on
the Constitution and Pamphlets on the Constitution. Its eight functions and the 14 constants only they read, moved
verbatim from parsers/common.py (HOOKS.md D6: a family module, outside profiles/). Entry points: core.parse_epub
calls ford_prepare, g9_note and g9_body; dispatch.new_text calls g9_text and dispatch.profile_heading calls
g9_heading; g9_letter, g9_main and g9_dateline are helpers. The rest stays where other code reads it: G9_PROFILES
and the G9 tables FORD_SERIES, FORD_PAMPHLETS, G9_WORKS, G9_TITLES, G9_AUTHORS, G9_EXPECTED_PAIRS and
G9_APPARATUS_REASONS in common.py (read there or by core.py / dispatch.py; this module imports four of them), and
the shared `profile in G9_PROFILES` arms in core.py and dispatch.py."""

import re
from collections import Counter

from .blocks import anchor_ids
from .common import FORD_PAMPHLETS, FORD_SERIES, G9_AUTHORS, G9_TITLES
from .text import block_text, clean, inline_text, is_verse
from .works import LOCATOR_FORMATS, g9_work

G9_OUTSIDE_SCOPE = {
    'CURSORY REMARKS BY HUGH HENRY BRACKENRIDGE.': 'cursory_remarks',
    'LETTER OF A FRIEND TO THE CONSTITUTION, WRITTEN BY DANIEL CARROLL.': 'friend_to_the_constitution',
    'LETTER OF A STEADY AND OPEN REPUBLICAN, WRITTEN BY CHARLES PINCKNEY.': 'steady_republican',
}

FORD_SIGNATURES = {sig for table in (FORD_SERIES, FORD_PAMPHLETS) for row in table.values() for sig in row[3]}

G9_DATE_CORRECTIONS = {
    ('agrippa','Agrippa IV'): ('1787-12-04','Printed as December 3; the issue appeared December 4, 1787 (DHRC IV:381).'),
    ('agrippa','Agrippa XIII'): ('1788-01-15','Printed as January 14; the issue appeared January 15, 1788 (DHRC V:720).'),
    ('agrippa','Agrippa XVII'): ('1788-01-29','Printed as January 20, a Sunday; the issue appeared January 29, 1788 (DHRC V:822).'),
    ('cato','Cato VI'): ('1787-12-13','Printed as December 16; first printed December 13, 1787 (DHRC XIX:416).'),
    ('countryman','Countryman I'): ('1787-11-15','Printed as November 14; first printed November 15, 1787 (DHRC III:460).'),
    ('countryman','Countryman V'): (None,'Printed weekday Tuesday is wrong: December 20, 1787 was Thursday; no corrected date is established.'),
    ('citizen_of_new_haven','Citizen of New Haven II'): (None,'First printed January 7, 1788; Ford prints a later New Haven Gazette printing (DHRC XV:280).'),
}

G9_DIVISION_PREFIX = {'cassius':'Cassius','agrippa':'Agrippa','gerry_replies':'Reply','landholder':'Landholder','countryman':'Countryman','citizen_of_new_haven':'Citizen of New Haven','cato':'Cato','caesar':'Caesar','sydney':'Sydney','luther_martin':'Luther Martin'}

FORD_LATER_FABIUS_NOTES = {39,40,41,42,43,44,45,49,52,53,54,55,56,57,60}

FORD_PAGE_MARKER_RE = re.compile(r"\s*\[\d{1,3}\]\s*")

FORD_ROMAN_LABEL_RE = re.compile(r"^(.*?),\s*([IVXL]+)\.$")

FORD_MASTHEAD_RE = re.compile(r"^(?:The )?[A-Z][\w .'’&]+?, \((?:Number|No\.?) [^)]*\)\.?$|^State Gazette Of North Carolina\.$")

FORD_DATE_RE = re.compile(r"^(?:[A-Z][a-z]+, )?(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\.?,? ?)?"
                          r"(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?,? ?)?(?:\d{1,2}(?:st|d|nd|rd|th)?,? ?)?(?:\d{4})?\.?$")

FORD_LONG_DATE_RE = re.compile(r"[A-Z][a-z]+, (?:Oct|October|January)[^.]*\d{4}\.")  # use with fullmatch

FORD_PRINTER_RE = re.compile(r"^[\[(](?:To be continued|Continued from|Concluded from|Remainder next|We are obliged)[^\])]*[\])]\.?$", re.I)

FORD_SALUTATION_RE = re.compile(r"^(?:To |Mr\.? [A-Z]|Mrs\.? [A-Z]|Gentlemen|Sir|Friends|Fellow|Dear Sir|My Dear|The Honorable)[^“\"]{0,110}[.,:;—-]*$")

# pg31891 notes the authors printed (all others are Ford's, signed "Ed." or not); see the report.
FORD_AUTHORIAL_NOTES = {"pg31891": {"note_5", "note_12", "note_45", "note_49", "note_59", "note_60"}}

FORD_NOTE_49_ED_RE = re.compile(r"\s*\(This note is by the Landholder[^()]*—Ed\.\)")


def g9_text(element, profile):
    structured = is_verse(element) or element.name == 'table'  # keeps its lines
    text = block_text(element) if structured else inline_text(element)
    if profile == 'ford_pamphlets':
        def rejoin(match):
            left, page, right = match.groups()
            # Wilson prints a dash between clauses here, not a divided word.
            if (left, page, right) == ('constitution', '26', 'that'):
                return 'constitution- that'
            return left + right
        text = re.sub(r'([A-Za-z]+)-\s*\[(\d{1,3})\]\s*([A-Za-z]+)', rejoin, text)
        text = re.sub(r'\[\d{1,3}\]', '', text)
    text=re.sub(r'\s*\[sic\]','',text)
    text=re.sub(r'\[(but|convention|into|by)\]',r'\1',text).replace('[within?]','within')
    text=FORD_NOTE_49_ED_RE.sub('',text)
    text = text.replace('To prevent any misconstruction the following is the publication entire:','')
    return text.strip() if structured else clean(text)


def ford_prepare(soup, context, profile):
    """Give the two Ford volumes the structure the parser reads, in place (cf. clarkson_prepare)."""
    if profile == 'ford_essays':
        for pb in soup.select('span.tei-pb'):
            pb.decompose()  # "[pg 005]" page breaks, between and inside paragraphs
        for a in soup.find_all('a', href=True):
            if re.search(r'#note_\d+$', a['href']):
                a['class'] = a.get('class', []) + ['fnanchor']  # text drops "1"; register() keeps the link
        for dl in soup.select('dl.tei-list-footnotes'):
            for dt in dl.find_all('dt', recursive=False):
                dd, anchor = dt.find_next_sibling('dd'), dt.find('a', id=True)
                if dd is None or anchor is None:
                    raise ValueError(f'Ford note list entry without its anchor or text: {dt.get_text(" ", strip=True)[:60]}')
                note = soup.new_tag('div', attrs={'class': 'footnote', 'id': anchor['id']})
                for child in list(dd.contents):
                    note.append(child.extract())
                dl.insert_before(note)
            dl.decompose()
        for lg in soup.select('div.tei-lg'):
            lg['class'] = lg.get('class', []) + ['poem']
        for quote in soup.select('div.tei-quote'):
            if not quote.find(['p', 'div']):
                quote.name = 'p'  # an inline-only quotation is one prose block
        # These two printed signatures complete the preceding sentence. Keep the
        # signature element for the exclusion log, and restore its words inline.
        for signature in soup.find_all('p'):
            name = inline_text(signature)
            previous = signature.find_previous_sibling('p')
            if previous is None:
                continue
            ending = inline_text(previous)
            if ((name == 'Cæsar.' and ending.endswith('followed by'))
                    or (name == 'Landholder.' and ending.rstrip(':').endswith('number of the'))):
                previous.append(' ' + name)
    else:
        for spacer in soup.select('span.h'):
            spacer.decompose()  # 1.css: .h {visibility: hidden}; six layout spacers in Noah Webster's dedication
        for box in soup.select('div.poetry-container'):
            box['class'] = box.get('class', []) + ['poem']
        for full in soup.select('hr.full'):
            # Ford's title page and collation sit before hr.full and his introduction after it, up to the
            # next plain hr. Coxe's pair precedes its h2.faux (end of Pelatiah Webster), so walk both ways.
            plain = lambda el: el.name == 'hr' and not set(el.get('class', [])) & {'full', 'short'}
            for sib in full.find_previous_siblings():
                if sib.name in ('h2', 'h3') or plain(sib):
                    break
                if sib.name != 'hr':
                    sib['class'] = sib.get('class', []) + ['g9-ford-title']
            for sib in full.find_next_siblings():
                if sib.name in ('h2', 'h3') or plain(sib):
                    break
                if sib.name != 'hr':
                    sib['class'] = sib.get('class', []) + ['g9-ford-note']


def g9_letter(state, context, key, label, division):
    g9_work(state, key, G9_TITLES[key], G9_AUTHORS[key])
    division(label)
    if label == 'Agrippa XV [second, 25 January 1788]':
        state['label_is_editorial'] = True
    if correction := G9_DATE_CORRECTIONS.get((key,label)):
        if correction[0]:
            state['date_corrected'] = correction[0]
        state['date_note'] = correction[1]
    context.update(current_key=key, letter_head=True, signed=False, fabius_editor=False)


def g9_main(state, context):
    """Ford's own apparatus (contents, introduction, bibliography, index, notes) belongs to no work,
    and closes the series: an h2 after it must not reopen the last series."""
    state['work_id'] = state['source_id'] + ':main'
    for field in (*LOCATOR_FORMATS, 'date_corrected', 'date_note'):
        state.pop(field, None)
    context.pop('series_key', None)


def g9_heading(profile, element, state, context, division, text):
    text = clean(FORD_PAGE_MARKER_RE.sub(' ', text))
    upper = text.upper()
    if profile == 'ford_essays':
        if element.name == 'h1':
            if upper in FORD_SERIES:
                key, title, author, sigs = FORD_SERIES[upper]
                g9_work(state, key, title, author)
                context.update(series_key=key, signatures=sigs, labels=Counter(), outside_scope=False,
                               active=False, skip_reason='publication line (Ford)')
            elif upper in G9_OUTSIDE_SCOPE:
                key = G9_OUTSIDE_SCOPE[upper]
                g9_work(state,key,key.replace('_',' ').title(),None)
                context.update(series_key=key,active=False,outside_scope=True,signatures=(),
                               skip_reason='outside G9 scope (owner decision D1)')
            elif upper in ('CONTENTS','INTRODUCTION.','BIBLIOGRAPHY.','INDEX.'):
                context.update(active=False,skip_reason=f"{upper.rstrip('.').lower()} (Ford)",signatures=(),outside_scope=False)
                g9_main(state, context)
            elif upper == 'FOOTNOTES':
                context.update(active=False,skip_reason='notes area',outside_scope=False)
                g9_main(state, context)
            else:
                raise ValueError(f'Unexpected Ford h1: {text}')
            return
        if element.name != 'h2':
            raise ValueError(f'Unexpected Ford heading: {text}')
        if context.get('outside_scope'):
            context['active'] = False
            return
        if upper == 'NOTE.':
            context.update(active=False,skip_reason="editor's note (Ford)")
            return
        key = context.get('series_key')
        if key is None:
            raise ValueError(f'Ford heading outside a series: {text}')
        match = FORD_ROMAN_LABEL_RE.fullmatch(text)
        numeral = match[2] if match else None
        label = f'{G9_DIVISION_PREFIX[key]} {numeral}' if numeral and key in G9_DIVISION_PREFIX else None
        if key == 'landholder' and numeral == 'X':
            context['labels']['Landholder X'] += 1
            if context['labels']['Landholder X'] == 1:
                key = 'maryland_landholder'
            elif context['labels']['Landholder X'] != 2:
                raise ValueError('Unexpected third Landholder X')
        if key == 'agrippa' and numeral == 'XV':
            context['labels']['Agrippa XV'] += 1
            if context['labels']['Agrippa XV'] == 2:
                label = 'Agrippa XV [second, 25 January 1788]'
            elif context['labels']['Agrippa XV'] != 1:
                raise ValueError('Unexpected third Agrippa XV')
        if label is None and key in {'caution','plain_dealer'}:
            label = 'Caution' if key=='caution' else 'A Plain Dealer'
        g9_letter(state,context,key,label,division)
        context['subtitle'] = key in {'landholder','citizen_of_new_haven'}
        return
    if element.name == 'h2' and 'faux' in element.get('class',[]):
        prefix = next((p for p in FORD_PAMPHLETS if upper.startswith(p)),None)
        if prefix is None:
            raise ValueError(f'Unexpected Ford pamphlet: {text}')
        key,_,_,signatures = FORD_PAMPHLETS[prefix]
        initial = ('Address' if key == 'plebeian'
                   else 'To the Candid Reader' if key == 'american_citizen' else None)
        g9_letter(state,context,key,initial,division)
        context['signatures'] = signatures
    elif element.name == 'h1':
        context.update(active=False,skip_reason='title page (Ford)')
    elif element.name == 'h2':
        context.update(active=False,skip_reason='notes area' if upper.startswith('FOOTNOTES') else {'PREFACE.':'preface (Ford)','CONTENTS.':'contents','INDEX.':'index (Ford)'}.get(upper,'bibliography and reference list (Ford)'),signatures=())
        g9_main(state, context)
    elif element.name == 'h3' and context['active']:
        key = context['current_key']
        if upper == 'POSTSCRIPT.':
            if key=='plebeian':
                g9_letter(state,context,key,'Postscript',division)
            else:
                state['part']='Postscript'
            return
        match = re.fullmatch(r'(NUMBER|LETTER) ([IVXL]+)\.',upper) or re.fullmatch(r'([IVXL]+)\. (OBJECTION)\.',upper)
        if not match:
            raise ValueError(f'Unexpected Ford pamphlet subheading: {text}')
        word,num = (match[1],match[2]) if match[1] in ('NUMBER','LETTER') else (match[2],match[1])
        g9_letter(state,context,key,f'{word.title()} {num}',division)
        context['subtitle'] = key=='american_citizen'
    elif element.name!='h3':
        raise ValueError(f'Unexpected Ford heading: {text}')


def g9_dateline(state, context, text):
    """Retain issue and closing dates in print order, including their punctuation."""
    unit = state['work_id'], state.get('division')
    lines = context.setdefault('g9_datelines', {}).setdefault(unit, [])
    if text not in lines:
        lines.append(text)
    state['dateline'] = text


def g9_body(profile, element, state, context, raw):
    """Exclusion reason for a Ford body line, or None. Records datelines; checks signatures."""
    classes = set(element.get('class', []))
    upper = raw.upper().replace('’', "'")
    if 'g9-ford-title' in classes:
        return 'title page and collation (Ford)'
    if 'g9-ford-note' in classes:
        return "editor's introduction (Ford)"
    if not context['active']:
        return None
    key = context.get('current_key')
    if profile=='ford_pamphlets' and key=='fabius' and upper.rstrip('.')=='THE EDITOR TO THE PUBLIC':
        context['fabius_editor']=True
        return 'added in the 1797 edition'
    if context.get('fabius_editor'):
        return 'added in the 1797 edition'
    if key=='citizen_of_america' and raw.startswith('TO HIS EXCELLENCY BENJAMIN FRANKLIN'):
        context['letter_head']=False
        return None
    if key=='aristides' and (raw=='To GEORGE WASHINGTON, Esquire.' or raw.startswith('Not as a Tribute to the Worth')):
        context['letter_head']=False
        return None
    if key=='gerry_replies' and raw.startswith("As the Connecticut Landholder's publications are dispersed"):
        return 'cover note'
    if raw=='Mans parturiens et ecce nascitur mus.':
        return 'epigraph'
    if raw.startswith('[') and raw.rstrip('.').endswith(('Ed.]', 'Ed.)]')):
        return 'editor note (Ford)'
    if FORD_PRINTER_RE.match(raw):
        return 'printer note'
    sigs = context.get('signatures', ())
    if upper in FORD_SIGNATURES:
        if upper not in sigs:
            raise ValueError(f'Signature {raw} does not belong to {state["work_id"]}')
        context.update(signed=True, letter_head=False)
        return 'author signature'
    if not context.get('letter_head') and len(raw)<75 and any(c.isdigit() for c in raw) and (FORD_DATE_RE.fullmatch(raw) or FORD_LONG_DATE_RE.fullmatch(raw)):
        g9_dateline(state, context, raw)
        return 'dateline (closing)'
    # A closing date needs a digit or is a bare weekday ("Friday."): FORD_DATE_RE alone also takes
    # month-prefixed names ("Junius.", "Marcus.", "Maryland.").
    if (context.get('signed') and len(raw) < 60
            and (any(c.isdigit() for c in raw) or raw.rstrip('.') in ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'))
            and (FORD_DATE_RE.match(raw) or re.match(r'^[A-Z][a-z]+, [A-Z][a-z]+\.? \d', raw))):
        g9_dateline(state, context, raw)
        return 'dateline (closing)'
    if profile == 'ford_pamphlets' and raw == 'Answer.' and 'center' in classes:
        return 'structural heading'  # Iredell's "Answer." after each quoted objection
    if raw in ('Your’s, &c.', 'To the Republican.', 'I am, sir, your very obedient servant,', 'Your humble servant,'):
        return 'letter closing'
    if element.name == 'table' and raw.rstrip().endswith('}'):
        g9_dateline(state, context, raw.rstrip(' }'))
        return 'dateline'
    if context.get('letter_head'):
        if FORD_MASTHEAD_RE.match(raw):
            return 'newspaper masthead'
        if (len(raw) < 60 and FORD_DATE_RE.match(raw) and any(ch.isdigit() for ch in raw)) or FORD_LONG_DATE_RE.fullmatch(raw):
            g9_dateline(state, context, raw)
            return 'dateline'
        if raw.startswith(('For the ', 'From the ')) and len(raw) < 70:
            return 'newspaper heading'
        if re.fullmatch(r'Number [IVX]+\.', raw):
            state['part'] = raw.rstrip('.')
            return 'structural heading'
        if FORD_SALUTATION_RE.match(raw) and len(raw) < 120:
            return 'salutation'
        if element.find_parent(class_='tei-quote') is not None or 'tei-quote' in classes:
            return 'epigraph'
        if context.pop('subtitle',False) and (raw.startswith(('Remarks on the objections','Continuation of Remarks','Observations on the Alterations','Observations on the New Federal Constitution')) or key=='american_citizen'):
            state['section_title']=raw.rstrip('.')
            return 'structural heading (subtitle)'
        if profile == 'ford_pamphlets' and 'center' in classes and len(raw) < 400:
            return 'title or heading line'
        context['letter_head'] = False
    return None


def g9_note(profile, element, source_id, references, href, raw):
    """'keep', or an exclusion reason, for a note in the Ford notes area."""
    ids = anchor_ids(element)
    if not any(href + '#' + ident in references for ident in ids):
        return 'unselected note'
    if profile == 'ford_essays':
        return 'keep' if set(ids) & FORD_AUTHORIAL_NOTES[source_id] else 'editor note (Ford)'
    numbered = next((i for i in ids if re.search(r'Footnote_\d+', i)), None)
    if numbered is None:
        raise ValueError(f'Ford pamphlet note without a Footnote_N id: {href} {ids}')
    number = int(re.search(r'Footnote_(\d+)', numbered)[1])
    if number in FORD_LATER_FABIUS_NOTES:
        return 'added in the 1797 edition'
    text = raw.strip()  # strip_navigation already removed the printed number
    if text.startswith('[') and text.endswith(']'):
        return 'editor note (Ford)'
    if text.startswith('The candid Reader will suppose Mr. Wilson'):
        return "editor note (1787 printer)"
    return 'keep'
