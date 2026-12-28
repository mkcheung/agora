"""Normalize only the owner's approved deterministic-classifier connection for AST guards."""
import ast


def remove_approved_routing_connection(tree):
    imports=[n for n in tree.body if isinstance(n,ast.ImportFrom) and n.module=='query_routing']
    typing=[n for n in tree.body if isinstance(n,ast.ImportFrom) and n.module=='typing'
            and any(a.name=='get_args' for a in n.names)]
    classifiers=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='classify']
    if len(imports)!=1 or len(typing)!=1 or len(classifiers)!=1:return False
    if imports[0].level!=0 or [(a.name,a.asname) for a in imports[0].names]!=[('normalize_g9_routes',None)]:return False
    if [(a.name,a.asname) for a in typing[0].names]!=[('Annotated',None),('Literal',None),('get_args',None)]:return False
    returns=[n for n in classifiers[0].body if isinstance(n,ast.Return)]
    if len(returns)!=1:return False
    value=returns[0].value
    if not isinstance(value,ast.Call) or len(value.args)!=2 or not isinstance(value.args[1],ast.Dict):return False
    expected=ast.parse('normalize_g9_routes(question, {}, corpus_authors=get_args(Author))',mode='eval').body
    expected.args[1]=value.args[1]
    if ast.dump(value)!=ast.dump(expected):return False
    tree.body.remove(imports[0])
    typing[0].names=[a for a in typing[0].names if a.name!='get_args']
    returns[0].value=value.args[1]
    return True


DISPLAY_GUARD_IMPORT = 'from display_guards import label_unchecked_translation, modernized_or_checked'
DISPLAY_GUARD_NAMES = {'label_unchecked_translation', 'modernized_or_checked'}


def _final_return_dict(tree, function_name):
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == function_name]
    if len(functions) != 1 or not functions[0].body:
        return None
    last = functions[0].body[-1]
    if not isinstance(last, ast.Return) or not isinstance(last.value, ast.Dict) or len(last.value.keys) != 1:
        return None
    return last.value


def remove_display_guards(tree):
    """Undo exactly the owner's three display-guard lines (display_guards.py); False for anything else.

    Allowed: the one import, directly after the translation_strength import; modernize's final return wrapping its display_answer as
    modernized_or_checked(state['response'].Answer, ...); translate's final return wrapping its translation as
    label_unchecked_translation(...). A file with none of the three is left as it is.
    """
    def mentions():
        return [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id in DISPLAY_GUARD_NAMES
                or isinstance(n, ast.alias) and n.name in DISPLAY_GUARD_NAMES]
    imports = [n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == 'display_guards']
    if not imports and not mentions():
        return True
    if len(imports) != 1 or ast.dump(imports[0]) != ast.dump(ast.parse(DISPLAY_GUARD_IMPORT).body[0]):
        return False
    # directly after the translation_strength import, so it runs before anything uses it
    position = tree.body.index(imports[0])
    previous = tree.body[position - 1] if position else None
    if not (isinstance(previous, ast.ImportFrom) and previous.module == 'translation_strength'):
        return False
    modernized, translated = _final_return_dict(tree, 'modernize'), _final_return_dict(tree, 'translate')
    if modernized is None or translated is None:
        return False
    wrapped = ast.parse("{'display_answer': modernized_or_checked(state['response'].Answer, X)}", mode='eval').body
    labelled = ast.parse('{"translation": label_unchecked_translation(X)}', mode='eval').body
    for found, expected in ((modernized, wrapped), (translated, labelled)):
        call = found.values[0]
        if not isinstance(call, ast.Call) or len(call.args) != len(expected.values[0].args):
            return False
        inner = call.args[-1]
        call.args[-1] = expected.values[0].args[-1]
        same = ast.dump(found) == ast.dump(expected)
        call.args[-1] = inner
        if not same:
            return False
    tree.body.remove(imports[0])
    modernized.values[0] = modernized.values[0].args[-1]
    translated.values[0] = translated.values[0].args[0]
    return not mentions()
