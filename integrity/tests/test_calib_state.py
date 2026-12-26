"""Judge calibration: the report-card lookup, and reports that stay byte-identical until a calibration exists."""

import json

import pytest

from integrity.quiz import report
from integrity.quiz.calib import state
from integrity.tests.test_quiz_scorecard_report import build_golden_scorecard

GRADER = "g-golden"


def write(root, sample, prereg=None, result=None):
    d = root / "calibration" / sample
    d.mkdir(parents=True)
    (d / "prereg.json").write_text(json.dumps(prereg or {"sample": sample, "grader_version": GRADER,
                                                         "created_at": f"2026-12-{sample[-2:]}T00:00:00Z"}))
    if result:
        (d / "result.json").write_text(json.dumps({"sample": sample, **result}))


@pytest.fixture
def sc():
    s = build_golden_scorecard()
    s["run"]["grader_version"] = GRADER
    s["health"]["grader_version"] = GRADER
    return s


def test_no_calibration_folder_means_no_state(tmp_path):
    assert state.lookup(tmp_path, GRADER) == (None, None)


def test_another_graders_calibration_is_ignored(tmp_path):
    write(tmp_path, "s-26", {"sample": "s-26", "grader_version": "g-other", "created_at": "x"})
    assert state.lookup(tmp_path, GRADER) == (None, None)


def test_pending(tmp_path):
    write(tmp_path, "s-26")
    found, warning = state.lookup(tmp_path, GRADER)
    assert warning is None and found.status == "pending"
    assert found.line == f"calibration PROVISIONAL: sample s-26 pending (grader {GRADER})"


def test_pending_repeat_shows_the_last_result(tmp_path):
    write(tmp_path, "s-25", result={"outcome": "INCONCLUSIVE"})
    write(tmp_path, "s-26")
    assert "(last result: INCONCLUSIVE)" in state.lookup(tmp_path, GRADER)[0].line


@pytest.mark.parametrize(("result", "line"), [
    ({"outcome": "PASS", "false_pass_bound": 0.0722}, "calibrated: PASS (sample s-26), false-pass rate below 7.2%"),
    ({"outcome": "FAIL"}, "calibrated: FAIL (sample s-26)"),
    ({"outcome": "INCONCLUSIVE"}, "calibrated: INCONCLUSIVE (sample s-26)"),
    ({"outcome": "NOT CALIBRATED"}, "not calibrated (2 × inconclusive, sample s-26)"),
    ({"outcome": "PASS", "false_pass_bound": 0.1132, "warnings": ["completeness scores may be high"]},
     "calibrated: PASS (sample s-26), false-pass rate below 11.3%; warning: completeness scores may be high"),
])
def test_result_lines(tmp_path, result, line):
    write(tmp_path, "s-26", result=result)
    found = state.lookup(tmp_path, GRADER)[0]
    assert found.status == "result" and found.line == f"{line} (grader {GRADER})"


def test_a_malformed_file_warns_and_never_crashes(tmp_path):
    d = tmp_path / "calibration" / "s-26"
    d.mkdir(parents=True)
    (d / "prereg.json").write_text("{not json")
    found, warning = state.lookup(tmp_path, GRADER)
    assert found is None and "unreadable" in warning


@pytest.mark.parametrize("render", [report.render_terminal, report.render_scorecard_md])
def test_a_state_changes_exactly_one_line_and_replaces_the_legacy_one(sc, render):
    st = state.CalibrationState("result", "calibrated: PASS (sample s-26) (grader g-golden)")
    before, after = render(sc).splitlines(), render(sc, st).splitlines()
    changed = [(a, b) for a, b in zip(before, after, strict=True) if a != b]
    assert len(changed) == 1
    old, new = changed[0]
    assert "owner agreement" in old and "owner agreement" not in new and st.line in new


def test_the_report_command_shows_the_state(tmp_path, sc, capsys):
    from integrity.quiz import handlers

    class S:
        data_dir = tmp_path

    assert handlers._calibration(S, sc) is None
    write(tmp_path, "s-26")
    assert handlers._calibration(S, sc).status == "pending"
    (tmp_path / "calibration" / "s-26" / "prereg.json").write_text("{")
    assert handlers._calibration(S, sc) is None
    assert "unreadable" in capsys.readouterr().err
