"""The report-card lookup (plan section 8): none, pending or a result, for one grader.

Public calibration files live in ``<data_dir>/calibration/<sample>/``: ``prereg.json`` (written at Step 3a) and,
once decided, ``result.json``. With no pre-registration for the grader the state is None and every report is
byte-identical to today's. A malformed file never crashes a report: the lookup returns a warning and None.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from integrity.common import storage


@dataclass(frozen=True)
class CalibrationState:
    status: str  # "pending" | "result"
    line: str    # what the report card shows in place of "owner agreement: not yet calibrated"


def calibration_dir(data_dir: str | Path) -> Path:
    return Path(data_dir) / "calibration"


def lookup(data_dir: str | Path, grader: str | None) -> tuple[CalibrationState | None, str | None]:
    """(state, warning). The newest pre-registration naming the grader decides; earlier results are history."""
    root = calibration_dir(data_dir)
    if not grader or not root.is_dir():
        return None, None
    try:
        mine = sorted((p for p in _preregs(root) if p[1].get("grader_version") == grader), key=lambda p: p[1]["created_at"])
        if not mine:
            return None, None
        return _state(mine, grader), None
    except (OSError, ValueError, KeyError, TypeError) as e:
        return None, f"calibration files are unreadable ({type(e).__name__}: {e}); shown as not calibrated"


def _preregs(root: Path) -> list[tuple[Path, dict[str, Any]]]:
    return [(p.parent, storage.read_json(p)) for p in sorted(root.glob("*/prereg.json"))]


def _state(mine: list[tuple[Path, dict[str, Any]]], grader: str) -> CalibrationState:
    folder, prereg = mine[-1]
    if (folder / "result.json").exists():
        return CalibrationState("result", result_line(storage.read_json(folder / "result.json"), grader))
    last = next((storage.read_json(f / "result.json") for f, _ in reversed(mine[:-1]) if (f / "result.json").exists()),
                None)
    tail = f" (last result: {last['outcome']})" if last else ""
    return CalibrationState("pending", f"calibration PROVISIONAL: sample {prereg['sample']} pending{tail} "
                                       f"(grader {grader})")


def result_line(result: dict[str, Any], grader: str) -> str:
    outcome = result["outcome"]
    if outcome == "NOT CALIBRATED":
        line = f"not calibrated (2 × inconclusive, sample {result['sample']})"
    else:
        line = f"calibrated: {outcome} (sample {result['sample']})"
    if result.get("false_pass_bound") is not None:
        line += f", false-pass rate below {100 * result['false_pass_bound']:.1f}%"
    for w in result.get("warnings", []):
        line += f"; warning: {w}"
    return f"{line} (grader {grader})"
