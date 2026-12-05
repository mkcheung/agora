from langchain_core.tools import tool
from pinecone.exceptions import PineconeApiException

from ask import assemble_context, normalize
from config import ACTIVE_NAMESPACE
from retrieval import get_vectorstore, retrieve

@tool(parse_docstring=True)
def search_passages(query: str, author: str | None = None, k: int = 5) -> str:
    """Search philosophical texts for passages related to a query.

    Args:
        query: What to look for.
        author: Restrict results to one author. Omit to search all authors.
        k: Number of passages to return (1-10).
    """

    filters = {"author":author} if author else None
    docs = retrieve(query, num_chunks_to_retrieve=max(1, min(k, 10)), filters=filters)
    return assemble_context(docs) or "No passages found."

@tool(parse_docstring=True)
def verify_quote(passage_id:str, quote:str)->str:
    """Check that a quotation appears word-for-word in a specific passage.

    Use this before citing a quote. Quotes must be contiguous, with no ellipses.

    Args:
        passage_id: The passage_id from the passage's Source header.
        quote: The exact text you intend to cite.
    """
    # PineconeVectorStore does not implement get_by_ids, so fetch the record from the index directly.
    try:
        found = get_vectorstore().index.fetch(ids=[passage_id], namespace=ACTIVE_NAMESPACE).vectors
    except PineconeApiException as exc:
        # Pinecone rejects malformed IDs (empty, non-ASCII, too long) with a 400; any other error is real.
        if exc.status != 400:
            raise
        found = {}
    if passage_id not in found:
        return f"Unknown passage_id: {passage_id}"
    if normalize(quote) and normalize(quote) in normalize(found[passage_id].metadata["text"]):
        return "ok"
    return "quote not found in that passage. Copy a shorter contiguous excerpt exactly."