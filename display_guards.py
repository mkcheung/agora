"""Guards on the text Agora shows to readers.

The modernize step may only insert "(In Modern Prose: ...)" renderings into an answer that has already passed the
citation check, one directly after each quotation it renders; anything else it changes was never checked, so the
checked answer is shown instead. A live
translation has not been checked against the original, and says so.
"""

import re
import unicodedata

RENDERING_OPEN = re.compile(r"\s*\(\s*In\s+Modern\s+Prose\s*:", re.IGNORECASE)
CLOSING_QUOTES = "\"\u201d'\u2019\u00bb"  # " ” ' ’ »
# code writes this into every exact-quote line of a checked answer (sentence_answer.py); a writer's sentence may not
FALLBACK_MARKER = "(quoted exactly, not paraphrased):"
RESERVED_PHRASE = "quotedexactly,notparaphrased"  # the marker's words, without spaces

UNCHECKED_TRANSLATION_NOTE = (
    "[Machine rendering in modern English. It has not been checked against the original, "
    "so details may differ from the source.]"
)


def strip_renderings(text: str) -> str | None:
    """The text without its "(In Modern Prose: ...)" renderings and the space before each.

    None when a rendering has no matching closing parenthesis, does not directly follow a closing quotation
    mark, follows another rendering (a quotation gets one rendering at most), or is followed by a letter or digit
    (it would sit inside a word).
    """
    kept = []
    position = 0
    for opening in RENDERING_OPEN.finditer(text):
        if opening.start() < position:
            continue  # inside a rendering already removed
        before = text[position:opening.start()]
        if not before.strip() or before.rstrip()[-1] not in CLOSING_QUOTES:
            return None
        kept.append(before)
        depth = 1
        index = opening.end()
        while index < len(text) and depth:
            depth += {"(": 1, ")": -1}.get(text[index], 0)
            index += 1
        if depth or (index < len(text) and text[index].isalnum()):
            return None
        position = index
    kept.append(text[position:])
    return "".join(kept)


def contains_reserved_phrase(text: str) -> bool:
    """True when the text holds the marker's words, in any case or spacing, also with look-alike or invisible
    characters (full-width letters, zero-width spaces, soft hyphens, variation selectors)."""
    folded = unicodedata.normalize("NFKD", text)
    folded = "".join(c for c in folded if not c.isspace() and unicodedata.category(c) not in ("Cf", "Mn"))
    return RESERVED_PHRASE in folded.casefold()


def _words(text: str) -> str:
    return " ".join(text.split())


def modernized_or_checked(checked: str, modernized: object) -> str:
    """The modernized answer if its only changes are added renderings; otherwise the checked answer.

    Spacing and line breaks may differ; every other character must be the same. When the checked answer has
    exact-quote lines, it must also match line for line, and those lines are shown exactly as checked, without
    renderings: the author's words there were checked, a paraphrase of them was not. A rendering may never carry
    the marker's words, so it cannot pose as an exact-quote line.
    """
    if not isinstance(modernized, str) or not modernized.strip():
        return checked
    remainder = strip_renderings(modernized)
    if remainder is None or _words(remainder) != _words(checked):
        return checked
    if contains_reserved_phrase(modernized) and not contains_reserved_phrase(checked):
        return checked  # a rendering may not pose as an exact-quote line
    if FALLBACK_MARKER not in checked:
        return modernized
    checked_lines = [line for line in checked.splitlines() if line.strip()]
    modernized_lines = [line for line in modernized.splitlines() if line.strip()]
    if len(modernized_lines) != len(checked_lines):
        return checked
    shown = []
    for checked_line, modernized_line in zip(checked_lines, modernized_lines, strict=True):
        if FALLBACK_MARKER in checked_line:
            shown.append(checked_line)
            continue
        line_remainder = strip_renderings(modernized_line)
        if (line_remainder is None or _words(line_remainder) != _words(checked_line)
                or contains_reserved_phrase(modernized_line)):
            return checked
        shown.append(modernized_line)
    return "\n\n".join(shown)


def label_unchecked_translation(translation: str) -> str:
    """The translation, headed by a note that it has not been checked against the original."""
    return f"{UNCHECKED_TRANSLATION_NOTE}\n\n{translation}"
