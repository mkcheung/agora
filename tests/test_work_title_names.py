"""The classifier is asked for an exact title, but sometimes returns a listed short name or a whole list line.

Both must reach the work the prompt listed, and nothing else may. Offline: no model, embedding or vector call.
"""
from pathlib import Path

import pytest
from langchain_core.documents import Document

import reader
import translation_requests as requests
from translation_requests import resolve_work_title

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.usefixtures("require_epubs")


def listed_lines():
    """The prompt's readable-works lines, as the classifier sees them: "Author: Title (other names)"."""
    prompt = (ROOT / "system_prompts" / "classify_request.md").read_text(encoding="utf-8")
    lines = prompt.split("Only these works can be read.", 1)[1].splitlines()
    found = []
    for line in lines[2:]:
        line = line.strip()
        if not line.startswith("- "):
            break
        found.append(line[2:])
    return found


@pytest.fixture(scope="module")
def catalog():
    return reader.prep_cache_for_translation()


def test_every_list_line_copied_whole_resolves_to_its_work(catalog):
    lines = listed_lines()
    assert len(lines) == len(catalog)
    for line in lines:
        expected = line.split(": ", 1)[1].split(" (", 1)[0]
        assert resolve_work_title(line, catalog).title == expected, line


def test_every_listed_short_name_resolves_to_its_work(catalog):
    assert requests._SHORT_NAMES
    for title, names in requests._SHORT_NAMES.items():
        author = {d.metadata["author"] for d in catalog[title]}.pop()
        for name in names:
            for asked in (name, f"{author}: {name}", f"{author.split()[-1]}: {name}"):
                assert resolve_work_title(asked, catalog).title == title, asked


@pytest.mark.parametrize("asked", [
    "John Locke: Areopagitica (A Speech for the Liberty of Unlicensed Printing)",  # the wrong author's line
    "Persian Letters (Montesquieu)",  # not in the corpus
    "Appeal", "Walker: Appeal",  # one word is no work's name
    "Thomas Hobbes: Leviathan (Hobbes) (Locke)",  # only a final parenthetical is dropped, once
    "(Leviathan)", "", "   ", None, 7,
])
def test_other_names_and_arbitrary_text_still_cannot_open_a_work(catalog, asked):
    result = resolve_work_title(asked, catalog)
    assert result.title is None and result.message


def test_a_dropped_parenthetical_may_not_name_another_volume(catalog):
    volume_one = next(t for t in catalog if "Volume 1" in t and "Humane Understanding" in t)
    volume_two = next(t for t in catalog if "Volume 2" in t and "Humane Understanding" in t)
    assert resolve_work_title("Locke's Essay", catalog).title == volume_one
    assert resolve_work_title("Locke's Essay (An Essay Concerning Human Understanding)", catalog).title == volume_one
    assert resolve_work_title("Locke's Essay (Books 3 and 4)", catalog).title is None
    assert resolve_work_title(f"John Locke: {volume_two} (Books 3 and 4 of Locke's Essay)", catalog).title == volume_two


@pytest.mark.parametrize("asked", ["a" + " " * 200_000, " " * 200_000 + "x", "x (" + " " * 200_000, "(" * 100_000, "x (" * 50_000])
def test_a_long_input_is_refused_quickly(catalog, asked):
    import time
    started = time.perf_counter()
    assert resolve_work_title(asked, catalog).title is None
    assert time.perf_counter() - started < 1.0


def _documents(author):
    return [Document(page_content="x", metadata={"author": author})]


def test_a_name_that_two_works_share_opens_neither(monkeypatch):
    monkeypatch.setattr(requests, "_SHORT_NAMES", {"First Work": ("The Shared Name",), "Second Work": ("The Shared Name",)})
    catalog = {"First Work": _documents("Ann Author"), "Second Work": _documents("Bo Writer")}
    assert resolve_work_title("The Shared Name", catalog).title is None
    assert resolve_work_title("Ann Author: The Shared Name", catalog).title == "First Work"


def test_a_parenthetical_is_dropped_only_when_the_text_does_not_resolve_with_it():
    catalog = {"A Title (Part One)": _documents("Ann Author"), "A Title": _documents("Bo Writer")}
    assert resolve_work_title("A Title (Part One)", catalog).title == "A Title (Part One)"
    assert resolve_work_title("A Title (the second one)", catalog).title == "A Title"
