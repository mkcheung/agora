"""The three display-guard lines are allowed exactly where the owner put them, and nowhere else.

The tests build the guarded file from philosophy_query.py, adding the three lines if they are not there yet, so
the allowance is tested the same way before and after the owner types them. The file is rewritten in Python's
own canonical spelling (ast.unparse) first, so the tests do not depend on how the lines were typed (quote style,
spacing); the guards themselves compare syntax trees, which ignore both.
"""
import ast
from pathlib import Path

import pytest
from test_g8_reading import graph_changes
from test_g9_graph import unchanged_beyond_authors
from test_montesquieu_review import _graph_wiring_dumps

ROOT = Path(__file__).resolve().parents[1]

IMPORT = 'from display_guards import label_unchecked_translation, modernized_or_checked'
TRANSLATE_BEFORE = "return {'translation': '\\n\\n'.join(translations)}"
TRANSLATE_AFTER = "return {'translation': label_unchecked_translation('\\n\\n'.join(translations))}"
MODERNIZE_BEFORE = "return {'display_answer': display_answer.content}"
MODERNIZE_AFTER = "return {'display_answer': modernized_or_checked(state['response'].Answer, display_answer.content)}"


def canonical(source):
    return ast.unparse(ast.parse(source))


def with_display_guards(source):
    """The file with the owner's three lines, in canonical spelling."""
    source = canonical(source)
    if IMPORT in source:
        return source
    lines = source.split('\n')
    after = [i for i, line in enumerate(lines) if line.startswith('from translation_strength import ')]
    assert len(after) == 1, 'expected one translation_strength import'
    lines.insert(after[0] + 1, IMPORT)
    source = '\n'.join(lines)
    for old, new in ((TRANSLATE_BEFORE, TRANSLATE_AFTER), (MODERNIZE_BEFORE, MODERNIZE_AFTER)):
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    return source


def guarded():
    return with_display_guards((ROOT / 'philosophy_query.py').read_text())


def all_guards_accept(source):
    current, expected = _graph_wiring_dumps(source)
    return graph_changes(source), unchanged_beyond_authors(source), current == expected


def changed(*replacements):
    """The guarded file with each (old, new) replacement made; each old text must occur exactly once."""
    source = guarded()
    for old, new in replacements:
        assert source.count(old) == 1, f'{old!r} occurs {source.count(old)} times'
        source = source.replace(old, new)
    return source


def test_the_three_lines_are_accepted_by_every_graph_guard():
    assert all_guards_accept(guarded()) == (True, True, True)


OUT_OF_PLACE = {
    'a longer import': [(IMPORT, IMPORT + ', strip_renderings')],
    'an aliased import': [(IMPORT, IMPORT.replace('label_unchecked_translation', 'label_unchecked_translation as label'))],
    'the import at the end of the file': [(IMPORT + '\n', '')],  # then appended below
    'the import with no wrappers': [(MODERNIZE_AFTER, MODERNIZE_BEFORE), (TRANSLATE_AFTER, TRANSLATE_BEFORE)],
    'a wrapper with no import': [(IMPORT + '\n', '')],
    'the modernize guard checking the wrong text': [("modernized_or_checked(state['response'].Answer,",
                                                     "modernized_or_checked(state['question'],")],
    'the modernize guard with swapped arguments': [(MODERNIZE_AFTER, MODERNIZE_AFTER.replace(
        "state['response'].Answer, display_answer.content", "display_answer.content, state['response'].Answer"))],
    'keyword arguments': [(MODERNIZE_AFTER, MODERNIZE_AFTER.replace(
        "state['response'].Answer, display_answer.content",
        "checked=state['response'].Answer, modernized=display_answer.content"))],
    'a wrapper on deny as well': [('message = f"Agora only answers', 'message = label_unchecked_translation(f"Agora only answers'),
                                  ('{state[\'reason\']}"\n', '{state[\'reason\']}")\n')],
    'a wrapper on an early translate return': [(
        "return {'display_answer': cost_warning(title, portion, selected_paragraphs)}",
        "return {'display_answer': label_unchecked_translation(cost_warning(title, portion, selected_paragraphs))}")],
}


@pytest.mark.parametrize('case', list(OUT_OF_PLACE))
def test_a_line_out_of_place_is_rejected_by_every_graph_guard(case):
    source = changed(*OUT_OF_PLACE[case])
    if case == 'the import at the end of the file':
        source += '\n' + IMPORT + '\n'
    assert source != guarded()
    assert all_guards_accept(source) == (False, False, False)


INSIDE_A_WRAPPER = {
    'what translate joins': [(TRANSLATE_AFTER, TRANSLATE_AFTER.replace("'\\n\\n'.join", "'\\n'.join"))],
    'what modernize shows': [(MODERNIZE_AFTER, MODERNIZE_AFTER.replace('display_answer.content)', 'display_answer.content.strip())'))],
}


@pytest.mark.parametrize('case', list(INSIDE_A_WRAPPER))
def test_a_change_inside_a_wrapper_is_rejected(case):
    # the Montesquieu guard leaves these two function bodies to the other guards
    assert all_guards_accept(changed(*INSIDE_A_WRAPPER[case]))[:2] == (False, False)
