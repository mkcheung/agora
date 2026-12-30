import json
from langchain_core.documents import Document
from langchain_core.tools import tool

class SourceMismatch(RuntimeError):
    """Stop when stored source identity or structure disagrees."""


INTEGER_FIELDS = ("paragraph", "source_block", "chunk", "chunk_count")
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

def stored_document(record_id, metadata, generation):
    meta = dict(metadata or {})
    text = meta.pop("text", None)
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        raise SourceMismatch("Stored passage text is missing or invalid")
    for key in IDENTITY_FIELDS:
        if not isinstance(meta.get(key), str) or not meta[key].strip():
            raise SourceMismatch(f"Missing source field: {key}")
    if meta["passage_id"] != record_id or meta["corpus_version"] != generation:
        raise SourceMismatch("Record ID or corpus generation disagrees")
    for key in INTEGER_FIELDS:
        value = meta.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SourceMismatch(f"Missing integer field: {key}")
        if not float(value).is_integer() or value < 0:
            raise SourceMismatch(f"Invalid integer field: {key}")
        meta[key] = int(value)
    if not 0 <= meta["chunk"] < meta["chunk_count"]:
        raise SourceMismatch("Invalid chunk position")
    return Document(id=record_id, page_content=text, metadata=meta)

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
        ensure_ascii=False,
    )

class RemoteSearch:
    def __init__(self, index, embeddings, generation):
        if not generation:
            raise ValueError("An explicit released namespace is required")
        self.index = index
        self.embeddings = embeddings
        self.generation = generation

    def search(self, query, author="", work="", k=3):
        if not query.strip() or len(query) > 1500 or not 1 <= k <= 4:
            raise ValueError("Use a nonempty query up to 1500 characters and k=1..4")
        filters = {key: value for key, value in (("author", author), ("work", work)) if value}
        response = self.index.query(
            vector=self.embeddings.embed_query(query),
            top_k=k,
            namespace=self.generation,
            filter=filters or None,
            include_metadata=True,
            include_values=False,
            _request_timeout=45,
        )
        docs = []
        for match in response.matches:
            doc = stored_document(match.id, match.metadata, self.generation)
            if any(doc.metadata.get(key) != value for key, value in filters.items()):
                raise SourceMismatch("Search ignored its requested scope")
            docs.append(doc)
        return docs

def make_search_tool(searcher, locked_author=""):
    @tool(response_format="content_and_artifact")
    def search_corpus(query: str, author: str = "", work: str = "", k: int = 3) -> tuple:
        """Find indexed excerpts. Results are not necessarily a complete chapter.

        Use exact catalogue author and work names when applying filters.
        """
        if locked_author and author and author != locked_author:
            raise ValueError("This researcher is restricted to its assigned author")
        docs = searcher.search(query, locked_author or author, work, k)
        return present(docs), docs

    return search_corpus