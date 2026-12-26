"""The committed configuration gives the official grader (judge calibration plan, decision D1)."""

from integrity.common.settings import load_settings
from integrity.quiz.grading.judge import Judge

OFFICIAL_GRADER = "g-acd18d"  # judge_support_v2; changing any judge prompt or grading setting changes this


def test_committed_config_gives_the_official_grader():
    settings = load_settings(env={})
    assert settings.judge.prompts["support"] == "judge_support_v2"
    assert Judge.from_settings(client=None, settings=settings).grader_version == OFFICIAL_GRADER
