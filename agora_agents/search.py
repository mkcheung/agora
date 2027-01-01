import json
from langchain_core.documents import Document
from langchain_core.tools import tool

# Raised when the stored data can't be trusted, such as a passage with a missing field or from
# another corpus version. It ends the run, unlike a ValueError from a tool (bad input, such
# as an empty question), which loop.py sends back to the model to correct.
class SourceMismatch(RuntimeError):
    """Stop when stored source identity or structure disagrees."""


# metadata that must be a whole number (Pinecone returns 2 as 2.0, so it is converted back).
# Other numbers, such as the chapter, are left as 2.0
INTEGER_FIELDS = ("paragraph", "source_block", "chunk", "chunk_count")
# metadata that identifies a passage and where it comes from, so none of it can be blank
IDENTITY_FIELDS = (
    "passage_id",
    "source_id",
    "work_id",
    "block_id",
    "author",
    "work",
    "locator",
    "content_type",
    "corpus_version",
    "source_href",
)

# Checks a record from Pinecone and converts it to a Document. The text of a passage is stored
# with its metadata, so it is taken out and used as the content of the Document. An error is
# raised if the text or any field listed above is missing or invalid, or if the ID or corpus
# version doesn't match.
#
# Args:
#     record_id (str): The ID of the record, which must be the same as its passage_id
#     metadata (dict): Everything stored with the record, including the text
#     generation (str): The corpus version that the record must belong to
#
# Returns:
#     Document: The passage, with the rest of its metadata
def stored_document(record_id, metadata, generation):
    # work on a copy, so the original metadata isn't changed
    meta = dict(metadata or {})
    text = meta.pop("text", None)
    # a passage can't be blank or longer than 2000 characters (the chunk size in chunking.py)
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        raise SourceMismatch("Stored passage text is missing or invalid")
    for key in IDENTITY_FIELDS:
        if not isinstance(meta.get(key), str) or not meta[key].strip():
            raise SourceMismatch(f"Missing source field: {key}")
    if meta["passage_id"] != record_id or meta["corpus_version"] != generation:
        raise SourceMismatch("Record ID or corpus generation disagrees")
    for key in INTEGER_FIELDS:
        value = meta.get(key)
        # True and False count as 1 and 0 in Python, so they have to be ruled out first
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SourceMismatch(f"Missing integer field: {key}")
        # 2.0 is fine and becomes 2, but 2.5 and negative numbers aren't
        if not float(value).is_integer() or value < 0:
            raise SourceMismatch(f"Invalid integer field: {key}")
        meta[key] = int(value)
    # chunks are numbered from 0, so the last of 3 chunks is number 2
    if not 0 <= meta["chunk"] < meta["chunk_count"]:
        raise SourceMismatch("Invalid chunk position")
    return Document(id=record_id, page_content=text, metadata=meta)

# Converts passages to JSON text for the model to read. The passages are not reworded.
#
# Args:
#     docs (list[Document]): The passages to convert
#
# Returns:
#     str: A JSON list with the passage_id, text and source (its metadata) of each passage
def present(docs):
    return json.dumps(
        [
            {
                "passage_id": d.metadata["passage_id"],
                "text": d.page_content,
                "source": d.metadata,
            }
            for d in docs
        ],
        # keep characters such as é and § readable
        ensure_ascii=False,
    )

# Searches one version of the corpus in Pinecone. The index, the embeddings and the corpus
# version are set once, then used for every search.
class RemoteSearch:
    # Keeps what every search needs. An error is raised if the corpus version is empty.
    #
    # Args:
    #     index: The Pinecone index
    #     embeddings: Converts a question to a vector (use the model that embedded the corpus)
    #     generation (str): The corpus version, which is also the name of its namespace
    def __init__(self, index, embeddings, generation):
        if not generation:
            raise ValueError("An explicit released namespace is required")
        self.index = index
        self.embeddings = embeddings
        self.generation = generation

    # Finds the passages that are closest in meaning to the question. Each passage is checked
    # before it is returned.
    #
    # Args:
    #     query (str): The question or topic to search for, up to 1500 characters
    #     author (str): Only search this author, by exact name (leave empty for every author)
    #     work (str): Only search this work, by exact title (leave empty for every work)
    #     k (int): The most passages to bring back, from 1 to 4
    #
    # Returns:
    #     list[Document]: The passages found, closest first. An unrelated question still brings
    #         back passages, but an unknown author or work gives an empty list
    def search(self, query, author="", work="", k=3):
        # bad input stops here, before any request is made
        if not query.strip() or len(query) > 1500 or not 1 <= k <= 4:
            raise ValueError("Use a nonempty query up to 1500 characters and k=1..4")
        # only filter by author or work if one was given
        filters = {key: value for key, value in (("author", author), ("work", work)) if value}
        # two requests: one to embed the question, then one to search Pinecone
        response = self.index.query(
            vector=self.embeddings.embed_query(query),
            top_k=k,
            namespace=self.generation,
            filter=filters or None,
            # bring back the text and metadata, but not the vectors
            include_metadata=True,
            include_values=False,
            _request_timeout=45,
        )
        docs = []
        for match in response.matches:
            doc = stored_document(match.id, match.metadata, self.generation)
            # make sure the passage is from the author and work that were asked for
            if any(doc.metadata.get(key) != value for key, value in filters.items()):
                raise SourceMismatch("Search ignored its requested scope")
            docs.append(doc)
        return docs

# Makes the search tool that the model can call. The searcher is set here, so the model can
# choose what to search for but not which corpus to search.
#
# Args:
#     searcher (RemoteSearch or Library): Runs the search
#     locked_author (str): The only author the tool can search (leave empty for every author)
#
# Returns:
#     StructuredTool: The search_corpus tool
def make_search_tool(searcher, locked_author=""):
    # Runs a search for the model. The docstring and arguments below are sent to the model to
    # explain the tool, so changing them changes what the model is told.
    #
    # Args:
    #     query, author, work and k: The same as in RemoteSearch.search
    #
    # Returns:
    #     tuple: The passages as JSON text for the model, then as Documents for our own code.
    #         The Documents are kept in the artifact of the ToolMessage, and evidence.py uses
    #         them to write the report and check its citations
    @tool(response_format="content_and_artifact")
    def search_corpus(query: str, author: str = "", work: str = "", k: int = 3) -> tuple:
        """Find indexed excerpts. Results are not necessarily a complete chapter.

        Use exact catalogue author and work names when applying filters.
        """
        # the model can't ask for anyone other than the locked author
        if locked_author and author and author != locked_author:
            raise ValueError("This researcher is restricted to its assigned author")
        # search the locked author even if the model didn't name one
        docs = searcher.search(query, locked_author or author, work, k)
        return present(docs), docs

    return search_corpus