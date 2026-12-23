"""Prepare locally by default; explicitly upload/verify an isolated corpus stage."""

import argparse
import hashlib
import json
import math
import os
import time
import uuid
from collections import Counter
from pathlib import Path

from chunking import CHUNK_OVERLAP, CHUNK_SIZE, chunk_paragraphs
from config import (
    ACTIVE_NAMESPACE,
    DEFAULT_NAMESPACE,
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    INDEX_NAME,
)
from embedding_input import embedding_hash, embedding_text
from parsers import PARSER_VERSION, parse_epub
from verification_questions import QUESTIONS

ROOT = Path(__file__).resolve().parent
# Pinecone caps an upsert request at 2 MB; the REST client sends each 1024-dim record as 23-27 KB of JSON.
MAX_BATCH_SIZE = 64
WORKS = [
    {"file": "pg7370.epub", "profile": "treatise", "works": 1},
    {"file": "pg11224-images-3.epub", "profile": "mill", "works": 1},
    {"file": "pg10615-images-3.epub", "profile": "essay", "works": 1},
    {"file": "pg3207-images-3.epub", "profile": "hobbes", "works": 1},
    {"file": "pg27083-images-3.epub", "profile": "mill", "works": 1},
    {"file": "pg34901-images-3.epub", "profile": "mill", "works": 1},
    {"file": "pg15679-images-3.epub", "profile": "burke", "works": 3},
    *[{"file": f"pg{n}-images-3.epub", "profile": profile, "works": 1}
      for n, profile in [(3300, "smith"), (3420, "wollstonecraft"), (4280, "critique"),
                         (5682, "groundwork"), (9662, "hume"),
                         (10616, "essay"), (4320, "hume"), (5669, "mill")]],
    # G6. Spinoza's treatise is four files in reading order; reader.py joins them by title.
    *[{"file": f"pg{n}-images-3.epub", "profile": "spinoza", "works": 1} for n in (989, 990, 991, 992)],
    {"file": "pg46333-images-3.epub", "profile": "rousseau", "works": 4},
    *[{"file": f"pg{n}-images-3.epub", "profile": profile, "works": 1}
      for n, profile in [(49726, "voltaire"), (3742, "paine"), (3743, "paine"),
                         (67363, "tms"), (58700, "beccaria")]],
    # OLL's 1777 Spirit of Laws: one readable title, two ordered source volumes.
    {"file": "oll837-spirit-of-laws-vol-1.epub", "profile": "montesquieu", "works": 1},
    {"file": "oll838-spirit-of-laws-vol-2.epub", "profile": "montesquieu", "works": 1},
    # G7. G8 also selects Garnet's Address from Walker's file. Fuller's file gives two
    # works, Clifford's four essays and James's Preface and six essays are works of their own.
    *[{"file": f"pg{n}-images-3.epub", "profile": profile, "works": 2 if n == 16516 else 1}
      for n, profile in [(202, "douglass"), (15399, "equiano"), (16516, "walker"), (10611, "clarkson"),
                         (608, "milton"), (71, "thoreau"), (69485, "grimke"), (73404, "taylor_mill")]],
    {"file": "pg8642-images-3.epub", "profile": "fuller", "works": 2},
    {"file": "pg50189-images-3.epub", "profile": "clifford", "works": 4},
    {"file": "pg26659-images-3.epub", "profile": "james", "works": 7},
    {"file": "pg5-images-3.epub", "profile": "constitution", "works": 1},
    {"file": "pg2-images-3.epub", "profile": "bill_of_rights", "works": 1},
    {"file": "pg1404-images-3.epub", "profile": "federalist", "works": 1},
    {"file": "pg45205-images-3.epub", "profile": "novanglus", "works": 2},
    # Douglas's opening must precede Lincoln's reply when the reader joins the debates title.
    {"file": "pg48364-images-3.epub", "profile": "briggs", "works": 3},
    *[{"file": f"pg{n}-images-3.epub", "profile": "lapsley", "works": works}
      for n, works in [(2653, 1), (2654, 1), (2655, 2), (2656, 1), (2658, 2), (2659, 3)]],
    {"file": "pg31891-images-3.epub", "profile": "ford_essays", "works": 15},
    {"file": "pg47110-images-3.epub", "profile": "ford_pamphlets", "works": 14},
]
REQUIRED_METADATA = ("author", "work", "source_id", "work_id", "block_id",
                     "passage_id", "locator", "source_href", "source_block", "corpus_version")


def verification_question(metadata):
    return QUESTIONS.get(metadata["work_id"], QUESTIONS.get(metadata["source_id"]))


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def parser_fingerprint(directory=ROOT / "parsers"):
    """Every .py file of the parser package, in sorted relative-path order (__pycache__ ignored).
    Each path and its bytes are length-prefixed, so no two different file sets hash alike."""
    directory = Path(directory)
    files = sorted((p.relative_to(directory).as_posix(), p) for p in directory.rglob("*.py")
                   if "__pycache__" not in p.relative_to(directory).parts)
    if not files:
        raise ValueError(f"No parser source files under {directory}")
    digest = hashlib.sha256()
    for name, path in files:
        for part in (name.encode(), path.read_bytes()):
            digest.update(len(part).to_bytes(8, "big") + part)
    return digest.hexdigest()


def validate_records(chunks, ids):
    if not chunks or len(chunks) != len(ids) or len(set(ids)) != len(ids):
        raise ValueError("Prepared records must be nonempty with one unique ID per chunk")
    for chunk, ident in zip(chunks, ids):
        meta = chunk.metadata
        if not chunk.page_content.strip() or len(chunk.page_content) > CHUNK_SIZE:
            raise ValueError(f"Empty or oversized chunk: {ident}")
        if any(key not in meta or meta[key] == "" for key in REQUIRED_METADATA):
            raise ValueError(f"Missing required metadata: {ident}")
        for value in meta.values():
            valid = isinstance(value, (str, bool, int, float)) or (
                isinstance(value, list) and all(isinstance(v, str) for v in value))
            if not valid or (isinstance(value, float) and not math.isfinite(value)):
                raise ValueError(f"Invalid metadata value in {ident}")
        if meta["passage_id"] != ident:
            raise ValueError(f"Passage/vector identity mismatch: {ident}")
        for key in ("chapter", "section"):
            if key in meta and (isinstance(meta[key], bool) or not isinstance(meta[key], int)):
                raise ValueError(f"{key} must be a whole number: {ident}")
        if "embedded_text_sha256" in meta and meta["embedded_text_sha256"] != embedding_hash(chunk):
            raise ValueError(f"Embedded text hash mismatch: {ident}")


def prepare_records(sources=None, *, parsed=None):
    """Chunk and validate the selected sources; a `parsed` list also receives every parsed paragraph."""
    selected = set(sources or [w["file"] for w in WORKS])
    unknown = selected - {w["file"] for w in WORKS}
    if unknown:
        raise ValueError(f"Unknown sources: {sorted(unknown)}")
    manifest = {
        "parser_version": PARSER_VERSION, "parser_sha256": parser_fingerprint(),
        "chunker_sha256": fingerprint(ROOT / "chunking.py"),
        "embedding_input_sha256": fingerprint(ROOT / "embedding_input.py"),
        "chunk_size": CHUNK_SIZE, "chunk_overlap": CHUNK_OVERLAP,
        "embedding_model": EMBEDDING_MODEL, "embedding_dimensions": EMBEDDING_DIMENSIONS,
        "sources": [dict(w, sha256=fingerprint(ROOT / w["file"])) for w in WORKS],
    }
    generation = "epub-v1-" + hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()[:16]
    report = {"corpus_version": generation, "index": INDEX_NAME, "manifest": manifest,
              "selected_sources": sorted(selected), "sources": []}
    chunks, ids = [], []
    for work in WORKS:
        if work["file"] not in selected:
            continue
        details = {"file": work["file"]}
        paragraphs = parse_epub(ROOT / work["file"], work["profile"], details)
        if parsed is not None:
            parsed.extend(paragraphs)
        # Logical works are identified by work_id (as in QUESTIONS and logical_works), not by title.
        if len({d.metadata["work_id"] for d in paragraphs}) != work["works"]:
            raise ValueError(f"Unexpected logical-work coverage in {work['file']}")
        pieces, piece_ids = chunk_paragraphs(paragraphs)
        for piece in pieces:
            piece.metadata["corpus_version"] = generation
            piece.metadata["embedded_text_sha256"] = embedding_hash(piece)
        validate_records(pieces, piece_ids)
        details.update(chunks=len(pieces), content_types=dict(Counter(d.metadata["content_type"] for d in paragraphs)),
                       first={"metadata": pieces[0].metadata, "text": pieces[0].page_content[:180]},
                       last={"metadata": pieces[-1].metadata, "text": pieces[-1].page_content[-180:]})
        report["sources"].append(details)
        chunks.extend(pieces)
        ids.extend(piece_ids)
    # Each source was fully validated above; only cross-source ID uniqueness remains.
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate passage IDs across sources")
    for doc in {d.metadata["work_id"]: d for d in chunks}.values():
        if not verification_question(doc.metadata):
            raise ValueError(f"No verification question for {doc.metadata['work_id']}")
    report.update(chunks=len(chunks), logical_works=len({d.metadata["work_id"] for d in chunks}),
                  longest_chunk=max(len(d.page_content) for d in chunks),
                  mean_chunk_length=round(sum(len(d.page_content) for d in chunks) / len(chunks)),
                  text_characters=sum(len(d.page_content) for d in chunks))
    return chunks, ids, report


def _write_temp(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    # A new file each time ("x"): an interrupted save_report can leave its temp hard-linked to the
    # published report, and rewriting that temp in place would change the report.
    temp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    out = temp.open("x", encoding="utf-8")
    try:
        with out:
            out.write(content)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return path, temp, content


def save_json(path, data):
    path, temp, _ = _write_temp(path, data)
    try:
        temp.replace(path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def save_report(path, data):
    """Write once, accepting identical reruns without replacing evidence."""
    path, temp, content = _write_temp(path, data)
    try:
        # Hard-linking a complete temp file is atomic and fails if the report exists,
        # so an interrupted write can never leave a truncated report that blocks reruns.
        os.link(temp, path)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != content:
            raise ValueError(f"Refusing to overwrite different report: {path}")
    finally:
        temp.unlink(missing_ok=True)


def report_path(report, kind="preparation"):
    suffix = ""
    if len(report["selected_sources"]) != len(WORKS):
        suffix = "-partial-" + hashlib.sha256(json.dumps(report["selected_sources"]).encode()).hexdigest()[:12]
    return ROOT / "reports" / f"{report['corpus_version']}{suffix}-{kind}.json"


def remote_index():
    # API imports and clients are deliberately outside the offline preparation path.
    from pinecone import Pinecone
    client = Pinecone()
    description = client.describe_index(INDEX_NAME)
    if description.dimension != EMBEDDING_DIMENSIONS:
        raise ValueError(f"Index dimension {description.dimension} != {EMBEDDING_DIMENSIONS}")
    return client.Index(host=description.host)


def upload_records(chunks, ids, report, namespace, batch_size=50, progress_path=None):
    if namespace != report["corpus_version"]:
        raise ValueError("Upload target must equal the prepared corpus's staging namespace")
    if namespace in {DEFAULT_NAMESPACE, ACTIVE_NAMESPACE}:
        raise ValueError("Refusing upload to the default or active namespace")
    if not 1 <= batch_size <= MAX_BATCH_SIZE:
        raise ValueError(f"Batch size must be between 1 and {MAX_BATCH_SIZE}")
    validate_records(chunks, ids)
    index = remote_index()  # verify index/dimension before constructing embeddings
    progress_path = Path(progress_path or ROOT / "reports" / f"{namespace}-progress.json")
    progress = {"namespace": namespace, "index": INDEX_NAME, "completed_ids": [], "failures": []}
    if progress_path.exists():
        progress = json.loads(progress_path.read_text(encoding="utf-8"))
        if progress.get("namespace") != namespace or progress.get("index") != INDEX_NAME:
            raise ValueError("Progress belongs to a different upload destination")
    completed = set(progress["completed_ids"])
    pending = [(doc, ident) for doc, ident in zip(chunks, ids) if ident not in completed]
    if not pending:
        print("All selected records already acknowledged in the upload progress report.", flush=True)
        return progress
    from langchain_openai import OpenAIEmbeddings

    embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL, dimensions=EMBEDDING_DIMENSIONS,
                                  chunk_size=batch_size, max_retries=2)
    for start in range(0, len(pending), batch_size):
        batch = pending[start:start + batch_size]
        try:
            values = embeddings.embed_documents([embedding_text(doc) for doc, _ in batch])
            if len(values) != len(batch) or any(len(v) != EMBEDDING_DIMENSIONS for v in values):
                raise ValueError("Embedding response does not match the prepared records")
            response = index.upsert(vectors=[{"id": ident, "values": value,
                                              "metadata": dict(doc.metadata, text=doc.page_content)}
                                             for (doc, ident), value in zip(batch, values)],
                                    namespace=namespace)
            if response.upserted_count != len(batch):
                raise ValueError("Pinecone did not acknowledge the complete batch")
        except Exception as exc:
            progress["failures"].append({"ids": [ident for _, ident in batch], "error": type(exc).__name__})
            save_json(progress_path, progress)
            raise
        completed.update(ident for _, ident in batch)
        progress["completed_ids"] = sorted(completed)
        save_json(progress_path, progress)
        print(f"Acknowledged {start + len(batch)}/{len(pending)} pending chunks in {namespace}", flush=True)
    return progress


def _wait_for_count(index, namespace, expected, attempts, interval):
    for attempt in range(attempts):
        stats = index.describe_index_stats()
        entry = stats.namespaces.get(namespace)
        count = entry.vector_count if entry else 0
        if count == expected:
            return
        # Extra vectors never go away by waiting; only a short count can still be indexing.
        if count > expected or attempt == attempts - 1:
            raise ValueError(f"Staged count {count} != prepared count {expected}")
        time.sleep(interval)


def _check_round_trip(index, namespace, chunks, ids):
    # Fetch every record's ID. Compare complete text and metadata for each record,
    # not just count/samples: this detects a successful count with wrong contents.
    for start in range(0, len(ids), 100):
        expected = dict(zip(ids[start:start + 100], chunks[start:start + 100]))
        fetched = index.fetch(ids=list(expected), namespace=namespace).vectors
        if set(fetched) != set(expected):
            raise ValueError("Staging is missing prepared vector IDs")
        for ident, doc in expected.items():
            metadata = dict(fetched[ident].metadata)
            if metadata.pop("text", None) != doc.page_content or metadata != doc.metadata:
                raise ValueError(f"Round-trip metadata/text mismatch: {ident}")


def _sample_retrieval(chunks, namespace):
    from retrieval import get_vectorstore

    store = get_vectorstore(namespace)
    results = []
    work_docs = {doc.metadata["work_id"]: doc for doc in chunks}
    for work_id, example in work_docs.items():
        question = verification_question(example.metadata)
        docs = store.similarity_search(question, k=3, filter={"work_id": work_id})
        if not docs or any(d.metadata.get("work_id") != work_id for d in docs):
            raise ValueError(f"No correctly attributed retrieval for {work_id}")
        for doc in docs:
            # Pinecone serializes numeric metadata as floats. Normalize whole
            # values at this transport boundary; fractional values still fail.
            for key in ("chapter", "section"):
                value = doc.metadata.get(key)
                if isinstance(value, float) and value.is_integer():
                    doc.metadata[key] = int(value)
            validate_records([doc], [doc.metadata["passage_id"]])
        results.append({"work_id": work_id, "question": question,
                        "passages": [{"id": d.metadata["passage_id"], "locator": d.metadata["locator"],
                                      "text": d.page_content} for d in docs]})
    return results


def verify_namespace(chunks, ids, report, namespace, attempts=12, interval=5):
    if namespace != report["corpus_version"]:
        raise ValueError("Verification target does not match the prepared corpus")
    if len(report["selected_sources"]) != len(WORKS):
        raise ValueError("Verify the full corpus before activation")
    if attempts < 1:
        raise ValueError("Verification needs at least one count attempt")
    index = remote_index()
    _wait_for_count(index, namespace, len(ids), attempts, interval)
    _check_round_trip(index, namespace, chunks, ids)
    results = _sample_retrieval(chunks, namespace)
    return {"namespace": namespace, "verified_records": len(ids), "retrieval": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", action="append", choices=[w["file"] for w in WORKS],
                        help="prepare/upload selected sources; repeat for more than one")
    parser.add_argument("--report", type=Path, help="write the full offline JSON report")
    parser.add_argument("--upload", action="store_true", help="embed/upsert to an explicit staging namespace")
    parser.add_argument("--verify", action="store_true", help="verify staged records and retrieval; no activation")
    parser.add_argument("--namespace", help="explicit staging destination printed by preparation")
    parser.add_argument("--batch-size", type=int, default=50)
    args = parser.parse_args()
    if (args.upload or args.verify) and not args.namespace:
        parser.error("--upload/--verify require an explicit --namespace")
    if args.namespace and not (args.upload or args.verify):
        parser.error("--namespace is only used with --upload or --verify")
    if args.verify and args.source:
        parser.error("--verify requires the complete corpus")
    if not 1 <= args.batch_size <= MAX_BATCH_SIZE:
        parser.error(f"--batch-size must be between 1 and {MAX_BATCH_SIZE}")
    chunks, ids, report = prepare_records(args.source)
    print(f"Prepared {len(chunks)} chunks from {len(report['sources'])} sources / {report['logical_works']} works")
    for source in report["sources"]:
        print(f"  {source['file']}: {source['blocks']} blocks -> {source['chunks']} chunks; {source['content_types']}")
    print(f"Staging namespace: {report['corpus_version']}", flush=True)
    if args.report:
        save_report(args.report, report)
    if args.upload:
        # The namespace's own receipt, even when --report also wrote a copy elsewhere.
        save_report(report_path(report), report)
        upload_records(chunks, ids, report, args.namespace, args.batch_size)
    if args.verify:
        verification = verify_namespace(chunks, ids, report, args.namespace)
        save_report(report_path(report, "verification"), verification)
        print(f"Verified {verification['verified_records']} records and {len(verification['retrieval'])} works")
    if not (args.upload or args.verify):
        print("Offline preparation only: no API clients, embeddings, or uploads.")


if __name__ == "__main__":
    main()
