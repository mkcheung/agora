"""Printed G8 units resolve before generic chapter rules, with no model calls."""
import ast
import subprocess
from pathlib import Path

import pytest

import reader
from parsers import G8_TITLES
from translation_requests import resolve_section_request

pytestmark = pytest.mark.usefixtures('require_epubs')


def resolve(key, portion, original=None):
    paragraphs = reader.place_notes(reader.load_work(G8_TITLES[key]))
    sections = reader.list_sections(paragraphs)
    result = resolve_section_request(portion, paragraphs, sections, original_question=original)
    selected = reader.select_sections(paragraphs, sections, result.section_ids) if result.status == 'matched' else []
    return result, selected


@pytest.mark.parametrize('portion', ['Federalist No. 51', 'Federalist 51', 'No. 51', 'number 51', 'the 51st Federalist'])
def test_every_federalist_form_selects_only_that_paper(portion):
    result, docs = resolve('federalist', portion, f'Translate {portion} of The Federalist Papers')
    assert result.status == 'matched'
    assert {d.metadata['division'] for d in docs} == {'Federalist No. 51'}
    assert 'authorship disputed' in reader.translation_source(docs).casefold()


@pytest.mark.parametrize('portion', ['Amendment II', 'the Second Amendment', '2nd Amendment', 'Amendment 2'])
def test_every_amendment_form_is_the_complete_provision(portion):
    result, docs = resolve('bill_of_rights', portion, f'Translate {portion} of the Bill of Rights')
    assert result.status == 'matched' and len(docs) == 1
    assert docs[0].metadata['division'] == 'Amendment II'
    assert 'shall not be infringed' in docs[0].page_content


@pytest.mark.parametrize('portion,part', [('Article I', None), ('Article I, Section 8', 'Section 8'), ('Art. I, § 8', 'Section 8')])
def test_constitution_requires_the_same_article_and_section(portion, part):
    result, docs = resolve('constitution', portion, f'Translate {portion} of the Constitution')
    assert result.status == 'matched' and docs
    assert {d.metadata['division'] for d in docs} == {'Article I'}
    if part:
        assert {d.metadata['part'] for d in docs} == {part}


@pytest.mark.parametrize('heading', ['Preamble', 'Attestation'])
def test_constitution_unnumbered_units(heading):
    result, docs = resolve('constitution', 'the ' + heading)
    assert result.status == 'matched' and len(docs) == 1 and docs[0].metadata['heading'] == heading


@pytest.mark.parametrize('portion', ["Lincoln's Reply at Ottawa", 'Lincoln’s Reply at Ottawa'])
def test_a_named_turn_has_one_author_and_part(portion):
    result, docs = resolve('debates', portion, f'Translate {portion} of The Lincoln-Douglas Debates')
    assert result.status == 'matched'
    assert {d.metadata['author'] for d in docs} == {'Abraham Lincoln'}
    assert {d.metadata['part'] for d in docs} == {"Lincoln's Reply"}
    assert all('Ottawa' in d.metadata['division'] for d in docs)


def test_whole_freeport_and_ambiguous_rejoinder():
    result, docs = resolve('debates', 'the Freeport debate')
    assert result.status == 'matched' and len(result.section_ids) == 2
    assert {d.metadata['part'] for d in docs} == {"Lincoln's Opening Speech", "Lincoln's Rejoinder"}
    result, _ = resolve('debates', "Lincoln's Rejoinder")
    assert result.status == 'clarification_needed'
    assert all(p in result.reason for p in ('Freeport', 'Charleston', 'Quincy'))


@pytest.mark.parametrize('key,portion,reason', [
    ('federalist','No. 86','Nos. 1–85'),
    ('bill_of_rights','Amendment XIII','Amendments I–X'),
    ('constitution','Article III, Section 8','Article III has Sections 1–3'),
    ('debates',"Douglas's Reply at Ottawa",'outside this library'),
])
def test_absent_units_are_fixed_refusals(key,portion,reason):
    result, docs = resolve(key, portion)
    assert result.status == 'not_found' and not docs and reason in result.reason


@pytest.mark.parametrize('key,portion', [('constitution','Article I Sections 8 and 9'), ('federalist','No. 51 paragraphs 1–2'), ('bill_of_rights','Amendment II except the first sentence'), ('debates',"Lincoln's Reply at Ottawa and Alton")])
def test_no_silent_broadening(key,portion):
    result, docs = resolve(key, portion)
    assert result.status == 'clarification_needed' and not docs


def test_classifier_cannot_substitute_a_different_valid_unit():
    result, docs = resolve('constitution', 'Article I Section 8', 'Translate Article III Section 8 of the Constitution')
    assert result.status == 'not_found' and not docs
    result, docs = resolve('bill_of_rights', 'Amendment I', 'Translate Amendment II of the Bill of Rights')
    assert result.status == 'clarification_needed' and not docs


def test_bare_numbers_do_not_resolve():
    for key in ('constitution', 'bill_of_rights', 'federalist', 'debates'):
        assert resolve(key, '1')[0].status != 'matched'


@pytest.mark.parametrize('portion', ['Article IIII', 'Article 0', 'Article VIII', 'Art. 0'])
def test_invalid_article_never_selects_unnumbered_text(portion):
    result, docs = resolve('constitution', portion)
    assert result.status in ('not_found', 'clarification_needed') and not docs


def test_an_unknown_ordinal_cannot_be_replaced_by_classifier():
    result, docs = resolve('bill_of_rights', 'Amendment II', 'Translate the Eleventh Amendment of the Bill of Rights')
    assert result.status == 'not_found' and not docs


@pytest.mark.parametrize('key,classified,original', [
    ('federalist', 'No. 51', 'Translate Federalist -1 of The Federalist Papers'),
    ('constitution', 'Article I', 'Translate Art. bad of The United States Constitution'),
])
def test_malformed_original_cannot_be_replaced_by_a_classifier_guess(key, classified, original):
    result, docs = resolve(key, classified, original)
    assert result.status in ('not_found', 'clarification_needed') and not docs


@pytest.mark.parametrize('key,portion', [('federalist', 'No. ' + '9'*5000), ('constitution', 'Article I Section ' + '9'*5000), ('bill_of_rights', '9'*5000 + 'st Amendment')])
def test_oversized_unit_numbers_are_refused_without_internal_error(key, portion):
    result, docs = resolve(key, portion)
    assert result.status in ('not_found', 'clarification_needed') and not docs


@pytest.mark.parametrize('key', ['federalist', 'debates'])
def test_every_full_g8_paper_or_turn_label_can_be_copied(key):
    paragraphs = reader.place_notes(reader.load_work(G8_TITLES[key]))
    sections = reader.list_sections(paragraphs)
    for section in sections:
        result = resolve_section_request(section.label, paragraphs, sections,
                                        original_question=f'Translate {section.label} of {G8_TITLES[key]}')
        assert result.section_ids == (section.id,), (section.label, result)


def graph_changes(source):
    """Normalize exactly D3's changes against the real G7 file, including translate()."""
    baseline = subprocess.check_output(['git','show','1194b67:philosophy_query.py'],text=True)
    tree, old = ast.parse(source), ast.parse(baseline)
    from g9_graph_scope import remove_approved_routing_connection, remove_display_guards
    if not remove_approved_routing_connection(tree):return False
    if not remove_display_guards(tree):return False
    authors = {'Alexander Hamilton','James Madison','John Jay','Abraham Lincoln','Stephen A. Douglas',
               'John Adams','Daniel Leonard','Henry Highland Garnet','Federal Convention of 1787','First Federal Congress'}
    g9_authors = {'James Sullivan','James Winthrop','Elbridge Gerry','Oliver Ellsworth','Maryland Landholder',
                  'William Williams','Roger Sherman','New York Cato','New York Caesar','Abraham Yates Jr.',
                  'Samuel Chase','Luther Martin','Spencer Roane','Hugh Williamson','Mercy Otis Warren',
                  'Noah Webster','Melancton Smith','Pelatiah Webster','Tench Coxe','James Wilson',
                  'John Dickinson','Alexander Contee Hanson','Edmund Randolph','Federal Farmer',
                  'George Mason','James Iredell','David Ramsay'}
    for node in tree.body:
        if isinstance(node,ast.FunctionDef) and node.name=='translate':
            guard=ast.parse('if not titles:\n    return {"display_answer": "Please choose one available work from the library to read."}').body[0]
            node.body=[statement for statement in node.body if ast.dump(statement)!=ast.dump(guard)]
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='Author' for t in node.targets):
            values = node.value.slice.elts
            assert {v.value for v in values if v.value in authors} == authors
            assert {v.value for v in values if v.value in g9_authors} == g9_authors
            node.value.slice.elts = [v for v in values if v.value not in authors | g9_authors]
        if isinstance(node,ast.ImportFrom) and node.module=='reader':
            node.names = [a for a in node.names if a.name!='translation_source']
    for node in ast.walk(tree):
        if isinstance(node,ast.Constant) and node.value=='Authors from the corpus that the questions names or clearly refers to; empty if none':
            node.value='Authors from the corpus that the questions names; empty if none'
        if isinstance(node,ast.Assign) and isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name) and node.value.func.id=='translation_source':
            assert len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id=='source_text'
            assert ast.dump(node.value.args[0])==ast.dump(ast.Name(id='batch',ctx=ast.Load()))
            node.value=ast.parse('"\\n\\n".join(document.page_content for document in batch)', mode='eval').body
    return ast.dump(tree)==ast.dump(old)


def test_philosophy_query_contains_only_the_four_authorized_edits():
    source=(Path(__file__).resolve().parents[1]/'philosophy_query.py').read_text()
    assert graph_changes(source)
    assert not graph_changes(source.replace('ANSWER_MODEL = "anthropic:claude-sonnet-5-5"', 'ANSWER_MODEL = "changed"'))
    assert not graph_changes(source.replace('source_has_notes=source_has_notes', 'source_has_notes=False'))
    assert not graph_changes(source.replace('"David Ramsay"]', '"David Ramsay", "Unlisted G9 Author"]'))


def test_reading_without_one_work_asks_for_a_title_before_building_clients(monkeypatch):
    import importlib
    monkeypatch.setenv('TAVILY_API_KEY','test-placeholder-not-a-key')
    pq=importlib.import_module('philosophy_query')
    monkeypatch.setattr(pq,'ChatOpenAI',lambda **kwargs:pytest.fail('built a paid client for an empty title'))
    assert pq.translate({'work_to_translate':[]}) == {
        'display_answer':'Please choose one available work from the library to read.'}
