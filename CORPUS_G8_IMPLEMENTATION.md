# G8 implementation and verification

Completed locally on 13 December 2026. G8 is the default on `main`.

| Release item | Value |
| --- | --- |
| Active namespace | `epub-v1-5c9d86f80cf5f5fa` |
| Previous namespace, retained | `epub-v1-0f8af5bf388fcf24` |
| Activation commit | `20f7e0f` |
| EPUB files / source-work IDs / readable titles | 49 / 72 / 66 |
| People / institutional author labels | 33 / 2 |
| Paragraph blocks / stored chunks | 24,709 / 26,911 |
| Integrity sheet | v008: 183 cards, including 15 new cards |
| Estimated cumulative API spend | $4.265520, within the $6 cap |

The shared Agora API/Stoa backend is running at `http://127.0.0.1:8000`.
Its health endpoint returned HTTP 200 after the final trials. There was no
Agora backend running before this release; unrelated services were left alone.
No remote Git push or hosted deployment was performed.

## Changes

Added the G8 source profiles, per-speaker attribution, ingestion registration,
work aliases, printed-unit reading selection, speaker-labelled modernization
inputs, and integrity eligibility/sampling support. Constitutional documents
use their institutional author labels. Disputed Federalist attribution remains
visible in source locators and reading text.

`philosophy_query.py` retains its existing nodes, state, edges and models. Its
edits are the approved author labels and classifier description, the reader
helper import/call, and the separately approved empty-title translation guard.

A narrow retrieval helper fetches verified stored Gettysburg evidence for
unambiguous work requests. Ambiguous or conflicting requests retain ordinary
retrieval. The original dense work probe remains recorded as 20/21; it was not
silently rerun or relabelled. The Gettysburg integrity question also succeeded
through ordinary retrieval.

## Validation

| Check | Result |
| --- | --- |
| Upload and remote verification | All 26,911 records acknowledged and checked; all 72 source-work IDs probed |
| G7 preservation | All 23,970 selected records and embedding inputs unchanged; 49 existing reader titles retain their model inputs and estimates |
| Existing-card retrieval replay | All 168 v007 cards checked on both routes; zero losses on either route |
| Classifier / constitutional retrieval checks | 12/12 and 5/5 passed |
| Modernization samples | Amendment II and Proclamation exceptions reviewed; owner approved both |
| Sheet publication | All 183 anchors check OK; previous 168 cards unchanged; sheets set to 0444 |
| New-card retrieval | All 15 target paragraphs retrieved at rank 1 |
| Final integrity grader health | TRUSTED; 24/24 required controls and 4/4 informational controls |
| Final offline suite | 1,177 passed; exact same 27 baseline keyless-preflight failures; zero skips |
| Application route | All 16 rows passed: 13 graph queries and 3 classification-only reading checks, with independent semantic review |
| Final trials | Second Amendment and Federalist No. 10 both cited the correct G8 sources; citations and displayed meaning independently reviewed |
| Activation | Current manifest, default namespace and effective namespace match; no namespace environment override |

The main integrity set covered 22/22 key points and supported 98/98 extracted
claims; 8/11 main cards fully passed. Four holdout cards are reported separately.
Individual citation/grading flags remain in the scorecard; TRUSTED describes
grader health, not a perfect score for every answer.

The first quiz command failed at sandbox DNS before any paid call. The approved
network retry generated the 15 answers but was UNTRUSTED because the judge
joined a control quotation with an ellipsis. The strict verifier correctly
rejected that quotation. The owner approved an opt-in, versioned support-prompt
clarification and one regrade. All 15 saved answers were reused byte for byte;
no retrieval or Agora answer was repeated for that regrade. The default v1
grader and verification criteria remain unchanged, and the original UNTRUSTED
run is preserved.

## Limits retained

- The existing graph requires at least three relevant documents before normal
  generation. The one-paragraph Second Amendment trial therefore used web
  fallback. It retained the full Gutenberg provision and distinguished web
  interpretation from that text. Document questions are not always corpus-only.
- Broad questions use limited retrieved context. The Declaration and Federalist
  No. 10 answers honestly described missing passages rather than inventing a
  complete account. No full-corpus answer quiz was run.
- Some displayed answers retain literal `<responseAnswer>` wrappers, as already
  documented in the plan. These were not changed in the hand-coded graph.
- Three Douglas grading spans exactly match printed source text but are
  rejected by the unchanged no-ellipsis rule. Other retained flags concern a
  three-word citation, citation assignment within paragraphs, and a closing
  evidence-limit sentence classified as refusal. They were not manually erased.
- One First Inaugural answer interprets an awkward Gutenberg sentence as an
  exception. Its core judicial-authority points are supported; that phrasing
  remains an interpretation caveat.

These checks support the reviewed outputs and preservation claims. They do not
guarantee the accuracy or completeness of every future model answer. A complete
rollback should restore the pre-G8 code and G7 namespace together.

## Evidence

- [TRUSTED saved-answer regrade](integrity_data/runs/r-20261213-174909/scorecard.md)
- [Original UNTRUSTED result](integrity_data/runs/r-20261213-074831/scorecard.md)
- [Checkpoint and receipts](reports/g8-integration/STATE.json)
- [Final offline suite receipt](reports/g8-integration/final-offline.json)
- [Application outputs and source evidence](reports/g8-integration/phase9_app.json)
- [Second Amendment trial](reports/g8-integration/phase9_second_amendment.json)
- [Federalist No. 10 trial](reports/g8-integration/phase9_federalist10.json)
- [Spend ledger summary](reports/g8-integration/final-spend.json)

Paid trials exercised the production service/graph path locally. HTTP health
was checked separately; no additional HTTP inference request was added.
