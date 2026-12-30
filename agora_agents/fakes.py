from collections import deque
from types import SimpleNamespace

from langchain_core.messages import AIMessage

GENERATION = "fixture-v1"

def make_record(
    work="work-a",
    author="Ada Example",
    chapter=1,
    paragraph=1,
    text="Practice passage: a fair rule needs a public explanation.",
    block=None,
    chunk=0,
    chunk_count=1,
    note_owner=None,
):
    bid = block or f"{work}:p{paragraph}"
    pid = f"{bid}:c{chunk}"
    meta = {
        "text": text,
        "passage_id": pid,
        "source_id": f"source-{work}",
        "work_id": work,
        "block_id": bid,
        "author": author,
        "work": f"Practice Book {work}",
        "locator": f"Chapter {chapter}, paragraph {paragraph}",
        "content_type": "note" if note_owner else "paragraph",
        "corpus_version": GENERATION,
        "paragraph": paragraph,
        "source_block": paragraph,
        "source_href": "text.xhtml",
        "chunk": chunk,
        "chunk_count": chunk_count,
        "chapter": chapter,
    }
    if note_owner:
        meta["reference_block_id"] = note_owner
    return SimpleNamespace(id=pid, metadata=meta)

class FakeEmbeddings:
    def __init__(self):
        self.calls = []

    def embed_query(self, query):
        self.calls.append(query)
        return [0.0] * 1024

class FakeIndex:
    def __init__(self, records=None):
        records = records if records is not None else [make_record()]
        self.records = {r.id: r for r in records}
        self.calls = []

    def query(self, **kwargs):
        assert "timeout" not in kwargs, "SDK 7.3 requires _request_timeout"
        self.calls.append(("query", kwargs))
        filters = kwargs.get("filter") or {}
        matches = [
            r
            for r in self.records.values()
            if all(r.metadata.get(k) == v for k, v in filters.items())
        ]
        return SimpleNamespace(matches=matches[: kwargs["top_k"]])

    def list(self, **kwargs):
        assert "timeout" not in kwargs, "SDK 7.3 requires _request_timeout"
        assert 0 < kwargs.get("limit", 100) <= 100, "The live index limits listing pages to 100"
        self.calls.append(("list", kwargs))
        ids = sorted(self.records, reverse=True)
        for offset in range(0, len(ids), 2):
            yield ids[offset : offset + 2]

    def fetch(self, ids, **kwargs):
        assert "timeout" not in kwargs, "SDK 7.3 requires _request_timeout"
        self.calls.append(("fetch", kwargs))
        return SimpleNamespace(
            vectors={pid: self.records[pid] for pid in ids if pid in self.records}
        )

    def describe_index_stats(self, **kwargs):
        self.calls.append(("stats", kwargs))
        return SimpleNamespace(
            namespaces={GENERATION: SimpleNamespace(vector_count=len(self.records))}
        )

class ScriptedModel:
    """A deterministic test double; it does not simulate model intelligence."""

    def __init__(self, replies=(), structured=None):
        self.replies = deque(replies)
        self.structured = structured
        self.received = []

    def bind_tools(self, tools):
        self.tools = tools
        return self

    def invoke(self, messages):
        self.received.append(messages)
        if not self.replies:
            return AIMessage(content="Draft answer; check evidence before publishing.")
        return self.replies.popleft()

    def with_structured_output(self, schema):
        def invoke(prompt):
            if self.structured is None:
                raise AssertionError(f"No scripted structured response for {schema.__name__}")
            return schema.model_validate(self.structured(schema, prompt))

        return SimpleNamespace(invoke=invoke)


def search_request(call_id="c1", query="fair rules", author=""):
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": "search_corpus",
                "args": {"query": query, "author": author},
                "id": call_id,
                "type": "tool_call",
            }
        ],
    )
