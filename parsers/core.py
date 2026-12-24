"""parse_epub: the spine -> blocks -> documents loop. Moved verbatim from parsers/__init__.py."""

import json
import re
from collections import Counter

from bs4 import BeautifulSoup, Tag
from ebooklib import epub
from langchain_core.documents import Document

from .blocks import anchor_ids, blocks, resolve_href
from .common import (
    AUTHOR_OVERRIDES,
    BURKE_OTHER_SPEAKERS,
    BURKE_WORKS,
    CHAPTER_RE,
    CLARKSON_SKIP_LINES,
    CLIFFORD_RUN_INS,
    DIVISION_RE,
    DOUGLASS_DATELINES,
    DOUGLASS_EXCLUDED_NOTES,
    DOUGLASS_OCCASION_TAILS,
    DOUGLASS_PREFACE_LETTER,
    DOUGLASS_SIGNATURES,
    EQUIANO_LINES,
    EQUIANO_PAUSES,
    EQUIANO_SIGNATURES,
    ESSAY_VOLUMES,
    EXCLUDED_NOTES,
    EXPECTED_PAIRS,
    FULLER_DATELINE_RE,
    FULLER_WOMAN,
    G8_PROFILES,
    G9_APPARATUS_REASONS,
    G9_EXPECTED_PAIRS,
    G9_PROFILES,
    G9_TITLES,
    HUME_NOTE_OPEN,
    LEGACY_PROFILES,
    NEW_PROFILES,
    PAINE_EDITOR_TAIL_RE,
    PAINE_END_LINES,
    PAINE_PRE_HEADINGS,
    PROFILES,
    SECTION_RE,
    SPINOZA_BARE_MARKERS,
    SPINOZA_MARKER_RE,
    SPINOZA_NOTE_RE,
    TITLE_OVERRIDES,
    VOICE_PREFIXES,
    WALKER_ARTICLE_TITLES,
    WOLLSTONECRAFT_NOTE_RE,
    clarkson_prepare,
    ford_prepare,
    g9_body,
    g9_note,
    gutenberg_id,
    is_run_in,
    is_wollstonecraft_verse,
    set_chapter,
    set_critique_section,
)
from .dispatch import (
    attribution_locator_note,
    block_voice,
    content_type,
    g8_body,
    note_text,
    profile_heading,
    selected_text,
)
from .metadata import BLOCK_ONLY_METADATA, block_metadata, locator
from .montesquieu import OLL_EDITIONS, _parse_montesquieu
from .profiles import hooks_for
from .profiles.base import PASS
from .run import ParseRun
from .text import clean, inline_text
from .works import LOCATOR_FORMATS, g8_work


def parse_epub(path: str, profile: str | None = None, report: dict | None = None) -> list[Document]:
    book = epub.read_epub(str(path))
    editions = [OLL_EDITIONS[value] for value, _ in book.get_metadata("DC", "identifier") if value in OLL_EDITIONS]
    if editions:
        if len(editions) != 1 or profile not in (None, "montesquieu"):
            raise ValueError("Conflicting OLL edition/profile")
        return _parse_montesquieu(book, editions[0], report)
    source_id = gutenberg_id(book.get_metadata("DC", "identifier"), path)
    profile = profile or PROFILES.get(source_id)
    if profile not in LEGACY_PROFILES | NEW_PROFILES:
        raise ValueError(f"Choose an explicit structural profile for {source_id}")
    hooks = hooks_for(profile)
    creators, titles = book.get_metadata("DC", "creator"), book.get_metadata("DC", "title")
    # shared: ford_essays, ford_pamphlets (G9)
    g9_source = source_id in G9_EXPECTED_PAIRS and PROFILES.get(source_id)==profile
    if not titles or not creators and not g9_source:
        raise ValueError(f"Missing author/work metadata: {path}")
    author = clean(creators[0][0]) if creators else None  # G9: Ford is only a dc:contributor
    collection = TITLE_OVERRIDES.get(source_id, clean(titles[0][0]))
    author = AUTHOR_OVERRIDES.get(source_id, author)
    # shared: federalist, novanglus, briggs (by source id), G9
    if source_id in {'pg1404', 'pg45205', 'pg48364'} or g9_source:
        author = None  # only an explicit selected-paper/work boundary may supply it
    # shared: NEW_PROFILES (all but the 5 legacy profiles)
    new = profile in NEW_PROFILES
    context = {"active": False, "base": None}
    pending_headings, run_ins = [], []
    last_label_path = None
    documents, notes = [], []
    anchor_docs, references = {}, {}
    locations = []
    state = {"author": author, "work": collection, "source_id": source_id,
             "work_id": source_id + ":main"}
    if (hook := hooks.init_state) is not None:
        hook(state, source_id, collection)
    if profile == "essay":
        state["volume"] = ESSAY_VOLUMES[source_id]
    if profile == "burke":
        state.update(collection=collection, volume="Volume III")
    if profile == "equiano":
        state["volume"] = "Volume I"  # "VOLUME II" (bare text) switches it
    paragraph = 0
    last_doc = None
    note_owner = None
    spinoza_markers = {}
    federalist_markers, federalist_note_labels = {}, {}

    def exclude(reason, href, position, text, owner_metadata=None):
        entry = {"reason": reason, "source_href": href,
                 "source_block": position, "preview": clean(text)[:100]}
        # shared: ford_essays, ford_pamphlets (G9)
        if profile in G9_PROFILES:
            owner = owner_metadata or state
            entry['work_id'] = owner['work_id']
            if owner.get('division'):
                entry['division'] = owner['division']
            if (owner['work_id'].split(':', 1)[1] in G9_TITLES
                    and (reason in G9_APPARATUS_REASONS or re.fullmatch(r'FINIS\.?', clean(text), re.I))):
                unit = owner['work_id'], owner.get('division')
                context.setdefault('g9_apparatus', {}).setdefault(unit, []).append({
                    'kind': reason, 'text': clean(text),
                    'source_href': href, 'source_block': position,
                })
        locations.append(entry)

    def drop_run_ins():
        # A run-in with no following paragraph to join is a stray heading; record it.
        for element, href, position in run_ins:
            exclude("orphaned run-in heading", href, position, inline_text(element))
        run_ins.clear()

    def reset(*fields):
        nonlocal paragraph
        for field in fields:
            state.pop(field, None)
        paragraph = 0

    def make_doc(element, text, href, position, metadata, content_type="prose"):
        if source_id in EXPECTED_PAIRS:
            pair = (metadata['work_id'].split(':', 1)[1], metadata.get('author'))
            if pair not in EXPECTED_PAIRS[source_id]:
                raise ValueError(f'Unattributed/undeclared selected block at {href}:{position}: {pair}')
        anchors = anchor_ids(element)
        return Document(page_content=text, metadata=block_metadata(metadata, href, position, content_type,
                                                                   anchors[0] if anchors else None))

    def register(element, href, doc):
        for ident in anchor_ids(element):
            anchor_docs[href + "#" + ident] = doc
        for a in element.find_all("a", href=True):
            target = resolve_href(href, a["href"])
            if target:
                references.setdefault(target, doc)

    def referencing_doc(element, href):
        """The first registered block that links to one of the element's anchors."""
        return next((references[target] for ident in anchor_ids(element)
                     if (target := href + '#' + ident) in references), None)

    def note_label(element, href, position, ids):
        """The printed note number where the edition gives one, else its anchor or block position."""
        if (hook := hooks.note_label) is not None and (label := hook(run, element, href, position, ids)) is not PASS:
            return label
        if profile == 'douglass':
            if not (printed := re.search(r'\d+', element.get_text())):
                raise ValueError(f'Douglass note without a printed number: {href}:{position}')
            return printed[0]  # the printed note number
        if profile == 'federalist':
            if (href, position) not in federalist_note_labels:
                raise ValueError(f'Federalist note outside the numbered notes after PUBLIUS: {href}:{position}')
            return str(federalist_note_labels[href, position])
        # shared: ford_essays, ford_pamphlets (G9)
        if profile in G9_PROFILES:
            return re.search(r'\d+', next(i for i in ids if re.search(r'(?:note|Footnote)_\d+', i)))[0]
        return next((ident for ident in ids if "footnote" in ident.lower()), f"block {position}")

    run = ParseRun(profile=profile, source_id=source_id, hooks=hooks, state=state, context=context, documents=documents,
                   notes=notes, anchor_docs=anchor_docs, references=references, locations=locations,
                   pending_headings=pending_headings, run_ins=run_ins, spinoza_markers=spinoza_markers,
                   federalist_markers=federalist_markers, federalist_note_labels=federalist_note_labels,
                   exclude=exclude, reset=reset, referencing_doc=referencing_doc, register=register,
                   make_doc=make_doc, drop_run_ins=drop_run_ins)
    for ident, linear in book.spine:
        if linear == "no":
            continue
        item = book.get_item_with_id(ident)
        if item is None:
            raise ValueError(f"Missing spine document: {ident}")
        href = item.file_name
        soup = BeautifulSoup(item.get_content(), "html.parser")
        if (hook := hooks.prepare) is not None:
            hook(soup, context)
        if profile == 'clarkson':
            clarkson_prepare(soup, context)
        # shared: ford_essays, ford_pamphlets (G9)
        if profile in G9_PROFILES:
            ford_prepare(soup, context, profile)
        for position, (kind, element) in enumerate(blocks(soup.body or soup), 1):
            if not context['active']:
                pending_headings.clear()  # a heading's anchors must not land on a block after a pause
            raw = inline_text(element) if isinstance(element, Tag) else clean(str(element))
            upper = raw.upper()
            if (hook := hooks.before_excluded) is not None and hook(run, kind, element, raw, upper, href, position, last_doc):
                continue
            if kind == 'body' and profile == 'hobbes' and upper.startswith('TO MY MOST HONOR’D FRIEND'):
                reset('part', 'chapter', 'chapter_title', 'heading', 'section', 'section_title')
                state['heading'] = 'THE EPISTLE DEDICATORY'
                context['active'] = True
                exclude('dedication address', href, position, raw)
                continue
            if kind == 'body' and profile == 'mill' and upper.startswith('TO THE BELOVED AND DEPLORED MEMORY'):
                reset('chapter', 'chapter_title', 'heading', 'section', 'section_title')
                state['heading'] = 'DEDICATION'
                context['active'] = True
            if kind == 'body' and profile == 'douglass' and upper.startswith('TO HONORABLE GERRIT SMITH'):
                reset('division', 'part', 'chapter', 'chapter_title', 'heading', 'subheading')
                state['heading'] = 'Dedication'
                context['active'] = True
            if kind == 'body' and profile == 'douglass' and raw in DOUGLASS_DATELINES:
                # Douglass's letter in the Editor's Preface starts here.
                context['active'] = state.get('heading') == DOUGLASS_PREFACE_LETTER
                exclude('letter dateline', href, position, raw)
                continue
            if kind == 'body' and profile == 'equiano' and upper.startswith('TO THE LORDS SPIRITUAL AND TEMPORAL'):
                reset('chapter', 'chapter_title', 'heading')
                state['heading'] = 'Dedication to the Parliament of Great Britain'
                context['active'] = True
                exclude('dedication address', href, position, raw)
                continue
            if kind == 'body' and profile == 'walker' and context['active'] and upper == 'AN ADDRESS':
                g8_work(state, context, 'garnet_address', 'Henry Highland Garnet')
                context['active'] = False
                context.pop('skip_reason', None)
                context['garnet'] = True
                exclude('Garnet title block', href, position, raw)
                continue
            if kind == 'body' and profile == 'walker' and context.get('garnet'):
                if upper == 'PREFACE.':
                    state['heading'] = 'Preface (1848)'
                    context['active'] = True
                    exclude('structural heading', href, position, raw)
                    continue
                if upper in {'H.H.G.', 'TROY, N.Y., APRIL 15, 1848.', 'BRETHREN AND FELLOW CITIZENS:'}:
                    exclude('salutation' if upper.startswith('BRETHREN') else 'signature/dateline', href, position, raw)
                    continue
            if kind == 'body' and profile == 'walker' and not context['active'] and raw == "WALKER'S" and context.get('skip_reason'):
                context['skip_reason'] = "the Appeal's title page"  # after Garnet's sketch
            if kind == "excluded":
                exclude("navigation/license/formatting", href, position, raw)
                continue
            if (hook := hooks.text_line) is not None and hook(run, kind, element, raw, upper, href, position, last_doc):
                continue
            if kind == "text" and context['active'] and profile == 'tms':
                if upper in {'THE END.', 'THE END'}:
                    context['active'] = False
                exclude('unmarked line (structure note or verse fragment)', href, position, raw)
                continue
            if kind == "text" and profile == 'voltaire' and element.find_parent(class_='caption') is not None:
                exclude('illustration caption', href, position, raw)
                continue
            if kind == "text" and profile == 'voltaire' and element.find_parent(class_='transnote') is not None:
                context['active'] = False  # the transcriber's notes close the volume
                exclude('transcriber note', href, position, raw)
                continue
            if kind == "text" and profile == 'equiano' and raw in EQUIANO_LINES:
                if raw in EQUIANO_PAUSES:
                    context['active'] = False
                    context['skip_reason'] = EQUIANO_PAUSES[raw]
                elif raw == 'VOLUME II':
                    state['volume'] = 'Volume II'
                elif raw == 'MISCELLANEOUS VERSES,':
                    state['heading'] = 'Miscellaneous Verses'  # its "or" and subtitle follow
                    context['verse_title'] = True
                exclude(EQUIANO_LINES[raw], href, position, raw)
                continue
            if kind == "text" and context['active'] and profile == 'james' and not raw.strip('* '):
                exclude('asterisks (break in a quoted poem)', href, position, raw)
                continue
            if kind == 'text' and profile == 'briggs' and raw == '*':
                exclude('omission marker (abridged by the editor)', href, position, raw)
                continue
            if kind == "text":
                if context['active']:
                    raise ValueError(f"Unhandled selected text at {href}:{position}: {raw[:90]}")
                exclude("front matter", href, position, raw)
                continue
            if not raw:
                continue
            # shared: NEW_PROFILES
            if kind == "heading" and new:
                profile_heading(profile, element, state, context, raw)
                if context['active']:
                    pending_headings.append((element, href))
                drop_run_ins()
                exclude("structural heading", href, position, raw)
                continue
            if kind == "heading":
                if profile == 'essay' and upper == 'MY LORD,' and state.get('heading') != 'THE EPISTLE DEDICATORY':
                    reset('chapter', 'chapter_title', 'heading', 'section', 'section_title')
                    state['heading'] = 'THE EPISTLE DEDICATORY'
                    context['active'] = True
                    exclude('dedication address', href, position, raw)
                    continue
                if profile == 'mill' and state.get('heading') == 'DEDICATION':
                    state.pop('heading')
                    context['active'] = False  # Courtney's introduction follows Mill's dedication.
                if profile == 'essay' and state.get('heading') == 'THE EPISTLE DEDICATORY' and upper == 'JOHN LOCKE':
                    exclude('author signature', href, position, raw)
                    continue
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
                continue
            if (hook := hooks.after_heading) is not None and hook(run, kind, element, raw, upper, href, position, last_doc):
                continue
            if profile == 'paine' and element.name == 'pre' and upper in PAINE_PRE_HEADINGS:
                reset('chapter', 'chapter_title', 'part')
                state['part'] = PAINE_PRE_HEADINGS[upper]
                context['active'] = True  # the Lafayette dedication follows an unselected preface
                exclude('structural heading', href, position, raw)
                continue
            if profile == 'paine' and context['active'] and upper in PAINE_END_LINES:
                exclude('end marker', href, position, raw)
                continue
            if profile == 'paine' and context['active'] and upper in {'THOMAS PAINE', 'THOMAS PAINE.'}:
                exclude('author signature', href, position, raw)
                continue
            if profile == 'clarkson' and context['active'] and upper in CLARKSON_SKIP_LINES:
                exclude(CLARKSON_SKIP_LINES[upper], href, position, raw)
                continue
            if profile == 'james' and context['active'] and upper.startswith('HARVARD UNIVERSITY, CAMBRIDGE'):
                exclude('place and date line', href, position, raw)  # under the Preface
                continue
            if profile == 'milton' and element.name == 'pre' and 'EURIPID' in upper:
                exclude('epigraph', href, position, raw)  # Milton's English for Euripides on the title page
                continue
            if profile == 'novanglus' and kind == 'note':
                if referencing_doc(element, href) is not None:
                    if 'NOTE BY THE PUBLISHERS' in upper:
                        exclude('publisher note', href, position, raw)
                    else:
                        notes.append((element, href, position, None))
                else:
                    exclude('unselected note', href, position, raw)
                continue
            # shared: ford_essays, ford_pamphlets (G9)
            if profile in G9_PROFILES and kind == 'note':
                verdict = g9_note(profile, element, source_id, references, href, raw)
                if verdict == 'keep':
                    notes.append((element, href, position, None))
                else:
                    owner = referencing_doc(element, href)
                    exclude(verdict, href, position, raw, owner.metadata if owner is not None else None)
                continue
            if (hook := hooks.before_g8_body) is not None and hook(run, kind, element, raw, upper, href, position, last_doc):
                continue
            if profile == 'federalist' and context['active']:
                if raw.startswith('PUBLIUS '):
                    context['federalist_notes'] = True
                    owner = federalist_markers.get((context['paper'], 1))
                    federalist_note_labels[href, position] = 1
                    notes.append((element, href, position, owner))
                    continue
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
                    continue
            # shared: constitution, bill_of_rights, federalist, novanglus, lapsley, briggs (G8)
            if profile in G8_PROFILES:
                reason = g8_body(profile, element, state, context, raw)
                if reason:
                    exclude(reason, href, position, raw)
                    continue
            # shared: ford_essays, ford_pamphlets (G9)
            if profile in G9_PROFILES:
                reason = g9_body(profile, element, state, context, raw)
                if reason:
                    exclude(reason, href, position, raw)
                    continue
            if not context['active']:
                exclude(context.get('skip_reason') or "unselected front matter/editorial/appendix", href, position, raw)
                continue
            if (hook := hooks.after_inactive) is not None:
                outcome = hook(run, kind, element, raw, upper, href, position, last_doc)
                if outcome is True:
                    continue
                if outcome is not None:
                    element, kind = outcome
            if profile == 'equiano' and kind == 'body':
                if raw in EQUIANO_SIGNATURES:
                    exclude('author signature', href, position, raw)
                    continue
                if context.pop('verse_title', False):
                    if not raw.startswith('Reflections on the State of my mind'):
                        raise ValueError(f'Expected the subtitle of the Miscellaneous Verses: {raw[:60]}')
                    exclude('structural heading', href, position, raw)
                    continue
                if context.pop('await_argument', False):
                    state['chapter_title'] = raw.split('—', 1)[0].rstrip('.')  # the argument stays as text
            if profile == 'walker' and kind == 'body':
                if 'returnTOC' in element.get('class', []):
                    exclude('navigation (transcriber)', href, position, raw)
                    continue
                if context.pop('await_title', False):
                    if 'heading' not in element.get('class', []) or raw.lower() not in WALKER_ARTICLE_TITLES:
                        raise ValueError(f'Expected a Walker article subtitle: {raw[:60]}')
                    state['division_title'] = WALKER_ARTICLE_TITLES[raw.lower()]
                    exclude('structural heading', href, position, raw)
                    continue
                if raw == 'PART II.':
                    exclude('structural heading (quoted hymn)', href, position, raw)
                    continue
            if profile == 'grimke' and kind == 'body' and element.find_parent(class_='blockquot') is None:
                classes = set(element.get('class', []))
                if context.pop('await_dateline', False) and 'right' in classes:
                    state['dateline'] = raw  # where and when the letter was written; metadata only
                    exclude('dateline', href, position, raw)
                    continue
                if 'center' in classes and raw.startswith('Thine') or 'right' in classes and raw.startswith('Sarah M. Grimk'):
                    exclude('letter closing/signature', href, position, raw)
                    continue
            if profile == 'taylor_mill' and kind == 'body':
                if element.find_parent(class_='titlepage') is not None:
                    exclude('title page', href, position, raw)  # "BY MRS. JOHN STUART MILL." and the imprint
                    continue
                if context.get('notes'):
                    notes.append((element, href, position, last_doc))
                    continue
            if profile == 'fuller':
                if kind == 'title':
                    if state['work_id'].endswith(FULLER_WOMAN[0]) and 'heading' not in state and element.find('pre'):
                        element, kind = element.find('pre'), 'body'  # the essay's two epigraph couplets
                    else:
                        if state.get('heading', '').startswith('Appendix'):
                            context['extract'] = True  # "From Lockhart's Spanish ballads." heads Appendix C
                        exclude('caption/subtitle', href, position, raw)
                        continue
                if FULLER_DATELINE_RE.match(raw):
                    exclude('dateline', href, position, raw)
                    continue
                if raw.startswith('[') and raw.endswith('—ED.]'):
                    exclude('editor note', href, position, raw)
                    continue
            if kind == "note_link":
                note_owner = anchor_docs.get(resolve_href(href, element["href"]))
                exclude("note navigation", href, position, raw)
                continue
            if kind == "title":
                state["chapter_title"] = raw
                continue
            if kind == "note":
                notes.append((element, href, position, note_owner or last_doc))
                note_owner = None
                continue
            if upper in {"THE END.", "THE END", "FINIS.", "FINIS", "FOOTNOTES:", "FOOTNOTE:"}:
                exclude("end marker", href, position, raw)
                continue
            if (hook := hooks.before_foot_notes) is not None and hook(run, kind, element, raw, upper, href, position, last_doc):
                continue
            if profile == 'wollstonecraft':
                if raw == 'M. W.' or not raw.replace('*', '').strip():
                    exclude('signature/asterisk rule', href, position, raw)
                    continue
                if WOLLSTONECRAFT_NOTE_RE.match(raw):
                    notes.append((element, href, position, last_doc))
                    continue
            if profile == 'groundwork' and element.name == 'pre' and raw.startswith('*'):
                notes.append((element, href, position, last_doc))
                continue
            # shared: mill, paine
            if profile in ('mill', 'paine') and 'foot' in element.get('class', []):
                notes.append((element, href, position, last_doc))
                continue
            if (hook := hooks.before_section) is not None and hook(run, kind, element, raw, upper, href, position, last_doc):
                continue
            if profile == 'douglass' and kind == 'body':
                if context.pop('occasion', False) and raw in DOUGLASS_OCCASION_TAILS:
                    state['subheading'] = f"{state['subheading']} {raw}"
                    exclude('heading continuation', href, position, raw)
                    continue
                if context.pop('synopsis', False):
                    if 'letter' not in element.get('class', []):
                        raise ValueError(f'Douglass chapter without its synopsis: {href}:{position}')
                    exclude('chapter synopsis', href, position, raw)
                    continue
                if raw in DOUGLASS_SIGNATURES:
                    if state.get('heading') == DOUGLASS_PREFACE_LETTER:
                        context['active'] = False  # the editor closes the preface
                    exclude('author signature', href, position, raw)
                    continue
                if state.get('division') == 'Appendix' and raw.startswith('[') and raw.endswith(']'):
                    exclude('editor note', href, position, raw)  # "[After an eloquent ... exposition ...]"
                    continue
                if context.get('notes_area'):
                    if 'foot' in element.get('class', []):
                        if not (printed := re.match(r'\d+', raw)):
                            raise ValueError(f'Douglass note without its printed number at {href}:{position}: {raw[:60]}')
                        context['open_note'] = number = int(printed[0])
                        if number in DOUGLASS_EXCLUDED_NOTES:
                            exclude(DOUGLASS_EXCLUDED_NOTES[number], href, position, raw)
                        else:
                            notes.append((element, href, position, None))  # owned through its backlink
                        continue
                    if context.get('open_note') == 8:
                        # Note 8 copies Thomas Auld's bill of sale and Hugh Auld's deed of manumission.
                        exclude('quoted legal documents (Thomas and Hugh Auld)', href, position, raw)
                        continue
                    raise ValueError(f'Unexpected paragraph among Douglass notes: {href}:{position}')
            if profile == 'paine' and PAINE_EDITOR_TAIL_RE.search(raw) and '[' not in raw:
                exclude('editor note', href, position, raw)  # the tail of a note opened earlier
                continue
            if profile == 'spinoza' and context.get('endnotes'):
                if number := SPINOZA_NOTE_RE.match(raw):
                    owner = spinoza_markers.get(int(number[1]))  # None leaves the note unresolved: loud
                    notes.append((element, href, position, owner))
                    run.spinoza_last_note_owner = owner
                elif re.match(r'^\((?:\d+:)?\d+\)', raw) and run.spinoza_last_note_owner is not None:
                    notes.append((element, href, position, run.spinoza_last_note_owner))  # a note's next paragraph
                else:
                    exclude('endnote area label', href, position, raw)
                continue
            if profile == 'hume' and source_id == 'pg4320' and (run.hume_note_open or HUME_NOTE_OPEN.match(raw)):
                notes.append((element, href, position, last_doc))
                run.hume_note_open = not raw.rstrip().endswith((']', '].'))
                continue
            if profile == 'critique' and element.name == 'p':
                if section_mark := re.fullmatch(r'§\s*(\d+)\.?', raw):
                    set_critique_section(state, int(section_mark[1]))
                    continue
                if is_run_in(element, raw):
                    run_ins.append((element, href, position))
                    continue
            if profile == 'hume' and (number := element.select_one('.mnum')):
                if not (digits := re.search(r'\d+', number.get_text())):
                    raise ValueError(f'Hume section marker without a number at {href}:{position}: {raw[:60]}')
                state['section'] = int(digits[0])
            if (profile == 'burke' and state['work'] == BURKE_WORKS['SUBSTANCE_OF_THE_SPEECH']
                    and upper.startswith(BURKE_OTHER_SPEAKERS)):
                exclude('editor/other speaker', href, position, raw)
                continue
            if profile == 'clifford' and (run_in := next((t for t in CLIFFORD_RUN_INS if raw.startswith(t + '.—')), None)):
                state['part'] = run_in  # the paragraph keeps its printed run-in title
            # shared: NEW_PROFILES
            section = None if new else SECTION_RE.match(raw)
            if (hook := hooks.section_line) is not None and hook(run, kind, element, raw, upper, href, position, last_doc):
                continue
            essay_section = re.match(r'^(\d+)\.(?:\s+(.*))?$', raw) if profile == 'essay' else None
            if essay_section and int(essay_section[1]) > state.get('section', 0):
                state['section'] = int(essay_section[1])
                state.pop('section_title', None)
                if len(raw) < 200:
                    if essay_section[2]:
                        state['section_title'] = essay_section[2]
                    exclude('section heading', href, position, raw)
                    continue
            if section:
                state["section"] = int(section.group(1))
            text = selected_text(element, profile)
            if not text:
                exclude("empty/navigation block", href, position, raw)
                continue
            if run_ins:
                text = ' '.join([selected_text(e, profile) for e, _, _ in run_ins] + [text])
            # A work restarts paragraph numbering even when its labels repeat the previous work's.
            label_path = (*(state.get(k) for k in LOCATOR_FORMATS), state['work_id'])
            # shared: NEW_PROFILES
            if new and label_path != last_label_path:
                paragraph = 0
            last_label_path = label_path
            paragraph += 1
            meta = dict(state, paragraph=paragraph)
            meta["locator"] = locator(meta, paragraph)
            if note := attribution_locator_note(profile, state):
                meta['locator'] = meta['locator'].replace(state['division'], f"{state['division']} ({note})", 1)
            if voice := block_voice(profile, element, state, text, context):
                meta["voice"] = voice
                meta["locator"] = VOICE_PREFIXES[voice] + meta["locator"]
            doc = make_doc(element, text, href, position, meta, content_type(element, profile))
            documents.append(doc)
            last_doc = doc
            if (hook := hooks.after_doc) is not None:
                hook(run, raw, doc)
            if profile == 'federalist':
                for marker in re.findall(r'\((\d{1,2})\)', raw):
                    key = context['paper'], int(marker)
                    if key in federalist_markers:
                        raise ValueError(f'Duplicate Federalist note marker: {key}')
                    federalist_markers[key] = doc
            if profile == 'spinoza':
                for marker in SPINOZA_MARKER_RE.findall(raw):
                    spinoza_markers.setdefault(int(marker), doc)
                for marker, number in SPINOZA_BARE_MARKERS.items():
                    if marker in raw:
                        spinoza_markers.setdefault(number, doc)
            register(element, href, doc)
            for pending, pending_href, *_ in pending_headings + run_ins:
                register(pending, pending_href, doc)
            pending_headings.clear()
            run_ins.clear()
    drop_run_ins()

    while notes:
        pending = []
        previous_owner = None
        for element, href, position, preceding in notes:
            ids = anchor_ids(element)
            # shared: EXCLUDED_NOTES (burke, critique, rousseau, beccaria, voltaire, clifford)
            if profile in EXCLUDED_NOTES:
                reason, excluded_ids = EXCLUDED_NOTES[profile]
                if excluded_ids.intersection(ids):
                    exclude(reason, href, position, element.get_text(" "))
                    previous_owner = None  # its unnumbered next paragraph must not join the note before it
                    continue
            owner = referencing_doc(element, href)
            if owner is None:
                owner = next((anchor_docs[t] for a in element.find_all("a", href=True)
                              if (t := resolve_href(href, a["href"])) in anchor_docs), None)
            # shared: wollstonecraft, groundwork, spinoza, federalist
            if owner is None and ("note" in element.get("class", []) or profile in {"wollstonecraft", "groundwork", "spinoza", "federalist"}):
                owner = preceding
            if (hook := hooks.note_fallback_owner) is not None:
                owner = hook(run, element, owner, preceding)
            if owner is None and profile == 'hume' and source_id == 'pg4320':
                owner = preceding
            # shared: mill, paine
            if (owner is None and profile in ('mill', 'paine') and 'foot' in element.get('class', [])
                    and element.find('a', href=True) is None):
                owner = previous_owner  # an unnumbered paragraph continues the note before it
            # shared: clifford, james
            if (owner is None and profile in ('clifford', 'james') and 'footnote' in element.get('class', [])
                    and element.find('a', href=True) is None and not ids):
                owner = previous_owner  # a note's second paragraph carries no number or link
            previous_owner = owner
            if owner is None:
                pending.append((element, href, position, preceding))
                continue
            text = note_text(element, profile, source_id)
            if not text:
                raise ValueError(f"Empty selected note: {href}:{position}")
            meta = {k: v for k, v in owner.metadata.items() if k not in BLOCK_ONLY_METADATA}
            label = note_label(element, href, position, ids)
            owner_locator = owner.metadata['locator'].removeprefix(VOICE_PREFIXES.get(owner.metadata.get('voice'), ''))
            meta.update(locator=f"Note {label} to {owner_locator}",
                        reference_block_id=owner.metadata["block_id"])
            if (hook := hooks.note_meta) is not None:
                hook(run, element, meta)
            if is_wollstonecraft_verse(profile, element):
                meta['literary_form'] = 'verse'
            doc = make_doc(element, text, href, position, meta, "note")
            documents.append(doc)
            register(element, href, doc)
        if len(pending) == len(notes):
            raise ValueError(f"Unresolved selected notes: {[(h, p) for _, h, p, _ in pending]}")
        notes = pending

    # shared: ford_essays, ford_pamphlets (G9)
    if profile in G9_PROFILES:
        for doc in documents:
            unit = doc.metadata['work_id'], doc.metadata.get('division')
            if dates := context.get('g9_datelines', {}).get(unit):
                doc.metadata['dateline'] = '; '.join(dates)
            if apparatus := context.get('g9_apparatus', {}).get(unit):
                doc.metadata['printed_apparatus'] = json.dumps(apparatus, ensure_ascii=False, sort_keys=True)

    if not documents:
        raise ValueError(f"No selected body text extracted from {path}")
    if source_id in EXPECTED_PAIRS:
        pairs = {(d.metadata['work_id'].split(':', 1)[1], d.metadata['author']) for d in documents}
        if pairs != EXPECTED_PAIRS[source_id]:
            raise ValueError(f'Missing or undeclared work/author pairs for {source_id}: '
                             f'{sorted(pairs ^ EXPECTED_PAIRS[source_id], key=repr)}')
    if (hook := hooks.finish) is not None:
        hook(run)
    if profile == 'federalist' and context.get('papers') != set(range(1, 86)):
        raise ValueError('Federalist coverage is not exactly Nos. 1-85')
    if profile == 'novanglus' and context.get('letters') != {'novanglus': 12, 'massachusettensis': 17}:
        raise ValueError(f'Unexpected letter coverage: {context.get("letters")}')
    if report is not None:
        report.update(source_id=source_id, profile=profile, blocks=len(documents),
                      works=sorted({d.metadata['work'] for d in documents}),
                      exclusions=dict(Counter(loc["reason"] for loc in locations)),
                      excluded_locations=locations)
    return documents
