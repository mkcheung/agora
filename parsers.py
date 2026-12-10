"""Spine-ordered EPUB extraction with small profiles for the current corpus."""

import hashlib
import posixpath
import re
import textwrap
from collections import Counter
from copy import copy
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup, NavigableString, Tag
from bs4.element import PreformattedString
from ebooklib import epub
from langchain_core.documents import Document

PARSER_VERSION = "7"
ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
CHAPTER_RE = re.compile(r"^CHAPTER\.?\s+([IVXLCDM]+|\d+)\b\.?\s*(.*)$", re.IGNORECASE)
DIVISION_RE = re.compile(r"^(BOOK|PART)\s+([IVXLCDM]+|\d+)\b\.?\s*(.*)$", re.IGNORECASE)
SECTION_RE = re.compile(r"^Sec(?:t)?[.,]\s*(\d+)\.", re.IGNORECASE)
PROFILES = {"pg7370": "treatise", "pg10615": "essay", "pg3207": "hobbes",
            "pg11224": "mill", "pg27083": "mill", "pg34901": "mill",
            "pg15679": "burke", "pg3300": "smith", "pg3420": "wollstonecraft",
            "pg4280": "critique", "pg5682": "groundwork", "pg9662": "hume",
            "pg10616": "essay", "pg4320": "hume", "pg5669": "mill",
            "pg989": "spinoza", "pg990": "spinoza", "pg991": "spinoza", "pg992": "spinoza",
            "pg46333": "rousseau", "pg49726": "voltaire", "pg3742": "paine", "pg3743": "paine",
            "pg67363": "tms", "pg58700": "beccaria"}
# Legacy profiles share one heading/text path; new profiles use profile_heading/new_text.
LEGACY_PROFILES = {"treatise", "essay", "hobbes", "mill", "burke"}
NEW_PROFILES = {"smith", "wollstonecraft", "critique", "groundwork", "hume",
                "spinoza", "rousseau", "voltaire", "paine", "tms", "beccaria"}
TITLE_OVERRIDES = {"pg3420": "A Vindication of the Rights of Woman",
                   # Spinoza's treatise ships as four Gutenberg files; they form one work.
                   "pg989": "A Theologico-Political Treatise", "pg990": "A Theologico-Political Treatise",
                   "pg991": "A Theologico-Political Treatise", "pg992": "A Theologico-Political Treatise",
                   "pg49726": "A Treatise on Toleration", "pg3742": "Rights of Man",
                   "pg3743": "The Age of Reason",
                   # Gutenberg's only copy is the 1777 Dublin printing: the pre-1790 text, whose
                   # Part VI is the 1790 edition's Part VII. The title keeps citations honest (no parentheses:
                   # the classifier copies titles exactly and reads parentheses as other names).
                   "pg67363": "The Theory of Moral Sentiments, 1777 Text",
                   "pg58700": "On Crimes and Punishments"}
# pg58700's dc:creator is the translator-commentator (Farrer); only Beccaria's text is selected.
AUTHOR_OVERRIDES = {"pg58700": "Cesare Beccaria"}
# Volunteer sentence numbers "(12)" / "(16:31)" open a sentence; Elwes' own "(1)," enumerations do not.
SPINOZA_NUMBER_RE = re.compile(r"(?<!\w)\((?:\d+:)?\d+\)\s*(?=[A-Z0-9\"“‘'(\[])")
SPINOZA_MARKER_RE = re.compile(r"\s*\[Endnote (\d+)\]")
SPINOZA_NOTE_RE = re.compile(r"^\[?Endnote (\d+)\]?\.?\s*")  # "[Endnote 32]" has no period
# Three endnotes are marked in the body only by a bare "(N)"; found by hand in pg989/pg990.
SPINOZA_BARE_MARKERS = {"constancy(3)": 3, "self-evident (6)": 6, "writings (17)": 17}
# Volunteer section markers "[16:1]" (pg992) are not Spinoza's text either.
SPINOZA_SECTION_RE = re.compile(r"\s*\[\d+:\w+\]")
# Conway's 1896 notes sit inline in square brackets, signed "—Editor." (Paine's own are signed
# "—Author." and stay); the redactor also left one bracketed remark.
PAINE_EDITOR_NOTE_RE = re.compile(r"\s*\[(?:Here Mr\. Paine includes[^\[\]]*|[^\[\]]*—\s*Editor\.(?:\s*\(Conway\))?)\]")
PAINE_EDITOR_TAIL_RE = re.compile(r"—\s*Editor\.(?:\s*\(Conway\))?\]$")
# Rights of Man prints these section titles as <pre> blocks rather than headings.
PAINE_PRE_HEADINGS = {"DECLARATION OF THE RIGHTS OF MAN AND OF CITIZENS BY THE NATIONAL ASSEMBLY OF FRANCE":
                          "Declaration of the Rights of Man and of Citizens",  # quoted by Paine, not his words
                      "MISCELLANEOUS CHAPTER": "Miscellaneous Chapter", "CONCLUSION": "Conclusion",
                      "TO M. DE LA FAYETTE": "Dedication to M. de la Fayette"}
PAINE_END_LINES = {"END OF PART I.", "-END OF PART II.-", "END OF PART II"}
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
# The Essay ships as two Gutenberg volumes that share the essay profile.
ESSAY_VOLUMES = {"pg10615": "Volume 1", "pg10616": "Volume 2"}
# pg5669 endnotes read "N () [ text ]" once the return link is stripped; a note may
# run over several p.foot paragraphs, and only the last one closes the bracket.
MILL_ENDNOTE_OPEN = re.compile(r"^\d+\s*\(\)\s*\[\s*")
# pg4320 prints Hume's longer notes as standalone blocks between paragraphs, usually
# <pre>[Footnote: ...]</pre>, once as a <p>[FOOTNOTE: ...] and once misspelled
# "[Footenote:". One note runs on through two <p>s and closes with "]".
HUME_NOTE_OPEN = re.compile(r"^\[\s*Foot(?:e)?note\b[^:]*:\s*", re.IGNORECASE)
# Page numbers, note anchors and note backlinks are navigation, not prose.
NOISE_SELECTOR = ".x-ebookmaker-pageno, .pagenum, .fnanchor, .fnref, .label, .mnumtag"
NAV_LINK_PREFIXES = ("fnanchor", "ref_", "footnote", "linknote-", "linknoteref-")
NOTE_LINK_PREFIXES = ("fnanchor", "ref_")
# Locator components in order, with how each one is printed.
LOCATOR_FORMATS = {"division": "{}", "volume": "{}", "book": "{}", "part": "{}",
                   "chapter": "Chapter {}", "heading": "{}", "section": "§{}"}
# Owner metadata that describes the owner block itself, so a note must not inherit it.
BLOCK_ONLY_METADATA = {"block_id", "source_href", "source_block", "source_anchor",
                       "content_type", "literary_form"}
BURKE_WORKS = {
    "NABOB_OF_ARCOTS_PRIVATE_DEBTS": "Speech on the Nabob of Arcot's Debts",
    "SUBSTANCE_OF_THE_SPEECH": "Substance of Speech on the Army Estimates",
    "REFLECTIONS": "Reflections on the Revolution in France",
}
# These notes explicitly identify a transcriber or discuss Burke in the third
# person ("Mr. Burke probably had in his mind..."); they are not his prose.
BURKE_EDITORIAL_NOTES = {"Footnote_24_24", "Footnote_75_75"}
BURKE_OTHER_SPEAKERS = (
    "MR. BURKE'S SPEECH ON THE REPORT OF THE ARMY ESTIMATES",
    "MR. FOX THEN ROSE", "MR. SHERIDAN THEN ROSE",
    "N.B. AS TO THE PARTICULAR GENTLEMEN", "MR. PITT CONCLUDED THE DEBATE",
)
# Explicitly translator glosses / bibliographic identifications, not Kant's prose.
CRITIQUE_TRANSLATOR_NOTES = {"linknote-28", "linknote-29", "linknote-30", "linknote-31",
                             "linknote-33", "linknote-70"}
EXCLUDED_NOTES = {"burke": ("editorial/transcriber note", BURKE_EDITORIAL_NOTES),
                  "critique": ("translator note", CRITIQUE_TRANSLATOR_NOTES),
                  # Cole's English for Rousseau's Ovid epigraph (the epigraph is not selected).
                  "rousseau": ("translator note", {"Footnote_1_49"}),
                  # Farrer's textual note on chapter 30 ("In the original manuscript ...").
                  "beccaria": ("editor note", {"Footnote_67"}),
                  # Translator/1901 editor notes, not Voltaire's: fn05 explains Paris customs "for the
                  # English reader", fn14/fn29 update the facts, fn51 corrects "the author".
                  "voltaire": ("editor note", {"fn05", "fn14", "fn29", "fn51"})}
WOLLSTONECRAFT_VERSE = {"id00116", "id00119", "id00142", "id00177", "id00255",
                        "id00267", "id00391", "id00519", "id00814", "id00531"}
WOLLSTONECRAFT_NOTE_RE = re.compile(r"^\(\*?Footnote\.\s*")


def clean(text: str) -> str:
    return " ".join(text.split())


def clean_lines(text: str) -> str:
    """Normalise whitespace within each line and drop blank lines."""
    return "\n".join(line for line in map(clean, text.splitlines()) if line)


def href_fragment(href: str) -> str:
    return urlsplit(href).fragment.lower()


def anchor_ids(element: Tag) -> list[str]:
    """IDs on the element and its descendants, outermost first."""
    return [a["id"] for a in [element, *element.find_all(id=True)] if a.get("id")]


def is_verse(element: Tag) -> bool:
    return "poem" in element.get("class", []) or element.select_one(".poem") is not None


def is_wollstonecraft_verse(profile: str, element: Tag) -> bool:
    return profile == "wollstonecraft" and element.get("id") in WOLLSTONECRAFT_VERSE


def strip_navigation(node: Tag) -> Tag:
    """Remove page numbers and note anchors/backlinks from ``node`` in place."""
    for noise in node.select(NOISE_SELECTOR):
        noise.decompose()
    for link in node.find_all("a", href=True):
        if href_fragment(link["href"]).startswith(NAV_LINK_PREFIXES):
            link.decompose()
    return node


def roman_to_int(numeral: str) -> int:
    if numeral.isdigit():
        return int(numeral)
    numeral = numeral.upper()
    return sum(-ROMAN[a] if ROMAN.get(b, 0) > ROMAN[a] else ROMAN[a]
               for a, b in zip(numeral, numeral[1:] + " "))


def table_text(table: Tag) -> str:
    """Label each data row so table chunks retain the column meanings."""
    rows = [[clean(c.get_text(" ")) for c in row.find_all(["td", "th"], recursive=False)]
            for row in table.find_all("tr")]
    if not rows:
        raise ValueError("Selected table has no rows")
    if any(int(c.get("colspan", 1)) != 1 or int(c.get("rowspan", 1)) != 1
           for c in table.find_all(["td", "th"])):
        raise ValueError("Selected table needs an explicit spanning-cell profile")
    if all(len(row) == 1 for row in rows):
        return "\n".join(row[0] for row in rows if row[0])
    headers = rows[0]
    if any(len(row) != len(headers) for row in rows):
        raise ValueError("Selected table has inconsistent column counts")
    return "\n".join(" | ".join(f"{headers[i] or 'Item'}: {value}"
                               for i, value in enumerate(row))
                     for row in rows[1:] if any(row))


def block_text(element: Tag) -> str:
    element = strip_navigation(copy(element))
    if element.name == "table":
        return table_text(element)
    if element.name == "pre":
        return preserved_lines(element)
    tables = element.find_all("table")
    for table in tables:
        table.replace_with("\n" + table_text(table) + "\n")
    verse = is_verse(element)
    if verse:
        for br in element.find_all("br"):
            br.replace_with("\n")
    if verse or tables:
        return clean_lines(element.get_text())
    return inline_text(element)


def is_body(child: Tag, classes: set[str]) -> bool:
    if child.name in {"p", "pre", "table"} or "poem" in classes:
        return True
    if child.name == "div":
        return "pre" in classes
    return child.name == "li" and not child.find(["p", "table", "ul", "ol"])


def blocks(node: Tag):
    """Yield atomic blocks once, including non-paragraph verse and notes."""
    for child in node.children:
        if isinstance(child, PreformattedString):
            continue  # comments, CDATA and processing instructions are not text
        if isinstance(child, NavigableString):
            if clean(str(child)):
                yield "text", child
            continue
        classes = set(child.get("class", []))
        if child.name in {"script", "style", "nav", "header", "footer", "svg"} or classes & {
            "pg-boilerplate", "x-ebookmaker-cover", "x-ebookmaker-pageno", "pagenum"
        }:
            yield "excluded", child
        elif classes & {"footnote", "note"}:
            yield "note", child
        elif child.name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            yield "heading", child
        elif "xhtml_center" in classes:
            yield "title", child
        elif child.name == "a" and child.get("href") and href_fragment(child["href"]).startswith(NOTE_LINK_PREFIXES):
            yield "note_link", child
        elif is_body(child, classes):
            yield "body", child
        elif child.name in {"img", "hr", "br"}:
            yield "excluded", child
        else:
            yield from blocks(child)


def resolve_href(href: str, target: str) -> str | None:
    parsed = urlsplit(target)
    if parsed.scheme or not parsed.fragment:
        return None
    path = posixpath.normpath(posixpath.join(posixpath.dirname(href), unquote(parsed.path))) if parsed.path else href
    return path + "#" + unquote(parsed.fragment)


def inline_text(element, preserve_lines=False):
    """Keep inline words intact; separate only actual line/block boundaries."""
    node = strip_navigation(copy(element))
    for br in node.find_all('br'):
        br.replace_with('\n')
    for tag in node.find_all(['p', 'div', 'li']):
        tag.insert_before('\n')
        tag.insert_after('\n')
    return clean_lines(node.get_text()) if preserve_lines else clean(node.get_text())


def preserved_lines(element):
    if element.name == 'div' and element.find(True):
        raise ValueError('Selected div.pre contains markup')
    node = strip_navigation(copy(element))
    return '\n'.join(line.rstrip() for line in textwrap.dedent(node.get_text()).splitlines()).strip('\n')


def new_text(element, profile):
    if element.name == 'table':
        return block_text(element)
    if element.name == 'pre' and profile in ('critique', 'paine') or 'pre' in element.get('class', []):
        return preserved_lines(element)
    if is_verse(element):
        return block_text(element)
    text = inline_text(element, preserve_lines=is_wollstonecraft_verse(profile, element))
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
    return text


def roman_label(number):
    result = ''
    for value, label in ((1000, 'M'), (900, 'CM'), (500, 'D'), (400, 'CD'), (100, 'C'),
                         (90, 'XC'), (50, 'L'), (40, 'XL'), (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')):
        while number >= value:
            result += label
            number -= value
    return result


def set_chapter(state, match):
    """Record a CHAPTER_RE match; a heading without a printed title keeps none."""
    state['chapter'] = roman_to_int(match[1])
    state.pop('chapter_title', None)
    if match[2]:
        state['chapter_title'] = match[2]


def set_critique_section(state, number):
    """A § number replaces a 'Section N' heading as the finer locator."""
    state['section'] = number
    if state.get('heading', '').startswith('Section '):
        state.pop('heading')


def profile_heading(profile, element, state, context):
    """Interpret only the printed structures supported by each source edition."""
    text = inline_text(element)
    upper = text.upper()
    def clear(*keys):
        for key in keys:
            state.pop(key, None)
    def division(label=None):
        clear('division', 'division_title', 'book', 'part', 'chapter', 'chapter_title',
              'heading', 'section', 'subheading')
        if label:
            state['division'] = label
        context['base'] = None
        context['active'] = True
    if profile == 'voltaire':
        text = text.replace('\u00ad', '')
        upper = text.upper()
    chapter = CHAPTER_RE.match(text)
    if profile == 'spinoza':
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
        elif upper in {'FOREWORD', 'PREFACE', 'DEDICATION'} and 'work_id' in state and state['work_id'] != state['source_id'] + ':main':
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
        elif state.get('heading') == 'Dedication' and element.name == 'h5' or upper.startswith(('A VINDICATION OF THE RIGHTS OF WOMAN', 'VINDICATION OF THE RIGHTS OF WOMAN')):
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


def is_run_in(element, raw):
    classes = set(element.get('class', []))
    return element.name == 'p' and not classes & {'poem', 'letter', 'noindent', 'footnote'} and (
        'center' in classes or raw.isupper() and len(raw.split()) <= 12)


def selected_text(element, profile):
    return new_text(element, profile) if profile in NEW_PROFILES else block_text(element)


def content_type(element, profile):
    if is_verse(element) or is_wollstonecraft_verse(profile, element):
        return "verse"
    if (element.name == "table" or "pre" in element.get("class", [])
            or element.name == "pre" and profile in {"critique", "hobbes", "paine"}):
        return "table"
    return "prose"


def locator(meta, paragraph):
    labels = [fmt.format(meta[key]) for key, fmt in LOCATOR_FORMATS.items() if key in meta]
    return ", ".join(labels + [f"paragraph {paragraph} (edition-specific)"])


MONTESQUIEU_AUTHOR = "Charles Louis de Secondat, Baron de Montesquieu"
MONTESQUIEU_TITLE = "The Spirit of Laws"
OLL_EDITIONS = {
    "montesquieu-complete-works-vol-1-the-spirit-of-laws": ("oll837", 1, "Montesquieu_0171-01.html", 1, 19),
    "montesquieu-complete-works-vol-2-the-spirit-of-laws": ("oll838", 2, "Montesquieu_0171-02.html", 20, 31),
}
OLL_BOOK_RE = re.compile(r"^BOOK\s+([IVXLCDM]+)\s*\.?\s*:?\s*(.*)$")
OLL_CHAPTER_RE = re.compile(r"^CHAP\.?\s+([IVXLCDM]+)\s*\.?\s*:?\s*(.*)$")


def _parse_montesquieu(book, edition, report):
    """Read the audited OLL edition without changing Gutenberg traversal or cleanup."""
    source_id, volume, href, first_book, last_book = edition
    creators = book.get_metadata("DC", "creator")
    if len(creators) != 1 or clean(creators[0][0]) != MONTESQUIEU_AUTHOR:
        raise ValueError("Unexpected Montesquieu edition author")
    if [clean(v) for v, _ in book.get_metadata("DC", "publisher")] != ["oll.libertyfund.org"]:
        raise ValueError("Unexpected Montesquieu edition publisher")
    pages = [book.get_item_with_id(ident) for ident, linear in book.spine if linear != "no"]
    bodies = [item for item in pages if item is not None and item.file_name == href]
    if len(bodies) != 1:
        raise ValueError("Expected exactly one registered OLL body in the reading spine")
    soup = BeautifulSoup(bodies[0].get_content(), "html.parser")
    positions = {id(node): n for n, node in enumerate(soup.descendants, 1)}
    documents, owners, exclusions = [], {}, []
    base = {"author": MONTESQUIEU_AUTHOR, "work": MONTESQUIEU_TITLE,
            "source_id": source_id, "work_id": source_id + ":main", "volume": f"Volume {volume}"}

    def excluded(reason, element):
        exclusions.append({"reason": reason, "source_href": href,
                           "source_block": positions[id(element)], "preview": clean(element.get_text())[:100]})

    def blocks_in(node, headings=False):
        # Yield each visible block once; poems retain their line breaks and attribution closers.
        for child in node.children:
            if isinstance(child, NavigableString):
                if clean(str(child)):
                    yield child
                continue
            classes = set(child.get("class", []))
            if child.name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
                if headings:
                    yield child
                continue
            if classes & {"pb", "trailer"} or {"type-footnote", "note"} <= classes:
                continue
            if child.name == "a" and ("footnote-link" in classes or child.get("href", "").endswith("_ref")):
                continue
            if child.name in {"p", "table"} or "bibl" in classes or child.name == "ul" and "poem" in classes:
                yield child
            else:
                yield from blocks_in(child, headings)

    def text_of(element):
        if isinstance(element, NavigableString):
            return clean(str(element))
        node = copy(element)
        for noise in node.select(".pb, a.footnote-link, a[href$='_ref']"):
            noise.decompose()
        if node.name == "ul" and "poem" in node.get("class", []):
            lines = []
            for line in node.find_all("li"):
                own = copy(line)
                for nested in own.find_all("ul"):
                    nested.decompose()
                if text := clean(own.get_text()):
                    lines.append(text)
            return "\n".join(lines)
        if node.name == "table":
            return table_text(node)
        # Inline markup must not introduce spaces into a word or before punctuation.
        return clean(node.get_text())

    def make_doc(element, text, meta, kind):
        position = positions[id(element)]
        identity = f"{meta['work_id']}:{href}:{position}"
        metadata = dict(meta, block_id=meta["work_id"] + ":" + hashlib.sha256(identity.encode()).hexdigest()[:20],
                        source_href=href, source_block=position, content_type=kind)
        if isinstance(element, Tag) and element.get("id"):
            metadata["source_anchor"] = element["id"]
        doc = Document(page_content=text, metadata=metadata)
        if isinstance(element, Tag):
            for link in element.select("a.footnote-link[href]"):
                target = href_fragment(link["href"])
                if target in owners:
                    raise ValueError(f"Repeated selected OLL note reference: {target}")
                owners[target] = doc
        return doc

    prefaces = soup.select(".type-preface") if volume == 1 else []
    if volume == 1 and len(prefaces) != 1:
        raise ValueError("Expected exactly one Montesquieu preface")
    chapters = soup.select(".type-chapter")
    if len(chapters) != (317 if volume == 1 else 287):
        raise ValueError("Unexpected OLL chapter coverage")
    parts = [part for part in soup.select(".type-part") if any(
        clean(h.get_text()) == "THE SPIRIT OF LAWS." for h in part.find_all("h2", recursive=False))]
    if len(parts) != 1:
        raise ValueError("Expected exactly one OLL work body")
    coverage = {}
    for root in [*prefaces, *parts]:
        meta = dict(base)
        if any(root is preface for preface in prefaces):
            meta["heading"] = "PREFACE"
        paragraph = 0
        for element in blocks_in(root, headings=True):
            if isinstance(element, Tag) and element.name.startswith("h"):
                heading = clean(element.get_text())
                if book_heading := OLL_BOOK_RE.fullmatch(heading):
                    meta = dict(base, book="Book " + book_heading[1])
                    paragraph = 0
                elif chapter := OLL_CHAPTER_RE.fullmatch(heading):
                    if "book" not in meta:
                        raise ValueError("OLL chapter without book")
                    number = roman_to_int(meta["book"].split()[1])
                    chapter_number = roman_to_int(chapter[1])
                    coverage.setdefault(number, []).append(chapter_number)
                    meta.pop("chapter_title", None)
                    meta.update(chapter=chapter_number)
                    if chapter[2].strip():
                        meta["chapter_title"] = chapter[2].strip()
                    paragraph = 0
                elif heading not in {"PREFACE.", "THE SPIRIT OF LAWS."}:
                    raise ValueError(f"Unrecognized selected OLL heading: {heading}")
                continue
            text = text_of(element)
            if not text:
                raise ValueError("Empty selected OLL block")
            paragraph += 1
            metadata = dict(meta, paragraph=paragraph)
            metadata["locator"] = locator(metadata, paragraph)
            kind = "verse" if isinstance(element, Tag) and "poem" in element.get("class", []) else "prose"
            if kind == "verse" and "chapter" not in metadata and "heading" not in metadata:
                metadata.update(heading="EPIGRAPH", division_title="Epigraph")
            if isinstance(element, Tag) and element.name == "table":
                kind = "table"
            documents.append(make_doc(element, text, metadata, kind))
    if sorted(coverage) != list(range(first_book, last_book + 1)) or any(
            values != list(range(1, len(values) + 1)) for values in coverage.values()):
        raise ValueError("Missing, repeated or unordered OLL book/chapter")

    pending = list(soup.select("div.type-footnote.note"))
    expected_notes = 707 if volume == 1 else 1335
    if len(pending) != expected_notes:
        raise ValueError("Unexpected OLL note coverage")
    excluded_ids = ({f"lf0171-01_footnote_nt_{n:03}" for n in range(1, 5)} if volume == 1
                    else {"lf0171-02_footnote_nt_1335"})
    uncertain = {"lf0171-01_footnote_nt_150", "lf0171-01_footnote_nt_484", "lf0171-01_footnote_nt_651"}
    selected_notes = []
    for note in pending:
        if note.get("id") in excluded_ids:
            excluded("other author/editor note", note)
        else:
            selected_notes.append(note)
    pending = selected_notes
    while pending:
        unresolved = []
        for note in pending:
            owner = owners.get(note.get("id"))
            if owner is None:
                unresolved.append(note)
                continue
            parts = [text_of(part) for part in blocks_in(note)]
            text = "\n".join(part for part in parts if part)
            if not text:
                raise ValueError("Empty selected OLL note")
            meta = {k: v for k, v in owner.metadata.items() if k not in BLOCK_ONLY_METADATA}
            meta.update(reference_block_id=owner.metadata["block_id"],
                        locator=f"Note {note['id']} to {owner.metadata['locator']}")
            if note["id"] in uncertain:
                meta["textual_uncertainty"] = True
            if note.select_one(".poem") is not None:
                meta["literary_form"] = "verse"
            documents.append(make_doc(note, text, meta, "note"))
        if len(unresolved) == len(pending):
            raise ValueError(f"Unresolved selected OLL notes: {[note.get('id') for note in unresolved]}")
        pending = unresolved
    for element in soup.select(".type-toc, .pb, .trailer"):
        excluded("navigation/pagination/end marker", element)
    eulogium = soup.find(id="lf0171-01_head_001")
    if eulogium is not None:
        excluded("D'Alembert eulogium", eulogium.parent)
    if report is not None:
        report.update(source_id=source_id, profile="montesquieu", blocks=len(documents),
                      works=[MONTESQUIEU_TITLE], chapter_counts=coverage,
                      exclusions=dict(Counter(loc["reason"] for loc in exclusions)), excluded_locations=exclusions)
    return documents


def gutenberg_id(identifiers, path):
    """The first Gutenberg number in any dc:identifier, else in the file name."""
    for value in [value for value, _ in identifiers] or [str(path)]:
        if match := re.search(r"(?:gutenberg\.org/(?:ebooks/)?|pg)(\d+)", value):
            return "pg" + match[1]
    raise ValueError(f"No stable Gutenberg source identifier: {path}")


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
    creators, titles = book.get_metadata("DC", "creator"), book.get_metadata("DC", "title")
    if not creators or not titles:
        raise ValueError(f"Missing author/work metadata: {path}")
    author, collection = clean(creators[0][0]), TITLE_OVERRIDES.get(source_id, clean(titles[0][0]))
    author = AUTHOR_OVERRIDES.get(source_id, author)
    new = profile in NEW_PROFILES
    context = {"active": False, "base": None}
    pending_headings, run_ins = [], []
    last_label_path = None
    documents, notes = [], []
    anchor_docs, references = {}, {}
    locations = []
    state = {"author": author, "work": collection, "source_id": source_id,
             "work_id": source_id + ":main"}
    if profile == "essay":
        state["volume"] = ESSAY_VOLUMES[source_id]
    if profile == "burke":
        state.update(collection=collection, volume="Volume III")
    active, paragraph = False, 0
    last_doc = None
    note_owner = None
    hume_note_open = False
    spinoza_markers, spinoza_last_note_owner = {}, None

    def exclude(reason, href, position, text):
        locations.append({"reason": reason, "source_href": href,
                          "source_block": position, "preview": clean(text)[:100]})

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
        meta = dict(metadata)
        identity = f"{meta['work_id']}:{href}:{position}"
        meta.update(block_id=meta["work_id"] + ":" + hashlib.sha256(identity.encode()).hexdigest()[:20],
                    source_href=href, source_block=position, content_type=content_type)
        if anchors := anchor_ids(element):
            meta["source_anchor"] = anchors[0]
        return Document(page_content=text, metadata=meta)

    def register(element, href, doc):
        for ident in anchor_ids(element):
            anchor_docs[href + "#" + ident] = doc
        for a in element.find_all("a", href=True):
            target = resolve_href(href, a["href"])
            if target:
                references.setdefault(target, doc)

    for ident, linear in book.spine:
        if linear == "no":
            continue
        item = book.get_item_with_id(ident)
        if item is None:
            raise ValueError(f"Missing spine document: {ident}")
        href = item.file_name
        soup = BeautifulSoup(item.get_content(), "html.parser")
        for position, (kind, element) in enumerate(blocks(soup.body or soup), 1):
            raw = inline_text(element) if isinstance(element, Tag) else clean(str(element))
            upper = raw.upper()
            if kind == 'body' and profile == 'hobbes' and upper.startswith('TO MY MOST HONOR’D FRIEND'):
                reset('part', 'chapter', 'chapter_title', 'heading', 'section', 'section_title')
                state['heading'] = 'THE EPISTLE DEDICATORY'
                active = True
                exclude('dedication address', href, position, raw)
                continue
            if kind == 'body' and profile == 'mill' and upper.startswith('TO THE BELOVED AND DEPLORED MEMORY'):
                reset('chapter', 'chapter_title', 'heading', 'section', 'section_title')
                state['heading'] = 'DEDICATION'
                active = True
            if kind == "excluded":
                exclude("navigation/license/formatting", href, position, raw)
                continue
            if kind == "text" and active and profile == 'tms':
                if upper in {'THE END.', 'THE END'}:
                    active = context['active'] = False
                exclude('unmarked line (structure note or verse fragment)', href, position, raw)
                continue
            if kind == "text" and profile == 'voltaire' and element.find_parent(class_='caption') is not None:
                exclude('illustration caption', href, position, raw)
                continue
            if kind == "text" and profile == 'voltaire' and element.find_parent(class_='transnote') is not None:
                active = context['active'] = False  # the transcriber's notes close the volume
                exclude('transcriber note', href, position, raw)
                continue
            if kind == "text":
                if active:
                    raise ValueError(f"Unhandled selected text at {href}:{position}: {raw[:90]}")
                exclude("front matter", href, position, raw)
                continue
            if not raw:
                continue
            if kind == "heading" and new:
                profile_heading(profile, element, state, context)
                active = context['active']
                if active:
                    pending_headings.append((element, href))
                drop_run_ins()
                exclude("structural heading", href, position, raw)
                continue
            if kind == "heading":
                if profile == 'essay' and upper == 'MY LORD,' and state.get('heading') != 'THE EPISTLE DEDICATORY':
                    reset('chapter', 'chapter_title', 'heading', 'section', 'section_title')
                    state['heading'] = 'THE EPISTLE DEDICATORY'
                    active = True
                    exclude('dedication address', href, position, raw)
                    continue
                if profile == 'mill' and state.get('heading') == 'DEDICATION':
                    state.pop('heading')
                    active = False  # Courtney's introduction follows Mill's dedication.
                if profile == 'essay' and state.get('heading') == 'THE EPISTLE DEDICATORY' and upper == 'JOHN LOCKE':
                    exclude('author signature', href, position, raw)
                    continue
                chapter, division = CHAPTER_RE.match(raw), DIVISION_RE.match(raw)
                anchor = element.get("id")
                if profile == "burke" and anchor in BURKE_WORKS:
                    reset("chapter", "section", "heading", "chapter_title")
                    state.update(work=BURKE_WORKS[anchor], work_id=source_id + ":" + anchor.lower())
                    active = anchor != "NABOB_OF_ARCOTS_PRIVATE_DEBTS"
                elif profile == "burke" and upper == "SPEECH.":
                    active = True
                elif profile == "burke" and (anchor == "APPENDIX" or upper == "ADVERTISEMENT."):
                    active = False
                elif chapter:
                    reset("section", "section_title", "heading")
                    set_chapter(state, chapter)
                    active = True
                elif division:
                    reset("chapter", "chapter_title", "section", "section_title", "heading")
                    state[division.group(1).lower()] = division.group(1).title() + " " + division.group(2).upper()
                    active = False
                elif upper in {"PREFACE", "THE EPISTLE TO THE READER", "THE INTRODUCTION", "A REVIEW, AND CONCLUSION"}:
                    reset("chapter", "chapter_title", "section", "section_title", "heading", "part")
                    state["heading"] = raw
                    active = True
                elif upper.startswith(("FINIS", "END OF VOL", "THE FULL PROJECT GUTENBERG", "CONTENTS")):
                    active = False
                elif active and not upper.startswith(("FOOTNOTE", "READER,")):
                    if profile == "treatise" and "chapter" in state and element.name == "h3":
                        state["chapter_title"] = raw
                    elif profile == "hobbes" and element.name == "h3" or profile == "burke":
                        state["heading"] = raw
                exclude("structural heading", href, position, raw)
                continue
            if profile == 'paine' and element.name == 'pre' and upper in PAINE_PRE_HEADINGS:
                reset('chapter', 'chapter_title', 'part')
                state['part'] = PAINE_PRE_HEADINGS[upper]
                active = context['active'] = True  # the Lafayette dedication follows an unselected preface
                exclude('structural heading', href, position, raw)
                continue
            if profile == 'paine' and active and upper in PAINE_END_LINES:
                exclude('end marker', href, position, raw)
                continue
            if profile == 'paine' and active and upper in {'THOMAS PAINE', 'THOMAS PAINE.'}:
                exclude('author signature', href, position, raw)
                continue
            if not active:
                exclude("unselected front matter/editorial/appendix", href, position, raw)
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
            if profile in ('mill', 'paine') and 'foot' in element.get('class', []):
                notes.append((element, href, position, last_doc))
                continue
            if profile == 'paine' and PAINE_EDITOR_TAIL_RE.search(raw) and '[' not in raw:
                exclude('editor note', href, position, raw)  # the tail of a note opened earlier
                continue
            if profile == 'spinoza' and context.get('endnotes'):
                if number := SPINOZA_NOTE_RE.match(raw):
                    owner = spinoza_markers.get(int(number[1]))  # None leaves the note unresolved: loud
                    notes.append((element, href, position, owner))
                    spinoza_last_note_owner = owner
                elif re.match(r'^\((?:\d+:)?\d+\)', raw) and spinoza_last_note_owner is not None:
                    notes.append((element, href, position, spinoza_last_note_owner))  # a note's next paragraph
                else:
                    exclude('endnote area label', href, position, raw)
                continue
            if profile == 'hume' and source_id == 'pg4320' and (hume_note_open or HUME_NOTE_OPEN.match(raw)):
                notes.append((element, href, position, last_doc))
                hume_note_open = not raw.rstrip().endswith((']', '].'))
                continue
            if profile == 'critique' and element.name == 'p':
                if section_mark := re.fullmatch(r'§\s*(\d+)\.?', raw):
                    set_critique_section(state, int(section_mark[1]))
                    continue
                if is_run_in(element, raw):
                    run_ins.append((element, href, position))
                    continue
            if profile == 'hume' and (number := element.select_one('.mnum')):
                state['section'] = int(re.search(r'\d+', number.get_text())[0])
            if (profile == 'burke' and state['work'] == BURKE_WORKS['SUBSTANCE_OF_THE_SPEECH']
                    and upper.startswith(BURKE_OTHER_SPEAKERS)):
                exclude('editor/other speaker', href, position, raw)
                continue
            section = None if new else SECTION_RE.match(raw)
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
            label_path = tuple(state.get(k) for k in LOCATOR_FORMATS)
            if new and label_path != last_label_path:
                paragraph = 0
            last_label_path = label_path
            paragraph += 1
            meta = dict(state, paragraph=paragraph)
            meta["locator"] = locator(meta, paragraph)
            doc = make_doc(element, text, href, position, meta, content_type(element, profile))
            documents.append(doc)
            last_doc = doc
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
            if profile in EXCLUDED_NOTES:
                reason, excluded_ids = EXCLUDED_NOTES[profile]
                if excluded_ids.intersection(ids):
                    exclude(reason, href, position, element.get_text(" "))
                    continue
            targets = [href + "#" + ident for ident in ids]
            owner = next((references[t] for t in targets if t in references), None)
            if owner is None:
                owner = next((anchor_docs[t] for a in element.find_all("a", href=True)
                              if (t := resolve_href(href, a["href"])) in anchor_docs), None)
            if owner is None and ("note" in element.get("class", []) or profile in {"wollstonecraft", "groundwork", "spinoza"}):
                owner = preceding
            if owner is None and profile == 'hume' and source_id == 'pg4320':
                owner = preceding
            if (owner is None and profile in ('mill', 'paine') and 'foot' in element.get('class', [])
                    and element.find('a', href=True) is None):
                owner = previous_owner  # an unnumbered paragraph continues the note before it
            previous_owner = owner
            if owner is None:
                pending.append((element, href, position, preceding))
                continue
            text = selected_text(element, profile)
            if profile in ('tms', 'voltaire'):
                text = re.sub(r'^\d+\.?\s+', '', text, count=1)  # the printed note number
            if profile == 'paine' and 'foot' in element.get('class', []):
                text = MILL_ENDNOTE_OPEN.sub('', text, count=1).removesuffix(']').rstrip()
            if profile == 'mill':
                text = text.removeprefix(': ')
                if 'foot' in element.get('class', []):
                    text = MILL_ENDNOTE_OPEN.sub('', text, count=1).removesuffix(']').rstrip()
            if profile == 'hume' and source_id == 'pg4320':
                text = HUME_NOTE_OPEN.sub('', text, count=1).removesuffix(']').rstrip()
            if not text:
                raise ValueError(f"Empty selected note: {href}:{position}")
            meta = {k: v for k, v in owner.metadata.items() if k not in BLOCK_ONLY_METADATA}
            label = next((ident for ident in ids if "footnote" in ident.lower()), f"block {position}")
            meta.update(locator=f"Note {label} to {owner.metadata['locator']}",
                        reference_block_id=owner.metadata["block_id"])
            if is_wollstonecraft_verse(profile, element):
                meta['literary_form'] = 'verse'
            doc = make_doc(element, text, href, position, meta, "note")
            documents.append(doc)
            register(element, href, doc)
        if len(pending) == len(notes):
            raise ValueError(f"Unresolved selected notes: {[(h, p) for _, h, p, _ in pending]}")
        notes = pending

    if not documents:
        raise ValueError(f"No selected body text extracted from {path}")
    if report is not None:
        report.update(source_id=source_id, profile=profile, blocks=len(documents),
                      works=sorted({d.metadata['work'] for d in documents}),
                      exclusions=dict(Counter(loc["reason"] for loc in locations)),
                      excluded_locations=locations)
    return documents


def parse_locke(path: str) -> list[Document]:
    """Compatibility entry point; the extraction mechanics are shared."""
    return parse_epub(path, "treatise")


if __name__ == "__main__":
    docs = parse_locke("pg7370.epub")
    print(f"Parsed {len(docs)} blocks")
    for doc in docs[:2] + docs[-2:]:
        print(doc.metadata, doc.page_content[:90])
