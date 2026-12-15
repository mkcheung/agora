"""Spine-ordered EPUB extraction with small profiles for the current corpus."""

import hashlib
import json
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

PARSER_VERSION = "10"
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
NEW_PROFILES = {"smith", "wollstonecraft", "critique", "groundwork", "hume",
                "spinoza", "rousseau", "voltaire", "paine", "tms", "beccaria",
                "douglass", "equiano", "walker", "clarkson", "milton", "thoreau",
                "grimke", "fuller", "taylor_mill", "clifford", "james",
                "constitution", "bill_of_rights", "federalist", "novanglus", "lapsley", "briggs",
                "ford_essays", "ford_pamphlets"}
G8_PROFILES = {"constitution", "bill_of_rights", "federalist", "novanglus", "lapsley", "briggs"}
G8_TITLES = {
    "constitution": "The United States Constitution", "bill_of_rights": "The United States Bill of Rights",
    "federalist": "The Federalist Papers", "novanglus": "Novanglus", "massachusettensis": "Massachusettensis",
    "garnet_address": "An Address to the Slaves of the United States of America",
    "lyceum": "The Lyceum Address", "peoria": "The Peoria Speech", "house_divided": "The House Divided Speech",
    "debates": "The Lincoln-Douglas Debates", "cooper_union": "The Cooper Union Address",
    "first_inaugural": "The First Inaugural Address", "proclamation": "The Emancipation Proclamation",
    "greeley": "Letter to Horace Greeley", "gettysburg": "The Gettysburg Address",
    "hodges": "Letter to Albert G. Hodges", "second_inaugural": "The Second Inaugural Address",
}
FEDERALIST_AUTHORS = {"HAMILTON": "Alexander Hamilton", "MADISON": "James Madison", "JAY": "John Jay",
                      "MADISON, WITH HAMILTON": "James Madison"}
FEDERALIST_DISPUTED = (*range(49, 59), 62, 63)
FEDERALIST_JOINT = (18, 19, 20)
FEDERALIST_MARKER_RE = re.compile(r"\(E?\d{1,2}\)")
ATTRIBUTION_KEYS = ("authorship", "author_candidates", "author_note")
BRIGGS_GLOSS_RE = re.compile(r"\s*\[(?:Southernmost Illinois|Senator Douglas|President Pierce|"
                             r"Chief Justice Taney|President Buchanan|[1-7])\]")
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
G9_TITLES = {
    'cassius': 'The Letters of Cassius',
    'agrippa': 'The Letters of Agrippa',
    'gerry_replies': 'Replies to the Strictures of a Landholder',
    'landholder': 'The Letters of a Landholder',
    'maryland_landholder': 'A Letter of the Maryland Landholder to Luther Martin',
    'williams_letter': 'A Letter to the Landholder on Religious Tests',
    'countryman': 'The Letters of a Countryman',
    'citizen_of_new_haven': 'The Letters of a Citizen of New Haven',
    'cato': 'The Letters of Cato to the Citizens of New York',
    'caesar': 'The Letters of Caesar',
    'sydney': 'The Letters of Sydney',
    'caution': 'A Letter of Caution',
    'luther_martin': 'The Letters of Luther Martin',
    'plain_dealer': 'The Letter of a Plain Dealer',
    'williamson_remarks': 'Remarks on the New Plan of Government',
    'columbian_patriot': 'Observations on the New Constitution and on the Federal and State Conventions',
    'citizen_of_america': 'An Examination into the Leading Principles of the Federal Constitution',
    'jay_address': 'An Address to the People of the State of New York on the Subject of the Constitution',
    'plebeian': 'An Address to the People of the State of New York Showing the Necessity of Making Amendments',
    'weakness_of_brutus': 'The Weakness of Brutus Exposed',
    'american_citizen': 'An Examination of the Constitution for the United States',
    'wilson_speech': 'Speech on the Federal Constitution',
    'fabius': 'The Letters of Fabius',
    'aristides': 'Remarks on the Proposed Plan of a Federal Government',
    'randolph_letter': 'Letter on the Federal Constitution',
    'federal_farmer': 'Letters of the Federal Farmer to the Republican',
    'mason_objections': 'Objections to the Proposed Federal Constitution',
    'marcus': 'Answers to the Objections of Mr. Mason',
    'civis': 'An Address to the Freemen of South Carolina',
}
G9_AUTHORS = {
    'cassius': 'James Sullivan',
    'agrippa': 'James Winthrop',
    'gerry_replies': 'Elbridge Gerry',
    'landholder': 'Oliver Ellsworth',
    'maryland_landholder': 'Maryland Landholder',
    'williams_letter': 'William Williams',
    'countryman': 'Roger Sherman',
    'citizen_of_new_haven': 'Roger Sherman',
    'cato': 'New York Cato',
    'caesar': 'New York Caesar',
    'sydney': 'Abraham Yates Jr.',
    'caution': 'Samuel Chase',
    'luther_martin': 'Luther Martin',
    'plain_dealer': 'Spencer Roane',
    'williamson_remarks': 'Hugh Williamson',
    'columbian_patriot': 'Mercy Otis Warren',
    'citizen_of_america': 'Noah Webster',
    'plebeian': 'Melancton Smith',
    'weakness_of_brutus': 'Pelatiah Webster',
    'american_citizen': 'Tench Coxe',
    'wilson_speech': 'James Wilson',
    'fabius': 'John Dickinson',
    'aristides': 'Alexander Contee Hanson',
    'randolph_letter': 'Edmund Randolph',
    'federal_farmer': 'Federal Farmer',
    'mason_objections': 'George Mason',
    'marcus': 'James Iredell',
    'civis': 'David Ramsay',
    'jay_address': 'John Jay',
}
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
G9_OUTSIDE_SCOPE = {
    'CURSORY REMARKS BY HUGH HENRY BRACKENRIDGE.': 'cursory_remarks',
    'LETTER OF A FRIEND TO THE CONSTITUTION, WRITTEN BY DANIEL CARROLL.': 'friend_to_the_constitution',
    'LETTER OF A STEADY AND OPEN REPUBLICAN, WRITTEN BY CHARLES PINCKNEY.': 'steady_republican',
}
G9_ATTRIBUTION = {
    'cassius': ('attributed', 'James Sullivan', 'Attributed to James Sullivan; the letters were signed Cassius', 'attributed to James Sullivan'),
    'agrippa': ('attributed', 'James Winthrop; Elbridge Gerry', 'Attributed to James Winthrop; Elbridge Gerry has also been proposed', 'attributed to James Winthrop'),
    'landholder': ('attributed', 'Oliver Ellsworth', 'Attributed to Oliver Ellsworth; the letters were signed A Landholder', 'attributed to Oliver Ellsworth'),
    'maryland_landholder': ('disputed', 'Daniel of St. Thomas Jenifer; Daniel Carroll; James McHenry; Oliver Ellsworth', "Author disputed; Ford printed it among Oliver Ellsworth's letters, but it is probably by a Maryland writer", 'authorship disputed: Daniel of St. Thomas Jenifer, Daniel Carroll, James McHenry or Oliver Ellsworth'),
    'cato': ('disputed', 'George Clinton; Abraham Yates Jr.; John Williams', 'Author disputed; Ford credited George Clinton, which is unproven', 'authorship disputed: George Clinton, Abraham Yates Jr. or John Williams'),
    'caesar': ('unknown', 'Alexander Hamilton', 'Author unknown; Ford credited Alexander Hamilton, which modern scholarship rejects', 'author unknown; not Alexander Hamilton'),
    'caution': ('attributed', 'Samuel Chase', 'Attributed to Samuel Chase', 'attributed to Samuel Chase'),
    'plain_dealer': ('attributed', 'Spencer Roane', 'Attributed to Spencer Roane', 'attributed to Spencer Roane'),
    'plebeian': ('attributed', 'Melancton Smith', 'Attributed to Melancton Smith', 'attributed to Melancton Smith'),
    'federal_farmer': ('disputed', 'Melancton Smith; Elbridge Gerry; Richard Henry Lee', 'Author disputed; Ford credited Richard Henry Lee, which is doubted; Melancton Smith and Elbridge Gerry have been proposed', 'authorship disputed: Melancton Smith, Elbridge Gerry or Richard Henry Lee'),
}
G9_EXPECTED_PAIRS = {'pg31891': {(row[0], row[2]) for row in FORD_SERIES.values() if row[0] in G9_TITLES} | {('maryland_landholder', 'Maryland Landholder')},
                     'pg47110': {(row[0], row[2]) for row in FORD_PAMPHLETS.values()}}
EXPECTED_PAIRS = {**G8_EXPECTED_PAIRS, **G9_EXPECTED_PAIRS}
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
# The printed newspaper apparatus is provenance, never answer/translation prose.
# JSON in one string keeps this structured provenance valid Pinecone metadata.
G9_APPARATUS_REASONS = frozenset({
    'newspaper masthead', 'newspaper heading', 'dateline', 'dateline (closing)',
    'salutation', 'author signature', 'letter closing', 'printer note', 'cover note',
})
G9_DIVISION_PREFIX = {'cassius':'Cassius','agrippa':'Agrippa','gerry_replies':'Reply','landholder':'Landholder','countryman':'Countryman','citizen_of_new_haven':'Citizen of New Haven','cato':'Cato','caesar':'Caesar','sydney':'Sydney','luther_martin':'Luther Martin'}
FORD_LATER_FABIUS_NOTES = {39,40,41,42,43,44,45,49,52,53,54,55,56,57,60}
FORD_PAGE_MARKER_RE = re.compile(r"\s*\[\d{1,3}\]\s*")
FORD_ROMAN_LABEL_RE = re.compile(r"^(.*?),\s*([IVXL]+)\.$")
FORD_MASTHEAD_RE = re.compile(r"^(?:The )?[A-Z][\w .'’&]+?, \((?:Number|No\.?) [^)]*\)\.?$|^State Gazette Of North Carolina\.$")
FORD_DATE_RE = re.compile(r"^(?:[A-Z][a-z]+, )?(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\.?,? ?)?"
                          r"(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?,? ?)?(?:\d{1,2}(?:st|d|nd|rd|th)?,? ?)?(?:\d{4})?\.?$")
FORD_PRINTER_RE = re.compile(r"^[\[(](?:To be continued|Continued from|Concluded from|Remainder next|We are obliged)[^\])]*[\])]\.?$", re.I)
FORD_SALUTATION_RE = re.compile(r"^(?:To |Mr\.? [A-Z]|Mrs\.? [A-Z]|Gentlemen|Sir|Friends|Fellow|Dear Sir|My Dear|The Honorable)[^“\"]{0,110}[.,:;—-]*$")
# pg31891 notes the authors printed (all others are Ford's, signed "Ed." or not); see the report.
FORD_AUTHORIAL_NOTES = {"pg31891": {"note_5", "note_12", "note_45", "note_49", "note_59", "note_60"}}
FORD_NOTE_49_ED_RE = re.compile(r"\s*\(This note is by the Landholder[^()]*—Ed\.\)")


GRIMKE_LETTER_RE = re.compile(r"^LETTER\s+([IVXL]+)\.\s*(.*?)\.?$")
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
# Equiano's arguments head each chapter in his own (third-person) words; their first clause titles it.
EQUIANO_CHAPTER_RE = re.compile(r'^CHAP(?:TER)?\.?\s+([IVXL]+)\.?$')
# The six papers by other hands that Equiano prints in full, each in its own div.blockquot;
# a marker found in the container's text labels all of its blocks.
EQUIANO_OTHER_HANDS = ("I Robert King, of the parish of St. Anthony",   # deed of manumission, 1766
                       "The bearer hereof, Gustavus Vassa, was my slave",  # Robert King's certificate, 1767
                       "The bearer, Gustavus Vassa, has served me",  # Charles Irving's certificate, 1776
                       "I have resided near seven years on the coast of Africa",  # Matthew Macnamara, 1779
                       "I have resided near five years on Senegambia",  # Thomas Wallace, 1779
                       "Whereas you were directed, by our warrant")  # the Navy Board's warrant, 1787
# Bare text lines (no element) and the exclusion reason recorded for each.
EQUIANO_LINES = {"LIST of SUBSCRIBERS.": "subscriber list", "END OF THE FIRST VOLUME.": "end marker",
                 "VOLUME II": "structural heading", "MISCELLANEOUS VERSES,": "structural heading",
                 "or": "structural heading", ".": "stray punctuation",
                 "THE END.": "end marker",  # stays selected: Chapter XII's notes follow
                 "Transcriber’s Notes": "transcriber note"}
# The lines after which selection pauses, and the reason recorded for what is skipped.
EQUIANO_PAUSES = {"LIST of SUBSCRIBERS.": "subscriber list",
                  "END OF THE FIRST VOLUME.": "Volume II title-page epigraphs (scripture)",
                  "Transcriber’s Notes": "transcriber note"}
EQUIANO_SIGNATURES = {"I am, My Lords and Gentlemen, Your most obedient, And devoted humble servant, "
                      "Olaudah Equiano, or Gustavus Vassa.", "GUSTAVUS VASSA.",
                      "Gustavus Vassa, The Oppressed Ethiopean."}
# Walker's Article subtitles are set in small capitals from lower-case text.
WALKER_ARTICLE_TITLES = {
    "our wretchedness in consequence of slavery.": "Our Wretchedness in Consequence of Slavery",
    "our wretchedness in consequence of ignorance.": "Our Wretchedness in Consequence of Ignorance",
    "our wretchedness in consequence of the preachers of the religion of jesus christ.":
        "Our Wretchedness in Consequence of the Preachers of the Religion of Jesus Christ",
    "our wretchedness in consequence of the colonizing plan.": "Our Wretchedness in Consequence of the Colonizing Plan",
}
# Walker closes with his own hymn, then two hymns he quotes ("—Common Prayer Book.", "Wesley's Collection.").
WALKER_OWN_VERSE = "Oh! thou Alpha and Omega!"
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
# G7. Clifford's volume (Humboldt Library No. 55, New York, 1884) reprints four essays; each is its
# own work, as in Rousseau's volume. The publisher's catalogue, contents and advertisements are not selected.
CLIFFORD_WORKS = {
    "I. ON THE SCIENTIFIC BASIS OF MORALS.": ("scientific_basis_of_morals", "On the Scientific Basis of Morals"),
    "II. RIGHT AND WRONG:": ("right_and_wrong", "Right and Wrong: The Scientific Ground of Their Distinction"),
    "III. THE ETHICS OF BELIEF.": ("ethics_of_belief", "The Ethics of Belief"),
    "IV. THE ETHICS OF RELIGION.": ("ethics_of_religion", "The Ethics of Religion"),
}
# Clifford's section titles run into the first paragraph of their section ("The Tribal Self.—A ...").
# The three numbered ones are the parts of The Ethics of Belief.
CLIFFORD_RUN_INS = ("The Tribal Self", "Approbation and Conscience", "Right and Responsibility",
                    "The Categorical Imperative", "Ethics are based on Uniformity", "The Final Standard",
                    "I. The Duty of Inquiry", "II. The Weight of Authority", "III. The Limits of Inference")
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
                       "content_type", "literary_form", "voice"}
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
# Douglass (pg202 My Bondage and My Freedom). pg202 prints no Part I heading; its
# chapters I-XXI are labelled with the book's own phrase ("my life as a slave", Ch. XXI synopsis).
DOUGLASS_PARTS = ("Life as a Slave", "Life as a Freeman")
# pg202's Appendix has no heading of its own: each speech or letter opens with an h2 whose printed
# title comes first. None marks Rev. Dr. Campbell's reply (his speech, not Douglass's).
DOUGLASS_APPENDIX = {"RECEPTION SPEECH": "Reception Speech", "DR. CAMPBELL’S REPLY": None,
                     "LETTER TO HIS OLD MASTER": "Letter to His Old Master",
                     "THE NATURE OF SLAVERY": "The Nature of Slavery",
                     "INHUMANITY OF SLAVERY": "Inhumanity of Slavery",
                     "WHAT TO THE SLAVE IS THE FOURTH OF JULY?": "What to the Slave Is the Fourth of July?",
                     "THE INTERNAL SLAVE TRADE": "The Internal Slave Trade",
                     "THE SLAVERY PARTY": "The Slavery Party",
                     "THE ANTI-SLAVERY MOVEMENT": "The Anti-Slavery Movement"}
# The occasion lines of seven Appendix headings (all but the letter) run on into the next <p>.
DOUGLASS_OCCASION_TAILS = {"1846", "December 1, 1850", "December 8, 1850", "Rochester, July 5, 1852",
                           "5, 1852", "Society, in New York, May, 1853.", "Anti-Slavery Bodies, in the Winter of 1855."}
# pg202's endnotes by printed number: 1-5 are James McCune Smith's (his Introduction is not selected);
# 10 and 11 speak of "Mr. Douglass" in the third person (the unnamed editor's).
DOUGLASS_EXCLUDED_NOTES = {1: "introduction note (James McCune Smith)", 2: "introduction note (James McCune Smith)",
                           3: "introduction note (James McCune Smith)", 4: "introduction note (James McCune Smith)",
                           5: "introduction note (James McCune Smith)", 10: "editor note", 11: "editor note"}
# Gutenberg transcriber marks, not the 1855 print: 30 "(sic)" and one missing-quote note.
DOUGLASS_TRANSCRIBER_MARKS = ("(sic)", " [“no close”].")
DOUGLASS_REPORTER_LEAD = "Mr. Douglass rose amid loud cheers, and said: "
DOUGLASS_PREFACE_LETTER = "Letter in the Editor's Preface"
DOUGLASS_DATELINES = {"ROCHESTER, N. Y. July 2, 1855."}
DOUGLASS_SIGNATURES = {"FREDERICK DOUGLASS", "FREDERICK DOUGLASS."}
WOLLSTONECRAFT_VERSE = {"id00116", "id00119", "id00142", "id00177", "id00255",
                        "id00267", "id00391", "id00519", "id00814", "id00531"}
WOLLSTONECRAFT_NOTE_RE = re.compile(r"^\(\*?Footnote\.\s*")
# G7. Clarkson's chapter headings are bare "CHAP. I."; his Contents prints each chapter's argument.
CLARKSON_PARTS = {"PART I.": ("Part I", "The History of Slavery"),
                  "PART II.": ("Part II", "The African Commerce, or Slave Trade"),
                  "PART III.": ("Part III", "The Slavery of the Africans in the European Colonies")}
CLARKSON_CHAPTER_RE = re.compile(r"^CHAP\.\s+([IVXL]+)\.$")
CLARKSON_CONTENTS_RE = re.compile(r"^Chap\.\s+([IVXL]+)\.\s+(.*?)\.?$")
# Salutation, signatures and dateline around the dedication and preface: not prose.
CLARKSON_SKIP_LINES = {"MY LORD,": "salutation", "YOUR LORDSHIP'S, MUCH OBLIGED, AND OBEDIENT SERVANT,": "signature",
                       "THOMAS CLARKSON.": "author signature", "LONDON, JUNE 1ST 1786.": "dateline"}
CLARKSON_INLINE = {"i", "b", "a", "sup", "br", "span", "em", "strong"}
CLARKSON_ERRATA_RE = re.compile(r'\(See\s+errata-should be read as "$')


def clarkson_prepare(soup, context):
    """Give pg10611 the structure the parser reads, in place.

    The whole text sits in a one-cell layout table inside div.xhtml_center (read as one title
    block otherwise); verse quotations are bare text runs between paragraphs; notes are
    unmarked blockquotes after an "a#Footnote_N" anchor and a backlink. The Contents' chapter
    arguments are kept in context as chapter titles.
    """
    cell = soup.select_one("div.xhtml_center table.xhtml_table_width td")
    if cell is None:
        return
    layers = [cell]
    while "xhtml_center" not in layers[-1].get("class", []):
        layers.append(layers[-1].parent)
    for layer in layers:
        layer.unwrap()
    titles, part = context.setdefault("clarkson_titles", {}), None
    contents = soup.find(lambda tag: tag.name == "h2" and clean(tag.get_text()) == "CONTENTS.")
    for element in contents.find_all_next(["h2", "h3", "p"]) if contents else []:
        text = clean(element.get_text())
        if element.name == "h3":
            break  # ERRATA ends the Contents
        if text.upper() in CLARKSON_PARTS:
            part = CLARKSON_PARTS[text.upper()][0]
        elif element.name == "p" and (match := CLARKSON_CONTENTS_RE.match(text)):
            titles[part, roman_to_int(match[1])] = match[2]
    for anchor in soup.find_all("a", id=re.compile(r"^Footnote_\d+$")):
        backlink = anchor.find_next_sibling(True)
        note = backlink.find_next_sibling(True) if backlink is not None else None
        if (backlink is None or backlink.name != "a" or "#FNanchor" not in backlink.get("href", "")
                or note is None or note.name != "blockquote"):
            raise ValueError(f"Unexpected Clarkson note layout at {anchor['id']}")
        note["id"] = anchor["id"]
        note["class"] = note.get("class", []) + ["footnote"]
        anchor.decompose()
    for quote in soup.find_all("blockquote"):
        if "footnote" not in quote.get("class", []) and quote.find("br") and not quote.find("p"):
            quote["class"] = quote.get("class", []) + ["poem"]  # Phillis Wheatley's verse, quoted
    # The transcriber wrote the errata's correction into note 107 ('(See errata-should be read as
    # "St. Domingue")'); the printed note reads "St. Dominique", so the insertion goes.
    for node in soup.find_all(string=CLARKSON_ERRATA_RE):
        italic = node.next_sibling
        rest = italic.next_sibling if italic is not None else None
        if getattr(italic, "name", None) != "i" or not str(rest).startswith('")'):
            raise ValueError("Unexpected layout of the transcriber's errata insertion")
        node.replace_with(CLARKSON_ERRATA_RE.sub("", str(node)))
        italic.decompose()
        rest.replace_with(str(rest)[2:])
    body = soup.body or soup
    container = body.find("div", class_="pg_body_wrapper") or body
    run = []
    for child in list(container.children) + [None]:
        if child is not None and (isinstance(child, NavigableString) or child.name in CLARKSON_INLINE):
            run.append(child)
            continue
        words = "".join(node.get_text() if isinstance(node, Tag) and node.name not in {"a", "sup"}
                        else "" if isinstance(node, Tag) else str(node) for node in run)
        if clean(words) and any(isinstance(node, Tag) and node.name == "br" for node in run):
            verse = soup.new_tag("div", attrs={"class": "poem"})
            run[0].insert_before(verse)
            for node in run:
                verse.append(node.extract())
        run = []


def br_lines(element):
    """Text with a line break only where the source has <br>; source wrapping is collapsed."""
    node = strip_navigation(copy(element))
    for br in node.find_all("br"):
        br.replace_with("\x00")
    return "\n".join(line for line in (clean(part) for part in node.get_text().split("\x00")) if line)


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


def douglass_text(element):
    """Douglass's text without the transcriber's marks."""
    text = block_text(element) if is_verse(element) else inline_text(element)
    for mark in DOUGLASS_TRANSCRIBER_MARKS:
        text = text.replace(mark, '')
    return text.removeprefix(DOUGLASS_REPORTER_LEAD)


def g7_text(element, profile):
    """Text of a G7 block without its printed note references and note backlinks."""
    node = copy(element)
    for link in node.find_all('a', href=True):
        classes = link.get('class', [])
        if (profile == 'clifford' and ('noteref' in classes or 'fnarrow' in classes)
                or profile == 'james' and re.fullmatch(r'ch\d+fn\d+(?:text)?', href_fragment(link['href']))):
            link.decompose()
    text = block_text(node) if is_verse(node) else inline_text(node)
    return re.sub(r'\s*\[\s*\]', '', text).strip()  # the brackets of a removed "[N]"


def g9_text(element, profile):
    text = block_text(element) if is_verse(element) or element.name == 'table' else inline_text(element)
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
    return text.strip() if is_verse(element) or element.name == 'table' else clean(text)


def new_text(element, profile):
    if profile in G9_PROFILES:
        return g9_text(element, profile)
    if profile == 'douglass':
        return douglass_text(element)
    if profile in ('clifford', 'james'):
        return g7_text(element, profile)
    if profile == 'walker':
        # Walker's small capitals are emphasis ("are we MEN?"), typed in lower case in the EPUB.
        element = copy(element)
        for caps in element.select('.smcap'):
            caps.replace_with(caps.get_text().upper())
    if element.name == 'table':
        return block_text(element)
    if element.name == 'pre' and profile == 'fuller':
        # Fuller's quoted poems: the chunker strips the first line's indentation, so the block does too.
        return preserved_lines(element).lstrip()
    if element.name == 'pre' and profile in ('critique', 'paine') or 'pre' in element.get('class', []):
        return preserved_lines(element)
    if profile == 'clarkson' and (element.name == 'blockquote' or is_verse(element)) and element.find('br'):
        # Verse, and notes quoting verse, several sources or the colour diagram: the source
        # also wraps long lines, so only <br> may break a line.
        return br_lines(element)
    if is_verse(element):
        return block_text(element)
    if profile == 'grimke' and 'poetry' in element.get('class', []):
        return inline_text(element, preserve_lines=True)
    if profile == 'fuller':
        return FULLER_EDITOR_NOTE_RE.sub('', inline_text(element))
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
    if profile == 'federalist':
        text = FEDERALIST_MARKER_RE.sub('', text).strip()
    if profile == 'briggs':
        text = BRIGGS_GLOSS_RE.sub('', text).strip()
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


def g8_work(state, context, key, author, *, heading=None):
    """A selected G8 work starts with a clean hierarchy and an explicit author."""
    for field in (*LOCATOR_FORMATS, 'dateline', 'section_title', *ATTRIBUTION_KEYS, 'label_is_editorial'):
        state.pop(field, None)
    state.update(work=G8_TITLES[key], work_id=state['source_id'] + ':' + key, author=author)
    if heading:
        state['heading'] = heading
    context['active'] = True


def g8_heading(profile, element, state, context, division):
    """Interpret only the bounded, reviewed selections in the G8 editions."""
    text = inline_text(element)
    upper = text.upper().replace('’', "'")
    if profile == 'constitution':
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
    if profile in {'lapsley', 'briggs'} and context['active']:
        # These editions print some datelines as paragraphs, rather than headings.
        date = re.fullmatch(r'(?:DELIVERED AT COOPER INSTITUTE, NEW YORK, )?([A-Z]+ \d+, 18\d\d)\.?', upper)
        if date:
            state['dateline'] = date[1]
    if profile == 'constitution':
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
    if profile in {'lapsley', 'briggs'} and context['active'] and raw.startswith('[') and raw.endswith(']'):
        return 'interjection/editorial note'
    return None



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


def g9_work(state, context, key, title, author):
    for field in (*LOCATOR_FORMATS, 'dateline', 'section_title', *ATTRIBUTION_KEYS, 'label_is_editorial', 'date_corrected', 'date_note'):
        state.pop(field, None)
    state.update(work=title, work_id=state['source_id'] + ':' + key, author=author)
    if attribution := G9_ATTRIBUTION.get(key):
        state.update(authorship=attribution[0], author_candidates=attribution[1], author_note=attribution[2])


def g9_letter(state, context, key, label, division):
    title, author = G9_TITLES[key], G9_AUTHORS[key]
    g9_work(state, context, key, title, author)
    division(label)
    if label == 'Agrippa XV [second, 25 January 1788]':
        state['label_is_editorial'] = True
    if correction := G9_DATE_CORRECTIONS.get((key,label)):
        if correction[0]:
            state['date_corrected'] = correction[0]
        state['date_note'] = correction[1]
    context.update(current_key=key, letter_head=True, signed=False, fabius_editor=False)


def g9_heading(profile, element, state, context, division):
    text = clean(FORD_PAGE_MARKER_RE.sub(' ',inline_text(element)))
    upper = text.upper()
    if profile == 'ford_essays':
        if element.name == 'h1':
            if upper in FORD_SERIES:
                key,title,author,sigs = FORD_SERIES[upper]
                context.update(series_key=key, signatures=sigs, labels=Counter(), outside_scope=key not in G9_TITLES)
                g9_work(state,context,key,title,author if key in G9_TITLES else None)
                context.update(active=False,skip_reason='outside G9 scope (owner decision D1)' if context['outside_scope'] else 'publication line (Ford)')
            elif upper in G9_OUTSIDE_SCOPE:
                key = G9_OUTSIDE_SCOPE[upper]
                g9_work(state,context,key,key.replace('_',' ').title(),None)
                context.update(series_key=key,active=False,outside_scope=True,signatures=(),
                               skip_reason='outside G9 scope (owner decision D1)')
            elif upper in ('CONTENTS','INTRODUCTION.','BIBLIOGRAPHY.','INDEX.'):
                context.update(active=False,skip_reason=f"{upper.rstrip('.').lower()} (Ford)",signatures=(),outside_scope=False)
                state['work_id'] = state['source_id'] + ':main'
                for field in (*LOCATOR_FORMATS, 'date_corrected', 'date_note'):
                    state.pop(field, None)
            elif upper == 'FOOTNOTES':
                context.update(active=False,skip_reason='notes area',outside_scope=False)
                state['work_id'] = state['source_id'] + ':main'
                for field in (*LOCATOR_FORMATS, 'date_corrected', 'date_note'):
                    state.pop(field, None)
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
        context.update(signatures=signatures,pamphlet=key)
    elif element.name == 'h1':
        context.update(active=False,skip_reason='title page (Ford)')
    elif element.name == 'h2':
        context.update(active=False,skip_reason='notes area' if upper.startswith('FOOTNOTES') else {'PREFACE.':'preface (Ford)','CONTENTS.':'contents','INDEX.':'index (Ford)'}.get(upper,'bibliography and reference list (Ford)'),signatures=())
        state['work_id'] = state['source_id'] + ':main'
        for field in (*LOCATOR_FORMATS, 'date_corrected', 'date_note'):
            state.pop(field, None)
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
    if upper in FORD_SIGNATURES or upper in sigs:
        if upper not in sigs:
            raise ValueError(f'Signature {raw} does not belong to {state["work_id"]}')
        context.update(signed=True, letter_head=False)
        return 'author signature'
    if not context.get('letter_head') and len(raw)<75 and any(c.isdigit() for c in raw) and (FORD_DATE_RE.fullmatch(raw) or re.fullmatch(r'[A-Z][a-z]+, (?:Oct|October|January)[^.]*\d{4}\.',raw)):
        g9_dateline(state, context, raw)
        return 'dateline (closing)'
    if context.get('signed') and len(raw) < 60 and (FORD_DATE_RE.match(raw) or re.match(r'^[A-Z][a-z]+, [A-Z][a-z]+\.? \d', raw)):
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
            context['masthead'] = raw.rstrip('.')
            return 'newspaper masthead'
        if len(raw) < 60 and FORD_DATE_RE.match(raw) and any(ch.isdigit() for ch in raw) or re.fullmatch(r'[A-Z][a-z]+, (?:Oct|October|January)[^.]*\d{4}\.', raw):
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
        return 'keep' if set(ids) & FORD_AUTHORIAL_NOTES['pg31891'] else 'editor note (Ford)'
    number=int(re.search(r'Footnote_(\d+)',next(i for i in ids if re.search(r'Footnote_\d+',i)))[1])
    if number in FORD_LATER_FABIUS_NOTES:
        return 'added in the 1797 edition'
    text = re.sub(r'^\S*\s*\d+\s*', '', raw).strip()
    if text.startswith('[') and text.endswith(']'):
        return 'editor note (Ford)'
    if text.startswith('The candid Reader will suppose Mr. Wilson'):
        return "editor note (1787 printer)"
    return 'keep'


def attribution_locator_note(profile, state):
    if profile == 'federalist' and state.get('authorship'):
        return ('printed as by Madison, with Hamilton' if state['authorship']=='joint'
                else 'authorship disputed: Madison or Hamilton')
    if profile in G9_PROFILES and state.get('authorship'):
        if not state.get('division'):
            raise ValueError(f'Attributed G9 work has no division: {state["work_id"]}')
        return G9_ATTRIBUTION[state['work_id'].split(':',1)[1]][3]
    return None
# ----------------------------------- end G9 profiles -----------------------------------------


def profile_heading(profile, element, state, context):
    """Interpret only the printed structures supported by each source edition."""
    text = inline_text(element)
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
    if profile in G8_PROFILES:
        return g8_heading(profile, element, state, context, division)
    if profile in G9_PROFILES:
        return g9_heading(profile, element, state, context, division)
    if profile == 'walker' and context.get('garnet'):
        if upper == 'ADDRESS TO THE SLAVES OF THE U.S.':
            division()
            state['heading'] = 'Address'
        elif context['active']:
            raise ValueError(f'Unexpected Garnet heading: {text}')
        return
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
            state.pop('dateline', None)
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
    if profile == "fuller" and element.name == "pre" or profile == "grimke" and "poetry" in element.get("class", []):
        return "verse"
    if (element.name == "table" or "pre" in element.get("class", [])
            or element.name == "pre" and profile in {"critique", "hobbes", "paine"}):
        return "table"
    return "prose"


def block_voice(profile: str, element: Tag, state: dict, text: str, context: dict) -> str | None:
    """The G7 voice of a selected block (VOICE_PREFIXES), or None for the author's own words.
    Every profile before G7 returns None."""
    if profile in G8_PROFILES and (element.find_parent('blockquote') is not None
                                 or text.startswith(('"', '“')) and double_quoted_share(text) >= 0.9):
        return 'quotation'
    if profile in G9_PROFILES and state.get('work_id')=='pg47110:aristides' and text.startswith(('“Art. I, sect. 4.', 'Art. I, sec. 8, par. the last.')):
        return 'quotation'
    if profile in G9_PROFILES and (element.find_parent(class_='tei-quote') is not None
                                 or 'tei-quote' in element.get('class', [])
                                 or double_quoted_share(text) >= 0.9):
        return 'quotation'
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
    if profile == "fuller" and fuller_quotation(element, text, context):
        return 'quotation'
    if profile in QUOTED_VERSE_PROFILES and content_type(element, profile) == "verse" and text != DOUGLASS_OWN_VERSE:
        return 'quotation'
    return None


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
    g9_source = source_id in G9_EXPECTED_PAIRS and PROFILES.get(source_id)==profile
    if not titles or not creators and not g9_source:
        raise ValueError(f"Missing author/work metadata: {path}")
    author = clean(creators[0][0]) if creators else None  # G9: Ford is only a dc:contributor
    collection = TITLE_OVERRIDES.get(source_id, clean(titles[0][0]))
    author = AUTHOR_OVERRIDES.get(source_id, author)
    if source_id in {'pg1404', 'pg45205', 'pg48364'} or g9_source:
        author = None  # only an explicit selected-paper/work boundary may supply it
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
    if profile == "equiano":
        state["volume"] = "Volume I"  # "VOLUME II" (bare text) switches it
    active, paragraph = False, 0
    last_doc = None
    note_owner = None
    hume_note_open = False
    spinoza_markers, spinoza_last_note_owner = {}, None
    federalist_markers, federalist_note_labels = {}, {}

    def exclude(reason, href, position, text, owner_metadata=None):
        entry = {"reason": reason, "source_href": href,
                 "source_block": position, "preview": clean(text)[:100]}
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
        meta = dict(metadata)
        if source_id in EXPECTED_PAIRS:
            pair = (meta['work_id'].split(':', 1)[1], meta.get('author'))
            if pair not in EXPECTED_PAIRS[source_id]:
                raise ValueError(f'Unattributed/undeclared selected block at {href}:{position}: {pair}')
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
        if profile == 'clarkson':
            clarkson_prepare(soup, context)
        if profile in G9_PROFILES:
            ford_prepare(soup, context, profile)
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
            if kind == 'body' and profile == 'douglass' and upper.startswith('TO HONORABLE GERRIT SMITH'):
                reset('division', 'part', 'chapter', 'chapter_title', 'heading', 'subheading')
                state['heading'] = 'Dedication'
                active = context['active'] = True
            if kind == 'body' and profile == 'douglass' and raw in DOUGLASS_DATELINES:
                # Douglass's letter in the Editor's Preface starts here.
                active = context['active'] = state.get('heading') == DOUGLASS_PREFACE_LETTER
                exclude('letter dateline', href, position, raw)
                continue
            if kind == 'body' and profile == 'equiano' and upper.startswith('TO THE LORDS SPIRITUAL AND TEMPORAL'):
                reset('chapter', 'chapter_title', 'heading')
                state['heading'] = 'Dedication to the Parliament of Great Britain'
                active = context['active'] = True
                exclude('dedication address', href, position, raw)
                continue
            if kind == 'body' and profile == 'walker' and active and upper == 'AN ADDRESS':
                g8_work(state, context, 'garnet_address', 'Henry Highland Garnet')
                active = context['active'] = False
                context.pop('skip_reason', None)
                context['garnet'] = True
                exclude('Garnet title block', href, position, raw)
                continue
            if kind == 'body' and profile == 'walker' and context.get('garnet'):
                if upper == 'PREFACE.':
                    state['heading'] = 'Preface (1848)'
                    active = context['active'] = True
                    exclude('structural heading', href, position, raw)
                    continue
                if upper in {'H.H.G.', 'TROY, N.Y., APRIL 15, 1848.', 'BRETHREN AND FELLOW CITIZENS:'}:
                    exclude('salutation' if upper.startswith('BRETHREN') else 'signature/dateline', href, position, raw)
                    continue
            if kind == 'body' and profile == 'walker' and not active and raw == "WALKER'S" and context.get('skip_reason'):
                context['skip_reason'] = "the Appeal's title page"  # after Garnet's sketch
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
            if kind == "text" and profile == 'equiano' and raw in EQUIANO_LINES:
                if raw in EQUIANO_PAUSES:
                    active = context['active'] = False
                    context['skip_reason'] = EQUIANO_PAUSES[raw]
                elif raw == 'VOLUME II':
                    state['volume'] = 'Volume II'
                elif raw == 'MISCELLANEOUS VERSES,':
                    state['heading'] = 'Miscellaneous Verses'  # its "or" and subtitle follow
                    context['verse_title'] = True
                exclude(EQUIANO_LINES[raw], href, position, raw)
                continue
            if kind == "text" and active and profile == 'james' and not raw.strip('* '):
                exclude('asterisks (break in a quoted poem)', href, position, raw)
                continue
            if kind == 'text' and profile == 'briggs' and raw == '*':
                exclude('omission marker (abridged by the editor)', href, position, raw)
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
            if profile == 'clarkson' and active and upper in CLARKSON_SKIP_LINES:
                exclude(CLARKSON_SKIP_LINES[upper], href, position, raw)
                continue
            if profile == 'james' and active and upper.startswith('HARVARD UNIVERSITY, CAMBRIDGE'):
                exclude('place and date line', href, position, raw)  # under the Preface
                continue
            if profile == 'milton' and element.name == 'pre' and 'EURIPID' in upper:
                exclude('epigraph', href, position, raw)  # Milton's English for Euripides on the title page
                continue
            if profile == 'novanglus' and kind == 'note':
                targets = [href + '#' + ident for ident in anchor_ids(element)]
                if any(target in references for target in targets):
                    if 'NOTE BY THE PUBLISHERS' in upper:
                        exclude('publisher note', href, position, raw)
                    else:
                        notes.append((element, href, position, None))
                else:
                    exclude('unselected note', href, position, raw)
                continue
            if profile in G9_PROFILES and kind == 'note':
                verdict = g9_note(profile, element, source_id, references, href, raw)
                if verdict == 'keep':
                    notes.append((element, href, position, None))
                else:
                    owner = next((references[href + '#' + ident] for ident in anchor_ids(element)
                                  if href + '#' + ident in references), None)
                    exclude(verdict, href, position, raw, owner.metadata if owner is not None else None)
                continue
            if profile == 'federalist' and active:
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
            if profile in G8_PROFILES:
                reason = g8_body(profile, element, state, context, raw)
                active = context['active']
                if reason:
                    exclude(reason, href, position, raw)
                    continue
            if profile in G9_PROFILES:
                reason = g9_body(profile, element, state, context, raw)
                if reason:
                    exclude(reason, href, position, raw)
                    continue
            if not active:
                exclude(context.get('skip_reason') or "unselected front matter/editorial/appendix", href, position, raw)
                continue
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
                        active = context['active'] = False  # the editor closes the preface
                    exclude('author signature', href, position, raw)
                    continue
                if state.get('division') == 'Appendix' and raw.startswith('[') and raw.endswith(']'):
                    exclude('editor note', href, position, raw)  # "[After an eloquent ... exposition ...]"
                    continue
                if context.get('notes_area'):
                    if 'foot' in element.get('class', []):
                        context['open_note'] = number = int(re.match(r'\d+', raw)[0])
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
            if profile == 'clifford' and (run_in := next((t for t in CLIFFORD_RUN_INS if raw.startswith(t + '.—')), None)):
                state['part'] = run_in  # the paragraph keeps its printed run-in title
            if profile == 'james' and raw.startswith('NOTE.—'):
                state['part'] = 'Note'  # James's own note closing On Some Hegelisms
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
            if profile in ('clifford', 'james') or source_id in EXPECTED_PAIRS:
                label_path += (state['work_id'],)  # an essay is a work, so its paragraphs count from 1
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
            if owner is None and ("note" in element.get("class", []) or profile in {"wollstonecraft", "groundwork", "spinoza", "federalist"}):
                owner = preceding
            if owner is None and profile == 'hume' and source_id == 'pg4320':
                owner = preceding
            if (owner is None and profile in ('mill', 'paine') and 'foot' in element.get('class', [])
                    and element.find('a', href=True) is None):
                owner = previous_owner  # an unnumbered paragraph continues the note before it
            if (owner is None and profile in ('clifford', 'james') and 'footnote' in element.get('class', [])
                    and element.find('a', href=True) is None and not ids):
                owner = previous_owner  # a note's second paragraph carries no number or link
            previous_owner = owner
            if owner is None:
                pending.append((element, href, position, preceding))
                continue
            text = selected_text(element, profile)
            if profile in ('tms', 'voltaire'):
                text = re.sub(r'^\d+\.?\s+', '', text, count=1)  # the printed note number
            if profile in ('paine', 'douglass') and 'foot' in element.get('class', []):
                text = MILL_ENDNOTE_OPEN.sub('', text, count=1).removesuffix(']').rstrip()
            if profile == 'mill':
                text = text.removeprefix(': ')
                if 'foot' in element.get('class', []):
                    text = MILL_ENDNOTE_OPEN.sub('', text, count=1).removesuffix(']').rstrip()
            if profile == 'hume' and source_id == 'pg4320':
                text = HUME_NOTE_OPEN.sub('', text, count=1).removesuffix(']').rstrip()
            if profile == 'federalist':
                text = re.sub(r'^(?:PUBLIUS\s+)?\d*\.?\s*', '', text, count=1)
            if not text:
                raise ValueError(f"Empty selected note: {href}:{position}")
            meta = {k: v for k, v in owner.metadata.items() if k not in BLOCK_ONLY_METADATA}
            label = next((ident for ident in ids if "footnote" in ident.lower()), f"block {position}")
            if profile == 'douglass':
                label = re.search(r'\d+', element.get_text())[0]  # the printed note number
            if profile == 'federalist':
                label = str(federalist_note_labels[href, position])
            if profile in G9_PROFILES:
                label = re.search(r'\d+', next(i for i in ids if re.search(r'(?:note|Footnote)_\d+', i)))[0]
            owner_locator = owner.metadata['locator'].removeprefix(VOICE_PREFIXES.get(owner.metadata.get('voice'), ''))
            meta.update(locator=f"Note {label} to {owner_locator}",
                        reference_block_id=owner.metadata["block_id"])
            if is_wollstonecraft_verse(profile, element):
                meta['literary_form'] = 'verse'
            doc = make_doc(element, text, href, position, meta, "note")
            documents.append(doc)
            register(element, href, doc)
        if len(pending) == len(notes):
            raise ValueError(f"Unresolved selected notes: {[(h, p) for _, h, p, _ in pending]}")
        notes = pending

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
            raise ValueError(f'Missing or undeclared work/author pairs for {source_id}: {pairs}')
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


def parse_locke(path: str) -> list[Document]:
    """Compatibility entry point; the extraction mechanics are shared."""
    return parse_epub(path, "treatise")


if __name__ == "__main__":
    docs = parse_locke("pg7370.epub")
    print(f"Parsed {len(docs)} blocks")
    for doc in docs[:2] + docs[-2:]:
        print(doc.metadata, doc.page_content[:90])
