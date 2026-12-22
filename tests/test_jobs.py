from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from time import monotonic, sleep
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from api import api, get_jobs, get_runner
from agora_service import INVALID_REQUEST, AgoraServiceError
from jobs import JobError, JobManager

class BlockingRunner:
    def __init__(self):
        self.calls = 0
        self.inputs = []
        self.started = Event()
        self.release = Event()
        self.error = None

    def invoke(self, graph_input, /):
        self.calls += 1
        self.inputs.append(graph_input)
        self.started.set()
        if not self.release.wait(timeout=5):
            raise RuntimeError("The test forgot to release it's fake runner.")
        if self.error is not None:
            raise self.error
        return {"translation": "Fake modern prose."}

@pytest.fixture
def setup():
    manager = JobManager()
    runner = BlockingRunner()
    previous = api.dependency_overrides.copy()
    api.dependency_overrides[get_jobs] = lambda: manager
    api.dependency_overrides[get_runner] = lambda: runner
    try:
        with TestClient(api) as client:
            yield client, manager, runner
    finally:
        runner.release.set()
        manager.shutdown()
        api.dependency_overrides.clear()
        api.dependency_overrides.update(previous)

def start(client, job_id, prompt="Practice Translation"):
    return client.post(
        "/api/jobs", json={"request_id": job_id, "prompt":prompt}
    )

def wait_for_terminal(client, job_id):
    deadline = monotonic() + 3
    while monotonic() < deadline:
        response = client.get(f"/api/jobs/{job_id}")
        assert response.status_code == 200
        body = response.json()
        if body["status"] in ("succeeded", "failed"):
            return body
        sleep(0.01)
    pytest.fail("The fake job did not finish before the deadline.")

def test_admit_and_read_while_worker_is_blocked(setup):
    client, manager, runner = setup
    job_id = str(uuid4())
    response = start(client, job_id, " Practice translation ")
    assert response.status_code == 202
    assert response.json() == {
        "job_id": job_id, "status": "queued",
        "result": None, "error": None,
    }
    assert runner.started.wait(timeout=2)
    for _ in range(3):
        snapshot = client.get(f"/api/jobs/{job_id}")
        assert snapshot.status_code == 200
        assert snapshot.json()["status"] == "running"
    assert not runner.release.is_set()
    assert runner.calls == 1
    assert runner.inputs == [{"question": "Practice translation"}]

def test_replay_is_checked_before_busy_and_runs_once(setup):
    client, manager, runner = setup
    job_id = str(uuid4())
    assert start(client, job_id).status_code == 202
    assert runner.started.wait(timeout=2)
    replay = start(client, job_id)
    assert replay.status_code == 200
    assert replay.json()["status"] == "running"
    assert runner.calls == 1

def test_same_id_with_different_prompt_is_conflict(setup):
    client, manager, runner = setup
    job_id = str(uuid4())
    start(client, job_id)
    response = start(client, job_id, "A different prompt")
    assert response.status_code == 409
    assert response.json()["code"] == "REQUEST_ID_CONFLICT"

def test_different_id_while_active_is_busy(setup):
    client, manager, runner = setup
    start(client, str(uuid4()))
    response = start(client, str(uuid4()))
    assert response.status_code == 409
    assert response.json()["code"] == "BUSY"

@pytest.mark.parametrize("body", [
    {"request_id": str(uuid4()), "prompt": "   "},
    {"request_id": str(uuid4()), "prompt": "x" * 4001},
    {"request_id": "not-a-uuid", "prompt": "Practice"},
    {"prompt": "Practice"},
])
def test_bad_input_is_422_without_work(setup, body):
    client, manager, runner = setup
    response = client.post("/api/jobs", json=body)
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert runner.calls == 0

def test_unknown_valid_id_is_404(setup):
    client, manager, runner = setup
    response = client.get(f"/api/jobs/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["code"] == "JOB_NOT_FOUND"
    assert runner.calls == 0

def test_uuid_is_canonical_and_success_can_be_replayed(setup):
    client, manager, runner = setup
    job_id = str(uuid4())
    response = start(client, job_id.upper())
    assert response.json()["job_id"] == job_id
    runner.release.set()
    done = wait_for_terminal(client, job_id.upper())
    assert done["status"] == "succeeded"
    assert done["result"] == {
        "kind": "translation", "text": "Fake modern prose.",
    }
    assert done["error"] is None
    assert start(client, job_id).status_code == 200
    assert runner.calls == 1

@pytest.mark.parametrize("error, expected_code, expected_message", [
    (AgoraServiceError(INVALID_REQUEST, "Choose one work."),
     "INVALID_REQUEST", "Choose one work."),
    (RuntimeError("private provider detail"),
     "INTERNAL_ERROR", "Agora hit an unexpected error."),
])
def test_failure_is_readable_and_releases_the_slot(
    setup, error, expected_code, expected_message,
):
    client, manager, runner = setup
    runner.error = error
    job_id = str(uuid4())
    start(client, job_id)
    runner.release.set()
    done = wait_for_terminal(client, job_id)
    assert done["status"] == "failed"
    assert done["result"] is None
    assert done["error"] == {
        "code": expected_code, "message": expected_message,
    }
    assert "private provider detail" not in str(done)
    runner.error = None
    next_id = str(uuid4())
    assert start(client, next_id).status_code == 202
    assert wait_for_terminal(client, next_id)["status"] == "succeeded"

def test_executor_rejection_does_not_leave_queued_job(setup, monkeypatch):
    client, manager, runner = setup
    def reject(*args, **kwargs):
        raise RuntimeError("executor unavailable")
    monkeypatch.setattr(manager._executor, "submit", reject)
    job_id = str(uuid4())
    response = start(client, job_id)
    assert response.status_code == 500
    done = client.get(f"/api/jobs/{job_id}").json()
    assert done["status"] == "failed"
    assert done["error"]["code"] == "INTERNAL_ERROR"
    assert runner.calls == 0

def test_two_simultaneous_admissions_start_only_one_job(setup):
    client, manager, runner = setup
    gate = Barrier(3)
    def attempt():
        gate.wait(timeout=3)
        try:
            manager.submit(str(uuid4()), "Practice", runner)
            return 202
        except JobError as exc:
            return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as callers:
        first = callers.submit(attempt)
        second = callers.submit(attempt)
        gate.wait(timeout=3)
        outcomes = [first.result(timeout=3), second.result(timeout=3)]
    assert sorted(outcomes) == [202, 409]
    assert runner.started.wait(timeout=2)
    assert runner.calls == 1

def test_snapshot_cannot_change_stored_result(setup):
    client, manager, runner = setup
    job_id = str(uuid4())
    start(client, job_id)
    runner.release.set()
    wait_for_terminal(client, job_id)
    snapshot = manager.get(job_id)
    snapshot["result"]["text"] = "Changed outside the registry"
    assert manager.get(job_id)["result"]["text"] == "Fake modern prose."
