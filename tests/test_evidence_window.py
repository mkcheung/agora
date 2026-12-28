import random

import pytest

from ask import normalize
from evidence_window import (
    MAX_WINDOW_WORDS,
    MIN_WINDOW_WORDS,
    QuoteMatch,
    Window,
    cut_by_chunk_edge,
    find_quote,
    holding_span,
    merge_windows,
    normalize_with_map,
    sentence_spans,
    trim_to_fit,
    window_for,
    word_count,
)


def sentences(text):
    return [text[a:b] for a, b in sentence_spans(text)]


def filler(n, word="corn"):
    """A sentence of n words."""
    return " ".join([word.capitalize()] + [word] * (n - 2) + [word + "."])


# ---- normalising, as verify_citations does ----

def test_normalising_matches_ask_on_random_text():
    alphabet = list("aB cD\t\n\u201c\u201d\u2018\u2019'\"\u00a0\u2003\u03a3\u0391\u0130\u00df.,;!?")
    rng = random.Random(7)
    for _ in range(5000):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 30)))
        out, origin = normalize_with_map(text)
        assert out == normalize(text)
        assert len(origin) == len(out)
        assert origin == sorted(origin)


def test_the_map_points_back_to_the_original_characters():
    text = "  The \u201cFrost\u201d\n\n comes"
    out, origin = normalize_with_map(text)
    assert out == 'the "frost" comes'
    assert "".join(text[i] for i in origin) == "The \u201cFrost\u201d\ncomes"  # the first space of each run
    assert text[origin[out.index("frost")]] == "F"


# ---- finding a quote ----

def test_a_quote_is_found_across_spacing_case_and_curly_quotes():
    passage = "Old growers hold\nthat frost \u201cusually\u201d comes."
    match = find_quote(passage, 'that frost "usually" comes')
    assert passage[match.start:match.end] == "that frost \u201cusually\u201d comes"
    assert not match.ambiguous


def test_a_quote_must_start_and_end_at_word_boundaries():
    assert find_quote("the carts carted", "cart") is None
    assert find_quote("a scarted cart", "cart") == QuoteMatch(10, 14, ambiguous=False)
    assert find_quote("frost.", "frost.") is not None
    assert find_quote("a frost, then", ", then") is not None  # edges that are not letters need no boundary


def test_a_repeated_quote_uses_the_first_and_says_so():
    match = find_quote("Frost comes. Frost comes.", "frost comes")
    assert (match.start, match.ambiguous) == (0, True)


def test_an_empty_or_missing_quote_is_not_found():
    assert find_quote("Frost comes.", "  ") is None
    assert find_quote("Frost comes.", "snow comes") is None


# ---- sentences ----

def test_sentences_end_after_their_closing_marks():
    text = 'Some say the frost comes early. Mr. Smith wrote "Plant late." (He was right.) The end'
    assert sentences(text) == ["Some say the frost comes early.", 'Mr. Smith wrote "Plant late."',
                               "(He was right.)", "The end"]


def test_abbreviations_initials_and_lowercase_do_not_end_a_sentence():
    text = "J. S. Mill wrote of it, e.g. in the Logic. He was right? Yes! etc. and so on."
    assert sentences(text) == ["J. S. Mill wrote of it, e.g. in the Logic.", "He was right?",
                               "Yes! etc. and so on."]


def test_the_spaces_between_sentences_are_outside_them():
    text = "  One two.   Three four.  "
    assert sentences(text) == ["One two.", "Three four."]


def test_the_holding_text_is_every_sentence_the_quote_touches():
    text = "First one here. Second one starts. Third one ends. Fourth."
    match = find_quote(text, "one starts. Third one")
    a, b = holding_span(text, match)
    assert text[a:b] == "Second one starts. Third one ends."


# ---- windows ----

def test_a_short_passage_is_its_own_window():
    passage = "  Frost comes early. It is so.  "
    window = window_for(passage, find_quote(passage, "frost comes"))
    assert window.text(passage) == "Frost comes early. It is so."
    assert not window.cut


def test_a_long_passage_widens_from_the_holding_sentence_before_first():
    parts = [filler(30, "alpha"), filler(30, "beta"), "Frost comes early in wet years.", filler(30, "gamma"),
             filler(30, "delta"), filler(30, "omega")]
    passage = " ".join(parts)
    assert word_count(passage) > MAX_WINDOW_WORDS
    text = window_for(passage, find_quote(passage, "frost comes early")).text(passage)
    assert text == " ".join(parts[1:4])
    assert MIN_WINDOW_WORDS <= word_count(text) <= MAX_WINDOW_WORDS


def test_widening_stops_before_the_word_limit():
    parts = [filler(146, "alpha"), "Frost comes early in wet years.", filler(146, "omega")]
    passage = " ".join(parts)
    window = window_for(passage, find_quote(passage, "frost comes early"))
    assert window.text(passage) == parts[1]
    assert not window.cut


def test_an_overlong_holding_sentence_is_cut_around_the_quote():
    words = [f"w{i}" for i in range(400)]
    words[245] = "frost,"
    words[310:314] = ["comes", "early", "in", "wet"]
    words[380] = "dry;"
    passage = " ".join(words) + "."
    match = find_quote(passage, "comes early in wet")
    window = window_for(passage, match)
    text = window.text(passage)
    assert window.cut
    assert "comes early in wet" in text
    assert word_count(text) <= MAX_WINDOW_WORDS
    assert text.startswith("w246 ")  # just after the comma near the left edge
    assert text.endswith("dry;")      # on the semicolon near the right edge


def test_windows_of_one_passage_merge_when_they_overlap_or_touch():
    passage = "One two. Three four. Five six. Seven eight."
    spans = sentence_spans(passage)
    windows = [Window(*spans[2], cut=False), Window(*spans[0], cut=False), Window(*spans[1], cut=True),
               Window(spans[3][0], spans[3][1], cut=False)]
    assert merge_windows(passage, windows) == [Window(0, len(passage), cut=True)]
    apart = [Window(*spans[0], cut=False), Window(spans[2][0], spans[2][1] - 1, cut=False),
             Window(*spans[3], cut=False)]
    merged = merge_windows(passage, apart)
    assert [w.text(passage) for w in merged] == ["One two.", "Five six", "Seven eight."]


def test_trimming_takes_words_from_both_ends_and_keeps_the_quote():
    text = "a b c d QUOTE e f g h"
    keep = (text.index("QUOTE"), text.index("QUOTE") + 5)
    trimmed, was_trimmed = trim_to_fit(text, keep, lambda t: word_count(t) <= 5)
    assert was_trimmed and "QUOTE" in trimmed and word_count(trimmed) == 5
    assert trimmed == "c d QUOTE e f"
    assert trim_to_fit(text, keep, lambda t: True) == (text, False)
    assert trim_to_fit(text, keep, lambda t: False) == ("QUOTE", True)
    assert trim_to_fit("", (0, 0), lambda t: False) == ("", False)


@pytest.mark.parametrize("passage, span, cut", [
    ("Frost comes. It is so.", (0, 12), False),
    ("comes early. It is so.", (0, 12), True),          # began mid-sentence
    ("Frost comes. It is so", (13, 21), True),          # ends mid-sentence
    ("Frost comes. It is so", (0, 12), False),          # the cut edge is not in the span
    ('Frost comes. "It is so."', (13, 24), False),
])
def test_a_holding_text_that_runs_into_a_chunk_cut_is_flagged(passage, span, cut):
    assert cut_by_chunk_edge(passage, span) is cut


# ---- review fixes ----

def test_an_apostrophe_does_not_make_a_word_boundary():
    assert find_quote("the farmer's rule a fair guide", "s rule a fair guide") is None
    assert find_quote("the farmer's rule", "the farmer") is None
    assert find_quote("he said 'frost comes' and", "frost comes") is not None


@pytest.mark.parametrize("text, expected", [
    ("As in 1 Cor. 13 he says so. Then more.", ["As in 1 Cor. 13 he says so.", "Then more."]),
    ("Gen. Washington came. Then Capt. Smith.", ["Gen. Washington came.", "Then Capt. Smith."]),
    ("See No. 5 here. Is it so? No. The rest.", ["See No. 5 here.", "Is it so?", "No.", "The rest."]),
    ("It ends. \u2019Tis done. \u00c9mile reads.", ["It ends.", "\u2019Tis done.", "\u00c9mile reads."]),
    ("Sir. Thomas spoke. Dr. Price wrote.", ["Sir. Thomas spoke.", "Dr. Price wrote."]),
])
def test_sentence_splitting_on_older_prose(text, expected):
    assert sentences(text) == expected


def test_trimming_asks_few_times():
    text = " ".join(f"w{i}" for i in range(400)) + " QUOTE " + " ".join(f"v{i}" for i in range(400))
    keep = (text.index("QUOTE"), text.index("QUOTE") + 5)
    calls = []

    def fits(t):
        calls.append(t)
        return word_count(t) <= 101

    trimmed, was_trimmed = trim_to_fit(text, keep, fits)
    assert was_trimmed and word_count(trimmed) == 101 and "QUOTE" in trimmed
    assert trimmed.startswith("w350 ") and trimmed.endswith(" v49")
    assert len(calls) < 15


def test_a_quote_longer_than_the_window_is_an_error():
    passage = " ".join(["word"] * 400) + "."
    with pytest.raises(ValueError):
        window_for(passage, QuoteMatch(0, len(passage) - 1, ambiguous=False))


def test_known_cuts_count_even_when_the_text_looks_whole():
    assert cut_by_chunk_edge("Frost comes. It is so.", (0, 12), starts_cut=True)
    assert cut_by_chunk_edge("Frost comes. It is so.", (13, 22), ends_cut=True)
    assert not cut_by_chunk_edge("Frost comes. It is so. Yes.", (13, 22), starts_cut=True, ends_cut=True)


@pytest.mark.parametrize("text, expected", [
    # a known limit: a name like "Cic." before a capital looks like a sentence end (check B sees the wider window)
    ("Some hold, with Cic. De Off. 1, that virtue is good. Others deny it.",
     ["Some hold, with Cic.", "De Off. 1, that virtue is good.", "Others deny it."]),
    ("It is said in the U.S. Senate that it is void. So be it.",
     ["It is said in the U.S. Senate that it is void.", "So be it."]),
    ("In A.D. 1066 the king fell. See Isa. 53 for more.", ["In A.D. 1066 the king fell.", "See Isa. 53 for more."]),
])
def test_dotted_words_and_short_words_before_numbers_do_not_end_sentences(text, expected):
    assert sentences(text) == expected


def test_trimming_says_whether_it_trimmed():
    assert trim_to_fit("  one two  ", (0, 11), lambda t: False) == ("one two", False)
