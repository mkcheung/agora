"""Offline tests for the two G7 Phase 7 scripts: the classifier check and the translation spot check.

No model is called. The classifier is a fake. The spot check runs the real translate node on the real
corpus, with ChatOpenAI replaced by a fake that echoes its source or makes a set mistake.
"""
import importlib
import re

import pytest
from langchain_core.messages import AIMessage

import reader
from scripts import classifier_check as cc
from scripts import translation_spot_check as tsc
from scripts.check_activation import declared_authors


# --- classifier check ---

def fake_classify(mistakes=()):
    rows = {message: (kind, expected, other) for message, kind, expected, other in cc.CHECKS}

    def classify(state):
        kind, expected, other = rows[state["question"]]
        d = {"is_philosophical": kind != "deny", "is_translation_job": kind == "read", "authors": [],
             "other_thinkers": [other] if other else [], "work_to_translate": [], "sections_to_translate": [],
             "reason": "fake"}
        if kind == "q":
            d["authors"] = sorted(expected)
        if kind == "read":
            d["work_to_translate"] = list(expected)
        if state["question"] in mistakes:
            if kind == "q":
                d["authors"] = ["John Stuart Mill"] if expected != {"John Stuart Mill"} else []
            elif kind == "read":
                d["work_to_translate"] = ["The Will to Believe, and Other Essays in Popular Philosophy"]
            elif kind == "none":
                d["other_thinkers"] = []
            else:
                d["is_philosophical"] = True
        return d
    return classify


@pytest.mark.usefixtures("require_epubs")
def test_expected_answers_name_real_authors_and_titles():
    authors, titles = declared_authors(), set(reader.prep_cache_for_translation())
    for message, kind, expected, _ in cc.CHECKS:
        if kind == "q":
            assert expected <= authors, message
        if kind == "read":
            assert set(expected) <= titles, message


def test_a_classifier_that_answers_as_expected_passes_every_row(capsys):
    results = cc.run(fake_classify())
    assert all(r["ok"] for r in results) and len(results) == len(cc.CHECKS)
    assert f"{len(cc.CHECKS)}/{len(cc.CHECKS)} ok" in capsys.readouterr().out


def test_each_kind_of_mistake_is_caught():
    mistakes = {"What does Harriet Taylor argue about women's suffrage?", "Read The Will to Believe",
                "What did James Mill think of government?", "What is the capital of Ghana?"}
    results = cc.run(fake_classify(mistakes))
    assert {r["message"] for r in results if not r["ok"]} == mistakes


# --- translation spot check ---

@pytest.fixture
def pq(monkeypatch):
    # philosophy_query builds a TavilySearch at import, which only checks the key is present.
    monkeypatch.setenv("TAVILY_API_KEY", "test-placeholder-not-a-key")
    return importlib.import_module("philosophy_query")


class FakeLLM:
    """Stands in for ChatOpenAI: picks a set section and echoes each batch, or alters it."""

    def __init__(self, section_id, translate_reply=None):
        self.section_id = section_id
        self.translate_reply = translate_reply or (lambda source: f"MODERN {source}")
        self.translation_calls = 0
        self.section_choices = 0

    def __call__(self, prompt_value):
        self.translation_calls += 1
        human = prompt_value.to_messages()[-1].content
        source = human.split("prose: \n\n ", 1)[1].rsplit(" \n Perform the translation.", 1)[0]
        return AIMessage(content=self.translate_reply(source))

    def with_structured_output(self, schema):
        def choose(_prompt_value):
            self.section_choices += 1
            return schema(status="matched", section_ids=[self.section_id], reason="", clarification="")
        return choose


class FakeApp:
    """The graph's translation route: a classifier answer for the row, then the real translate node."""

    def __init__(self, pq, title, sections):
        self.pq, self.title, self.sections = pq, title, list(sections)

    def invoke(self, graph_input):
        state = {"question": graph_input["question"], "is_translation_job": True,
                 "work_to_translate": [self.title], "sections_to_translate": self.sections}
        return {**state, **self.pq.translate(state)}


def spot(pq, monkeypatch, row, section_id=None, translate_reply=None, title=None):
    section, _ = tsc.expected_section(row[2], row[3])
    fake = FakeLLM(section_id or section.id, translate_reply)
    monkeypatch.setattr(pq, "ChatOpenAI", lambda **_: fake)
    # the classifier names the section as the row's request does: by its label
    return tsc.run_row(row, FakeApp(pq, title or row[2], sections=(row[3],))), fake


@pytest.mark.usefixtures("require_epubs")
def test_rows_resolve_to_one_section_under_the_limit_with_terms_to_check():
    planned = tsc.plan()
    assert len(planned) == len(tsc.ROWS)
    for p in planned:
        assert p["under_limit"] and p["terms"], p


def test_term_counts_normalise_spelling_and_number():
    text = ("Negroes and a negroe, coloured and colored men, a Mulatto, savages and a savage, people of colour "
            "and persons of\ncolor; darkly, savagery and a colour are not counted")
    assert tsc.term_counts(text) == {"negro": 2, "coloured": 2, "mulatto": 1, "savage": 2, "of colour": 2}


@pytest.mark.usefixtures("require_epubs")
@pytest.mark.parametrize("row", tsc.ROWS, ids=lambda row: str(row[0]))
def test_a_faithful_translation_passes_every_check(pq, monkeypatch, row):
    record, fake = spot(pq, monkeypatch, row)
    assert all(record["auto"].values()), record["auto"]
    assert record["chosen"][0]["labels"] == [row[3]]
    assert fake.translation_calls == len(reader.batch_paragraphs(tsc.expected_section(row[2], row[3])[1]))
    assert pq.select_sections is reader.select_sections  # the recorder is removed afterwards


@pytest.mark.usefixtures("require_epubs")
def test_a_replaced_period_term_is_flagged(pq, monkeypatch):
    row = tsc.ROWS[2]  # Walker, Article III
    record, _ = spot(pq, monkeypatch, row, translate_reply=lambda s: "MODERN " + re.sub(r"colou?red", "Black", s, flags=re.I))
    assert record["auto"] == {"translated": True, "work": True, "section": True, "terms kept": False}
    assert record["terms"]["coloured"]["translation"] == 0 < record["terms"]["coloured"]["source"]


@pytest.mark.usefixtures("require_epubs")
def test_row_4_leaves_its_adjectival_savage_unchecked(pq, monkeypatch):
    row = tsc.ROWS[3]  # Clarkson, Part I, Chapter 8: "more savage than the brutes"
    cruel, _ = spot(pq, monkeypatch, row, translate_reply=lambda s: "MODERN " + s.replace("savage", "cruel"))
    assert cruel["terms"]["savage"] == {"source": 1, "translation": 0} and cruel["not_checked"] == ["savage"]
    assert all(cruel["auto"].values())
    renamed, _ = spot(pq, monkeypatch, row, translate_reply=lambda s: "MODERN " + re.sub(r"Hottentots?", "Khoikhoi", s))
    assert not renamed["auto"]["terms kept"]


@pytest.mark.usefixtures("require_epubs")
def test_a_wrong_section_is_flagged(pq, monkeypatch):
    row = tsc.ROWS[2]  # Walker, Article III: the model chooses this section, and the fake picks the Preamble
    paragraphs = reader.place_notes(reader.load_work(row[2]))
    [preamble] = [s for s in reader.list_sections(paragraphs) if s.label == "Preamble"]
    record, fake = spot(pq, monkeypatch, row, section_id=preamble.id)
    assert record["auto"]["translated"] and not record["auto"]["section"] and fake.section_choices == 1
    assert record["chosen"][0]["labels"] == ["Preamble"]


@pytest.mark.usefixtures("require_epubs")
@pytest.mark.parametrize("row", [tsc.ROWS[1], tsc.ROWS[3]], ids=["2", "4"])
def test_rows_naming_a_chapter_are_settled_by_the_section_rules(pq, monkeypatch, row):
    """Douglass's Chapter 10 and Clarkson's Part I, Chapter 8 never reach the model's section choice,
    so a wrong choice it would make cannot be sent."""
    record, fake = spot(pq, monkeypatch, row, section_id="s1")
    assert all(record["auto"].values()) and fake.section_choices == 0
    assert [p["section_choice"] for p in tsc.plan([row])] == [False]


@pytest.mark.usefixtures("require_epubs")
def test_a_title_outside_the_corpus_is_recorded_not_raised(pq, monkeypatch):
    from translation_requests import resolve_work_title

    row = tsc.ROWS[2]
    unknown = "Appeal to the Christian Women of the South"  # Angelina Grimké's, which the prompt says cannot be read
    record, fake = spot(pq, monkeypatch, row, title=unknown)
    assert record["kind"] == "message" and record["text"] == resolve_work_title(unknown).message
    assert not any(record["auto"].values()) and fake.translation_calls == 0 and "error" not in record


@pytest.mark.usefixtures("require_epubs")
def test_plan_mode_prints_the_estimate_and_stops(capsys):
    assert tsc.main(["--plan"]) == 0
    assert "translation estimate, all rows" in capsys.readouterr().out


@pytest.mark.usefixtures("require_epubs")
def test_only_plans_one_row(capsys):
    assert tsc.main(["--plan", "--only", "4"]) == 0
    out = capsys.readouterr().out
    rows = [line for line in out.splitlines() if line[:2] in {"1 ", "2 ", "3 ", "4 "}]
    assert len(rows) == 1 and rows[0].startswith("4 s10")
    assert "translation estimate, row 4:" in out and "1 classifier call, 0 section choices by the model)" in out


@pytest.mark.usefixtures("require_epubs")
def test_plan_counts_the_models_section_choices_and_possible_corrections(capsys):
    planned = {p["row"]: p for p in tsc.plan()}
    assert [planned[r]["section_choice"] for r in (1, 2, 3, 4)] == [True, False, True, False]
    assert [planned[r]["strength_batches"] for r in (1, 2, 3, 4)] == [1, 0, 0, 0]  # Rousseau's "universally"
    assert tsc.main(["--plan"]) == 0
    assert ("4 classifier calls, 2 section choices by the model, and up to 1 more translation call "
            "if the quantifier check asks for a correction)") in capsys.readouterr().out


@pytest.mark.usefixtures("require_epubs")
def test_plan_stops_when_the_section_rules_settle_a_row_on_another_section(monkeypatch, capsys):
    """A request the rules settle never reaches the model, so --plan checks the section they give."""
    assert all(p["rules_ok"] for p in tsc.plan())
    num, request, title, label = next(row for row in tsc.ROWS if row[0] == 2)
    wrong = (num, request.replace("chapter 10", "chapter 9"), title, label)
    assert [p["rules_ok"] for p in tsc.plan([wrong])] == [False]
    monkeypatch.setattr(tsc, "ROWS", [wrong])
    assert tsc.main(["--plan"]) == 1
    out = capsys.readouterr().out
    assert "section rules give" in out and "stop:" in out
