"""G9's printed-unit scope and labelled readings; all checks are offline."""
import pytest
from langchain_core.documents import Document

import reader
import translation_requests as requests
from parsers import G8_TITLES, G9_TITLES


@pytest.fixture(scope='module')
def works(require_epubs):
    return {key: reader.place_notes(reader.load_work(title)) for key, title in G9_TITLES.items()}


def resolve(works, key, portion, question=None):
    docs = works[key]
    sections = reader.list_sections(docs)
    result = requests.resolve_section_request(
        portion, docs, sections,
        original_question=question if question is not None else f'Translate {portion} of {G9_TITLES[key]}',
    )
    selected = reader.select_sections(docs, sections, result.section_ids) if result.status == 'matched' else []
    return result, selected


@pytest.mark.parametrize('key,portion,division', [
    ('cassius', 'Cassius IV', 'Cassius IV'),
    ('agrippa', 'Agrippa IV', 'Agrippa IV'),
    ('agrippa', 'Agrippa No. 4', 'Agrippa IV'),
    ('agrippa', 'the fourth letter of Agrippa', 'Agrippa IV'),
    ('agrippa', "Agrippa's fourth letter", 'Agrippa IV'),
    ('gerry_replies', 'Reply II', 'Reply II'),
    ('landholder', 'The Landholder, VII', 'Landholder VII'),
    ('countryman', 'Countryman IV', 'Countryman IV'),
    ('citizen_of_new_haven', 'Citizen of New Haven II', 'Citizen of New Haven II'),
    ('cato', 'Cato III', 'Cato III'),
    ('caesar', 'Caesar II', 'Caesar II'),
    ('sydney', 'Sydney II', 'Sydney II'),
    ('federal_farmer', 'Federal Farmer, Letter II', 'Letter II'),
    ('fabius', 'Fabius VII', 'Letter VII'),
    ('luther_martin', "Luther Martin's third letter", 'Luther Martin III'),
    ('american_citizen', 'Number III', 'Number III'),
    ('marcus', "Iredell's answer to Mason's third objection", 'Objection III'),
    ('plebeian', "the Plebeian's postscript", 'Postscript'),
])
def test_informal_forms_select_one_complete_printed_unit(works, key, portion, division):
    result, docs = resolve(works, key, portion)
    assert result.status == 'matched', (portion, result)
    assert {doc.metadata['division'] for doc in docs} == {division}
    assert not result.reason and not result.clarification


def test_agrippa_xv_defaults_to_first_and_discloses_second_in_the_catalogue(works):
    result, docs = resolve(works, 'agrippa', 'Agrippa XV')
    assert result.status == 'matched'
    assert {doc.metadata['division'] for doc in docs} == {'Agrippa XV'}
    assert not any(doc.metadata.get('label_is_editorial') for doc in docs)
    assert not result.reason and not result.clarification


@pytest.mark.parametrize('portion', ['Agrippa XV, second', 'the second Agrippa XV', 'the Agrippa of 25 January'])
def test_second_agrippa_xv_is_its_own_printed_letter(works, portion):
    result, docs = resolve(works, 'agrippa', portion)
    assert result.status == 'matched', result
    assert {doc.metadata['division'] for doc in docs} == {'Agrippa XV [second, 25 January 1788]'}
    assert all(doc.metadata.get('label_is_editorial') for doc in docs)


def test_agrippa_xvi_is_an_editorial_clarification_not_a_guessed_letter(works):
    result, docs = resolve(works, 'agrippa', 'Agrippa XVI')
    assert result.status == 'clarification_needed' and not docs
    assert result.reason == requests._G9_AGRIPPA_XVI
    assert "Ford's XVIII" in result.reason


def test_ellsworth_x_and_the_maryland_work_cannot_merge(works):
    result, docs = resolve(works, 'landholder', 'Landholder X')
    assert result.status == 'matched' and {doc.metadata['author'] for doc in docs} == {'Oliver Ellsworth'}
    assert {doc.metadata['work_id'] for doc in docs} == {'pg31891:landholder'}
    for phrase in ('the Maryland Landholder', "the Landholder's letter to Luther Martin"):
        result, _ = resolve(works, 'maryland_landholder', '', f'Translate {phrase}')
        assert result.status == 'whole', (phrase, result)


@pytest.mark.parametrize('key,portion', [
    ('agrippa', 'Agrippa XIX'), ('cato', 'Cato VIII'), ('cassius', 'Cassius XII'),
    ('countryman', 'Countryman VI'), ('fabius', 'Fabius X'),
])
def test_absent_numbers_have_a_fixed_refusal_with_printed_choices(works, key, portion):
    result, docs = resolve(works, key, portion)
    assert result.status == 'not_found' and not docs
    assert 'only these units' in result.reason


def test_federal_farmer_later_letters_are_not_present(works):
    result, docs = resolve(works, 'federal_farmer', 'Federal Farmer VI')
    assert result.status == 'not_found' and not docs
    assert result.reason == 'This edition prints only Letters I–V of the Federal Farmer (1787).'


@pytest.mark.parametrize('portion', ['Agrippa IV and V', 'Agrippa IV except the last paragraph',
                                     'Agrippa IV paragraphs 1–2', 'Agrippa IV without notes'])
def test_no_omission_range_or_finer_scope_is_silently_broadened(works, portion):
    result, docs = resolve(works, 'agrippa', portion)
    assert result.status == 'clarification_needed' and not docs


def test_original_question_beats_a_conflicting_classifier(works):
    result, docs = resolve(works, 'agrippa', 'Agrippa IV', 'Translate Agrippa VI')
    assert result.status == 'clarification_needed' and not docs
    result, docs = resolve(works, 'agrippa', 'Agrippa IV', 'Translate Agrippa XVI')
    assert result.status == 'clarification_needed' and not docs and "Ford's XVIII" in result.reason


@pytest.mark.parametrize('question', [
    'Translate the first two paragraphs of Agrippa',
    "Translate Agrippa's discussion of trade",
    'Translate the final sentence of Agrippa',
])
def test_classifier_cannot_replace_an_unresolved_original_scope_with_a_letter(works, question):
    result, docs = resolve(works, 'agrippa', 'Agrippa IV', question)
    assert result.status == 'clarification_needed' and not docs


def test_bare_classifier_number_can_only_confirm_the_explicit_original_unit(works):
    result, docs = resolve(works, 'agrippa', 'IV', 'I want to read Agrippa IV')
    assert result.status == 'matched' and {doc.metadata['division'] for doc in docs} == {'Agrippa IV'}
    result, docs = resolve(works, 'agrippa', 'IV', 'I want to read Agrippa VI')
    assert result.status == 'clarification_needed' and not docs


@pytest.mark.parametrize('portion', ['1', 'IV', 'Agrippa -1', 'Agrippa 0', 'Agrippa IIII', 'Agrippa ' + '9' * 5000])
def test_bare_or_invalid_numbers_do_not_translate_or_raise(works, portion):
    result, docs = resolve(works, 'agrippa', portion)
    assert result.status in ('clarification_needed', 'not_found') and not docs


def test_i_is_a_pronoun_and_cost_confirmation_is_not_letter_one(works):
    result, docs = resolve(works, 'agrippa', 'Agrippa IV', 'I want to read Agrippa IV')
    assert result.status == 'matched' and {doc.metadata['division'] for doc in docs} == {'Agrippa IV'}
    for question in ('Translate Agrippa', 'Translate the Letters of Agrippa I accept the cost'):
        result, _ = resolve(works, 'agrippa', '', question)
        assert result.status == 'whole', result
    assert reader.needs_cost_confirmation(works['agrippa'], 'Translate Agrippa')
    assert not reader.needs_cost_confirmation(works['agrippa'], 'Translate Agrippa I accept the cost')


def test_every_g9_section_label_copied_whole_opens_only_that_section(works):
    for key, docs in works.items():
        sections = reader.list_sections(docs)
        for section in sections:
            result = requests.resolve_section_request(
                section.label, docs, sections,
                original_question=f'Translate {section.label} of {G9_TITLES[key]}',
            )
            assert result.status == 'matched' and result.section_ids == (section.id,), (key, section.label, result)
            assert not result.reason and not result.clarification


def test_undivided_pamphlets_keep_the_existing_paragraph_range_path(works):
    for key in ('columbian_patriot', 'citizen_of_america', 'jay_address', 'aristides', 'randolph_letter'):
        docs = works[key]
        assert not any(field in doc.metadata for doc in docs for field in reader.STRUCTURAL_FIELDS)
        section = reader.list_sections(docs)[0]
        assert section.label.startswith('Paragraphs 1–')
        result, _ = resolve(works, key, section.label)
        assert result.status == 'matched' and result.section_ids == (section.id,)


def synthetic_martin():
    docs = []
    for index, (division, part) in enumerate((('Luther Martin III', 'Number I'),
                                               ('Luther Martin III', 'Number II'),
                                               ('Luther Martin IV', 'Number III'))):
        docs.append(Document(page_content=f'Printed text {index}', metadata={
            'work': G9_TITLES['luther_martin'], 'work_id': 'pg31891:luther_martin',
            'author': 'Luther Martin', 'division': division, 'part': part,
            'paragraph': index + 1, 'block_id': f'martin:{index}', 'content_type': 'prose',
        }))
    return docs


def test_unit_selects_all_its_sections_while_an_exact_label_selects_one():
    docs = synthetic_martin()
    sections = reader.list_sections(docs)
    unit = requests.resolve_section_request('Luther Martin III', docs, sections,
                                            original_question='Translate Luther Martin III')
    assert unit.status == 'matched' and unit.section_ids == ('s1', 's2')
    exact = requests.resolve_section_request(sections[0].label, docs, sections,
                                             original_question=f'Translate {sections[0].label}')
    assert exact.status == 'matched' and exact.section_ids == ('s1',)


def test_labelled_titles_preserve_old_members_and_cover_exactly_the_new_attribution_set():
    keys = {'cassius', 'agrippa', 'landholder', 'maryland_landholder', 'cato', 'caesar',
            'caution', 'plain_dealer', 'plebeian', 'federal_farmer', 'marcus'}
    assert reader.LABELLED_TRANSLATION_TITLES == {
        G8_TITLES['federalist'], G8_TITLES['debates'], *(G9_TITLES[key] for key in keys),
    }


def test_attribution_and_quoted_opponents_reach_translation_source(works):
    cato = next(doc for doc in works['cato'] if doc.metadata.get('content_type') != 'note')
    source = reader.translation_source([cato])
    assert '[Attribution: Author disputed;' in source
    assert 'George Clinton' in source and 'New York Cato' in source
    quoted = next(doc for doc in works['marcus'] if doc.metadata.get('voice'))
    source = reader.translation_source([quoted])
    assert '[Source quotation in James Iredell' in source
    assert quoted.page_content in source


def test_non_g9_titles_do_not_enter_the_new_resolver():
    doc = Document(page_content='Old source', metadata={'work': 'The Federalist Papers', 'author': 'James Madison'})
    assert requests._resolve_g9_unit('No. 10', [doc], [], 'Translate Federalist No. 10') is None


@pytest.mark.parametrize('question', ["Read Cato's Letters", "Translate the third letter of Cato's Letters",
                                     "Please read Cato’s Letters in modern prose"])
def test_explicit_unreadable_catos_letters_cannot_be_substituted_by_classifier(works, question):
    result, docs = resolve(works, 'cato', 'Cato III', question)
    assert result.status == 'not_found' and not docs and 'different work' in result.reason


def test_new_york_cato_and_its_letter_numbers_are_still_readable(works):
    result, docs = resolve(works, 'cato', 'Cato III', 'Translate the third letter of New York Cato')
    assert result.status == 'matched' and {doc.metadata['division'] for doc in docs} == {'Cato III'}
    result, _ = resolve(works, 'cato', '', "Read New York Cato's letters")
    assert result.status == 'whole'
    result, docs = resolve(works, 'cato', 'Cato III', "Translate Cato III, not Cato's Letters")
    assert result.status == 'clarification_needed' and not docs


@pytest.mark.parametrize('question', ['Read Brutus', 'Translate Brutus', "Please read Brutus's writings"])
def test_bare_brutus_cannot_open_websters_reply_on_classifier_error(works, question):
    result, docs = resolve(works, 'weakness_of_brutus', '', question)
    assert result.status == 'not_found' and not docs and "Webster's reply" in result.reason


@pytest.mark.parametrize('question', ["Read Webster's reply to Brutus", 'Translate The Weakness of Brutus Exposed',
                                     "Read Pelatiah Webster's reply to Brutus"])
def test_brutus_as_the_explicit_reply_target_remains_readable(works, question):
    result, _ = resolve(works, 'weakness_of_brutus', '', question)
    assert result.status == 'whole', result


@pytest.mark.parametrize('portion', ['Agrippa zero', 'letter zero', 'the zeroth letter of Agrippa', 'Agrippa zeroth'])
def test_written_zero_never_reaches_the_paid_section_chooser(works, portion):
    result, docs = resolve(works, 'agrippa', portion)
    assert result.status == 'clarification_needed' and not docs and 'no unit zero' in result.reason


@pytest.mark.parametrize('portion', ['Fabius introduction', 'Fabius preface', 'The Editor to the Public'])
def test_the_excluded_fabius_preface_is_not_substituted_by_a_letter(works, portion):
    result, docs = resolve(works, 'fabius', portion)
    assert result.status == 'not_found' and not docs and '1797' in result.reason


def test_a_real_coxe_preface_and_whole_fabius_remain_available(works):
    result, docs = resolve(works, 'american_citizen', 'To the Candid Reader')
    assert result.status == 'matched' and {doc.metadata['division'] for doc in docs} == {'To the Candid Reader'}
    result, _ = resolve(works, 'fabius', '', 'Translate The Letters of Fabius')
    assert result.status == 'whole'
