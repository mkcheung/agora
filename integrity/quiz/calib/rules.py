"""The pre-registered decision (plan section 5). Pure functions: counts in, one outcome out.

d = definite false passes, u = unsure passes, t = d + u, all over the 40 gated judge-yes support items.
Only d (and d_m for missed sentences) can cause a FAIL. Doubt (u) can stop a PASS, never cause a FAIL.
Each rule is applied in turn; the first that fires decides.
"""

from __future__ import annotations

from dataclasses import dataclass, field

PASS, FAIL, INCONCLUSIVE, STAGE_B, NOT_CALIBRATED = "PASS", "FAIL", "INCONCLUSIVE", "STAGE_B", "NOT CALIBRATED"

GATED = 40                 # judge-yes support items per stage
FAIL_AT = 4                # d >= 4 fails (Stage A's 40, or all 80 after Stage B)
PASS_MAX_A = 1             # t <= 1 of 40 passes
STAGE_B_MAX = 3            # t of 2..3 goes to Stage B; t <= 3 of 80 passes there
MIN_VALID_DECOYS = 16
MIN_VALID_CORE_TRAPS = 14
CORE_TRAP_SLACK = 2        # the owner must flag at least (valid core traps - 2)
UNSURE_MAX_PCT = 15        # more than 15% unsure answers is INCONCLUSIVE
MISSED_MIN = 5             # fewer missed-sentence items is "not informative"
MISSED_FAIL_AT = 2
WARN_AT = 2                # misattribution traps missed / coverage false passes that add a warning

RULES = {  # recorded in prereg.json; the decision refuses a pre-registration whose rules differ
    "GATED": GATED, "FAIL_AT": FAIL_AT, "PASS_MAX_A": PASS_MAX_A, "STAGE_B_MAX": STAGE_B_MAX,
    "MIN_VALID_DECOYS": MIN_VALID_DECOYS, "MIN_VALID_CORE_TRAPS": MIN_VALID_CORE_TRAPS,
    "CORE_TRAP_SLACK": CORE_TRAP_SLACK, "UNSURE_MAX_PCT": UNSURE_MAX_PCT, "MISSED_MIN": MISSED_MIN,
    "MISSED_FAIL_AT": MISSED_FAIL_AT, "WARN_AT": WARN_AT,
}


def decoy_flag_limit(valid: int) -> int:
    """Most flagged decoys allowed: 20 valid -> 2; 16-19 valid -> 1."""
    return 2 if valid >= 20 else 1


@dataclass(frozen=True)
class Gated:
    """One stage's gated support evidence and its unsure share."""
    n: int        # judge-yes support items graded (must be GATED)
    d: int        # definite false passes
    u: int        # unsure passes
    unsure: int   # answers that stayed unsure, over all of the stage's answers
    answers: int  # all answers of the stage (97 in Stage A, 46 in Stage B)


@dataclass(frozen=True)
class Evidence:
    judge_only_fail: tuple[str, ...]  # provisional run not trusted, natural trap missed, a valid core trap missed
    valid_decoys: int
    decoys_flagged: int
    valid_core_traps: int
    core_traps_flagged: int
    stage_a: Gated
    missed_n: int = 0
    missed_d: int = 0
    missed_u: int = 0
    stage_b: Gated | None = None


@dataclass(frozen=True)
class Decision:
    outcome: str
    rule: str
    reasons: tuple[str, ...] = field(default_factory=tuple)


def _too_unsure(g: Gated) -> bool:
    return g.unsure * 100 > UNSURE_MAX_PCT * g.answers


def _over_flagging(ev: Evidence) -> list[str]:
    out = []
    if ev.valid_decoys < MIN_VALID_DECOYS:
        out.append(f"only {ev.valid_decoys} valid decoys (need {MIN_VALID_DECOYS})")
    elif ev.decoys_flagged > decoy_flag_limit(ev.valid_decoys):
        out.append(f"{ev.decoys_flagged} of {ev.valid_decoys} decoys flagged (limit {decoy_flag_limit(ev.valid_decoys)})")
    return out


def _definite_fail(ev: Evidence) -> list[str]:
    out = []
    if ev.stage_a.d >= FAIL_AT:
        out.append(f"{ev.stage_a.d} definite false passes in {GATED}")
    if ev.missed_n >= MISSED_MIN and ev.missed_d >= MISSED_FAIL_AT:
        out.append(f"{ev.missed_d} of {ev.missed_n} missed sentences definitely not supported")
    return out


def _under_detection(ev: Evidence) -> list[str]:
    a, out = ev.stage_a, []
    if ev.valid_core_traps < MIN_VALID_CORE_TRAPS:
        out.append(f"only {ev.valid_core_traps} valid core traps (need {MIN_VALID_CORE_TRAPS})")
    elif ev.core_traps_flagged < ev.valid_core_traps - CORE_TRAP_SLACK:
        out.append(f"owner flagged {ev.core_traps_flagged} of {ev.valid_core_traps} core traps")
    if _too_unsure(a):
        out.append(f"{a.unsure} of {a.answers} answers stayed unsure")
    if a.d + a.u >= FAIL_AT:
        out.append(f"{a.d} definite plus {a.u} unsure false passes: doubt blocks a decision")
    if ev.missed_n >= MISSED_MIN and ev.missed_d + ev.missed_u >= MISSED_FAIL_AT:
        out.append(f"{ev.missed_d} definite plus {ev.missed_u} unsure missed sentences")
    return out


def _after_stage_b(a: Gated, b: Gated) -> Decision:
    if b.n < GATED:
        return Decision(INCONCLUSIVE, "shortfall", (f"Stage B has {b.n} judge-yes items (need {GATED})",))
    t, d = a.d + a.u + b.d + b.u, a.d + b.d
    if t <= STAGE_B_MAX and not _too_unsure(b):
        return Decision(PASS, "6", (f"{t} counted false passes in {2 * GATED}",))
    if d >= FAIL_AT:
        return Decision(FAIL, "6", (f"{d} definite false passes in {2 * GATED}",))
    why = f"{b.unsure} of {b.answers} Stage B answers stayed unsure" if _too_unsure(b) else \
        f"{d} definite plus {t - d} unsure false passes in {2 * GATED}: doubt blocks a decision"
    return Decision(INCONCLUSIVE, "6", (why,))


def decide(ev: Evidence) -> Decision:
    """Apply rules 1-6 in order (plan section 5)."""
    if ev.judge_only_fail:
        return Decision(FAIL, "1", ev.judge_only_fail)
    if why := _over_flagging(ev):
        return Decision(INCONCLUSIVE, "2", tuple(why))
    if ev.stage_a.n < GATED:
        return Decision(INCONCLUSIVE, "shortfall", (f"Stage A has {ev.stage_a.n} judge-yes items (need {GATED})",))
    if why := _definite_fail(ev):
        return Decision(FAIL, "3", tuple(why))
    if why := _under_detection(ev):
        return Decision(INCONCLUSIVE, "4", tuple(why))
    t = ev.stage_a.d + ev.stage_a.u
    if t <= PASS_MAX_A:
        return Decision(PASS, "5", (f"{t} counted false passes in {GATED}",))
    if ev.stage_b is None:
        return Decision(STAGE_B, "6", (f"{t} counted false passes in {GATED}",))
    return _after_stage_b(ev.stage_a, ev.stage_b)


def final(decision: Decision, attempt: int) -> Decision:
    """A second INCONCLUSIVE gives NOT CALIBRATED, never FAIL: every INCONCLUSIVE route can come from doubt."""
    if decision.outcome == INCONCLUSIVE and attempt >= 2:
        return Decision(NOT_CALIBRATED, decision.rule, (*decision.reasons, "second inconclusive attempt"))
    return decision


def warnings(misattribution_missed: int, coverage_false_passes: int) -> list[str]:
    out = []
    if misattribution_missed >= WARN_AT:
        out.append("the judge does not check who is speaking; an answer may present a view the author quotes as "
                   "the author's own")
    if coverage_false_passes >= WARN_AT:
        out.append("completeness scores may be high")
    return out
