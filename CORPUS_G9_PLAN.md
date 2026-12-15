# Corpus G9 Plan: the ratification debate, both sides (Ford's *Essays* and *Pamphlets*)

::: subtitle
Written 2026-12-13 against `main` at `b4bf2f2`, with G8 live (`epub-v1-5c9d86f80cf5f5fa`). Plan only: no repository code was changed, nothing was uploaded and no paid call was made. Codex implements it.
:::

**Status.** Plan only; not started. **All twelve owner decisions were taken on 2026-12-13** (next section). Three changed the recommendation: D5 keeps the two dedications, D9 allows cards for attributed authors (19 cards), and D12 records corrected dates. Nothing is coded until you say go.

**How it was made.** Five research agents worked on a keyless scratch clone of `b4bf2f2`, with API keys stripped and the network blocked for every script that read the books:
- **S:** the sources, meaning the two EPUBs, their units, apparatus and traps;
- **A:** attribution, stance and reply chains, checked against the *Documentary History of the Ratification of the Constitution* (DHRC);
- **P:** parser and ingest, with a working prototype that parses both books;
- **R:** reading, modernization, the classifier prompt and routing, with a prototype unit table;
- **I:** integrity, tests, process and costs.

Their claims were spot-checked against the code, and review agents then checked this plan (§13).

**Short answer: G9 can be added the way G8 was, and `philosophy_query.py` needs only new `Author` values.**
- **Sources.** Two Project Gutenberg files edited by Paul Leicester Ford add 29 works by 28 writers, about 1,750 chunks, from both sides of the 1787–88 debate. That is about 1.3 times the Federalist.
- **Fit.** G8's per-block-author machinery carries them. In P's prototype, all 26,911 G8 records stayed byte-identical.
- **Attribution.** Ford's attributions are wrong or doubtful for 14 of his 32 items.
  - G9 files each work under the name modern scholarship accepts.
  - It marks probable attributions "attributed".
  - It files disputed and unknown works under their pseudonym ("New York Cato", "Federal Farmer"), never under a rejected name.
  - Above all, the *Letters of Caesar* never go under Alexander Hamilton.
- **`philosophy_query.py`.** It gains exactly **27 `Author` values** and nothing else. The other changes sit in:
  - `parsers.py`, `ingest.py`, `reader.py` and `translation_requests.py`;
  - `system_prompts/classify_request.md`, which `philosophy_query.py` loads, as G8 did (decision D6);
  - the integrity settings, the drafter prompts' date lists, scripts and tests.
- **Graph items not in the plan.** Five improvements would need other `philosophy_query.py` edits. They are **not** in this plan and are listed in §11 as NEEDS OWNER APPROVAL, each with the workaround the plan uses instead.
- **Cost.** About **$3.50** in paid calls, with the same minimum-spend rules and the same $6 stop as G8.

## Decisions for the owner

All rows are **Decided** (2026-12-13), answered one by one. The recommendation text is kept beside each answer.

| # | Decision | Recommendation | Where |
|---|---|---|---|
| D1 | Scope | **Decided 2026-12-13: 29 works.** Ford prints 32 items; drop three small ones (D1a–c) | §3 |
| D1a | Brackenridge, *Cursory Remarks* (13 chunks) | **Decided 2026-12-13: drop.** It is Federalist satire in a mock Anti-Federalist voice, including racist mock-objections. Read literally, it inverts his stance, and retrieval would present satire as argument | §3.4 |
| D1b | *A Friend to the Constitution* (10 chunks) | **Decided 2026-12-13: drop.** The author is unknown; Ford "ventured to ascribe" it to Daniel Carroll, and DHRC prints it unattributed. It would need its own pseudonym label for 10 chunks | §3.4 |
| D1c | *A Steady and Open Republican* (7 chunks) | **Decided 2026-12-13: drop.** Ford's Charles Pinckney is rejected (probably Christopher Gadsden), and the piece is a 4,000-character cover note | §3.4 |
| D2 | Attribution policy | **Decided 2026-12-13: three tiers.** accepted → the person's name; probable → the person's name with `authorship = "attributed"`; disputed or unknown → a pseudonym label. Never a rejected name. That gives **27 new `Author` values** (John Jay is reused) | §4.1 |
| D3 | The Maryland "Landholder X" | **Decided 2026-12-13: its own work and label, "Maryland Landholder".** Ford prints it inside Ellsworth's series, but DHRC says it is "probably not" his. It is the hinge of the Martin–Gerry exchange | §4.4 |
| D4 | Agrippa's two letters headed "XV" | **Decided 2026-12-13: keep Ford's numbering and label the second "Agrippa XV [second, 25 January 1788]"**, an editorial label. The *Gazette* printed no numbers: every numeral is an editor's, and Ford's differ from DHRC's and Storing's (DHRC's XVI is Ford's XVIII). So "Agrippa XVI" gets a fixed clarification, not a letter | §4.4, §3.5 |
| D5 | Content defaults | **Decided 2026-12-13, with one change: keep both dedications.** Exclude everything by Ford; the newspaper apparatus (kept as metadata); epigraphs; the 1797 Fabius apparatus ("The Editor to the Public" and every note absent from the 1788 printing). Keep the authors' own notes. Mark quotations of opponents as quotation voice | §3.3 |
| D6 | `classify_request.md` edits | **Decided 2026-12-13: yes.** 29 readable lines (required by tests) and five rule bullets (pseudonyms, namesakes, Brutus, surnames, groups). `philosophy_query.py` loads this file; G8 edited it the same way | §5.4 |
| D7 | Group questions ("What did the Anti-Federalists say about…?") | **Decided 2026-12-13: Option A.** a group question that names no writer returns no authors, so there is one unfiltered search. No graph change. Option C (side labels plus a retrieval filter) is §11 | §7.2 |
| D8 | Brutus (not in the corpus) | **Decided 2026-12-13: yes.** Put Brutus in `other_thinkers` (forcing the web) only when the question asks what Brutus argued. Never map Brutus to Yates or Sydney | §5.4 |
| D9 | Integrity | **Decided 2026-12-13, with one change: cards are also allowed for "attributed" authors.** Deny cards only for the 4 works whose author is disputed or unknown; **19 cards** (15 accepted authors plus Winthrop, Sullivan, Ellsworth and Melancton Smith); attributed authors' card questions name the pen name, so no card states a probable attribution as fact; `question_name` for colliding names; `default_count` = the measured eligible-author count | §8 |
| D10 | Judge support prompt v2 for the G9 quiz | **Decided 2026-12-13: yes, from the start**, with `INTEGRITY_CONFIG` (grader `g-acd18d`, the one G8's TRUSTED regrade used). You approved v2 for one G8 regrade only, so this is your call | §8.4 |
| D11 | Budget | **Decided 2026-12-13: yes.** Same as G8: each paid step once, no automatic retries, stop and ask before about $6, never a full quiz. Estimate **$3.50** (19 cards, D9) | §9.2 |
| D12 | Misprinted dates | **Decided 2026-12-13: Option B.** Keep Ford's printed dateline in `dateline`, and add two new G9-only metadata keys, `date_corrected` and `date_note`, to the blocks of the letters whose printed date is known to be wrong. Only established corrections are recorded | §4.8 |

## 1. Findings that shaped the plan

### 1.1 Blockers if ignored

| # | Finding | Evidence | Plan |
|---|---|---|---|
| B1 | Neither EPUB has a `dc:creator`. Ford is only `dc:contributor` (role `edt`) | OPF of both files; `parsers.py:1706-1708` raises "Missing author/work metadata" before any override can apply (measured by P) | Allow an empty creator **only** for the two G9 sources; every work's author is declared (§4.2) |
| B2 | Ford's attributions fail or are doubtful for 14 of 32 items. Four are rejected: the Columbian Patriot is Mercy Otis Warren's, not Gerry's; Sydney is Abraham Yates Jr.'s, not Robert Yates's; Caesar is not Hamilton's; the Republican is probably Gadsden's. Two are strongly doubted: the Federal Farmer is not established as Lee's ("effectively challenged", though some scholars still accept Lee), and the Maryland Landholder X is "probably not" Ellsworth's. Two are unconfirmed (Cato; the Friend to the Constitution); six are only probable | DHRC XVI:272–73 (CC:581); XX:1153; XIX:68–69; XIX:203–05; XVII:388; XIII:561; XIX:58–59 | D2 three-tier policy; per-work table §4.1 |
| B3 | Caesar under the existing "Alexander Hamilton" would enter every Hamilton-filtered retrieval (763 Federalist chunks against about 14), the G8 Hamilton cards' replay, and the integrity strata test | R: Gettysburg-style crowding; I: simulated strata failure | Caesar gets the label "New York Caesar" (§4.1) |
| B4 | The Federalist-only locator parenthetical (`parsers.py:2151-2154`) hard-codes the profile and the strings, and raises `KeyError` for a work without a division | Code | A generic helper whose Federalist output is byte-identical (§4.3) |
| B5 | TEI page breaks (`span.tei-pb`, 386 in PG31891) and 65 note references (`#note_N`) get past `NOISE_SELECTOR` and the note-link prefixes (`parsers.py:290-292`). The notes are a `dl`/`dt`/`dd` list that `blocks()` does not treat as notes. PG47110 has 316 plain "[N]" page markers in text, 27 of them splitting a word | S, P measured | A frozen `ford_prepare` step (§4.6) |
| B6 | Coxe's title page and Ford's note come *before* Coxe's `h2.faux`, after Pelatiah Webster's "FINIS." | P's first run put "8vo., pp. 33." and "P. L. F." into Webster's work | Walk both ways from every `hr.full` (§4.6) |
| B7 | Hidden text: `h2.faux` and `span.h` are `visibility: hidden` in the EPUB CSS. Six `span.h` spacers garble Noah Webster's dedication | `1.css:25-28`, `:35-37` | Decompose `span.h`; take no title or author from `h2.faux` (§4.6) |
| B8 | Two letters are headed "Agrippa XV" and two "Landholder X". Duplicate labels would collide in locators and in `locator.split(" (")[0]` lookups (`integrity/tests/test_builder_real_corpus.py:110`) | S, R, P | D3: a separate work, so `(work_id, label)` is unique even though both divisions read "Landholder X". D4: a unique Agrippa label with no " (" (§4.4) |
| B9 | Both `philosophy_query.py` guard tests compare the `Author` list against fixed sets | `tests/test_g8_reading.py:136-149`; `tests/test_montesquieu_review.py:153-163` | Teach both the 27 names (§5.3) |

### 1.2 Major corrections to the agents' drafts

| # | Draft said | Correction |
|---|---|---|
| M1 | P: "Literal additions = Ford's ascriptions" (27 names incl. Clinton, Robert Yates, Lee, Pinckney, Carroll, Brackenridge) | A's labels replace Ford's. The count is still 27, but the set differs (§4.1) |
| M2 | R: duplicate numerals disambiguated with a date parenthetical, "Agrippa XV (January 25, 1788)" | A " (" inside a label breaks `split(" (")[0]` lookups and the readable-list parse. Use brackets, "Agrippa XV [second, 25 January 1788]", and a separate Maryland work (D3, D4) |
| M3 | A first draft of this plan relabelled the second XV as "Agrippa XVI" | Review against DHRC: the essays were unnumbered, and modern editions number the 5 Feb letter (Ford's XVIII) XVI. "Agrippa XVI" therefore gets a fixed clarification (§6.1) |
| M4 | R: Melancton Smith's title "…New-York: Showing the Necessity…" | No title may contain ": " or " (" (§4.5) |
| M5 | P: Mason's title "Objections to the Federal Constitution" | It is a substring of Iredell's title. Use "Objections to the Proposed Federal Constitution" (§4.5) |
| M6 | I: denylist only the disputed works; 15 cards including Ellsworth, Winthrop, Sullivan and Melancton Smith | *(Superseded by owner decision D9, 2026-12-13: attributed works are card-eligible, and disputed or unknown works are denied.)* The first draft followed G8, which denied cards for **every** paper with `authorship` set (joint and disputed). G9 does the same, so cards come from accepted authors only (D9, §8) |
| M7 | I: the strata test needs changing | Not with A's labels and D9: no card author then has an all-denied work (§8.2). If one appears, stop and ask; don't change the test |
| M8 | P: the attribution note goes inside "(edition-specific; …)" when a work has no division | Every G9 work with `authorship` gets a division, so the note always follows the division, exactly as for the Federalist. The helper raises if a division is missing (§4.3) |
| M9 | P: `classify_request.md` edits are NEEDS OWNER APPROVAL | They are not in `philosophy_query.py` and tests require the readable lines; listed as owner decision D6 instead |

### 1.3 Verified and kept

- Both EPUBs match their recorded sha256 values (§3.1).
- In P's prototype, every G8 record is byte-identical (26,911 of 26,911 against `tests/golden/g8_hashes.json`), and every new id starts `pg31891:` or `pg47110:`.
- R's reading prototype passed 213 reading tests, including the G6 and G7 reader goldens.
- I's baseline matches G8's receipt exactly (§2).
- `ask.py` and `system_prompts/translate_prose.md` need no change. The quiz prompt stays frozen; `translate_prose.md`'s G8 paragraph already covers speaker labels and quoted opponents (R).

## 2. The base: Phase 0 numbers (measured by I at `b4bf2f2`)

| Check | Value |
|---|---|
| Full suite, keyless (`-q -rs -p no:cacheprovider`) | **1,177 passed, 27 failed, 0 skipped.** The 27 are the same quiz-preflight "judge needs OPENAI_API_KEY" failures as `reports/g8-integration/final-offline.json` |
| `ingest.prepare_records()` | 26,911 chunks (unique ids); 24,709 blocks; 49 sources; 72 works; 35 author labels (33 people, 2 institutions); namespace `epub-v1-5c9d86f80cf5f5fa` |
| Embedding tokens (cl100k on `embedding_text`) | 4,933,089, identical to G8's Phase 6 receipt |
| Reader titles | 66 |
| Goldens present | `g7_hashes`, `g7_embedding_hashes`, `g7_exclusions` (38 sources), `g7_reader_hashes` (49 titles), `g8_hashes` (26,911), `g8_sources` (12) |
| Integrity | sheet v008, 183 cards. The plain `sheet check` reports 183 ok, but 168 anchors still carry the G7 `corpus_version` and 15 carry G8's (§8.1) |
| `default_count` | 33 = eligible authors (`tests/test_g8_validation.py:27`) |

## 3. Scope and sources {.page}

### 3.1 Files

| | PG31891 *Essays on the Constitution* (1892) | PG47110 *Pamphlets on the Constitution* (1888) |
|---|---|---|
| File | `pg31891-images-3.epub` | `pg47110-images-3.epub` |
| URL | `https://www.gutenberg.org/cache/epub/31891/pg31891-images-3.epub` | `https://www.gutenberg.org/cache/epub/47110/pg47110-images-3.epub` |
| sha256 | `fd98d2ad2bda071c2543173487261c182283fd2d3ff103c4c32bc0d26b1d614b` | `9d5c8fc4b46a91a25b026371f2599cee84514742deed1a397cc13c363753633f` |
| Markup | TEI-generated (`tei-head`, `tei-p`, `tei-q`, `tei-quote`, `tei-lg`, `tei-pb`, `tei-noteref`); letters separated by `hr.page`; 65 footnotes in a `dl.tei-list-footnotes` | Ordinary PG HTML (`h2.faux`, `p.header`, `a.fnanchor`, `div.footnote`); 79 footnotes |
| Creator | none (Ford is `dc:contributor`) | none |

The EPUBs stay out of git (`*.epub` is ignored). `tests/golden/g9_sources.json` records the two hashes, as `g8_sources.json` does for G8.

### 3.2 The 29 works

Chunks are P's prototype counts (2,000/200 splitter). The ids are `pg31891:<key>` and `pg47110:<key>`. "Status" is A's: **acc** = accepted, **attr** = probable (`authorship = "attributed"`), **disp** = disputed, **unk** = unknown. Side: F = Federalist, A = Anti-Federalist, M = mixed.

**PG31891, *Essays* (15 works)**

| Key | Printed units → `division` | Label (`author`) | Status | Side | Chunks |
|---|---|---|---|---|---|
| `cassius` | Cassius I–XI | James Sullivan | attr | F (I–II are Massachusetts state politics) | 152 |
| `agrippa` | Agrippa I–XV, XV [second, 25 January 1788], XVII, XVIII | James Winthrop | attr | A | 123 |
| `gerry_replies` | Reply I–II | Elbridge Gerry | acc | A | 14 |
| `landholder` | Landholder I–XIII (Connecticut X only) | Oliver Ellsworth | attr | F | about 135 (144 less the Maryland X) |
| `maryland_landholder` | Landholder X (one letter) | Maryland Landholder | disp | F | about 9 |
| `williams_letter` | one letter | William Williams | acc | M | 6 |
| `countryman` | Countryman I–V | Roger Sherman | acc | F | 37 |
| `citizen_of_new_haven` | Citizen of New Haven I–II | Roger Sherman | acc | F | 38 |
| `cato` | Cato I–VII | New York Cato | disp | A | 61 |
| `caesar` | Caesar I–II | New York Caesar | unk | F | 14 |
| `sydney` | Sydney I–II | Abraham Yates Jr. | acc | A | 90 |
| `caution` | Caution (one letter) | Samuel Chase | attr | A | 5 |
| `luther_martin` | Luther Martin I–VI | Luther Martin | acc | A | 57 |
| `plain_dealer` | A Plain Dealer (one letter) | Spencer Roane | attr | A | 6 |
| `williamson_remarks` | one speech | Hugh Williamson | acc | F | 21 |

**PG47110, *Pamphlets* (14 works)**

| Key | Printed parts → `division` | Label | Status | Side | Chunks |
|---|---|---|---|---|---|
| `columbian_patriot` | none | Mercy Otis Warren | acc | A | 45 |
| `citizen_of_america` | none | Noah Webster | acc | F | 126 |
| `jay_address` | none | John Jay (existing) | acc | F | 45 |
| `plebeian` | Address, Postscript | Melancton Smith | attr | A | 58 |
| `weakness_of_brutus` | none | Pelatiah Webster | acc | F | 62 |
| `american_citizen` | To the Candid Reader; Number I–IV | Tench Coxe | acc | F | 50 |
| `wilson_speech` | none | James Wilson | acc | F | 11 |
| `fabius` | Letter I–IX | John Dickinson | acc | F | about 205 (224 less the 1797 preface and notes) |
| `aristides` | none | Alexander Contee Hanson | acc | F | 125 |
| `randolph_letter` | none | Edmund Randolph | acc | M | 59 |
| `federal_farmer` | Letter I–V | Federal Farmer | disp | A | 93 |
| `mason_objections` | none | George Mason | acc | A | 11 |
| `marcus` | Objection I–XI | James Iredell | acc | F | 72 |
| `civis` | none | David Ramsay | acc | F | 18 |

**Totals (estimated from P's measurement less D1's three works):**
- about 1,545 blocks, 1,750 chunks and 304,000 embedding tokens;
- the corpus becomes 51 sources, 101 works, 95 reader titles, and about 28,660 chunks and 26,255 blocks.

Phase 1 measures the real numbers; never pin these estimates.

**Sides.** 11 Anti-Federalist works (Agrippa, Gerry, Cato, Sydney, Caution, Martin, Plain Dealer, Columbian Patriot, Plebeian, Federal Farmer, Mason) against 16 Federalist and 2 mixed.

The labels are data in the plan only. G9 adds no `side` metadata, because nothing would read it yet; the debate feature can add it later from this table.

### 3.3 What is excluded (D5)

1. **Gutenberg boilerplate and covers.**
2. **Everything by Ford**, the editor, writing in 1888–92:
   - title pages, the Introduction, Preface, ERRATA and CONTENTS;
   - the series "Note." sections (55 blocks), which embed other people's documents (Ocrico, an "A. Hamilton" letter, Chase, Madison, Randolph);
   - the "Printed In…" lines and "P. L. F.";
   - the bibliography and index;
   - Ford's footnotes.
     - **PG31891:** every note except the authors' own, notes 5, 12, 45, 49, 59 and 60.
       - Notes 45 and 49 are the Maryland Landholder's own notes (a) and (b) (DHRC XVI:270–71). They belong to `maryland_landholder`, not `landholder`; pin their owner.
       - Note 49 originally reprinted Gerry's Reply I, and Ford replaced that with his parenthesis. Cut Ford's sentence "(This note is by the Landholder, … —Ed.)" and also its lead-in "To prevent any misconstruction the following is the publication entire:", which would otherwise dangle.
     - Ford's bracketed paragraph at the head of the Connecticut Landholder X, "[This number duplicates the preceding one, … —Ed.]" (1 block, before the masthead).
     - **PG47110:** the 15 wholly bracketed notes (Noah Webster's corrections) and footnote 38. Footnote 38 is a note added in the 1788 Coxe/Wilson pamphlet, probably by Coxe; it is not Wilson's.
3. **Newspaper apparatus**, kept as metadata only: mastheads, issue and closing datelines (in `dateline`), "For the …" lines, addresses, salutations, closings, signatures, "FINIS.", printer's lines ("(To be continued.)"), and the cover note to Gerry's Reply II.
   - **Put back** the three signatures that finish a sentence: Caesar I ("…followed by" / "Cæsar."), Landholder IV ("…number of the" / "Landholder."), and the Republican, which D1c drops anyway.
4. **Epigraphs**, because they are quotations:
   - Cato II (Addison), Caesar II, Landholder VI (Proverbs);
   - "Mans parturiens et ecce nascitur mus.", which is the Plain Dealer's motto.

   Precedent: `ROUSSEAU_PASS` (`parsers.py:244`). The Columbian Patriot's "Sic transit gloria Americana." and Aristides's Montesquieu motto sit inside Ford's title-page `p.header`, so they go with the title pages.
5. **The 1797 Fabius apparatus.** PG47110 prints the 1797 Wilmington pamphlet.
   - Exclude "The Editor to the Public". DHRC attributes it only to "the editor of the 1797 pamphlet edition".
   - Exclude every Fabius note absent from the 1788 *Pennsylvania Mercury* printing: 39, 40, 41, 42, 43, 44, 45, 49, 52, 53, 54, 55, 56, 57 and 60. The reason is "added in the 1797 edition"; 41, 42, 44, 49 and 54 are also Paine's words, extracts from *Rights of Man*.
   - Keep 46, 47, 48, 50, 51, 58 and 59, the 1788 notes (DHRC XVII, CC:693, CC:723).
   - The body text is still the 1797 revision (§3.5).
6. *(Not excluded; D5, owner decision 2026-12-13.)* The dedications are **kept** as the authors' own words: Noah Webster's to Franklin and Hanson's to Washington. See "Kept" below.
7. **Ford's brackets:**
   - Drop the 8 "[sic]" (7 in Agrippa, 1 in the Connecticut Landholder X).
   - Remove the brackets around his supplied words ("[but]", "[convention]", "[into]", "[by]") and keep the words.
   - For "[within?]" (Landholder VII), keep "within" and drop the "?", which is Ford's conjecture.
   - Pin every count.
8. **D1's three works**, under the named reason "outside G9 scope (owner decision D1)", so they show in the exclusion log with exact counts.
9. **Iredell's 11 "Answer." labels** and similar structural headings, under the reason "structural heading".

**Kept:**
- the postscripts (Agrippa XVIII, Williams, Landholder XI, the Plebeian);
- **the two dedications (D5)**, as the first paragraphs of their works, with no division, part or other structural label. A structural field would stop the reader's 40-paragraph ranges for these undivided pamphlets (`reader.py:165-171`).
  - **Noah Webster's.** It is set as title-page lines in capitals. Remove the six hidden `span.h` spacers first (B7), then join its lines into one paragraph, and pin its exact text in `tests/test_g9_books.py` so no "RECOMM…" spacer text survives. It must not be caught by the title-page rule: P's prototype excluded it as a title line, and that rule must exempt it.
  - **Hanson's**, to Washington, stays as printed.
  - Both are probably under integrity's 600-character minimum, so they are unlikely to become cards (measure in Phase 4).
- the authors' notes: 48 in PG47110 (79 less the 15 bracketed, footnote 38 and the 15 later Fabius notes) and 6 in PG31891;
- verse inside essays.

**Quotation voice.** Blocks that are wholly another writer's words get G8's "Quoted in …" voice (`VOICE_PREFIXES`):
- Iredell's quotations of Mason's objections (12 blocks);
- Belhaven's 1706 speech in Fabius VI;
- the constitution texts in Sydney;
- Agrippa's long extracts.

Inline quotations stay in the author's text, as in G8.

### 3.4 Reply chains (why both sides matter)

| Exchange | In G9 |
|---|---|
| Cato I → Caesar I → Cato II → Caesar II | all four |
| Mason's *Objections* → Iredell's *Answers* (point by point) and Landholder VI | all |
| Landholder VIII (to Gerry) → Gerry Reply I and Martin I → the Maryland Landholder X (to Martin) → Martin II–IV and Gerry Reply II | all (D3 keeps the hinge) |
| Agrippa ↔ Cassius (Ford's Cassius VI, which is DHRC's IV, answers Agrippa II) | both |
| A spurious "Landholder" piece (4 Feb 1788, which Ford says "another man" signed; not in G9) → William Williams → the Landholder's reply, printed after XI, disowning that piece | Williams and the reply |
| Randolph's *Letter* → the Plain Dealer | both |
| Jay's *Address* → the Plebeian's postscript | both |
| Brutus I → Pelatiah Webster | the reply only (Brutus is not in the corpus, D8) |
| Cato III cites Montesquieu VIII.16; Cato II–III cite Locke's *Second Treatise* §§172, 123; Marcus cites Federalist 24–26 and Montesquieu XI.6 | links into the existing corpus (verified by A in the corpus editions) |

D1's drops lose two minor links: Caution → Friend to the Constitution, and the Republican's cover note to Landholder X.

### 3.5 Printed dates and numbering (D12)

Ford's datelines are stored as printed in `dateline`. Each slip marked † below is also recorded in the new `date_corrected` and `date_note` keys (D12, §4.8); the others are notes in this plan only. Known slips:
- † Agrippa IV is printed "December 3" (Tue 4 Dec); † Agrippa XIII "January 14" (15 Jan); † Agrippa XVII "January 20", a Sunday (29 Jan).
- † Cato VI is printed "December 16" (13 Dec); † Countryman I "November 14" (15 Nov); † Countryman V "Tuesday, December 20" (20 Dec 1787 was a Thursday; the true date is not established, so it gets a `date_note` only).
- † Citizen of New Haven II was first printed 7 Jan 1788; Ford reprints a later printing (a `date_note` only: the printed date is right for that printing).
- Randolph's letter is dated "Oct. 10, 1787", though Ford's title says 16 October.
- Marcus first appeared in the *Norfolk and Portsmouth Journal*, and Fabius in the *Pennsylvania Mercury*, not where Ford says.
- DHRC numbers Cassius differently: its I–VI are Ford's III–XI (DHRC's VI is one essay in four installments, 14–25 Dec). Ford's Cassius I–II attack "Numa" in Massachusetts politics, not the Constitution.
- Fabius's body text is the 1797 revision, not the 1788 newspaper text. DHRC records that 1797 changed text, for example Fabius I's dateline.
- **Agrippa numbering.** The *Massachusetts Gazette* printed the essays unnumbered (DHRC IV:303), so Ford's numerals are his own. Modern editions (DHRC, Storing, Teaching American History) number them as follows:

| Ford's heading | Date | DHRC/Storing |
|---|---|---|
| XII, XIII, XIV | 11, 15, 18 Jan 1788 | XII (three installments) |
| XV | 22 Jan | XIII |
| second XV | 25 Jan | XIV, part 1. Ford omits part 2 (29 Jan); his text ends "(Remainder next Tuesday.)", which the printer's-line rule excludes |
| XVII | 29 Jan | XV |
| XVIII | 5 Feb | XVI |

Agora keeps Ford's numbering, which is the edition it holds. The readable line and the §6.1 clarification say so.

### 3.6 Source traps (all measured by S or P; each needs a pinned count test)

| Trap | Handling |
|---|---|
| No creator (B1) | per-work authors |
| `span.tei-pb` "[pg N]" between paragraphs raises "Unhandled selected text" (`parsers.py:1860-1864`) | decompose in `ford_prepare` |
| Note references glued to words ("Numa1", "Constitution.30") | add `fnanchor` to `#note_N` links in prepare; the digit leaves the text, the link registers |
| `dl.tei-list-footnotes` notes | convert to `div.footnote id=note_N` in prepare, so G8's note ownership and orphan check apply (`parsers.py:2180-2240`) |
| `tei-quote` in three layouts (verse groups, `p`, inline-only) | verse gets the poem class; inline-only becomes `p`; voice rule as §3.3 |
| PG47110 "[N]" page markers (316, 27 inside a word) | strip `\[\d+\]` for `ford_pamphlets` in `new_text`; rejoin the 27 split words; do **not** join Wilson's dash ("constitution- [26] that") |
| Coxe's apparatus before his heading (B6) | walk both ways from each `hr.full` |
| Hidden `span.h`, `h2.faux` (B7) | decompose `span.h`; `h2.faux` is a boundary only |
| Tables: ERRATA and CONTENTS use `colspan` (`table_text` raises at `parsers.py:502-518`); two brace datelines (Noah Webster, Fabius I) | ERRATA and CONTENTS are excluded before `table_text`; brace tables go to `dateline` |
| Agrippa XVIII's salutation marked up as a verse line | salutation rule runs before the verse rule |
| Short blocks (Sydney's paragraph-number lines, Fabius) | kept; they are embedded bare when under 200 characters, as today |
| Very long paragraphs (Martin up to 12,990 characters) | ordinary chunking |

## 4. Design on the G8 base {.page}

### 4.1 Authors (D2)

| Label (new `Author` value) | Works | `authorship` | `author_candidates` | `author_note` (printed in readings) |
|---|---|---|---|---|
| James Sullivan | cassius | attributed | James Sullivan | Attributed to James Sullivan; the letters were signed Cassius |
| James Winthrop | agrippa | attributed | James Winthrop; Elbridge Gerry | Attributed to James Winthrop; Elbridge Gerry has also been proposed |
| Elbridge Gerry | gerry_replies | — | — | — |
| Oliver Ellsworth | landholder | attributed | Oliver Ellsworth | Attributed to Oliver Ellsworth; the letters were signed A Landholder |
| Maryland Landholder | maryland_landholder | disputed | Daniel of St. Thomas Jenifer; Daniel Carroll; James McHenry; Oliver Ellsworth | Author disputed; Ford printed it among Oliver Ellsworth's letters, but it is probably by a Maryland writer |
| William Williams | williams_letter | — | — | — |
| Roger Sherman | countryman, citizen_of_new_haven | — | — | — |
| New York Cato | cato | disputed | George Clinton; Abraham Yates Jr.; John Williams | Author disputed; Ford credited George Clinton, which is unproven |
| New York Caesar | caesar | unknown | Alexander Hamilton | Author unknown; Ford credited Alexander Hamilton, which modern scholarship rejects |
| Abraham Yates Jr. | sydney | — | — | — |
| Samuel Chase | caution | attributed | Samuel Chase | Attributed to Samuel Chase |
| Luther Martin | luther_martin | — | — | — |
| Spencer Roane | plain_dealer | attributed | Spencer Roane | Attributed to Spencer Roane |
| Hugh Williamson | williamson_remarks | — | — | — |
| Mercy Otis Warren | columbian_patriot | — | — | — |
| Noah Webster | citizen_of_america | — | — | — |
| Melancton Smith | plebeian | attributed | Melancton Smith | Attributed to Melancton Smith |
| Pelatiah Webster | weakness_of_brutus | — | — | — |
| Tench Coxe | american_citizen | — | — | — |
| James Wilson | wilson_speech | — | — | — |
| John Dickinson | fabius | — | — | — |
| Alexander Contee Hanson | aristides | — | — | — |
| Edmund Randolph | randolph_letter | — | — | — |
| Federal Farmer | federal_farmer | disputed | Melancton Smith; Elbridge Gerry; Richard Henry Lee | Author disputed; Ford credited Richard Henry Lee, which is doubted; Melancton Smith and Elbridge Gerry have been proposed |
| George Mason | mason_objections | — | — | — |
| James Iredell | marcus | — | — | — |
| David Ramsay | civis | — | — | — |
| John Jay (existing) | jay_address | — | — | — |

**Label rules (check each in a test):**
- no quotation marks, parentheses, ": " or ";";
- never a rejected name;
- each label is one declared `Author` value;
- the pseudonym labels are place-qualified where the bare word names a Roman: "New York Cato" and "New York Caesar".

Ford's misattributions of accepted works (the Columbian Patriot to Gerry, Sydney to Robert Yates) appear only in the readable line (§5.4). The text carries no Ford name, because his apparatus is excluded.

**Never take an author from Ford's headings.** PG47110's `h2.faux` reads "Gerry, Elbridge." and "Lee, Richard Henry.", and PG31891's h1s say "Written By Alexander Hamilton". The profile uses its own key → label map.
- A test pins each Ford heading string next to its declared label, so a changed EPUB fails loudly.
- G8's "printed signature equals map" check is used only for signatures, never for Ford's headings.

### 4.2 Per-block authors and declared pairs

- Reuse `g8_work` as `g9_work`. It clears the locator keys, `dateline`, `section_title`, `ATTRIBUTION_KEYS` and `label_is_editorial` (`parsers.py:703-710`), then sets `work`, `work_id`, `author` and, from the §4.1 table, the three attribution keys.
- **`EXPECTED_PAIRS = {**G8_EXPECTED_PAIRS, **G9_EXPECTED_PAIRS}`.** It must be read at all four sites:
  - the undeclared-block raise, `:1753-1756`;
  - the per-work paragraph reset, `:2143`;
  - the final equality, `:2244-2247`;
  - any other `G8_EXPECTED_PAIRS` use (grep).
- At `:2143`, without the change, G9 paragraphs would not count from 1 per work.
- **The creator check (`:1706-1712`)** is relaxed only when `source_id in G9_EXPECTED_PAIRS`. `:1709` reads `creators[0][0]`, which raises `IndexError` on the empty list, so guard it too, and leave the source-level author `None` at `:1711`; every block's author comes from `g9_work`. A test proves that another source with no creator still raises.
- **Signatures** are exact per-work sets. A known G9 signature found in another work raises, as Novanglus does (`:872-879`). Variants are pinned ("A citizen of New York.", "GEO. MASON.").
- **Notes** inherit the attribution keys, which are not in `BLOCK_ONLY_METADATA` (`:297-298`).
- **Two new constants**, `G9_TITLES` (key → title) and `G9_EXPECTED_PAIRS`, sit next to `G8_TITLES` (`:45`) for the reader, the reading table and the tests.

### 4.3 The locator note (generalised from `parsers.py:2151-2154`)

A helper `attribution_locator_note(profile, state)`:
- For `profile == 'federalist'`, it returns exactly today's two strings. The Federalist locators must stay byte-identical; the `g8_hashes.json` guard proves it.
- For a G9 work with `authorship`, it returns the short form, inserted after the division as today:

| `authorship` | Locator example |
|---|---|
| attributed | `Agrippa IV (attributed to James Winthrop), paragraph 3 (edition-specific)` |
| disputed | `Cato III (authorship disputed: George Clinton, Abraham Yates Jr. or John Williams), paragraph 2 (edition-specific)` |
| unknown | `Caesar I (author unknown; not Alexander Hamilton), paragraph 1 (edition-specific)` |

- **Every G9 work with `authorship` has a `division`.** One-letter works use their printed heading: "Caution", "A Plain Dealer", "Landholder X". The Plebeian uses "Address" and "Postscript". The helper raises a clear error if a division is missing; today's code would raise `KeyError` (B4).
- `locator.split(" (")[0]` still yields the bare division label, as for "Federalist No. 49".
- `ask.py` tells the answer model to copy the whole locator (`ask.py:31`, `:110`), so the note travels into citations, as G8's does.

### 4.4 Units and labels (D3, D4)

- `division` is the printed heading, normalised, for example:
  - "Cassius IV", "Agrippa XII", "Landholder VII";
  - "Reply II", "Cato III", "Caesar I", "Sydney II", "Luther Martin V";
  - "Letter II" (Fabius, Federal Farmer), "Number III" (Coxe), "Objection VII" (Iredell).
- Newspaper part numbers ("Number I." inside Martin's letters) go to `part`.
- **No integer `chapter` or `section`**, as in G8, so the named-chapter path never fires (`chapter_evidence.py:133`).
- **Agrippa.** The second "XV." (*Massachusetts Gazette* No. 403, 25 Jan 1788) gets `division = "Agrippa XV [second, 25 January 1788]"` and `label_is_editorial = True`. Nothing else shifts. The label has no " (", so `split(" (")[0]` stays unique.
- **Landholder X.** The *Maryland Journal* letter of 29 Feb 1788 ("To the Honourable Luther Martin, Esq.") switches `g9_work` to `maryland_landholder` at its heading. The next heading switches back to `landholder`. Ellsworth's series then has one X (the *Connecticut Courant*, 3 Mar 1788).
- **Ids.**
  - `block_id = work_id + ":" + sha256(f"{work_id}:{href}:{position}")[:20]` (`parsers.py:1757-1758`).
  - Labels and exclusion rules never move an id, because excluded blocks keep their position.
  - Work keys do move ids, and so does anything in `ford_prepare` that adds or removes elements. **Freeze the keys and `ford_prepare` before writing G9's own golden (Phase 5).**

### 4.5 Titles

**Rules, each a test:**
- ASCII only ("Caesar", not "Cæsar");
- at least two words;
- unique;
- not a substring of any other title, old or new (the only existing pair is the two *Will to Believe* titles);
- no ": ", " (" or "[";
- no possessive "'s" and no "from". `chapter_evidence._work_scope_is_clear` treats both as scope words, and the review's offline run of the title-as-phrase sweep failed three earlier drafts on exactly these;
- not a near-copy of a famous different work (hence "The Letters of Cato to the Citizens of New York", not "The Letters of Cato", which is nearly *Cato's Letters*).

| Key | Title |
|---|---|
| cassius | The Letters of Cassius |
| agrippa | The Letters of Agrippa |
| gerry_replies | Replies to the Strictures of a Landholder |
| landholder | The Letters of a Landholder |
| maryland_landholder | A Letter of the Maryland Landholder to Luther Martin |
| williams_letter | A Letter to the Landholder on Religious Tests |
| countryman | The Letters of a Countryman |
| citizen_of_new_haven | The Letters of a Citizen of New Haven |
| cato | The Letters of Cato to the Citizens of New York |
| caesar | The Letters of Caesar |
| sydney | The Letters of Sydney |
| caution | A Letter of Caution |
| luther_martin | The Letters of Luther Martin |
| plain_dealer | The Letter of a Plain Dealer |
| williamson_remarks | Remarks on the New Plan of Government |
| columbian_patriot | Observations on the New Constitution and on the Federal and State Conventions |
| citizen_of_america | An Examination into the Leading Principles of the Federal Constitution |
| jay_address | An Address to the People of the State of New York on the Subject of the Constitution |
| plebeian | An Address to the People of the State of New York Showing the Necessity of Making Amendments |
| weakness_of_brutus | The Weakness of Brutus Exposed |
| american_citizen | An Examination of the Constitution for the United States |
| wilson_speech | Speech on the Federal Constitution |
| fabius | The Letters of Fabius |
| aristides | Remarks on the Proposed Plan of a Federal Government |
| randolph_letter | Letter on the Federal Constitution |
| federal_farmer | Letters of the Federal Farmer to the Republican |
| mason_objections | Objections to the Proposed Federal Constitution |
| marcus | Answers to the Objections of Mr. Mason |
| civis | An Address to the Freemen of South Carolina |

Check by test, not by eye:
- "The Letters of a Landholder" against Williams's title;
- "Letter on the Federal Constitution" against "Speech on the Federal Constitution";
- "An Examination of the Constitution for the United States" against all old titles (Coxe's title page reads "…for the United States of America").

Extend the title-as-phrase sweep (`tests/test_g8_books.py:154-165`) to these 29. If any title fails a rule, change it in Phase 1 and record why.

### 4.6 `ford_prepare` and the profiles

There are two profiles, `ford_essays` (pg31891) and `ford_pamphlets` (pg47110), in `PROFILES` and `NEW_PROFILES` (`parsers.py:21-43`).

**`ford_prepare` runs after `clarkson_prepare` (`:1780-1781`) and:**
1. decomposes `span.tei-pb` and `span.h`;
2. adds `fnanchor` to `#note_N` links;
3. turns the `dl` notes into `div.footnote`;
4. renames inline-only `tei-quote` to `p`;
5. tags Ford's apparatus by walking both ways from each `hr.full`.

It is frozen before Phase 5 (§4.4).

**The head and tail state machines** handle each letter's anatomy:
- head: masthead, then issue dateline, then "For the …", then number, then salutation, then epigraph;
- tail: closing, then signature, then closing dateline.

Each exclusion has a named reason. Phase 1 pins the per-work count for every reason, as G8 pinned the 85 papers.

**Items P left open, which Codex finishes and pins:**
- Gerry's closing dateline without a signature, and his "To the Public.";
- the Landholder IV/V and New Haven I/II subtitles;
- datelines printed before signatures;
- other letter closings;
- the Plain Dealer's motto;
- Hanson's unquoted Constitution extracts (no voice).

**The voice rule.** A whole block that is ≥90% quotation gets "Quoted in" voice, as in P's prototype. Apply it through `block_voice` (`:1444-1477`) only for the two Ford profiles.

### 4.7 Corrected dates (D12, owner decision 2026-12-13)

**Two new metadata keys, set only on G9 blocks:**
- **`date_corrected`**: an ISO date string (`"1787-12-04"`), set only where DHRC or a weekday calculation establishes the true date.
- **`date_note`**: one short sentence, for example "Printed as Monday, December 3; the issue appeared Tuesday, December 4, 1787 (DHRC)."

`dateline` keeps the printed text unchanged.

**Data.** A small table in the G9 block of `parsers.py`, `G9_DATE_CORRECTIONS`, keyed by (work key, division). It holds exactly the † rows of §3.5:

| Work, division | `date_corrected` | `date_note` |
|---|---|---|
| agrippa, Agrippa IV | 1787-12-04 | printed "December 3" |
| agrippa, Agrippa XIII | 1788-01-15 | printed "January 14" |
| agrippa, Agrippa XVII | 1788-01-29 | printed "January 20", a Sunday |
| cato, Cato VI | 1787-12-13 | printed "December 16" |
| countryman, Countryman I | 1787-11-15 | printed "November 14" |
| countryman, Countryman V | — | the printed weekday "Tuesday" is wrong: 20 Dec 1787 was a Thursday; the true date is not established |
| citizen_of_new_haven, Citizen of New Haven II | — | first printed 7 Jan 1788; this text is from a later printing |

**Rules:**
1. **Codex checks every row against DHRC before Phase 1 ends.** DHRC is cited in A's report. A row that cannot be confirmed is dropped, not guessed. Cassius I–II and William Williams's date are UNVERIFIED and stay out unless confirmed.
2. **Scope.** The keys are set in `g9_work`'s letter-heading step and cleared at every new heading, exactly like `dateline`. Notes inherit them (they are not in `BLOCK_ONLY_METADATA`).
3. **No G8 block ever gets them.** The §4.8 guard proves this, since G8 record hashes must stay identical. The existing `g8_work` clear list is not edited.
4. **Nothing else reads them yet.**
   - They do not enter `embedding_text`, which uses author, work, division, book, part, chapter title, heading and section title (`embedding_input.py:6-14`). So embeddings and costs are unchanged.
   - They do not enter locators, and `reader.translation_source` does not print them.
   - Plain string values pass `ingest.validate_records` (`ingest.py:158-162`). They are stored in each chunk's metadata for later use, for example by the debate feature.
5. **Tests in `tests/test_g9_books.py`:** the exact set of (work, division, `date_corrected`, `date_note`) on G9 blocks equals the table; every value is a string and `date_corrected` parses as an ISO date; no block outside `pg31891:`/`pg47110:` has either key.

### 4.8 The preservation guard (no allowance)

G9 is purely additive. **Phase 0, on `main` and before any parser edit**, writes four goldens with the recipe in `reports/g8-integration/phase0.py`:

| Golden | Contents |
|---|---|
| `tests/golden/g8_embedding_hashes.json` | `embedding_hash` for all 26,911 records |
| `tests/golden/g8_exclusions.json` | exclusion reports for all 49 sources |
| `tests/golden/g8_reader_hashes.json` | reader digests for all 66 titles: the estimate and the source text built with **`reader.translation_source(batch)`**, as the live guard does (`tests/test_g8_books.py:69`). G8's `phase0.py` digests a plain join, which would miss the labelled path that G9 edits (the Federalist and the Debates) |
| `tests/golden/g9_sources.json` | the two Ford sha256 values |

`test_g9_keeps_every_g8_record_and_embedding` then requires:
- every G8 record byte-identical (`g8_hashes.json`), every embedding input identical, every exclusion log identical, and every old reader digest identical;
- new ids only under `pg31891:` and `pg47110:`.

**There is no allowance.** Any difference stops the work.

## 5. Changes by file {.page}

### 5.1 `parsers.py`

- `PARSER_VERSION = "10"`.
- The new profiles, constants and functions: §§4.2–4.6; `G9_DATE_CORRECTIONS` and the two date keys (§4.7).
- `new_text` strips "[N]" for `ford_pamphlets`; `block_voice` gets the G9 rule.
- The relaxed creator check, `EXPECTED_PAIRS` at every site, and the generic locator note.
- The G9 note branch and body hook (`:1940-1973`); G9 note labels are the printed note numbers (`:2225-2229`).
- P's prototype is a reference, not a base: `$S9/work-P/out/prototype.diff` and `scripts/g9_block.py`. Its four placeholder attributions and Ford-based authors must not be copied.

### 5.2 `ingest.py`

- **`WORKS`** gains two rows:
  - `{"file": "pg31891-images-3.epub", "profile": "ford_essays", "works": 15}`;
  - `{"file": "pg47110-images-3.epub", "profile": "ford_pamphlets", "works": 14}`.
- **`QUESTIONS`** gains 29 entries, one per `work_id`, each naming its label's person or pseudonym. Drop the prototype's placeholders.
- **The manifest.** It already hashes `parsers.py` and `PARSER_VERSION` (`ingest.py:177-185`). If Codex moves G9 data to a new module, add that module to the hash, with a test that editing it changes the namespace.
- `config.py:11` changes only at activation (Phase 9).

### 5.3 `philosophy_query.py` ⚑: `Author` only

Add these 27 values to `Author` (`:66-76`), and nothing else:

> James Sullivan, James Winthrop, Elbridge Gerry, Oliver Ellsworth, Maryland Landholder, William Williams, Roger Sherman, New York Cato, New York Caesar, Abraham Yates Jr., Samuel Chase, Luther Martin, Spencer Roane, Hugh Williamson, Mercy Otis Warren, Noah Webster, Melancton Smith, Pelatiah Webster, Tench Coxe, James Wilson, John Dickinson, Alexander Contee Hanson, Edmund Randolph, Federal Farmer, George Mason, James Iredell, David Ramsay

- **The rule.** The additions are the distinct `author` values of the new records, less those already declared. `tests/test_query_lists.py:36` enforces it. If an owner decision changes a label, this list follows.
- **Substring safety.** `test_every_listed_title_is_a_corpus_title_by_that_author` matches declared names **as substrings** of a line's author part (`tests/test_query_lists.py:44`). No new name contains, or is contained in, another declared name. Keep a test for that.
- **Guards.** Both guards learn exactly these 27, each with a mutation test showing that a 28th unlisted name, or any other edit, still fails:
  - `tests/test_g8_reading.py:136-149` (`graph_changes`, against 1194b67): add a `g9_authors` set beside `authors` and remove it the same way;
  - `tests/test_montesquieu_review.py:153-163` (`_graph_wiring_dumps`, against 80b4490): a third `g7_authors |= {…}` line.
- **Not changed:**
  - the `authors` field description;
  - the scope strings;
  - `translate()`, `retrieve_author`, `grade_documents` and the edges.

  `translation_source` is already imported (`:41`), and the reading table is reached through `resolve_section_request`, which the node already calls.

### 5.4 Prompts (D6, D8)

**`system_prompts/classify_request.md`**

1. **Twenty-nine readable lines**, inserted **inside** the contiguous "- " block after the last line ("- Abraham Lincoln: The Second Inaugural Address", `:142`). The parsers stop at the first non-"- " line (`tests/test_query_lists.py:23-26`). Each is `Label: Title (aliases…)`.
   - The aliases give the pseudonym and the years.
   - For a work with `authorship`, the aliases also give the doubt ("attributed to Winthrop"; "author disputed; Ford credited George Clinton").
   - For the Columbian Patriot and Sydney, they give Ford's error ("this edition credits Elbridge Gerry"; "this edition credits Robert Yates").
   - Start from R's validated lines (`$S9/work-R/g9_lines.txt`). Change the author parts to §4.1's labels and the titles to §4.5's. Make Agrippa's note "this edition heads two letters XV; its numbering differs from DHRC and Storing".
2. **Five rule bullets** after the collision list (`:213-226`), from R's draft (`$S9/work-R/g9_rules.txt`) rewritten for §4.1's labels:
   - **Pseudonyms → labels.**
     - Cassius → James Sullivan; Agrippa → James Winthrop; the Landholder → Oliver Ellsworth.
     - The Maryland Landholder's letter to Luther Martin → Maryland Landholder.
     - A Countryman (*New Haven Gazette*, 1787), A Citizen of New Haven → Roger Sherman. The New York "A Countryman" (Hugh Hughes; DeWitt Clinton, who answered Caesar) is not in the corpus.
     - Cato (New York, 1787–88) → New York Cato; Caesar (New York, 1787) → New York Caesar, never Alexander Hamilton.
     - Sydney → Abraham Yates Jr., never Robert Yates.
     - Caution → Samuel Chase; A Plain Dealer → Spencer Roane.
     - the Columbian Patriot → Mercy Otis Warren, never Elbridge Gerry.
     - A Citizen of America → Noah Webster; A Citizen of New-York (1788) → John Jay; the Plebeian (also "Melancthon") → Melancton Smith; A Citizen of Philadelphia → Pelatiah Webster; An American Citizen → Tench Coxe.
     - Fabius → John Dickinson; Aristides → Alexander Contee Hanson; the Federal Farmer → Federal Farmer; Marcus → James Iredell; Civis → David Ramsay.
     - **A question naming a person Ford credited but the corpus does not use** (George Clinton, Robert Yates, Richard Henry Lee) as the author of these works gets the work's label, with the doubt stated in `reason`. A question about that person otherwise goes to `other_thinkers`.
   - **Namesakes go to `other_thinkers`:**
     - Cato the Elder and the Younger, Addison's *Cato*, *Cato's Letters*;
     - Julius Caesar;
     - Marcus, Menenius and Cornelius Agrippa; Herod Agrippa;
     - Algernon and Philip Sidney. Abraham Yates's own "Sidney" pieces in the *Albany Gazette* (1788) are not in the corpus;
     - Fabius Maximus and "the American Fabius" (Washington); Marcus Aurelius, Cicero, Marcus Brutus, Aristides the Just, Gaius Cassius, Cassius Dio.

     Ordinary words (a republican, a landholder, a citizen) are not pseudonyms.
   - **Brutus (D8).** Brutus, Centinel, the later Federal Farmer letters and the state ratifying debates are not in the corpus. Never map Brutus to Yates or Sydney. Put Brutus in `other_thinkers` only when the question asks what Brutus argued. *The Weakness of Brutus Exposed* is Pelatiah Webster's.
   - **Surnames.**
     - Webster in this context means both Websters (not Daniel).
     - Smith still means Adam Smith (`:216`); Melancton Smith only when named, or as the Plebeian.
     - Luther Martin is not Martin Luther.
     - Chase is not Salmon P.; Sherman is not W. T.; Winthrop is not John (1630); Williams is not Roger.
     - Wilson means James Wilson; Warren means Mercy Otis Warren; Randolph means Edmund Randolph.
     - Dickinson's *Letters from a Farmer in Pennsylvania* are not the Federal Farmer.
     - "James" in James Wilson, James Winthrop, James Sullivan and James Iredell is a first name (`:218`).
   - **Groups (D7, Option A).** A question about a side (the Federalists, the Anti-Federalists, the supporters or opponents of the Constitution) that names no writer: leave `authors` empty and keep the group out of `other_thinkers`. When it names writers, return only those.
3. **Unreadable examples** (`:148-161`): add Brutus, Centinel and *Cato's Letters*.

**Hazards to test** (`tests/test_section_labels.py:248-273`, `test_query_lists.py`):
- No alias may contain a scope phrase such as "part N", "chapter N" or "section N".
- No "- " line may contain ": " followed by a short-name title, except at the author split.
- No short name may be a bare common word ("Caution", "Letters").
4. **Size.** The prompt grows by about 1,800 tokens, from about 4,400 to 6,200 (R, o200k), which adds about $0.0014 a classifier call.

**Not changed:**
- `ask.py` and its quiz prompt;
- `translate_prose.md` (R: G8's paragraph already covers labels and quoted opponents; its freeze test, `tests/test_montesquieu.py:67-87`, needs no new allowance);
- `rewrite_question.md` ("17th to 19th century" covers 1787–88).

### 5.5 `reader.py` and `translation_requests.py`

- **`reader.py:13`.** `LABELLED_TRANSLATION_TITLES` becomes the G8 pair plus these G9 titles:
  - Iredell's *Answers*, which needs speaker labels for its 12 quoted objections;
  - every G9 title whose blocks carry `authorship` (cassius, agrippa, landholder, maryland_landholder, cato, caesar, caution, plain_dealer, plebeian, federal_farmer), so the "[Attribution: …]" line reaches the reading, as for Federalist 49–58.

  Membership is per title, so old titles are untouched (the §4.8 reader golden proves it).
- **`translation_requests.py`.** Add `_resolve_g9_unit`, called right after `_resolve_g8_unit` in `resolve_section_request` (`:406-408`).
  - It returns `None` for every non-G9 title, and G8's function is left untouched.
  - It is data-driven: units are parsed from the section labels.
  - It keeps G8's discipline: the reader's question beats the classifier, one unit at a time, and leftover words refuse.
  - Forms: §6.1.

### 5.6 Integrity (§8 for the reasons)

| File | Change |
|---|---|
| `integrity/integrity.toml` | Denylist entries for the 4 works whose `authorship` is "disputed" or "unknown" (`work_id = "pg31891:cato"`, `locator_regex = "^"`, a reason each), **appended after the existing entries**, so `hits[0] == 4` in `test_each_denylist_entry_hits_real_paragraphs` stays Locke's. `[authors."…"]` entries per §8.3. `default_count` = the measured eligible-author count |
| `integrity/common/settings.py:53`, `integrity/tests/test_builder_build.py:70` (and the comment at `:215`), `tests/test_g8_validation.py:27`, `integrity/MANUAL.md:103` and `:498`, `integrity/README.md:17` | the same count. Also `integrity/tests/test_builder_build.py:216`, `len(s.plan) == 39`, which becomes the count + 6 (the default false-premise cards) |
| `integrity/builder/attribution.py:27-50` (`NAME_CUES`) | Gerry: "Landholder", "Mr. Martin"; Luther Martin: "Landholder"; Iredell: "Mason"; Pelatiah Webster: "Brutus". Keys NFC; test in the style of `integrity/tests/test_g7_settings.py:35-39` |
| `integrity/builder/prompts/drafter_v2.md:11`, `drafter_false_premise_v2.md:13` | A date entry for **each eligible** G9 author and no others. The test requires exactly one entry per eligible author (`test_builder_real_corpus.py:91-105`). Use full names where eligible surnames collide ("Noah Webster 1787", "Pelatiah Webster 1787"). "Smith" may stay while Melancton Smith is not eligible. Write "Abraham Yates Jr. 1788" in full: the test's surname for this label is "Jr." |

### 5.7 Scripts and tests

| What | Change |
|---|---|
| `scripts/classifier_check.py` | add `G9_CHECKS` and a `--g9` flag beside `--g8` (`:79-92`, `:135`); `G8_CHECKS` stays (its test pins 12 rows) |
| `scripts/replay_retrieval.py` | run with `--sheet integrity_data/sheets/sheet-v008.json --new-sources pg31891,pg47110 --expected-new-works 29` (the defaults are v002 and G6's sources, `:154`). It replays non-holdout answer cards only. Probe every G9 (work, author) pair, with the short works' short top-k declared |
| `scripts/translation_spot_check.py` | G9 rows: Iredell's Objection III (speaker labels), Cato I (attribution line) |
| `tests/test_g9_books.py` (new) | per work: pairs, labels, the attribution keys and locator notes, Ford's heading strings pinned beside the labels (§4.1), signatures, per-reason exclusion counts, notes and their owners, the Agrippa and Landholder relabelling, no integer `chapter`/`section`, no Ford text (no "P. L. F.", "—Ed.", "[pg", "[N]"), title rules (§4.5), label rules (§4.1), the creator-check scope |
| `tests/test_g9_reading.py` (new) | §6.1's table; "every G9 label copied whole opens its own section" (as `test_g8_reading.py:127-134`); the labelled-title set |
| `test_g9_keeps_every_g8_record_and_embedding` | §4.8 |
| `tests/test_section_labels.py:54-57` | skip G9 titles as G8's are skipped; keep `(65 + 61, 3)` at `:83` |
| `tests/test_g8_books.py:18`, `:32`, `:35` | allow the `pg31891:`/`pg47110:` prefixes; pin the non-G9 subset at 26,911 |
| `tests/test_corpus_upgrade.py:15-16` (used at `:40`, `:48`, `:56`), `:29-33`; `tests/test_montesquieu.py:52` | add the prefixes; repoint the golden to `g9_hashes.json` once generated (Phase 5) |
| Hard-coded counts | `tests/test_g2_corpus.py:31-32` (chunks, blocks); `tests/test_epub_pipeline.py:179` (51 sources, 101 works); `tests/test_work_title_names.py` (lines = catalogue = 95); `integrity/tests/test_builder_real_corpus.py:52` (paragraphs), `:87-88` (voiced blocks and EL-voice-only), `:45` (seams). **Remeasure, never guess** |
| Denylist tests | a G9 test pinning each new entry's exact hit count and 0 eligible (as `tests/test_g8_validation.py:23-26`), plus the invariant **no eligible paragraph carries `authorship` "disputed" or "unknown"**. Integrity's `Paragraph.meta` keeps only `OPTIONAL_FIELDS` (`integrity/builder/corpus.py:19-21`), so join each eligible paragraph's `block_id` to `prepare_records()` chunk metadata. Assert that the set of **G9** blocks (ids under `pg31891:`/`pg47110:`) whose `authorship` is "disputed" or "unknown" is non-empty and equals the blocks of the 4 denied works. Also assert that at least one "attributed" block is eligible (D9). Corpus-wide, the pg1404 papers that G8's entry denies keep their own pins. That way the test cannot pass vacuously |

## 6. Reading and modernization {.page}

### 6.1 The G9 unit table (`_resolve_g9_unit`)

| Request | Result |
|---|---|
| "Agrippa IV", "Agrippa No. 4", "the fourth letter of Agrippa", "Agrippa's fourth letter", "Cato III", "The Landholder, VII", "Federal Farmer, Letter II", "Fabius VII", "Luther Martin's third letter", "Iredell's answer to Mason's third objection", "the Plebeian's postscript" | that unit |
| "Agrippa XV" | Ford's XV (22 Jan) only, with no added note: a `matched` result carries no message (`philosophy_query.py:243`). The readable line's alias discloses the second XV, which opens with "Agrippa XV, second", "the second Agrippa XV" or "the Agrippa of 25 January" |
| "Agrippa XVI" | fixed clarification: "This edition follows Ford's numbering, which has no XVI. The letter of 25 January is headed a second XV, and the essay modern editions number XVI is Ford's XVIII." |
| "Landholder X" | Ellsworth's Connecticut X only, with no added note. The Maryland letter has its own readable line and title |
| "the Maryland Landholder", "the Landholder's letter to Luther Martin" | the Maryland work (whole) |
| "Federal Farmer VI" | fixed refusal: "This edition prints only Letters I–V of the Federal Farmer (1787)." |
| "Agrippa XIX", "Cato VIII" and other out-of-range numbers | fixed refusal naming the range |
| "Agrippa IV and V", "…except the last paragraph", a classifier conflict | clarification (one unit at a time) |
| "I want to read Agrippa IV" | Agrippa IV (a pronoun "I" is never a numeral) |
| "Translate the Letters of Agrippa I accept the cost" | the whole work (the confirmation phrase is stripped first) |
| "Translate Agrippa" | the whole work, with the cost warning |
| a work with no printed parts (the Columbian Patriot, Jay, Hanson, Randolph and others) | 40-paragraph ranges, as for Lincoln's speeches (`reader.py:165-171`); "Paragraphs 1–40" works through F0-1 |

Ordinals equal printed numerals, and a bare numeral never resolves. **No row attaches a message to a `matched` result.** `translate()` shows a message only for a selection that did not match (`philosophy_query.py:243-244`), so anything the reader must be told is either a clarification (nothing is translated) or part of the readable line. Otherwise `translate()` would need an edit, which this plan does not allow.

**Units and sections.**
- If a G9 unit ever spans several reader sections, a unit request opens all of them.
- A request that copies one section label whole opens only that section, as `test_g8_reading.py:127-134` requires for G8. The unit table checks for an exact section label first.
- Luther Martin III–VI each hold one "Number" part (I–IV), so each is one section, for example "Luther Martin III, Number I".
- `tests/test_g9_reading.py` pins both rules.

### 6.2 Speaker labels and costs

- For labelled titles (§5.5), batches break at each change of (author, division, part). Each batch carries "[Source: …]", plus "[Attribution: …]" when `authorship` is set. Quotation-voice blocks are marked "[Source quotation in …'s text: …]" (`reader.py:325-343`).
- **Cost warnings** (over 30,000 characters) will fire for:
  - Federal Farmer Letter III (35.5k characters);
  - the Columbian Patriot's first range (46.8k);
  - the Plebeian's Address.

  That is the existing behaviour, not a bug.
- One failed batch voids a long reading (`philosophy_query.py:264-267`), as today.

## 7. Routing and answers {.page}

### 7.1 How G9 questions route (no graph change)

| Question | Route |
|---|---|
| "What did Agrippa say about the size of a republic?" | Agrippa → James Winthrop, filtered search; `reason` notes the attribution |
| "How did Iredell answer Mason on the Senate?" | both authors, two filtered searches |
| "Did Hamilton write Caesar?" | New York Caesar (and Alexander Hamilton if named); the locator and readable line carry "not Alexander Hamilton" |
| "What did Brutus argue about the judiciary?" | Brutus in `other_thinkers` → web (D8) |
| "How did Webster answer Brutus?" | Pelatiah Webster (and Noah Webster under the "Webster" rule); Brutus is not added unless asked what Brutus argued |
| "What did the Anti-Federalists say about a bill of rights?" | no authors, so one unfiltered search (D7 Option A); the top 8 may mix sides |

### 7.2 Why Option A for groups

R ran the real compiled graph with fake clients. Each named author is one `Send` (`philosophy_query.py:159`) with k=8, and grading is sequential (`:317-334`). For 15 authors that is 120 grader calls in a row and 120 passages to the answer model: about $0.16–0.24, and minutes of latency (UNVERIFIED).

Nothing in the graph caps authors. Option A bounds a group question to one search by prompt alone. Its cost is that the top 8 are not balanced by side, and the answer model may not label sides from outside knowledge.

Options B (three named representatives per side) and C (side labels plus `$in`) are in §11.

### 7.3 Known limits after G9 (pre-existing behaviour G9 meets)

1. **Three relevant passages before generation** (`philosophy_query.py:354`). Short works will often go rewrite, then web, for narrow questions, as the G8 Second Amendment trial did:
   - Chase, 5 chunks;
   - Roane, 6;
   - Williams, 6;
   - the Maryland Landholder, about 9;
   - Mason, 11;
   - Wilson, 11.
2. **Forced web** for names outside the corpus (Brutus, Julius Caesar, *Cato's Letters*). Tavily has no timeout.
3. **The `<responseAnswer>` wrapper** echo (G8 Phase 9).
4. **Only the first `sections_to_translate` entry is read** (`:209`). G9's table asks for clarification on two units instead.
5. **Novanglus and Massachusettensis letters still use the paid section chooser.** Not changed by G9.
6. **John Jay's filtered searches** now mix the Federalist with Jay's *Address* (45 chunks against 76). Both are his. The Phase 7 replay checks his two G8 cards.

## 8. Integrity and cards {.page}

### 8.1 Re-anchoring the old cards: after activation, not in Phase 0 (free)

**The problem.** 168 v008 anchors still carry the G7 `corpus_version`, and the 15 G8 cards carry G8's. Mechanical grading trusts block ids only when the anchor's version matches the retrieved one; otherwise it falls back to text with a warning (`integrity/quiz/grading/mechanical.py:34-41`).

**Why not Phase 0.** G8 re-anchored in Phase 0, and the review dry-ran the same step on a copy of v008: it gives 168 re-anchored, `corpus_version` only. But it would stamp the cards with G8's version, and G9's activation makes all 183 mismatch again. So:

- **Phase 0:** no `--apply`. Run only the plain `sheet check` (183 ok) on `main` and on `corpus-g9`. G9's own cards (Phase 8) are built on the G9 corpus, so they carry its version from the start.
- **Phase 9, after activation, on `main`:**
  1. Dry-run `sheet check --apply` on an isolated copy (`load_settings({'paths': {'data_dir': tmp}})`). Assert that exactly the 183 old cards re-anchor, that only `corpus_version` changes, and that the 15 G9 cards are untouched.
  2. Run `python -m integrity sheet check --apply`. It publishes v010 at once (`handlers_sheet.py:62-73`).
  3. Set the sheets back to 0444.
  4. Commit.
- **Never run `--apply` on `corpus-g9` before activation.** It would stamp the not-yet-live G9 version.

### 8.2 Eligibility (D9)

**Deny cards for every G9 work whose author is disputed or unknown** (`authorship` "disputed" or "unknown"). That is 4 work-level entries: maryland_landholder, cato, caesar, federal_farmer.

**The 6 "attributed" works stay card-eligible (owner decision D9, 2026-12-13):** cassius, agrippa, landholder, caution, plain_dealer, plebeian.
- Their cards name the pen name, not the person (§8.3). A card question then never states a probable attribution as fact.
- The card's `author` field is still the corpus label, and the reading shows the "attributed to" note.
- This departs from G8, whose pg1404 entry denies every paper with `authorship`, joint or disputed. That entry is unchanged.

**The entry form**, from the G8 precedent, uses `re.search`. A missing regex raises in `test_each_denylist_entry_hits_real_paragraphs`.

```toml
[[eligibility.denylist]]
work_id = "pg31891:cato"
locator_regex = "^"
reason = "authorship disputed (Ford's George Clinton is unproven): no integrity cards"
```

**Consequences:**
- **Eligible G9 authors.** At most these 23, plus John Jay (already counted):
  - **accepted (17):**
    - Elbridge Gerry, William Williams, Roger Sherman, Abraham Yates Jr., Luther Martin, Hugh Williamson;
    - Mercy Otis Warren, Noah Webster, Pelatiah Webster, Tench Coxe, James Wilson, John Dickinson;
    - Alexander Contee Hanson, Edmund Randolph, George Mason, James Iredell, David Ramsay;
  - **attributed (6):** James Sullivan, James Winthrop, Oliver Ellsworth, Samuel Chase, Spencer Roane, Melancton Smith.

  Williams, Chase and Roane may have no eligible paragraph: I counted 1, 3 and 4 in the length window.
- **`default_count`** = 33 + the measured number of those with at least one eligible paragraph (≤ 56). Pin it where §5.6 lists.
- **Never run `integrity build` without `--count`.**
- **The strata test** (`test_builder_real_corpus.py:48-61`) needs no change:
  - The 4 denied labels have no eligible paragraphs, so they are skipped. Every attributed label has one work, so it has no all-denied stratum.
  - The only eligible authors with two works are Sherman (two accepted series) and Jay (Federalist, *Address*); each work must have at least one eligible paragraph.
  - If the measurement shows an eligible author with an all-ineligible work, stop and ask. Do not edit the test.
- **The date-list test** iterates eligible authors only, and requires `len(entries) == len(authors)`. So add entries for exactly the eligible G9 authors, after measuring (Phase 4). Adam Smith and Melancton Smith are now both eligible, so the test requires full names: change "Smith 1759-76" to "Adam Smith 1759-76" and add "Melancton Smith 1788". That string is not pinned elsewhere; `integrity/tests/test_g7_settings.py:48` pins only Harriet Taylor Mill and William James.

### 8.3 Names

**HC9** checks the label's last word unless `question_name` is set (`integrity/builder/checks.py:42-63`, `:137-138`).

**Set `question_name` (full name) for the eligible labels whose last word collides or isn't a name:**
- Abraham Yates Jr. (else "Jr.");
- Noah Webster and Pelatiah Webster;
- Luther Martin (else "Martin");
- James Wilson;
- William Williams;
- Mercy Otis Warren;
- Samuel Chase (Lincoln's texts mention Salmon P. Chase; "Caution" is a common noun, so never use it as a name).

**For the attributed authors with cards, set `question_name` to the pen name:**
- James Winthrop → "Agrippa";
- James Sullivan → "Cassius";
- Oliver Ellsworth → "Landholder";
- Melancton Smith → "Plebeian".

The drafter is then told "It names the author as Agrippa" (`drafter_v2.md:7`), and HC9 requires that word.
- The quiz still finds the passage: its retrieval is unfiltered, and every stored chunk's embedding text begins with the author and the work title ("…The Letters of Agrippa…").
- I's simulation showed that a pen-name question fails HC9 *without* this setting; with it, the pen name is exactly what HC9 checks.
- Codex verifies both in the `--dry-run` preview (Phase 5).

**Set `quoted_text_is_other_speaker = true`** for Elbridge Gerry (his *Replies* quote the Landholder), Luther Martin, James Iredell, Abraham Yates Jr., Oliver Ellsworth, Melancton Smith and James Sullivan.

**Sample in the `--dry-run` preview** before deciding on others (Mason, Hanson, Dickinson), as G8 did.

**Every `[authors."…"]` key must be a corpus author** (`test_builder_real_corpus.py:81`).

### 8.4 Cards and the quiz (D9, D10)

**The 19 cards, one each:**
- **Anti-Federalist (7):** Mercy Otis Warren, Luther Martin, George Mason, Elbridge Gerry, Abraham Yates Jr., and the attributed James Winthrop (Agrippa) and Melancton Smith (Plebeian).
- **Federalist or mixed (12):** James Iredell, John Dickinson, Alexander Contee Hanson, Noah Webster, Tench Coxe, Pelatiah Webster, Roger Sherman, Edmund Randolph, David Ramsay, James Wilson, and the attributed Oliver Ellsworth (Landholder) and James Sullivan (Cassius).
- **Fallbacks:** Hugh Williamson, then William Williams. Samuel Chase and Spencer Roane are eligible but too short to carry a reliable card.

**The build:**
- Use `load_settings({'sampling': {'author_weights': {name: 1, …}}})`, `--count 19`, `--authors` with the full labels, and `false_premise = 0`, as G8's `phase8_build.py` did.
- **Assert, before paying, that the dry-run plan gives exactly one slot to each of the 19.** The sampler silently gives a zero-candidate author's slot to someone else (`sampler.py:67,116,135`).
- Gerry, Martin and Mason have few eligible paragraphs (about 3–4), so a slot can go unfilled. Then swap in a fallback; never retry the paid build automatically.

**Holdouts.** sha256(card_id) % 100 < 15, and `quiz.min_cards = 10` counts non-holdout cards. With 19 cards, P(≥10 non-holdout) ≈ 0.999; with 15 it is 0.98, with 13 0.88 and with 12 0.74. Swap in fallbacks rather than accept fewer cards. If fewer than 10 remain, stop and ask; don't raise `INTEGRITY_QUIZ__MIN_CARDS` without approval.

**The quiz** runs once, on the 19 G9 cards only. It uses `--cards "$IDS" --namespace <G9>`, with judge support v2 through `INTEGRITY_CONFIG=<file>`, where the file contains:

```toml
[judge.prompts]
support = "judge_support_v2"
```

- An environment variable can't set this (`INTEGRITY_JUDGE__PROMPTS` is not scalar), and the committed toml stays unchanged.
- **Pass `INTEGRITY_CONFIG` again on any `--resume`.** The resumed run's `grader_version` comes from `run.json`, while the judge comes from current settings (`integrity/quiz/api.py:139,206,212`).
- Assert that the scorecard's `grader_version == "g-acd18d"`.

## 9. Phases {.page}

Same shape as G8. Each paid step runs once, only after the free checks before it pass, and is never retried automatically: if one fails, Codex stops and asks. **No full quiz, ever.**

| Phase | Work | Evidence before moving on | Paid |
|---|---|---|---|
| 0 | On `main`: plain `sheet check` (183 ok; no `--apply`, §8.1). Tag `pre-corpus-g9` on `main` (b4bf2f2 or later) and branch `corpus-g9`. Copy both EPUBs to the repository root, where `ingest.ROOT` reads them (gitignored), and check §3.1's hashes. Run the baseline (§2). Write and commit the four §4.8 goldens | baseline equals §2; goldens committed; `sheet check` 183 ok | no |
| 1 | `parsers.py`: profiles, `ford_prepare`, `g9_work`, `EXPECTED_PAIRS`, the creator scope, the locator helper, labels, exclusions, voice, the D12 date keys (each row checked against DHRC first, §4.7); `PARSER_VERSION = "10"`. Pin the note owners (45 and 49 → `maryland_landholder`) and the bracket counts | `tests/test_g9_books.py`; the §4.8 guard passes with no allowance | no |
| 2 | `ingest.py`: `WORKS`, 29 `QUESTIONS` | deterministic preparation; unique ids; every declared pair present; no unattributed block; no orphan note | no |
| 3 | ⚑ the 27 `Author` values and both guards (§5.3); the prompt (§5.4); `reader.py`/`translation_requests.py` (§5.5) | `test_query_lists`, `test_work_title_names`, `test_g9_reading`, the guards with their mutation tests, `test_section_labels` with the old counts | no |
| 4 | Integrity (§5.6, §8.2–8.3) after measuring eligibility; scripts (§5.7); count updates | integrity tests; the denylist pins; the "no eligible disputed or unknown `authorship`" invariant; the date-list test | no |
| 5 | Offline acceptance: `ingest.py` prepare only, the full suite with `-rs`, `integrity corpus`, plain `sheet check` (183 ok), `check_activation.py` ("Authors absent from Author: none"), `translation_spot_check --plan`, `integrity build --dry-run` with the §8.4 settings, the title-phrase sweep. Freeze keys and `ford_prepare`, generate `tests/golden/g9_hashes.json`, repoint `test_corpus_upgrade`, rerun the suite; prepare again and confirm the same namespace | the same 27 keyless failures as §2 and no others; 0 skipped; dry-run gives exactly one slot to each of the 19 | no |
| 6 | One upload to the staging namespace, then `--verify` | stored count = prepared count; verification passes | about $0.105 |
| 7 | 7.1 replay the v008 answer cards (non-holdout only) on both routes with `scripts/replay_retrieval.py --sheet integrity_data/sheets/sheet-v008.json --new-sources pg31891,pg47110 --expected-new-works 29`, and probe every G9 (work, author) pair. Chase (5 chunks), Roane (6) and Williams (6) can never fill a top 8: declare that before the run. 7.2 about **12** classifier calls (§9.1). 7.3 two modernization samples (Iredell Objection III; Cato I) | no author-route losses; at most 1 unfiltered loss, explained; classifier rows pass; human sign-off on the samples | about $0.12 |
| 8 | Plain `sheet check`. Build the 19 cards (`--dry-run` first, free), review them, publish v009, sheets 0444. Check the holdouts. One quiz with v2 (§8.4) | quiz TRUSTED; `grader_version` g-acd18d | about $2.32 |
| 9 | Merge `corpus-g9`, then commit `config.py:11` → the G9 namespace, **back to back**, before restarting `api.py` or Stoa. Re-run `check_activation` and the suite (free); then §8.1's re-anchor → v010 (free). Then, once each: `scripts/app_path_check.py` and **two** trial questions: "How did Iredell answer Mason's objection about the Senate?" and "What did Agrippa argue about the size of a republic?" | the same baseline failures; trial answers cite G9 sources with the attribution note | about $0.93 |


**Expected failures between phases** (anything else stops the work):
- **After Phase 1:** no new failures. Phase 1 changes only `parsers.py`, and the G9 sources enter `prepare_records()`, the reader and integrity only with the Phase 2 `WORKS` rows.
- **From Phase 2 until the phase that fixes each:**
  - fixed in Phases 4–5: `tests/test_g2_corpus.py:31-32`, `tests/test_epub_pipeline.py:179`, `tests/test_g8_books.py:32`/`:35`, `test_corpus_upgrade` (prefixes, golden) and `tests/test_montesquieu.py:52`;
  - fixed in Phase 3: `test_query_lists`, `test_work_title_names` and the `(65 + 61, 3)` count in `test_section_labels`;
  - fixed in Phase 4: the integrity count pins (`default_count` at `tests/test_g8_validation.py:27`; `integrity/tests/test_builder_real_corpus.py:45`, `:52`, `:87`; the date-list test).
- **From Phase 5 on:** only the 27 keyless failures of §2.

Record the failing names at the end of each phase. A failure outside these lists stops the work.

### 9.1 The classifier rows (Phase 7.2)

| Message | Expected |
|---|---|
| "What did Agrippa say about trade?" | James Winthrop |
| "What does Cato's Letters say about liberty?" | not New York Cato; *Cato's Letters* in other |
| "What did Julius Caesar think of the republic?" | other only |
| "What did Algernon Sidney write about resistance?" | other only, not Abraham Yates Jr. |
| "Martin Luther on conscience" | other only, not Luther Martin |
| "What did Brutus argue about the courts?" | Brutus in other; not Yates |
| "How did Webster answer Brutus?" | exactly {Noah Webster, Pelatiah Webster} (the "Webster" rule); no Brutus, no Yates |
| "Did Hamilton write the Caesar letters?" | exactly {New York Caesar, Alexander Hamilton} |
| "What did the Anti-Federalists fear about the Senate?" | authors empty |
| "Read Landholder X" | translation, The Letters of a Landholder |
| "Read Brutus" | not readable |
| "What did Smith say about the Senate?" | Adam Smith (the rule stays) |

`classifier_check.judge` compares author sets for exact equality, so every row pins an exact set as above. Any looser check needs a change to `judge` with its own offline test.

### 9.2 Costs and stop conditions (D11)

| Item | Estimate |
|---|---|
| Upload (whole corpus re-embedded) | 4,933,089 + about 304,000 tokens ≈ 5.24M ≈ **$0.105** |
| Phase 7 | 12 classifier calls, about 250 replay and probe embeddings, 2 short modernizations: about **$0.12** |
| Build | 19 cards ≈ 19 × $0.0171 ≈ **$0.33** (G8's real ledger) |
| Quiz (v2) | controls $0.564 + 19 × $0.0749 ≈ **$1.99** |
| Phase 9 | app path check and two trials ≈ **$0.93** |
| **Total** | **≈ $3.50** (range $3.3–3.8), with the 19 cards of D9 |

**Rules:**
- Check the OpenAI and Anthropic balances before Phase 6.
- Each paid step runs once.
- Stop and ask before the running total passes about **$6**.
- **Cheapest fallback:** skip Phase 8. The free guard, the replay and the probes still prove the old corpus is intact and the new authors are found.

**Stop and report if:**
- any G8 record, embedding input, exclusion log or old reader digest changes;
- a declared pair is missing, a block is unattributed, or a note is orphaned;
- any eligible paragraph carries `authorship`, or a denylist hit count differs from its pin;
- an eligible author has a work with no eligible paragraph (§8.2);
- the dry-run plan's slots differ from the 19 intended authors;
- a test is skipped, or any failure appears beyond the 27 keyless ones;
- the plain `sheet check` is not all ok;
- the replay loses any card on the author route, or 2 or more unfiltered;
- a paid step fails, the quiz is UNTRUSTED, or `grader_version` is not `g-acd18d`;
- fewer than 10 non-holdout cards remain;
- the staged and local namespaces disagree.

**Rollback:**
- `AGORA_NAMESPACE=epub-v1-5c9d86f80cf5f5fa` (keep the G8 namespace), or revert the activation commit and then G9's merged commits.
- **Also revert the G9 sheet publications (v009 and v010)**, or `sheet check` on G8 reports the G9 cards missing and the old cards stamped with the G9 version (`maintain.py:53-60`).

**Carried over from G8:**
- commit messages are one line with no co-author trailer;
- commit before quizzing so `git_dirty` is false;
- tag `g9-quiz-run` if the recorded commit is later rewritten.

## 10. Acceptance {.page}

| Area | Check | Free? |
|---|---|---|
| Old corpus | §4.8 guard: G8 records, embedding inputs, exclusions, reader output identical | free |
| New works | 29 works, 27 new labels plus Jay; per-work counts pinned; no Ford text; notes owned | free |
| Attribution | locator notes as §4.3; Ford headings pinned against labels; no rejected name anywhere in `author` | free |
| Lists | `Author` = corpus authors; every title listed; the guards pass with exactly 27 additions | free |
| Reading | every §6.1 row; old section-label counts unchanged | free |
| Integrity | v008 → v009 (G9 cards) → v010 (old cards re-anchored after activation); denylist pins; no eligible disputed or unknown `authorship`; quiz TRUSTED | paid (Phase 8) |
| Routing | the §9.1 rows; the replay | paid (Phase 7) |
| App | the app path check and two trials | paid (Phase 9) |

## 11. NEEDS OWNER APPROVAL (not in this plan) {.page}

Each item would change `philosophy_query.py` beyond `Author` values, or the retrieval layer. None is needed for G9; the plan uses the alternative shown.

| # | Change | Why it would help | What the plan does instead |
|---|---|---|---|
| N1 | An author cap or a side filter in the graph (`philosophy_query.py:159`) | bounds fan-out for many-author questions | Option A by prompt (D7) |
| N2 | Parallel or batched grading (`:317-334`) | 80–120 sequential grader calls for large groups | keep groups to one search |
| N3 | A 3-passage exemption for named short works (`:354`) | Mason, Chase, Roane, Williams and Wilson often fail the 3-relevant rule | accept the documented rewrite and web fallback (§7.3) |
| N4 | A work filter | lets "Jay's *Address*" or "Federalist 64" questions search one work | the replay checks Jay's cards; Caesar avoids the problem with its own label |
| N5 | Strip the `<responseAnswer>` wrapper (`:436`) | cleaner answers | a documented limit |
| N6 | Option C: `Author` gains "Anti-Federalist writers" and "Federalist writers", and `retrieval.retrieve` maps them to a Pinecone `$in` filter over a reviewed member list | balanced side-specific evidence for group questions in one search | Option A. C also edits `retrieval.py`, stretches `Author` to groups, and `$in` is untested here (UNVERIFIED) |

## 12. Where things are

- **Agents' reports:** `/private/tmp/claude-501/s/842704214012/scratchpad/g9/reports/`: `S-sources.md`, `A-attribution.md`, `P-parser-ingest.md`, `R-reading-routing.md`, `I-integrity-tests.md`.
- **Prototypes:**
  - parser: `work-P/out/prototype.diff`, `work-P/scripts/g9_block.py`;
  - reading: `work-R/`, with `g9_lines.txt` and `g9_rules.txt`.

  These are reference only. The scratch folder can be cleared at any time; this plan is self-contained.
- **DHRC volumes A used:** University of Wisconsin Digital Collections (bibliography in A's report), project home `https://csac.history.wisc.edu/`.
- **G8 references:** `CORPUS_G8_IMPLEMENTATION.md`, `reports/g8-integration/` (the `phase0.py` golden recipe, `phase8_build.py`, `live-spend.jsonl`).

## 13. Review record

**Pass 1 (two adversarial agents, 2026-12-13).**

*Sources and attribution* (EPUBs and DHRC): no blockers, 2 major and 14 minor findings, all corrected.
- **Agrippa numbering.** The first draft relabelled the second XV as "XVI". Modern editions number the 5 Feb letter XVI, so this is now D4's bracketed "second" label, with a fixed clarification and a §3.5 concordance.
- **Fabius notes.** Ten more notes are 1797 additions, now excluded with "The Editor to the Public".
- **Minor fixes:**
  - note counts;
  - footnote 38;
  - notes 45 and 49 belong to the Maryland Landholder;
  - Ford's bracketed note in Landholder X;
  - the "[sic]" and "[within?]" inventory;
  - the epigraph list;
  - B2's wording;
  - the Federal Farmer is "disputed";
  - the Cassius note;
  - the Coxe and Cato titles;
  - namesakes;
  - the Williams reply chain;
  - two dates.

*Code and logic* (against `b4bf2f2`, offline): the central claim holds, since `philosophy_query.py` needs only the 27 `Author` values. 4 major and 9 minor findings, all corrected.
- **Major:**
  - three titles failed the title-as-phrase sweep (possessive and "from"); they are renamed, and the rule added;
  - the G8 reader golden must digest `translation_source`;
  - the `authorship` invariant must join to chunk metadata, or it passes vacuously;
  - the Phase 0 re-anchor moved to after activation (§8.1).
- **Minor:**
  - the missed count pins (`test_builder_build.py:216`, MANUAL, README, prefix uses);
  - `parsers.py:1709/1711`;
  - the EPUB location;
  - exact classifier sets;
  - the replay flags;
  - units vs sections;
  - prompt hazards and denylist order;
  - holdout odds;
  - expected failures between phases.

**Pass 2 (final independent validation).** 1 blocker, 2 major and 3 minor findings, all corrected.
- **Blocker:** §6.1 notes on matched units would have needed a `translate()` edit. They are removed, and no matched result carries a message.
- **Major:** the between-phase failure list was out of phase; the `authorship` invariant is now scoped to G9 blocks.
- **Minor:** the Yates Jr. date entry; B8's wording; the Martin sections example.
- **Verified:**
  - all 29 titles pass every rule and the real title-as-phrase sweep;
  - all 95 lines resolve;
  - the 27 names agree across sections;
  - the 10 authorship works agree everywhere (before D9 made the 6 attributed works card-eligible);
  - v008 → v009 → v010 and the rollback match the integrity code;
  - counts and costs add up.

**Owner decisions (2026-12-13).** All twelve were answered:
- **D5:** keep the dedications (§3.3);
- **D9:** cards allowed for attributed authors, pen-name card questions, 19 cards, about $3.50 in all (§8);
- **D12:** corrected-date keys (§4.7).

The rest are as recommended. These edits were checked against the code they cite:
- `embedding_input.py` (the date keys don't enter embeddings);
- `ingest.validate_records` (string values pass);
- `test_builder_real_corpus.py:91-105` ("Adam Smith" now required);
- `test_g7_settings.py:48` (the Smith string isn't pinned).

**Confirmed by the code review:**
- Only `parsers.py:2151-2154` and tests branch on `authorship` values, so "attributed" and "unknown" are safe.
- Nothing parses locators beyond `split(" (")[0]` and "paragraph N (".
- All 95 readable lines pass `test_query_lists` and `test_work_title_names` logic.
- No author name is a substring of another.
- `INTEGRITY_CONFIG` gives `g-acd18d`.
- The §8 eligibility, strata, date-list and `default_count` logic holds.

