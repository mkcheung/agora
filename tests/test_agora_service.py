from types import SimpleNamespace 
import pytest
from agora_service import INTERNAL_ERROR, INVALID_REQUEST, AgoraServiceError, run_request

class FakeRunner:
    def __init__(self, output):
        self.output = output
        self.calls = 0
    def invoke(self, graph_input, /):
        self.calls += 1
        return self.output

def test_translation():
    runner = FakeRunner({"translation": "Modern English text."})
    assert run_request("Translate ", runner) == {"kind": "translation", "text":"Modern English text."}
    assert runner.calls == 1

def test_answer_prefers_display_answer():
    runner = FakeRunner({
        "response": SimpleNamespace(Answer="Raw answer."),
        "display_answer": "Modernized answer.",
    })
    assert run_request("What is virtue?", runner) == {
        "kind": "answer",
        "text": "Modernized answer.",
    }

def test_answer_without_display_answer():
    runner = FakeRunner({"response": SimpleNamespace(Answer="Raw answer.")})
    assert run_request("What is virtue?", runner) == {
        "kind": "answer",
        "text": "Raw answer.",
    }

def test_message_when_only_display_answer():
    # deny and clarification write display_answer but no response
    runner = FakeRunner({"display_answer": "That is outside philosophy."})
    assert run_request("Best pizza?", runner) == {
        "kind": "message",
        "text": "That is outside philosophy.",
    }

def test_empty_output_is_internal_error():
    with pytest.raises(AgoraServiceError) as info:
        run_request("What is virtue?", FakeRunner({}))
    assert info.value.code == "INTERNAL_ERROR"

def test_blank_prompt_never_calls_runner():
    runner = FakeRunner({"translation": "unused"})
    with pytest.raises(AgoraServiceError) as info:
        run_request("", runner)
    assert info.value.code == "INVALID_REQUEST"
    assert runner.calls == 0  # rejected before any paid work starts

def test_non_mapping_result_is_internal_error():
    with pytest.raises(AgoraServiceError) as info:
        run_request("What is virtue?", FakeRunner("just a string"))
    assert info.value.code == "INTERNAL_ERROR"
