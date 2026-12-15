"""Integration tests on the real corpus (skipped when the EPUBs are absent). Tests may import the
main program's modules; module code may not."""

import re
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not any(ROOT.glob("*.epub")), reason="EPUBs not present")


@pytest.fixture(scope="module")
def real():
    from integrity.builder import eligibility as E
    from integrity.builder.corpus import load_corpus
    from integrity.common.settings import load_settings

    s = load_settings()
    c = load_corpus(s)
    return s, c, E.evaluate(c.paragraphs, s)


def test_rebuild_equals_parser_block_text_for_every_paragraph(real):
    import ingest
    from parsers import parse_epub

    _s, corpus, _v = real
    parsed = {}
    for w in ingest.WORKS:
        for d in parse_epub(ROOT / w["file"], w["profile"], {"file": w["file"]}):
            parsed[d.metadata["block_id"]] = (d.page_content, d.metadata["content_type"])
    assert len(parsed) == len(corpus.paragraphs)
    multi = [p for p in corpus.paragraphs if len(p.chunks) > 1]
    assert len(multi) > 300
    bad = [p.block_id for p in corpus.paragraphs if parsed[p.block_id][1] != "table" and p.text != parsed[p.block_id][0]]
    uncertain = [p for p in corpus.paragraphs if p.content_type != "table" and p.rebuild_uncertain]
    # G7: where a long verse or note block splits at a line break with no chunk overlap, the rebuild
    # cannot know the separator and joins with a space. Such blocks are never card anchors (verse and
    # notes are not eligible); pin them so that a new one is reviewed: three long poems quoted in
    # Fuller's Appendix (B, C, D) and Clarkson's note 76.
    seams = {p.block_id for p in uncertain if p.content_type in {"verse", "note"}
             and p.text.split() == parsed[p.block_id][0].split()}
    assert set(bad) == seams == {p.block_id for p in uncertain} and len(seams) == 4


def test_counts_and_every_stratum_matches_something_real(real, capsys):
    from integrity.builder import strata as ST

    s, corpus, verdicts = real
    assert len(corpus.paragraphs) == 26236
    rules = ST.author_strata(s, corpus.paragraphs)
    el = Counter()
    for v in verdicts:
        n = ST.assign(v.paragraph, rules[v.paragraph.author])
        if n and v.eligible:
            el[n] += 1
    card_authors = {v.paragraph.author for v in verdicts if v.eligible}
    names = [r.name for author, rs in rules.items() if author in card_authors for r in rs]
    assert all(el[n] > 0 for n in names), {n: el[n] for n in names}
    per_author = Counter(v.paragraph.author for v in verdicts if v.eligible)
    with capsys.disabled():
        print("\neligible per author:", dict(per_author))


def test_each_denylist_entry_hits_real_paragraphs(real):
    s, _c, verdicts = real
    hits = {}
    for i, e in enumerate(s.eligibility.denylist):
        hits[i] = [v.paragraph.locator for v in verdicts
                   if v.paragraph.work_id == (e.work_id or v.paragraph.work_id) and re.search(e.locator_regex, v.paragraph.locator)]
    assert hits and all(hits[i] for i in hits), hits
    assert len(hits[0]) == 4  # section 233, 237 (two paragraphs) and 238


def test_g7_rules_on_the_real_corpus(real):
    """Every [authors] entry names a corpus author; G7 denylist entries hit exactly the intended paragraphs;
    voice blocks are never eligible."""
    s, corpus, verdicts = real
    assert set(s.authors) <= set(corpus.authors()), set(s.authors) - set(corpus.authors())
    counts = {e.locator_regex: sum(1 for v in verdicts if v.paragraph.work_id == e.work_id
                                   and re.search(e.locator_regex, v.paragraph.locator))
              for e in s.eligibility.denylist if e.work_id in ("pg10611:main", "pg71:main")}
    assert sorted(counts.values()) == [1, 7, 13], counts
    voiced = [v for v in verdicts if v.paragraph.meta.get("voice")]
    assert len(voiced) == 620 and not any(v.eligible for v in voiced)
    assert sum(1 for v in voiced if v.reasons == ["EL-voice"]) == 3  # Equiano's two documents, one Fuller extract


def test_v2_drafter_prompts_date_every_corpus_author(real):
    """The later-writer rule needs every author: a full name where two authors share a surname."""
    from integrity.builder.drafter import DRAFTER_PROMPTS, prompt_for

    _s, corpus, _v = real
    authors = {v.paragraph.author for v in _v if v.eligible}
    surnames = Counter(author.split()[-1] for author in authors)
    for kind in DRAFTER_PROMPTS:
        dates = prompt_for(kind).text.split("came later (", 1)[1].split(")", 1)[0]
        entries = {entry.strip().rsplit(" ", 1)[0] for entry in dates.split(";")}
        for author in authors:
            surname = author.split()[-1]
            allowed = {author} if surnames[surname] > 1 else {author, surname}
            assert allowed & entries, (kind, author)
        assert len(entries) == len(authors), (kind, sorted(entries))


def test_known_good_and_bad_paragraphs(real):
    _s, _c, verdicts = real
    by_loc = {(v.paragraph.work_id, v.paragraph.locator.split(" (")[0]): v for v in verdicts}
    ok = by_loc.get(("pg7370:main", "Book II, Chapter 5, §27, paragraph 3"))
    if ok is not None:
        assert ok.eligible
    barclay = by_loc[("pg7370:main", "Book II, Chapter 19, §233, paragraph 30")]
    assert "EL-deny" in barclay.reasons and "EL-introducer" in barclay.reasons
    hooker = by_loc[("pg7370:main", "Book II, Chapter 2, §5, paragraph 4")]
    assert "EL-introducer" in hooker.reasons
    price = next(v for v in verdicts if v.paragraph.work_id == "pg15679:reflections" and v.paragraph.paragraph == 116)
    assert "EL-quote-led" in price.reasons


def test_fixed_seed_dry_run_is_reproducible_on_the_real_corpus(real):
    from integrity.builder import sampler

    s, corpus, verdicts = real
    from integrity.builder import eligibility as E

    el = E.eligible_paragraphs(verdicts)
    authors = {p.author for p in el}
    count = max(24, len(authors))
    a = sampler.plan_slots(el, s, count=count, seed=7)
    b = sampler.plan_slots(el, s, count=count, seed=7)
    assert [(x.slot, x.planned.block_id) for x in a] == [(x.slot, x.planned.block_id) for x in b]
    assert len(a) == count and {x.author for x in a} == authors


def test_real_bad_examples_are_flagged_or_excluded(real):
    from integrity.builder.attribution import cue_phrases, rebuttal_next

    _s, _c, verdicts = real
    mill = next(v for v in verdicts if v.paragraph.work_id == "pg34901:main"
                and v.paragraph.locator.startswith("Chapter 2, paragraph 5 "))
    assert mill.eligible and len(mill.paragraph.chunks) == 2  # the unmarked objection cannot be excluded by code
    assert rebuttal_next(mill.paragraph.context_after)  # ...but SF4 fires
    bell = [v for v in verdicts if v.paragraph.work_id == "pg3207:main" and "Bellarmine" in v.paragraph.text
            and "Chapter 42" in v.paragraph.locator]
    assert bell
    assert any(v.eligible for v in bell)
    for v in bell:  # every eligible Bellarmine paragraph carries the name cue
        if v.eligible:
            assert any("Bellarmine" in c for c in cue_phrases(v.paragraph.text, "Thomas Hobbes"))
    foole = next(v for v in verdicts if v.paragraph.work_id == "pg3207:main" and "The Foole hath sayd" in v.paragraph.text)
    assert "Foole" in cue_phrases(foole.paragraph.text, "Thomas Hobbes")
