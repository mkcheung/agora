"""Judge calibration against the owner (JUDGE_CALIBRATION_PLAN.md).

Modules, in the order data flows through them:
- verdicts: the one table that compares the owner's answer with the judge's verdict;
- population: real items from saved runs (strata, passages, exclusions);
- sources: the source runs, the provisional run's checks and the simulated run for the capacity check;
- flow, sample: the pre-registered, seeded draw of real items;
- testitems: traps and decoys (drawing, validation);
- commit: salted-hash commit and reveal of private files;
- sheet, session: the stage sheets and the blind grading session (no model client);
- missed: sentences the judge never support-checked;
- rulings: Step 9's validity rulings and the reviewer's blind re-check;
- trapcheck: the judge alone on the frozen traps;
- stats, rules, tally: bounds, the pre-registered decision and the counts behind it;
- repeat: the one repeat after INCONCLUSIVE, and what it may never show again;
- steps, handlers: the plan's steps in order, and the CLI;
- state: the report-card lookup (none / pending / result).
"""
