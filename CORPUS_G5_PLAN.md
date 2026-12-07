# Corpus G5 Plan: three more books, one upload, one quiz

**Status (2026-12-07): executed and live.** Namespace `epub-v1-2d7ac7a37513e391` is active (commit ad8bf19). It replaced the first G5 namespace `epub-v1-af3618240dd4d0fc` (commit c431d94), which stored two Hume footnotes (`[FOOTNOTE:`, `[Footenote:`) as prose; the fix is in 315bd56. Quiz baseline `r-20261207-011357` was run on the first namespace and was not repeated: the two differ in 46 of 10,448 chunks, all in pg4320 (2 reclassified as notes, 44 with a paragraph label shifted down by one in Section V Part II and Section VI Part II, embeddings unchanged). No sheet card anchors in pg4320.

**Reviewed (2026-12-06):** an independent offline review applied this plan word for word to a fresh copy of the repo and ran all of Phase 4. It found two problems, both fixed below:
- Phase 4 step 2 expected 0 failures before the golden file exists.
- Hume's footnotes were being stored as numbered main-text paragraphs. §1.2b now fixes that.

With both fixes, every Phase 4 check passes on the review copy.

**Books added:**

| Book | Gutenberg # | Profile | Fix needed |
|---|---|---|---|
| Locke, *An Essay Concerning Humane Understanding*, vol. 2 (Books III–IV) | 10616 | `essay` | the hard-coded "Volume 1" |
| Hume, *An Enquiry Concerning the Principles of Morals* | 4320 | `hume` | two heading rules and footnotes |
| Mill, *Considerations on Representative Government* | 5669 | `mill` | endnotes |

**`philosophy_query.py` is not changed.** Locke, Hume and Mill are already in `Author` (`philosophy_query.py:59-61`), and `scripts/check_activation.py` reports "Authors absent from Author: none" on the prototype. Nothing in this plan needs your authorization for that file.

---

## 0. Spending rules (read first)

Only three steps cost money. Each runs once, and only after all the free checks pass.

| Step | What it pays for | Rough cost |
|---|---|---|
| Phase 5: `ingest.py --upload` | about 2.42M embedding tokens (`text-embedding-3-small`), measured on the prototype with `tiktoken`, plus about 10.4k Pinecone writes | about $0.05 at OpenAI's list price as I know it (check your dashboard); Pinecone depends on your plan |
| Phase 5: `ingest.py --verify` and Phase 6: probes | about 17 + 32 query embeddings | fractions of a cent |
| Phase 7: `integrity quiz` | 62 cards: Agora's answers (Sonnet 5.5) plus the `openai:gpt-4.1` judge and its controls | the one real expense; the same as one of your Nov 25 answer runs |

1. **Freeze the code before uploading.** The namespace name is a hash of `parsers.py`, `chunking.py`, `embedding_input.py`, the chunk settings and the `WORKS` list with each EPUB's sha256 (`ingest.py:91-101`). Any edit to those files after Phase 5 produces a new namespace, and that means a second full upload. Finish Phase 4 completely first.
2. **Re-running is safe where the plan says so.** Re-running `--upload` on the same namespace re-embeds nothing, because the progress file `reports/<G5>-progress.json` skips acknowledged records. Re-running `--verify` costs only about 17 query embeddings.
3. **Never run the quiz a second time to "double-check".** If a run is interrupted, resume it with `--resume RUN_ID`. That continues the same run, and completed cards are not asked again.
4. **Correction to what I told you earlier.** The four Nov 25 runs at 18:52–18:53 were not repeats measuring variation. Each one regraded the saved answers of a different corpus generation:
   - r-20261125-185253 regraded `source_run` 025823 (G1);
   - r-20261125-185300 regraded 025955 (G2);
   - r-20261125-185309 regraded 030003 (G3);
   - r-20261125-185316 regraded 030012 (G4).

   One generation was evaluated once, four times over. This plan follows the same pattern: one new generation, one quiz.
5. **Check balances before Phases 5 and 7.** OpenAI pays for the embeddings and the judge, Anthropic for Agora's answers, and Pinecone for writes. The Nov 24 run `r-20261125-010820` died when OpenAI credit ran out (`CORPUS_UPGRADE_STATE.json`, `interrupted_run`).

---

## 1. What has already been proven (prototype, not the repo)

I applied exactly the code in this plan to a scratch copy of the repo. That copy had no `.env` and no network clients. Results:

- **Existing records are untouched.** All 8,936 existing records are byte-identical to `tests/golden/g4_hashes.json`, text and metadata (minus `corpus_version` and the embedded-text hash). No G4 passage ID is missing, and the 1,512 new records all come from the three new sources.
- **New totals:** 15 sources, 17 works, 9,158 blocks and 10,448 chunks. The longest chunk is 2,000 characters.

| Source | Blocks | Chunks | Content |
|---|---|---|---|
| pg10616 | 598 | 698 | prose |
| pg4320 | 347 | 364 | 316 prose + 31 notes |
| pg5669 | 301 | 450 | 288 prose + 13 notes |

- **Test suite:** 667 passed. The only failure, `test_m2_regrade_sees_a_key_that_only_lives_in_dotenv`, needs a real `.env`. It fails the same way on the unmodified copy, so it doesn't count against the change. In your repo, with your `.env`, it passes.
- **Quiz cards:** `integrity sheet check` gives 62 of 62 v002 cards "ok". Card text is unchanged, so no re-anchoring, no new sheet and no new baseline are needed.
- **Authors:** `scripts/check_activation.py` gives "Authors absent from Author: none".
- **Prototype namespace:** `epub-v1-2d7ac7a37513e391`, with the §1.2b footnote fix as written here. Earlier versions of this plan gave `epub-v1-3389837abbc5e032` (no footnote fix) and `epub-v1-af3618240dd4d0fc` (footnote fix that missed two notes). Yours will differ unless your edits and EPUBs are byte-identical. Always use the name your own preparation prints.

---

## Phase 0: protect and prepare (free)

1. **Branch and tag:** `git switch -c corpus-g5`, then `git tag pre-corpus-g5`.
2. **Download the three EPUBs** into the repo root with exactly these names. The names must match the `pg{n}-images-3.epub` pattern in `WORKS`.
   ```sh
   for n in 10616 4320 5669; do
     curl -fL -o pg$n-images-3.epub https://www.gutenberg.org/cache/epub/$n/pg$n-images-3.epub
   done
   shasum -a 256 pg10616-images-3.epub pg4320-images-3.epub pg5669-images-3.epub
   ```
   Reference hashes of the files I tested (downloaded 2026-12-06):
   ```
   6ee1e8d022a956304bb082ac3d19b47e881691a787bdd22d077abab5cf074f5a  pg10616-images-3.epub
   81217bde299f2e55fb6e012be6327ccc9ddbc4b2abc7bcc9f589fce5edcb184f  pg4320-images-3.epub
   9d21626d15a7c5073ee7c8ac311910c53c6e847c05e6111962a0fc3887bad984  pg5669-images-3.epub
   ```
   If a hash differs, Gutenberg has regenerated the file. Its internal file names, and with them the block IDs, may differ. The Phase 4 tests pin exact counts (598 / 347 / 301 blocks, 13 notes), so they will tell you whether the structure changed too.
3. **Back up the three EPUBs** into `backups/` next to the others. Block IDs embed each EPUB's internal file names, so a later re-download could change the namespace and orphan cards or edition records.
4. **Download before you touch `WORKS`.** The `require_epubs` fixture (`tests/conftest.py:14-17`) silently *skips* every real-corpus test if any `WORKS` file is missing. If `pytest` ever reports skips in the real-corpus tests, a file is missing.

---

## Phase 1: the three fixes in `parsers.py` (free)

Every rule below is scoped by source ID, profile or CSS class. That keeps the 12 existing books byte-identical, which the golden test proves in Phase 4.

### 1.0 Registration and version

`parsers.py:16`: change `PARSER_VERSION = "4"` to `PARSER_VERSION = "5"`. This follows past practice; the parser's sha256 already changes the namespace.

`parsers.py:21-24`: add the three sources to `PROFILES`. The last line becomes:
```python
            "pg4280": "critique", "pg5682": "groundwork", "pg9662": "hume",
            "pg10616": "essay", "pg4320": "hume", "pg5669": "mill"}
```

Directly under `TITLE_OVERRIDES` (`parsers.py:28`), add:
```python
# The Essay ships as two Gutenberg volumes that share the essay profile.
ESSAY_VOLUMES = {"pg10615": "Volume 1", "pg10616": "Volume 2"}
# pg5669 endnotes read "N () [ text ]" once the return link is stripped; a note may
# run over several p.foot paragraphs, and only the last one closes the bracket.
MILL_ENDNOTE_OPEN = re.compile(r"^\d+\s*\(\)\s*\[\s*")
# pg4320 prints Hume's longer notes as standalone blocks between paragraphs, usually
# <pre>[Footnote: ...]</pre>, once as a <p>[FOOTNOTE: ...] and once misspelled
# "[Footenote:". One note runs on through two <p>s and closes with "]".
HUME_NOTE_OPEN = re.compile(r"^\[\s*Foot(?:e)?note\b[^:]*:\s*", re.IGNORECASE)
```

### 1.1 Locke: the "Volume 1" line

`parsers.py:451-452`, inside `parse_epub`:
```python
    if profile == "essay":
        state["volume"] = ESSAY_VOLUMES[source_id]
```

- **Why a dict lookup:** an unknown source under the `essay` profile raises `KeyError` instead of being silently mislabelled.
- **Result:** every vol. 2 locator reads "Volume 2, Book III, Chapter 1, §1, paragraph 1 …", and vol. 1 stays "Volume 1".
- **Known content gap:** Book IV, Chapter XIX ("Of Enthusiasm") is absent. This edition follows the 2nd edition, and the EPUB prints only the heading "CHAPTER XIX. [not in early editions]". That's correct parsing, not a bug.

### 1.2 Hume, *Morals*: two heading rules

The `hume` branch of `profile_heading` (`parsers.py:331-345`). Replace the first `if` (`:332-333`) with:
```python
        if match := re.match(r'^SECTION\s+([IVX]+|\d+)\.?(?:\s+(.+?))?\.?$', upper):
            division('Section ' + roman_label(roman_to_int(match[1])))
            if match[2]:  # pg4320 prints the title on the SECTION line itself
                state['division_title'] = match[2]
```
Then insert the appendix rule *after* `elif not context['active']: return` and *before* `elif upper == 'INDEX.':`:
```python
        elif match := re.match(r'^APPENDIX\s+([IVX]+)\.\s+(.+?)\.?$', upper):
            division('Appendix ' + roman_label(roman_to_int(match[1])))
            state['division_title'] = match[2]
```

- **Why the SECTION change is safe for pg9662:** the old pattern `^SECTION\s+([IVX]+|\d+)\.?$` is the no-title case of the new one, so every heading that matched before still matches with the same result. pg9662's titles still come from its separate h3 headings. The prototype parse of pg9662 is identical, block for block, and its 1,425-exclusion test still passes.
- **Why the appendix rule comes after the active check:** a front-matter heading can never switch selection on early. pg4320's contents page has an h2 "APPENDIX." that doesn't match anyway, because the pattern needs a numeral and a title.
- **Result:** Sections I–IX, Parts I–II under II, III, V, VI and IX, and Appendices I–IV, each with its title. For example `division_title` is "WHY UTILITY PLEASES", or "OF POLITICAL SOCIETY" for Section IV, whose title comes from an h3.
- **Known limitation, accepted:** Hume's two-paragraph "Author's Advertisement", which comes before Section I, is not selected.

### 1.2b Hume, *Morals*: footnotes (added by the review)

**The problem.** This EPUB prints Hume's notes in two ways:
- **31 short references** sit inside paragraphs, such as `[Footnote: See Appendix I]`. Leave them; they're inline and harmless.
- **29 substantive notes** are separate blocks between paragraphs. 27 are `<pre>[Footnote: …]</pre>`; one is a `<p>` in capitals (`[FOOTNOTE: …`, Section V Part II) and one is misspelled (`[Footenote: …`, Section VI Part II). The longest is 4,133 characters. The first version of this plan only matched the 27 exact `[Footnote:` blocks, and the post-execution review caught the other two.

Without a fix, each of those 27 becomes a numbered *prose* paragraph, which causes three problems:
- every citation label after a note is off by one;
- retrieval presents a note as Hume's main argument;
- one note sits in the middle of a sentence in Appendix IV: "…has no proper name in our language," [note] "arises from the endowments of courage…".

One note, the Cicero passage in Appendix IV, continues through two ordinary `<p>` paragraphs and closes with `]`. One opener is the variant `[Footnote from Spencer: …`, which the pattern's `[^:]*` covers.

None of the 12 existing EPUBs has a `<pre>` that starts with `[Footnote`, and both new rules check for pg4320.

**(a) Collect them as notes.**
- In `parse_epub`, add `hume_note_open = False` right after `note_owner = None` (`parsers.py:457`).
- Add this branch right after the Mill branch from §1.3(a):
```python
            if profile == 'hume' and source_id == 'pg4320' and (hume_note_open or HUME_NOTE_OPEN.match(raw)):
                notes.append((element, href, position, last_doc))
                hume_note_open = not raw.rstrip().endswith((']', '].'))
                continue
```
The `'].'` covers one note that ends `…cap 20].`, because Gutenberg left out its outer bracket. Every note block records the same `last_doc`, so the Cicero note's three blocks share one owner.

**(b) Give each one an owner.** In the note-resolution loop, put this immediately before the Mill `previous_owner` rule from §1.3(b):
```python
            if owner is None and profile == 'hume' and source_id == 'pg4320':
                owner = preceding
```

**(c) Strip the opener and the closing bracket.** In the same loop, right after the Mill text-stripping lines from §1.3(c):
```python
            if profile == 'hume' and source_id == 'pg4320':
                text = HUME_NOTE_OPEN.sub('', text, count=1).removesuffix(']').rstrip()
```

**Result:** 31 note blocks (29 notes, one of them spread over 3 blocks) and 316 prose blocks. No block starts with a bracketed `Foot…note` opener, and citation labels are unique.

The sentence split by the Appendix IV note stays as two passages: "Appendix IV, paragraph 3" ends mid-sentence and paragraph 4 continues it. The EPUB itself splits that paragraph, and joining the halves isn't worth another rule.

- pg9662 stays identical (290 blocks).
- The guard `test_g5_keeps_every_g4_record` passes, which shows every G4 record is untouched.
- The chunk total stays 10,448.

### 1.3 Mill, *Representative Government*: endnotes

The 11 numbered endnotes sit at the end of the book as `<p class="foot">`, after the "Footnotes:" heading. Their text reads `N () [ … ]` once the "return" link is stripped. Note 6 runs over three `p.foot` paragraphs, and only its first paragraph has a return link. None of the 12 existing EPUBs contains `class="foot"` (I checked every one), so this rule can't touch them.

**(a) Collect them as notes.** This goes in the body path of `parse_epub`, right after the `groundwork` note branch (`parsers.py:599-601`):
```python
            if profile == 'mill' and 'foot' in element.get('class', []):
                notes.append((element, href, position, last_doc))
                continue
```

**(b) Attach each continuation paragraph to the same passage as the note before it.** In the note-resolution loop (`parsers.py:650-669`):
- add `previous_owner = None` right after `pending = []`;
- replace the `if owner is None: pending.append(...)` lines with the block below.

```python
    while notes:
        pending = []
        previous_owner = None
        for element, href, position, preceding in notes:
            ...                                  # unchanged lines down to:
            if owner is None and ("note" in element.get("class", []) or profile in {"wollstonecraft", "groundwork"}):
                owner = preceding
            if (owner is None and profile == 'mill' and 'foot' in element.get('class', [])
                    and element.find('a', href=True) is None):
                owner = previous_owner  # an unnumbered paragraph continues the note before it
            previous_owner = owner
            if owner is None:
                pending.append((element, href, position, preceding))
                continue
```
`previous_owner = owner` runs *before* the pending check. So if a numbered note fails to resolve, its continuation becomes `None` and also goes to `pending`. It never silently borrows an earlier note's owner, and an unresolvable note still raises "Unresolved selected notes".

**(c) Strip the "N () [" opener and the closing "]".** Same loop, at `parsers.py:670-671`:
```python
            if profile == 'mill':
                text = text.removeprefix(': ')
                if 'foot' in element.get('class', []):
                    text = MILL_ENDNOTE_OPEN.sub('', text, count=1).removesuffix(']').rstrip()
```

**Result:** 13 notes. That's notes 1–11, with note 6 counting three blocks, all three attached to Chapter 10, paragraph 18. No body block starts with "N ()". Locators read "Note block 103 to Chapter 10, paragraph 18 (edition-specific)", because `p.foot` carries no `footnote…` ID.

---

## Phase 2: `ingest.py` (free)

`ingest.py:32-35`: extend the comprehension's list. Append at the end, keeping the order:
```python
                         (5682, "groundwork"), (9662, "hume"),
                         (10616, "essay"), (4320, "hume"), (5669, "mill")]],
```
`ingest.py:44`: add one verification question per new work after the `pg9662` line. `verify_namespace` crashes without one, and preparation refuses to run without one:
```python
    "pg10616": "What is knowledge, according to Locke, and how far does it extend?",
    "pg4320": "Why does utility please, and is justice founded on public utility?",
    "pg5669": "Why is representative government the ideally best form of government?",
```

---

## Phase 3: tests (free)

1. **Fix a silent coverage bug first.** `tests/test_new_profiles.py:13` builds `books` keyed by *profile* from `WORKS[7:]`. pg4320 also uses `hume`, so it would silently replace pg9662 under `books['hume']`. Every existing Hume assertion would then test the wrong book. On the prototype it failed, with `KeyError: 'section'`; on a different book it might pass silently. Pin the fixture to the five G1 files:
   ```python
       # Keyed by profile, so pin the five G1 books: pg4320 also uses 'hume'.
       g1 = {'pg3300-images-3.epub', 'pg3420-images-3.epub', 'pg4280-images-3.epub',
             'pg5682-images-3.epub', 'pg9662-images-3.epub'}
       return {w['profile']: parse_epub(ROOT / w['file'], w['profile']) for w in WORKS if w['file'] in g1}
   ```
2. **Update the counts, on purpose:**
   - `tests/test_epub_pipeline.py:179`: `== 15` sources and `== 17` works;
   - `tests/test_g2_corpus.py:31-32`: `10448` chunks and `9158` blocks;
   - `integrity/tests/test_builder_real_corpus.py:45`: `9158` paragraphs.
3. **Golden files** (`tests/test_corpus_upgrade.py:21-25`):
   - Add a permanent guard that the G4 records never change:
     ```python
     def test_g5_keeps_every_g4_record(require_epubs):
         g4 = json.loads((Path(__file__).parent / 'golden/g4_hashes.json').read_text())
         actual = record_hashes(ingest.prepare_records()[0])
         assert {k: actual.get(k) for k in g4} == g4
         assert all(k.startswith(('pg10616:', 'pg4320:', 'pg5669:')) for k in set(actual) - set(g4))
     ```
   - Point `test_golden_corpus` at `golden/g5_hashes.json`. You generate that file in Phase 4, step 6.
4. **New file `tests/test_g5_books.py`**, which pins the behaviour of each fix:
   ```python
   """G5: Locke's Essay vol. 2, Hume's Enquiry on Morals and Mill's Representative Government."""
   import re
   from pathlib import Path

   import pytest

   from parsers import parse_epub

   ROOT = Path(__file__).resolve().parents[1]
   pytestmark = pytest.mark.usefixtures("require_epubs")


   def body(docs):
       return [d for d in docs if d.metadata['content_type'] != 'note']


   def test_locke_volume_two_labels():
       ds = parse_epub(ROOT / 'pg10616-images-3.epub', 'essay')
       assert len(ds) == 598 and all(d.metadata['volume'] == 'Volume 2' for d in ds)
       assert {d.metadata['book'] for d in ds} == {'Book III', 'Book IV'}
       chapters = lambda book: {d.metadata['chapter'] for d in ds if d.metadata['book'] == book}
       assert chapters('Book III') == set(range(1, 12))
       assert chapters('Book IV') == set(range(1, 22)) - {19}  # XIX is marked '[not in early editions]'
       assert len({d.metadata['locator'] for d in ds}) == len(ds)
       assert all(d.metadata['volume'] == 'Volume 1' for d in parse_epub(ROOT / 'pg10615-images-3.epub', 'essay'))


   def test_hume_morals_sections_and_appendices():
       ds = parse_epub(ROOT / 'pg4320-images-3.epub', 'hume')
       notes = [d for d in ds if d.metadata['content_type'] == 'note']
       assert len(ds) == 347 and len(notes) == 31
       # No block may start with a bracketed opener, however it is spelled or cased:
       # the EPUB has '[FOOTNOTE:' (a <p>) and the typo '[Footenote:' besides '[Footnote:'.
       assert not any(re.match(r'^\s*\[\s*foot', d.page_content, re.I) for d in ds)
       by_start = {n.page_content[:25]: n for n in notes}
       assert by_start['It is needless to push ou'].metadata['locator'].endswith('to Section V, Part II, paragraph 2 (edition-specific)')
       assert by_start['All men are equally liabl'].metadata['locator'].endswith('to Section VI, Part II, paragraph 6 (edition-specific)')
       assert not any(n.page_content.endswith(']') for n in notes)
       cicero = [n.metadata['reference_block_id'] for n in notes if n.page_content.startswith(
           ('The following passage of', "'Virtus autem", 'I suppose, if Cicero'))]
       assert len(cicero) == 3 and len(set(cicero)) == 1
       ds = body(ds)
       divisions = ['Section ' + n for n in ('I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX')]
       divisions += ['Appendix ' + n for n in ('I', 'II', 'III', 'IV')]
       assert list(dict.fromkeys(d.metadata['division'] for d in ds)) == divisions
       titles = {d.metadata['division']: d.metadata['division_title'] for d in ds}
       assert titles['Section V'] == 'WHY UTILITY PLEASES' and titles['Section IV'] == 'OF POLITICAL SOCIETY'
       assert titles['Appendix I'] == 'CONCERNING MORAL SENTIMENT'
       assert {d.metadata['division'] for d in ds if 'part' in d.metadata} == {
           'Section ' + n for n in ('II', 'III', 'V', 'VI', 'IX')}
       assert len({d.metadata['locator'] for d in ds}) == len(ds)


   def test_mill_representative_government_endnotes():
       ds = parse_epub(ROOT / 'pg5669-images-3.epub', 'mill')
       notes = [d for d in ds if d.metadata['content_type'] == 'note']
       assert len(ds) == 301 and len(notes) == 13
       assert not any(re.match(r'^\d+\s*\(\)', d.page_content) for d in ds)
       assert not any(n.page_content.endswith(']') or n.page_content.startswith('[') for n in notes)
       owners = [n.metadata['reference_block_id'] for n in notes if 'Committee of the House' in n.page_content
                 or n.page_content.startswith(('A more substantial difficulty', 'The principle of making'))]
       assert len(owners) == 3 and len(set(owners)) == 1
       assert {d.metadata['chapter'] for d in body(ds) if 'chapter' in d.metadata} == set(range(1, 19))
       assert len({d.metadata['locator'] for d in body(ds)}) == len(body(ds))
   ```

---

## Phase 4: offline acceptance; repeat until clean (free)

Run everything from the repo root. None of these steps creates an API client.

1. **Prepare:** `.venv/bin/python ingest.py`. Expect:
   - 10448 chunks from 15 sources / 17 works;
   - lines for the three new books: 598 → 698; 347 → 364 with `{'prose': 316, 'note': 31}`; 301 → 450 with `{'prose': 288, 'note': 13}`;
   - "Offline preparation only".

   Write down the printed staging namespace; it is `<G5>` below.
2. **Full test suite:** `.venv/bin/python -m pytest -q`. Never run bare `pytest` (`integrity/README.md`).
   - **On this first run, expect exactly one failure:** `tests/test_corpus_upgrade.py::test_golden_corpus` with `FileNotFoundError: …/g5_hashes.json`. That file doesn't exist until step 6, so this failure is not a reason to restart Phase 4.
   - Anything else failing, or anything skipped, is real.
   - After step 6, expect 0 failed and 0 skipped. On the review copy, which had no `.env`, the result was 667 passed plus the `.env` test described in §1.
3. **Cards still resolve:** `.venv/bin/python -m integrity sheet check`. Expect `ok 62`, with 0 text_changed, moved, ambiguous or missing.
   - **Do not** run `--apply`, `publish` or `build`.
   - If any card isn't ok, stop. That means an existing book changed, which the golden guard should already have caught.
4. **Authors:** `.venv/bin/python scripts/check_activation.py`. Expect "Authors absent from Author: none". If any author is ever listed, stop and tell me before touching `philosophy_query.py`.
5. **Optional spot check, 10 minutes:** read about ten locators per new book against the EPUB in a reader, especially:
   - Locke IV.17–21;
   - Hume Section IV (title from the h3), and Appendix IV, including the three-block Cicero note;
   - Mill notes 6 and 7.
6. **Generate the G5 golden file, once, after everything above passes:**
   `.venv/bin/python scripts/corpus_snapshot.py --output tests/golden/g5_hashes.json`.
   It's write-once (`save_report`) and refuses to overwrite a different file. Rerun step 2.
7. **Freeze:** commit everything on `corpus-g5`, then rerun step 1. The printed namespace must equal `<G5>`. If it doesn't, something uncommitted is still changing; find it before going on.

**If anything fails, fix it and restart Phase 4 from step 1.** All of Phase 4 is free. Delete `g5_hashes.json` before regenerating it if a fix changed the corpus.

---

## Phase 5: upload and verify, once (about $0.05)

Preconditions: Phase 4 is clean and committed, `<G5>` is written down, and OpenAI and Pinecone have balance.

```sh
.venv/bin/python ingest.py --upload --namespace <G5>
.venv/bin/python ingest.py --verify --namespace <G5>
```
- **The guard:** `--upload` refuses the default and active namespaces (`ingest.py:185-186`), so the live G4 namespace can't be written to.
- **If the upload dies partway,** run the *same* command again. It resumes from `reports/<G5>-progress.json`.
- **If `--verify` fails right after the upload with "Staged count X != prepared count 10448",** Pinecone is still indexing. Wait a few minutes and rerun `--verify` only.
- **The verify step also:**
  - compares every record's text and metadata after the round trip;
  - runs one `work_id`-filtered search per work, 17 in all;
  - writes `reports/<G5>-verification.json`.

  Read the three new works' entries there: the passages should be on-topic for the Phase 2 questions.

---

## Phase 6: free comparison before the paid quiz (about 32 query embeddings)

```sh
.venv/bin/python scripts/probe_generations.py epub-v1-493ca312bc082c7e <G5> --report reports/<G5>-probes.json
```
What to expect:
- **Hobbes and Burke filtered probes (4 of 8):** the same passage sets. Their books are unchanged, and the author filter excludes the new books.
- **Locke and Mill filtered probes (the other 4):** may change, because each author now has a second or fourth book. A change is fine if the new passages come from pg10616 or pg5669 and are on-topic. So "Filtered unchanged" anywhere from 4/8 to 8/8 is expected.
- **Unfiltered probes:** these show the crowding on the topics where books overlap (knowledge, morality). Look at them; there's no pass/fail.

---

## Phase 7: one quiz run (the only meaningful spend)

```sh
.venv/bin/python -m integrity quiz --sheet v002 --namespace <G5>
.venv/bin/python -m integrity compare latest r-20261125-185316
```
**Why this baseline is a fair comparison.** r-20261125-185316 is the v002 result for the live G4 namespace.

| | Baseline | This run |
|---|---|---|
| Sheet | v002 | v002 |
| Grader | `g-eaa3d7` | same: nothing under `integrity/` has changed since |
| Quiz code path (`ask.py` → `retrieval.py`, `config.py`) | last changed in `40a26d7` (Nov 25), and that commit didn't touch `ask.py` or `retrieval.py` | same code |
| Namespace | G4 | `<G5>` |

The Dec 1 and Dec 5 commits touched `philosophy_query.py`'s prompts, `tools.py` and `edition.py`. The quiz never imports those.

**Baseline numbers:**
- Found 48/49;
- Complete 105.5/116;
- Faithful 603/631;
- Fully passing 15/58;
- TRUSTED.

For a sense of noise: G3 and G4 were nearly identical corpora (11 declared passage changes), and fully passing went 18 → 15. Treat swings of about ±3 fully-passing cards as noise; `compare` marks differences that are inside its noise estimate.

**Decision, without re-running:**
- **Within noise, or better:** go to Phase 8.
- **A clear drop:** read `integrity_data/runs/<run>/failures.md` and the Phase 6 probes. A drop concentrated on Locke, Mill, Kant or morality cards, where the new passages are crowding out old ones, is the price of the larger library. Either accept it or roll back (keep G4). Don't run another quiz to "see if it was noise"; that is the spending you asked to avoid.
- **If interrupted** (exit 130 or a credit error): top up, then `integrity quiz --resume <RUN_ID> --sheet v002 --namespace <G5>`.
  - **You must pass `--namespace <G5>` again.** `--resume` restores the sheet but not the namespace (`integrity/quiz/api.py:184-221`), and nothing compares the two. A resume without the flag would answer the remaining cards from the live G4 namespace, while `run.json` still says `<G5>`, and the mixed run would be worthless. This is an existing gap in the integrity module; this plan works around it rather than fixing it.

**Not in this plan, on purpose:**
- `calibrate`, `regrade` or a second quiz;
- new cards for the three books. That means `build` (paid drafting calls), `review`, `publish` v003 and then a new v003 baseline quiz.

So the v002 quiz measures whether the new books *hurt* existing answers, not how well the new books themselves are answered. The Phase 5 verify and Phase 6 probes cover the new books cheaply. Building new cards can be a separate decision later.

---

## Phase 8: activate (free)

1. Merge `corpus-g5` into `main`, fast-forward, **before** the activation commit. Otherwise switching branches later would silently switch the namespace.
2. `config.py:11`: `DEFAULT_NAMESPACE = "<G5>"`. Commit on `main`.
3. Restart any running `api.py` or Stoa back-end process; `config` is read at import.
4. Optional: ask one question per new book in `philosophy_query.py`, a few cents each. For example:
   - "What does Locke say about the extent of human knowledge?"
   - "Why does Hume think utility pleases?"
   - "What does Mill say about plural voting?"

### Rollback
Revert the activation commit, or set `AGORA_NAMESPACE=epub-v1-493ca312bc082c7e`. The G4 namespace is never modified, so keep it at least until you're satisfied. Deleting the old G1–G3 namespaces to save Pinecone storage is optional and irreversible.

---

## What this plan does not touch, and why nothing else breaks

- **`philosophy_query.py`:** not edited. All three authors are already declared.
- **Existing 8,936 records:** byte-identical, enforced permanently by `test_g5_keeps_every_g4_record`. That means:
  - author-filtered retrieval for Hobbes, Burke, Smith, Kant and Wollstonecraft is unchanged;
  - the v002 cards stay valid;
  - modern-English edition records, keyed by `block_id` plus a text hash (`edition.py:166-183`), stay "valid".
- **Live namespace:** never written (the upload guard).
- **Integrity sheets:** unchanged; nothing is published.
- **Edition:** `edition.py check` will report a larger `total` (9,158 blocks instead of 7,912). It was partial and unreleased anyway (`DEFAULT_EDITION = None`). Don't run `edition.py build` without `--work`, because it would start paying to translate the new books.
- **Accepted content gaps:**
  - Locke IV.19 is absent from this edition;
  - Hume's Advertisement is not selected;
  - Hume's 31 short reference notes stay inline as "[Footnote: …]";
  - one Hume sentence in Appendix IV is split across paragraphs 3 and 4, as it is in the EPUB;
  - Mill note locators read "Note block N to …".

## Acceptance checklist

- [x] Phase 0: branch and tag; EPUBs downloaded, hashed and backed up.
- [x] Phase 1: `parsers.py` fixes, including §1.2b (Hume footnotes).
- [x] Phase 2: `ingest.py` entries.
- [x] Phase 3: tests.
- [x] Phase 4: `ingest.py` prints 15/17 and 10,448; suite has 0 failed and 0 skipped; `sheet check` gives 62 ok; activation check finds no missing authors; `g5_hashes.json` committed; namespace stable after commit.
- [x] Phase 5: upload complete; verify receipt written.
- [x] Phase 6: probes report saved and read.
- [x] Phase 7: one quiz; `compare` against r-20261125-185316; decision recorded.
- [x] Phase 8: merged, `config.py` switched, processes restarted.
