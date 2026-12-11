"""Real catalog and scoped-selection regressions; no model or vector calls."""
import pytest
from langchain_core.documents import Document

from reader import list_sections, load_work, place_notes
from translation_requests import resolve_section_request, resolve_work_title

TITLE = 'The Spirit of Laws'
AUTHOR = 'Charles Louis de Secondat, Baron de Montesquieu'


def paragraphs():
    return [Document(page_content=f'{book}.{chapter}', metadata={
        'work': TITLE, 'author': AUTHOR, 'book': f'Book {book}', 'chapter': chapter,
        'volume': 'Volume 1', 'content_type': 'prose', 'block_id': f'{book}:{chapter}',
        'paragraph': chapter, 'locator': f'Book {book}, Chapter {chapter}',
    }) for book in ('I', 'II') for chapter in (1, 2, 3)]


def resolve(request, original=None, docs=None):
    docs = paragraphs() if docs is None else docs
    return resolve_section_request(request, docs, list_sections(docs), original_question=original)


@pytest.mark.parametrize('title', [TITLE, 'The Spirit of the Laws', f'{AUTHOR}: {TITLE}',
                                  f'Montesquieu: {TITLE}', '  the spirit OF laws '])
def test_title_aliases_are_limited_to_the_actual_catalog(title):
    assert resolve_work_title(title, {TITLE: paragraphs()}).title == TITLE


@pytest.mark.parametrize('title', ['Persian Letters', f'{AUTHOR}: Persian Letters',
                                  f'John Locke: {TITLE}', f'Unknown: {TITLE}', AUTHOR, None])
def test_unknown_or_wrongly_attributed_titles_cannot_open_a_work(title):
    result = resolve_work_title(title, {TITLE: paragraphs()})
    assert result.title is None and result.message


@pytest.mark.parametrize('portion', ['Book II, Chapter II', 'Book 2 chapter 2', 'Translate Book ii, Chapter 2'])
def test_arabic_and_roman_scope_select_the_same_existing_chapter(portion):
    assert resolve(portion).section_ids == ('s5',)


def test_bare_repeated_chapter_clarifies_but_first_chapter_selects_first():
    assert resolve('Chapter I').status == 'clarification_needed'
    assert resolve('the first chapter').section_ids == ('s1',)
    assert resolve('the first chapter of Book II').section_ids == ('s4',)


def test_original_question_preserves_scope_and_blocks_conflicts():
    assert resolve('Chapter II', 'Translate Book II, Chapter II').section_ids == ('s5',)
    assert resolve('', 'Translate Book II, Chapter II').section_ids == ('s5',)
    assert resolve('Book I Chapter II', 'Translate Book II Chapter II').status == 'clarification_needed'


def test_ranges_require_every_chapter_and_preserve_order():
    assert resolve('Book II chapters I to III').section_ids == ('s4', 's5', 's6')
    assert resolve('Book II chapters I to IV').status == 'clarification_needed'
    assert resolve('Book II chapters III to I').status == 'clarification_needed'
    assert resolve('chapters I to III').status == 'clarification_needed'


@pytest.mark.parametrize('portion', ['Book II Chapter II paragraph 1', 'Book II Chapter II §1',
    'Book II Chapter II lines 1-3', 'Chapter II without notes', 'Chapter II and III',
    'Chapter IIX', 'Chapter 0', 'Book II chapters 1 to', 'Book II Chapter -2'])
def test_unresolved_or_finer_scope_never_silently_broadens(portion):
    assert resolve(portion).status in {'clarification_needed', 'not_found'}


def test_out_of_range_is_not_sent_back_to_the_model_to_guess():
    assert resolve('Book III Chapter II').status == 'not_found'


@pytest.mark.parametrize('portion', ['the second chapter of Book II', 'the last chapter of Book II',
    'the first half of Book II Chapter II', 'subsection 2 of Book II Chapter II',
    'the final passage of Book II Chapter II', 'Chapter two of Book II',
    'the first 100 words of Book II Chapter II'])
def test_partially_parsed_requests_cannot_translate_a_broader_book_or_chapter(portion):
    assert resolve('', portion).status == 'clarification_needed'


def test_first_chapter_in_repeated_book_requires_a_volume():
    docs = paragraphs()
    for doc in docs[3:]:
        doc.metadata.update(book='Book I', volume='Volume 2')
    assert resolve('the first chapter of Book I', docs=docs).status == 'clarification_needed'
    assert resolve('the first chapter of Book I in Volume 2', docs=docs).section_ids == ('s4',)


def test_free_form_descriptions_remain_available_to_the_existing_selector():
    assert resolve('the discussion of liberty').status == 'defer'
    assert resolve('', 'Translate the whole work').status == 'whole'


def test_numbers_inside_a_canonical_title_are_not_section_requests():
    title = 'An Essay Concerning Humane Understanding, Volume 1 / MDCXC, Based on the 2nd Edition, Books 1 and 2'
    docs = paragraphs()
    for doc in docs:
        doc.metadata['work'] = title
    assert resolve('', f'Translate {title}', docs).status == 'whole'
    assert resolve('Book II Chapter 2', f'Translate Book II Chapter 2 of {title}', docs).section_ids == ('s5',)
    assert resolve('', f'Translate {title.replace("Volume 1", "Volume  1")}', docs).status == 'whole'


def test_fractional_range_ends_and_huge_numbers_do_not_truncate_or_crash():
    assert resolve('Book II chapters 1 to 2.5').status == 'clarification_needed'
    assert resolve('Chapter ' + '9' * 5000).status == 'clarification_needed'


def test_dropped_free_form_scope_defers_to_selection_instead_of_the_whole_work():
    assert resolve('', f'Translate the discussion of liberty in {TITLE}').status == 'defer'
    assert resolve('', 'Translate the discussion of liberty throughout the whole work').status == 'defer'


@pytest.mark.parametrize('portion', ['Translate the whole work except its introduction',
    'Book II Chapter II without its footnotes', 'Book II Chapter II leaving out its conclusion'])
def test_omissions_are_not_ignored_when_selecting_a_complete_section(portion):
    assert resolve('', portion).status == 'clarification_needed'


def test_structural_section_labels_in_existing_smith_and_hume_works_still_resolve():
    for title, portion in [('The Theory of Moral Sentiments, 1777 Text', 'Part I, Section I, Chapter I'),
                           ('An Enquiry Concerning Human Understanding', 'Section IV, Part I')]:
        docs = place_notes(load_work(title))
        result = resolve(portion, docs=docs)
        assert result.status == 'matched' and len(result.section_ids) == 1


@pytest.mark.parametrize('portion,book,chapter', [('Book I Chapter I', 'Book I', 1),
    ('Book XX Chapter II', 'Book XX', 2), ('Book XXVI Chapter II', 'Book XXVI', 2)])
def test_actual_montesquieu_locations_resolve_to_their_real_reader_sections(portion, book, chapter):
    docs = place_notes(load_work(TITLE))
    sections = list_sections(docs)
    result = resolve_section_request(portion, docs, sections)
    assert result.status == 'matched' and len(result.section_ids) == 1
    selected = next(section for section in sections if section.id == result.section_ids[0])
    assert docs[selected.start].metadata['book'] == book
    assert docs[selected.start].metadata['chapter'] == chapter
