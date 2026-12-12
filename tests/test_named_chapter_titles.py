"""F0-3 (CORPUS_G7_PLAN.md): another author's title used as an ordinary phrase. No model or network.

A spy stands in for the vector store: a question that passes every check of retrieve_named_chapter
reaches it and is reported as "fetched"; any other question gets None, the ordinary search.
"""
import pytest

import chapter_evidence
import retrieval

pytestmark = pytest.mark.usefixtures("require_epubs")


class Reached(Exception):
    """The question passed every check and asked the index for the chapter."""


@pytest.fixture(autouse=True)
def spy(monkeypatch):
    def fetch_attempted(*args, **kwargs):
        raise Reached
    monkeypatch.setattr(retrieval, "get_vectorstore", fetch_attempted)


def fetches(question, author="Thomas Hobbes"):
    try:
        return chapter_evidence.retrieve_named_chapter(question, author)
    except Reached:
        return "fetched"


@pytest.mark.parametrize("question", [
    "What does Hobbes argue in Chapter 13 of Leviathan?",
    "What does Hobbes say about the social contract in Chapter 13 of Leviathan?",
])
def test_a_title_used_as_a_phrase_no_longer_blocks_the_named_chapter(question):
    assert fetches(question) == "fetched"


@pytest.mark.parametrize("question", [
    "What does Hobbes say in Chapter 1 of The Social Contract?",
    "What does Hobbes say about the social contract in Chapter 13?",
    "Compare Chapter 13 of Leviathan with The Social Contract",
    "What does Hobbes say in Chapter 13 of Leviathan about Rousseau's Social Contract?",
    "What does Hobbes say in Chapter 13 of Leviathan and in The Social Contract?",
])
def test_another_work_named_as_a_source_still_keeps_the_ordinary_search(question):
    assert fetches(question) is None


@pytest.mark.parametrize("question, author", [
    ("Does Rousseau answer Leviathan chapter 13 in The Social Contract?", "Jean-Jacques Rousseau"),
    ("Does Leviathan chapter 13 anticipate The Social Contract?", "Jean-Jacques Rousseau"),
    ("Does Locke rebut Leviathan chapter 13 in the Second Treatise of Government?", "John Locke"),
    ("Does Leviathan (chapter 1) contradict Utilitarianism?", "John Stuart Mill"),
    ("Is The Subjection of Women, chapter 1, indebted to A Vindication of the Rights of Woman?", "Mary Wollstonecraft"),
    ("What does Hobbes say in chapter 13 of Leviathan and chapter 2 of The Social Contract?", "Thomas Hobbes"),
])
def test_a_chapter_number_that_belongs_to_another_title_keeps_the_ordinary_search(question, author):
    """Other titles are read as phrases only when every chapter reference is '<chapter> of <the author's work>'."""
    assert fetches(question, author) is None


@pytest.mark.parametrize("question, author", [
    ("In chapter 13 of the Second Treatise of Government, does Locke answer Leviathan?", "John Locke"),
    ("What does Hobbes say about the social contract in Chapter 13 of Hobbes's Leviathan?", "Thomas Hobbes"),
    ("What does Montesquieu say about the social contract in Book XI, Chapter 6 of The Spirit of Laws?",
     "Charles Louis de Secondat, Baron de Montesquieu"),
])
def test_a_chapter_of_the_authors_own_work_is_fetched_beside_another_title(question, author):
    assert fetches(question, author) == "fetched"
