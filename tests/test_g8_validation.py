"""Free checks for integrity safeguards and the paid-check plumbing."""
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

from scripts import classifier_check as cc
from scripts import g8_provision_check as pc
from scripts import replay_retrieval as replay
from scripts import translation_spot_check as spot


@pytest.mark.usefixtures('require_epubs')
def test_g8_sampling_denies_institutions_and_all_joint_or_disputed_papers():
    from integrity.builder.corpus import load_corpus
    from integrity.builder.eligibility import evaluate
    from integrity.common.settings import load_settings
    settings = load_settings()
    corpus = load_corpus(settings)
    verdicts = evaluate(corpus.paragraphs, settings)
    denied = [v for v in verdicts if v.paragraph.work_id == 'pg1404:main'
              and re.search(r'^Federalist No\. (1[89]|20|49|5[0-8]|6[23]) ', v.paragraph.locator)]
    assert len(denied) == 214 and not any(v.eligible for v in denied)
    assert not any(v.eligible for v in verdicts if v.paragraph.work_id in ('pg5:main','pg2:main'))
    assert len({v.paragraph.author for v in verdicts if v.eligible}) == settings.build.default_count == 33


def test_exactly_twelve_g8_classifier_rows_without_unnecessary_web_routes():
    assert len(cc.G8_CHECKS) == 12
    for message, kind, expected, other in cc.G8_CHECKS:
        if message.startswith(('What does the', 'Article I', 'What did Lincoln')):
            assert kind == 'q' and other is None
    assert cc.G8_CHECKS[-1][2] == []


def test_a_false_external_thinker_cannot_pass_the_no_web_check():
    def classify(state):
        return {'is_philosophical': True, 'is_translation_job': False,
                'authors':['First Federal Congress'], 'other_thinkers':['Congress'],
                'work_to_translate':[], 'sections_to_translate':[], 'reason':'test'}
    assert not cc.run(classify, cc.G8_CHECKS[:1], require_no_external=True)[0]['ok']


@pytest.mark.usefixtures('require_epubs')
def test_two_samples_have_the_complete_legal_force_and_exceptions():
    samples = spot.g8_samples()
    assert len(samples) == 2
    assert 'shall not be infringed' in samples[0].page_content
    for phrase in ('Terre Bonne', 'New Orleans', 'Berkeley', 'Princess Anne', 'left precisely as if this proclamation were not issued'):
        assert phrase in samples[1].page_content
    assert spot.g8_spot_check(True, None) == 0


def test_replay_probes_each_pair_and_selects_garnet_by_work_id(monkeypatch):
    import ingest
    import parsers
    rows = [('pg1404:main','Alexander Hamilton'), ('pg1404:main','James Madison'), ('pg1404:main','John Jay'),
            ('pg16516:main','David Walker'), ('pg16516:garnet_address','Henry Highland Garnet')]
    docs = [Document(page_content='body',metadata={'work_id':w,'source_id':w.split(':')[0],'author':a}) for w,a in rows]
    monkeypatch.setattr(ingest,'WORKS',[{'file':sid+'-images-3.epub','profile':'fake'} for sid in ('pg1404','pg16516')])
    monkeypatch.setattr(parsers,'parse_epub',lambda path,profile:[d for d in docs if Path(path).name.startswith(d.metadata['source_id']+'-')])
    monkeypatch.setattr(ingest,'QUESTIONS',{w:w for w,a in rows})
    calls=[]
    class Store:
        embeddings=SimpleNamespace(embed_query=lambda question:question)
        def similarity_search_by_vector_with_score(self, vector, **kwargs):
            calls.append((vector,kwargs))
            return [(d,1) for d in docs if d.metadata['work_id']==vector and d.metadata['author']==kwargs['filter']['author']]
    monkeypatch.setattr(replay,'get_vectorstore',lambda namespace:Store())
    selected={'pg1404:main','pg16516:garnet_address'}
    probes=replay.author_probes('stage',{'pg1404','pg16516'},selected)
    assert len(probes)==4 and all(p['own_work'] == 1 and not p['other_authors'] for p in probes)
    assert not any(kw['filter']['author']=='David Walker' for _,kw in calls)
    with pytest.raises(ValueError,match='work probes missing'):
        replay.author_probes('stage',{'pg1404','pg16516'},selected|{'pg5:main'})


def test_provision_check_makes_only_five_embeddings_and_uses_author_filters(tmp_path):
    calls=[]
    class Store:
        embeddings=SimpleNamespace(embed_query=lambda question:question)
        def similarity_search_by_vector_with_score(self, vector, **kwargs):
            calls.append(kwargs)
            row=next(row for row in pc.CHECKS if row[0]==vector)
            _,author,work,division,unit=row
            return [(Document(page_content='source',metadata={'author':author,'work_id':work,'division':division,'part':unit}),1)]
    assert all(r['ok'] for r in pc.check('stage',Store(),tmp_path/'output.json'))
    assert len(calls)==5 and all(c['namespace']=='stage' and c['filter'] for c in calls)
