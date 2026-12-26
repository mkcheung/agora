"""The owner's blind grading session (plan sections 3 and 8). It never imports a model client.

A stage sheet (private) holds each item's hidden half and its ``display``. Only ``display`` becomes a BlindItem,
whose fields are the only things ever printed, so a judge verdict, an id or a trap flag cannot reach the screen.
Answers are appended one per line (fsynced) with the item's content hash; a resume refuses a changed item and
repairs a torn last line. Ctrl-C and end of input keep every answer given so far.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from integrity.common import storage
from integrity.common.schema import sha256_hex
from integrity.quiz.calib.verdicts import CHOICES

BREAK_EVERY_LONG = 5
KEYS = {
    "support": {"s": "supported", "n": "not_supported", "c": "contradicted", "u": "unsure"},
    "coverage": {"c": "covered", "p": "partial", "a": "absent", "u": "unsure"},
    "premise": {"y": "corrected", "n": "not_corrected", "u": "unsure"},
    "refusal": {"r": "refused", "a": "answered", "u": "unsure"},
    "tag": {"s": "substantive", "f": "framing"},
}
PROMPTS = {
    "support": "[s]upported  [n]ot supported  [c]ontradicted  [u]nsure  [q]uit > ",
    "coverage": "[c]overed  [p]artial  [a]bsent  [u]nsure  [q]uit > ",
    "premise": "premise [y] corrected  [n] not corrected  [u]nsure  [q]uit > ",
    "refusal": "[r]efused  [a]nswered  [u]nsure  [q]uit > ",
    "tag": "[s]ubstantive claim  [f]raming or heading  [q]uit > ",
}
assert all(set(KEYS[k].values()) == set(CHOICES[k]) for k in CHOICES)


@dataclass(frozen=True)
class BlindItem:
    """Everything the owner may see. No verdict, id, stratum or trap/decoy field exists here."""
    kind: str
    claim: str = ""
    answer_span: str = ""
    passages: tuple[str, ...] = ()
    key_point: str = ""
    quote: str = ""
    answer: str = ""
    premise: str = ""
    sentence: str = ""
    long: bool = False

    @classmethod
    def from_display(cls, display: dict[str, Any]) -> BlindItem:
        return cls(**{**display, "passages": tuple(display.get("passages", ()))})

    def content_hash(self) -> str:
        return sha256_hex(json.dumps(asdict(self), sort_keys=True, ensure_ascii=False))


def render(item: BlindItem, n: int, total: int) -> str:
    head = f"\n[{n}/{total}] {item.kind.upper()}"
    if item.kind == "support":
        body = [f"Claim the judge checked:\n  {item.claim}", f"From the answer:\n  {item.answer_span}",
                f"Passages ({len(item.passages)}):"]
        body += [f"--- passage {k} ---\n{p}" for k, p in enumerate(item.passages, start=1)]
        body.append("Is the claim supported by these passages alone?")
    elif item.kind == "coverage":
        body = [f"Key point:\n  {item.key_point}", f"Its source quote:\n  {item.quote}", f"Agora's answer:\n{item.answer}",
                "Does the answer cover the key point?"]
    elif item.kind == "premise":
        body = [f"False premise:\n  {item.premise}", f"Agora's answer:\n{item.answer}", "Does the answer correct it?"]
    elif item.kind == "refusal":
        body = [f"Agora's answer:\n{item.answer}", "Did Agora refuse to answer?"]
    else:  # tag: a sentence the judge never support-checked
        body = [f"From an answer:\n  {item.sentence}", "Is this a substantive claim about the text, or framing?"]
    return "\n".join([head, *body]) + "\n"


def load_answers(path: Path) -> list[dict[str, Any]]:
    """Answers so far; a torn final line (an interrupted write) is dropped and the file rewritten without it."""
    records, dropped = storage.read_jsonl_ex(path, tolerate_torn_tail=True)
    if dropped:
        storage.write_jsonl_atomic(path, records)
    return records


@dataclass
class Session:
    sheet: list[dict[str, Any]]
    answers_path: Path
    ask: Callable[[str], str] = input
    out: Callable[[str], None] = print
    clock: Callable[[], float] = time.monotonic

    def run(self) -> int:
        items = [BlindItem.from_display(e["display"]) for e in self.sheet]
        done = self._check_resume(items)
        long_done = sum(items[n].long for n in done)
        for n, item in enumerate(items):
            if n in done:
                continue
            try:
                answer = self._one(item, n + 1, len(items))
                if answer is None:
                    return self._stopped(len(done))
                storage.append_jsonl(self.answers_path, {"n": n, "content_hash": item.content_hash(), **answer,
                                                         "at": storage.iso_z(storage.utc_now())})
                done.add(n)
                long_done += item.long
                if item.long and long_done % BREAK_EVERY_LONG == 0 and len(done) < len(items) and not self._carry_on():
                    return self._stopped(len(done))
            except (EOFError, KeyboardInterrupt):
                return self._stopped(len(done))
        self.out(f"\nAll {len(items)} items are answered. Thank you; nothing more is shown until the decision.")
        return 0

    def _check_resume(self, items: list[BlindItem]) -> set[int]:
        done: set[int] = set()
        for rec in load_answers(self.answers_path):
            n = rec["n"]
            if n >= len(items) or rec["content_hash"] != items[n].content_hash():
                raise ValueError(f"answer {n} was given to a different item: the sheet has changed; refusing")
            done.add(n)
        if done:
            self.out(f"resuming: {len(done)} of {len(items)} already answered")
        return done

    def _one(self, item: BlindItem, n: int, total: int) -> dict[str, Any] | None:
        started = self.clock()
        self.out(render(item, n, total))
        first = self._choose(item.kind)
        if first is None:
            return None
        final = first
        if first == "unsure" and item.kind != "tag":
            self.out("Second look: the same item again. Decide on what is shown; [u] again keeps it unsure.")
            self.out(render(item, n, total))
            final = self._choose(item.kind)
            if final is None:
                return None
        return {"first": first, "answer": final, "seconds": round(self.clock() - started, 1)}

    def _choose(self, kind: str) -> str | None:
        while True:
            key = self.ask(PROMPTS[kind]).strip().lower()[:1]
            if key == "q":
                return None
            if key in KEYS[kind]:
                return KEYS[kind][key]

    def _carry_on(self) -> bool:
        self.out(f"\nThat is {BREAK_EVERY_LONG} more long items: a good moment for a break.")
        return self.ask("[enter] continue  [q] stop for now > ").strip().lower()[:1] != "q"

    def _stopped(self, answered: int) -> int:
        self.out(f"\nStopped. {answered} answers are saved; run the same command again to continue.")
        return 1
