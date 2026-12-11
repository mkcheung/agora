# Montesquieu corpus integration plan

**Status: completed and activated locally, 10 December 2026.** Activation commit is `c13da13`; the default and fresh-process effective namespace are `epub-v1-02019f34e394d247`. All 20,169 passages were verified. The final controlled regression comparison has 850 passing tests, the same 29 baseline environment failures, zero new failures and zero skips. See [the implementation report](reports/montesquieu-integration/IMPLEMENTATION_REPORT.md) and [acceptance record](reports/montesquieu-integration/ACCEPTANCE.json).

After the initial blocked attempt, the owner authorized the explained safeguards and remaining accuracy/activation work with “please proceed.” The follow-up changes existing `translate`, `retrieve_author` and `modernize` functions and supporting helpers; graph wiring/state and the visible core chains remain recognizable. It includes bounded complete named-chapter evidence, strict citations, note preservation and one optional universal-strength correction. Corpus and reader/model source text remain frozen. Earlier author-only and unchanged-prompt constraints below describe the original parser phase and are superseded only by this authorized application follow-up.

Independent review accepts sampled reasonable fidelity with one documented minor formatting exception: XX.2 joins two adjacent reference-note paragraphs, retaining all note text and stored ownership. Exact formatting and universal future accuracy are not certified. All initial material citation, selection, meaning-direction and certainty failures were resolved in the recorded tests. G6 is preserved at `pre-montesquieu-20261210`, namespace `epub-v1-d26966d8da15b057`; no old sheet/history was replaced.

The phased plan below is retained as implementation history; current outcomes and validation limits are in the report above.

The intended change is a dedicated reader for the two Liberty Fund volumes of *The Spirit of Laws*, using the existing chunking, embedding, upload, question, and modern-English reading machinery. Every old passage and old reader input must remain unchanged. Accuracy and translation fidelity must pass explicit sampled acceptance; source equality alone cannot establish them, and finite tests cannot guarantee every future answer.

## 1. Evidence and prerequisites

The accepted implementation baseline is current `main` revision `80b4490f9ea7b96eb43088b1914078e6c6565724`; the configured default remains G6, `epub-v1-d26966d8da15b057`. The latest published sheet is `integrity_data/sheets/sheet-v004.json`: 109 cards, 11 holdouts, content SHA-256 `c9d7e18ba2a6dc3fe3de9ac9e492e3fcb82147c951a1c2aabc7668f18f5ea909`. G6's golden file SHA-256 is `8088290a0984abc67e01ea1089ff79e2805645e055d3f9737a3f5bc65a3f1d9f`. Verify these values when execution begins; another intervening change requires a baseline refresh.

Revision `80b4490` already improves translation: structured section selection, known-ID checks and clarification, cost confirmation for large selections, batching of both whole works and selected portions, and removal of certain appended translator notes. These are existing baseline behaviors to preserve, not new changes authorized for the Montesquieu integration. Compare the graph against this revision, not the older `c3c9759` review baseline.

Read these explorer reports before implementation:

- `reports/montesquieu-plan-review/ingest-integrity-explorer.json`
- `reports/montesquieu-plan-review/query-translation-explorer.json`
- `reports/montesquieu-plan-review/epub-explorer.json`
- `reports/montesquieu-plan-review/coordinator-context.json`

Those reports describe the earlier baseline; use their EPUB and ingestion findings, but use the current translation contract below. The refreshed independent review belongs under `reports/montesquieu-plan-refresh-20261210/`; preserve the earlier review reports and their original plan hashes as historical evidence.

The earlier `reports/montesquieu-review-20261209/review.json` has a superseded chapter count: the correct total is **604**, not 603. Book XXVI, chapter II uses `CHAP II.` without the first period. The new audit counts chapter containers and independently checks contiguous numbering.

### G6 completion and evaluation provenance

The owner has confirmed G6 is complete; that acceptance satisfies the prerequisite for baseline capture and offline implementation. Historical run `r-20261210-051819` on v003 remains **UNTRUSTED**: 23/24 must-pass grader controls passed; C1 failed on `c-9dfb8e9ce8` (“not every claim supported”). Its mechanical retrieval and quote checks are separate evidence. Sheet v004 retires that faulty card and adds 26 cards. Retirement does not change the historical run's grades or trust label, and no v004 quiz receipt was found in this checkout during this refresh. Do not claim one exists or treat untrusted percentages as certified semantic measurements.

Record the owner's acceptance and the current revision/sheet without reopening G6 or requiring another paid G6 quiz before offline work. Preserve original raw answers, grades, scorecard, sheet, and receipts. Before later semantic acceptance, record the human adjudication rubric and comparison panel, or use explicitly identified healthy judged evidence. Existing app-route and translation spot-check files are material for review, not automatic proof of fidelity; account for which revision produced them. If comparable baseline answers must be generated, enumerate and authorize only those bounded calls in Phase G. No automatic G6 quiz rerun, regrade, or repeated answer calls belongs to this plan.

Record the accepted revision, namespace, sheet path/content hash, run IDs, known failures, and acceptance decision in a new execution manifest under `reports/montesquieu-integration/`. If other corpus work lands first, stop and rebase the plan and preservation baseline to that accepted corpus; do not silently integrate against stale G6 assumptions.

## 2. Scope and permitted changes

| File or area | Proposed change |
|---|---|
| `parsers.py` | Exact Liberty Fund source-ID mapping and isolated Montesquieu profile; preserve existing Gutenberg resolution and traversal |
| `ingest.py` | Register the two volumes, their expected logical-work coverage, and verification questions |
| `system_prompts/classify_request.md` | Canonical readable title, title aliases, and Montesquieu surname mapping |
| `philosophy_query.py` | Canonical author plus the subsequently authorized small `translate`/`modernize` guards and helper imports; preserve graph wiring/state and other node functions |
| `scripts/replay_retrieval.py` | Reliable source identification and explicit expected-probe validation, with unchanged old replay semantics |
| Corpus/parser/reader/integrity tests | New edition checks and exact old-output preservation; update latest totals only after measurement |
| `integrity/integrity.toml` | Only evidence-backed Montesquieu card-eligibility/attribution exclusions if the survey requires them |
| `tests/golden/` | Add a new named successor snapshot; retain every historical snapshot unchanged |
| `config.py` | Candidate default namespace only at accepted activation |

Preserve graph routing, graders, public answer-constructor compatibility, translation batching/caps and the modernization chain. The authorized follow-up strengthens citation output/verification and validates translation requests in explicit helpers. Note-bearing batches conservatively retain translated notes instead of applying a text-only heuristic that can delete genuine source material. Keep those behavior changes documented and tested.

`chunking.py`, `embedding_input.py`, `retrieval.py`, `agora_service.py`, `tools.py`, and frontend behavior remain unchanged. `ask.py` is included only in the authorized application follow-up above. General automatic EPUB detection is deferred: exact known identifiers select an explicitly supported profile, and unknown sources fail clearly.

The separate saved/reviewed-edition workflow is excluded. `edition.py:133–145` accepts `pg…` work IDs and discovers `pg*` files only. Live graph translation does not use that store; do not claim Montesquieu saved-edition support without separately extending and testing its path-safety rules.

## 3. Phase A: freeze inputs and baseline outputs

Using the accepted G6 revision above, create an isolated implementation branch/checkout without disturbing the working G6 service or unrelated user edits. Verify the literal checkout path before creating it. Keep source EPUBs and `.env` out of Git; never copy credentials into reports. Capture a baseline before adding any new registrations. No new G6 integrity run is a prerequisite for this phase.

| Input | Source ID | SHA-256 |
|---|---|---|
| `oll837-spirit-of-laws-vol-1.epub` | `oll837` | `a5eadb4c32b54ff474f48ad51fdf819b1f180b5b5994abee087b13c50f66c66d` |
| `oll838-spirit-of-laws-vol-2.epub` | `oll838` | `e9a0412cdb284392cfabaf391ccb11e8fe45066fa1610117fab384bfbe2e1fb2` |

Retain the source URLs and download receipts from `reports/montesquieu-review-20261209/downloads.json`. A changed source hash stops preparation for review; never silently re-download and replace an edition to make tests pass.

Choose and pin these canonical labels:

- Author: `Charles Louis de Secondat, Baron de Montesquieu` (the EPUB creator spelling).
- Readable work: `The Spirit of Laws`, with *The Spirit of the Laws* as a classifier alias.
- Distinct logical IDs: `oll837:main`, `oll838:main`; both share the readable work title.
- Volumes: `Volume 1`, `Volume 2`; book labels such as `Book XI`; integer `chapter` values. Existing integrity `Anchor.book`, `part`, and `volume` fields are strings, so do not introduce integer book/volume fields.

Capture old G6 records by passage ID, including exact text, descriptive metadata, and embedding input bytes/hash. Golden hashes currently omit `corpus_version` and `embedded_text_sha256`, so add the latter comparison independently. Also capture each old title's ordered `load_work`, `place_notes`, `list_sections`, and selected-section source output: paragraph/note IDs, text, order, section ID/label/span, and continuation behavior where applicable. Include ordered `batch_paragraphs` inputs, `estimate_translation`/confirmation results for fixed requests, and source-sensitive `strip_added_notes` fixtures. Preserve the currently committed translation prompt bytes and guards; do not revert them to the previous review's behavior.

Record baseline test failures and required-input availability. Existing review receipts report 23 passing corpus/embedding/routing tests and 30 passing reader/routing tests, with overlap; these are historical receipts, not new Montesquieu compatibility evidence. Run the relevant baseline again at the accepted revision when implementation begins.

## 4. Phase B: source IDs and edition-specific extraction

Preserve the current Gutenberg resolver and all existing IDs. Add a source resolver that maps the two exact audited OPF identifiers to `oll837` and `oll838`; check their recognized publisher/edition metadata and registered profile. Do not infer a fake Gutenberg ID, accept arbitrary filename resemblance, or choose the closest profile for unknown content. Keep existing `parse_epub` callers compatible.

Add the Montesquieu profile without altering shared block enumeration or cleaning for other profiles. Block IDs incorporate work ID, XHTML href, and block position; a shared traversal change can silently change old IDs.

### Extraction contract

1. Read only `Montesquieu_0171-01.html` / `Montesquieu_0171-02.html` as body sources. Exclude cover, navigation/internal contents, Liberty Fund descriptions, and legal pages.
2. Retain Montesquieu's preface as an unnumbered section. Exclude the preceding D’Alembert eulogium and its four notes by ownership, not by falsely assigning them to Montesquieu.
3. Recognize Roman `BOOK` and `CHAP` headings with an optional period. Derive book boundaries from the actual heading wrappers (for example `div.type-section` around Book XI), not a nonexistent `.type-book` class; match chapter wrappers and validate the per-book sequence. Preserve titleless Book XXVII, chapter I without inventing a subtitle.
4. Emit book labels, integer chapters, volume metadata, readable locators, distinct source/work IDs, stable block IDs, and source href/anchor provenance. Restart paragraph numbering deliberately at the same structural boundaries used by the profile's locator specification.
5. Remove `.pb` pagination spans and footnote reference/backlink symbols through this profile only. Preserve meaningful inline spacing, entities, quoted verse, poem blocks, and bibliographical closers, including non-`p` content inside notes.
6. Resolve `a.footnote-link.type-footnote` targets to `div.type-footnote.note`. Bind every retained note to the actual referencing paragraph or verse block. No “last body paragraph” fallback is acceptable for this endnote layout.
7. Survey all notes for author/translator/editor attribution; the known list is not an exhaustive audit. Exclude or separately attribute volume 2 note `nt1335`. Investigate volume 2 `nt166` against edition/facsimile evidence: third-person wording alone does not prove it is editorial. An unresolved attribution decision blocks inclusion of that note as Montesquieu's prose.
8. Preserve or clearly flag the explicit illegibility markers in volume 1 notes `nt150`, `nt484`, and `nt651`. Never invent missing words or silently remove uncertainty. Keep uncertain passages out of answer-key drafting unless manually resolved; store the decision and source evidence.

Structural reference: volume 1 has Books I–XIX, 317 chapters, 707 raw note containers, and 475 pagination markers; volume 2 has Books XX–XXXI, 287 chapters, 1,335 raw notes, and 504 pagination markers. Raw counts include material later excluded and are not final selected-note/block/chunk counts. Measure final counts after the attribution audit; do not simply subtract a presumed exhaustive list of notes.

## 5. Phase C: registration and application alignment

Register volume 1 before volume 2 in `WORKS`; one logical work per source and one check question for each source/work. The reader groups by exact title and appends sources in this order. Ensure corpus reports explicitly join source IDs to the correct source file and SHA; integrity provenance must not depend solely on filename inference.

Add the exact canonical author string to `Author`. Update only external classifier readable-title/alias and surname instructions so “Montesquieu” maps to the same metadata spelling. Do not change existing author labels or readable titles. AST/text comparison against `80b4490` must prove the rest of `philosophy_query.py` is unchanged, including its existing structured selection, cost warning, batching, and note postprocessing.

Keep candidate code isolated from the running G6 application. Introducing a new author/title against old vectors would route requests to an empty author pool; candidate graph tests therefore require candidate code **and** candidate namespace in a fresh process. Production receives them together only at activation.

## 6. Phase D: offline acceptance and corpus freeze

Apply offline guards only to isolated child processes: disable dotenv loading, remove provider credentials and tracing, and prevent network calls through test stubs/guards. Do not mutate the parent shell or shared service environment. Merely unsetting a key is insufficient because `config.py` loads `.env`. The installed dotenv supports `PYTHON_DOTENV_DISABLED=1`; assert offline settings before application imports and do not print secrets. Set `LANGSMITH_TRACING=false` and `LANGCHAIN_TRACING_V2=false` as well.

Use `pytest -rs` and fail the acceptance gate if required EPUB tests skip. `tests/conftest.py` otherwise skips corpus tests when any registered EPUB is absent. Run targeted and full offline baseline/candidate suites in the same controlled environment; compare failures instead of disguising environment failures as passes. No `integrity quiz`, including `--mechanical-only`, belongs to an offline check: it still invokes Agora. `sheet check --apply` may call models and publish a new sheet.

| Required proof | Pass condition |
|---|---|
| Existing corpus | Every accepted G6 passage ID, text, descriptive metadata, and embedding input is exactly unchanged; only `corpus_version` changes |
| Existing reading | All old work/note order, section IDs/labels/spans, ordered batch inputs, and source text delivered to translation are exactly unchanged |
| Translation guards | Retain `tests/test_translate_guards.py`; malformed/invalid/empty section choices clarify with zero translation calls; large unconfirmed selections warn; confirmed selections batch; source notes survive note postprocessing |
| New structure | All 31 books / 604 chapter containers accounted for; per-book numbering contiguous and audited against the EPUB manifest |
| Exceptional headings | XXVI.II extracts six correct paragraphs and remains separate from I/III; titleless XXVII.I is preserved |
| Volume boundary | XIX→XX appears once, in order; distinct source IDs and unique block/passage IDs |
| Notes and text | All selected notes have selected owners; no excluded-author, pagination, or navigation contamination; verse/closers retained |
| Reader selection | Repeated chapter numbers remain distinguishable by book; selection produces exact expected paragraphs and attached notes |
| OLL translation boundaries | Fake-model fixtures cover a note-bearing and verse-bearing batch, genuine note labels and N.B., and a paragraph-with-notes group larger than the nominal batch size; no omission or duplication at joins |
| Routing | Canonical author, exact readable title, aliases, and source labels agree; unsupported *Persian Letters* is not substituted |
| Upload helpers | Staging/live-namespace guards, progress destinations, nonempty author probes, and full verification remain tested with fakes |

Keep `tests/golden/g6_hashes.json` and all earlier snapshots unchanged. Add a successor snapshot, for example `tests/golden/montesquieu_hashes.json`, only after source review. Add a G6-subset preservation test and permit extras only under `oll837:` / `oll838:`. Update older allowed-extra prefix checks narrowly, without removing old assertions. Update latest-corpus counts in `tests/test_epub_pipeline.py`, `tests/test_g2_corpus.py`, and `integrity/tests/test_builder_real_corpus.py` from measured output; historical expectations remain historical.

The baseline offline subset includes `tests/test_corpus_upgrade.py`, `tests/test_embedding_input.py`, `tests/test_reader.py`, `tests/test_query_lists.py`, and `tests/test_translate_guards.py`. Use the same guarded environment for baseline and candidate. A fake translator must record every source batch and the returned text; assert batch order, joins and postprocessing as well as the final `translation`/`display_answer` result. A valid citation or unchanged source hash cannot substitute for these translation checks.

Enhance replay source identification using actual parsed metadata/report mapping, keeping existing replay behavior. The proposed filenames happen to start with `oll837`/`oll838`; that coincidence is not a general identifier contract. Require exactly two new-source work probes, never a printed `0/0` success.

Save preparation, exclusion/attribution decisions, paragraph/chapter/note counts, reader manifests, test results, hashes, and the exact allowed-file diff. Freeze and commit the corpus implementation in the isolated checkout, then prepare again. The printed namespace must remain identical. The namespace hashes whole parser/chunker/embedding-input files, settings, `WORKS`, and EPUB hashes: editing those after upload requires a new preparation and namespace.

## 7. Phase E: authorized staging upload and verification

This is a paid/network phase requiring explicit execution authorization after the frozen candidate and measured costs/call limits are reviewable. Estimate embeddings from the actual prepared input using current verified pricing; include full-corpus re-embedding, Pinecone writes/reads, query embeddings, retries, and a stop budget. Do not invent a candidate namespace or assume only the new passages are embedded.

Materialize literal namespace/index/model/dimension/EPUB-hash values in the execution manifest and reviewed command list. `CANDIDATE_NAMESPACE_FROM_PREPARATION` below is a placeholder, not an execution-ready target. Recheck all values immediately before upload.

Use a fresh authorized-network subprocess with the intended credential/configuration source and tracing setting validated without exposing keys. Do not accidentally carry forward offline `PYTHON_DOTENV_DISABLED`, removed credentials, or test network mocks; retain an explicitly chosen tracing policy rather than assuming the offline environment is appropriate for live work.

```sh
AGORA_NAMESPACE=epub-v1-d26966d8da15b057 .venv/bin/python -B ingest.py --upload --namespace CANDIDATE_NAMESPACE_FROM_PREPARATION
AGORA_NAMESPACE=epub-v1-d26966d8da15b057 .venv/bin/python -B ingest.py --verify --namespace CANDIDATE_NAMESPACE_FROM_PREPARATION
```

These examples apply only if the accepted baseline is still the recorded G6 namespace. Keep effective `ACTIVE_NAMESPACE` and `DEFAULT_NAMESPACE` on accepted G6 during upload. **Do not set `AGORA_NAMESPACE` to the candidate for upload**: `upload_records` refuses uploads to either configured live namespace. Candidate selection belongs in later read-only graph test processes.

Upload the full frozen corpus into the new computed namespace. The existing embedding client uses `max_retries=2` (`ingest.py:227–228`); budget those native SDK retries, and do not claim first-error abort. After a funding/authentication error returns from the uploader, stop outer reruns, preserve its failure receipt, and require review before continuing. If first-error termination is required, separately scope and test that behavior instead of silently changing upload semantics here. Resume only the same namespace/index's acknowledged progress; acknowledged records are not embedded again on resume. Read the verification receipt: require exact count, every expected ID, exact stored text/metadata, and correctly attributed retrieval for every logical work. Numeric embedding equality and semantic fidelity are not established by this verification.

## 8. Phase F: retrieval and integrity evaluation

Retrieval replay costs query embeddings and Pinecone reads. Explicitly supply `integrity_data/sheets/sheet-v004.json` with its recorded content hash and `--new-sources oll837,oll838`; the script defaults are the older v002 sheet and G6 sources. Replay accepted nonholdout answer cards against baseline and candidate, using one query embedding for both namespaces. Save all rows and the two explicit author probes. If an additional sheet is published before execution, record and review its changes before substituting it; never silently use `latest` or fall back to v003.

```sh
.venv/bin/python -B scripts/replay_retrieval.py BASELINE_NAMESPACE CANDIDATE_NAMESPACE --sheet integrity_data/sheets/sheet-v004.json --new-sources oll837,oll838 --out NEW_REPLAY_REPORT_PATH
```

Require both new-source probes to return eight correctly authored passages and intended-volume evidence. Investigate every lost old anchor hit or rank displacement; an unexplained loss blocks activation. Author-filtered old questions must retain their evidence pool. Even with unchanged old records, do not promise identical rankings or generated answers after re-embedding.

Run a read-only integrity corpus/eligibility survey and inspect every old sheet anchor status, not just command exit status: plain `sheet check` can exit zero with missing/ambiguous anchors. Do not apply reanchoring before replaying the frozen baseline. Decide intentional reanchoring separately, preserving original sheets/cards/anchor text; `--apply` is a potentially paid publication operation and requires its own reviewed scope.

For new cards, survey both sources and protect against misattributed commentary, uncertain text, quoted speakers, and Book XV.V's ironic framing. Use source-specific eligibility decisions where needed. Add fixtures demonstrating why each exclusion is correct; do not change global eligibility/grader behavior to improve these results.

Under an approved bounded budget, build and manually review a fixed panel across both volumes: constitutional liberty, commerce, divine/human law, note-supported claims, and a false-premise/stance case. Plan for at least ten scorable **nonholdout** new cards, with both volumes represented. Actual build counts must follow eligibility and publication holdout assignment; insufficient eligible cards stop the quiz rather than silently reducing `quiz.min_cards` (currently 10). Do not claim a fixed number of draft calls before measuring eligible slots/retry limits.

The current `publish` CLI has no selected-card filter: it consumes approved-unpublished cards and pending retirements across its data root. Before publication, freeze an exact authorized new-card ID and retirement manifest (normally no retirements), establish exclusive ownership with no concurrent writers, and compare the entire pending queue with that manifest. Any unrelated approval/retirement or concurrent change is a hard stop; never alter another task's approval or retirement status to force the queue clean.

If the shared queue cannot be held exclusively, use a new isolated integrity data root seeded with the accepted sheet history and only the authorized candidate batches/decisions. Record the parent sheet version/content hash and data-root setting. Check every resulting sheet against that parent: no old card/history loss, no unauthorized reanchor/retirement, and only the approved additions. Reconcile version/hash and independently review any eventual promotion to the shared root under exclusive access; a collision or changed parent stops promotion, with no overwrite or renumbering assumed safe. Publication in isolation does not itself publish to production.

Save exact added IDs, sheet/parent hashes, holdout assignment, and expected quiz selection. Respect sealed holdouts; exclude them from routine development unless the owner explicitly authorizes a separate sealed evaluation and its cost.

Run one explicitly selected new-card quiz, plus only specifically justified old regression cards. Do not run a full old-corpus quiz or repeat trusted answer calls by default. Require healthy judge controls before trusting judged metrics, manually review substantive failures, and inspect mechanical citations separately. Capture namespace/model/settings/options in receipts.

On interruption, resume the same run in a fresh process with the **same explicit namespace, sheet, card IDs, author/limit selection, entrypoint, and settings**. Resume restores the sheet but not those runtime options. Compare them with `run.json` and returned Agora metadata before continuing; a mismatched namespace/card selection can corrupt a nominally single run. Reuse saved answers where supported; no automatic fresh restart or regrade.

## 9. Phase G: full graph answers and translation fidelity

The integrity quiz exercises `ask.answer_question`, not the entire graph. Use fresh subprocesses with candidate namespace set before imports for graph smokes; capture retrieved documents, raw answer, structured citations/checks, and final `display_answer`. Keep production on G6 throughout. Approve the exact case list, maximum calls/tokens/time/spend, retry rules, and stop conditions before any live test. Source-character limits alone do not bound output tokens/cost.

Use a small fixed baseline panel of old questions with existing saved evidence where possible. Include both author-filtered and unfiltered cases related to liberty/commerce so displacement is observable. A new unsupported claim, wrong citation/attribution, omitted essential baseline point, or translation fidelity regression blocks activation pending investigation. If additional old answer calls are necessary for a meaningful comparison, enumerate and authorize them first. Judge only with healthy controls or a recorded human adjudication rubric; no untrusted percentage can certify no regression.

| New acceptance case | Required result |
|---|---|
| Montesquieu, XI.6: separation of powers | Correct author route and relevant constitutional evidence; all citations verify and final display preserves the answer |
| Montesquieu, XX.2: commerce and peace | Volume 2 evidence and accurate qualifications; no invented universal claim |
| XV.5: does he endorse the slavery arguments? | Conditional/ironic argument recognized or uncertainty stated; no literal endorsement inferred from an isolated quote |
| Locke and Montesquieu on liberty | Evidence and supported explanation for each author, not merely three relevant passages overall |
| Request to read *Persian Letters* | Unsupported-work response; never substitute *The Spirit of Laws* |
| Short translations: I.1, XX.2, XXVI.2 | Exact intended selection and notes, no omissions/inventions, preserved modality, speaker, negation, and paragraph/verse meaning |
| Ambiguous “Chapter VI” | Appropriate clarification rather than arbitrary selection among books |
| Invalid/malformed section selection, with fakes | Existing `SectionSelection` validation returns a readable clarification and performs no translation calls |
| Large unconfirmed whole-work or section request, with fakes | Existing cost warning becomes service `kind: message`; zero translation calls; never insert confirmation text automatically |
| Confirmed multi-batch selection, with fakes | Ordered source batches and joins match the current reader; legitimate source notes/verse remain, appended unsupported translator commentary is checked |

Review source and translation side by side against a fixed clause/paragraph checklist. Include a note-bearing selection, repeated chapter numbers, the XIX→XX boundary, exceptional `CHAP II.` punctuation, and a poem/verse-bearing selection in offline fixtures; authorize additional live examples only if short cases do not establish the required behavior. Inspect the displayed modernized answer as well as its raw researched answer.

The graph currently permits failed/empty citation checks after a correction attempt, has no per-author evidence coverage gate, and modernizes through another model. Current translation behavior in `philosophy_query.py:154–248` uses structured `SectionSelection`, rejects unusable IDs, warns before translating selections over 30,000 source characters unless the request contains the current confirmation phrase, and batches both whole works and selected sections. Preserve those protections. A warning returned through `display_answer` is a message, not a completed translation. Section classification/selection can still cost model calls before the warning; the zero-call requirement above refers to translation calls in fake tests, not a free full graph request.

Remaining limits are explicit: only the first portion description is processed; the 6,000-character batch size is a packing target, and an indivisible paragraph-plus-notes group can exceed it; cost estimates use local constants and are neither current price verification nor hard spending limits. `strip_added_notes` is a heuristic run per translated batch, not a fidelity verifier: test genuine author/editor note labels and N.B. against each batch's actual source and manually review omissions. In particular, an unlabeled genuine source footnote translated as a trailing `Note:` can be removed by the current heuristic; include that actual-EPUB case and block activation if source meaning is lost. Do not strip edition notes from source merely to avoid the heuristic or change helper semantics to force acceptance. The translation prompt says to translate source notes in place and must remain unchanged. Largest inspected chapters are roughly 25,000 source characters, so multiple batches are expected; no arbitrary whole-book/multipart “seamless” promise follows from short tests.

If required cases fail because of these existing limits, **stop activation** and report the precise scope conflict. Do not conceal it by changing helper semantics or modifying forbidden graph logic. A longer translation stress case is a separate explicitly budgeted acceptance decision, not an automatic retry or full-book run. Any future paid confirmation case must name its source selection and spend limits; this plan never automatically appends `I accept the cost` to user requests.

## 10. Phase H: independent review and activation

Before activation, an independent explorer reviews the final code/diff, source/reader preservation receipts, full-corpus verification, retrieval losses, card/sheet integrity, live answer checks, and translation comparisons. Every identified blocker must be resolved and rechecked. Reviewing this plan alone does not prove an unimplemented parser or live model behavior works.

Activation requires a signed-off acceptance record listing all gates and residual limitations. Integrate the candidate code and candidate default namespace together, then restart relevant application processes so imports/caches select the new corpus. Verify the actual effective namespace and canonical author/readable title. Do not publish the new author route against G6 vectors. Remote pushes/deployment are outside this document's planning authority.

Keep G6 namespace, code revision, accepted sheets, EPUB hashes, and evaluation receipts. For rollback, restore the complete accepted G6 code/config and namespace together using the normal reviewed deployment process, then restart processes; changing only the namespace while leaving the new author/readable list active is not a complete rollback. Preserve candidate receipts for diagnosis. No namespace deletion, historical-snapshot replacement, destructive Git reset, or broad cleanup is needed.

## 11. Completion checklist

- [x] Owner confirmed G6 complete; starting revision `80b4490`, G6 namespace and v004 sheet recorded; historical UNTRUSTED run retained without relabeling.
- [x] Accepted baseline manifests captured and a source-based comparison rubric/panel recorded before semantic acceptance; no G6 rerun performed.
- [x] Source hashes, note-attribution audit, and 31-book/604-chapter contract checked; uncertain edition text retained and flagged rather than silently corrected.
- [x] Explicit OLL source IDs/profile implemented; subsequently authorized guards stay within three existing graph-node functions.
- [x] Every G6 source/embedding/reader/batch output unchanged; existing caps/batching/source inputs preserved, with the separately authorized fidelity safeguards. Focused and independent offline tests pass without required skips; full baseline/candidate comparison has the same 29 environment-sensitive failures and no new failures.
- [x] Frozen successor snapshot/preparation and namespace agree; existing goldens retained.
- [x] Explicitly authorized full-corpus upload and verification pass in isolated namespace: 20,169 records and 32 logical works.
- [x] Accepted-sheet replay and two nonempty OLL probes pass; no old anchor loss. Two small rank changes investigated, with unchanged old-source top-eight sets.
- [x] Exact reviewed v005 promotion: 12 additions, all 109 old cards unchanged, 121 anchors verified; historical diagnostic scores retained without relabeling.
- [x] Sampled raw/displayed answers and short translations pass independent reasonable-fidelity review, with the explicit minor reference-note formatting exception above.
- [x] Independent release audit passed; code/config integrated together, fresh API/default verified, and G6 rollback preserved. No existing Agora server was running to restart.

Completion receipts are linked in the report. No remote push/deployment, full G6 quiz rerun, or sealed-holdout evaluation was performed.
