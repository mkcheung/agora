"""Judge calibration on the real source runs (plan section 4: "the algorithm is tested on 053714 + 174909").

raw.jsonl and grades.jsonl are git-ignored, so this runs only when CALIB_REAL_DATA_DIR names a copy of a project
folder holding integrity_data/ (sheets, calibration/cards-59.json, the six source runs) and the staged Montesquieu
folder. Offline; no calls.
"""

import itertools
import os
from pathlib import Path

import pytest

from integrity.common import storage
from integrity.common.settings import load_settings
from integrity.quiz.calib import commit, sample, sources, steps, testitems
from integrity.quiz.calib import population as P

ROOT = os.environ.get("CALIB_REAL_DATA_DIR")
pytestmark = pytest.mark.skipif(not ROOT, reason="CALIB_REAL_DATA_DIR is not set (the answers are git-ignored)")


def test_the_capacity_check_passes_on_the_real_sources_with_the_full_quota(tmp_path, monkeypatch):
    root = Path(ROOT)
    cfg = tmp_path / "cfg.toml"
    cfg.write_text(f'[paths]\ndata_dir = "{root / "integrity_data"}"\n[seams]\nproject_root = "{root}"\n')
    s = load_settings(env={"INTEGRITY_CONFIG": str(cfg)})
    assert sources.official_grader(s) == "g-acd18d"
    real = sources.real_answers(s)
    assert len(real) == 30  # 053714: 19, 174909: 11 (after 4 holdouts)
    monkeypatch.setattr(steps, "_git_state", lambda r: {"commit": "f" * 40, "dirty_integrity": False})
    monkeypatch.setattr(steps, "_public_committed", lambda p: None)  # the copy is no git checkout
    seeds = itertools.count(1)  # fixed seeds, so a failure can be replayed
    monkeypatch.setattr(commit, "new_seed", lambda: f"{next(seeds):032x}")
    public = s.data_dir / "calibration" / "rehearsal"
    assert not public.exists(), f"{public} would be overwritten"
    p = steps.Paths(s, "rehearsal", tmp_path / "private")
    try:
        steps.init(p)
        cands = p.read("candidates.json")
        storage.atomic_write_json(p.private / "eligible.json",
                                  {k: [c["uid"] for c in cands] for k in [*testitems.TRAP_KINDS, "decoy"]})
        steps.prereg(p)
        info = steps.draw_tests(p)
        assert info["old_59_quota"] == testitems.OLD_59_QUOTA and info["long"] == 19
        draft = p.read("tests-draft.json")
        assert sum(e["run_id"] in testitems.OLD_59_RUNS for e in draft) == testitems.OLD_59_QUOTA
        # the real items alone (no provisional run) fill the 30 answers they have, gated groups first
        real_items = [i for a in real for i in P.items_of(a)]
        d = sample.draw(real_items, sample.QUOTAS_A, "rehearsal")
        assert len(d.items) == 30 and len({i.answer.uid for i in d.items}) == 30
        # plan section 4's numbers for the pre-registered simulation (verifier 4's model), in every simulated run;
        # 35 or 36 answers and the share vary with the seeds (code4 R5: 12 seed sets, 720 runs), the rest never does
        _, tests = steps._seeded_draw(p, storage.read_json(public / "prereg.json"), set())
        used = {i.answer.card.card_id for _, i in tests.picks if i.answer.run_id in testitems.OLD_59_RUNS}
        keys = frozenset().union(*(i.passage_keys for _, i in tests.picks))
        old, sim_seed = sources.test_answers(s), p.read("seeds.json")["sim"]
        for k in range(steps.SIM_SEEDS):
            sim = sources.simulated_provisional(s, old, used, f"{sim_seed}:{k}")
            a = sample.draw(real_items + [i for x in sim for i in P.items_of(x)], sample.QUOTAS_A, f"{sim_seed}:{k}",
                            exclude_keys=keys)
            assert len(sim) in (35, 36) and (len(a.gated), len(a.items), a.shortfall) == (40, 57, {}), k
            assert 0.70 <= a.provisional_share <= 0.80, (k, a.provisional_share)
    finally:
        import shutil
        shutil.rmtree(public, ignore_errors=True)
