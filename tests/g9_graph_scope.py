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
