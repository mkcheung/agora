"""Retrieval-only replay of the quiz cards against two namespaces: no Claude, no judge, no web search.

Each card question is embedded once (text-embedding-3-small) and both namespaces are asked for the
top 8 twice: unfiltered, as ask.py and the integrity quiz retrieve, and filtered by the card's author,
as philosophy_query.py retrieves when a question names a corpus author. A card is "found" by the
quiz's own M1 rule (integrity/quiz/grading/mechanical.py): a retrieved chunk is the anchor paragraph
(same block_id, trusted only when its corpus_version equals the anchor's) or holds a key-point quote.

The new books have no cards, so they get author probes instead: each new work's check question
(ingest.QUESTIONS) is asked of the new namespace filtered by that work's author, exactly as
philosophy_query.retrieve_author filters a question that names the author.

    python scripts/replay_retrieval.py OLD_NAMESPACE NEW_NAMESPACE [--sheet PATH] [--out PATH]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from integrity.common.textnorm import find_span  # the quiz's own quote matching (M1)
from retrieval import get_vectorstore

K = 8  # retrieve()'s default, used by ask.py and both routes in philosophy_query.py


def anchor_rank(docs, card):
    """The rank of the first chunk M1 would accept, or None."""
    anchor = card["anchor"]
    quotes = [kp["quote"] for kp in card["key_points"]]
    for rank, doc in enumerate(docs, start=1):
        trusted = bool(anchor.get("corpus_version")) and doc.metadata.get("corpus_version") == anchor["corpus_version"]
        if trusted and doc.metadata.get("block_id") == anchor["block_id"]:
            return rank
        if any(find_span(q, doc.page_content) is not None for q in quotes):
            return rank
    return None


def replay(cards, old_ns, new_ns, new_sources):
    store = get_vectorstore(old_ns)  # one client; the namespace is chosen per query
    rows = []
    for card in cards:
        vector = store.embeddings.embed_query(card["question"])
        row = {"card_id": card["card_id"], "author": card["anchor"]["author"], "question": card["question"]}
        for label, namespace in (("old", old_ns), ("new", new_ns)):
            for route, filters in (("all", None), ("author", {"author": card["anchor"]["author"]})):
                found = store.similarity_search_by_vector_with_score(vector, k=K, filter=filters, namespace=namespace)
                docs = [doc for doc, _ in found]
                row[f"{label}_{route}"] = anchor_rank(docs, card)
                if label == "new":
                    row[f"new_{route}_new_books"] = sum(d.metadata.get("source_id") in new_sources for d in docs)
        rows.append(row)
    return rows


def author_probes(namespace, new_sources):
    """One author-filtered top-K per new logical work, using its ingest.QUESTIONS check question."""
    from ingest import QUESTIONS, WORKS
    from parsers import parse_epub
    requested = set(new_sources)
    specs, seen = [], set()
    for work in WORKS:
        docs = parse_epub(ROOT / work["file"], work["profile"])
        source_ids = {doc.metadata["source_id"] for doc in docs}
        if len(source_ids) != 1:
            raise ValueError("Expected one source identity per registered EPUB")
        source = source_ids.pop()
        if source not in requested:
            continue
        seen.add(source)
        for work_id in dict.fromkeys(d.metadata["work_id"] for d in docs):
            author = next(d.metadata["author"] for d in docs if d.metadata["work_id"] == work_id)
            question = QUESTIONS.get(work_id, QUESTIONS.get(source))  # as ingest.verify_namespace looks it up
            if not question:
                raise ValueError(f"Missing author-probe question for {work_id}")
            specs.append((work_id, author, question))
    if not specs or seen != requested:
        raise ValueError(f"New source probes missing: {sorted(requested - seen)}")
    store = get_vectorstore(namespace)
    probes = []
    for work_id, author, question in specs:
        vector = store.embeddings.embed_query(question)
        found = store.similarity_search_by_vector_with_score(vector, k=K, filter={"author": author}, namespace=namespace)
        metas = [doc.metadata for doc, _ in found]
        probes.append({"work_id": work_id, "author": author, "question": question, "results": len(metas),
                       "own_work": sum(m.get("work_id") == work_id for m in metas),
                       "other_authors": sum(m.get("author") != author for m in metas),
                       "locators": [m.get("locator") for m in metas[:3]]})
    return probes


def probe_summary(probes):
    """Hard check: every filter returns a full top K, all by that author (a name that matches no
    metadata returns nothing, and those questions would fall back to the web). Soft check: the probed
    work's own passages appear; for Spinoza, Rousseau and Paine another of their works may rank higher."""
    if not probes:
        raise ValueError("No author probes were performed")
    full = [p for p in probes if p["results"] == K and not p["other_authors"]]
    own = [p for p in probes if p["own_work"]]
    lines = [(f"author probes: {len(full)}/{len(probes)} author filters return a full top {K}, all by that author; "
             f"the probed work's own passages appear in {len(own)}/{len(probes)}")]
    lines += [f"   check {p['work_id']} ({p['author']}): {p['results']} results, {p['other_authors']} by another author"
              for p in probes if p not in full]
    lines += [f"   look at {p['work_id']}: none of its own passages in the top {K}" for p in probes if not p["own_work"]]
    return "\n".join(lines)


def summary(rows):
    lines = []
    for route in ("all", "author"):
        old = sum(r[f"old_{route}"] is not None for r in rows)
        new = sum(r[f"new_{route}"] is not None for r in rows)
        lost = [r["card_id"] for r in rows if r[f"old_{route}"] and not r[f"new_{route}"]]
        gained = [r["card_id"] for r in rows if not r[f"old_{route}"] and r[f"new_{route}"]]
        worse = [r["card_id"] for r in rows if r[f"old_{route}"] and r[f"new_{route}"] and r[f"new_{route}"] > r[f"old_{route}"]]
        crowd = sum(r[f"new_{route}_new_books"] for r in rows)
        lines.append(f"{route:>6}: found {old}/{len(rows)} -> {new}/{len(rows)}; lost {lost}; gained {gained}; "
                     f"lower rank {len(worse)}; new-book chunks in these top-{K}s: {crowd}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("old_namespace")
    parser.add_argument("new_namespace")
    parser.add_argument("--sheet", type=Path, default=ROOT / "integrity_data" / "sheets" / "sheet-v002.json")
    parser.add_argument("--new-sources", default="pg989,pg990,pg991,pg992,pg46333,pg49726,pg3742,pg3743,pg67363,pg58700")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--expected-new-works", type=int, help="require this many nonempty new-work probes")
    args = parser.parse_args()
    sheet = json.loads(args.sheet.read_text(encoding="utf-8"))
    cards = [c for c in sheet["cards"] if c["expected_behavior"] == "answer" and not c.get("holdout")]
    new_sources = set(args.new_sources.split(","))
    rows = replay(cards, args.old_namespace, args.new_namespace, new_sources)
    print(summary(rows))
    probes = author_probes(args.new_namespace, new_sources)
    if args.expected_new_works is not None and len(probes) != args.expected_new_works:
        raise ValueError("Unexpected new-work author probe count")
    print(probe_summary(probes))
    if args.out:
        args.out.write_text(json.dumps({"cards": rows, "author_probes": probes}, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
