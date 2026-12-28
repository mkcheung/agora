import pytest

from display_guards import (
    UNCHECKED_TRANSLATION_NOTE,
    label_unchecked_translation,
    modernized_or_checked,
    strip_renderings,
)

CHECKED = ('Hume writes that "custom is the great guide of human life" (Hume, Enquiry, 5.1). '
           'He adds that "all inferences from experience are effects of custom" (Hume, Enquiry, 5.1).')


def rendered(text, *renderings):
    """Insert each rendering after the next closing quotation mark, as modernize is told to."""
    out, start = text, 0
    for r in renderings:
        end = out.index('" (', start) + 1
        out = out[:end] + f" (In Modern Prose: {r})" + out[end:]
        start = end + len(r) + 20
    return out


def test_added_renderings_are_kept():
    modern = rendered(CHECKED, "habit is what mainly steers our lives", "we infer from experience out of habit")
    assert modernized_or_checked(CHECKED, modern) == modern


def test_a_rendering_with_its_own_parentheses_is_kept():
    modern = rendered(CHECKED, "habit (that is, custom) steers our lives")
    assert modernized_or_checked(CHECKED, modern) == modern


def test_spacing_and_line_breaks_may_differ():
    modern = rendered(CHECKED, "habit steers our lives").replace(". He", ".\n\nHe")
    assert modernized_or_checked(CHECKED, modern) == modern


def test_a_rendering_before_a_full_stop_leaves_no_stray_space():
    checked = 'Hume calls custom "the great guide of human life".'
    modern = 'Hume calls custom "the great guide of human life" (In Modern Prose: habit steers us).'
    assert modernized_or_checked(checked, modern) == modern


@pytest.mark.parametrize("change", [
    lambda t: t.replace("He adds", "He proves"),                 # a changed word outside a rendering
    lambda t: t.replace("all inferences", "most inferences"),   # a changed quantifier inside a quotation
    lambda t: t.replace(" (Hume, Enquiry, 5.1).", ".", 1),       # a citation removed
    lambda t: t + " Hume was certain of this.",                  # a sentence added
    lambda t: t.replace("custom is", "habit is", 1),             # a quotation itself rewritten
])
def test_any_other_change_shows_the_checked_answer(change):
    modern = change(rendered(CHECKED, "habit steers our lives"))
    assert modernized_or_checked(CHECKED, modern) == CHECKED


def test_an_unclosed_rendering_shows_the_checked_answer():
    modern = CHECKED.replace('life"', 'life" (In Modern Prose: habit steers our lives', 1)
    assert strip_renderings(modern) is None
    assert modernized_or_checked(CHECKED, modern) == CHECKED


@pytest.mark.parametrize("modern", [None, "", "   ", 42])
def test_no_modernized_text_shows_the_checked_answer(modern):
    assert modernized_or_checked(CHECKED, modern) == CHECKED


def test_an_unchanged_answer_is_kept():
    assert modernized_or_checked(CHECKED, CHECKED) == CHECKED


def test_the_rendering_label_may_vary_in_case_and_spacing():
    modern = CHECKED.replace('life"', 'life" ( in modern prose : habit steers our lives)', 1)
    assert modernized_or_checked(CHECKED, modern) == modern


def test_translation_is_labelled_unchecked_and_unchanged():
    out = label_unchecked_translation("First paragraph.\n\nSecond paragraph.")
    assert out == f"{UNCHECKED_TRANSLATION_NOTE}\n\nFirst paragraph.\n\nSecond paragraph."
    assert "not been checked against the original" in out


def test_curly_closing_quotation_marks_are_accepted():
    checked = 'Hume calls custom \u201cthe great guide of human life\u201d (Hume, Enquiry, 5.1).'
    modern = checked.replace('\u201d (', '\u201d (In Modern Prose: habit steers us) (', 1)
    assert modernized_or_checked(checked, modern) == modern


@pytest.mark.parametrize("modern", [
    # a rendering after ordinary words, not after a quotation
    CHECKED.replace("He adds", "He adds (In Modern Prose: he goes further)", 1),
    # a rendering after a citation instead of directly after the quotation
    CHECKED.replace("5.1). He", "5.1) (In Modern Prose: habit steers us). He", 1),
    # two renderings for one quotation
    CHECKED.replace('life"', 'life" (In Modern Prose: habit steers us) (In Modern Prose: it rules us)', 1),
    # a rendering at the very start
    "(In Modern Prose: habit steers us) " + CHECKED,
])
def test_a_rendering_out_of_place_shows_the_checked_answer(modern):
    assert strip_renderings(modern) is None
    assert modernized_or_checked(CHECKED, modern) == CHECKED
