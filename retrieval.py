from functools import cache

from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_pinecone import PineconeVectorStore

from config import ACTIVE_NAMESPACE, EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, INDEX_NAME


# Connects to one version of the corpus in Pinecone. Each version has its own namespace, which
# is a separate compartment of the index. The vector store that is returned can turn a question
# into a vector and find the chunks that are closest to it in meaning.
#
# @cache keeps the vector store for as long as the program runs, so calling this again with the
# same namespace returns the same one instead of connecting again. It only keeps the connection,
# not the questions or the search results.
#
# Args:
#     namespace (str): The corpus version to search (the active one from config.py by default)
#
# Returns:
#     PineconeVectorStore: The vector store, ready to be searched
@cache
def get_vectorstore(namespace: str = ACTIVE_NAMESPACE) -> PineconeVectorStore:
    # questions have to be embedded with the same model and dimensions as the corpus, otherwise
    # their vectors can't be compared
    embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL, dimensions=EMBEDDING_DIMENSIONS)
    return PineconeVectorStore(index_name=INDEX_NAME, embedding=embeddings, namespace=namespace)

# Retrieves the chunks of the corpus that will be used to answer a question. A chunk is a
# paragraph or a note, or a piece of one if it is too long to be stored whole.
#
# There are two ways to retrieve them, and only one is used for each question:
#
#   1. The Gettysburg Address   the question is plainly about this speech and nothing else, so
#                               all 3 of its chunks are fetched by their IDs
#   2. similarity search        every other question, including one that adds another topic, author
#                               or work to the speech ("... about equality", "... and Locke")
#
# The speech is handled separately because it is so short. With only 3 chunks, it can be crowded
# out of the search results by longer works that cover the same themes. An error is raised if its
# chunks in Pinecone are missing or don't match the local copy of the book.
#
# Args:
#     question (str): The text to search with (the user's question or a rewritten version of it)
#     num_chunks_to_retrieve (int): The most chunks to bring back
#     filters (dict): Only search the chunks whose metadata matches, such as
#         {"author": "John Locke"} (leave empty to search the whole corpus)
#
# Returns:
#     list[Document]: The chunks, each with its text and metadata. A search returns them closest
#         first, and the speech is returned in reading order. A search doesn't check whether the
#         chunks answer the question, so an unrelated question still brings some back
def retrieve(question:str, num_chunks_to_retrieve: int = 8, filters: dict | None = None) -> list[Document]:
    # imported here, so get_vectorstore can be used without loading the EPUB reader
    from gettysburg_evidence import retrieve_gettysburg
    # this looks at the wording of the question, the filters and the number of chunks allowed. It
    # returns None if the question isn't only about the speech, if the filters are for anything
    # other than Lincoln, or if fewer than 3 chunks are allowed
    bounded = retrieve_gettysburg(question, num_chunks_to_retrieve, filters)
    # we have the whole speech, so stop here and skip the search
    if bounded is not None:
        return bounded
    # otherwise, embed the question and find the closest chunks in the active corpus version
    vectorstore = get_vectorstore()
    # an empty filter is changed to None, which means search every author and work
    results = vectorstore.similarity_search(question, k=num_chunks_to_retrieve, filter=filters or None)
    return results
