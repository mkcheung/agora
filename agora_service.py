from collections.abc import Mapping
from typing import Literal, Protocol, TypedDict

INVALID_REQUEST = "INVALID_REQUEST"
INTERNAL_ERROR = "INTERNAL_ERROR"
ErrorCode = Literal["INVALID_REQUEST", "INTERNAL_ERROR"]

AMBIGUOUS_WORK_ERROR = "Only one work can be translated at a time."
# translate raises AMBIGUOUS_WORK_ERROR whenever the classifier picks no single readable work: an author
# with several works ("I want to read Adam Smith") or a work that isn't in the corpus. The message covers both.
AMBIGUOUS_WORK_MESSAGE = (
    "I couldn't tell which single work to open. Please name one work that can be read here, "
    "for example: \"Translate Adam Smith's The Theory of Moral Sentiments\"."
)


# The shape of the response returned to the API
class ServiceResult(TypedDict):
    kind: Literal["translation", "answer", "message"]
    text: str


# Anything with a LangGraph-style invoke, such as the compiled graph in philosophy_query.py
class Runner(Protocol):
    def invoke(self, graph_input: dict[str, str], /) -> object: ...


class AgoraServiceError(Exception):
    def __init__(self, code: ErrorCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _text(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value
    return None


def normalize_result(state: Mapping[str, object]) -> ServiceResult:
    translation = _text(state.get("translation"))
    if translation is not None:
        return {"kind": "translation", "text": translation}

    displayed = _text(state.get("display_answer"))
    answer = _text(getattr(state.get("response"), "Answer", None))

    # only a researched answer carries a response; prefer its modernized copy
    if answer is not None:
        return {"kind": "answer", "text": displayed or answer}

    # deny and clarification both write display_answer only
    if displayed is not None:
        return {"kind": "message", "text": displayed}

    raise AgoraServiceError(INTERNAL_ERROR, "Readable response not returned")


def run_request(prompt: str, runner: Runner) -> ServiceResult:
    prompt = prompt.strip()
    if not prompt:
        raise AgoraServiceError(INVALID_REQUEST, "Please enter a question or translation request.")

    try:
        raw_result = runner.invoke({"question": prompt})
    except ValueError as exc:
        # translate raises this when no single readable work was chosen
        if str(exc) != AMBIGUOUS_WORK_ERROR:
            raise
        return {"kind": "message", "text": AMBIGUOUS_WORK_MESSAGE}
    if not isinstance(raw_result, Mapping):
        raise AgoraServiceError(INTERNAL_ERROR, "Agora returned an unexpected result format.")

    return normalize_result(raw_result)
