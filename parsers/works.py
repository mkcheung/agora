"""Starting a new work inside a multi-work G8/G9 book, and the tables it reads.
Moved verbatim from parsers/__init__.py."""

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
ATTRIBUTION_KEYS = ("authorship", "author_candidates", "author_note")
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
# Locator components in order, with how each one is printed.
LOCATOR_FORMATS = {"division": "{}", "volume": "{}", "book": "{}", "part": "{}",
                   "chapter": "Chapter {}", "heading": "{}", "section": "§{}"}
# What a new G8/G9 work must not inherit from the work before it (the union of the two former lists).
WORK_START_FIELDS = (*LOCATOR_FORMATS, 'dateline', 'section_title', *ATTRIBUTION_KEYS, 'label_is_editorial',
                     'date_corrected', 'date_note')


def g8_work(state, context, key, author, *, heading=None):
    """A selected G8 work starts with a clean hierarchy and an explicit author."""
    for field in WORK_START_FIELDS:
        state.pop(field, None)
    state.update(work=G8_TITLES[key], work_id=state['source_id'] + ':' + key, author=author)
    if heading:
        state['heading'] = heading
    context['active'] = True


def g9_work(state, key, title, author):
    for field in WORK_START_FIELDS:
        state.pop(field, None)
    state.update(work=title, work_id=state['source_id'] + ':' + key, author=author)
    if attribution := G9_ATTRIBUTION.get(key):
        state.update(authorship=attribution[0], author_candidates=attribution[1], author_note=attribution[2])
