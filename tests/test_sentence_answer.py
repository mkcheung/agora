import pytest
from langchain_core.documents import Document

import ask
from display_guards import FALLBACK_MARKER, modernized_or_checked
from sentence_answer import (
    GAPS,
    LEFT_OUT,
    NO_EVIDENCE,
    NOTHING_CHECKED,
    AnswerWire,
    ExactLine,
    Outcome,
    Problem,
    SentenceWire,
    Source,
    SupportWire,
    Thresholds,
    check_a_passes,
    check_b_passes,
    checked_sentence,
    citation_fields,
    cited_sources,
    clean_web_title,
    couldnt_check_line,
    exact_lines,
    high_risk,
    mark,
    needs_correction,
    numbered,
    quoted_stretches,
    refused,
    render,
    route,
    same_supports,
    sentence_problems,
)

# ---- the spec's example (ANSWER_FORMAT_SPEC.md §1) ----

DOCS = [
    Document(page_content="Old growers hold that frost usually comes after the first full moon of autumn, though in "
                          "wet years it oft cometh sooner. I have found the rule a fair guide, but no more.",
             metadata={"author": "Thorn", "work": "A Treatise on Weather", "locator": "2.4", "passage_id": "t-2-4",
                       "chapter": 2, "section": 4}),
    Document(page_content="Let no man plant his barley ere the frost be past.",
             metadata={"author": "Thorn", "work": "A Treatise on Weather", "locator": "Quoted in 2.5",
                       "passage_id": "t-2-5", "chapter": 2, "section": 5, "voice": "quotation"}),
    Document(page_content="Some farmers say a ring around the moon means frost within three days.",
             metadata={"author": "Web source", "work": "Frost Lore", "locator": "https://example.org/frost",
                       "passage_id": "web:1"}),
]
SOURCES = {doc.metadata["passage_id"]: Source.from_document(doc) for doc in DOCS}

S1 = SentenceWire(id=1, text='Thorn reports that old growers expect frost usually after the first full moon of '
                             'autumn, "though in wet years it oft cometh sooner".',
                  support=[SupportWire(passage_id="t-2-4",
                                       quote="frost usually comes after the first full moon of autumn")])
S2 = SentenceWire(id=2, text='Thorn calls this rule "a fair guide, but no more".',
                  support=[SupportWire(passage_id="t-2-4", quote="I have found the rule a fair guide")])
S3 = SentenceWire(id=3, text="Thorn warns against planting barley before the last frost.",
                  support=[SupportWire(passage_id="t-2-5", quote="plant his barley ere the frost be past")])
S4 = SentenceWire(id=4, text="A ring around the moon means frost within three days.",
                  support=[SupportWire(passage_id="web:1", quote="a ring around the moon means frost")])

SHOWN = (
    'Thorn reports that old growers expect frost usually after the first full moon of autumn, "though in wet years '
    'it oft cometh sooner" (Thorn, A Treatise on Weather, 2.4). Thorn calls this rule "a fair guide, but no more" '
    '(Thorn, A Treatise on Weather, 2.4).\n\n'
    'Thorn quotes another writer (quoted exactly, not paraphrased): "Let no man plant his barley ere the frost be '
    'past." (Thorn, A Treatise on Weather, Quoted in 2.5)\n\n'
    "I couldn't check this point against the text. (Web source, Frost Lore, https://example.org/frost)\n\n"
    "The passages provided do not answer every part of this question."
)


def show(outcomes, leaves_gaps, sources=SOURCES):
    answer = AnswerWire(sentences=[o.sentence for o in outcomes], leaves_gaps=leaves_gaps)
    return render(answer, outcomes, sources)


def exact(sentence, *passed):
    lines = exact_lines(sentence, SOURCES)
    assert len(lines) == len(passed)
    return Outcome(sentence, "exact", tuple(zip(lines, passed, strict=True)))


def spec_outcomes():
    return [Outcome(S1, "checked"), Outcome(S2, "checked"), exact(S3, True), exact(S4, False)]


def test_the_spec_example_is_laid_out_word_for_word():
    rendered = show(spec_outcomes(), True, SOURCES)
    assert rendered.text == SHOWN
    assert rendered.status == "checked"


def test_the_citations_hold_only_the_quotes_readers_see_and_pass_verify_citations():
    rendered = show(spec_outcomes(), True, SOURCES)
    citations = [ask.Citation(**fields) for fields in rendered.citations]
    assert [(c.passage_id, c.quote) for c in citations] == [
        ("t-2-4", "frost usually comes after the first full moon of autumn"),
        ("t-2-4", "I have found the rule a fair guide"),
        ("t-2-5", "plant his barley ere the frost be past"),
    ]
    index = {doc.metadata["passage_id"]: doc for doc in DOCS}
    checks = ask.verify_citations(index, citations)
    assert [check["status"] for check in checks] == ["ok"] * 3
    response = ask.ResearchedResponse(Answer=rendered.text, Citations=citations)
    assert ask.citations_verified(response, checks)


def test_a_rendering_on_a_checked_sentence_is_kept_and_none_reaches_the_exact_quote_line():
    rendered = show(spec_outcomes(), True, SOURCES).text
    modern = rendered.replace('cometh sooner"', 'cometh sooner" (In Modern Prose: though in wet years it often comes '
                                                'sooner)').replace('be past."', 'be past." (In Modern Prose: let no '
                                                                   'one plant barley until the frost is over)')
    shown = modernized_or_checked(rendered, modern)
    assert "(In Modern Prose: though in wet years it often comes sooner)" in shown
    assert "let no one plant" not in shown
    assert shown.split("\n\n")[1] == rendered.split("\n\n")[1]


# ---- whole-answer outcomes ----

def test_no_sentences_is_the_no_evidence_answer_with_no_citations():
    assert NO_EVIDENCE == ask.INSUFFICIENT_EVIDENCE_ANSWER
    rendered = show([], True, SOURCES)
    assert (rendered.text, rendered.status, rendered.citations) == (NO_EVIDENCE, "no_evidence", [])


def test_nothing_checked_shows_only_its_message():
    left = SentenceWire(id=2, text="Frost is cold.", support=[])
    rendered = show([exact(S4, False), Outcome(left, "left_out")], True, SOURCES)
    assert (rendered.text, rendered.status, rendered.citations) == (NOTHING_CHECKED, "nothing_checked", [])


def test_an_answer_of_exact_quote_lines_only_is_shown():
    rendered = show([exact(S3, True)], False, SOURCES)
    assert rendered.status == "checked"
    assert rendered.text.startswith("Thorn quotes another writer (quoted exactly, not paraphrased):")


def test_the_left_out_note_comes_before_the_gap_line():
    left = SentenceWire(id=2, text="Frost is cold.", support=[])
    rendered = show([Outcome(S1, "checked"), Outcome(left, "left_out")], True, SOURCES)
    assert rendered.text.split("\n\n")[1:] == [LEFT_OUT, GAPS]
    assert show([Outcome(S1, "checked")], False, SOURCES).text.count("\n") == 0


# ---- marks ----

@pytest.mark.parametrize("text, shown", [
    ("Frost comes.", "Frost comes (M)."),
    ('He calls it "a fair guide".', 'He calls it "a fair guide" (M).'),
    ('He wrote "frost comes."', 'He wrote "frost comes." (M)'),
    ("Frost comes...", "Frost comes... (M)"),
    ("Frost comes\u2026", "Frost comes\u2026 (M)"),
    ("Frost comes\u2026.", "Frost comes\u2026. (M)"),
    ("Does frost come?", "Does frost come? (M)"),
    ("Frost  comes\n early.", "Frost comes early (M)."),
])
def test_marks_go_before_a_final_full_stop_or_after_a_space(text, shown):
    source = Source("p", "x", "A", "W", "1", voice="own")
    assert checked_sentence(text, [source]) == shown.replace("(M)", "(A, W, 1)")


def test_each_passage_gets_one_mark_in_order_of_first_quote():
    sentence = SentenceWire(id=1, text="x", support=[SupportWire(passage_id="t-2-5", quote="a"),
                                                       SupportWire(passage_id="t-2-4", quote="b"),
                                                       SupportWire(passage_id="t-2-5", quote="c")])
    assert [s.passage_id for s in cited_sources(sentence, SOURCES)] == ["t-2-5", "t-2-4"]


def test_web_marks_and_titles():
    assert mark(SOURCES["web:1"]) == "(Web source, Frost Lore, https://example.org/frost)"
    untitled = Source.from_document(Document(page_content="x", metadata={
        "author": "Web source", "work": "https://e.org/a", "locator": "https://e.org/a", "passage_id": "web:2"}))
    assert untitled.title is None and mark(untitled) == "(Web source, https://e.org/a)"
    long_address = "https://e.org/" + "a" * 100 + "_(weather)"
    for work in (long_address, None, ""):   # the address as title, a null title, an empty title
        page = Source.from_document(Document(page_content="x", metadata={
            "author": "Web source", "work": work, "locator": long_address, "passage_id": "web:3"}))
        assert page.title is None and (page.starts_cut, page.ends_cut) == (True, True)
    assert clean_web_title('Frost (Lore) "quoted  Exactly,not paraphrased" \u201cTips\u201d') == "Frost Lore Tips"
    assert clean_web_title("The farmer's 'own' almanac \u2039x\u203a \uff08y\uff09") == "The farmer's own almanac x y"
    assert clean_web_title("()") is None
    assert clean_web_title("quoted\u200bexactly, not paraphrased") is None
    assert len(clean_web_title("x" * 200)) == 80


def test_an_unknown_voice_is_an_error():
    with pytest.raises(ValueError):
        Source.from_document(Document(page_content="x", metadata={
            "author": "A", "work": "W", "locator": "1", "passage_id": "p", "voice": "song"}))


def test_citation_fields_copy_the_passage():
    assert citation_fields(SOURCES["t-2-5"], "q") == {
        "author": "Thorn", "work": "A Treatise on Weather", "chapter": 2, "section": 5, "quote": "q",
        "passage_id": "t-2-5", "locator": "Quoted in 2.5"}


# ---- exact-quote lines ----

@pytest.mark.parametrize("voice, start", [
    ("own", "Thorn writes"), ("quotation", "Thorn quotes another writer"),
    ("document", "Thorn reproduces a document"),
])
def test_exact_quote_wording_by_voice(voice, start):
    source = Source("p", "Frost  comes\nearly.", "Thorn", "W", "1", voice=voice)
    line = ExactLine(source, 0, len(source.text), ("frost comes",))
    assert line.text() == f'{start} (quoted exactly, not paraphrased): "Frost comes early." (Thorn, W, 1)'


def test_web_exact_quote_wording():
    line = exact_lines(S4, SOURCES)[0]
    assert line.text() == ('A web page titled Frost Lore says (quoted exactly, not paraphrased): "Some farmers say a '
                           'ring around the moon means frost within three days." (Web source, Frost Lore, '
                           'https://example.org/frost)')
    untitled = Source("web:2", "Frost comes.", "Web source", "u", "u", voice="web", title=None)
    assert ExactLine(untitled, 0, 12, ()).text() == ('A web page says (quoted exactly, not paraphrased): "Frost '
                                                     'comes." (Web source, u)')


def test_quotes_whose_holding_texts_overlap_or_touch_share_a_line():
    text = "One two three four. Five six seven eight. Nine ten eleven twelve. Thirteen fourteen fifteen sixteen."
    sources = {"p": Source("p", text, "A", "W", "1"), "q": Source("q", "Alpha beta gamma delta.", "A", "W", "2")}
    sentence = SentenceWire(id=1, text="x", support=[
        SupportWire(passage_id="p", quote="Thirteen fourteen fifteen sixteen"),
        SupportWire(passage_id="q", quote="alpha beta gamma delta"),
        SupportWire(passage_id="p", quote="six seven eight"),
        SupportWire(passage_id="p", quote="one two three four"),
    ])
    lines = exact_lines(sentence, sources)
    assert [(line.source.passage_id, line.holding) for line in lines] == [
        ("p", "Thirteen fourteen fifteen sixteen."),
        ("q", "Alpha beta gamma delta."),
        ("p", "One two three four. Five six seven eight."),  # touching: quotes 3 and 4 share a line, at quote 3
    ]
    assert [line.quotes for line in lines] == [
        ("Thirteen fourteen fifteen sixteen",), ("alpha beta gamma delta",), ("six seven eight", "one two three four"),
    ]


def test_mixed_results_show_passing_lines_then_one_couldnt_check_line():
    text_a = "Frost comes early in wet years."
    text_b = "Barley waits for the frost to pass."
    sources = {"a": Source("a", text_a, "A", "W", "1"), "b": Source("b", text_b, "A", "W", "2")}
    sentence = SentenceWire(id=1, text="x", support=[SupportWire(passage_id="b", quote="barley waits for the"),
                                                       SupportWire(passage_id="a", quote="frost comes early in")])
    lines = exact_lines(sentence, sources)
    rendered = show([Outcome(sentence, "exact", ((lines[0], False), (lines[1], True)))], False, sources)
    assert rendered.text == (f'A writes {FALLBACK_MARKER} "{text_a}" (A, W, 1)\n\n'
                             "I couldn't check this point against the text. (A, W, 2)")
    assert [c["passage_id"] for c in rendered.citations] == ["a"]


def test_an_identical_line_just_above_is_not_repeated():
    rendered = show([exact(S4, False), exact(S4, False), Outcome(S1, "checked")], False, SOURCES)
    assert rendered.text.split("\n\n")[0] == couldnt_check_line([SOURCES["web:1"]])
    assert rendered.text.count("I couldn't check") == 1


def test_a_line_that_cannot_be_checked_is_never_shown_even_if_marked_passed():
    cut = Source("p", "comes early in wet years.", "A", "W", "1")          # the chunk began mid-sentence
    sentence = SentenceWire(id=1, text="x", support=[SupportWire(passage_id="p", quote="early in wet years")])
    lines = exact_lines(sentence, {"p": cut})
    assert not lines[0].checkable()
    assert show([Outcome(sentence, "exact", ((lines[0], True),))], False, {"p": cut}).status == "nothing_checked"
    long = Source("p", " ".join(["word"] * 151) + ".", "A", "W", "1")
    assert not ExactLine(long, 0, len(long.text), ()).checkable()


# ---- hard checks ----

def kinds(sentence):
    return [p.kind for p in sentence_problems(sentence, SOURCES)]


def test_the_spec_sentences_pass_their_hard_checks():
    assert [kinds(s) for s in (S1, S2, S3, S4)] == [[], [], [], []]


def test_fake_passages_and_quotes_are_evidence_problems_and_refuse_the_answer():
    fake = S3.model_copy(update={"support": [SupportWire(passage_id="nope", quote="one two three four"),
                                             SupportWire(passage_id="t-2-5", quote="plant his oats ere the frost")]})
    assert kinds(fake) == ["unknown passage", "quote not found"]
    problems = {1: sentence_problems(fake, SOURCES)}
    assert needs_correction(problems) and refused(problems)
    assert route(problems[1]) == "refuse"


@pytest.mark.parametrize("text, kind", [
    ("Thorn (the grower) warns.", "parentheses"),
    ("Thorn warns ) here.", "parentheses"),
    ("Thorn is QUOTED  exactly ,not paraphrased.", "reserved phrase"),
    ('Thorn says "plant his oats".', "quoted words not found"),
    ('Thorn says "plant his barley.', "quoted words not found"),
    ("Thorn says 'plant his oats' here.", "quoted words not found"),
])
def test_form_problems_get_the_correction_then_the_exact_quote_step(text, kind):
    sentence = S3.model_copy(update={"text": text})
    problems = sentence_problems(sentence, SOURCES)
    assert kind in [p.kind for p in problems]
    assert needs_correction({1: problems}) and not refused({1: problems})
    assert route(problems) == "exact"


def test_quoted_words_are_matched_like_quotes_with_their_edge_punctuation_trimmed():
    for text in ('Thorn says "plant his barley,".', 'Thorn says \u201cLet no man\u201d.',
                 "Thorn's rule, the growers' rule, says 'plant his barley' late.", "Don't plant 'til spring."):
        assert kinds(S3.model_copy(update={"text": text})) == [], text


def test_quoted_stretches():
    assert quoted_stretches('a "b c" d \u201ce\u201d') == ["b c", "e"]
    assert quoted_stretches('a "b') is None
    assert quoted_stretches("the farmers' rule and 'some say' it, don't") == ["some say"]


@pytest.mark.parametrize("support, kind", [
    ([SupportWire(passage_id="t-2-5", quote="plant his barley")], "quote length"),
    ([SupportWire(passage_id="t-2-4", quote=" ".join(DOCS[0].page_content.split()[:21]))], "quote length"),
    ([SupportWire(passage_id="t-2-5", quote="plant his barley ere")] * 4, "support count"),
])
def test_shape_problems_go_to_the_exact_quote_step_without_a_correction(support, kind):
    problems = sentence_problems(S3.model_copy(update={"support": support}), SOURCES)
    assert [p.kind for p in problems] == [kind]
    assert not needs_correction({1: problems})
    assert route(problems) == "exact"


def test_no_support_is_left_out_and_too_long_is_rewritten():
    assert route(sentence_problems(S3.model_copy(update={"support": []}), SOURCES)) == "left_out"
    long = S3.model_copy(update={"text": " ".join(["frost"] * 61) + "."})
    assert kinds(long) == ["too long"]
    assert route(sentence_problems(long, SOURCES)) == "rewrite"
    assert route(sentence_problems(long, SOURCES), rewritten=True) == "exact"
    assert route([]) == "check"
    assert route([Problem("too long"), Problem("quote length")]) == "exact"
    assert route([Problem("no text")]) == "exact"


def test_the_writers_ids_are_replaced_by_positions():
    answer = AnswerWire(sentences=[S2.model_copy(update={"id": 7}), S1.model_copy(update={"id": 7})],
                        leaves_gaps=False)
    assert [s.id for s in numbered(answer).sentences] == [1, 2]


# ---- triggers and decisions ----

def test_high_risk():
    assert high_risk("All growers expect frost.", "Some growers expect frost.")
    assert high_risk(" ".join(["frost"] * 41), " ".join(["frost"] * 41))
    assert not high_risk("Some growers expect frost.", "Some growers expect frost.")


def test_check_a_uses_the_threshold_for_the_risk_plus_drift():
    t = Thresholds(normal=0.5, strict=0.8, drift=0.05)
    assert check_a_passes(0.55, False, t) and not check_a_passes(0.549, False, t)
    assert check_a_passes(0.851, True, t) and not check_a_passes(0.849, True, t)


def test_check_b_passes_only_on_six_noes():
    assert check_b_passes([False] * 6)
    assert not check_b_passes([False] * 5 + [True])
    assert not check_b_passes([False] * 5)
    assert not check_b_passes(None)
    assert check_b_passes([False], questions=1)


def test_a_rewrite_must_keep_exactly_the_same_supports():
    assert same_supports(S1, S1.model_copy(update={"text": "Other words."}))
    assert not same_supports(S1, S1.model_copy(update={"support": S1.support * 2}))
    assert not same_supports(S1, S2)


# ---- review fixes ----

@pytest.mark.parametrize("text", [
    "Thorn warns \uff08Thorn, A Treatise, 2.4\uff09 here.",    # full-width
    "Thorn warns \ufe59so\ufe5a here.", "Thorn warns \u2768so\u2769 here.", "Thorn warns \u207dso\u207e here.",
])
def test_look_alike_parentheses_are_parentheses(text):
    assert "parentheses" in kinds(S3.model_copy(update={"text": text}))


def test_brackets_and_low_quotation_marks_are_not_parentheses():
    assert kinds(S3.model_copy(update={"text": "Thorn warns [the grower] here."})) == []


@pytest.mark.parametrize("text", [
    "Thorn is quoted\u200bexactly, not paraphrased.", "Thorn is quoted ex\u00adactly, not paraphrased.",
    "Thorn is \uff51uoted exactly, not paraphrased.",
])
def test_invisible_or_look_alike_characters_do_not_hide_the_reserved_phrase(text):
    assert "reserved phrase" in kinds(S3.model_copy(update={"text": text}))


@pytest.mark.parametrize("text, ok", [
    ("Thorn says \u00abplant his oats\u00bb here.", False),
    ("Thorn says \u00abplant his barley\u00bb here.", True),
    ("Thorn says \u201eplant his oats\u201c here.", False),
    ("Thorn says \u2039plant his oats\u203a here.", False),
    ("Thorn says \u2019tis wise to 'plant his barley' late.", True),
])
def test_guillemets_and_low_marks_are_checked_and_elisions_are_not_quotes(text, ok):
    assert (kinds(S3.model_copy(update={"text": text})) == []) is ok


def test_no_double_space_before_marks():
    source = Source("p", "x", "A", "W", "1")
    assert checked_sentence("Frost comes .", [source]) == "Frost comes (A, W, 1)."


def test_chunk_metadata_marks_cut_edges():
    def source(chunk, count):
        return Source.from_document(Document(page_content="Frost comes early. It is so.", metadata={
            "author": "A", "work": "W", "locator": "1", "passage_id": "p", "chunk": chunk, "chunk_count": count}))
    assert (source(0.0, 1.0).starts_cut, source(0.0, 1.0).ends_cut) == (False, False)
    assert (source(1.0, 3.0).starts_cut, source(1.0, 3.0).ends_cut) == (True, True)
    middle = source(1.0, 3.0)
    first = SentenceWire(id=1, text="x", support=[SupportWire(passage_id="p", quote="frost comes early")])
    inner = Source(**{**middle.__dict__, "text": "Frost comes early. Frost is cold. It is so."})
    assert not exact_lines(first, {"p": middle})[0].checkable()          # a capital does not hide the cut
    assert ExactLine(inner, 19, 33, ()).checkable()                      # a middle sentence is whole


def _render_raises(outcomes, answer=None):
    answer = answer or AnswerWire(sentences=[o.sentence for o in outcomes], leaves_gaps=False)
    with pytest.raises(ValueError):
        render(answer, outcomes, SOURCES)


def test_render_refuses_outcomes_that_do_not_fit_the_answer():
    _render_raises([Outcome(S1, "checked")], AnswerWire(sentences=[S1, S2], leaves_gaps=False))     # one missing
    _render_raises([], AnswerWire(sentences=[S1], leaves_gaps=False))                               # all missing
    _render_raises([Outcome(S3.model_copy(update={"text": "Thorn (x) warns."}), "checked")])        # not checked
    _render_raises([Outcome(S1, "left_out")])                                                       # has supports
    _render_raises([Outcome(S1, "shown")])
    edited = Outcome(S1.model_copy(update={"text": "Thorn says frost comes."}), "checked")
    _render_raises([edited], AnswerWire(sentences=[S1], leaves_gaps=False))                         # not a rewrite
    swapped = Outcome(S1.model_copy(update={"support": S2.support}), "checked", rewritten=True)
    _render_raises([swapped], AnswerWire(sentences=[S1], leaves_gaps=False))                        # new supports
    rewrite = Outcome(S1.model_copy(update={"text": "Thorn says frost usually comes after the first full moon "
                                                    "of autumn."}), "checked", rewritten=True)
    assert render(AnswerWire(sentences=[S1], leaves_gaps=False), [rewrite], SOURCES).status == "checked"


# ---- final-check fixes ----

def test_render_refuses_exact_quote_lines_that_are_not_the_sentences_own():
    barley = exact_lines(S3, SOURCES)[0]
    _render_raises([Outcome(S4, "exact", ((barley, True),))])
    whole = exact_lines(S1, SOURCES)[0]
    clipped = ExactLine(whole.source, whole.start, whole.source.text.index(" though"), whole.quotes)
    _render_raises([Outcome(S1, "exact", ((clipped, True),))])
    _render_raises([Outcome(S1, "exact", ())])                    # a line left out silently


@pytest.mark.parametrize("text", [
    "Thorn says \uff02plant his oats\uff02 here.",                 # full-width marks become plain ones
    "Thorn says \u201fplant his oats\u201d here.", "Thorn says \u275dplant his oats\u275e here.",
    "Thorn says `plant his oats` here.",
    'Thorn says \u201cplant his "oats" ere\u201d here.',          # mixed kinds of mark
])
def test_unusual_or_mixed_quotation_marks_get_the_correction(text):
    problems = sentence_problems(S3.model_copy(update={"text": text}), SOURCES)
    assert {"unusual quotation marks", "quoted words not found"} & {p.kind for p in problems}
    assert needs_correction({1: problems}) and route(problems) == "exact"


@pytest.mark.parametrize("text", ["Thorn is quoted\ufe0f exactly, not paraphrased.",
                                  "Thorn is quoted\u034f exactly, not paraphrased."])
def test_variation_selectors_do_not_hide_the_reserved_phrase(text):
    assert "reserved phrase" in kinds(S3.model_copy(update={"text": text}))


def test_a_sentence_without_letters_has_no_text():
    assert "no text" in kinds(S3.model_copy(update={"text": " . "}))


def test_a_later_chunk_is_cut_at_its_start_even_without_a_count():
    source = Source.from_document(Document(page_content="Frost comes.", metadata={
        "author": "A", "work": "W", "locator": "1", "passage_id": "p", "chunk": 2.0}))
    assert (source.starts_cut, source.ends_cut) == (True, False)
