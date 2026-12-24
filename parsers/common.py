"""Constants and helpers shared by the parser; every book rule not yet in its own profile module.
Moved verbatim from parsers/__init__.py (HOOKS.md §2)."""

import posixpath
import re
from collections import Counter
from copy import copy

from bs4 import NavigableString, Tag

from .blocks import anchor_ids
from .text import (
    block_text,
    clean,
    href_fragment,
    inline_text,
    is_verse,
    roman_to_int,
    verse_or_inline,
)
from .works import G8_TITLES, LOCATOR_FORMATS, g9_work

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
FEDERALIST_DISPUTED = (*range(49, 59), 62, 63)
FEDERALIST_JOINT = (18, 19, 20)
FEDERALIST_MARKER_RE = re.compile(r"\(E?\d{1,2}\)")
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
G9_OUTSIDE_SCOPE = {
    'CURSORY REMARKS BY HUGH HENRY BRACKENRIDGE.': 'cursory_remarks',
    'LETTER OF A FRIEND TO THE CONSTITUTION, WRITTEN BY DANIEL CARROLL.': 'friend_to_the_constitution',
    'LETTER OF A STEADY AND OPEN REPUBLICAN, WRITTEN BY CHARLES PINCKNEY.': 'steady_republican',
}
G9_EXPECTED_PAIRS = {'pg31891': {(row[0], row[2]) for row in FORD_SERIES.values()} | {('maryland_landholder', G9_AUTHORS['maryland_landholder'])},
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
FORD_LONG_DATE_RE = re.compile(r"[A-Z][a-z]+, (?:Oct|October|January)[^.]*\d{4}\.")  # use with fullmatch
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


def douglass_text(element):
    """Douglass's text without the transcriber's marks."""
    text = verse_or_inline(element)
    for mark in DOUGLASS_TRANSCRIBER_MARKS:
        text = text.replace(mark, '')
    return text.removeprefix(DOUGLASS_REPORTER_LEAD)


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


def is_run_in(element, raw):
    classes = set(element.get('class', []))
    return element.name == 'p' and not classes & {'poem', 'letter', 'noindent', 'footnote'} and (
        'center' in classes or raw.isupper() and len(raw.split()) <= 12)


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


def gutenberg_id(identifiers, path):
    """The first Gutenberg number in any dc:identifier. Only a book with no dc:identifier at all falls
    back to its file name (never a directory name); a non-Gutenberg identifier is an error."""
    for value in [value for value, _ in identifiers] or [posixpath.basename(str(path))]:
        if match := re.search(r"(?:gutenberg\.org/(?:ebooks/)?|pg)(\d+)", value):
            return "pg" + match[1]
    raise ValueError(f"No stable Gutenberg source identifier: {path}")
