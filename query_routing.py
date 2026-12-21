"""Small, deterministic G9 routing corrections; never answers an authorship question.

The model still classifies scope and the general request. These rules correct
known name collisions using the user's words, without loading the corpus.
"""
import re
from copy import deepcopy
from functools import cache
from pathlib import Path

PROMPT = Path(__file__).resolve().parent / "system_prompts" / "classify_request.md"


def _has(text: str, phrase: str) -> bool:
    return bool(re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text))


def _fold(text: str) -> str:
    return re.sub(r"\s+", " ", text.casefold().replace("’", "'").replace("æ", "ae")).strip()


@cache
def listed_works() -> tuple[tuple[str, str], ...]:
    """(author line, exact title) for each readable work in the classifier prompt's list.

    tests/test_query_lists.py keeps that list equal to the corpus, titles and authors alike.
    """
    lines = PROMPT.read_text(encoding="utf-8").split("Only these works can be read.", 1)[1].splitlines()
    works = []
    for line in lines[2:]:  # the rest of the header sentence
        line = line.strip()
        if not line.startswith("- "):
            break
        author, title = line[2:].split(": ", 1)
        works.append((author, title.split(" (", 1)[0]))
    if not works:
        raise ValueError(f"No readable works listed in {PROMPT}")
    return tuple(works)


# A plain read request and nothing else: the whole message must be
#   [please] read|translate [SECTION [, its title] of|from|in] [AUTHOR's] TITLE [by AUTHOR] [, SECTION] [in modern English]
# where AUTHOR, if given, is one of the work's own authors, by full name or surname. The whole-message match,
# not the author, is what keeps out titles inside other requests. Two adversarial reviews shaped the SECTION
# slot: a numbered or ordinal section only, no free words before it ("the lost chapters of"), no "no" as a
# keyword ("Rights of Man, no, the age of reason"), and no free text after the title ("…, chapter 1, but
# from the first treatise instead"). A section's own title is allowed only before "of" ("chapter 10, Life
# in Baltimore, of …"), has no apostrophe, and refuses words that reject or redirect the request.
# Anything else is left to the model.
_PLEASE = r"(?:(?:please|could you|would you|can you|i want to|i'd like to)\s+)*"
_VERB = r"(?:read|translate|modernize|modernise)"
_ROMAN = r"(?=[ivxl])(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})"  # 1 to 99: "chapter mix" and "number di" are words
_NUM = rf"(?:[0-9]+|{_ROMAN})(?![\w])"
_RANGE = rf"{_NUM}(?:\s*(?:-|–|to|and)\s*{_NUM})?"
_ORDINAL = (r"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth"
            r"|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|last)")
_KEY = r"(?:chapters?|parts?|books?|sections?|letters?|articles?)"
_SECTION = (rf"(?:(?:the\s+)?{_ORDINAL}\s+{_KEY}|{_KEY}\s+{_RANGE}|(?:no\.?|numbers?)\s*{_RANGE}"
            r"|(?:the\s+)?(?:appendix|preface|introduction))")
_REDIRECT = (r"not|no|but|instead|mean|meant|actually|rather|other|another|edition|version|translation|reply"
             r"|response|answer|same|different|wrong|lost|missing|forged|unpublished")
_SECTION_TITLE = r",\s+(?P<section_title>[a-z][a-z \-]{0,60}?),?"
_TAIL = r"(?:\s+(?:in|into)\s+modern\s+(?:english|prose))?(?:,?\s+please)?[.!?]*"
# Titles that, alone, could as well mean another writer's work (Jefferson's First Inaugural Address, the
# Roman Caesar's letters, Mallock's Is Life Worth Living?): these fill only with their author named.
NEEDS_AUTHOR = frozenset({
    "The First Inaugural Address", "The Second Inaugural Address", "Is Life Worth Living?",
    "The Letters of Caesar", "The Letters of Cassius", "The Letters of Agrippa", "The Letters of Sydney",
    "The Letters of Fabius", "The Letters of a Countryman", "The Letters of a Citizen of New Haven",
    "The Letters of a Landholder", "The Letters of Cato to the Citizens of New York",
    "The Letter of a Plain Dealer", "A Letter of Caution", "Speech on the Federal Constitution",
    "Letter on the Federal Constitution", "Objections to the Proposed Federal Constitution",
})


def _surname(name: str) -> str | None:
    """The last word of a name that is a word ("Yates" for "Abraham Yates Jr."); none for "Federal Convention of 1787"."""
    words = [w for w in _fold(name).replace(",", " ").split() if w.rstrip(".") not in {"jr", "sr"}]
    return words[-1] if words and words[-1].isalpha() else None


def _plain_read_of(text: str, title: str, writers: list[str], *, needs_author: bool = False,
                   inside_longer: bool = False) -> bool:
    names = {_fold(name) for name in writers} | {s for s in map(_surname, writers) if s}
    author = "(?:" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + ")"
    article = "" if title.startswith("the ") else r"(?:the\s+)?"
    lead = rf"(?:(?P<lead>{_SECTION})(?:{_SECTION_TITLE})?,?\s+(?:of|from|in)\s+)?"
    match = re.fullmatch(
        rf"{_PLEASE}{_VERB}\s+{lead}(?:(?P<owner>{author})(?:'s|')\s+)?"
        rf"{article}{re.escape(title)}(?:\s+by\s+(?P<by>{author}))?(?:,?\s+(?P<trail>{_SECTION}))?{_TAIL}", text)
    if not match:
        return False
    if needs_author and not (match["owner"] or match["by"]):
        return False
    # "the preface of The Will to Believe": a part of the longer listed title (the volume), not the essay
    if inside_longer and (match["lead"] or match["trail"]):
        return False
    return not re.search(rf"\b(?:{_REDIRECT})\b", match["section_title"] or "")


def named_listed_work(question: str, corpus_authors: tuple[str, ...]) -> tuple[str, list[str]] | None:
    """The one listed work that a plain read request names by its exact title, with or without its author.

    "Translate chapter 10 of Frederick Douglass's My Bondage and My Freedom", "…of Douglass's My Bondage and
    My Freedom" and "…of My Bondage and My Freedom" qualify; a title merely found in the message does not
    ("Wollstonecraft's reply to Edmund Burke's Reflections…", "the Declaration of the Rights of Man",
    "Brutus, answered … in The Weakness of Brutus Exposed"). A named author must be the work's own: "Henry
    James's The Will to Believe" is left to the model. Anything else, including two works that both
    qualify, is left to the model, as the prompt's own rule (identify the work from its title) intends.
    """
    text = _fold(question)
    found = {}
    titles = [_fold(t) for _, t in listed_works()]
    for author_line, title in listed_works():
        writers = [name for name in corpus_authors if name in author_line]
        longer = any(other != _fold(title) and other.startswith(_fold(title)) for other in titles)
        if writers and _plain_read_of(text, _fold(title), writers, needs_author=title in NEEDS_AUTHOR,
                                      inside_longer=longer):
            found[title] = writers
    if len(found) != 1:
        return None
    return next(iter(found.items()))


def _names_only(decision: dict, writers: list[str]) -> bool:
    """True when the decision names no thinker other than these writers."""
    return set(decision.get("authors") or ()) <= set(writers) and not decision.get("other_thinkers")


def normalize_g9_routes(question: str, decision: dict, *, corpus_authors: tuple[str, ...]) -> dict:
    """Return a separate decision, preserving scope denials and unrelated routes.

    Corpus membership and authorship are different: retaining Hamilton as a
    named search target says nothing about who wrote the Caesar letters.

    One exception to preserving scope denials: a plain read request for a listed work by its exact title.
    The prompt says every listed work counts as philosophical and "Read <work>" is a request to read; the
    model denied either only because it took the work for an unavailable one.
    """
    result = deepcopy(decision)
    # A plain read request whose work the model left out although the message gives a listed work's exact
    # title (it has read My Bondage and My Freedom as Douglass's unavailable Narrative, sometimes also
    # calling it out of scope or not a request to read). The whole message must be the request, so a
    # question that mentions a title is never matched. This runs first, so the unavailable-work rules
    # below still override it. When the model also said it is not a request to read, it is corrected only
    # if it named no thinker besides the work's writers: naming someone else is a different decision.
    if not result.get("work_to_translate"):
        named_work = named_listed_work(question, corpus_authors)
        if named_work and (result.get("is_translation_job") or _names_only(result, named_work[1])):
            title, writers = named_work
            result.update(is_philosophical=True, is_translation_job=True, work_to_translate=[title], authors=writers,
                          reason=f"A request to read {title}, named by its exact title.")
    if not result.get("is_philosophical"):
        return result
    text = re.sub(r"\s+", " ", question.casefold().replace("’", "'").replace("æ", "ae")).strip()
    available = set(corpus_authors)
    authors = list(result.get("authors", []))
    outside = list(result.get("other_thinkers", []))

    # Full names are authoritative. A unique corpus surname is NOT enough:
    # Milton Friedman, Henry James and Alice Walker have corpus namesakes.
    def explicitly_named(name):
        for match in re.finditer(r"(?<!\w)" + re.escape(name) + r"(?!\w)", question, re.IGNORECASE):
            following = re.match(r"\s+([A-Z][a-z]+)", question[match.end():])
            if not following:
                return True
        return False

    named = {name for name in corpus_authors if explicitly_named(name)}

    def unqualified_alias(alias, canonical):
        if canonical in named:
            return True
        if _has(text, canonical.casefold()):
            return False  # A longer name such as Alexander Hamilton Smith.
        if any(name != canonical and _has(name.casefold(), alias)
               and _has(text, name.casefold()) for name in outside):
            return False  # Preserve an explicit model-resolved namesake.
        return _has(text, alias)

    for alias, name in (("hobbes", "Thomas Hobbes"), ("locke", "John Locke")):
        if unqualified_alias(alias, name) and name in available:
            named.add(name)
    if unqualified_alias("hamilton", "Alexander Hamilton") and not _has(text, "william hamilton") and "Alexander Hamilton" in available:
        named.add("Alexander Hamilton")

    changed = False

    def fix(*, remove=(), add=(), external=(), remove_external=()):
        nonlocal authors, outside, changed
        changed = True
        authors = [name for name in authors if name not in remove or name in named]
        outside = [name for name in outside if name not in remove_external]
        for name in (*add, *sorted(named)):
            if name in available and name not in authors:
                authors.append(name)
        for name in external:
            if name not in outside:
                outside.append(name)

    cato_letters = bool(re.search(r"\bcato'?s letters\b", text))
    brutus = _has(text, "brutus") and not any(_has(text, n) for n in ("marcus brutus", "decimus brutus"))
    weakness = _has(text, "the weakness of brutus exposed")
    read = bool(re.match(r"^(?:(?:please|could you|would you|can you)\s+)*(?:read|translate|modernize|modernise)\b", text))

    if read:
        # Never offer an unavailable work, including when the model substituted
        # a related corpus work. Existing reader resolution handles mixed scopes.
        target = re.sub(r"^(?:(?:please|could you|would you|can you)\s+)*(?:read|translate|modernize|modernise)\s+", "", text)
        first_unavailable = re.search(r"\bcato'?s letters\b|\bbrutus\b", target)
        prefix = target[:first_unavailable.start()].strip() if first_unavailable else ""
        unavailable_first = first_unavailable and bool(re.fullmatch(r"(?:(?:the )?(?:works|writings|letters)(?: of)?|the)?", prefix))
        if (cato_letters or brutus) and unavailable_first:
            result.update(is_translation_job=True, work_to_translate=[], sections_to_translate=[])
            result["reason"] = "The requested work is not available for reading in this corpus."
            fix(remove=("New York Cato",) if cato_letters else ("Noah Webster", "Pelatiah Webster", "Abraham Yates Jr."))
        elif re.fullmatch(r"(?:(?:please|could you|would you|can you)\s+)*(?:read|translate)\s+(?:the\s+)?landholder\s+(?:letter\s+)?x[.!?]?", text):
            result.update(is_translation_job=True, work_to_translate=["The Letters of a Landholder"], sections_to_translate=["Letter X"])
            fix(remove=("Maryland Landholder",), add=("Oliver Ellsworth",))
        else:
            return result
        # Reading unavailable books does not request a web answer.
        outside = [n for n in outside if n not in {"Brutus", "Cato's Letters"}]
    elif result.get("is_translation_job"):
        return result
    else:
        if cato_letters:
            fix(remove=("New York Cato", "George Clinton"), external=("Cato's Letters",))

        roman_agrippa = re.search(r"\b(?:marcus(?: vipsanius)?|herod|menenius|cornelius) agrippa\b", text)
        if roman_agrippa:
            label = roman_agrippa.group().title()
            fix(remove=("James Winthrop",), external=(label,))
        elif _has(text, "agrippa") and not re.search(r"\b(?:augustus|rome|roman|consul|cleopatra|renaissance|magic|magician|judea|herod)\b", text) and not any("agrippa" in name.casefold() and name.casefold() != "agrippa" for name in outside):
            fix(add=("James Winthrop",), remove_external=("Agrippa", "James Winthrop"))

        if _has(text, "julius caesar"):
            fix(remove=("New York Caesar", "Alexander Hamilton"), external=("Julius Caesar",))
        for first in ("Algernon", "Philip"):
            if _has(text, f"{first.casefold()} sidney"):
                fix(remove=("Abraham Yates Jr.", "Robert Yates"), external=(f"{first} Sidney",))
        if _has(text, "martin luther"):
            if re.search(r"\bmartin luther king\b", text):
                fix(remove=("Luther Martin",), external=("Martin Luther King Jr.",))
            else:
                fix(remove=("Luther Martin",), external=("Martin Luther",))

        webster = _has(text, "webster")
        full_websters = [n for n in ("Noah Webster", "Pelatiah Webster") if _has(text, n.casefold())]
        # Do not reinterpret Daniel Webster as either corpus Webster.
        ratification_webster = (webster or weakness) and not _has(text, "daniel webster")
        if ratification_webster and brutus:
            selected = full_websters or (["Pelatiah Webster"] if weakness else ["Noah Webster", "Pelatiah Webster"])
            reply_only = weakness or bool(re.search(r"\bwebster(?:'s)?\s+(?:(?:did|does|would|had|has)\s+)?(?:answers?|answered|repl(?:y|ies|ied)|refut(?:e|ed|es)|criticiz(?:e|ed|es)|respond(?:ed|s)?|response)\s+(?:to\s+)?brutus\b", text))
            own_view = bool(re.search(r"\b(?:what|why|how|whether|did|does|would|is|was)\s+(?:(?:did|does|would|had|has|was)\s+)?brutus\b|\b(?:and|also|with|versus)\s+(?:the\s+)?brutus'?s?\s+(?:(?:own|original|independent)\s+)?(?:views?|arguments?|position|ideas|case|reasons?|objections?)\b", text))
            own_view = own_view or bool(re.search(r"\b(?:explain|describe|summarize|summarise|analyze|analyse)\s+brutus\b|\b(?:and|with|versus)\s+(?:the\s+)?(?:views?|arguments?|position|ideas|case|reasons?|objections?)\s+of\s+brutus\b", text))
            own_view = own_view or bool(re.search(r"\b(?:webster and brutus|brutus and (?:noah |pelatiah )?webster)\b", text)) or ("compare" in text and not reply_only)
            # Explicit negation is not evidence that the user wants only a reply.
            negated = bool(re.search(r"\b(?:not|never|didn't|doesn't)\b", text))
            fix(remove=("Noah Webster", "Pelatiah Webster"), add=selected)
            if reply_only and not own_view and not negated:
                outside = [n for n in outside if n.casefold() != "brutus"]
            elif own_view:
                fix(external=("Brutus",))
        elif brutus and not weakness and re.search(r"\b(?:what|why|how|whether)\s+(?:(?:did|does|would)\s+)?brutus\b|^(?:brutus|explain brutus|describe brutus)\b", text):
            fix(remove=("Abraham Yates Jr.", "Robert Yates"), external=("Brutus",))

        # Hamilton is a named corpus author, not the canonical Caesar author.
        if "Alexander Hamilton" in named and re.search(r"\bcaesar\b", text) and not _has(text, "julius caesar") and re.search(r"\b(?:letters?|writ(?:e|ten|ing)|wrote|authorship|author)\b", text):
            fix(add=("Alexander Hamilton", "New York Caesar"), remove_external=("Alexander Hamilton", "Hamilton", "New York Caesar"))
            result["reason"] = "Question about Hamilton and the disputed authorship of the New York Caesar letters."

        # Only this bounded group-only form can discard a model's expanded list.
        group_only = re.fullmatch(r"what (?:did|do) the (?:anti[- ]federalists|federalists|supporters|opponents of the constitution) (?:fear|say|argue|think)(?: about)? (?:the )?(?:senate|constitution|bill of rights)[?.!]?", text)
        if group_only and not named:
            authors, outside, changed = [], [], True

        # Keep the existing Smith default; explicit Melancton/Adam/full names
        # take precedence over the surname, as do unrelated namesakes.
        bare_smith = bool(re.search(r"(?:^|\b(?:did|does|would|and|versus|compare)\s+)smith\b", text))
        if (bare_smith or _has(text, "adam smith")) and not any(_has(text, n) for n in ("melancton smith", "melancthon smith", "james mccune smith", "joseph smith", "john smith")):
            fix(remove=("Melancton Smith",), add=("Adam Smith",), remove_external=("Adam Smith",))

    if changed:
        result["authors"] = authors
        result["other_thinkers"] = outside
    return result
