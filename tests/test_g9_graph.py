"""G9 may add its declared authors and the owner's exact routing connection; all other AST nodes stay fixed."""
import ast
import subprocess
from pathlib import Path
from g9_graph_scope import remove_approved_routing_connection, remove_display_guards

ROOT=Path(__file__).resolve().parents[1]
G9_AUTHORS={'James Sullivan','James Winthrop','Elbridge Gerry','Oliver Ellsworth','Maryland Landholder',
 'William Williams','Roger Sherman','New York Cato','New York Caesar','Abraham Yates Jr.','Samuel Chase',
 'Luther Martin','Spencer Roane','Hugh Williamson','Mercy Otis Warren','Noah Webster','Melancton Smith',
 'Pelatiah Webster','Tench Coxe','James Wilson','John Dickinson','Alexander Contee Hanson','Edmund Randolph',
 'Federal Farmer','George Mason','James Iredell','David Ramsay'}

def unchanged_beyond_authors(source):
    old=ast.parse(subprocess.check_output(['git','show','b4bf2f2:philosophy_query.py'],cwd=ROOT,text=True))
    current=ast.parse(source)
    if not remove_approved_routing_connection(current):return False
    if not remove_display_guards(current):return False
    author=next(n for n in current.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='Author' for t in n.targets))
    additions=[v.value for v in author.value.slice.elts if v.value in G9_AUTHORS]
    if len(additions)!=27 or set(additions)!=G9_AUTHORS:return False
    author.value.slice.elts=[v for v in author.value.slice.elts if v.value not in G9_AUTHORS]
    return ast.dump(current)==ast.dump(old)

def test_only_the_exact_twenty_seven_author_values_are_added():
    source=(ROOT/'philosophy_query.py').read_text()
    assert unchanged_beyond_authors(source)
    assert not unchanged_beyond_authors(source.replace('"David Ramsay"]','"David Ramsay", "Unlisted G9 Author"]'))
    assert not unchanged_beyond_authors(source.replace('"David Ramsay"]','"David Ramsay", "David Ramsay"]'))
    assert not unchanged_beyond_authors(source.replace('"David Ramsay"]','"Someone Else"]'))
    assert not unchanged_beyond_authors(source.replace('if not titles:', 'if titles:'))
    assert not unchanged_beyond_authors(source.replace('ANSWER_MODEL = "anthropic:claude-sonnet-5-5"','ANSWER_MODEL = "changed"'))

def test_existing_guards_reject_an_unlisted_author_or_graph_edit():
    from test_g8_reading import graph_changes
    from test_montesquieu_review import _graph_wiring_dumps
    source=(ROOT/'philosophy_query.py').read_text()
    extra=source.replace('"David Ramsay"]','"David Ramsay", "Unlisted G9 Author"]')
    assert extra!=source and not graph_changes(extra)
    assert _graph_wiring_dumps(extra)[0]!=_graph_wiring_dumps(extra)[1]
    changed=source.replace('ANSWER_MODEL = "anthropic:claude-sonnet-5-5"','ANSWER_MODEL = "changed"')
    assert _graph_wiring_dumps(changed)[0]!=_graph_wiring_dumps(changed)[1]

def test_routing_connection_guard_rejects_different_inputs_or_additional_edits():
    source=(ROOT/'philosophy_query.py').read_text()
    for before,after in (
        ('corpus_authors=get_args(Author)','corpus_authors=get_args(str)'),
        ('normalize_g9_routes(question, {','normalize_g9_routes(state["question"], {'),
        ('Literal, get_args','Literal, get_args as another_name'),
        ('from query_routing import normalize_g9_routes','from query_routing import normalize_g9_routes, other'),
        ('workflow.add_edge(START,\'classify\')','workflow.add_edge(START,\'generate\')'),
    ):
        changed=source.replace(before,after)
        assert changed!=source
        assert not unchanged_beyond_authors(changed)
    stripped=ast.parse(source)
    assert remove_approved_routing_connection(stripped)
    assert not unchanged_beyond_authors(ast.unparse(stripped))
