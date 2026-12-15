"""Final G9 catalogue contracts and the real named-chapter scope sweep."""
import ast
import subprocess
from pathlib import Path

import pytest

import reader
from parsers import G9_AUTHORS, G9_TITLES

ROOT=Path(__file__).resolve().parents[1]

def test_every_final_g9_title_is_safe_unique_and_not_another_work():
    catalogue=reader.prep_cache_for_translation()
    assert len(catalogue)==95 and len(G9_TITLES)==29
    assert len(set(G9_TITLES.values()))==29
    for title in G9_TITLES.values():
        assert title in catalogue and title.isascii() and len(title.split())>=2
        assert not any(token in title for token in (': ',' (','[',"'s"))
        assert 'from' not in title.casefold().split()
        for other in catalogue:
            if title!=other:
                assert title.casefold() not in other.casefold()
                assert other.casefold() not in title.casefold()

def test_g9_labels_add_exactly_twenty_seven_safe_distinct_author_values():
    before=ast.parse(subprocess.check_output(['git','show','b4bf2f2:philosophy_query.py'],cwd=ROOT,text=True))
    old=next(n.value.slice.elts for n in before.body if isinstance(n,ast.Assign)
             and any(isinstance(t,ast.Name) and t.id=='Author' for t in n.targets))
    old={n.value for n in old};new=set(G9_AUTHORS.values())-old
    assert len(new)==27 and set(G9_AUTHORS.values())&old=={'John Jay'}
    for label in new:
        assert not any(token in label for token in ('"',"'",'(',')',': ',';'))
        assert all(label not in other and other not in label for other in old|new if other!=label)

@pytest.mark.parametrize('phrase',G9_TITLES.values())
def test_each_g9_title_as_a_phrase_keeps_an_existing_named_chapter(monkeypatch,phrase):
    import chapter_evidence
    import retrieval
    class Fetched(Exception):pass
    def get_store(*args,**kwargs):raise Fetched
    monkeypatch.setattr(retrieval,'get_vectorstore',get_store)
    with pytest.raises(Fetched):
        chapter_evidence.retrieve_named_chapter(
            f'What does Hobbes say about {phrase.lower()} in Chapter 7 of Leviathan?','Thomas Hobbes')
