import pytest
from fastapi.testclient import TestClient
from api import api, get_runner

class FakeRunner:
    def __init__(self, output):
        self.output = output
        self.calls = 0

    def invoke(self, graph_input, /):
        self.calls += 1
        return self.output

class BrokenRunner:
    def invoke(self, graph_input, /):
        raise RuntimeError("provider said: secret detail")

@pytest.fixture
def client():
    yield TestClient(api, raise_server_exceptions=False)
    api.dependency_overrides.clear()

def use_runner(runner):
    api.dependency_overrides[get_runner] = lambda: runner
    return runner

def test_health(client):
    response = client.get("api/health")
    assert response.status_code == 200
    assert response.json() == {"status":"ok"}

def test_valid_prompt_returns_result(client):
    runner = use_runner(FakeRunner({"display_answer": "Hello."}))
    response = client.post("/api/inquiry", json={"prompt":"Hi"})
    assert response.status_code == 200
    assert response.json() == {"kind":"message", "text":"Hello."}
    assert runner.calls == 1

def test_blank_prompt_is_422(client):
    runner = use_runner(FakeRunner({}))
    response = client.post("/api/inquiry", json={"prompt":"   "})
    assert response.status_code == 422
    assert isinstance(response.json()['detail'], list)
    assert runner.calls == 0

def test_too_long_prompt_is_422(client):
    use_runner(FakeRunner({}))
    response = client.post("/api/inquiry", json={"prompt":"x" * 4001})
    assert response.status_code == 422

def test_unexpected_error_is_json_500(client):
    use_runner(BrokenRunner())
    response = client.post("/api/inquiry", json={"prompt":"Hi"})
    assert response.status_code == 500
    assert response.json() == {"code": "INTERNAL_ERROR", "message": "Agora hit an unexpected error."}