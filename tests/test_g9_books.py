"""G9 Ford source selection and additive-preservation contracts; no provider calls."""
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from bs4 import BeautifulSoup
from ebooklib import epub
import pytest

import ingest
import parsers
import reader
from chunking import chunk_paragraphs
from embedding_input import embedding_hash
from scripts.corpus_snapshot import record_hashes

ROOT = Path(__file__).resolve().parents[1]
SPECS = (("pg31891", "ford_essays"), ("pg47110", "ford_pamphlets"))
EXPECTED_BLOCKS = {'pg31891:agrippa': 102,
 'pg31891:caesar': 7,
 'pg31891:cassius': 151,
 'pg31891:cato': 49,
 'pg31891:caution': 4,
 'pg31891:citizen_of_new_haven': 36,
 'pg31891:countryman': 37,
 'pg31891:gerry_replies': 10,
 'pg31891:landholder': 116,
 'pg31891:luther_martin': 15,
 'pg31891:maryland_landholder': 4,
 'pg31891:plain_dealer': 4,
 'pg31891:sydney': 88,
 'pg31891:williams_letter': 4,
 'pg31891:williamson_remarks': 18,
 'pg47110:american_citizen': 45,
 'pg47110:aristides': 124,
 'pg47110:citizen_of_america': 120,
 'pg47110:civis': 17,
 'pg47110:columbian_patriot': 32,
 'pg47110:fabius': 200,
 'pg47110:federal_farmer': 71,
 'pg47110:jay_address': 41,
 'pg47110:marcus': 48,
 'pg47110:mason_objections': 11,
 'pg47110:plebeian': 47,
 'pg47110:randolph_letter': 57,
 'pg47110:weakness_of_brutus': 61,
 'pg47110:wilson_speech': 8}
EXPECTED_EXCLUSIONS = {'pg31891:agrippa': {'author signature': 17,
                     'dateline': 18,
                     'dateline (closing)': 1,
                     'editor note (Ford)': 14,
                     "editor's note (Ford)": 7,
                     'navigation/license/formatting': 21,
                     'newspaper heading': 11,
                     'newspaper masthead': 18,
                     'printer note': 5,
                     'publication line (Ford)': 1,
                     'salutation': 26,
                     'structural heading': 20},
 'pg31891:caesar': {'author signature': 2,
                    'dateline': 2,
                    'dateline (closing)': 2,
                    "editor's note (Ford)": 1,
                    'epigraph': 1,
                    'navigation/license/formatting': 4,
                    'newspaper heading': 1,
                    'newspaper masthead': 2,
                    'publication line (Ford)': 1,
                    'salutation': 1,
                    'structural heading': 4},
 'pg31891:cassius': {'author signature': 11,
                     'dateline': 11,
                     'editor note (Ford)': 13,
                     "editor's note (Ford)": 2,
                     'navigation/license/formatting': 13,
                     'newspaper heading': 11,
                     'newspaper masthead': 11,
                     'printer note': 6,
                     'publication line (Ford)': 1,
                     'salutation': 5,
                     'structural heading': 13},
 'pg31891:cato': {'author signature': 7,
                  'dateline': 7,
                  'dateline (closing)': 1,
                  'editor note (Ford)': 2,
                  "editor's note (Ford)": 8,
                  'epigraph': 1,
                  'navigation/license/formatting': 9,
                  'newspaper heading': 6,
                  'newspaper masthead': 7,
                  'publication line (Ford)': 1,
                  'salutation': 7,
                  'structural heading': 9},
 'pg31891:caution': {'author signature': 1,
                     'dateline': 1,
                     'dateline (closing)': 1,
                     "editor's note (Ford)": 9,
                     'navigation/license/formatting': 3,
                     'newspaper masthead': 1,
                     'publication line (Ford)': 1,
                     'salutation': 1,
                     'structural heading': 3},
 'pg31891:citizen_of_new_haven': {'author signature': 2,
                                  'dateline': 2,
                                  "editor's note (Ford)": 4,
                                  'navigation/license/formatting': 4,
                                  'newspaper masthead': 2,
                                  'publication line (Ford)': 1,
                                  'structural heading': 4,
                                  'structural heading (subtitle)': 2},
 'pg31891:countryman': {'dateline': 5,
                        'editor note (Ford)': 1,
                        "editor's note (Ford)": 2,
                        'navigation/license/formatting': 7,
                        'newspaper masthead': 5,
                        'publication line (Ford)': 1,
                        'salutation': 5,
                        'structural heading': 7},
 'pg31891:cursory_remarks': {'navigation/license/formatting': 3,
                             'outside G9 scope (owner decision D1)': 17,
                             'structural heading': 3},
 'pg31891:friend_to_the_constitution': {'navigation/license/formatting': 3,
                                        'outside G9 scope (owner decision D1)': 17,
                                        'structural heading': 3},
 'pg31891:gerry_replies': {'cover note': 1,
                           'dateline': 2,
                           'dateline (closing)': 1,
                           "editor's note (Ford)": 2,
                           'navigation/license/formatting': 4,
                           'newspaper heading': 1,
                           'newspaper masthead': 2,
                           'publication line (Ford)': 1,
                           'salutation': 3,
                           'structural heading': 4},
 'pg31891:landholder': {'author signature': 13,
                        'dateline': 13,
                        'editor note (Ford)': 12,
                        "editor's note (Ford)": 2,
                        'epigraph': 1,
                        'navigation/license/formatting': 15,
                        'newspaper masthead': 13,
                        'publication line (Ford)': 1,
                        'salutation': 16,
                        'structural heading': 15,
                        'structural heading (subtitle)': 2},
 'pg31891:luther_martin': {'author signature': 6,
                           'dateline': 6,
                           'dateline (closing)': 6,
                           'editor note (Ford)': 3,
                           "editor's note (Ford)": 2,
                           'letter closing': 1,
                           'navigation/license/formatting': 8,
                           'newspaper masthead': 6,
                           'publication line (Ford)': 1,
                           'salutation': 8,
                           'structural heading': 12},
 'pg31891:main': {'bibliography (Ford)': 41,
                  'contents (Ford)': 21,
                  'index (Ford)': 267,
                  'introduction (Ford)': 4,
                  'navigation/license/formatting': 9,
                  'structural heading': 5,
                  'unselected front matter/editorial/appendix': 8,
                  'unselected note': 8},
 'pg31891:maryland_landholder': {'author signature': 1,
                                 'dateline': 1,
                                 'dateline (closing)': 1,
                                 'editor note (Ford)': 5,
                                 'navigation/license/formatting': 1,
                                 'newspaper heading': 1,
                                 'newspaper masthead': 1,
                                 'salutation': 2,
                                 'structural heading': 1},
 'pg31891:plain_dealer': {'author signature': 1,
                          'dateline': 1,
                          'editor note (Ford)': 1,
                          "editor's note (Ford)": 3,
                          'epigraph': 1,
                          'navigation/license/formatting': 3,
                          'newspaper masthead': 1,
                          'publication line (Ford)': 1,
                          'structural heading': 3},
 'pg31891:steady_republican': {'navigation/license/formatting': 3,
                               'outside G9 scope (owner decision D1)': 14,
                               'structural heading': 3},
 'pg31891:sydney': {'author signature': 2,
                    'dateline': 2,
                    "editor's note (Ford)": 1,
                    'navigation/license/formatting': 4,
                    'newspaper heading': 2,
                    'newspaper masthead': 2,
                    'printer note': 1,
                    'publication line (Ford)': 1,
                    'salutation': 2,
                    'structural heading': 4},
 'pg31891:williams_letter': {'author signature': 1,
                             'dateline': 1,
                             'dateline (closing)': 1,
                             "editor's note (Ford)": 7,
                             'navigation/license/formatting': 3,
                             'newspaper masthead': 1,
                             'publication line (Ford)': 1,
                             'salutation': 1,
                             'structural heading': 3},
 'pg31891:williamson_remarks': {'editor note (Ford)': 1,
                                "editor's note (Ford)": 2,
                                'navigation/license/formatting': 3,
                                'newspaper masthead': 1,
                                'publication line (Ford)': 1,
                                'structural heading': 3},
 'pg47110:american_citizen': {'author signature': 1,
                              'navigation/license/formatting': 5,
                              'structural heading': 5,
                              'structural heading (subtitle)': 4,
                              'title or heading line': 2},
 'pg47110:aristides': {'author signature': 1,
                       'dateline (closing)': 1,
                       "editor's introduction (Ford)": 3,
                       'navigation/license/formatting': 4,
                       'structural heading': 1,
                       'title page and collation (Ford)': 2},
 'pg47110:citizen_of_america': {'dateline': 1,
                                'editor note (Ford)': 15,
                                "editor's introduction (Ford)": 3,
                                'navigation/license/formatting': 3,
                                'structural heading': 1,
                                'title page and collation (Ford)': 2},
 'pg47110:civis': {'author signature': 1,
                   "editor's introduction (Ford)": 1,
                   'navigation/license/formatting': 3,
                   'salutation': 1,
                   'structural heading': 1,
                   'title page and collation (Ford)': 2},
 'pg47110:columbian_patriot': {"editor's introduction (Ford)": 5,
                               'navigation/license/formatting': 3,
                               'structural heading': 1,
                               'title page and collation (Ford)': 2},
 'pg47110:fabius': {'added in the 1797 edition': 19,
                    'author signature': 9,
                    'dateline (closing)': 1,
                    "editor's introduction (Ford)": 2,
                    'navigation/license/formatting': 13,
                    'structural heading': 10,
                    'title page and collation (Ford)': 2},
 'pg47110:federal_farmer': {'author signature': 5,
                            'dateline': 5,
                            "editor's introduction (Ford)": 3,
                            'letter closing': 5,
                            'navigation/license/formatting': 7,
                            'salutation': 5,
                            'structural heading': 6,
                            'title page and collation (Ford)': 2},
 'pg47110:jay_address': {'author signature': 1,
                         "editor's introduction (Ford)": 6,
                         'navigation/license/formatting': 3,
                         'salutation': 1,
                         'structural heading': 1,
                         'title page and collation (Ford)': 2},
 'pg47110:main': {'bibliography and reference list (Ford)': 1074,
                  'contents': 1,
                  'front matter': 486,
                  'index (Ford)': 760,
                  'navigation/license/formatting': 13,
                  'preface (Ford)': 12,
                  'structural heading': 19,
                  'title page (Ford)': 3},
 'pg47110:marcus': {'author signature': 1,
                    'dateline (closing)': 1,
                    "editor's introduction (Ford)": 3,
                    'navigation/license/formatting': 3,
                    'structural heading': 23,
                    'title page and collation (Ford)': 1},
 'pg47110:mason_objections': {'author signature': 1,
                              "editor's introduction (Ford)": 4,
                              'navigation/license/formatting': 3,
                              'structural heading': 1,
                              'title page and collation (Ford)': 2},
 'pg47110:plebeian': {'author signature': 1,
                      "editor's introduction (Ford)": 6,
                      'end marker': 1,
                      'navigation/license/formatting': 4,
                      'salutation': 1,
                      'structural heading': 2,
                      'title page and collation (Ford)': 2},
 'pg47110:randolph_letter': {'author signature': 1,
                             'dateline': 1,
                             "editor's introduction (Ford)": 3,
                             'navigation/license/formatting': 3,
                             'salutation': 2,
                             'structural heading': 1,
                             'title page and collation (Ford)': 2},
 'pg47110:weakness_of_brutus': {'dateline (closing)': 1,
                                "editor's introduction (Ford)": 6,
                                'end marker': 1,
                                'navigation/license/formatting': 5,
                                'structural heading': 1,
                                'title page and collation (Ford)': 4},
 'pg47110:wilson_speech': {'editor note (1787 printer)': 1,
                           'end marker': 1,
                           'navigation/license/formatting': 2,
                           'salutation': 1,
                           'structural heading': 1,
                           'title or heading line': 1}}
EXPECTED_VOICES = {'pg31891:agrippa': 19,
 'pg31891:cassius': 11,
 'pg31891:sydney': 8,
 'pg47110:aristides': 3,
 'pg47110:fabius': 18,
 'pg47110:marcus': 12,
 'pg47110:plebeian': 1}


@pytest.fixture(scope="module")
def ford():
    result = {}
    for sid, profile in SPECS:
        path = ROOT / (sid + "-images-3.epub")
        assert path.is_file(), path
        report = {}
        result[sid] = (parsers.parse_epub(path, profile, report), report)
    return result


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def note_number(doc):
    return int(re.search(r"\d+", doc.metadata["source_anchor"])[0])


def test_g9_keeps_every_g8_record_embedding_and_exclusion():
    specs = [w["file"] for w in ingest.WORKS if not w["file"].startswith(("pg31891", "pg47110"))]
    chunks, ids, report = ingest.prepare_records(specs)
    assert len(ids) == len(set(ids)) == 26911
    assert record_hashes(chunks) == json.loads((ROOT / "tests/golden/g8_hashes.json").read_text())
    assert {d.metadata["passage_id"]: embedding_hash(d) for d in chunks} == json.loads(
        (ROOT / "tests/golden/g8_embedding_hashes.json").read_text())
    assert {source["source_id"]: source["excluded_locations"] for source in report["sources"]} == json.loads(
        (ROOT / "tests/golden/g8_exclusions.json").read_text())
    assert not any({"date_corrected", "date_note"} & d.metadata.keys() for d in chunks)


def test_all_66_g8_reader_inputs_estimates_and_sections_unchanged():
    old = json.loads((ROOT / "tests/golden/g8_reader_hashes.json").read_text())
    assert len(old) == 66
    for title, expected in old.items():
        placed = reader.place_notes(reader.load_work(title))
        batches = reader.batch_paragraphs(placed)
        actual = {
            "documents": digest([(d.page_content, d.metadata) for d in placed]),
            "sections": digest([vars(s) for s in reader.list_sections(placed)]),
            "batches": digest([[d.metadata["block_id"] for d in batch] for batch in batches]),
            "source_text": digest([reader.translation_source(batch) for batch in batches]),
            "estimate": vars(reader.estimate_translation(placed)),
        }
        assert actual == expected, title


def test_exact_sources_boundaries_counts_and_labels(ford):
    hashes = json.loads((ROOT / "tests/golden/g9_sources.json").read_text())
    assert len(hashes) == 2
    assert {name: ingest.fingerprint(ROOT / name) for name in hashes} == hashes
    docs = [doc for ds, _ in ford.values() for doc in ds]
    assert Counter(d.metadata["work_id"] for d in docs) == EXPECTED_BLOCKS
    assert len(docs) == 1527
    chunks, ids = chunk_paragraphs(docs)
    assert len(chunks) == len(ids) == len(set(ids)) == 1731
    assert all(i.startswith(("pg31891:", "pg47110:")) for i in ids)
    assert len(parsers.G9_TITLES) == 29
    assert len(set(d.metadata["author"] for d in docs)) == 28
    for sid, (ds, _) in ford.items():
        assert {(d.metadata["work_id"].split(":")[1], d.metadata["author"]) for d in ds} == parsers.G9_EXPECTED_PAIRS[sid]
    assert not any({"chapter", "section"} & d.metadata.keys() for d in docs)
    assert all(d.metadata["work"] == parsers.G9_TITLES[d.metadata["work_id"].split(":")[1]] for d in docs)
    assert not {"Alexander Hamilton", "George Clinton", "Robert Yates", "Richard Henry Lee",
                "Elbridge Gerry (Columbian Patriot)", "Paul Leicester Ford"} & {
                    d.metadata["author"] for d in docs}


def test_every_named_exclusion_is_pinned_per_work(ford):
    counts = defaultdict(Counter)
    for _, report in ford.values():
        for row in report["excluded_locations"]:
            counts[row["work_id"]][row["reason"]] += 1
    assert {key: dict(value) for key, value in counts.items()} == EXPECTED_EXCLUSIONS
    for key in ("cursory_remarks", "friend_to_the_constitution", "steady_republican"):
        assert not any(d.metadata["work_id"].endswith(":" + key) for d in ford["pg31891"][0])
        assert counts["pg31891:" + key]["outside G9 scope (owner decision D1)"] > 0


def test_notes_have_exact_owners_and_no_editorial_additions(ford):
    ds = [doc for docs, _ in ford.values() for doc in docs]
    notes = [d for d in ds if d.metadata["content_type"] == "note"]
    by_id = {d.metadata["block_id"]: d for d in ds}
    assert Counter(d.metadata["source_id"] for d in notes) == {"pg31891": 6, "pg47110": 48}
    essay_notes = {note_number(d): d for d in notes if d.metadata["source_id"] == "pg31891"}
    assert set(essay_notes) == {5, 12, 45, 49, 59, 60}
    assert {essay_notes[n].metadata["work_id"] for n in (45, 49)} == {"pg31891:maryland_landholder"}
    assert essay_notes[45].page_content == "Mr. Gerry agreed with Mr. Martin on these questions."
    assert essay_notes[49].page_content.startswith("I will not say this writer makes a distinction")
    assert "This note is by the Landholder" not in essay_notes[49].page_content
    assert "To prevent any misconstruction" not in essay_notes[49].page_content
    fabius = {note_number(d) for d in notes if d.metadata["work_id"] == "pg47110:fabius"}
    assert fabius == {46, 47, 48, 50, 51, 58, 59}
    assert not any(d.metadata.get("division") is None for d in ford["pg47110"][0]
                   if d.metadata["work_id"] == "pg47110:fabius")
    for note in notes:
        owner = by_id[note.metadata["reference_block_id"]]
        assert note.metadata["locator"].startswith(f"Note {note_number(note)} to ")
        for key in ("author", "work_id", "authorship", "author_candidates", "author_note",
                    "division", "date_corrected", "date_note", "dateline"):
            assert note.metadata.get(key) == owner.metadata.get(key), (note.metadata, key)


def test_real_source_headers_are_not_used_as_author_attributions():
    actual = set()
    for sid, _ in SPECS:
        book = epub.read_epub(str(ROOT / (sid + "-images-3.epub")))
        assert not book.get_metadata("DC", "creator")
        for ident, linear in book.spine:
            if linear == "no":
                continue
            item = book.get_item_with_id(ident)
            soup = BeautifulSoup(item.get_content(), "html.parser")
            actual.update(parsers.inline_text(h).upper() for h in soup.find_all(["h1", "h2"]))
    assert set(parsers.FORD_SERIES) <= actual
    assert set(parsers.G9_OUTSIDE_SCOPE) <= actual
    for prefix in parsers.FORD_PAMPHLETS:
        assert any(h.startswith(prefix) for h in actual), prefix
    assert parsers.FORD_SERIES["THE LETTERS OF CÆSAR, WRITTEN BY ALEXANDER HAMILTON."][2] == "New York Caesar"
    assert parsers.FORD_SERIES["THE LETTERS OF SYDNEY. WRITTEN BY ROBERT YATES."][2] == "Abraham Yates Jr."
    assert parsers.FORD_PAMPHLETS["GERRY, ELBRIDGE."][2] == "Mercy Otis Warren"
    assert parsers.FORD_PAMPHLETS["LEE, RICHARD HENRY."][2] == "Federal Farmer"


@pytest.mark.parametrize("source_id,profile", [("pg7370", "treatise"), ("pg31891", "ford_pamphlets")])
def test_missing_creator_relaxation_is_both_source_and_profile_scoped(monkeypatch, source_id, profile):
    metadata = {"identifier": [(f"https://www.gutenberg.org/{source_id[2:]}", {})],
                "creator": [], "title": [("A test title", {})]}
    monkeypatch.setattr(parsers.epub, "read_epub", lambda _: SimpleNamespace(
        get_metadata=lambda namespace, field: metadata[field]))
    with pytest.raises(ValueError, match="Missing author/work metadata"):
        parsers.parse_epub("missing.epub", profile)


def test_attribution_labels_and_notes_travel_with_every_block(ford):
    actual = set()
    for ds, _ in ford.values():
        for d in ds:
            key = d.metadata["work_id"].split(":")[1]
            if key in parsers.G9_ATTRIBUTION:
                actual.add(key)
                status, candidates, note, locator_note = parsers.G9_ATTRIBUTION[key]
                assert d.metadata["authorship"] == status
                assert d.metadata["author_candidates"] == candidates
                assert d.metadata["author_note"] == note
                assert d.metadata.get("division")
                assert "(" + locator_note + ")" in d.metadata["locator"]
            else:
                assert not any(k in d.metadata for k in parsers.ATTRIBUTION_KEYS)
    assert actual == {"cassius", "agrippa", "landholder", "maryland_landholder", "cato",
                      "caesar", "caution", "plain_dealer", "plebeian", "federal_farmer"}
    with pytest.raises(ValueError, match="no division"):
        parsers.attribution_locator_note("ford_essays", {"work_id": "pg31891:cato", "authorship": "disputed"})


def test_duplicate_headings_are_distinct_edition_units(ford):
    ds = ford["pg31891"][0]
    agrippa = {d.metadata["division"] for d in ds if d.metadata["work_id"] == "pg31891:agrippa"}
    assert len(agrippa) == 18 and "Agrippa XVI" not in agrippa
    second = [d for d in ds if d.metadata.get("division") == "Agrippa XV [second, 25 January 1788]"]
    assert second and all(d.metadata.get("label_is_editorial") for d in second)
    first = [d for d in ds if d.metadata.get("division") == "Agrippa XV"]
    assert first and not any(d.metadata.get("label_is_editorial") for d in first)
    connecticut = [d for d in ds if d.metadata["work_id"] == "pg31891:landholder"]
    assert len({d.metadata["division"] for d in connecticut}) == 13
    assert any(d.metadata["division"] == "Landholder X" for d in connecticut)
    maryland = [d for d in ds if d.metadata["work_id"] == "pg31891:maryland_landholder"]
    assert {d.metadata["division"] for d in maryland} == {"Landholder X"}
    assert all(d.metadata["authorship"] == "disputed" for d in maryland)


def test_exact_dedications_have_no_structural_labels(ford):
    ds = ford["pg47110"][0]
    noah = next(d for d in ds if d.metadata["work_id"] == "pg47110:citizen_of_america")
    assert noah.page_content == (
        "TO HIS EXCELLENCY BENJAMIN FRANKLIN, Esq. PRESIDENT OF THE COMMONWEALTH OF PENNSYLVANIA, "
        "AND MEMBER OF THE LATE CONVENTION, HELD AT PHILADELPHIA FOR THE PURPOSE OF DEVISING A "
        "CONSTITUTION FOR THE GOVERNMENT OF THE UNITED STATES, THE FOLLOWING REMARKS UPON THE SYSTEM "
        "RECOMMENDED BY THAT CONVENTION, ARE MOST HUMBLY INSCRIBED BY HIS EXCELLENCY’S MOST OBEDIENT "
        "HUMBLE SERVANT, THE AUTHOR.")
    hanson = [d for d in ds if d.metadata["work_id"] == "pg47110:aristides"][:2]
    assert hanson[0].page_content == "To GEORGE WASHINGTON, Esquire."
    assert hanson[1].page_content == (
        "Not as a Tribute to the Worth, which no Acknowledgement, or Distinctions, can reward; but to do "
        "himself an Honour, which, by labouring in the same Common Cause, he flatters himself, in some "
        "Degree, he hath deserved; the Author begs Leave to inscribe the following imperfect Essay.")
    for d in (noah, *hanson):
        assert not any(key in d.metadata for key in parsers.LOCATOR_FORMATS)


def test_authorial_signatures_closings_and_subtitles_are_not_lost(ford):
    ds = ford["pg31891"][0]
    caesar = [d for d in ds if d.metadata.get("division") == "Caesar I"]
    assert caesar[-1].page_content.endswith("will very probably be followed by Cæsar.")
    landholder = [d for d in ds if d.metadata["work_id"] == "pg31891:landholder"
                  and d.metadata.get("division") == "Landholder IV"]
    assert landholder[-1].page_content.endswith("some future number of the: Landholder.")
    reply = [d for d in ds if d.metadata.get("division") == "Reply I"]
    assert {d.metadata["dateline"] for d in reply} == {
        "Saturday, January 5, 1788.; Cambridge, January 3, 1788."}
    maryland = [d for d in ds if d.metadata["work_id"] == "pg31891:maryland_landholder"]
    assert {d.metadata["dateline"] for d in maryland} == {
        "Friday, February 29, 1788.; February, 1788."}
    assert not any(d.page_content.startswith(("As the Connecticut Landholder's publications are dispersed",
                                             "To the Public.", "Cambridge, January 3"))
                   for d in ds)
    for division in ("Landholder IV", "Landholder V", "Citizen of New Haven I", "Citizen of New Haven II"):
        assert all(d.metadata.get("section_title") for d in ds
                   if d.metadata.get("division") == division and d.metadata["content_type"] != "note")


def test_corrected_dates_are_exact_and_do_not_leak(ford):
    actual = set()
    for ds, _ in ford.values():
        for d in ds:
            meta = d.metadata
            key = (meta["work_id"].split(":")[1], meta.get("division"))
            if key in parsers.G9_DATE_CORRECTIONS:
                expected_date, expected_note = parsers.G9_DATE_CORRECTIONS[key]
                assert meta.get("date_corrected") == expected_date
                assert meta["date_note"] == expected_note
                assert isinstance(meta["date_note"], str) and meta.get("dateline")
                if expected_date:
                    assert date.fromisoformat(meta["date_corrected"]).isoformat() == expected_date
                actual.add(key)
            else:
                assert "date_corrected" not in meta and "date_note" not in meta, meta
    assert actual == set(parsers.G9_DATE_CORRECTIONS) and len(actual) == 7


def test_printed_apparatus_is_complete_unit_scoped_metadata_not_body(ford):
    # This inventory comes from D5, independently of the production collector.
    required_reasons = {'newspaper masthead', 'newspaper heading', 'dateline', 'dateline (closing)',
                        'salutation', 'author signature', 'letter closing', 'printer note', 'cover note'}
    for docs, report in ford.values():
        units = {(d.metadata['work_id'], d.metadata.get('division')) for d in docs}
        expected = defaultdict(list)
        for entry in report['excluded_locations']:
            unit = entry['work_id'], entry.get('division')
            if unit in units and (entry['reason'] in required_reasons
                                  or re.fullmatch(r'FINIS\.?', entry['preview'], re.I)):
                expected[unit].append(entry)
        for doc in docs:
            unit = doc.metadata['work_id'], doc.metadata.get('division')
            apparatus = json.loads(doc.metadata.get('printed_apparatus', '[]'))
            assert len(apparatus) == len(expected[unit])
            for actual, original in zip(apparatus, expected[unit], strict=True):
                assert actual['kind'] == original['reason']
                assert actual['source_href'] == original['source_href']
                assert actual['source_block'] == original['source_block']
                assert actual['text'].startswith(original['preview'])
        cassius = next((d for d in docs if d.metadata['work_id'] == 'pg31891:cassius'
                        and d.metadata.get('division') == 'Cassius I'), None)
        if cassius:
            apparatus = json.loads(cassius.metadata['printed_apparatus'])
            assert any(item['kind'] == 'newspaper masthead' and 'Massachusetts Gazette' in item['text'] for item in apparatus)
            assert any(item['kind'] == 'author signature' and item['text'] == 'Cassius.' for item in apparatus)
        gerry = next((d for d in docs if d.metadata['work_id'] == 'pg31891:gerry_replies'
                      and d.metadata.get('division') == 'Reply II'), None)
        if gerry:
            apparatus = json.loads(gerry.metadata['printed_apparatus'])
            assert any(item['kind'] == 'cover note' and item['text'].startswith(
                "As the Connecticut Landholder's publications are dispersed throughout the state")
                and len(item['text']) > 100 for item in apparatus)
        for note in (d for d in docs if d.metadata['content_type'] == 'note'):
            owner = next(d for d in docs if d.metadata['block_id'] == note.metadata['reference_block_id'])
            assert note.metadata.get('printed_apparatus') == owner.metadata.get('printed_apparatus')


def test_quotation_voice_and_editorial_noise_are_pinned(ford):
    ds = [d for docs, _ in ford.values() for d in docs]
    assert Counter(d.metadata["work_id"] for d in ds if d.metadata.get("voice")) == EXPECTED_VOICES
    objections = [d for d in ds if d.metadata["work_id"] == "pg47110:marcus" and d.metadata.get("voice")]
    assert len(objections) == 12 and all(d.metadata["locator"].startswith("Quoted in ") for d in objections)
    hanson = [d for d in ds if d.metadata["work_id"] == "pg47110:aristides"
              and d.page_content.startswith(("“Art. I, sect. 4.", "Art. I, sec. 8, par. the last."))]
    assert len(hanson) == 2 and all(d.metadata.get("voice") == "quotation" for d in hanson)
    assert not any(re.search(r"\[pg \d+\]|\[\d+\]|\[sic\]|P\. L\. F\.|—\s*Ed\.", d.page_content) for d in ds)
    assert not any(d.page_content.startswith(("THE First Nine Letters", "They appeared separately in News-papers",
                                             "Some Notes are added of Extracts")) for d in ds)


def test_page_marker_words_are_rejoined_and_wilson_dash_preserved(ford):
    ds = ford["pg47110"][0]
    selected = {(d.metadata["source_href"], d.metadata["source_block"]): d for d in ds}
    book = epub.read_epub(str(ROOT / "pg47110-images-3.epub"))
    markers = joins = dash = 0
    for ident, linear in book.spine:
        if linear == "no":
            continue
        item = book.get_item_with_id(ident)
        soup = BeautifulSoup(item.get_content(), "html.parser")
        parsers.ford_prepare(soup, {}, "ford_pamphlets")
        for position, (_, element) in enumerate(parsers.blocks(soup.body or soup), 1):
            if (item.file_name, position) not in selected:
                continue
            doc = selected[item.file_name, position]
            raw = parsers.inline_text(element)
            markers += len(re.findall(r"\[\d+\]", raw))
            for match in re.finditer(r"([A-Za-z]+)-\s*\[(\d+)\]\s*([A-Za-z]+)", raw):
                left, page, right = match.groups()
                if (left, page, right) == ("constitution", "26", "that"):
                    dash += 1
                    assert "constitution- that" in doc.page_content
                else:
                    joins += 1
                    assert left + right in doc.page_content, match[0]
    assert (markers, joins, dash) == (305, 27, 1)
