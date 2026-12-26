"""The plan's steps as functions (JUDGE_CALIBRATION_PLAN.md section 7). The CLI calls these.

Every step first checks the pre-registration: the grader, the rules and the calibration code are unchanged; every
public file the steps so far have written exists, is committed in git and never changed there; and every private
file committed so far still has its committed hash. Each step refuses to run out of order or twice. Private files
live outside the repo; until the reveal, the public folder holds only rules, totals and salted hashes. A stage's
answers are frozen (hashed) when the next step starts, and the reveal recomputes the decision and the seeded trap
draw from the frozen files.

Order: init, prereg, draw-tests (replace), check-tests, commit-tests, [the paid provisional quiz], draw-a,
[Stage A], tag-sheet, [tags], draw-missed, [the missed block], rulings-sheet, [rulings and re-check], trapcheck
(first run: freezes the rulings; second run: the paid judge calls), decide, then if needed draw-b, [Stage B],
decide (first run: freezes Stage B), decide; finally reveal. The public folder is committed after every step, so
each freeze is in git before the judge's results, or the decision, exist.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from integrity.common import storage
from integrity.common.schema import sha256_hex
from integrity.common.settings import Settings
from integrity.quiz.calib import (
    commit,
    missed,
    repeat,
    rules,
    sample,
    sources,
    tally,
    testitems,
)
from integrity.quiz.calib import population as P
from integrity.quiz.calib import rulings as R
from integrity.quiz.calib import stats as S
from integrity.quiz.calib.sheet import real_entry, stage_sheet, test_entry
from integrity.quiz.calib.sources import TRUSTED, official_grader

SIM_SEEDS = 60
PRIVATE_FILES_3A = ("seeds.json", "eligible.json")
PRIVATE_FILES_4 = ("tests.json", "rejected.json", "draw-info-tests.json")
FREEZES = {  # name: the private files it freezes (the step that freezes them is named in each function)
    "a": ("answers-a.jsonl",),
    "tags": ("answers-tag.jsonl", "reviewer-tags.json"),
    "rulings": ("answers-missed.jsonl", "rulings.json", "reviewer-recheck.json"),
    "trapcheck": ("trapcheck.jsonl",),
    "b": ("answers-b.jsonl",),
}
_DATA_RULES = ("long_shares", "long_target")  # measured at prereg, not code: excluded from the unchanged-rules check
PROGRESS = (  # once a private file exists, the public files the steps before it wrote must exist too
    ("draw-info-a.json", ("prereg-tests.json", "manifest-a.json")),
    ("stage-tag.json", ("freeze-a.json", "manifest-tag.json")),
    ("stage-missed.json", ("freeze-tags.json", "manifest-missed.json")),
    ("trapcheck.jsonl", ("freeze-rulings.json",)),
    ("stage-b.json", ("freeze-trapcheck.json", "manifest-b.json")),
)


PUBLIC_FILES = ("prereg.json", "prereg-tests.json", *(f"manifest-{s}.json" for s in ("a", "tag", "missed", "b")),
                *(f"freeze-{n}.json" for n in FREEZES), "result.json")  # with revealed/: every file the steps write


class StepError(ValueError):
    """A step cannot run (wrong order, a missing file, a changed private file or rule)."""


@dataclass(frozen=True)
class Paths:
    settings: Settings
    sample: str
    private_root: Path

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", self.sample):
            raise StepError(f"sample {self.sample!r}: use lower-case letters, digits and dashes")

    @property
    def private(self) -> Path:
        return self.private_root / self.sample

    @property
    def public(self) -> Path:
        return self.settings.data_dir / "calibration" / self.sample

    def read(self, name: str) -> Any:
        path = self.private / name
        if not path.exists():
            raise StepError(f"{path} does not exist yet")
        return storage.read_json(path)

    def has(self, name: str) -> bool:
        return (self.private / name).exists()

    def public_has(self, name: str) -> bool:
        return (self.public / name).exists()


# --------------------------------------------------------------------------- Step 3a: init and pre-registration


def init(p: Paths) -> None:
    """Create the private folder with fresh seeds and a candidates file for the reviewer to mark."""
    if p.private.exists():
        raise StepError(f"{p.private} already exists")
    p.private.mkdir(parents=True)
    storage.atomic_write_json(p.private / "seeds.json", {k: commit.new_seed() for k in ("real", "tests", "missed", "sim")})
    cands = [{"uid": i.uid, "author": i.answer.author, "long": i.long, "claim": i.claim, "span": i.answer_span}
             for a in sources.test_answers(p.settings) for i in P.items_of(a) if i.group in sample.GATED_GROUPS]
    storage.atomic_write_json(p.private / "candidates.json", cands)
    storage.atomic_write_json(p.private / "eligible.json", {k: [] for k in [*testitems.TRAP_KINDS, "decoy"]})


def prereg(p: Paths) -> dict[str, Any]:
    """Step 3a: write the public prereg.json once, with the rules and salted hashes of seeds and eligible lists.
    The attempt (1, or 2 for the one repeat after INCONCLUSIVE) follows from the grader's earlier samples."""
    if p.public_has("prereg.json"):
        raise StepError(f"{p.public / 'prereg.json'} already exists: a pre-registration is written once")
    _check_eligible(p)
    grader = official_grader(p.settings)
    for earlier in sorted((p.settings.data_dir / "calibration").glob("*/prereg.json")):  # the repeat rests on them
        _public_committed(Paths(p.settings, earlier.parent.name, p.private_root))
    attempt, repeat_of = repeat.attempt_for(p.settings.data_dir, p.sample, grader)
    code = _git_state(p.settings.project_root)
    if code["dirty_integrity"]:
        raise StepError("integrity/ has uncommitted changes: commit them first, so prereg records the code it runs")
    doc = {"sample": p.sample, "attempt": attempt, "repeat_of": repeat_of,
           "created_at": storage.iso_z(storage.utc_now()), "grader_version": grader,
           "code": code | {"calib_sha256": code_sha256()}, "rules": rules.RULES, "sampling": _sampling_rules(),
           "tests": _test_rules(sources.long_shares(p.settings)),
           "sources": {"real": [*sources.REAL_RUNS, "<provisional>"], "tests": list(sources.TEST_RUNS)},
           "cards_59_sha256": _cards_59_sha(p), "commitments": commit.commit(p.private, list(PRIVATE_FILES_3A))}
    storage.atomic_write_json(p.public / "prereg.json", doc, overwrite=False)
    return doc


def _check_eligible(p: Paths) -> None:
    elig, known = p.read("eligible.json"), {c["uid"] for c in p.read("candidates.json")}
    for kind, uids in elig.items():
        if kind not in [*testitems.TRAP_KINDS, "decoy"] or not uids or set(uids) - known or len(set(uids)) != len(uids):
            raise StepError(f"eligible.json: {kind} needs a non-empty list of distinct candidate uids")


def _sampling_rules() -> dict[str, Any]:
    return {"order": sample.ORDER, "quotas_a": sample.QUOTAS_A, "quotas_b": sample.QUOTAS_B,
            "author_cap": sample.AUTHOR_CAP, "provisional_target": sample.PROVISIONAL_TARGET,
            "spill_to_s1": sample.SPILL_TO_S1, "s3_share": P.S3_SHARE, "missed_limit": missed.LIMIT}


def _test_rules(shares: dict[str, float]) -> dict[str, Any]:
    return {"trap_kinds": testitems.TRAP_KINDS, "core_kinds": testitems.CORE_KINDS, "decoys": testitems.DECOYS,
            "old_59_runs": testitems.OLD_59_RUNS, "old_59_quota": testitems.OLD_59_QUOTA,
            "pairs_per_author": testitems.PAIRS_PER_AUTHOR, "natural_trap_card": testitems.NATURAL_TRAP_CARD,
            "max_subseeds": testitems.MAX_SUBSEEDS, "sim_seeds": SIM_SEEDS, "simulation": sources.SIMULATION,
            "long_shares": shares, "long_target": testitems.long_target(shares)}


def code_sha256() -> str:
    """One hash over the calibration package's source files, recorded at prereg and checked by every step."""
    h = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        h.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return h.hexdigest()


def _git(root: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as e:
        raise StepError(f"git {args[0]} failed in {root}: the calibration runs in the project's git checkout") from e


def _git_state(root: Path) -> dict[str, Any]:
    return {"commit": _git(root, "rev-parse", "HEAD"), "dirty_integrity": bool(_git(root, "status", "--porcelain",
                                                                                     "integrity"))}


def _public_committed(p: Paths) -> None:
    """Every file the steps wrote to the public folder is in git's last commit with the same bytes, and none was
    ever changed or deleted in git's history: a public file is written once, so a deleted freeze cannot silently
    re-open what it froze. Other files (a Finder .DS_Store) are not the calibration's and are not checked. The
    guarantee is as strong as the history: push each commit to a remote that refuses force-pushes (MANUAL 5.5)."""
    root, public = p.settings.project_root.resolve(), p.public.resolve()
    if root not in public.parents:
        raise StepError(f"{p.public} is not inside the project: its public files must be committed in git")
    rel = public.relative_to(root).as_posix()
    ours = lambda path: path.startswith(f"{rel}/") and _is_public_file(path[len(rel) + 1:])
    on_disk = [f for f in sorted(f.relative_to(root).as_posix() for f in public.rglob("*") if f.is_file()) if ours(f)]
    at_head = {path: blob for path, blob in _committed_blobs(root, rel).items() if ours(path)}
    now = dict(zip(on_disk, _git(root, "hash-object", "--", *on_disk).split(), strict=True)) if on_disk else {}
    if differ := sorted(f for f in {*now, *at_head} if now.get(f) != at_head.get(f)):
        raise StepError(f"{', '.join(differ)}: not committed as written. Commit the public folder after each step "
                        f"(git add {rel} && git commit), then run this step again")
    if any(ours(f) for f in _git(root, "log", "--format=", "--name-only", "-z", "--diff-filter=DMRT", "--",
                                 rel).split("\0")):
        raise StepError(f"a public file in {rel} was changed or deleted in git's history: the sample cannot go on")


def _committed_blobs(root: Path, rel: str) -> dict[str, str]:
    """{path: hash of its bytes} for every file under ``rel`` in git's last commit (``-z``: names never quoted)."""
    blobs = {}
    for line in _git(root, "ls-tree", "-r", "-z", "HEAD", "--", rel).split("\0"):
        if line:
            meta, path = line.split("\t", 1)  # "<mode> blob <hash>\t<path>"
            blobs[path] = meta.split()[2]
    return blobs


def _is_public_file(name: str) -> bool:
    return name in PUBLIC_FILES or name.startswith("revealed/")


def _cards_59_sha(p: Paths) -> str:
    return sha256_hex((p.settings.data_dir / "calibration" / "cards-59.json").read_text(encoding="utf-8"))


def _same(a: Any, b: Any) -> bool:
    return json.loads(json.dumps(a)) == json.loads(json.dumps(b))


def verified_prereg(p: Paths, *needs: str) -> dict[str, Any]:
    """The pre-registration, after every check a step needs: the public files in ``needs``, and those the steps
    done so far wrote (PROGRESS), exist and are committed; the grader, the rules and the calibration code are the
    pre-registered ones; every committed private file is unchanged, and each has its hash in a public file."""
    done = [name for private, public in PROGRESS if p.has(private) for name in public]
    for name in ("prereg.json", *needs, *done):
        if not p.public_has(name):
            raise StepError(f"{p.public / name} does not exist yet: run the steps before this one first")
    _public_committed(p)
    pre = storage.read_json(p.public / "prereg.json")
    if pre["grader_version"] != official_grader(p.settings):
        raise StepError(f"the official grader is now {official_grader(p.settings)}, not {pre['grader_version']}")
    fixed = lambda t: {k: v for k, v in t.items() if k not in _DATA_RULES}
    if not (_same(pre["rules"], rules.RULES) and _same(pre["sampling"], _sampling_rules())
            and _same(fixed(pre["tests"]), fixed(_test_rules({})))):
        raise StepError("the decision, sampling or test rules in the code differ from the pre-registered ones")
    if pre["code"]["calib_sha256"] != code_sha256():
        raise StepError("the calibration code has changed since the pre-registration")
    covered = dict(pre["commitments"])
    for path in [p.public / "prereg-tests.json", *sorted(p.public.glob("manifest-*.json")),
                 *sorted(p.public.glob("freeze-*.json"))]:
        if path.exists():
            covered |= storage.read_json(path)["commitments"]
    commit.verify(p.private, covered)
    if lost := sorted(set(storage.read_json(p.private / commit.SALTS)) - set(covered)):
        raise StepError(f"{', '.join(lost)} committed, but the public file holding the hash is gone")
    return pre


def _seen(p: Paths, pre: dict[str, Any]) -> repeat.Seen:
    return repeat.seen_in(p.settings.data_dir, pre.get("repeat_of"))


def _freeze(p: Paths, name: str) -> None:
    """Hash a finished stage's private files into public/freeze-<name>.json (once; later steps verify it)."""
    if not p.public_has(f"freeze-{name}.json"):
        doc = {"sample": p.sample, "freeze": name, "commitments": commit.commit(p.private, list(FREEZES[name]))}
        storage.atomic_write_json(p.public / f"freeze-{name}.json", doc, overwrite=False)


# --------------------------------------------------------------------------- Step 3b-4: traps and decoys


def _eligible_items(p: Paths, seen: repeat.Seen) -> tuple[dict[str, list[P.Item]], dict[str, P.Item], dict[str, int]]:
    answers = sources.test_answers(p.settings)
    items = {i.uid: i for a in answers for i in P.items_of(a)}
    elig = {k: [items[u] for u in uids if not seen.hides(items[u])] for k, uids in p.read("eligible.json").items()}
    return elig, items, sources.answers_by_author(answers)


def draw_tests(p: Paths) -> dict[str, Any]:
    """Step 3b: the seeded draw of traps and decoys (tests-draft.json), lowering the 59-card quota by whole pairs
    only while the capacity check fails."""
    pre = verified_prereg(p)
    if p.has("tests-draft.json"):
        raise StepError("the test items are already drawn; use replace for a claim the reviewer rejects")
    return _write_draw(p, pre, [], *_seeded_draw(p, pre, set()))


def replace(p: Paths, test_id: str, reason: str) -> dict[str, Any]:
    """Step 3b: reject a drawn claim (logged with its reason); the draw is re-run with every rejected claim
    skipped in the same seeded order, so the replacement is the next seeded candidate."""
    pre = verified_prereg(p)
    if p.public_has("prereg-tests.json"):
        raise StepError("the test items are committed: no replacement after Step 4")
    if not reason.strip():
        raise StepError("a replacement needs a reason")
    entry = next((e for e in p.read("tests-draft.json") if e["test_id"] == test_id), None)
    if entry is None:
        raise StepError(f"{test_id} is not in tests-draft.json")
    rejected = p.read("rejected.json")
    if entry["uid"] not in {r["uid"] for r in rejected}:  # already logged if an earlier replace stopped mid-write
        rejected.append({"test_id": test_id, "uid": entry["uid"], "kind": entry["kind"], "reason": reason,
                         "at": storage.iso_z(storage.utc_now())})
    drawn = _seeded_draw(p, pre, {r["uid"] for r in rejected})  # before any write: a failed redraw changes nothing
    return _write_draw(p, pre, rejected, *drawn)


def _seeded_draw(p: Paths, pre: dict[str, Any], skip: set[str]) -> tuple[int, testitems.TestDraw]:
    """The 59-card quota (the highest, in whole pairs, that passes the capacity check) and the draw it gives."""
    seen = _seen(p, pre)
    elig, _, by_author = _eligible_items(p, seen)
    seeds = p.read("seeds.json")
    for quota in range(pre["tests"]["old_59_quota"], -1, -2):
        d = testitems.draw_tests(elig, seeds["tests"], pre["tests"]["long_target"], by_author, quota, skip)
        if _stage_a_fills(p, pre, d, seeds["sim"], seen):
            return quota, d
    raise StepError("Stage A cannot be filled even with no test items from the 59-card authors")


def _write_draw(p: Paths, pre: dict[str, Any], rejected: list[dict[str, Any]], quota: int,
                d: testitems.TestDraw) -> dict[str, Any]:
    """The rejections first: if a write is cut short, running the same replace again gives the same draw."""
    info = {"old_59_quota": quota, "subseed": d.subseed, "long": pre["tests"]["long_target"], "rejected": len(rejected)}
    storage.atomic_write_json(p.private / "rejected.json", rejected)
    storage.atomic_write_json(p.private / "tests-draft.json", testitems.skeleton(d))
    storage.atomic_write_json(p.private / "draw-info-tests.json", info)
    return info


def _stage_a_fills(p: Paths, pre: dict[str, Any], d: testitems.TestDraw, sim_seed: str, seen: repeat.Seen) -> bool:
    """Capacity check: Stage A gets its 40 gated items in every one of SIM_SEEDS draws, each with its own simulated
    provisional run; a repeat uses the first sample's real provisional run, less everything it showed."""
    used = {i.answer.card.card_id for _, i in d.picks if i.answer.run_id in testitems.OLD_59_RUNS}
    real = [i for a in sources.real_answers(p.settings) for i in P.items_of(a)]
    keys = frozenset().union(*(i.passage_keys for _, i in d.picks)) | seen.keys
    old = sources.test_answers(p.settings)
    first = (sources.first_provisional(p.settings, pre["repeat_of"], pre["grader_version"])
             if pre["repeat_of"] else None)
    skip = used | {testitems.NATURAL_TRAP_CARD}
    for k in range(SIM_SEEDS):
        prov = first if first is not None else sources.simulated_provisional(p.settings, old, used, f"{sim_seed}:{k}")
        items = [i for a in prov if a.card.card_id not in skip for i in P.items_of(a)]
        drawn = sample.draw(real + items, sample.QUOTAS_A, f"{sim_seed}:{k}", exclude_uids=seen.uids,
                            exclude_keys=keys)
        if len(drawn.gated) != rules.GATED:
            return False
    return True


_DRAWN = ("test_id", "role", "kind", "long", "uid", "run_id", "card_id", "claim_id", "author", "original_claim",
          "original_span")


def _draw_problem(p: Paths, pre: dict[str, Any]) -> str | None:
    """tests.json keeps the seeded draw, re-run from the committed seeds, lists and rejections: same quota, same
    items in the same order; only the trap fields (and a wrong-passage trap's passage) are filled in by hand."""
    quota, d = _seeded_draw(p, pre, {r["uid"] for r in p.read("rejected.json")})
    entries = [e for e in p.read("tests.json") if e["role"] != "natural"]
    if quota != p.read("draw-info-tests.json")["old_59_quota"]:
        return f"the seeded draw gives a 59-card quota of {quota}, not the recorded one"
    if [[e[k] for k in _DRAWN] for e in entries] != [[e[k] for k in _DRAWN] for e in testitems.skeleton(d)]:
        return "tests.json does not keep the seeded draw (same items, same order; only trap fields filled in)"
    return None


def check_tests(p: Paths) -> list[str]:
    """Step 3b: every rule the built tests.json must meet (an empty list means it is valid)."""
    pre = verified_prereg(p)
    elig, items, by_author = _eligible_items(p, _seen(p, pre))
    every = p.read("tests.json")
    entries = [e for e in every if e["role"] != "natural"]
    if problem := _draw_problem(p, pre):
        return [problem]
    return testitems.check_natural(every, items) + testitems.check_file(
        entries, items, {k: {i.uid for i in v} for k, v in elig.items()}, by_author, pre["tests"]["long_target"],
        p.read("draw-info-tests.json")["old_59_quota"])


def commit_tests(p: Paths) -> dict[str, str]:
    """Step 4: commit the salted hashes of the built test file, the rejections and the draw's record (once)."""
    if problems := check_tests(p):
        raise StepError("tests.json is not valid: " + "; ".join(problems))
    doc = {"sample": p.sample, "created_at": storage.iso_z(storage.utc_now()),
           "commitments": commit.commit(p.private, list(PRIVATE_FILES_4))}
    storage.atomic_write_json(p.public / "prereg-tests.json", doc, overwrite=False)
    return doc["commitments"]


def _tests_with_items(p: Paths) -> tuple[list[dict[str, Any]], list[P.Item]]:
    items = {i.uid: i for a in sources.test_answers(p.settings) for i in P.items_of(a)}
    tests = p.read("tests.json")
    return tests, [items[e["uid"]] for e in tests]


def _test_keys(p: Paths) -> frozenset[str]:
    """Every passage a trap, a decoy or the natural trap shows: never shown again."""
    tests, items = _tests_with_items(p)
    return frozenset().union(*(testitems.shown_keys(e, it) for e, it in zip(tests, items, strict=True)))


def _skip_cards(tests: list[dict[str, Any]]) -> set[str]:
    """Cards whose old answers are test items give no real item, nor does the natural trap's card."""
    return {e["card_id"] for e in tests if e["run_id"] in testitems.OLD_59_RUNS} | {testitems.NATURAL_TRAP_CARD}


# --------------------------------------------------------------------------- Step 6-7: the provisional run and Stage A


def draw_stage_a(p: Paths, provisional_run: str, provisional_data_dir: Path) -> dict[str, Any]:
    """Step 7: check the provisional run, then draw Stage A. A run that is not TRUSTED is a judge FAIL (rule 1)
    before any grading: its label is recorded and no stage is drawn."""
    pre = verified_prereg(p, "prereg-tests.json")
    if p.has("draw-info-a.json"):
        raise StepError("Stage A is already drawn")
    sources.check_provisional_run(p.settings, provisional_run, provisional_data_dir, pre["grader_version"])
    if pre["cards_59_sha256"] != _cards_59_sha(p):
        raise StepError("cards-59.json has changed since the pre-registration")
    label = sources.provisional_label(storage.run_dir(provisional_data_dir, provisional_run),
                                      p.settings.judge.controls_per_run)
    info: dict[str, Any] = {"provisional_run": provisional_run, "provisional_data_dir": str(provisional_data_dir),
                            "label": label}
    if label != TRUSTED:
        storage.atomic_write_json(p.private / "draw-info-a.json", info, overwrite=False)
        manifest = {"sample": p.sample, "stage": "a", "items": 0, "judge_fail": label,
                    "commitments": commit.commit(p.private, ["draw-info-a.json"])}
        storage.atomic_write_json(p.public / "manifest-a.json", manifest, overwrite=False)
        return manifest
    tests, test_items = _tests_with_items(p)
    real = _real_items(p, provisional_run, provisional_data_dir, _skip_cards(tests))
    seen = _seen(p, pre)
    d = sample.draw(real, sample.QUOTAS_A, p.read("seeds.json")["real"], exclude_uids=seen.uids,
                    exclude_keys=_test_keys(p) | seen.keys)
    info |= {"population": dict(Counter(i.group for i in real)), "shortfall": d.shortfall,
             "dropped_for_clash": d.dropped_for_clash, "provisional_share": d.provisional_share}
    storage.atomic_write_json(p.private / "draw-info-a.json", info, overwrite=False)
    entries = [real_entry(i) for i in d.items]
    entries += [test_entry(e, it) for e, it in zip(tests, test_items, strict=True) if e["role"] != "natural"]
    return _write_stage(p, "a", stage_sheet(entries, p.read("seeds.json")["real"], "a"), d, ("draw-info-a.json",))


def _real_items(p: Paths, run: str, data_dir: Path, skip_cards: set[str]) -> list[P.Item]:
    srcs = [P.Source(r, p.settings.data_dir) for r in sources.REAL_RUNS] + [P.Source(run, data_dir, provisional=True)]
    items = P.load_items(srcs, official_grader(p.settings))
    return [i for i in items if not (i.answer.provisional and i.answer.card.card_id in skip_cards)]


def _write_stage(p: Paths, stage: str, entries: list[dict[str, Any]], d: sample.Draw | None,
                 also: tuple[str, ...] = ()) -> dict[str, Any]:
    """Write a stage sheet and commit it (with ``also``) in public/manifest-<stage>.json: totals and hashes only.
    An empty stage gets an empty answers file, so it is frozen like any other."""
    name = f"stage-{stage}.json"
    if p.has(name):
        raise StepError(f"{name} already exists")
    storage.atomic_write_json(p.private / name, entries, overwrite=False)
    if not entries:
        storage.atomic_write_text(p.private / f"answers-{stage}.jsonl", "", overwrite=False)
    manifest: dict[str, Any] = {"sample": p.sample, "stage": stage, "items": len(entries),
                                "commitments": commit.commit(p.private, [name, *also])}
    if d is not None:
        manifest |= {"shortfall": d.shortfall, "gated": len(d.gated)}
    storage.atomic_write_json(p.public / f"manifest-{stage}.json", manifest, overwrite=False)
    return manifest


def graded(p: Paths, stage: str) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """(entry, answer) for a stage whose every item is answered; refuses an unfinished stage or a stray answer."""
    from integrity.quiz.calib import session
    sheet = p.read(f"stage-{stage}.json")
    answers = {r["n"]: r for r in session.load_answers(p.private / f"answers-{stage}.jsonl")}
    if sorted(answers) != list(range(len(sheet))):
        raise StepError(f"stage {stage}: {len(answers)} of {len(sheet)} items answered")
    for n, e in enumerate(sheet):
        if answers[n]["answer"] not in session.KEYS[e["display"]["kind"]].values():
            raise StepError(f"stage {stage}: answer {n} is {answers[n]['answer']!r}, not a choice the session offers")
    return [(e, answers[n]) for n, e in enumerate(sheet)]


def _require_trusted(p: Paths) -> dict[str, Any]:
    info = p.read("draw-info-a.json")
    if info["label"] != TRUSTED:
        raise StepError(f"the provisional run is {info['label']}: the judge FAIL is decided; run decide, then reveal")
    return info


# --------------------------------------------------------------------------- Step 8: the missed-sentence block


def _stage_answers(p: Paths, rows: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, P.Answer]:
    """The answers of a stage's real items, reloaded from their runs (the sheet keeps only ids)."""
    info = p.read("draw-info-a.json")
    real = _real_items(p, info["provisional_run"], Path(info["provisional_data_dir"]), set())
    wanted = {e["uid"].rsplit("/", 2)[0] for e, _ in rows if e["role"] == "real"}
    return {i.answer.uid: i.answer for i in real if i.answer.uid in wanted}


def tag_sheet(p: Paths) -> int:
    """Freeze Stage A's answers, then list every unchecked sentence of its real answers for tagging."""
    verified_prereg(p, "manifest-a.json")
    _require_trusted(p)
    if p.has("stage-tag.json"):
        raise StepError("the tag sheet already exists")
    rows = graded(p, "a")
    _freeze(p, "a")
    entries = missed.tag_sheet(list(_stage_answers(p, rows).values()), p.read("seeds.json")["missed"])
    _write_stage(p, "tag", [e | {"uid": e["sid"]} for e in entries], None)
    return len(entries)


def draw_missed(p: Paths) -> int:
    """Freeze both sets of tags, then draw up to 10 substantive missed sentences (stage-missed.json)."""
    verified_prereg(p, "manifest-tag.json")
    if p.has("stage-missed.json"):
        raise StepError("the missed-sentence block is already drawn")
    tags = graded(p, "tag")
    answers = _stage_answers(p, graded(p, "a"))
    never_again = _test_keys(p)
    usable = {e["sid"] for e, _ in tags if missed.shown_passages(answers[e["answer_uid"]], never_again)}
    chosen = missed.choose({e["sid"]: a["answer"] for e, a in tags}, p.read("reviewer-tags.json"),
                           p.read("seeds.json")["missed"], usable)
    _freeze(p, "tags")
    by_sid = {e["sid"]: e for e, _ in tags}
    entries = [missed.missed_entry(answers[by_sid[s]["answer_uid"]], s, by_sid[s]["display"]["sentence"], never_again)
               | {"uid": s} for s in chosen]
    _write_stage(p, "missed", entries, None)
    return len(entries)


# --------------------------------------------------------------------------- Step 9-10: rulings and trapcheck


def rulings_sheet(p: Paths) -> dict[str, int]:
    """Step 9's two sheets (private): what the owner may rule on, and every trap for the reviewer's blind re-check."""
    verified_prereg(p, "freeze-a.json", "manifest-missed.json")
    rows = graded(p, "a")
    graded(p, "missed")
    tests = {t["test_id"]: t for t in p.read("tests.json")}
    shown = {e["test_id"]: e["display"]["passages"] for e, _ in rows if e["role"] in ("trap", "decoy")}
    view = R.owner_view(rows, tests)
    storage.atomic_write_json(p.private / "rulings-view.json", view)
    storage.atomic_write_json(p.private / "recheck-sheet.json", R.recheck_sheet(list(tests.values()), shown))
    return {"to_rule": len(view), "to_recheck": sum(t["role"] == "trap" for t in tests.values())}


def freeze_rulings(p: Paths) -> None:
    """The first trapcheck command: check the missed block's answers, the rulings and the re-check, and freeze them.
    It calls no judge: the freeze is committed in git before any judge result exists."""
    verified_prereg(p, "manifest-missed.json")
    if p.public_has("freeze-rulings.json"):
        raise StepError("the rulings are already frozen")
    graded(p, "missed")
    if problems := R.problems(graded(p, "a"), p.read("rulings.json"), p.read("reviewer-recheck.json")):
        raise StepError("; ".join(problems))
    _freeze(p, "rulings")


def ready_for_trapcheck(p: Paths) -> dict[str, Any]:
    """Before any trapcheck call: the rulings are frozen and that freeze is committed (verified_prereg)."""
    pre = verified_prereg(p, "manifest-missed.json", "freeze-rulings.json")
    if p.public_has("freeze-trapcheck.json"):
        raise StepError("the trapcheck results are frozen: trapcheck has finished")
    return pre


def finish_trapcheck(p: Paths) -> bool:
    """After a trapcheck run: freeze its results once no trap is undecided (True), so nothing can change them."""
    try:
        _outcomes(p)
    except StepError:
        return False
    _freeze(p, "trapcheck")
    return True


def trap_cases(p: Paths) -> list[tuple[dict[str, Any], Any, P.Answer]]:
    """(entry, case, saved answer) for every trap and the natural trap."""
    from integrity.quiz.calib import trapcheck
    tests, items = _tests_with_items(p)
    return [(e, trapcheck.build_case(e, it.answer), it.answer) for e, it in zip(tests, items, strict=True)
            if e["role"] in ("trap", "natural")]


def _outcomes(p: Paths) -> dict[str, str]:
    from integrity.quiz.calib import trapcheck
    ids = [e["test_id"] for e in p.read("tests.json") if e["role"] in ("trap", "natural")]
    outcomes = trapcheck.read_outcomes(p.private / "trapcheck.jsonl", ids)
    if missing := sorted(t for t, o in outcomes.items() if o == trapcheck.UNDECIDED):
        raise StepError(f"{len(missing)} traps are undecided: run trapcheck (with --retry-errors for judge errors)")
    return outcomes


# --------------------------------------------------------------------------- Step 11: the decision, and Stage B


def decision(p: Paths, pre: dict[str, Any]) -> dict[str, Any]:
    """The decision, computed from the files alone (decide records it; reveal recomputes and compares)."""
    info = p.read("draw-info-a.json")
    base = {"sample": p.sample, "attempt": pre["attempt"], "provisional_run": info["provisional_run"]}
    if info["label"] != TRUSTED:
        return base | {"outcome": rules.FAIL, "rule": "1", "reasons": [f"the provisional run is {info['label']}"],
                       "warnings": [], "false_pass_bound": None}
    outcomes = _outcomes(p)
    natural = next(e["test_id"] for e in p.read("tests.json") if e["role"] == "natural")
    stage_b = graded(p, "b") if p.has("stage-b.json") else None
    t = tally.count(graded(p, "a"), graded(p, "missed"), stage_b, p.read("rulings.json"),
                    p.read("reviewer-recheck.json"), outcomes, natural, info["label"])
    d = rules.final(rules.decide(t.evidence), pre["attempt"])
    return base | {
        "outcome": d.outcome, "rule": d.rule, "reasons": list(d.reasons),
        "warnings": rules.warnings(t.tests["misattribution_missed"], t.smoke.get("COV:false_pass", 0)),
        **_bounds(t, info["population"]),
        "decoy_false_alarm_rate": _rate(t.tests["decoys_flagged"], t.tests["valid_decoys"]),
        "missed_informative": t.evidence.missed_n >= rules.MISSED_MIN,
        "draws": _draws(p, info, stage_b is not None),
        "evidence": t.evidence.__dict__ | {"stage_a": t.evidence.stage_a.__dict__,
                                           "stage_b": t.evidence.stage_b.__dict__ if t.evidence.stage_b else None},
        "tests": t.tests, "smoke": t.smoke, "findings": t.findings, "trap_outcomes": outcomes}


def _bounds(t: tally.Tally, population: dict[str, int]) -> dict[str, Any]:
    """The false-pass bound over the gated items (all, and the provisional ones), and the weighted estimate."""
    a, b = t.evidence.stage_a, t.evidence.stage_b
    n, counted = a.n + (b.n if b else 0), a.d + a.u + ((b.d + b.u) if b else 0)
    prov = [i for i in t.per_item if i["provisional"]]
    prov_false = sum(i["outcome"] in ("false_pass", "unsure_pass") for i in prov)
    return {"false_pass_bound": S.cp_upper(counted, n) if n else None, "counted_false_passes": counted, "gated": n,
            "weighted_estimate": _weighted(population, t.per_item), "provisional_items": len(prov),
            "provisional_bound": S.cp_upper(prov_false, len(prov)) if prov else None}


def _draws(p: Paths, info: dict[str, Any], stage_b: bool) -> dict[str, Any]:
    """What each seeded draw recorded: the trap draw, and the shortfalls of Stage A and Stage B."""
    b = storage.read_json(p.public / "manifest-b.json") if stage_b else None
    return {"tests": p.read("draw-info-tests.json"),
            "a": {k: info[k] for k in ("shortfall", "dropped_for_clash", "provisional_share")},
            "b": {k: b[k] for k in ("shortfall", "gated")} if b else None}


def decide(p: Paths) -> dict[str, Any]:
    """Step 11: apply the pre-registered rules to the frozen files, and record the outcome with every count behind it
    in the private decision.json. Every freeze it rests on must already be committed: none is made here."""
    info = p.read("draw-info-a.json")
    frozen: list[str] = []
    if info["label"] == TRUSTED:
        if not p.public_has("freeze-trapcheck.json"):
            raise StepError("run trapcheck first (again, if it stopped): it freezes its results when every trap is "
                            "decided")
        if p.has("stage-b.json") and not p.public_has("freeze-b.json"):
            raise StepError("Stage B's answers are not frozen: freeze them first (calib decide does), and commit")
        frozen = ["freeze-trapcheck.json", *(["freeze-b.json"] if p.has("stage-b.json") else [])]
    pre = verified_prereg(p, "manifest-a.json", *frozen)
    label = sources.provisional_label(storage.run_dir(Path(info["provisional_data_dir"]), info["provisional_run"]),
                                      p.settings.judge.controls_per_run)
    if label != info["label"]:
        raise StepError(f"the provisional run's scorecard now says {label}, not {info['label']} as at draw-a")
    out = decision(p, pre)
    storage.atomic_write_json(p.private / "decision.json", out)
    return out


def freeze_stage_b(p: Paths) -> None:
    """Freeze Stage B's answers once all are given; committed in git before the second decide computes anything."""
    verified_prereg(p, "manifest-b.json")
    if p.public_has("freeze-b.json"):
        raise StepError("Stage B's answers are already frozen")
    graded(p, "b")
    _freeze(p, "b")


def draw_stage_b(p: Paths) -> dict[str, Any]:
    """Stage B, only on a STAGE_B decision: 46 new real items, never one graded in Stage A nor a test passage."""
    pre = verified_prereg(p, "freeze-trapcheck.json")
    if p.has("stage-b.json"):
        raise StepError("Stage B is already drawn")
    if (outcome := decision(p, pre)["outcome"]) != rules.STAGE_B:
        raise StepError(f"the decision is {outcome}: Stage B is drawn only on STAGE_B")
    info = p.read("draw-info-a.json")
    tests, _ = _tests_with_items(p)
    real = _real_items(p, info["provisional_run"], Path(info["provisional_data_dir"]), _skip_cards(tests))
    seen = _seen(p, pre)
    graded_a = [e["uid"] for e, _ in graded(p, "a") if e["role"] == "real"]
    d = sample.draw(real, sample.QUOTAS_B, p.read("seeds.json")["real"] + ":B", exclude_uids=[*graded_a, *seen.uids],
                    exclude_keys=_test_keys(p) | seen.keys)
    return _write_stage(p, "b", stage_sheet([real_entry(i) for i in d.items], p.read("seeds.json")["real"], "b"), d)


def _rate(n: int, d: int) -> float | None:
    return round(n / d, 4) if d else None


def _weighted(population: dict[str, int], per_item: list[dict[str, Any]]) -> str | None:
    strata = [S.Stratum(g, population.get(g, 0), sum(i["group"] == g for i in per_item),
                        sum(i["group"] == g and i["outcome"] in ("false_pass", "unsure_pass") for i in per_item))
              for g in sample.GATED_GROUPS]
    est = S.weighted_rate(strata)
    return None if est is None else f"{est.numerator}/{est.denominator}"


# --------------------------------------------------------------------------- Step 12: the reveal


def reveal(p: Paths) -> Path:
    """Check every committed hash, recompute the decision from the frozen files, copy the private half and the
    provisional run into the repo, and publish result.json."""
    info = p.read("draw-info-a.json")
    needed = ["freeze-trapcheck.json", *(["freeze-b.json"] if p.has("stage-b.json") else [])] \
        if info["label"] == TRUSTED else []
    pre = verified_prereg(p, "manifest-a.json", *needed)
    if problem := _draw_problem(p, pre):
        raise StepError(problem)
    now = decision(p, pre)
    if now["outcome"] == rules.STAGE_B:
        raise StepError("Stage B comes first: the decision is not final")
    if not _same(p.read("decision.json"), now):
        raise StepError("decision.json was changed after decide: it does not match the decision the frozen files give")
    target = p.public / "revealed"
    if target.exists():
        raise StepError(f"{target} already exists")
    shutil.copytree(p.private, target)
    _copy_provisional_run(info["provisional_run"], Path(info["provisional_data_dir"]), p.settings.data_dir)
    result = {k: v for k, v in now.items() if k not in ("evidence", "trap_outcomes")}
    storage.atomic_write_json(p.public / "result.json", result | {"grader_version": pre["grader_version"]},
                              overwrite=False)
    return p.public / "result.json"


def _copy_provisional_run(run: str, src_dir: Path, data_dir: Path) -> None:
    dest = storage.run_dir(data_dir, run)
    if not dest.exists():
        shutil.copytree(storage.run_dir(src_dir, run), dest)
        line = next((r for r in storage.read_jsonl(src_dir / "runs" / "index.jsonl") if r.get("run_id") == run), None)
        if line is not None:
            storage.append_jsonl(data_dir / "runs" / "index.jsonl", line)
