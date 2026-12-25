"""Constants and helpers shared by the parser; every book rule not yet in its own profile module.
Moved verbatim from parsers/__init__.py (HOOKS.md §2)."""

import posixpath
import re
from copy import copy

from bs4 import Tag

from .text import (
    href_fragment,
    roman_to_int,
    verse_or_inline,
)
from .works import G8_TITLES

PARSER_VERSION = "10"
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
            "pg67363": "tms", "pg58700": "beccaria",
            "pg202": "douglass",
            "pg15399": "equiano", "pg16516": "walker",
            "pg10611": "clarkson", "pg608": "milton", "pg71": "thoreau",
            "pg69485": "grimke", "pg8642": "fuller", "pg73404": "taylor_mill",
            "pg50189": "clifford", "pg26659": "james",
            "pg5": "constitution", "pg2": "bill_of_rights", "pg1404": "federalist",
            "pg45205": "novanglus", "pg48364": "briggs",
            **{f"pg{n}": "lapsley" for n in (2653, 2654, 2655, 2656, 2658, 2659)},
            "pg31891": "ford_essays", "pg47110": "ford_pamphlets"}
# Legacy profiles share one heading/text path; new profiles use profile_heading/new_text.
LEGACY_PROFILES = {"treatise", "essay", "hobbes", "mill", "burke"}
NEW_PROFILES = set(PROFILES.values()) - LEGACY_PROFILES
G8_PROFILES = {"constitution", "bill_of_rights", "federalist", "novanglus", "lapsley", "briggs"}
FEDERALIST_AUTHORS = {"HAMILTON": "Alexander Hamilton", "MADISON": "James Madison", "JAY": "John Jay",
                      "MADISON, WITH HAMILTON": "James Madison"}
G8_EXPECTED_PAIRS = {
    "pg5": {("main", "Federal Convention of 1787")}, "pg2": {("main", "First Federal Congress")},
    "pg1404": {("main", a) for a in FEDERALIST_AUTHORS.values()},
    "pg45205": {("novanglus", "John Adams"), ("massachusettensis", "Daniel Leonard")},
    "pg16516": {("main", "David Walker"), ("garnet_address", "Henry Highland Garnet")},
    "pg48364": {("debates", "Stephen A. Douglas"), ("cooper_union", "Abraham Lincoln"),
                ("first_inaugural", "Abraham Lincoln")},
    **{f"pg{n}": {(work, "Abraham Lincoln") for work in works} for n, works in (
        (2653, ("lyceum",)), (2654, ("peoria",)), (2655, ("house_divided", "debates")),
        (2656, ("debates",)), (2658, ("proclamation", "greeley")),
        (2659, ("gettysburg", "hodges", "second_inaugural")))},
}
# G9 reviewed per-work data; Ford headings are boundaries, never attribution evidence.
G9_PROFILES = {"ford_essays", "ford_pamphlets"}
FORD_SERIES = {
    'THE LETTERS OF CASSIUS, WRITTEN BY JAMES SULLIVAN.': ('cassius', 'The Letters of Cassius', 'James Sullivan', ('CASSIUS.',)),
    'THE LETTERS OF AGRIPPA, ACCREDITED TO JAMES WINTHROP.': ('agrippa', 'The Letters of Agrippa', 'James Winthrop', ('AGRIPPA.',)),
    'REPLIES TO THE STRICTURES OF A LANDHOLDER, BY ELBRIDGE GERRY.': ('gerry_replies', 'Replies to the Strictures of a Landholder', 'Elbridge Gerry', ()),
    'THE LETTERS OF A LANDHOLDER, WRITTEN BY OLIVER ELLSWORTH.': ('landholder', 'The Letters of a Landholder', 'Oliver Ellsworth', ('A LANDHOLDER.', 'LANDHOLDER.')),
    'A LETTER TO THE LANDHOLDER. BY WILLIAM WILLIAMS.': ('williams_letter', 'A Letter to the Landholder on Religious Tests', 'William Williams', ('W. WILLIAMS.',)),
    'THE LETTERS OF A COUNTRYMAN. WRITTEN BY ROGER SHERMAN.': ('countryman', 'The Letters of a Countryman', 'Roger Sherman', ('A COUNTRYMAN.',)),
    'THE LETTERS OF A CITIZEN OF NEW HAVEN, WRITTEN BY ROGER SHERMAN.': ('citizen_of_new_haven', 'The Letters of a Citizen of New Haven', 'Roger Sherman', ('A CITIZEN OF NEW HAVEN.',)),
    'THE LETTERS OF CATO, WRITTEN BY GEORGE CLINTON.': ('cato', 'The Letters of Cato to the Citizens of New York', 'New York Cato', ('CATO.',)),
    'THE LETTERS OF CÆSAR, WRITTEN BY ALEXANDER HAMILTON.': ('caesar', 'The Letters of Caesar', 'New York Caesar', ('CÆSAR.',)),
    'THE LETTERS OF SYDNEY. WRITTEN BY ROBERT YATES.': ('sydney', 'The Letters of Sydney', 'Abraham Yates Jr.', ('SYDNEY.',)),
    'LETTER OF CAUTION, WRITTEN BY SAMUEL CHASE.': ('caution', 'A Letter of Caution', 'Samuel Chase', ('CAUTION.',)),
    'THE LETTERS OF LUTHER MARTIN.': ('luther_martin', 'The Letters of Luther Martin', 'Luther Martin', ('LUTHER MARTIN.',)),
    'LETTER OF A PLAIN DEALER, ACCREDITED TO SPENCER ROANE.': ('plain_dealer', 'The Letter of a Plain Dealer', 'Spencer Roane', ('A PLAIN DEALER.',)),
    'REMARKS ON THE NEW PLAN OF GOVERNMENT, BY HUGH WILLIAMSON.': ('williamson_remarks', 'Remarks on the New Plan of Government', 'Hugh Williamson', ()),
}
FORD_PAMPHLETS = {
    'GERRY, ELBRIDGE.': ('columbian_patriot', 'Observations on the New Constitution and on the Federal and State Conventions', 'Mercy Otis Warren', ('A COLUMBIAN PATRIOT.',)),
    'WEBSTER, NOAH.': ('citizen_of_america', 'An Examination into the Leading Principles of the Federal Constitution', 'Noah Webster', ('A CITIZEN OF AMERICA.',)),
    'JAY, JOHN.': ('jay_address', 'An Address to the People of the State of New York on the Subject of the Constitution', 'John Jay', ('A CITIZEN OF NEW-YORK.', 'A CITIZEN OF NEW YORK.')),
    'SMITH, MELANCTHON.': ('plebeian', 'An Address to the People of the State of New York Showing the Necessity of Making Amendments', 'Melancton Smith', ('A PLEBEIAN.',)),
    'WEBSTER, PELATIAH.': ('weakness_of_brutus', 'The Weakness of Brutus Exposed', 'Pelatiah Webster', ('A CITIZEN OF PHILADELPHIA.',)),
    'COXE, TENCH.': ('american_citizen', 'An Examination of the Constitution for the United States', 'Tench Coxe', ('AN AMERICAN CITIZEN.',)),
    'WILSON, JAMES.': ('wilson_speech', 'Speech on the Federal Constitution', 'James Wilson', ()),
    'DICKINSON, JOHN.': ('fabius', 'The Letters of Fabius', 'John Dickinson', ('FABIUS.',)),
    'HANSON, ALEXANDER CONTEE.': ('aristides', 'Remarks on the Proposed Plan of a Federal Government', 'Alexander Contee Hanson', ('ARISTIDES.',)),
    'RANDOLPH, EDMUND.': ('randolph_letter', 'Letter on the Federal Constitution', 'Edmund Randolph', ('EDMUND RANDOLPH.',)),
    'LEE, RICHARD HENRY.': ('federal_farmer', 'Letters of the Federal Farmer to the Republican', 'Federal Farmer', ('THE FEDERAL FARMER.',)),
    'MASON, GEORGE.': ('mason_objections', 'Objections to the Proposed Federal Constitution', 'George Mason', ('G. MASON.', 'GEO. MASON.')),
    'IREDELL, JAMES.': ('marcus', 'Answers to the Objections of Mr. Mason', 'James Iredell', ('MARCUS.',)),
    'RAMSAY, DAVID.': ('civis', 'An Address to the Freemen of South Carolina', 'David Ramsay', ('CIVIS.',)),
}
# Each selected work's title and reviewed author come from its row above. Ford prints the
# Maryland Landholder's letter among Ellsworth's, so that work has no row of its own.
G9_WORKS = {row[0]: row[1:3] for row in (*FORD_SERIES.values(), *FORD_PAMPHLETS.values())}
G9_WORKS['maryland_landholder'] = ('A Letter of the Maryland Landholder to Luther Martin', 'Maryland Landholder')
G9_TITLES = {key: title for key, (title, _) in G9_WORKS.items()}
G9_AUTHORS = {key: author for key, (_, author) in G9_WORKS.items()}
G9_EXPECTED_PAIRS = {'pg31891': {(row[0], row[2]) for row in FORD_SERIES.values()} | {('maryland_landholder', G9_AUTHORS['maryland_landholder'])},
                     'pg47110': {(row[0], row[2]) for row in FORD_PAMPHLETS.values()}}
EXPECTED_PAIRS = {**G8_EXPECTED_PAIRS, **G9_EXPECTED_PAIRS}
# The printed newspaper apparatus is provenance, never answer/translation prose.
# JSON in one string keeps this structured provenance valid Pinecone metadata.
G9_APPARATUS_REASONS = frozenset({
    'newspaper masthead', 'newspaper heading', 'dateline', 'dateline (closing)',
    'salutation', 'author signature', 'letter closing', 'printer note', 'cover note',
})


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
                   "pg58700": "On Crimes and Punishments",
                   # The 1789 first edition's title-page title, without "Written by Himself".
                   "pg15399": "The Interesting Narrative of the Life of Olaudah Equiano, or Gustavus Vassa, the African",
                   # The EPUB title is Garnet's 1848 volume; this is the Appeal's own title.
                   "pg16516": "Appeal to the Coloured Citizens of the World",
                   # G7: the EPUB titles carry subtitles ("... / Translated from a Latin Dissertation ...").
                   "pg10611": "An Essay on the Slavery and Commerce of the Human Species, Particularly the African",
                   "pg608": "Areopagitica",
                   "pg69485": "Letters on the Equality of the Sexes, and the Condition of Woman",
                   "pg73404": "Enfranchisement of Women",
                   "pg5": G8_TITLES['constitution'], "pg2": G8_TITLES['bill_of_rights'],
                   "pg1404": G8_TITLES['federalist']}
# pg58700's dc:creator is the translator-commentator (Farrer); only Beccaria's text is selected.
# pg16516 lists Walker and Garnet as creators; only Walker's Appeal is selected (Garnet's 1848
# preface, his sketch of Walker and his 1843 Address are not).
# pg73404's dc:creator is "Harriet Hardy Taylor Mill"; the reprint's title page says "Mrs. John Stuart Mill".
AUTHOR_OVERRIDES = {"pg58700": "Cesare Beccaria", "pg16516": "David Walker",
                    "pg73404": "Harriet Taylor Mill", "pg5": "Federal Convention of 1787",
                    "pg2": "First Federal Congress"}
# G7: whose words a block is, when they are not the author's own (block_voice). "quotation": another
# writer's words set off as a quotation (scripture, poetry, hymns, speeches, newspapers, the
# Declaration of Independence); "document": a paper by another hand printed in full (deed,
# certificate, letter, warrant). The block stays where the author placed it, and its locator says
# so, because the answer model sees only author, work and locator. Block-level only: a note keeps
# its author's voice (BLOCK_ONLY_METADATA), and its locator names the owner without the prefix.
VOICE_PREFIXES = {"quotation": "Quoted in ", "document": "Document in "}
# Every verse block in these books quotes another writer (songs, spirituals, hymns, Shakespeare,
# Byron, Whittier, Pope's Homer, Wheatley, Wolfe, Peele, Tourneur, Clough, Thomson, Whitman, Goethe,
# FitzGerald), except the line that closes Douglass's letter to his old master.
QUOTED_VERSE_PROFILES = {"douglass", "clarkson", "thoreau", "james"}
DOUGLASS_OWN_VERSE = "I am your fellow-man, but not your slave."
# Paragraphs of another writer's text that no rule above catches: quotations run in the paragraph,
# not set off, that fill it (sermons, books, scripture, church rules). Matched by their opening words;
# each opens exactly one block. Dialogue the author composed, and speech reported in a narrative,
# stay the author's text, as in every earlier book.
QUOTED_OPENINGS = {
    "douglass": ("“Question. What shall be done for the extirpation of slavery?",  # the Methodist Discipline
                 "“Answer. We declare that we are much as ever convinced",
                 "Wendell Phillips—the eloquent New England orator",
                 "“By the rivers of Babylon"),  # Psalm 137
    "clarkson": ('"Does a colonist at any time get sight of a Boshies-man',  # Sparrman (his note 34)
                 '"And not only is the capture of the Hottentots',
                 "The following is an account of one of these skirmishes",  # a witness's letter (note 49)
                 '"In mentioning, this instance, we do not mean to insinuate',  # the iron-coffin account
                 "It is affirmed again, that their manner of life",  # the Bishop of Gloucester (note 103)
                 '"Now, whether we consider the crime'),  # Peter Peckard's sermon (note 116)
    "grimke": ("My views on this subject are so much better embodied in the language of a living author",),
    "clifford": ("‘Nay, were we even to admit as true",  # Hamilton, as quoted by Mill
                 "‘That, though inconceivable, a motiveless volition",
                 "‘Is the person an original undetermined cause",
                 "‘Will is a kind of causality belonging to living agents",  # Kant
                 "‘We must not tell a youthful listener",  # Plato
                 "‘Nor yet is it proper to say in any case",
                 "‘A man may be a heretic in the truth",  # Milton
                 "‘He who begins by loving Christianity better than Truth"),  # Coleridge
    "james": ("sings Clough, while Huxley exclaims:",  # Huxley, then Clifford
              "I began by a reference to Fitz James Stephen; let me end by a quotation from him.",
              '"How tell what was neither said nor done',  # Rousseau
              '"If suddenly," says Mr. Ruskin',
              '"\'Wherefore, like a coward',  # Carlyle
              '"Thus had the Everlasting No pealed',
              '"There is no town in Piedmont," says a Vaudois writer',
              '"A difficulty is solved, a mystery unriddled',  # Bain
              '"Little inconveniences, exertions, pains'),  # James Hinton
}
# The Essay ships as two Gutenberg volumes that share the essay profile.
ESSAY_VOLUMES = {"pg10615": "Volume 1", "pg10616": "Volume 2"}
# pg5669 endnotes read "N () [ text ]" once the return link is stripped; a note may
# run over several p.foot paragraphs, and only the last one closes the bracket.
MILL_ENDNOTE_OPEN = re.compile(r"^\d+\s*\(\)\s*\[\s*")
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
                  "voltaire": ("editor note", {"fn05", "fn14", "fn29", "fn51"}),
                  # "Sunday Lecture Society, November 7, 1875.": the lecture's occasion, on the title
                  # of Right and Wrong; who wrote the note is not stated, so it is not kept as Clifford's.
                  "clifford": ("occasion note", {"xd21e477"})}
WOLLSTONECRAFT_VERSE = {"id00116", "id00119", "id00142", "id00177", "id00255",
                        "id00267", "id00391", "id00519", "id00814", "id00531"}


def is_wollstonecraft_verse(profile: str, element: Tag) -> bool:
    return profile == "wollstonecraft" and element.get("id") in WOLLSTONECRAFT_VERSE


def double_quoted_share(text: str) -> float:
    """Share of characters inside double quotation marks, measured as integrity's EL-quoted does:
    curly marks open and close, straight marks toggle, and an unclosed quote runs to the end."""
    inside, start = 0, None
    for i, ch in enumerate(text):
        if start is None and ch in '"“':
            start = i
        elif start is not None and ch in '"”':
            inside += i + 1 - start
            start = None
    if start is not None:
        inside += len(text) - start
    return inside / len(text) if text else 0.0


def g7_text(element, profile):
    """Text of a G7 block without its printed note references and note backlinks."""
    node = copy(element)
    for link in node.find_all('a', href=True):
        if link.decomposed:
            continue  # nested in a link removed above
        classes = link.get('class', [])
        if (profile == 'clifford' and ('noteref' in classes or 'fnarrow' in classes)
                or profile == 'james' and re.fullmatch(r'ch\d+fn\d+(?:text)?', href_fragment(link['href']))):
            link.decompose()
    text = verse_or_inline(node)
    return re.sub(r'\s*\[\s*\]', '', text).strip()  # the brackets of a removed "[N]"


def set_chapter(state, match):
    """Record a CHAPTER_RE match; a heading without a printed title keeps none."""
    state['chapter'] = roman_to_int(match[1])
    state.pop('chapter_title', None)
    if match[2]:
        state['chapter_title'] = match[2]


def gutenberg_id(identifiers, path):
    """The first Gutenberg number in any dc:identifier. Only a book with no dc:identifier at all falls
    back to its file name (never a directory name); a non-Gutenberg identifier is an error."""
    for value in [value for value, _ in identifiers] or [posixpath.basename(str(path))]:
        if match := re.search(r"(?:gutenberg\.org/(?:ebooks/)?|pg)(\d+)", value):
            return "pg" + match[1]
    raise ValueError(f"No stable Gutenberg source identifier: {path}")
