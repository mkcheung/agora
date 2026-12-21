"""Retrieval-only replay of the quiz cards against two namespaces: no Claude, no judge, no web search.

Each card question is embedded once (text-embedding-3-small) and both namespaces are asked for the
top 8 twice: unfiltered, as ask.py and the integrity quiz retrieve, and filtered by the card's author,
as philosophy_query.py retrieves when a question names a corpus author. A card is "found" by the
quiz's own M1 rule (integrity/quiz/grading/mechanical.py): a retrieved chunk is the anchor paragraph
(same block_id, trusted only when its corpus_version equals the anchor's) or holds a key-point quote.

M1 trusts the block_id in the anchor's own namespace only, so on identical text a card can be found
in the old namespace and missed in the new one. Lost, gained and lower rank therefore compare both
namespaces by the same rule: a chunk of the anchor paragraph also counts when its text is still part
of the anchor's text. Cards that only M1's version rule loses are listed apart: expect the quiz to
miss them too, on unchanged text.

The new books have no cards, so they get author probes instead: each new work's check question
(ingest.QUESTIONS) is asked of the new namespace filtered by that work's author, exactly as
philosophy_query.retrieve_author filters a question that names the author.

    python scripts/replay_retrieval.py OLD_NAMESPACE NEW_NAMESPACE --sheet PATH --new-sources IDS [--out PATH]
    python scripts/replay_retrieval.py OLD_NAMESPACE NEW_NAMESPACE --sheet PATH --no-new-sources [--out PATH]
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


def unchanged(doc, anchor):
    """The chunk's text is still part of the anchor paragraph's text (whitespace ignored)."""
    return "".join(doc.page_content.split()) in "".join(anchor.get("text", "").split())


def anchor_rank(docs, card, same_text=False):
    """The rank of the first chunk M1 would accept, or None. With same_text, a chunk of the anchor
    paragraph also counts when its text is unchanged, whatever its corpus_version."""
    anchor = card["anchor"]
    quotes = [kp["quote"] for kp in card["key_points"]]
    for rank, doc in enumerate(docs, start=1):
        trusted = bool(anchor.get("corpus_version")) and doc.metadata.get("corpus_version") == anchor["corpus_version"]
        if same_text and not trusted:
            trusted = unchanged(doc, anchor)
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
                row[f"{label}_{route}_same_text"] = anchor_rank(docs, card, same_text=True)
                if label == "new":
                    row[f"new_{route}_new_books"] = sum(d.metadata.get("source_id") in new_sources for d in docs)
        rows.append(row)
    return rows


def author_probes(namespace, new_sources, work_ids=None):
    """One author-filtered top-K per new logical work, using its ingest.verification_question."""
    return run_probes(namespace, probe_specs(new_sources, work_ids))


def probe_specs(new_sources, work_ids=None):
    """The (work_id, author, question) probes for the new sources: free, and validated before any paid call."""
    from ingest import WORKS, verification_question
    from parsers import parse_epub
    requested = set(new_sources)
    requested_works = set(work_ids or ())
    seen_works = set()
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
        for work_id, author in dict.fromkeys((d.metadata['work_id'], d.metadata['author']) for d in docs):
            if requested_works and work_id not in requested_works:
                continue
            seen_works.add(work_id)
            question = verification_question({"work_id": work_id, "source_id": source})
            if not question:
                raise ValueError(f"Missing author-probe question for {work_id}")
            specs.append((work_id, author, question))
    if not specs or seen != requested:
        raise ValueError(f"New source probes missing: {sorted(requested - seen)}")
    if requested_works and seen_works != requested_works:
        raise ValueError(f"New work probes missing: {sorted(requested_works - seen_works)}")
    return specs


def run_probes(namespace, specs):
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


def summary(rows, new_books=True):
    """new_books=False (--no-new-sources): nothing was asked to count as a new book, so say n/a, not 0."""
    lines = []
    for route in ("all", "author"):
        old = sum(r[f"old_{route}"] is not None for r in rows)
        new = sum(r[f"new_{route}"] is not None for r in rows)
        o, n = f"old_{route}_same_text", f"new_{route}_same_text"  # both namespaces judged alike
        lost = [r["card_id"] for r in rows if r[o] and not r[n]]
        gained = [r["card_id"] for r in rows if not r[o] and r[n]]
        worse = [r["card_id"] for r in rows if r[o] and r[n] and r[n] > r[o]]
        version_only = [r["card_id"] for r in rows
                        if r[f"old_{route}"] and not r[f"new_{route}"] and r["card_id"] not in lost]
        crowd = sum(r[f"new_{route}_new_books"] for r in rows) if new_books else "n/a (--no-new-sources)"
        lines.append(f"{route:>6}: found {old}/{len(rows)} -> {new}/{len(rows)} (quiz rule); lost {lost}; gained {gained}; "
                     f"lower rank {len(worse)}; lost to the quiz's version rule only {version_only}; "
                     f"new-book chunks in these top-{K}s: {crowd}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("old_namespace")
    parser.add_argument("new_namespace")
    parser.add_argument("--sheet", type=Path, required=True, help="quiz sheet whose answer cards are replayed")
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--new-sources", help="comma-separated source ids new in NEW_NAMESPACE")
    sources.add_argument("--no-new-sources", action="store_true",
                         help="NEW_NAMESPACE adds no books (a re-upload of the same sources): skip the author probes")
    parser.add_argument('--new-work-ids', help='comma-separated exact work ids, e.g. pg16516:garnet_address')
    parser.add_argument("--out", type=Path)
    parser.add_argument("--expected-new-works", type=int, help="require this many nonempty new-work probes")
    args = parser.parse_args()
    if args.no_new_sources and args.new_work_ids is not None:
        parser.error("--new-work-ids needs --new-sources, not --no-new-sources")
    if args.no_new_sources and args.expected_new_works not in (None, 0):
        parser.error("--expected-new-works must be 0 or absent with --no-new-sources")
    sheet = json.loads(args.sheet.read_text(encoding="utf-8"))
    cards = [c for c in sheet["cards"] if c["expected_behavior"] == "answer" and not c.get("holdout")]
    if args.no_new_sources:
        # With no probes, the cards are the only evidence: an empty replay must not pass as "nothing lost".
        if not cards:
            raise ValueError("No non-holdout answer cards in the sheet to replay")
        rows = replay(cards, args.old_namespace, args.new_namespace, set())
        print(summary(rows, new_books=False))
        print("author probes: skipped (--no-new-sources)")
        if args.out:
            report = {"no_new_sources": True, "cards": rows, "author_probes": []}
            args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
        return
    new_sources = set(args.new_sources.split(","))
    # Validate the probe request (free) before the paid replay, so a typo costs nothing.
    specs = probe_specs(new_sources, args.new_work_ids.split(',') if args.new_work_ids else None)
    if args.expected_new_works is not None and len(specs) != args.expected_new_works:
        raise ValueError("Unexpected new-work author probe count")
    rows = replay(cards, args.old_namespace, args.new_namespace, new_sources)
    print(summary(rows))
    probes = run_probes(args.new_namespace, specs)
    print(probe_summary(probes))
    if args.out:
        args.out.write_text(json.dumps({"cards": rows, "author_probes": probes}, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
