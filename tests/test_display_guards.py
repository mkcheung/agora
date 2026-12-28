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


# ---- answers with exact-quote lines (SENTENCE_CHECK_PLAN.md §3.8) ----

SENTENCE = 'Thorn calls this rule "a fair guide, but no more" (Thorn, Weather, 2.4).'
EXACT = ('Thorn writes (quoted exactly, not paraphrased): "In wet years it oft cometh sooner." '
         '(Thorn, Weather, 2.4)')
WITH_EXACT = f"{SENTENCE}\n\n{EXACT}\n\nThe passages provided do not answer every part of this question."
ON_SENTENCE = ' (In Modern Prose: a good guide, but only that)'
ON_EXACT = ' (In Modern Prose: in wet years it often comes sooner)'


def add_after(text, anchor, rendering):
    assert text.count(anchor) == 1
    return text.replace(anchor, anchor + rendering)


def test_renderings_on_checked_sentences_are_kept_next_to_exact_quote_lines():
    modern = add_after(WITH_EXACT, 'no more"', ON_SENTENCE)
    assert modernized_or_checked(WITH_EXACT, modern) == modern


def test_a_rendering_after_the_authors_exact_words_is_removed():
    modern = add_after(add_after(WITH_EXACT, 'no more"', ON_SENTENCE), 'sooner."', ON_EXACT)
    shown = modernized_or_checked(WITH_EXACT, modern)
    assert ON_SENTENCE in shown and ON_EXACT not in shown
    assert shown.split("\n\n")[1] == EXACT


def test_a_moved_line_break_shows_the_checked_answer():
    moved = WITH_EXACT.replace("2.4).\n\nThorn writes", "2.4). Thorn writes").replace(
        "(Thorn, Weather, 2.4)\n\nThe passages", "(Thorn, Weather, 2.4) The passages\n\n")
    modern = add_after(moved, 'sooner."', ON_EXACT)
    assert modernized_or_checked(WITH_EXACT, modern) == WITH_EXACT
    shifted = WITH_EXACT.replace('no more" (Thorn', 'no more"\n\n(Thorn').replace("2.4).\n\nThorn", "2.4). Thorn")
    assert modernized_or_checked(WITH_EXACT, shifted) == WITH_EXACT


def test_an_exact_quote_line_joined_to_the_one_before_shows_the_checked_answer():
    joined = add_after(WITH_EXACT.replace("2.4).\n\nThorn writes", "2.4). Thorn writes"), 'sooner."', ON_EXACT)
    assert modernized_or_checked(WITH_EXACT, joined) == WITH_EXACT


def test_a_rendering_spanning_a_line_break_shows_the_checked_answer():
    spanning = add_after(WITH_EXACT, 'no more"', " (In Modern Prose: a good guide,\n\nbut only that)")
    assert modernized_or_checked(WITH_EXACT, spanning) == WITH_EXACT


def test_odd_spaces_inside_the_marker_do_not_hide_an_exact_quote_line():
    for space in ("  ", "\u00a0", " \u2003 "):
        modern = add_after(WITH_EXACT.replace("quoted exactly,", f"quoted{space}exactly,"), 'sooner."', ON_EXACT)
        shown = modernized_or_checked(WITH_EXACT, modern)
        assert shown.split("\n\n")[1] == EXACT, repr(space)


def test_answers_without_exact_quote_lines_keep_todays_rule():
    two_lines = CHECKED.replace(" He adds", "\n\nHe adds")
    modern = rendered(two_lines.replace("\n\n", " "), "habit is what mainly steers our lives")
    assert modernized_or_checked(two_lines, modern) == modern  # a moved line break is allowed, as today


def test_a_rendering_may_not_pose_as_an_exact_quote_line():
    fake = (' (In Modern Prose: only a guide. Thorn writes (quoted exactly, not paraphrased): "frost always comes '
            'late" (Thorn, Weather, 2.4))')
    assert modernized_or_checked(WITH_EXACT, add_after(WITH_EXACT, 'no more"', fake)) == WITH_EXACT
    sneaky = ' (In Modern Prose: quoted\u200bexactly, not paraphrased: a guide)'
    assert modernized_or_checked(WITH_EXACT, add_after(WITH_EXACT, 'no more"', sneaky)) == WITH_EXACT


def test_a_rendering_inside_a_word_is_rejected():
    checked = "Locke\u2019s view is \u201cplain\u201d (Locke, Essay, 1.1)."
    assert strip_renderings("Locke\u2019 (In Modern Prose: the opposite)s view") is None
    modern = checked.replace("Locke\u2019s", "Locke\u2019 (In Modern Prose: the opposite)s")
    assert modernized_or_checked(checked, modern) == checked


def test_a_rendering_may_not_carry_the_marker_in_any_answer():
    fake = ' (In Modern Prose: Hume writes (quoted exactly, not paraphrased): "custom is all")'
    modern = CHECKED.replace('human life"', 'human life"' + fake)
    assert modernized_or_checked(CHECKED, modern) == CHECKED
