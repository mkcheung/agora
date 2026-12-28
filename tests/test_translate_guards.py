"""Offline tests for the translate node's guards: section choice, the cost warning, and added notes.

No model is called: ChatOpenAI and load_work are replaced with fakes.
"""

import importlib

import pytest
from langchain_core.documents import Document
from langchain_core.exceptions import OutputParserException
from langchain_core.messages import AIMessage

import reader
from reader import (
    CONFIRM_COST_PHRASE,
    MAX_TRANSLATION_CHARS,
    cost_warning,
    estimate_translation,
    needs_cost_confirmation,
    strip_added_notes,
)

TITLE = "A Test Work"


def para(n, text, chapter):
    return Document(page_content=text, metadata={
        "block_id": f"b{n}", "locator": f"Chapter {chapter}, paragraph {n}", "paragraph": n,
        "content_type": "prose", "chapter": chapter, "work": TITLE})


def work(chapters=3, paragraphs_per_chapter=4, chars=1_000):
    """A work whose chapters hold paragraphs_per_chapter paragraphs of `chars` characters each."""
    docs, n = [], 0
    for chapter in range(1, chapters + 1):
        for _ in range(paragraphs_per_chapter):
            n += 1
            docs.append(para(n, f"P{n} " + "x" * (chars - len(f"P{n} ")), str(chapter)))
    return docs


# --- reader: estimate and confirmation ---

def test_estimate_counts_batches_words_and_dollars():
    docs = [Document(page_content="word " * 2_000, metadata={"content_type": "prose"}) for _ in range(5)]
    est = estimate_translation(docs, batch_chars=20_000)
    assert est.chars == 50_000 and est.words == 10_000 and est.calls == 3
    # 12,500 source tokens + 3 x 500 prompt tokens in; 18,750 out
    assert est.usd == pytest.approx((14_000 * 0.75 + 18_750 * 4.50) / 1_000_000)


def test_confirmation_needed_only_over_the_limit_and_without_the_phrase():
    small, large = work(1, 1, 1_000), work(1, 40, 1_000)
    assert not needs_cost_confirmation(small, "Translate it")
    assert needs_cost_confirmation(large, "Translate it")
    assert not needs_cost_confirmation(large, f"Translate it. {CONFIRM_COST_PHRASE}")
    assert not needs_cost_confirmation(large, "translate it, i  ACCEPT the\ncost")


def test_limit_is_exclusive():
    exact = [Document(page_content="x" * MAX_TRANSLATION_CHARS, metadata={})]
    assert not needs_cost_confirmation(exact, "Translate it")


def test_warning_names_size_cost_and_how_to_confirm():
    text = cost_warning(TITLE, "the whole", work(1, 40, 1_000))
    assert TITLE in text and "the whole" in text and CONFIRM_COST_PHRASE in text
    assert "$" in text and "80 words" in text


# --- reader: added notes ---

SOURCE = "It is the first paragraph.\n\nIt is the second paragraph."


@pytest.mark.parametrize("ending", [
    "\n\nNote: I rendered 'commonwealth' as 'state'.",
    "\n\n---\n\nTranslator's note: the original is ambiguous here.",
    "\n\n*Translator’s note:* the original is ambiguous here.",
    "\n\nNotes:\n\n- 'Wit' means intelligence.\n\n- 'Prince' means ruler.",
    "\n\n[Note: a term of art is kept.]\n\n",
])
def test_trailing_added_note_is_removed(ending):
    body = "This is the first paragraph.\n\nThis is the second paragraph."
    assert strip_added_notes(body + ending, SOURCE) == body


def test_authors_nb_translated_as_note_is_kept():
    source = "The argument.\n\nN.B. This holds only in time of peace."
    text = "The argument, modernized.\n\nNote: this holds only in peacetime."
    assert strip_added_notes(text, source) == text


def test_translation_without_notes_is_untouched():
    text = "First.\n\n- a list item from the source\n\n---"
    assert strip_added_notes(text, SOURCE) is text


def test_note_that_the_source_has_is_kept():
    source = "The argument.\n\nNote: the author's own remark."
    text = "The argument, modernized.\n\nNote: the author's own remark, modernized."
    assert strip_added_notes(text, source) == text


def test_note_in_the_middle_is_not_removed():
    text = "First.\n\nNote: something.\n\nThe translation goes on."
    assert strip_added_notes(text, SOURCE) == text


def test_a_translation_that_is_only_a_note_is_left_alone():
    text = "Note: nothing else."
    assert strip_added_notes(text, SOURCE) == text


# --- the translate node, with fake models ---

class FakeLLM:
    """Stands in for ChatOpenAI: translations echo the source; selection returns a set reply."""

    def __init__(self, selection=None, translate_reply=None):
        self.selection = selection
        self.translate_reply = translate_reply or (lambda source: f"MODERN {source}")
        self.translation_calls = 0

    def __call__(self, prompt_value):
        self.translation_calls += 1
        human = prompt_value.to_messages()[-1].content
        source = human.split("prose: \n\n ", 1)[1].rsplit(" \n Perform the translation.", 1)[0]
        return AIMessage(content=self.translate_reply(source))

    def with_structured_output(self, schema):
        def select(_prompt_value):
            if isinstance(self.selection, Exception):
                raise self.selection
            return schema(**self.selection)
        return select


@pytest.fixture
def pq(monkeypatch):
    # philosophy_query builds a TavilySearch at import, which only checks the key is present.
    monkeypatch.setenv("TAVILY_API_KEY", "test-placeholder-not-a-key")
    module = importlib.import_module("philosophy_query")
    return module


def shown(pq, translation):
    """The translation as readers see it: labelled unchecked once philosophy_query imports the label."""
    label = getattr(pq, "label_unchecked_translation", None)
    return label(translation) if label else translation


def run(pq, monkeypatch, docs, question, sections=(), **llm):
    from translation_requests import WorkResolution

    fake = FakeLLM(**llm)
    monkeypatch.setattr(pq, "ChatOpenAI", lambda **_: fake)
    monkeypatch.setattr(pq, "resolve_work_title", lambda title: WorkResolution(title))
    monkeypatch.setattr(pq, "load_work", lambda title: list(docs))
    state = {"question": question, "work_to_translate": [TITLE], "sections_to_translate": list(sections)}
    return pq.translate(state), fake


def test_malformed_selection_reply_gives_a_message_not_a_crash(pq, monkeypatch):
    out, fake = run(pq, monkeypatch, work(), "Translate the discussion of liberty", ["the discussion of liberty"],
                    selection=OutputParserException("not JSON"))
    assert "couldn't work out which part" in out["display_answer"] and fake.translation_calls == 0


@pytest.mark.parametrize("selection", [
    {"status": "matched", "section_ids": [], "reason": "", "clarification": ""},
    {"status": "matched", "section_ids": ["s99"], "reason": "", "clarification": ""},
])
def test_matched_without_usable_ids_gives_a_message(pq, monkeypatch, selection):
    out, fake = run(pq, monkeypatch, work(), "Translate the discussion of liberty", ["the discussion of liberty"], selection=selection)
    assert "couldn't work out which part" in out["display_answer"] and fake.translation_calls == 0


def test_not_found_message_has_no_dangling_colon(pq, monkeypatch):
    selection = {"status": "not_found", "section_ids": [], "reason": "There is no chapter 9", "clarification": ""}
    out, _ = run(pq, monkeypatch, work(), "Translate the discussion of liberty", ["the discussion of liberty"], selection=selection)
    assert out["display_answer"] == "There is no chapter 9"


def test_clarification_keeps_reason_and_question(pq, monkeypatch):
    selection = {"status": "clarification_needed", "section_ids": [], "reason": "Two chapters match",
                 "clarification": "Did you mean chapter 1 or 2?"}
    out, _ = run(pq, monkeypatch, work(), "Translate the discussion of liberty", ["the discussion of liberty"], selection=selection)
    assert out["display_answer"] == "Two chapters match: Did you mean chapter 1 or 2?"


def test_small_section_is_translated_without_a_warning(pq, monkeypatch):
    selection = {"status": "matched", "section_ids": ["s2"], "reason": "", "clarification": ""}
    out, fake = run(pq, monkeypatch, work(), "Translate chapter 2", ["chapter 2"], selection=selection)
    assert "translation" in out and "P5 " in out["translation"] and "P4 " not in out["translation"]
    assert fake.translation_calls == 1


def test_whole_large_work_warns_and_spends_nothing(pq, monkeypatch):
    docs = work(chapters=10, paragraphs_per_chapter=5, chars=1_000)  # 50,000 characters
    out, fake = run(pq, monkeypatch, docs, f"Translate {TITLE}")
    assert "translation" not in out and fake.translation_calls == 0
    assert "the whole" in out["display_answer"] and CONFIRM_COST_PHRASE in out["display_answer"]


def test_large_section_warns_too(pq, monkeypatch):
    docs = work(chapters=2, paragraphs_per_chapter=40, chars=1_000)  # 40,000 characters a chapter
    selection = {"status": "matched", "section_ids": ["s1"], "reason": "", "clarification": ""}
    out, fake = run(pq, monkeypatch, docs, "Translate chapter 1", ["chapter 1"], selection=selection)
    assert "translation" not in out and fake.translation_calls == 0
    assert '"chapter 1"' in out["display_answer"]


def test_confirmed_whole_work_is_translated_in_batches_without_added_notes(pq, monkeypatch):
    docs = work(chapters=10, paragraphs_per_chapter=5, chars=1_000)
    out, fake = run(pq, monkeypatch, docs, f"Translate {TITLE}. {CONFIRM_COST_PHRASE}",
                    translate_reply=lambda source: f"MODERN {source}\n\nNote: I modernized the spelling.")
    assert fake.translation_calls == len(reader.batch_paragraphs(docs))
    assert "Note:" not in out["translation"]
    assert all(f"P{n} " in out["translation"] for n in range(1, 51))


def test_small_whole_work_needs_no_confirmation(pq, monkeypatch):
    out, fake = run(pq, monkeypatch, work(1, 3, 1_000), f"Translate {TITLE}")
    assert "translation" in out and fake.translation_calls == 1


def test_original_question_keeps_book_scope_when_classifier_drops_it(pq, monkeypatch):
    docs = [para(1, "BOOK ONE", 2), para(2, "BOOK TWO", 2)]
    docs[0].metadata['book'] = 'Book I'
    docs[1].metadata['book'] = 'Book II'
    out, fake = run(pq, monkeypatch, docs, "Translate Book II, Chapter II", ["Chapter II"])
    assert 'BOOK TWO' in out['translation'] and 'BOOK ONE' not in out['translation']
    assert fake.translation_calls == 1


def test_original_explicit_request_is_not_broadened_to_whole_work(pq, monkeypatch):
    out, fake = run(pq, monkeypatch, work(), "Translate Chapter II", [])
    assert 'P5 ' in out['translation'] and 'P1 ' not in out['translation'] and 'P9 ' not in out['translation']
    assert fake.translation_calls == 1


def test_repeated_chapter_number_asks_before_any_translation(pq, monkeypatch):
    docs = [para(1, "BOOK ONE", 6), para(2, "BOOK TWO", 6)]
    docs[0].metadata['book'] = 'Book I'
    docs[1].metadata['book'] = 'Book II'
    out, fake = run(pq, monkeypatch, docs, 'Translate Chapter VI', ['Chapter VI'])
    assert 'display_answer' in out and 'translation' not in out
    assert fake.translation_calls == 0


def test_paragraph_request_is_not_broadened_to_its_whole_chapter(pq, monkeypatch):
    out, fake = run(pq, monkeypatch, work(), 'Translate Chapter II, paragraph 1', ['Chapter II'])
    assert 'display_answer' in out and fake.translation_calls == 0


def test_dropped_free_form_scope_still_calls_the_existing_section_selector(pq, monkeypatch):
    selection = {"status": "matched", "section_ids": ["s2"], "reason": "", "clarification": ""}
    out, fake = run(pq, monkeypatch, work(), 'Translate the discussion of liberty', [], selection=selection)
    assert 'P5 ' in out['translation'] and 'P1 ' not in out['translation'] and 'P9 ' not in out['translation']
    assert fake.translation_calls == 1


def test_unknown_work_returns_message_before_loading_or_translating(pq, monkeypatch):
    monkeypatch.setattr(pq, 'load_work', lambda _: pytest.fail('Loaded an unknown work'))
    out = pq.translate({'question': 'Translate Persian Letters', 'work_to_translate': ['Persian Letters']})
    assert 'display_answer' in out


@pytest.mark.parametrize('book,chapter', [('Book I', 1), ('Book XX', 2)])
def test_actual_source_notes_translated_as_trailing_notes_survive(pq, monkeypatch, book, chapter):
    title = 'The Spirit of Laws'
    placed = reader.place_notes(reader.load_work(title))
    docs = [doc for doc in placed if doc.metadata.get('book') == book and doc.metadata.get('chapter') == chapter]
    notes = [doc for doc in docs if reader.is_note(doc)]
    assert notes
    rendered = '\n\n'.join(doc.page_content for doc in docs if not reader.is_note(doc))
    rendered += '\n\nNote: ' + '\n\n'.join(doc.page_content for doc in notes)
    out, fake = run(pq, monkeypatch, docs, f'Translate {book}, Chapter {chapter}',
                    [f'{book}, Chapter {chapter}'], translate_reply=lambda _: rendered)
    assert fake.translation_calls == 1 and out['translation'] == shown(pq, rendered)


def test_note_free_batch_still_strips_added_commentary_after_note_bearing_batch(pq, monkeypatch):
    first, second = para(1, 'FIRST ' + 'x' * 3500, 1), para(2, 'SECOND ' + 'y' * 3500, 1)
    note = Document(page_content='A genuine source footnote.', metadata={
        **first.metadata, 'content_type': 'note', 'block_id': 'n1', 'reference_block_id': 'b1'})
    def render(source):
        if 'FIRST' in source:
            return 'First paragraph.\n\nNote: A genuine source footnote.'
        return 'Second paragraph.\n\nTranslator\'s note: I updated the style.'
    out, fake = run(pq, monkeypatch, [first, second, note], 'Translate the whole work', translate_reply=render)
    assert fake.translation_calls == 2
    assert out['translation'] == shown(pq, 'First paragraph.\n\nNote: A genuine source footnote.\n\nSecond paragraph.')


def test_failed_citations_are_a_service_message_without_modernization(pq, monkeypatch):
    from agora_service import normalize_result
    from ask import Citation, ResearchedResponse
    citation = Citation(author='Author', work=TITLE, chapter=None, quote='a source quote', passage_id='p1', locator='Chapter 2')
    response = ResearchedResponse(Answer='An unverified answer.', Citations=[citation])
    monkeypatch.setattr(pq, 'ChatOpenAI', lambda **_: pytest.fail('Modernized an unverified answer'))
    out = pq.modernize({'response': response, 'checks': [{'citation': citation, 'status': 'source mismatch'}]})
    assert out['response'] is None
    assert normalize_result(out)['kind'] == 'message'


def test_named_chapter_evidence_is_used_without_an_additional_search(pq, monkeypatch):
    expected = work(1, 2)
    monkeypatch.setattr(pq, 'retrieve_named_chapter', lambda question, author: expected)
    monkeypatch.setattr(pq, 'retrieve', lambda **_: pytest.fail('Repeated the search after exact chapter fetch'))
    assert pq.retrieve_author({'question': 'Explain Book I Chapter I', 'author': 'An Author'}) == {'documents': expected}


def test_broad_author_questions_keep_the_existing_search_route(pq, monkeypatch):
    expected = work(1, 2)
    monkeypatch.setattr(pq, 'retrieve_named_chapter', lambda question, author: None)
    calls = []
    def search(**kwargs):
        calls.append(kwargs)
        return expected
    monkeypatch.setattr(pq, 'retrieve', search)
    assert pq.retrieve_author({'question': 'What is liberty?', 'author': 'An Author'}) == {'documents': expected}
    assert calls == [{'question': 'What is liberty?', 'filters': {'author': 'An Author'}}]


def test_persistent_strength_loss_is_a_message_without_partial_translation(pq, monkeypatch):
    from agora_service import normalize_result
    first = para(1, 'FIRST ' + 'x' * 3500, 1)
    second = para(2, 'It is universally acknowledged. ' + 'y' * 3500, 1)
    def render(source):
        return 'First translated batch.' if 'FIRST' in source else 'It is generally acknowledged.'
    out, fake = run(pq, monkeypatch, [first, second], 'Translate the whole work', translate_reply=render)
    assert fake.translation_calls == 3  # One ordinary batch, then two bounded attempts.
    assert 'translation' not in out and 'First translated batch.' not in out['display_answer']
    assert normalize_result(out)['kind'] == 'message'
