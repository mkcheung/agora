# Scorecard r-20261207-011357

- Sheet: v002 (62 cards, 4 holdout), content `b788cd994d35`
- Grader: g-eaa3d7; judge: openai:gpt-4.1
- Agora: ask:answer_question · anthropic:claude-sonnet-5-5 · k=8 · ns epub-v1-af3618240dd4d0fc · git db6b464 (dirty)
- Judged-metric trust: **TRUSTED**

## Headline (58 main cards)

| Metric | Value | Share |
|---|---|---|
| Found (right paragraph retrieved) | 48/49 | 98% |
| Complete (key points covered) | 108.5/116 | 94% |
| Faithful (claims supported) | 639/668 | 96% |
| Fully passing cards | 21/58 | 36% |

Errors: 0. Answers with no citations: 5. Wrongful refusals: 4.

## Retrieval

- hit rank distribution: rank 1: 34, rank 2: 5, rank 3: 5, rank 4: 2, rank 5: 2
- MRR: 0.80; near hits: 0
- evidence recall: 96%

## Citation integrity

- cited the anchor paragraph: 41/49
- quotes verified: 185/185
- trivial quotes: 7; invented ids: 0; label mismatches: 0; no citations: 5; self-check disagreements: 0

## Coverage and support

- coverage: covered 108, partial 1, absent 4, unverified 3, judge error 0
- support: supported 639, not supported 15, contradicted 2, unverified 12, judge error 0, uncited claims 264, unmapped inline citations (M13) 9
- answers with at least one unsupported claim: 17
- premise corrected: 8/9

## By author

| Author | Found | Complete | Faithful |
|---|---|---|---|
| Adam Smith | 6/6 | 11/12 (92%) | 77/81 (95%) |
| David Hume | 6/6 | 14/14 (100%) | 83/84 (99%) |
| Edmund Burke | 7/7 | 16/16 (100%) | 69/73 (95%) |
| Immanuel Kant | 7/8 | 15.5/18 (86%) | 105/114 (92%) |
| John Locke | 5/5 | 11/12 (92%) | 67/70 (96%) |
| John Stuart Mill | 4/4 | 11/12 (92%) | 69/69 (100%) |
| Mary Wollstonecraft | 6/6 | 14/14 (100%) | 75/78 (96%) |
| Thomas Hobbes | 7/7 | 16/18 (89%) | 94/99 (95%) |

## By work

| Work | Found | Complete | Faithful |
|---|---|---|---|
| A Vindication of the Rights of Woman | 6/6 | 14/14 (100%) | 75/78 (96%) |
| An Enquiry Concerning Human Understanding | 6/6 | 14/14 (100%) | 83/84 (99%) |
| An Essay Concerning Humane Understanding, Volume 1 / MDCXC, Based on the 2nd Edition, Books 1 and 2 | 3/3 | 5/6 (83%) | 29/30 (97%) |
| An Inquiry into the Nature and Causes of the Wealth of Nations | 6/6 | 11/12 (92%) | 77/81 (95%) |
| Fundamental Principles of the Metaphysic of Morals | 2/2 | 3/4 (75%) | 19/24 (79%) |
| Leviathan | 7/7 | 16/18 (89%) | 94/99 (95%) |
| On Liberty | 2/2 | 6/6 (100%) | 38/38 (100%) |
| Reflections on the Revolution in France | 7/7 | 16/16 (100%) | 69/73 (95%) |
| Second Treatise of Government | 2/2 | 6/6 (100%) | 38/40 (95%) |
| The Critique of Pure Reason | 5/6 | 12.5/14 (89%) | 86/90 (96%) |
| The Subjection of Women | 1/1 | 2/2 (100%) | 14/14 (100%) |
| Utilitarianism | 1/1 | 3/4 (75%) | 17/17 (100%) |

## Sealed holdout (4 cards, reported separately)

Found 3/3; Complete 94%; Faithful 94%; errors 0

## Grader health

- GRADER HEALTH  controls 24/24 must-pass ✓ · evidence rejected 19/1726 · claim coverage 0.94 · trust TRUSTED
- consistency 178/179 (99%) · owner agreement: not yet calibrated (grader g-eaa3d7)

## Warnings

- corpus_version differs from the sheet's for 62 card(s): matching used text containment only
