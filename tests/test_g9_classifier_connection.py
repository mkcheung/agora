"""Exercise the real classifier chain and routing edges with deliberately wrong provider results, offline."""
from copy import deepcopy
import importlib
import socket

import pytest
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda


@pytest.fixture
def classifier_module(monkeypatch):
    def blocked(*args,**kwargs):raise AssertionError('Classifier connection tests must be offline')
    monkeypatch.setattr(socket.socket,'connect',blocked)
    monkeypatch.setattr(socket,'create_connection',blocked)
    monkeypatch.setenv('TAVILY_API_KEY','offline-test-placeholder')
    return importlib.import_module('philosophy_query')


@pytest.mark.parametrize('question,raw_authors,raw_external,expected_authors,expected_external',[
    ("What does Cato's Letters say about liberty?",[],[],set(),["Cato's Letters"]),
    ('How did Webster answer Brutus?',['Noah Webster','Pelatiah Webster'],['Brutus'],
     {'Noah Webster','Pelatiah Webster'},[]),
    ('Did Hamilton write the Caesar letters?',['New York Caesar'],['Alexander Hamilton'],
     {'New York Caesar','Alexander Hamilton'},[]),
])
def test_actual_classifier_connection_repairs_provider_routes_and_selects_intended_edges(
    monkeypatch,classifier_module,question,raw_authors,raw_external,expected_authors,expected_external
):
    pq=classifier_module
    raw={'reason':'Original provider topic','is_philosophical':True,'is_translation_job':False,
         'work_to_translate':[],'sections_to_translate':[],'authors':raw_authors,'other_thinkers':raw_external}
    original=deepcopy(raw)
    models=[]
    class OfflineChat:
        def __init__(self,**kwargs):models.append(kwargs)
        def with_structured_output(self,schema):return RunnableLambda(lambda messages:schema(**raw))
    monkeypatch.setattr(pq,'ChatOpenAI',OfflineChat)
    result=pq.classify({'question':question})
    assert models==[{'model':'gpt-5.4-mini'}]
    assert set(result['authors'])==expected_authors and result['other_thinkers']==expected_external
    assert raw==original and result['retries']==0
    state={'question':question,**result}
    edge=pq.answer_question_translate_or_dismiss(state)
    if expected_authors:
        assert {send.node for send in edge}=={'retrieve_author'}
        assert {send.arg['author'] for send in edge}==expected_authors
    else:assert edge=='retrieve_node'
    graded={**state,'relevant_documents':[Document(page_content='Evidence') for _ in range(3)]}
    assert pq.decide_to_generate(graded)==('web_search' if expected_external else 'generate')


def test_classifier_connection_preserves_scope_denial(monkeypatch,classifier_module):
    pq=classifier_module
    class OfflineChat:
        def __init__(self,**kwargs):pass
        def with_structured_output(self,schema):
            return RunnableLambda(lambda messages:schema(reason='A coding task',is_philosophical=False,
                is_translation_job=False,work_to_translate=[],sections_to_translate=[],authors=[],other_thinkers=[]))
    monkeypatch.setattr(pq,'ChatOpenAI',OfflineChat)
    result=pq.classify({'question':"Write Python code about Cato's Letters"})
    assert result['is_philosophical'] is False and result['other_thinkers']==[]
    assert pq.answer_question_translate_or_dismiss(result)=='deny'
