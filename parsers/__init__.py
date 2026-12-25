"""Spine-ordered EPUB extraction with small profiles for the current corpus."""

from bs4 import NavigableString as NavigableString
from ebooklib import epub as epub
from langchain_core.documents import Document

# Moved code lives in text.py, blocks.py, works.py, metadata.py, montesquieu.py (S3) and common.py,
# dispatch.py, core.py (S4). Every moved name is imported back, so parsers.<name> keeps working;
# "x as x" marks a re-export only.
from .blocks import anchor_ids as anchor_ids
from .blocks import blocks as blocks
from .blocks import is_body as is_body
from .blocks import resolve_href as resolve_href
from .common import AUTHOR_OVERRIDES as AUTHOR_OVERRIDES
from .common import BURKE_EDITORIAL_NOTES as BURKE_EDITORIAL_NOTES
from .common import BURKE_OTHER_SPEAKERS as BURKE_OTHER_SPEAKERS
from .common import BURKE_WORKS as BURKE_WORKS
from .common import CHAPTER_RE as CHAPTER_RE
from .common import CRITIQUE_TRANSLATOR_NOTES as CRITIQUE_TRANSLATOR_NOTES
from .common import DIVISION_RE as DIVISION_RE
from .common import DOUGLASS_OWN_VERSE as DOUGLASS_OWN_VERSE
from .common import ESSAY_VOLUMES as ESSAY_VOLUMES
from .common import EXCLUDED_NOTES as EXCLUDED_NOTES
from .common import EXPECTED_PAIRS as EXPECTED_PAIRS
from .common import FEDERALIST_AUTHORS as FEDERALIST_AUTHORS
from .common import FORD_AUTHORIAL_NOTES as FORD_AUTHORIAL_NOTES
from .common import FORD_DATE_RE as FORD_DATE_RE
from .common import FORD_LATER_FABIUS_NOTES as FORD_LATER_FABIUS_NOTES
from .common import FORD_LONG_DATE_RE as FORD_LONG_DATE_RE
from .common import FORD_MASTHEAD_RE as FORD_MASTHEAD_RE
from .common import FORD_NOTE_49_ED_RE as FORD_NOTE_49_ED_RE
from .common import FORD_PAGE_MARKER_RE as FORD_PAGE_MARKER_RE
from .common import FORD_PAMPHLETS as FORD_PAMPHLETS
from .common import FORD_PRINTER_RE as FORD_PRINTER_RE
from .common import FORD_ROMAN_LABEL_RE as FORD_ROMAN_LABEL_RE
from .common import FORD_SALUTATION_RE as FORD_SALUTATION_RE
from .common import FORD_SERIES as FORD_SERIES
from .common import FORD_SIGNATURES as FORD_SIGNATURES
from .common import G8_EXPECTED_PAIRS as G8_EXPECTED_PAIRS
from .common import G8_PROFILES as G8_PROFILES
from .common import G9_APPARATUS_REASONS as G9_APPARATUS_REASONS
from .common import G9_AUTHORS as G9_AUTHORS
from .common import G9_DATE_CORRECTIONS as G9_DATE_CORRECTIONS
from .common import G9_DIVISION_PREFIX as G9_DIVISION_PREFIX
from .common import G9_EXPECTED_PAIRS as G9_EXPECTED_PAIRS
from .common import G9_OUTSIDE_SCOPE as G9_OUTSIDE_SCOPE
from .common import G9_PROFILES as G9_PROFILES
from .common import G9_TITLES as G9_TITLES
from .common import G9_WORKS as G9_WORKS
from .common import LEGACY_PROFILES as LEGACY_PROFILES
from .common import MILL_ENDNOTE_OPEN as MILL_ENDNOTE_OPEN
from .common import NEW_PROFILES as NEW_PROFILES
from .common import PARSER_VERSION as PARSER_VERSION
from .common import PROFILES as PROFILES
from .common import QUOTED_OPENINGS as QUOTED_OPENINGS
from .common import QUOTED_VERSE_PROFILES as QUOTED_VERSE_PROFILES
from .common import SECTION_RE as SECTION_RE
from .common import TITLE_OVERRIDES as TITLE_OVERRIDES
from .common import VOICE_PREFIXES as VOICE_PREFIXES
from .common import WOLLSTONECRAFT_VERSE as WOLLSTONECRAFT_VERSE
from .common import double_quoted_share as double_quoted_share
from .common import ford_prepare as ford_prepare
from .common import g7_text as g7_text
from .common import g9_body as g9_body
from .common import g9_dateline as g9_dateline
from .common import g9_heading as g9_heading
from .common import g9_letter as g9_letter
from .common import g9_main as g9_main
from .common import g9_note as g9_note
from .common import g9_text as g9_text
from .common import gutenberg_id as gutenberg_id
from .common import is_wollstonecraft_verse as is_wollstonecraft_verse
from .common import set_chapter as set_chapter
from .core import parse_epub
from .dispatch import attribution_locator_note as attribution_locator_note
from .dispatch import block_voice as block_voice
from .dispatch import content_type as content_type
from .dispatch import g8_body as g8_body
from .dispatch import g8_heading as g8_heading
from .dispatch import new_text as new_text
from .dispatch import note_text as note_text
from .dispatch import profile_heading as profile_heading
from .dispatch import selected_text as selected_text
from .metadata import BLOCK_ONLY_METADATA as BLOCK_ONLY_METADATA
from .metadata import block_metadata as block_metadata
from .metadata import locator as locator
from .montesquieu import MONTESQUIEU_AUTHOR as MONTESQUIEU_AUTHOR
from .montesquieu import MONTESQUIEU_TITLE as MONTESQUIEU_TITLE
from .montesquieu import OLL_BOOK_RE as OLL_BOOK_RE
from .montesquieu import OLL_CHAPTER_RE as OLL_CHAPTER_RE
from .montesquieu import OLL_EDITIONS as OLL_EDITIONS
from .montesquieu import _parse_montesquieu as _parse_montesquieu
from .profiles.briggs import BRIGGS_GLOSS_RE as BRIGGS_GLOSS_RE
from .profiles.clarkson import CLARKSON_CHAPTER_RE as CLARKSON_CHAPTER_RE
from .profiles.clarkson import CLARKSON_CONTENTS_RE as CLARKSON_CONTENTS_RE
from .profiles.clarkson import CLARKSON_ERRATA_RE as CLARKSON_ERRATA_RE
from .profiles.clarkson import CLARKSON_INLINE as CLARKSON_INLINE
from .profiles.clarkson import CLARKSON_PARTS as CLARKSON_PARTS
from .profiles.clarkson import CLARKSON_SKIP_LINES as CLARKSON_SKIP_LINES
from .profiles.clarkson import clarkson_prepare as clarkson_prepare
from .profiles.clifford import CLIFFORD_RUN_INS as CLIFFORD_RUN_INS
from .profiles.clifford import CLIFFORD_WORKS as CLIFFORD_WORKS
from .profiles.critique import is_run_in as is_run_in
from .profiles.critique import set_critique_section as set_critique_section
from .profiles.douglass import DOUGLASS_APPENDIX as DOUGLASS_APPENDIX
from .profiles.douglass import DOUGLASS_DATELINES as DOUGLASS_DATELINES
from .profiles.douglass import DOUGLASS_EXCLUDED_NOTES as DOUGLASS_EXCLUDED_NOTES
from .profiles.douglass import DOUGLASS_OCCASION_TAILS as DOUGLASS_OCCASION_TAILS
from .profiles.douglass import DOUGLASS_PARTS as DOUGLASS_PARTS
from .profiles.douglass import DOUGLASS_PREFACE_LETTER as DOUGLASS_PREFACE_LETTER
from .profiles.douglass import DOUGLASS_REPORTER_LEAD as DOUGLASS_REPORTER_LEAD
from .profiles.douglass import DOUGLASS_SIGNATURES as DOUGLASS_SIGNATURES
from .profiles.douglass import DOUGLASS_TRANSCRIBER_MARKS as DOUGLASS_TRANSCRIBER_MARKS
from .profiles.douglass import douglass_text as douglass_text
from .profiles.equiano import EQUIANO_CHAPTER_RE as EQUIANO_CHAPTER_RE
from .profiles.equiano import EQUIANO_LINES as EQUIANO_LINES
from .profiles.equiano import EQUIANO_OTHER_HANDS as EQUIANO_OTHER_HANDS
from .profiles.equiano import EQUIANO_PAUSES as EQUIANO_PAUSES
from .profiles.equiano import EQUIANO_SIGNATURES as EQUIANO_SIGNATURES
from .profiles.federalist import FEDERALIST_DISPUTED as FEDERALIST_DISPUTED
from .profiles.federalist import FEDERALIST_JOINT as FEDERALIST_JOINT
from .profiles.federalist import FEDERALIST_MARKER_RE as FEDERALIST_MARKER_RE
from .profiles.fuller import FULLER_DATELINE_RE as FULLER_DATELINE_RE
from .profiles.fuller import FULLER_EDITOR_NOTE_RE as FULLER_EDITOR_NOTE_RE
from .profiles.fuller import FULLER_EXTRACTS as FULLER_EXTRACTS
from .profiles.fuller import FULLER_OWN_VOICE as FULLER_OWN_VOICE
from .profiles.fuller import FULLER_PAPERS as FULLER_PAPERS
from .profiles.fuller import FULLER_PAPERS_WORK as FULLER_PAPERS_WORK
from .profiles.fuller import FULLER_UNMARKED_QUOTES as FULLER_UNMARKED_QUOTES
from .profiles.fuller import FULLER_WOMAN as FULLER_WOMAN
from .profiles.fuller import fuller_quotation as fuller_quotation
from .profiles.grimke import GRIMKE_LETTER_RE as GRIMKE_LETTER_RE
from .profiles.hume import HUME_NOTE_OPEN as HUME_NOTE_OPEN
from .profiles.james import JAMES_UNSELECTED as JAMES_UNSELECTED
from .profiles.james import JAMES_WORKS as JAMES_WORKS
from .profiles.paine import PAINE_EDITOR_NOTE_RE as PAINE_EDITOR_NOTE_RE
from .profiles.paine import PAINE_EDITOR_TAIL_RE as PAINE_EDITOR_TAIL_RE
from .profiles.paine import PAINE_END_LINES as PAINE_END_LINES
from .profiles.paine import PAINE_PRE_HEADINGS as PAINE_PRE_HEADINGS
from .profiles.rousseau import ROUSSEAU_PASS as ROUSSEAU_PASS
from .profiles.rousseau import ROUSSEAU_WORKS as ROUSSEAU_WORKS
from .profiles.spinoza import SPINOZA_BARE_MARKERS as SPINOZA_BARE_MARKERS
from .profiles.spinoza import SPINOZA_MARKER_RE as SPINOZA_MARKER_RE
from .profiles.spinoza import SPINOZA_NOTE_RE as SPINOZA_NOTE_RE
from .profiles.spinoza import SPINOZA_NUMBER_RE as SPINOZA_NUMBER_RE
from .profiles.spinoza import SPINOZA_SECTION_RE as SPINOZA_SECTION_RE
from .profiles.walker import WALKER_ARTICLE_TITLES as WALKER_ARTICLE_TITLES
from .profiles.walker import WALKER_OWN_VERSE as WALKER_OWN_VERSE
from .profiles.wollstonecraft import WOLLSTONECRAFT_NOTE_RE as WOLLSTONECRAFT_NOTE_RE
from .text import NAV_LINK_PREFIXES as NAV_LINK_PREFIXES
from .text import NOISE_SELECTOR as NOISE_SELECTOR
from .text import NOTE_LINK_PREFIXES as NOTE_LINK_PREFIXES
from .text import ROMAN as ROMAN
from .text import block_text as block_text
from .text import br_lines as br_lines
from .text import clean as clean
from .text import clean_lines as clean_lines
from .text import href_fragment as href_fragment
from .text import inline_text as inline_text
from .text import is_verse as is_verse
from .text import preserved_lines as preserved_lines
from .text import roman_label as roman_label
from .text import roman_to_int as roman_to_int
from .text import strip_navigation as strip_navigation
from .text import table_text as table_text
from .text import verse_or_inline as verse_or_inline
from .works import ATTRIBUTION_KEYS as ATTRIBUTION_KEYS
from .works import G8_TITLES as G8_TITLES
from .works import G9_ATTRIBUTION as G9_ATTRIBUTION
from .works import LOCATOR_FORMATS as LOCATOR_FORMATS
from .works import WORK_START_FIELDS as WORK_START_FIELDS
from .works import g8_work as g8_work
from .works import g9_work as g9_work


def parse_locke(path: str) -> list[Document]:
    """Compatibility entry point; the extraction mechanics are shared."""
    return parse_epub(path, "treatise")


if __name__ == "__main__":
    docs = parse_locke("pg7370.epub")
    print(f"Parsed {len(docs)} blocks")
    for doc in docs[:2] + docs[-2:]:
        print(doc.metadata, doc.page_content[:90])

