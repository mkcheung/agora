# Scorecard r-20261210-051819

- Sheet: v003 (22 cards, 2 holdout; sheet has 84 cards, 6 holdout), content `260cf489ff6f`
- Grader: g-eaa3d7; judge: openai:gpt-4.1
- Agora: ask:answer_question · anthropic:claude-sonnet-5-5 · k=8 · ns epub-v1-d26966d8da15b057 · git 1b3cc03 (dirty)
- Judged-metric trust: **UNTRUSTED**

## Headline (20 main cards)

| Metric | Value | Share |
|---|---|---|
| Found (right paragraph retrieved) | 15/15 | 100% |
| Complete (key points covered) (UNTRUSTED) | 38.5/40 | 96% |
| Faithful (claims supported) (UNTRUSTED) | 198/203 | 98% |
| Fully passing cards (UNTRUSTED) | 10/20 | 50% |

Errors: 0. Answers with no citations: 0. Wrongful refusals: 0.

## Retrieval

- hit rank distribution: rank 1: 10, rank 2: 1, rank 3: 1, rank 4: 2, rank 8: 1
- MRR: 0.76; near hits: 0
- evidence recall: 100%

## Citation integrity

- cited the anchor paragraph: 15/15
- quotes verified: 75/75
- trivial quotes: 0; invented ids: 0; label mismatches: 0; no citations: 0; self-check disagreements: 0

## Coverage and support (UNTRUSTED)

- coverage: covered 38, partial 1, absent 1, unverified 0, judge error 0
- support: supported 198, not supported 3, contradicted 0, unverified 2, judge error 0, uncited claims 78, unmapped inline citations (M13) 0
- answers with at least one unsupported claim: 4
- premise corrected: 5/5

## By author (UNTRUSTED)

| Author | Found | Complete | Faithful |
|---|---|---|---|
| Adam Smith | 3/3 | 4.5/6 (75%) | 36/37 (97%) |
| Benedictus de Spinoza | 3/3 | 8/8 (100%) | 44/47 (94%) |
| Cesare Beccaria | 3/3 | 8/8 (100%) | 43/43 (100%) |
| Jean-Jacques Rousseau | 2/2 | 6/6 (100%) | 24/24 (100%) |
| Thomas Paine | 2/2 | 6/6 (100%) | 30/31 (97%) |
| Voltaire | 2/2 | 6/6 (100%) | 21/21 (100%) |

## By work (UNTRUSTED)

| Work | Found | Complete | Faithful |
|---|---|---|---|
| A Discourse on Political Economy | 1/1 | 2/2 (100%) | 9/9 (100%) |
| A Discourse on the Arts and Sciences | 0/0 | 2/2 (100%) | 9/9 (100%) |
| A Theologico-Political Treatise | 3/3 | 8/8 (100%) | 44/47 (94%) |
| A Treatise on Toleration | 2/2 | 6/6 (100%) | 21/21 (100%) |
| On Crimes and Punishments | 3/3 | 8/8 (100%) | 43/43 (100%) |
| Rights of Man | 1/1 | 2/2 (100%) | 5/5 (100%) |
| The Age of Reason | 1/1 | 4/4 (100%) | 25/26 (96%) |
| The Social Contract | 1/1 | 2/2 (100%) | 6/6 (100%) |
| The Theory of Moral Sentiments, 1777 Text | 3/3 | 4.5/6 (75%) | 36/37 (97%) |

## Sealed holdout (2 cards, reported separately)

Found 2/2; Complete 100%; Faithful 100%; errors 0

## Grader health

- GRADER HEALTH  controls 23/24 must-pass ✗ · evidence rejected 2/690 · claim coverage 0.95 · trust UNTRUSTED
- consistency 60/61 (98%) · owner agreement: not yet calibrated (grader g-eaa3d7)
