"""Regression coverage for the observed universal-to-general translation loss."""

import pytest

from translation_strength import TranslationStrengthError, translate_with_strength_check

SOURCE = "It is universally acknowledged that human laws differ from the laws of religion."
WEAK = "It is generally acknowledged that human laws differ from religious laws."
STRONG = "Everyone acknowledges that human laws differ from religious laws."


class Chain:
    def __init__(self, *replies):
        self.replies = iter(replies)
        self.calls = []

    def invoke(self, request):
        self.calls.append(dict(request))
        return next(self.replies)


def test_weakened_translation_receives_only_one_correction_with_unchanged_source():
    chain = Chain(WEAK, STRONG)
    before = SOURCE
    assert translate_with_strength_check(chain, SOURCE) == STRONG
    assert len(chain.calls) == 2
    assert chain.calls[0] == {"section_to_translate": SOURCE, "fidelity_feedback": ""}
    assert chain.calls[1]["section_to_translate"] == SOURCE == before
    assert WEAK in chain.calls[1]["fidelity_feedback"]
    assert "lost universal strength" in chain.calls[1]["fidelity_feedback"]


def test_persistent_weakening_fails_after_two_calls_without_local_repair():
    chain = Chain(WEAK, WEAK)
    with pytest.raises(TranslationStrengthError, match="universal strength"):
        translate_with_strength_check(chain, SOURCE)
    assert len(chain.calls) == 2
    assert all(request["section_to_translate"] == SOURCE for request in chain.calls)


@pytest.mark.parametrize("translation", [
    STRONG,
    "It is universally acknowledged that human laws differ from religious laws.",
    "There is universal agreement that human laws differ from religious laws.",
    "It is acknowledged by all that human laws differ from religious laws.",
])
def test_equivalent_universal_wording_is_returned_unchanged_without_retry(translation):
    chain = Chain(translation)
    assert translate_with_strength_check(chain, SOURCE) == translation
    assert len(chain.calls) == 1


def test_unaffected_source_uses_one_call_and_keeps_model_wording():
    source = "The laws of these kingdoms differ."
    translation = "These kingdoms have different laws."
    chain = Chain(translation)
    assert translate_with_strength_check(chain, source) == translation
    assert len(chain.calls) == 1


def test_removed_appended_note_cannot_supply_the_only_universal_marker():
    chain = Chain(WEAK + "\n\nTranslator's note: the source says universally.", STRONG)
    assert translate_with_strength_check(chain, SOURCE) == STRONG
    assert len(chain.calls) == 2
    assert "Translator's note" not in chain.calls[1]["fidelity_feedback"]


def test_existing_cleanup_remains_the_only_local_text_change():
    chain = Chain(STRONG + "\n\nNote: I modernized the wording.")
    assert translate_with_strength_check(chain, SOURCE) == STRONG
    assert len(chain.calls) == 1


def test_actual_source_note_metadata_keeps_the_note():
    source = SOURCE + "\n\nAn author's qualification belongs to the source."
    translation = STRONG + "\n\nNote: the author's qualification."
    chain = Chain(translation)
    assert translate_with_strength_check(chain, source, source_has_notes=True) == translation
    assert len(chain.calls) == 1


@pytest.mark.parametrize("reply", ["", "  ", None, {"text": STRONG}])
def test_unreadable_model_output_fails_closed(reply):
    chain = Chain(reply)
    with pytest.raises(TranslationStrengthError, match="readable translation"):
        translate_with_strength_check(chain, SOURCE)
    assert len(chain.calls) == 1


@pytest.mark.parametrize("source", ["", "  ", None])
def test_missing_source_never_calls_model(source):
    chain = Chain()
    with pytest.raises(TranslationStrengthError, match="readable source"):
        translate_with_strength_check(chain, source)
    assert chain.calls == []
