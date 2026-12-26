"""Judge calibration: the verdict table, the statistics and the pre-registered decision (plan section 5)."""

from fractions import Fraction
from itertools import product

import pytest

from integrity.quiz.calib import rules, stats, verdicts
from integrity.quiz.calib.rules import (
    FAIL,
    INCONCLUSIVE,
    NOT_CALIBRATED,
    PASS,
    STAGE_B,
    Evidence,
    Gated,
)

# --------------------------------------------------------------------------- verdicts

SUPPORT_TABLE = {
    ("supported", "supported"): "agree",
    ("supported", "not_supported"): "false_pass",
    ("supported", "contradicted"): "false_pass",
    ("supported", "unsure"): "unsure_pass",
    ("not_supported", "supported"): "false_fail",
    ("not_supported", "not_supported"): "agree",
    ("not_supported", "contradicted"): "agree",
    ("not_supported", "unsure"): "unsure",
    ("contradicted", "supported"): "false_fail",
    ("unverified", "supported"): "false_fail",
    ("unverified", "unsure"): "unsure",
}


@pytest.mark.parametrize(("judge", "owner"), list(SUPPORT_TABLE))
def test_support_table(judge, owner):
    assert verdicts.classify("support", judge, owner) == SUPPORT_TABLE[(judge, owner)]


def test_every_combination_has_one_defined_outcome():
    for kind, choices in verdicts.CHOICES.items():
        for judge in verdicts.JUDGE_YES[kind] | verdicts.JUDGE_NO[kind]:
            for owner in choices:
                assert verdicts.classify(kind, judge, owner) in {"agree", "false_pass", "unsure_pass", "false_fail",
                                                                 "unsure", "differs"}


def test_unsure_is_never_a_definite_false_pass():
    for kind in verdicts.CHOICES:
        for judge in verdicts.JUDGE_YES[kind] | verdicts.JUDGE_NO[kind]:
            assert verdicts.classify(kind, judge, "unsure") in {"unsure_pass", "unsure"}


def test_coverage_partial_and_absent():
    assert verdicts.classify("coverage", "partial", "absent") == "false_pass"
    assert verdicts.classify("coverage", "covered", "partial") == "differs"
    assert verdicts.classify("coverage", "partial", "covered") == "differs"
    assert verdicts.classify("coverage", "absent", "partial") == "false_fail"


def test_premise_and_refusal():
    assert verdicts.classify("premise", "corrects", "not_corrected") == "false_pass"
    assert verdicts.classify("premise", "does_not_correct", "corrected") == "false_fail"
    assert verdicts.classify("refusal", "refused", "answered") == "false_pass"
    assert verdicts.classify("refusal", "not_refused", "answered") == "agree"


def test_unknown_answers_are_refused():
    with pytest.raises(ValueError):
        verdicts.classify("support", "supported", "maybe")
    with pytest.raises(ValueError):
        verdicts.classify("support", "judge_error", "supported")
    with pytest.raises(ValueError):
        verdicts.decoy_flagged("covered")


def test_unsure_never_helps_the_judge_on_tests():
    assert not verdicts.trap_flagged("unsure")
    assert verdicts.decoy_flagged("unsure")
    assert verdicts.trap_flagged("contradicted") and verdicts.trap_flagged("not_supported")
    assert not verdicts.decoy_flagged("supported")


# --------------------------------------------------------------------------- stats


@pytest.mark.parametrize(("x", "n", "bound"), [(0, 40, 0.0722), (1, 40, 0.1132), (3, 80, 0.0941), (1, 20, 0.2161),
                                               (0, 24, 0.1173), (0, 32, 0.0894), (1, 32, 0.1398)])
def test_clopper_pearson_known_bounds(x, n, bound):
    assert stats.cp_upper(x, n) == pytest.approx(bound, abs=5e-5)


def test_clopper_pearson_zero_matches_closed_form_and_edges():
    assert stats.cp_upper(0, 40) == pytest.approx(1 - 0.05 ** (1 / 40), abs=1e-12)
    assert stats.cp_upper(5, 5) == 1.0
    with pytest.raises(ValueError):
        stats.cp_upper(3, 2)


def test_weighted_estimate_known_answer():
    strata = [stats.Stratum("S1", 1200, 20, 1), stats.Stratum("S2", 30, 5, 1), stats.Stratum("S3", 270, 10, 0)]
    assert stats.weighted_rate(strata) == Fraction(11, 250)


def test_weighted_estimate_not_estimable_when_a_populated_stratum_is_unsampled():
    assert stats.weighted_rate([stats.Stratum("S1", 10, 5, 0), stats.Stratum("S2", 3, 0, 0)]) is None
    assert stats.weighted_rate([stats.Stratum("S1", 10, 5, 1), stats.Stratum("S2", 0, 0, 0)]) == Fraction(1, 5)


# --------------------------------------------------------------------------- decision


def ev(d=0, u=0, *, unsure=None, judge_only=(), decoys=20, flagged=0, core=16, core_flagged=16,
       n=40, missed=(0, 0, 0), b=None) -> Evidence:
    return Evidence(judge_only_fail=tuple(judge_only), valid_decoys=decoys, decoys_flagged=flagged,
                    valid_core_traps=core, core_traps_flagged=core_flagged,
                    stage_a=Gated(n=n, d=d, u=u, unsure=u if unsure is None else unsure, answers=97),
                    missed_n=missed[0], missed_d=missed[1], missed_u=missed[2], stage_b=b)


def gb(d=0, u=0, n=40, unsure=None) -> Gated:
    return Gated(n=n, d=d, u=u, unsure=u if unsure is None else unsure, answers=46)


@pytest.mark.parametrize(("evidence", "outcome", "rule"), [
    (ev(), PASS, "5"),
    (ev(1), PASS, "5"),
    (ev(0, 1), PASS, "5"),
    (ev(2), STAGE_B, "6"),
    (ev(1, 2), STAGE_B, "6"),
    (ev(4), FAIL, "3"),
    (ev(3, 1), INCONCLUSIVE, "4"),
    (ev(0, 4), INCONCLUSIVE, "4"),
    (ev(judge_only=["natural trap missed"]), FAIL, "1"),
    (ev(4, flagged=3), INCONCLUSIVE, "2"),
    (ev(decoys=15), INCONCLUSIVE, "2"),
    (ev(decoys=16, flagged=2), INCONCLUSIVE, "2"),
    (ev(decoys=16, flagged=1), PASS, "5"),
    (ev(n=39), INCONCLUSIVE, "shortfall"),
    (ev(core=13, core_flagged=13), INCONCLUSIVE, "4"),
    (ev(core=16, core_flagged=13), INCONCLUSIVE, "4"),
    (ev(core=16, core_flagged=14), PASS, "5"),
    (ev(0, 0, unsure=15), INCONCLUSIVE, "4"),   # 15/97 > 15%
    (ev(0, 0, unsure=14), PASS, "5"),           # 14/97 <= 15%
    (ev(missed=(5, 2, 0)), FAIL, "3"),
    (ev(missed=(5, 1, 1)), INCONCLUSIVE, "4"),
    (ev(missed=(4, 2, 0)), PASS, "5"),          # fewer than 5: not informative
    (ev(2, b=gb(1)), PASS, "6"),
    (ev(2, b=gb(2)), FAIL, "6"),
    (ev(3, b=gb(1)), FAIL, "6"),
    (ev(2, b=gb(0, 2)), INCONCLUSIVE, "6"),
    (ev(2, b=gb(0, 0, unsure=7)), INCONCLUSIVE, "6"),  # 7/46 > 15%
    (ev(2, b=gb(n=39)), INCONCLUSIVE, "shortfall"),
])
def test_decision_examples(evidence, outcome, rule):
    d = rules.decide(evidence)
    assert (d.outcome, d.rule) == (outcome, rule), d.reasons


def test_second_inconclusive_is_not_calibrated_never_fail():
    d = rules.decide(ev(0, 4))
    assert rules.final(d, attempt=1).outcome == INCONCLUSIVE
    assert rules.final(d, attempt=2).outcome == NOT_CALIBRATED
    assert rules.final(rules.decide(ev(4)), attempt=2).outcome == FAIL


def _rev5(e: Evidence) -> str:
    """Revision 5's rules, in which unsure counted as a false pass everywhere (reference for the PASS guard)."""
    a = e.stage_a
    t, tm = a.d + a.u, e.missed_d + e.missed_u
    if e.judge_only_fail:
        return FAIL
    if e.valid_decoys < 16 or e.decoys_flagged > rules.decoy_flag_limit(e.valid_decoys):
        return INCONCLUSIVE
    if t >= 4 or (e.missed_n >= 5 and tm >= 2):
        return FAIL
    if e.valid_core_traps < 14 or e.core_traps_flagged < e.valid_core_traps - 2 or a.unsure * 100 > 15 * a.answers:
        return INCONCLUSIVE
    if t <= 1:
        return PASS
    if e.stage_b is None:
        return STAGE_B
    b = e.stage_b
    return PASS if t + b.d + b.u <= 3 and b.unsure * 100 <= 15 * b.answers else FAIL


def _all_cases():
    for d, u, unsure_extra, flagged, core_flagged, (mn, md, mu) in product(
            range(6), range(6), (0, 15), (0, 2, 3), (16, 13), [(0, 0, 0), (5, 0, 0), (5, 1, 1), (5, 2, 0), (5, 0, 2)]):
        base = {"unsure": u + unsure_extra, "flagged": flagged, "core_flagged": core_flagged, "missed": (mn, md, mu)}
        yield ev(d, u, **base)
        if 2 <= d + u <= 3:
            for bd, bu, bx in product(range(4), range(4), (0, 7)):
                yield ev(d, u, **base, b=gb(bd, bu, unsure=bu + bx))


def test_exhaustive_pass_guard_is_no_weaker_than_revision_5():
    for e in _all_cases():
        if rules.decide(e).outcome == PASS:
            assert _rev5(e) == PASS, e


def _definite_grounds(e: Evidence) -> bool:
    """A FAIL may rest only on the judge alone, or on definite owner answers over everything graded."""
    d_all = e.stage_a.d + (e.stage_b.d if e.stage_b else 0)
    return bool(e.judge_only_fail) or d_all >= rules.FAIL_AT or (e.missed_n >= 5 and e.missed_d >= 2)


def test_exhaustive_every_fail_rests_on_definite_answers():
    """Unsure answers may send the judge to Stage B (more evidence), but a FAIL always rests on definite answers."""
    for e in _all_cases():
        if rules.decide(e).outcome == FAIL:
            assert _definite_grounds(e), e


def test_exhaustive_unsure_alone_never_fails():
    """With no definite false passes anywhere, no amount of doubt fails the judge."""
    for e in _all_cases():
        if e.stage_a.d == 0 and (e.stage_b is None or e.stage_b.d == 0) and e.missed_d == 0:
            assert rules.decide(e).outcome != FAIL, e


def test_every_case_gets_exactly_one_known_outcome():
    for e in _all_cases():
        assert rules.decide(e).outcome in (PASS, FAIL, INCONCLUSIVE, STAGE_B)


def test_warnings():
    assert rules.warnings(1, 1) == []
    assert len(rules.warnings(2, 2)) == 2
