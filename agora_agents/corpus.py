import hashlib
import json
from collections import defaultdict
from functools import cache

from langchain_core.tools import tool

from agora_agents.search import SourceMismatch, present, stored_document

# the divisions used to group a work's blocks into sections (printed § numbers are left out)
STRUCTURE = ("volume", "division", "book", "part", "chapter")

# Counts the records stored in a namespace of the Pinecone index.
#
# Args:
#     index: The Pinecone index
#     generation (str): The corpus version, which is also the name of its namespace
#
# Returns:
#     int: The number of records, or 0 if the namespace doesn't exist
def namespace_count(index, generation):
    stats = index.describe_index_stats(_request_timeout=45)
    entry = (stats.namespaces or {}).get(generation)
    return int(entry.vector_count) if entry else 0

# Retrieves every passage in the namespace, rather than only the ones that match a question.
# The IDs are listed one page at a time, then the records for each page are fetched and checked.
# An error is raised if the namespace is empty or too large, if a record is repeated, missing
# or invalid, or if the number of records changes along the way.
#
# Args:
#     searcher (RemoteSearch): Holds the index and the namespace to read from
#     max_records (int): The most records the namespace can have before an error is raised
#
# Returns:
#     list[Document]: Every passage, with its text and metadata
def remote_records(searcher, max_records=50000):
    index, generation = searcher.index, searcher.generation
    # count the records first, so we know how many to expect
    before = namespace_count(index, generation)
    if not 0 < before <= max_records:
        raise SourceMismatch("Namespace is empty or exceeds the tutorial scan budget")
    seen, docs = set(), []
    # SDK 7.3 list() yields PAGES of IDs, not individual ID strings.
    for page in index.list(namespace=generation, limit=100, _request_timeout=45):
        # each ID should be listed only once, and the total has to stay within max_records
        if len(seen) + len(page) > max_records or seen.intersection(page):
            raise SourceMismatch("Duplicate IDs or scan budget exceeded")
        if len(set(page)) != len(page):
            raise SourceMismatch("Duplicate ID within a listing page")
        # fetch the text and metadata for the IDs on this page
        result = index.fetch(ids=page, namespace=generation, _request_timeout=45)
        if set(result.vectors) != set(page):
            raise SourceMismatch("Some listed records could not be fetched")
        # check each record and convert it to a Document
        for pid in page:
            record = result.vectors[pid]
            if record.id != pid:
                raise SourceMismatch("Fetched record ID disagrees")
            docs.append(stored_document(pid, record.metadata, generation))
        seen.update(page)
    # count again to make sure the number of records didn't change along the way
    after = namespace_count(index, generation)
    if len(seen) != before or after != before:
        raise SourceMismatch("Namespace changed or enumeration is incomplete")
    return docs

# Assembles the stored passages into sections that can be listed, then read in order.
# This is what is assembled under what:
#
#   section       a chapter (or whichever division the work uses) from one source file
#     block       one paragraph (a verse or table counts as one too) or one note
#       passage   one stored chunk of a block, which is one record in Pinecone
#
# A note is a block of its own (a longer note can take up several). It goes under the same
# section as the paragraph it belongs to and is read right after that paragraph, even if the
# note is stored in a different source file.
#
# A chapter that is split across source files becomes one section per file, all with the same
# label.
#
# In the code, sid, bid and pid are short for section ID, block ID and passage ID, and pieces
# are the passages of one block.
class Library:
    # Builds the library in three steps: group the passages by block, make sure each block is
    # complete, then place each block under its section. The results are kept in four lookups:
    #
    #   _records      passage_id -> the passage
    #   _blocks       block_id -> the passages of the block, in order
    #   _sections     section_id -> the details of the section and the IDs of its blocks
    #   _membership   passage_id -> the section_id it falls under
    #
    # Args:
    #     records (list[Document]): The passages retrieved by remote_records
    #     searcher (RemoteSearch): Provides the corpus version and is kept for search() to use
    def __init__(self, records, searcher):
        self.generation = searcher.generation
        self.searcher = searcher
        # step 1: keep a copy of each passage and group the passages by block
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
        # step 2: put the passages of each block in order and make sure the block is complete
        self._blocks = {}
        for bid, pieces in blocks.items():
            pieces.sort(key=lambda d: d.metadata["chunk"])
            count = pieces[0].metadata["chunk_count"]
            if [d.metadata["chunk"] for d in pieces] != list(range(count)):
                raise SourceMismatch("A stored block has missing chunks")
            # apart from these three fields, the passages of a block must have the same metadata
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
        # step 3: place each block under its section
        self._sections, self._membership = {}, {}
        for bid, pieces in self._blocks.items():
            # a note goes under the same section as the paragraph it belongs to
            root = self._root(bid)
            meta = self._blocks[root][0].metadata
            # collect the block's divisions (Pinecone returns 2 as 2.0, so convert it back)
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
            # without any divisions, use the heading (or a general label if there is none)
            if not fields:
                fields = [("heading", meta.get("heading") or "Unsectioned indexed work")]
            # blocks with the same key belong to the same section
            key = [
                meta["source_id"],
                meta["work_id"],
                meta["author"],
                meta["work"],
                fields,
                meta["source_href"],
            ]
            # turn the key into a short ID (a new corpus version will produce new IDs)
            sid = hashlib.sha256(
                json.dumps([self.generation, key], sort_keys=True).encode()
            ).hexdigest()[:20]
            # create the section if this is its first block, otherwise use the existing one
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
            # add the block to the section and remember which section its passages fall under
            entry["blocks"].append(bid)
            for doc in pieces:
                self._membership[doc.metadata["passage_id"]] = sid

    # Finds the paragraph that a note belongs to. A note can be attached to another note, so we
    # keep moving up from owner to owner until we reach a block that isn't a note. A block
    # that isn't a note to begin with is its own root.
    #
    # Args:
    #     bid (str): The ID of the block to start from
    #
    # Returns:
    #     str: The ID of the paragraph
    def _root(self, bid):
        visited = set()
        while self._blocks[bid][0].metadata["content_type"] == "note":
            # seeing the same note twice means the notes point to each other in a circle
            if bid in visited:
                raise SourceMismatch("Cyclic note ownership")
            visited.add(bid)
            # go up to the owner, which must exist and have the same source_id, work and author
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

    # Lists the sections of the library, similar to a table of contents. They are sorted as text
    # by work and label, not by reading order, so chapter 10 is listed before chapter 2.
    # Sections of the same work with the same label are in no particular order.
    #
    # There is one row for each section, not each work, so a work and its author are repeated
    # on the row of every section it has. The rows are details only (such as the IDs, work,
    # author and label), never the text; use section_docs for that. Everything is read from
    # memory, without a request to Pinecone.
    #
    # Args:
    #     work_id (str): Only list the sections of this work (leave empty for every work)
    #     author (str): Only list the sections by this author (leave empty for every author)
    #
    # Returns:
    #     list[dict]: The details of each section, without its blocks
    def catalog(self, work_id="", author=""):
        # keep the sections that match, without the IDs of their blocks
        rows = [
            {k: v for k, v in entry.items() if k != "blocks"}
            for entry in self._sections.values()
            if (not work_id or entry["work_id"] == work_id)
            and (not author or entry["author"] == author)
        ]
        if work_id and not rows:
            raise ValueError("Unknown work_id in this catalogue or author scope")
        return sorted(rows, key=lambda row: (row["work"], row["label"], row["section_id"]))
    
    # Determines which section a passage falls under. This lets us go from a search result to
    # the section it came from.
    #
    # Args:
    #     passage_id (str): The ID of the passage
    #
    # Returns:
    #     str: The section_id
    def section_for(self, passage_id):
        if passage_id not in self._membership:
            raise ValueError("Unknown passage_id")
        return self._membership[passage_id]

    # Retrieves a single passage by its ID. A copy is returned, so changing it won't change the
    # one kept in the library.
    #
    # Args:
    #     passage_id (str): The ID of the passage
    #
    # Returns:
    #     Document: A copy of the passage
    def passage(self, passage_id):
        if passage_id not in self._records:
            raise ValueError("Unknown passage_id")
        return self._records[passage_id].model_copy(deep=True)

    # Assembles the passages of a section in reading order. Each paragraph is followed by its
    # notes before moving on to the next paragraph. Passages of the same block overlap slightly,
    # so joining them together would repeat some of the text.
    #
    # Args:
    #     work_id (str): The work that the section belongs to
    #     section_id (str): The section to assemble
    #
    # Returns:
    #     list[Document]: Copies of the passages, in reading order
    def section_docs(self, work_id, section_id):
        entry = self._sections.get(section_id)
        if entry is None or entry["work_id"] != work_id:
            raise ValueError("Unknown work/section pair")
        bids = entry["blocks"]
        # prose is every block in the section that isn't a note
        prose = [bid for bid in bids if self._blocks[bid][0].metadata["content_type"] != "note"]
        metas = [self._blocks[bid][0].metadata for bid in prose]
        if len({m["source_href"] for m in metas}) != 1:
            raise SourceMismatch("A reading component crosses stored source files")
        # source_block is a block's position in its source file, so no two paragraphs share one
        order_field = "source_block"
        positions = [m[order_field] for m in metas]
        if len(set(positions)) != len(positions):
            raise SourceMismatch("Stored positions do not establish a unique section order")
        prose.sort(key=lambda bid: self._blocks[bid][0].metadata[order_field])
        # group the notes by the block they belong to
        notes = defaultdict(list)
        for bid in bids:
            meta = self._blocks[bid][0].metadata
            if meta["content_type"] == "note":
                notes[meta["reference_block_id"]].append(bid)
        ordered = []

        # Adds the passages of a block to the list, then does the same for each of its notes.
        # A note can have notes of its own, which is why emit calls itself.
        def emit(bid):
            ordered.extend(self._blocks[bid])
            # notes on the same block are sorted by their position in the source file
            for note in sorted(
                notes[bid],
                key=lambda b: (

                    self._blocks[b][0].metadata.get("source_href", ""),
                    self._blocks[b][0].metadata["source_block"],
                    b,
                ),
            ):
                emit(note)

        # go through the paragraphs in order and bring their notes along
        for bid in prose:
            emit(bid)
        return [d.model_copy(deep=True) for d in ordered]

    # Searches for the passages closest to the question, then compares each result with the copy
    # kept in the library. An error is raised if a result is different or isn't in the library,
    # since the index may have changed after the library was built.
    #
    # Args:
    #     query (str): The question or topic to search for
    #     author (str): Only search this author (leave empty for every author)
    #     work (str): Only search this work, by its title and not its work_id
    #     k (int): The most passages to bring back, from 1 to 4
    #
    # Returns:
    #     list[Document]: Copies of the matching passages
    def search(self, query, author="", work="", k=3):
        found = self.searcher.search(query, author, work, k)
        checked = []
        for doc in found:
            stored = self._records.get(doc.metadata["passage_id"])
            if stored is None or stored != doc:
                raise SourceMismatch("Search result differs from the remote snapshot")
            checked.append(stored.model_copy(deep=True))
        return checked

# Makes the four tools that the model can call to explore the library:
#
#   list_library            lists the works
#   list_reading_sections   lists the sections of a work
#   preview_section         reads a section, up to three passages at a time
#   search_corpus           finds the passages closest to a question (made in search.py)
#
# Each list gives the model an ID for the next step: a work_id to list the sections of a work,
# then a section_id to read one of them. Only search_corpus makes requests (to OpenAI and
# Pinecone). The others read from the library, which is already in memory.
#
# Bad input, such as an unknown ID, goes back to the model to correct (see loop.py). The
# docstring and arguments of each tool are sent to the model to explain it, so changing them
# changes what the model is told.
#
# locked_author is set by our code. It isn't an argument of any tool, so the model can't change
# it. It is for an agent that must keep to one author: a prompt can ask for that, but this
# enforces it. Each tool needs it: search_corpus or preview_section without it could return
# another author's text, and a list tool without it would show works that the other tools
# won't let the model read.
# (The author argument of search_corpus is different: it is an optional filter that the model
# chooses for each search. With a locked_author, naming any other author is an error.)
#
# Args:
#     library (Library): The library that the tools read from
#     locked_author (str): The only author the tools can show (leave empty for every author)
#
# Returns:
#     list[StructuredTool]: The four tools, ready to be given to build_agent
def make_library_tools(library, locked_author=""):
    # make sure the locked author is in the library (the name has to match exactly)
    authors = {row["author"] for row in library.catalog()}
    if locked_author and locked_author not in authors:
        raise ValueError("Unknown assigned author")

    # Lists the works for the model, one page at a time. They are sorted by work_id, not by
    # title. A title can be listed more than once: The Federalist Papers is there once for each
    # author, and The Spirit of Laws once for each volume (each volume has its own work_id).
    #
    # Args:
    #     offset (int): How many works to skip, so 20 starts from the 21st
    #     limit (int): The most works to list, from 1 to 20
    #
    # Returns:
    #     str: JSON text with the corpus version, the works on this page and how many there are
    #         to list in total
    @tool
    def list_library(offset: int = 0, limit: int = 20) -> str:
        """List indexed works, with pagination. Not an original EPUB contents page."""
        if offset < 0 or not 1 <= limit <= 20:
            raise ValueError("Use offset >= 0 and limit=1..20")
        # the catalog has a row for each section, so use a set to get rid of the repeats
        works = {
            (r["work_id"], r["work"], r["author"])
            for r in library.catalog(author=locked_author)
        }
        # sort the works, then turn each one into a dictionary with these fields
        rows = [dict(zip(("work_id", "work", "author"), w)) for w in sorted(works)]
        return json.dumps(
            {
                "generation": library.generation,
                # the total tells the model whether there are more pages
                "total": len(rows),
                "items": rows[offset : offset + limit],
            },
            # keep characters such as é readable, for authors such as Sarah Grimké
            ensure_ascii=False,
        )

    # Lists the sections of a work for the model, one page at a time. They come in the same
    # order as in catalog, so chapter 10 is listed before chapter 2.
    #
    # Args:
    #     work_id (str): The work to list the sections of (leave empty for every work)
    #     offset (int): How many sections to skip, so 20 starts from the 21st
    #     limit (int): The most sections to list, from 1 to 20
    #
    # Returns:
    #     str: JSON text with the sections on this page and how many there are in total
    @tool
    def list_reading_sections(work_id: str, offset: int = 0, limit: int = 20) -> str:
        """List stored section groups for an exact work_id; labels are alphabetic."""
        if offset < 0 or not 1 <= limit <= 20:
            raise ValueError("Use offset >= 0 and limit=1..20")
        rows = library.catalog(work_id, locked_author)
        return json.dumps(
            {"total": len(rows), "items": rows[offset : offset + limit]}, ensure_ascii=False
        )

    # Reads part of a section for the model, up to three passages at a time. They are in reading
    # order, so each paragraph is followed by its notes. To keep reading, the model calls the
    # tool again with next_offset as the offset.
    #
    # Args:
    #     work_id (str): The work that the section belongs to
    #     section_id (str): The section to read
    #     offset (int): How many passages to skip (0 starts from the beginning of the section)
    #
    # Returns:
    #     tuple: JSON text with the passages and next_offset for the model, then the same
    #         passages as Documents for our own code (see search_corpus in search.py)
    @tool(response_format="content_and_artifact")
    def preview_section(work_id: str, section_id: str, offset: int = 0) -> tuple:
        """Read up to three stored chunks. Partial preview; overlap is preserved."""
        # the section has to be in this work and, if there is a locked author, by that author
        rows = library.catalog(work_id, locked_author)
        if section_id not in {r["section_id"] for r in rows}:
            raise ValueError("Section is outside this work or author scope")
        docs = library.section_docs(work_id, section_id)
        if not 0 <= offset < len(docs):
            raise ValueError("Offset is outside the stored section")
        # take the next three passages, or fewer if the section ends first
        # (offset + 3 is only where the slice stops; offset itself doesn't change)
        selected = docs[offset : offset + 3]
        end = offset + len(selected)
        content = {
            "coverage": "INDEXED CHUNK PREVIEW; overlap may repeat text",
            "generation": library.generation,
            "total_chunks": len(docs),
            # where to continue from, or None if this is the end of the section
            "next_offset": end if end < len(docs) else None,
            # present returns JSON text, so turn it back into a list before adding it here
            "excerpts": json.loads(present(selected)),
        }
        # this makes new JSON text, so characters such as é have to be kept readable again
        return json.dumps(content, ensure_ascii=False), selected

    from agora_agents.search import make_search_tool

    return [
        list_library,
        list_reading_sections,
        # the library is the searcher here, so each result is compared with the library's copy
        make_search_tool(library, locked_author),
        preview_section,
    ]

# Builds the library from the corpus version set in AGORA_NAMESPACE (see runtime.py). The first
# call retrieves every passage from Pinecone, which takes hundreds of requests. @cache then
# keeps the library, so later calls return the same one right away. If you change the corpus
# version, restart the program, or you will keep getting the old one.
#
# Returns:
#     Library: The library, ready to be given to make_library_tools
@cache
def default_library():
    # imported here, so the rest of this file can be used without loading Pinecone and OpenAI
    from agora_agents.runtime import default_search

    # the searcher is used to retrieve the corpus now and to run the searches later
    searcher = default_search()
    return Library(remote_records(searcher), searcher)