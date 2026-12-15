"""Free checks for G9 integrity exclusions and the one-shot validation scripts."""
import sys
from collections import Counter
from types import SimpleNamespace

import pytest

from scripts import classifier_check as cc
from scripts import translation_spot_check as spot

DENIED_WORK_COUNTS = {
    'pg31891:maryland_landholder': 4,
    'pg31891:cato': 49,
    'pg31891:caesar': 7,
    'pg47110:federal_farmer': 71,
}
ATTRIBUTED_WORKS = {
    'pg31891:cassius', 'pg31891:agrippa', 'pg31891:landholder',
    'pg31891:caution', 'pg31891:plain_dealer', 'pg47110:plebeian',
}
CARD_AUTHORS = (
    'Mercy Otis Warren', 'Luther Martin', 'George Mason', 'Elbridge Gerry',
    'Abraham Yates Jr.', 'James Winthrop', 'Melancton Smith', 'James Iredell',
    'John Dickinson', 'Alexander Contee Hanson', 'Noah Webster', 'Tench Coxe',
    'Pelatiah Webster', 'Roger Sherman', 'Edmund Randolph', 'David Ramsay',
    'James Wilson', 'Oliver Ellsworth', 'James Sullivan',
)


@pytest.fixture(scope='module')
def g9_corpus(require_epubs):
    from ingest import prepare_records
    from integrity.builder.corpus import Corpus, build_paragraphs
    from integrity.builder.eligibility import evaluate
    from integrity.common.settings import load_settings

    settings = load_settings()
    chunks, _, report = prepare_records()
    corpus = Corpus(build_paragraphs(chunks, report, settings.build.context_chars), report, report['corpus_version'])
    metadata = {d.metadata['block_id']: d.metadata for d in chunks}
    return settings, corpus, evaluate(corpus.paragraphs, settings), metadata


def test_g9_denials_pin_all_disputed_or_unknown_blocks_nonvacuously(g9_corpus):
    settings, _, verdicts, metadata = g9_corpus
    for work_id, expected in DENIED_WORK_COUNTS.items():
        selected = [v for v in verdicts if v.paragraph.work_id == work_id]
        assert len(selected) == expected, work_id
        assert all(not v.eligible and 'EL-deny' in v.reasons for v in selected)
        assert any(e.work_id == work_id and e.locator_regex == '^' for e in settings.eligibility.denylist)
    disputed = {bid for bid, m in metadata.items() if m['source_id'] in ('pg31891', 'pg47110')
                and m.get('authorship') in ('disputed', 'unknown')}
    denied = {v.paragraph.block_id for v in verdicts if v.paragraph.work_id in DENIED_WORK_COUNTS}
    assert disputed and disputed == denied
    assert not any(v.eligible and metadata[v.paragraph.block_id].get('authorship') in ('disputed', 'unknown')
                   for v in verdicts)


def test_g9_probable_attributions_remain_eligible(g9_corpus):
    settings, _, verdicts, metadata = g9_corpus
    attributed = {v.paragraph.work_id for v in verdicts if v.eligible
                  and metadata[v.paragraph.block_id].get('authorship') == 'attributed'}
    assert attributed == ATTRIBUTED_WORKS
    assert len({v.paragraph.author for v in verdicts if v.eligible}) == settings.build.default_count == 56


def test_nineteen_card_dry_run_has_exact_author_quotas_and_pen_names(g9_corpus):
    from integrity.builder.build import run_build
    from integrity.common.settings import load_settings

    _, corpus, _, _ = g9_corpus
    weights = dict.fromkeys(CARD_AUTHORS, 1)
    settings = load_settings({'sampling': {'author_weights': weights}})
    preview = run_build(settings, count=19, false_premise=0, authors=list(CARD_AUTHORS),
                        seed=9, dry_run=True, corpus=corpus)
    assert len(preview.plan) == len({row['slot'] for row in preview.plan}) == 19
    assert Counter(row['author'] for row in preview.plan) == weights
    for row, prompt in zip(preview.plan, preview.prompts, strict=True):
        pen = {'James Winthrop': 'Agrippa', 'James Sullivan': 'Cassius',
               'Oliver Ellsworth': 'Landholder', 'Melancton Smith': 'Plebeian'}.get(row['author'])
        if pen:
            assert f'It names the author as {pen}.' in prompt['system']


def test_g9_modernization_plan_retains_distinct_speaker_and_attribution_inputs(g9_corpus):
    from reader import batch_paragraphs, translation_source

    samples = spot.g9_samples()
    assert len(samples) == 2
    source = ['\n\n'.join(translation_source(batch) for batch in batch_paragraphs(s['documents']))
              for s in samples]
    assert '[Source quotation in James Iredell' in source[0]
    assert '[Attribution:' in source[1] and 'disputed' in source[1].casefold()
    assert spot.g9_spot_check(True, None) == 0


def test_g9_flag_runs_only_the_twelve_authorized_classifier_rows(monkeypatch):
    calls = []
    def classify(state):
        calls.append(state['question'])
        message, kind, expected, other = next(row for row in cc.G9_CHECKS if row[0] == state['question'])
        return {'is_philosophical': True, 'is_translation_job': kind == 'read',
                'authors': sorted(expected) if kind == 'q' else [],
                'other_thinkers': [other] if other else [],
                'work_to_translate': expected if kind == 'read' else [],
                'sections_to_translate': [], 'reason': 'offline check'}
    monkeypatch.setitem(sys.modules, 'philosophy_query', SimpleNamespace(classify=classify))
    assert cc.main(['--g9']) == 0
    assert len(calls) == 12 and calls == [row[0] for row in cc.G9_CHECKS]
    assert len(cc.G8_CHECKS) == 12


def test_g9_group_and_webster_rows_reject_extra_routes():
    rows = [row for row in cc.G9_CHECKS if row[0] in (
        'How did Webster answer Brutus?', 'What did the Anti-Federalists fear about the Senate?')]
    def classify(state):
        webster = state['question'].startswith('How did Webster')
        return {'is_philosophical': True, 'is_translation_job': False,
                'authors': ['Noah Webster', 'Pelatiah Webster'] if webster else ['James Madison'],
                'other_thinkers': ['Brutus'] if webster else [],
                'work_to_translate': [], 'sections_to_translate': [], 'reason': 'wrong route'}
    assert not any(row['ok'] for row in cc.run(classify, rows, require_no_external=True))


def test_g9_translation_plan_flag_does_not_enter_the_older_app_route(monkeypatch):
    called = []
    monkeypatch.setattr(spot, 'g9_spot_check', lambda plan, out: called.append((plan, out)) or 0)
    monkeypatch.setattr(spot, 'plan', lambda *args: pytest.fail('entered the older paid app spot check'))
    assert spot.main(['--g9', '--plan']) == 0
    assert called == [(True, None)]


def test_g9_label_detection_keeps_attribution_and_quoted_opponents_distinct():
    source = ('[Source: James Iredell; Objection III]\n\n'
              '[Source quotation in James Iredell\'s text: Objection III, paragraph 1]\n'
              'An objection.\n\n[Attribution: authorship disputed]\n'
              '[Note by James Iredell: note 1]\nThe author replies.')
    assert len(spot._source_label_lines(source)) == 4
