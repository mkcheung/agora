from collections.abc import Callable
from typing import Literal, TypedDict

#define the shape of the response from the graph
class ServiceResult(TypedDict):
    kind: Literal["translation", "answer", "message"]
    text: str

Runner = Callable[[dict[str, str]], dict[str, object]]

class AgoraServiceError(Exception):
    def __init__(self, code:str, message:str):
        super().__init__(message)
        self.code = code
        self.message = message

def _text(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value
    return None

def normalize_result(state: dict[str, object]) -> ServiceResult:
    translation = _text(state.get("translation"))

    if translation is not None:
        return {
            "kind": "translation",
            "text": translation
        }
    displayed = _text(state.get("display_answer"))
    answer = _text(getattr(state.get("response"), "Answer", None))

    # only a researched answer carries a response; prefer its modernized copy
    if answer is not None:
        return {
            "kind": "answer",
            "text": displayed or answer
        }

    # deny and clarification both write display_answer only
    if displayed is not None:
        return {
            "kind": "message",
            "text": displayed
        }

    raise AgoraServiceError(
        "INTERNAL_ERROR",
        "Readable response not returned"
    )

def run_request(prompt: str, runner: Runner) -> ServiceResult:
    if not isinstance(prompt, str) or not prompt.strip():
        raise AgoraServiceError(
            "INVALID REQUEST",
            "Please enter a question or translation request."
        )

    graph_input = {
        'question': prompt.strip()
    }

    raw_result = runner.invoke(graph_input)

    if not isinstance(raw_result, dict):
        raise AgoraServiceError(
            "INVALID REQUEST",
            "Agora returned an unexpected result format."
        )

    return normalize_result(raw_result)

def fake_runner(graph_input: dict[str, str]) -> dict[str, object]:
    print("Runner: ", graph_input)

    return {
        "translation": "This is a pretend modern translation."
    }

if __name__ == "__main__":
    result = run_request(
        "  Translate On Liberty into modern English.  ",
        runner=fake_runner,
    )

    print(result)
