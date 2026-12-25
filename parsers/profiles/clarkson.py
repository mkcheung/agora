"""Profile `clarkson`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: clarkson_prepare, CLARKSON_SKIP_LINES, CLARKSON_CHAPTER_RE, CLARKSON_PARTS, CLARKSON_ERRATA_RE, CLARKSON_INLINE, CLARKSON_CONTENTS_RE."""

import re

from bs4 import NavigableString, Tag

from ..text import br_lines, clean, is_verse, roman_to_int
from .base import PASS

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


def prepare(soup, context):
    clarkson_prepare(soup, context)


def after_heading(run, kind, element, raw, upper, href, position, last_doc):
    profile, context, exclude = run.profile, run.context, run.exclude
    if profile == 'clarkson' and context['active'] and upper in CLARKSON_SKIP_LINES:
        exclude(CLARKSON_SKIP_LINES[upper], href, position, raw)
        return True


def heading(element, state, context, text, upper, chapter, clear, division):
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


def text_br(element, profile):
    if profile == 'clarkson' and (element.name == 'blockquote' or is_verse(element)) and element.find('br'):
        # Verse, and notes quoting verse, several sources or the colour diagram: the source
        # also wraps long lines, so only <br> may break a line.
        return br_lines(element)
    return PASS
