import hashlib
import json
from collections import defaultdict
from functools import cache

from langchain_core.tools import tool

from agora_agents.search import SourceMismatch, present, stored_document

STRUCTURE = ("volume", "division", "book", "part", "chapter")

def namespace_count(index, generation):
    stats = index.describe_index_stats(_request_timeout=45)
    entry = (stats.namespaces or {}).get(generation)
    return int(entry.vector_count) if entry else 0

def remote_records(searcher, max_records=50000):
    index, generation = searcher.index, searcher.generation
    before = namespace_count(index, generation)
    if not 0 < before <= max_records:
        raise SourceMismatch("Namespace is empty or exceeds the tutorial scan budget")
    seen, docs = set(), []
    # SDK 7.3 list() yields PAGES of IDs, not individual ID strings.
    for page in index.list(namespace=generation, limit=100, _request_timeout=45):
        if len(seen) + len(page) > max_records or seen.intersection(page):
            raise SourceMismatch("Duplicate IDs or scan budget exceeded")
        if len(set(page)) != len(page):
            raise SourceMismatch("Duplicate ID within a listing page")
        result = index.fetch(ids=page, namespace=generation, _request_timeout=45)
        if set(result.vectors) != set(page):
            raise SourceMismatch("Some listed records could not be fetched")
        for pid in page:
            record = result.vectors[pid]
            if record.id != pid:
                raise SourceMismatch("Fetched record ID disagrees")
            docs.append(stored_document(pid, record.metadata, generation))
        seen.update(page)
    after = namespace_count(index, generation)
    if len(seen) != before or after != before:
        raise SourceMismatch("Namespace changed or enumeration is incomplete")
    return docs

class Library:
    def __init__(self, records, searcher):
        self.generation = searcher.generation
        self.searcher = searcher
        self._records = {}
        blocks = defaultdict(list)
        for original in records:
            doc = original.model_copy(deep=True)
            pid = doc.metadata["passage_id"]
            if pid in self._records or doc.metadata["corpus_version"] != self.generation:
                raise SourceMismatch("Duplicate ID or mixed generations")
            self._records[pid] = doc
            blocks[doc.metadata["block_id"]].append(doc)
        if not blocks:
            raise SourceMismatch("No indexed records")
        self._blocks = {}
        for bid, pieces in blocks.items():
            pieces.sort(key=lambda d: d.metadata["chunk"])
            count = pieces[0].metadata["chunk_count"]
            if [d.metadata["chunk"] for d in pieces] != list(range(count)):
                raise SourceMismatch("A stored block has missing chunks")
            fixed = {
                k: v
                for k, v in pieces[0].metadata.items()
                if k not in {"passage_id", "chunk", "embedded_text_sha256"}
            }
            if any(
                {
                    k: v
                    for k, v in d.metadata.items()
                    if k not in {"passage_id", "chunk", "embedded_text_sha256"}
                }
                != fixed
                for d in pieces
            ):
                raise SourceMismatch("Chunks disagree about their block")
            self._blocks[bid] = pieces
        self._sections, self._membership = {}, {}
        for bid, pieces in self._blocks.items():
            root = self._root(bid)
            meta = self._blocks[root][0].metadata
            fields = [
                (
                    k,
                    int(meta[k])
                    if type(meta[k]) is float and meta[k].is_integer()
                    else meta[k],
                )
                for k in STRUCTURE
                if k in meta
            ]
            if not fields:
                fields = [("heading", meta.get("heading") or "Unsectioned indexed work")]
            key = [
                meta["source_id"],
                meta["work_id"],
                meta["author"],
                meta["work"],
                fields,
                meta["source_href"],
            ]
            sid = hashlib.sha256(
                json.dumps([self.generation, key], sort_keys=True).encode()
            ).hexdigest()[:20]
            entry = self._sections.setdefault(
                sid,
                {
                    "section_id": sid,
                    "work_id": meta["work_id"],
                    "work": meta["work"],
                    "author": meta["author"],
                    "generation": self.generation,
                    "label": ", ".join(f"{k}: {v}" for k, v in fields),
                    "component": meta["source_href"],
                    "coverage": "Indexed source-file component; may be part of a chapter",
                    "blocks": [],
                },
            )
            entry["blocks"].append(bid)
            for doc in pieces:
                self._membership[doc.metadata["passage_id"]] = sid

    def _root(self, bid):
        visited = set()
        while self._blocks[bid][0].metadata["content_type"] == "note":
            if bid in visited:
                raise SourceMismatch("Cyclic note ownership")
            visited.add(bid)
            child = self._blocks[bid][0].metadata
            bid = child.get("reference_block_id")
            if bid not in self._blocks:
                raise SourceMismatch("A note's owner is absent")
            parent = self._blocks[bid][0].metadata
            if any(
                child[key] != parent[key] for key in ("source_id", "work_id", "author", "work")
            ):
                raise SourceMismatch("A note belongs to a different source or work")
        return bid

    def catalog(self, work_id="", author=""):
        rows = [
            {k: v for k, v in entry.items() if k != "blocks"}
            for entry in self._sections.values()
            if (not work_id or entry["work_id"] == work_id)
            and (not author or entry["author"] == author)
        ]
        if work_id and not rows:
            raise ValueError("Unknown work_id in this catalogue or author scope")
        return sorted(rows, key=lambda row: (row["work"], row["label"], row["section_id"]))
    
    def section_for(self, passage_id):
        if passage_id not in self._membership:
            raise ValueError("Unknown passage_id")
        return self._membership[passage_id]

    def passage(self, passage_id):
        if passage_id not in self._records:
            raise ValueError("Unknown passage_id")
        return self._records[passage_id].model_copy(deep=True)

    def section_docs(self, work_id, section_id):
        entry = self._sections.get(section_id)
        if entry is None or entry["work_id"] != work_id:
            raise ValueError("Unknown work/section pair")
        bids = entry["blocks"]
        prose = [bid for bid in bids if self._blocks[bid][0].metadata["content_type"] != "note"]
        metas = [self._blocks[bid][0].metadata for bid in prose]
        if len({m["source_href"] for m in metas}) != 1:
            raise SourceMismatch("A reading component crosses stored source files")
        order_field = "source_block"
        positions = [m[order_field] for m in metas]
        if len(set(positions)) != len(positions):
            raise SourceMismatch("Stored positions do not establish a unique section order")
        prose.sort(key=lambda bid: self._blocks[bid][0].metadata[order_field])
        notes = defaultdict(list)
        for bid in bids:
            meta = self._blocks[bid][0].metadata
            if meta["content_type"] == "note":
                notes[meta["reference_block_id"]].append(bid)
        ordered = []

        def emit(bid):
            ordered.extend(self._blocks[bid])
            for note in sorted(
                notes[bid],
                key=lambda b: (

                    self._blocks[b][0].metadata.get("source_href", ""),
                    self._blocks[b][0].metadata["source_block"],
                    b,
                ),
            ):
                emit(note)

        for bid in prose:
            emit(bid)
        return [d.model_copy(deep=True) for d in ordered]

    def search(self, query, author="", work="", k=3):
        found = self.searcher.search(query, author, work, k)
        checked = []
        for doc in found:
            stored = self._records.get(doc.metadata["passage_id"])
            if stored is None or stored != doc:
                raise SourceMismatch("Search result differs from the remote snapshot")
            checked.append(stored.model_copy(deep=True))
        return checked