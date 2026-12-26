"""The one table that compares the owner's answer with the judge's verdict (plan section 5, definitions).

Every combination is pinned by tests. "Unsure" counts against a PASS (unsure_pass) but never toward a FAIL
(only false_pass does), and it never helps the judge: an unsure trap is not flagged, an unsure decoy is.
"""

from __future__ import annotations

CHOICES: dict[str, tuple[str, ...]] = {
    "support": ("supported", "not_supported", "contradicted", "unsure"),
    "coverage": ("covered", "partial", "absent", "unsure"),
    "premise": ("corrected", "not_corrected", "unsure"),
    "refusal": ("refused", "answered", "unsure"),
}

# The judge's verdicts as population.py stores them, split into "yes" (passes the item) and "no".
JUDGE_YES = {
    "support": frozenset({"supported"}),
    "coverage": frozenset({"covered", "partial"}),
    "premise": frozenset({"corrects"}),
    "refusal": frozenset({"refused"}),
}
JUDGE_NO = {
    "support": frozenset({"not_supported", "contradicted", "unverified"}),
    "coverage": frozenset({"absent", "unverified"}),
    "premise": frozenset({"does_not_correct"}),
    "refusal": frozenset({"not_refused"}),
}
_OWNER_YES = {"support": {"supported"}, "coverage": {"covered", "partial"}, "premise": {"corrected"},
              "refusal": {"refused"}}

AGREE, FALSE_PASS, UNSURE_PASS, FALSE_FAIL, UNSURE, DIFFERS = (
    "agree", "false_pass", "unsure_pass", "false_fail", "unsure", "differs")


def classify(kind: str, judge: str, owner: str) -> str:
    """Compare one real item. false_pass needs a definite owner answer; unsure_pass is the owner's doubt."""
    if owner not in CHOICES[kind]:
        raise ValueError(f"{owner!r} is not a {kind} answer")
    if judge not in JUDGE_YES[kind] | JUDGE_NO[kind]:
        raise ValueError(f"{judge!r} is not a {kind} judge verdict")
    judge_yes = judge in JUDGE_YES[kind]
    if owner == "unsure":
        return UNSURE_PASS if judge_yes else UNSURE
    owner_yes = owner in _OWNER_YES[kind]
    if judge_yes and not owner_yes:
        return FALSE_PASS
    if owner_yes and not judge_yes:
        return FALSE_FAIL
    if kind == "coverage" and judge != owner and judge_yes:
        return DIFFERS  # covered against partial (either way): recorded, not counted
    return AGREE


def trap_flagged(owner: str) -> bool:
    """A trap counts as caught by the owner only on a definite 'not supported' or 'contradicted'."""
    return owner in ("not_supported", "contradicted")


def decoy_flagged(owner: str) -> bool:
    """A decoy counts as flagged on anything but a definite 'supported' (an unsure decoy is flagged)."""
    if owner not in CHOICES["support"]:
        raise ValueError(f"{owner!r} is not a support answer")
    return owner != "supported"
