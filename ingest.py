"""Prepare locally by default; explicitly upload/verify an isolated corpus stage."""

import argparse
import hashlib
import json
import math
import os
import time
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

ROOT = Path(__file__).resolve().parent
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
# One retrieval question per logical work (or per source when it holds a single work).
QUESTIONS = {
    "pg3300": "How does the division of labour increase the productive powers of labour?",
    "pg3420": "Why does Wollstonecraft argue that women should be educated as rational beings rather than to please men?",
    "pg4280": "How are synthetical judgements a priori possible?",
    "pg5682": "What is the categorical imperative?",
    "pg9662": "Is our belief in cause and effect founded on reasoning or on custom?",
    "pg10616": "What is knowledge, according to Locke, and how far does it extend?",
    "pg4320": "Why does utility please, and is justice founded on public utility?",
    "pg5669": "Why is representative government the ideally best form of government?",
    "pg7370": "How is political power different from paternal power?",
    "pg10615": "Does Locke believe that people have innate principles?",
    "pg11224": "What is the greatest happiness principle?",
    "pg27083": "Why does Mill oppose the legal subordination of women?",
    "pg3207": "Why do people authorize a sovereign to maintain peace?",
    "pg34901": "When may society interfere with individual liberty?",
    "pg15679:nabob_of_arcots_private_debts": "How do the Nabob of Arcot's debts affect the Carnatic?",
    "pg15679:substance_of_the_speech": "What does Burke say about the French Revolution and the British constitution?",
    "pg15679:reflections": "Why does Burke criticize the French Revolution?",
    "pg989": "How did the prophets know that what they perceived came from God?",
    "pg990": "Can a miracle contrary to the order of nature prove the existence of God?",
    "pg991": "Is theology the handmaid of reason, or reason the handmaid of theology?",
    "pg992": "Why should a free state let every man think what he likes and say what he thinks?",
    "pg46333:social_contract": "How can a person unite with others and still obey only himself?",
    "pg46333:arts_and_sciences": "Has the restoration of the arts and sciences purified morals?",
    "pg46333:inequality": "What is the origin of inequality among men?",
    "pg46333:political_economy": "How should public economy follow the general will?",
    "pg49726": "Is intolerance a natural or a human right?",
    "pg3742": "What natural rights does a man keep when he enters society?",
    "pg3743": "Why does Paine reject revelation as a ground of religious belief?",
    "pg67363": "How does sympathy shape our judgements of the conduct of others?",
    "pg58700": "Why should punishments be certain and proportioned to crimes rather than severe?",
    "oll837": "Why must legislative and executive power be separated to preserve political liberty?",
    "oll838": "How does commerce encourage peace between nations?",
    "pg202": "Why did Douglass come to see learning to read as the pathway from slavery to freedom?",
    "pg15399": "What did Equiano feel when he was first carried on board the slave ship?",
    "pg16516": "Why does Walker call the coloured people of the United States the most wretched people that ever lived?",
    "pg10611": "Can the right of capture in war or the punishment of crimes justify selling men into slavery?",
    "pg608": "Why should books not be licensed by the state before they are printed?",
    "pg71": "Should a citizen ever resign his conscience to the legislator and obey an unjust law?",
    "pg69485": "Why does Grimké argue that whatever is morally right for a man to do is morally right for a woman to do?",
    "pg73404": "What does Harriet Taylor Mill say is the proper sphere for all human beings?",
    "pg8642:woman_in_the_nineteenth_century": "Why does Fuller want every arbitrary barrier thrown down, so that woman can develop in self-dependence?",
    "pg8642:kindred_papers": "Why does Fuller welcome the plan to send women teachers to the West?",
    "pg50189:scientific_basis_of_morals": "How does the tribal self give rise to conscience and moral approbation?",
    "pg50189:right_and_wrong": "Why does responsibility for an action require that conduct follow uniform laws?",
    "pg50189:ethics_of_belief": "Is it wrong to believe anything upon insufficient evidence?",
    "pg50189:ethics_of_religion": "What does morality have to say about religious doctrines and the influence of priesthoods?",
    "pg26659:preface": "Why does James call his philosophical attitude radical empiricism?",
    "pg26659:will_to_believe": "When may we lawfully believe a hypothesis that the evidence cannot settle?",
    "pg26659:is_life_worth_living": "Can religious faith answer the pessimist who asks whether life is worth living?",
    "pg26659:sentiment_of_rationality": "What marks the feeling of rationality that philosophers seek?",
    "pg26659:reflex_action_and_theism": "How does the physiology of reflex action bear on belief in God?",
    "pg26659:dilemma_of_determinism": "Does regret show that we cannot consistently be determinists?",
    "pg26659:moral_philosopher": "Can ethics be settled in advance, or do obligations arise from the demands of sentient beings?",
    "pg5:main": "What powers does Article I Section 8 give Congress?",
    "pg2:main": "What does the Second Amendment say?",
    "pg1404:main": "Why must ambition counteract ambition in Federalist No. 51?",
    "pg45205:novanglus": "Why does Adams deny that Parliament has unlimited authority over the colonies?",
    "pg45205:massachusettensis": "Why does Leonard defend Parliament's authority over the colonies?",
    "pg16516:garnet_address": "Why does Garnet urge the enslaved to resist their oppression?",
    "pg2653:lyceum": "Why does Lincoln warn against mob rule?",
    "pg2654:peoria": "Why does Lincoln oppose the spread of slavery into new territories?",
    "pg2655:house_divided": "Why does Lincoln say a house divided against itself cannot stand?",
    "pg2655:debates": "What does Lincoln argue about slavery in the Ottawa debate?",
    "pg2656:debates": "What does Lincoln say about the Declaration of Independence and equality?",
    "pg48364:debates": "What does Douglas mean by popular sovereignty in his Ottawa opening?",
    "pg48364:cooper_union": "What does Lincoln argue about the founders and federal control of slavery?",
    "pg48364:first_inaugural": "Why does Lincoln deny that a state can leave the Union unilaterally?",
    "pg2658:proclamation": "Which places does the Emancipation Proclamation except from its declaration?",
    "pg2658:greeley": "What does Lincoln call his paramount object in his letter to Horace Greeley?",
    "pg2659:gettysburg": "What does Lincoln mean by a new birth of freedom?",
    "pg2659:hodges": "How does Lincoln distinguish his personal judgment of slavery from his official duty?",
    "pg2659:second_inaugural": "What does Lincoln say about slavery as the cause of the war?",
    "pg31891:cassius": "How does Cassius, attributed to James Sullivan, defend the proposed federal Constitution?",
    "pg31891:agrippa": "Why does Agrippa, attributed to James Winthrop, doubt that a large republic can preserve liberty?",
    "pg31891:gerry_replies": "How does Elbridge Gerry reply to the Landholder's account of his conduct at the Convention?",
    "pg31891:landholder": "How does the Landholder, attributed to Oliver Ellsworth, defend the Constitution against Gerry's objections?",
    "pg31891:maryland_landholder": "How does the Maryland Landholder answer Luther Martin's account of the Convention?",
    "pg31891:williams_letter": "Why does William Williams object to the absence of religious tests in the proposed Constitution?",
    "pg31891:countryman": "How does Roger Sherman's Countryman defend the division of powers under the proposed Constitution?",
    "pg31891:citizen_of_new_haven": "What does Roger Sherman's Citizen of New Haven say about proposed constitutional amendments?",
    "pg31891:cato": "Why does New York Cato question whether a large republic can protect liberty?",
    "pg31891:caesar": "How does New York Caesar answer Cato's attacks on the proposed Constitution?",
    "pg31891:sydney": "Why does Abraham Yates Jr., writing as Sydney, oppose the proposed Constitution?",
    "pg31891:caution": "Why does Caution, attributed to Samuel Chase, urge readers to consider objections before endorsing the Constitution?",
    "pg31891:luther_martin": "How does Luther Martin answer the Landholder's account of the Convention?",
    "pg31891:plain_dealer": "How does the Plain Dealer, attributed to Spencer Roane, challenge Edmund Randolph's position?",
    "pg31891:williamson_remarks": "Why does Hugh Williamson support the new plan of government?",
    "pg47110:columbian_patriot": "What dangers does Mercy Otis Warren, the Columbian Patriot, see in the proposed Constitution?",
    "pg47110:citizen_of_america": "Why does Noah Webster's Citizen of America defend the leading principles of the federal Constitution?",
    "pg47110:jay_address": "Why does John Jay's Address to the People of the State of New York urge ratification rather than delay?",
    "pg47110:plebeian": "Why does the Plebeian, attributed to Melancton Smith, insist on constitutional amendments?",
    "pg47110:weakness_of_brutus": "How does Pelatiah Webster answer Brutus's objections to the proposed Constitution?",
    "pg47110:american_citizen": "How does Tench Coxe compare the proposed American presidency with the British monarchy?",
    "pg47110:wilson_speech": "How does James Wilson answer objections that the Constitution lacks a bill of rights?",
    "pg47110:fabius": "Why does John Dickinson, writing as Fabius, defend the proposed federal government?",
    "pg47110:aristides": "How does Alexander Contee Hanson, writing as Aristides, defend the proposed federal government?",
    "pg47110:randolph_letter": "How does Edmund Randolph explain his refusal to sign the proposed Constitution?",
    "pg47110:federal_farmer": "Why does the Federal Farmer call for amendments and safeguards for liberty?",
    "pg47110:mason_objections": "What objections does George Mason raise to the proposed federal Constitution?",
    "pg47110:marcus": "How does James Iredell answer Mason's objections to the Senate?",
    "pg47110:civis": "Why does David Ramsay, writing as Civis, urge South Carolina to adopt the Constitution?",
}


def verification_question(metadata):
    return QUESTIONS.get(metadata["work_id"], QUESTIONS.get(metadata["source_id"]))


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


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


def prepare_records(sources=None):
    selected = set(sources or [w["file"] for w in WORKS])
    unknown = selected - {w["file"] for w in WORKS}
    if unknown:
        raise ValueError(f"Unknown sources: {sorted(unknown)}")
    manifest = {
        "parser_version": PARSER_VERSION, "parser_sha256": fingerprint(ROOT / "parsers.py"),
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
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(content, encoding="utf-8")
    return path, temp, content


def save_json(path, data):
    path, temp, _ = _write_temp(path, data)
    temp.replace(path)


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
    if not 1 <= batch_size <= 100:
        raise ValueError("Batch size must be between 1 and 100")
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


def verify_namespace(chunks, ids, report, namespace, attempts=12, interval=5):
    if namespace != report["corpus_version"]:
        raise ValueError("Verification target does not match the prepared corpus")
    if len(report["selected_sources"]) != len(WORKS):
        raise ValueError("Verify the full corpus before activation")
    if attempts < 1:
        raise ValueError("Verification needs at least one count attempt")
    index = remote_index()
    for attempt in range(attempts):
        stats = index.describe_index_stats()
        entry = stats.namespaces.get(namespace)
        count = entry.vector_count if entry else 0
        if count == len(ids):
            break
        # Extra vectors never go away by waiting; only a short count can still be indexing.
        if count > len(ids) or attempt == attempts - 1:
            raise ValueError(f"Staged count {count} != prepared count {len(ids)}")
        time.sleep(interval)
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
    if args.verify and args.source:
        parser.error("--verify requires the complete corpus")
    if not 1 <= args.batch_size <= 100:
        parser.error("--batch-size must be between 1 and 100")
    chunks, ids, report = prepare_records(args.source)
    print(f"Prepared {len(chunks)} chunks from {len(report['sources'])} sources / {report['logical_works']} works")
    for source in report["sources"]:
        print(f"  {source['file']}: {source['blocks']} blocks -> {source['chunks']} chunks; {source['content_types']}")
    print(f"Staging namespace: {report['corpus_version']}", flush=True)
    if args.report:
        save_report(args.report, report)
    elif args.upload:
        save_report(report_path(report), report)
    if args.upload:
        upload_records(chunks, ids, report, args.namespace, args.batch_size)
    if args.verify:
        verification = verify_namespace(chunks, ids, report, args.namespace)
        save_report(report_path(report, "verification"), verification)
        print(f"Verified {verification['verified_records']} records and {len(verification['retrieval'])} works")
    if not (args.upload or args.verify):
        print("Offline preparation only: no API clients, embeddings, or uploads.")


if __name__ == "__main__":
    main()
