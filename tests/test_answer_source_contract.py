"""Source-label and no-evidence regressions, without model or vector requests."""

import json

import pytest
from langchain_core.documents import Document
from pydantic import ValidationError

import ask


def source():
    return Document(
        page_content="The lords pay the tax for the vassals, by whom they may afterwards be reimbursed.",
        metadata={
            "author": "Author", "work": "Work", "locator": "Book XIII, Chapter 5, paragraph 1",
            "passage_id": "test:tax:c0", "chapter": 5,
        },
    )


def citation(doc, **overrides):
    return ask.Citation(**{
        "author": doc.metadata["author"], "work": doc.metadata["work"],
        "locator": doc.metadata["locator"], "passage_id": doc.metadata["passage_id"],
        "chapter": 5, "section": None, "quote": "by whom they may afterwards be reimbursed",
        **overrides,
    })


class Chain:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.requests = []

    def invoke(self, request):
        self.requests.append(request)
        return next(self.responses)


def test_wire_schema_requires_explicit_nullable_source_numbers():
    schema = ask._ResponseSchema.model_json_schema()
    assert "Citations" in schema["required"]
    required = schema["$defs"]["_CitationSchema"]["required"]
    assert {"chapter", "section"} <= set(required)
    payload = citation(source()).model_dump()
    assert ask._CitationSchema(**payload).section is None
    for field in ("chapter", "section"):
        missing = {key: value for key, value in payload.items() if key != field}
        with pytest.raises(ValidationError, match=field):
            ask._CitationSchema(**missing)
    # Existing callers may still construct the public model with absent optional numbers.
    legacy = {key: value for key, value in payload.items() if key not in ("chapter", "section")}
    assert ask.Citation(**legacy).chapter is None


def test_answer_chain_uses_required_wire_schema_without_changing_return_contract(monkeypatch):
    captured = []

    class Model:
        def with_structured_output(self, schema, *, method):
            captured.append((schema, method))
            return lambda _: schema(Answer=ask.INSUFFICIENT_EVIDENCE_ANSWER, Citations=[])

    monkeypatch.setattr(ask, "init_chat_model", lambda _: Model())
    response, checks, calls = ask.answer_from_documents("Unanswered question?", [source()])
    assert captured == [(ask._ResponseSchema, "json_schema")]
    assert isinstance(response, ask.ResearchedResponse)
    assert response.model_dump() == {"Answer": ask.INSUFFICIENT_EVIDENCE_ANSWER, "Citations": []}
    assert checks == [] and calls == 1


def test_null_chapter_correction_receives_exact_labels_without_silent_repair():
    doc = source()
    bad = ask.ResearchedResponse(Answer="The vassals reimburse the lords.", Citations=[citation(doc, chapter=None)])
    good = ask.ResearchedResponse(Answer="The vassals reimburse the lords.", Citations=[citation(doc)])
    before = bad.model_dump()
    chain = Chain(bad, good)
    context = ask.assemble_context([doc])
    response, checks = ask.invoke_with_verification(chain, "Who reimburses whom?", context,
                                                   ask.build_verification_index([doc]))
    assert response is good and ask.citations_verified(response, checks)
    assert len(chain.requests) == 2
    assert chain.requests[0]["context"] == chain.requests[1]["context"] == context
    failures = json.loads(chain.requests[1]["question"].split("Failures: ", 1)[1])
    assert failures[0]["expected_source"]["chapter"] == 5
    assert failures[0]["expected_source"]["section"] is None
    assert failures[0]["received_source"]["chapter"] is None
    assert bad.model_dump() == before


def test_persistent_null_chapter_stops_after_one_correction_attempt():
    doc = source()
    bad = ask.ResearchedResponse(Answer="The vassals reimburse the lords.", Citations=[citation(doc, chapter=None)])
    chain = Chain(bad, bad)
    response, checks = ask.invoke_with_verification(chain, "Who reimburses whom?", ask.assemble_context([doc]),
                                                   ask.build_verification_index([doc]))
    assert len(chain.requests) == 2
    assert checks[0]["status"] == "source mismatch"
    assert response.Citations[0].chapter is None
    assert not ask.citations_verified(response, checks)


def test_uncited_content_cannot_pass_vacuous_verification():
    unsupported_claim = ask.ResearchedResponse(Answer="The lords reimburse the vassals.", Citations=[])
    chain = Chain(unsupported_claim, unsupported_claim)
    response, checks = ask.invoke_with_verification(chain, "Who reimburses whom?", ask.assemble_context([source()]),
                                                   ask.build_verification_index([source()]))
    assert len(chain.requests) == 2
    assert checks == [{"citation": None, "status": "missing citations"}]
    assert not ask.citations_verified(response, checks)
    assert "missing citations" in chain.requests[1]["question"]


def test_canonical_insufficient_evidence_answer_remains_a_legitimate_empty_response():
    refusal = ask.ResearchedResponse(Answer=ask.INSUFFICIENT_EVIDENCE_ANSWER, Citations=[])
    chain = Chain(refusal)
    response, checks = ask.invoke_with_verification(chain, "Unanswered?", "", {})
    assert len(chain.requests) == 1 and checks == []
    assert ask.citations_verified(response, checks)
    assert not ask.citations_verified(ask.ResearchedResponse(Answer="A substantive claim.", Citations=[]), [])


@pytest.mark.parametrize("checks", [None, {}, [], [{"status": "ok"}], [{"citation": None, "status": "ok"}]])
def test_malformed_or_missing_checks_fail_closed(checks):
    response = ask.ResearchedResponse(Answer="The vassals reimburse the lords.", Citations=[citation(source())])
    assert not ask.citations_verified(response, checks)


def test_checked_citation_must_match_actual_returned_citation():
    doc = source()
    response = ask.ResearchedResponse(Answer="The vassals reimburse the lords.", Citations=[citation(doc)])
    checked = citation(doc, quote="The lords pay the tax")
    assert not ask.citations_verified(response, [{"citation": checked, "status": "ok"}])
    checks = ask.verify_citations(ask.build_verification_index([doc]), response.Citations)
    assert ask.citations_verified(response, checks)
    assert not ask.citations_verified(response, checks + checks)
    assert not ask.citations_verified(response, [{"citation": response.Citations[0], "status": "quote not found"}])


@pytest.mark.parametrize("response", [
    None, {"Answer": "Not a response model"}, ask.ResearchedResponse(Answer="  "),
    ask.ResearchedResponse.model_construct(Answer=None, Citations=[]),
    ask.ResearchedResponse.model_construct(Answer="A claim.", Citations=None),
    ask.ResearchedResponse.model_construct(Answer="A claim.", Citations=[{}]),
])
def test_missing_or_blank_answers_fail_closed(response):
    assert not ask.citations_verified(response, [])


def test_unsupported_answer_cannot_also_claim_verified_citations():
    doc = source()
    response = ask.ResearchedResponse(Answer=ask.INSUFFICIENT_EVIDENCE_ANSWER, Citations=[citation(doc)])
    checks = ask.verify_citations(ask.build_verification_index([doc]), response.Citations)
    assert not ask.citations_verified(response, checks)


def test_missing_citation_diagnostic_serializes_through_ask_entrypoint(monkeypatch):
    response = ask.ResearchedResponse(Answer="Uncited content.", Citations=[])
    monkeypatch.setattr(ask, "retrieve", lambda *args, **kwargs: [source()])
    monkeypatch.setattr(ask, "answer_from_documents", lambda *args: (
        response, [{"citation": None, "status": "missing citations"}], 2))
    result = ask.answer_question("Who reimburses whom?")
    assert result["self_check"] == [{"passage_id": "", "quote": "", "status": "missing citations"}]
    assert result["citations"] == []


def test_grounding_prompt_preserves_roles_direction_conditions_and_speakers():
    # The observed tax answer reversed reimbursement despite a correct quotation.
    # This is a general prompt contract, not a claim that text matching proves semantics.
    for instruction in ("who acts", "who receives or owes what", "direction", "being paid",
                        "negation, conditions, exceptions", "quantifiers", "quotes,", "hypothetically"):
        assert instruction in ask.sys_message_input
    assert "lords" not in ask.sys_message_input and "vassals" not in ask.sys_message_input
