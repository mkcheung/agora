"""Guards on the text Agora shows to readers.

The modernize step may only insert "(In Modern Prose: ...)" renderings into an answer that has already passed the
citation check, one directly after each quotation it renders; anything else it changes was never checked, so the
checked answer is shown instead. A live
translation has not been checked against the original, and says so.
"""

import re

RENDERING_OPEN = re.compile(r"\s*\(\s*In\s+Modern\s+Prose\s*:", re.IGNORECASE)
CLOSING_QUOTES = "\"\u201d'\u2019\u00bb"  # " ” ' ’ »

UNCHECKED_TRANSLATION_NOTE = (
    "[Machine rendering in modern English. It has not been checked against the original, "
    "so details may differ from the source.]"
)


def strip_renderings(text: str) -> str | None:
    """The text without its "(In Modern Prose: ...)" renderings and the space before each.

    None when a rendering has no matching closing parenthesis, does not directly follow a closing quotation
    mark, or follows another rendering (a quotation gets one rendering at most).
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
        if depth:
            return None
        position = index
    kept.append(text[position:])
    return "".join(kept)


def _words(text: str) -> str:
    return " ".join(text.split())


def modernized_or_checked(checked: str, modernized: object) -> str:
    """The modernized answer if its only changes are added renderings; otherwise the checked answer.

    Spacing and line breaks may differ; every other character must be the same.
    """
    if not isinstance(modernized, str) or not modernized.strip():
        return checked
    remainder = strip_renderings(modernized)
    if remainder is None or _words(remainder) != _words(checked):
        return checked
    return modernized


def label_unchecked_translation(translation: str) -> str:
    """The translation, headed by a note that it has not been checked against the original."""
    return f"{UNCHECKED_TRANSLATION_NOTE}\n\n{translation}"
