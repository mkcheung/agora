import os
from functools import cache

from dotenv import load_dotenv
from langchain_openai import OpenAIEmbeddings
from pinecone import Pinecone

from agora_agents.search import RemoteSearch

@cache
def default_search():
    load_dotenv()
    generation = os.environ.get("AGORA_NAMESPACE", "").strip()
    if not generation:
        raise ValueError("Set AGORA_NAMESPACE to the existing released namespace")
    client = Pinecone(api_key=os.environ["PINECONE_API_KEY"])
    description = client.describe_index(os.getenv("AGORA_INDEX", "agora"))
    if description.dimension != 1024:
        raise ValueError("This tutorial expects the existing 1024-dimensional index")
    index = client.Index(host=description.host)
    embeddings = OpenAIEmbeddings(
        model="text-embedding-3-small",
        dimensions=1024,
        request_timeout=45,
        max_retries=2,
    )
    return RemoteSearch(index, embeddings, generation)