"""When the classifier picks no single readable work, translate raises ValueError("Only one work can be
translated at a time."): for an author with several readable works ("I want to read Adam Smith") and for
a work that isn't in the corpus ("Translate Rousseau's Emile"). The service turns exactly that error into
a message asking for one readable work; every other ValueError still propagates."""
import importlib

import pytest
from fastapi.testclient import TestClient

from agora_service import AMBIGUOUS_WORK_ERROR


class RaisingRunner:
    def __init__(self, exc):
        self.exc = exc
        self.calls = 0

    def invoke(self, graph_input, /):
        self.calls += 1
        raise self.exc


@pytest.fixture
def make_client(monkeypatch):
    # philosophy_query builds a TavilySearch at import, which only checks the key is present.
    # The runner is overridden, so the graph never runs and nothing is sent anywhere.
    monkeypatch.setenv("TAVILY_API_KEY", "test-placeholder-not-a-key")
    api = importlib.import_module("api")

    def make(runner):
        api.api.dependency_overrides[api.get_runner] = lambda: runner
        return TestClient(api.api, raise_server_exceptions=True)

    yield make
    api.api.dependency_overrides.clear()


@pytest.mark.parametrize("prompt", ["I want to read Adam Smith", "Translate Rousseau's Emile"])
def test_ambiguous_work_error_becomes_a_message(make_client, prompt):
    runner = RaisingRunner(ValueError(AMBIGUOUS_WORK_ERROR))
    response = make_client(runner).post("/api/inquiry", json={"prompt": prompt})
    assert response.status_code == 200
    body = response.json()
    assert body["kind"] == "message"
    assert "Translate Adam Smith's The Theory of Moral Sentiments" in body["text"]
    assert "one work that can be read" in body["text"]  # neutral: right for an unlisted work too
    assert runner.calls == 1


@pytest.mark.parametrize("text", [
    "some other problem",
    f"Unexpected: {AMBIGUOUS_WORK_ERROR}",  # contains the target text but isn't it
    AMBIGUOUS_WORK_ERROR + " ",
])
def test_other_value_errors_propagate(make_client, text):
    client = make_client(RaisingRunner(ValueError(text)))
    with pytest.raises(ValueError) as info:
        client.post("/api/inquiry", json={"prompt": "I want to read Adam Smith"})
    assert str(info.value) == text
