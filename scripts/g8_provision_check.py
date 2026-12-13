"""Five fixed staged retrieval checks: embeddings only, no answer model or web.

Run once after the free checks and upload: --namespace G8 --out NEW_PATH.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CHECKS = [
    ('What does the Second Amendment say?', 'First Federal Congress', 'pg2:main', 'Amendment II', None),
    ('What does the First Amendment prohibit Congress from doing?', 'First Federal Congress', 'pg2:main', 'Amendment I', None),
    ('What powers does Article I, Section 8 give Congress?', 'Federal Convention of 1787', 'pg5:main', 'Article I', 'Section 8'),
    ('What does Article I, Section 1 say about legislative powers?', 'Federal Convention of 1787', 'pg5:main', 'Article I', 'Section 1'),
    ('What does the Preamble of the Constitution say?', 'Federal Convention of 1787', 'pg5:main', None, 'Preamble'),
]


def check(namespace, store, out):
    rows = []
    for question, author, work_id, division, unit in CHECKS:
        vector = store.embeddings.embed_query(question)
        found = store.similarity_search_by_vector_with_score(vector, k=8, filter={'author': author}, namespace=namespace)
        documents = [d for d, _ in found]
        targets = [d for d in documents if d.metadata.get('work_id') == work_id
                   and (not division or d.metadata.get('division') == division)
                   and (not unit or unit in (d.metadata.get('part'), d.metadata.get('heading')))]
        row = {'question': question, 'author': author, 'ok': bool(targets),
               'documents': [{'text': d.page_content, 'metadata': d.metadata} for d in documents]}
        rows.append(row)
        out.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + '\n')
        if not targets:
            raise ValueError(f'Provision not retrieved: {question}')
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--namespace', required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('output exists; never automatically rerun this paid check')
    from retrieval import get_vectorstore
    store = get_vectorstore(args.namespace)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text('[]\n')
    rows = check(args.namespace, store, args.out)
    print(f'{len(rows)}/5 provisions retrieved under the correct institutional label')


if __name__ == '__main__':
    main()
