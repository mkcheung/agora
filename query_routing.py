"""Small, deterministic G9 routing corrections; never answers an authorship question.

The model still classifies scope and the general request. These rules correct
known name collisions using the user's words, without loading the corpus.
"""
from copy import deepcopy
import re


def _has(text: str, phrase: str) -> bool:
    return bool(re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text))


def normalize_g9_routes(question: str, decision: dict, *, corpus_authors: tuple[str, ...]) -> dict:
    """Return a separate decision, preserving scope denials and unrelated routes.

    Corpus membership and authorship are different: retaining Hamilton as a
    named search target says nothing about who wrote the Caesar letters.
    """
    result = deepcopy(decision)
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
