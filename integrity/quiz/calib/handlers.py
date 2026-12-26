"""CLI handlers: ``integrity calib <step>`` (the plan's steps) and ``integrity calibrate --blind`` (the owner)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

from integrity.cli import CALIB_STEPS
from integrity.common import storage
from integrity.common.settings import Settings
from integrity.quiz.calib import rules, steps
from integrity.quiz.calib.steps import Paths, StepError


def paths(args: argparse.Namespace, settings: Settings) -> Paths:
    root = Path(args.private_dir) if args.private_dir else settings.project_root.parent / "agora-calibration-private"
    return Paths(settings, args.sample, root)


def cmd_blind(args: argparse.Namespace, settings: Settings) -> int:
    """The owner's blind session for one stage. It loads no model client and makes no calls."""
    from integrity.quiz.calib.session import Session
    p = paths(args, settings)
    try:
        sheet = p.read(f"stage-{args.stage}.json")
    except StepError as e:
        print(f"integrity calibrate: {e}", file=sys.stderr)
        return 1
    with storage.FileLock(p.private / "session.lock"):
        return Session(sheet, p.private / f"answers-{args.stage}.jsonl").run()


# steps that may write a public file; the next step refuses until the public folder is committed in git
_WRITES_PUBLIC = ("prereg", "commit-tests", "draw-a", "tag-sheet", "draw-missed", "trapcheck", "decide", "draw-b",
                  "reveal")


def cmd_calib(args: argparse.Namespace, settings: Settings) -> int:
    p = paths(args, settings)
    try:
        code = _STEPS[args.step](p, args)
    except (ValueError, OSError) as e:  # StepError, CommitError, SourceError, DrawError, a missing or existing file
        print(f"integrity calib {args.step}: {e}", file=sys.stderr)
        return 1
    if code == 0 and args.step in _WRITES_PUBLIC and not args.plan:
        print(f"now commit the public folder (git add {p.public} && git commit): the next step checks it")
    return code


def _say(obj: Any) -> int:
    print(obj)
    return 0


def _replace(p: Paths, args: argparse.Namespace) -> int:
    if not args.test_id:
        raise StepError("replace needs --test-id and --reason")
    return _say(steps.replace(p, args.test_id, args.reason or ""))


def _draw_a(p: Paths, args: argparse.Namespace) -> int:
    if not (args.provisional_run and args.provisional_data_dir):
        raise StepError("draw-a needs --provisional-run and --provisional-data-dir")
    return _say(steps.draw_stage_a(p, args.provisional_run, Path(args.provisional_data_dir)))


def _trapcheck(p: Paths, args: argparse.Namespace) -> int:
    from integrity.quiz.calib import trapcheck
    if args.plan:  # no calls: needs only the committed test items
        steps.verified_prereg(p, "prereg-tests.json")
        return _say(trapcheck.plan(steps.trap_cases(p), p.settings, _token_counter()))
    if not p.public_has("freeze-rulings.json"):  # a commit point: the freeze is in git before any judge result
        steps.freeze_rulings(p)
        return _say("the rulings are frozen; no judge was called. Commit, then run trapcheck again for the judge")
    pre = steps.ready_for_trapcheck(p)
    cases = steps.trap_cases(p)
    var = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}.get(p.settings.models.judge.split(":")[0])
    if var and not os.environ.get(var):
        raise StepError(f"the judge model {p.settings.models.judge} needs {var}")
    with storage.FileLock(p.private / "trapcheck.lock"):
        judge = _judge(p.settings)
        if judge.grader_version != pre["grader_version"]:
            raise StepError(f"grader {judge.grader_version} is not the pre-registered {pre['grader_version']}")
        trapcheck.run([c for _, c, _ in cases], judge, p.private / "trapcheck.jsonl",
                      p.settings.checks.quote_min_words, retry_errors=args.retry_errors)
    if not steps.finish_trapcheck(p):
        return _say("some traps are undecided (judge errors): run trapcheck --retry-errors")
    return _say("every trap is decided; the results are frozen")


def _judge(settings: Settings) -> Any:
    from integrity.common.llm import LangChainModelClient
    from integrity.quiz.grading.judge import Judge
    client = LangChainModelClient(settings.models.judge, temperature=settings.models.temperature,
                                  max_retries=settings.judge.max_retries)
    return Judge.from_settings(client, settings)


def _token_counter() -> Any:
    try:
        import tiktoken
        enc = tiktoken.get_encoding("o200k_base")  # the tokenizer of the gpt-4.1 judge
        return lambda text: len(enc.encode(text))
    except Exception:  # noqa: BLE001  (no tokenizer: a stated approximation)
        print("note: tiktoken unavailable; tokens approximated as characters / 4", file=sys.stderr)
        return lambda text: len(text) // 4


def _decide(p: Paths, args: argparse.Namespace) -> int:
    """Prints STOP or CONTINUE only: the counts stay in the private decision.json until the reveal (plan §3)."""
    if p.has("stage-b.json") and not p.public_has("freeze-b.json"):  # a commit point, as in trapcheck
        steps.freeze_stage_b(p)
        return _say("Stage B's answers are frozen; nothing is decided yet. Commit, then run decide again")
    d = steps.decide(p)
    if d["outcome"] == rules.STAGE_B:
        return _say("CONTINUE: Stage B is needed (calib draw-b, then calibrate --blind --stage b, then decide)")
    return _say("STOP: the decision is made; run calib reveal to check it and publish the result")


def _status(p: Paths, args: argparse.Namespace) -> int:
    """Which steps are done, by file presence only (nothing hidden is read)."""
    names = ["seeds.json", "eligible.json", "tests-draft.json", "rejected.json", "tests.json", "draw-info-a.json",
             "stage-a.json", "answers-a.jsonl", "stage-tag.json", "answers-tag.jsonl", "reviewer-tags.json",
             "stage-missed.json", "answers-missed.jsonl", "rulings-view.json", "recheck-sheet.json", "rulings.json",
             "reviewer-recheck.json", "trapcheck.jsonl", "stage-b.json", "answers-b.jsonl", "decision.json"]
    for n in names:
        print(f"{'done' if p.has(n) else '    '}  private/{n}")
    public = ["prereg.json", "prereg-tests.json", "manifest-a.json", "freeze-a.json", "manifest-tag.json",
              "freeze-tags.json", "manifest-missed.json", "freeze-rulings.json", "freeze-trapcheck.json",
              "manifest-b.json", "freeze-b.json", "result.json"]
    for n in public:
        print(f"{'done' if p.public_has(n) else '    '}  public/{n}")
    return 0


_STEPS = {
    "init": lambda p, a: _say(steps.init(p) or f"created {p.private}"),
    "prereg": lambda p, a: _say(f"wrote {p.public / 'prereg.json'} (attempt {steps.prereg(p)['attempt']})"),
    "draw-tests": lambda p, a: _say(steps.draw_tests(p)),
    "replace": _replace,
    "check-tests": lambda p, a: _say("\n".join(steps.check_tests(p)) or "tests.json is valid"),
    "commit-tests": lambda p, a: _say(steps.commit_tests(p)),
    "draw-a": _draw_a,
    "tag-sheet": lambda p, a: _say(f"{steps.tag_sheet(p)} sentences to tag"),
    "draw-missed": lambda p, a: _say(f"{steps.draw_missed(p)} missed-sentence items"),
    "rulings-sheet": lambda p, a: _say(steps.rulings_sheet(p)),
    "trapcheck": _trapcheck,
    "decide": _decide,
    "draw-b": lambda p, a: _say(steps.draw_stage_b(p)),
    "reveal": lambda p, a: _say(f"wrote {steps.reveal(p)}"),
    "status": _status,
}
assert tuple(_STEPS) == CALIB_STEPS
