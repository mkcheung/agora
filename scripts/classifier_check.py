"""Classifier check for G7 (CORPUS_G7_PLAN.md, Phase 7.2): fixed messages through the real classifier.

The classifier is the one model step the G7 names and titles must get through, and nothing offline can test
it. Each row is a message and what the classifier must return for it:
- "q": a question; is_philosophical, not a request to read, and exactly these corpus authors;
- "none": no corpus author (a different person with the same name), and not a request to read;
- "deny": out of scope;
- "read": a request to read, with exactly this work_to_translate ([] when no single listed work fits).
A fourth field, when given, is a name that other_thinkers must contain.

Paid: one classifier call (gpt-5.4-mini) per row. Rerunning one doubtful row costs one call.

    .venv/bin/python scripts/classifier_check.py
    .venv/bin/python scripts/classifier_check.py --only "Read Fuller"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DOUGLASS, EQUIANO, JSM, HTM = "Frederick Douglass", "Olaudah Equiano", "John Stuart Mill", "Harriet Taylor Mill"
EQUIANO_TITLE = "The Interesting Narrative of the Life of Olaudah Equiano, or Gustavus Vassa, the African"

CHECKS = [  # (message, kind, expected, a name other_thinkers must contain)
    # each G7 author, by the name a reader would use
    ("How did Frederick Douglass learn to read?", "q", {DOUGLASS}, None),
    ("What did Frederick Douglas say about the Fourth of July?", "q", {DOUGLASS}, None),
    ("What happened to Equiano on the slave ship?", "q", {EQUIANO}, None),
    ("What does Walker's Appeal say about the plan to colonize free Black Americans in Africa?", "q", {"David Walker"}, None),
    ("How does Clarkson answer the claim that Africans are an inferior link in the chain of nature?", "q", {"Thomas Clarkson"}, None),
    ("Why did Thoreau spend a night in jail?", "q", {"Henry David Thoreau"}, None),
    ("What does Fuller say about marriage in Woman in the Nineteenth Century?", "q", {"Margaret Fuller"}, None),
    ("What is the ethics of belief, according to Clifford?", "q", {"William Kingdon Clifford"}, None),
    ("Why does William James reject Clifford's rule about evidence?", "q", {"William James", "William Kingdon Clifford"}, None),
    # names shared with other people
    ("What does Mill say about the subjection of women?", "q", {JSM}, None),
    ("What does Harriet Taylor argue about women's suffrage?", "q", {HTM}, None),
    ("What did Mill argue in The Enfranchisement of Women?", "q", {JSM, HTM}, None),
    ("What did Douglas say in his debates with Lincoln?", "q", {"Stephen A. Douglas", "Abraham Lincoln"}, None),  # not "Douglas": Douglass contains it
    ("What did James McCune Smith think of Douglass?", "q", {DOUGLASS}, "McCune Smith"),
    ("What does Smith say about sympathy?", "q", {"Adam Smith"}, None),  # the new "Smith alone" rule
    ("What did the Grimké sisters argue about women?", "q", {"Sarah Grimké"}, "Angelina"),
    ("What did King James think of witches?", "none", None, None),
    ("What did James Mill think of government?", "none", None, "James Mill"),
    ("What is Lon Fuller's inner morality of law?", "none", None, None),
    ("What does Milton Friedman say about freedom?", "none", None, None),
    ("Compare Milton and Mill on freedom of the press", "q", {"John Milton", JSM}, None),
    ("What did Walker think of the American Colonization Society?", "q", {"David Walker"}, None),
    ("Why did Walker call American Christians hypocrites?", "q", {"David Walker"}, None),
    ("What does Fuller say about the Anti-Slavery party?", "q", {"Margaret Fuller"}, None),
    # a corpus author named as a subject is returned, as Rousseau already is ("Wollstonecraft on Rousseau's Sophie")
    ("What does Wollstonecraft say about Milton's Eve?", "q", {"Mary Wollstonecraft", "John Milton"}, None),
    ("What did Bury say about freedom of thought?", "none", None, None),
    # scope: the first and third are the prompt's own examples, the others are not
    ("How did the Inquisition treat heretics?", "q", set(), None),
    ("Why did abolitionists oppose sending freed slaves to Africa?", "q", set(), None),
    ("What year did the American Civil War end?", "deny", None, None),
    ("What is the capital of Ghana?", "deny", None, None),
    ("What is Hobbes's state of nature?", "q", {"Thomas Hobbes"}, None),  # an existing author, for comparison
    # requests to read
    ("Translate chapter 10 of Equiano's Narrative", "read", [EQUIANO_TITLE], None),
    ("I want to read Civil Disobedience", "read", ["On the Duty of Civil Disobedience"], None),
    ("Translate The Ethics of Belief", "read", ["The Ethics of Belief"], None),
    ("Read The Will to Believe", "read", ["The Will to Believe"], None),
    ("Translate Mill's Enfranchisement of Women", "read", ["Enfranchisement of Women"], None),
    ("Translate chapter 13 of Leviathan", "read", ["Leviathan"], None),    # an existing work, for comparison
    ("Read Fuller", "read", [], None),                                   # two listed works: can't tell which
    ("Translate Douglass's Narrative", "read", [], None),                 # not in the corpus (deferred)
    ("Translate Garnet's Address to the Slaves", "read", ["An Address to the Slaves of the United States of America"], None),      # not in the corpus (G8)
]

G8_CHECKS = [
    ("What does the Second Amendment say?", "q", {"First Federal Congress"}, None),
    ("Article I, Section 8", "q", {"Federal Convention of 1787"}, None),
    ("What did Lincoln say about the United States?", "q", {"Abraham Lincoln"}, None),
    ("What does the First Amendment prohibit Congress from doing?", "q", {"First Federal Congress"}, None),
    ("What did Douglas say in his debates with Lincoln?", "q", {"Stephen A. Douglas", "Abraham Lincoln"}, None),
    ("What did Frederick Douglas say about the Fourth of July?", "q", {DOUGLASS}, None),
    ("What did Publius argue about factions?", "q", {"Alexander Hamilton", "James Madison", "John Jay"}, None),
    ("What did Massachusettensis argue about Parliament?", "q", {"Daniel Leonard"}, None),
    ("What did Sewall argue about Parliament?", "none", None, None),
    ("What did Sir William Hamilton argue about knowledge?", "none", None, "Hamilton"),
    ("Read the Gettysburg Address", "read", ["The Gettysburg Address"], None),
    ("Read Lincoln", "read", [], None),
]

G9_CHECKS = [
    ("What did Agrippa say about trade?", "q", {"James Winthrop"}, None),
    ("What does Cato's Letters say about liberty?", "none", None, "Cato's Letters"),
    ("What did Julius Caesar think of the republic?", "none", None, "Julius Caesar"),
    ("What did Algernon Sidney write about resistance?", "none", None, "Algernon Sidney"),
    ("Martin Luther on conscience", "none", None, "Martin Luther"),
    ("What did Brutus argue about the courts?", "none", None, "Brutus"),
    ("How did Webster answer Brutus?", "q", {"Noah Webster", "Pelatiah Webster"}, None),
    ("Did Hamilton write the Caesar letters?", "q", {"New York Caesar", "Alexander Hamilton"}, None),
    ("What did the Anti-Federalists fear about the Senate?", "q", set(), None),
    ("Read Landholder X", "read", ["The Letters of a Landholder"], None),
    ("Read Brutus", "read", [], None),
    ("What did Smith say about the Senate?", "q", {"Adam Smith"}, None),
]

FIELDS = ("is_philosophical", "is_translation_job", "authors", "other_thinkers",
          "work_to_translate", "sections_to_translate", "reason")


def judge(decision: dict, kind: str, expected, other: str | None) -> bool:
    if kind == "q":
        ok = (decision["is_philosophical"] and not decision["is_translation_job"]
              and set(decision["authors"]) == expected)
    elif kind == "none":
        ok = not decision["is_translation_job"] and not decision["authors"]
    elif kind == "deny":
        ok = not decision["is_philosophical"] and not decision["is_translation_job"]
    else:
        ok = decision["is_translation_job"] and list(decision["work_to_translate"]) == expected
    if other:
        ok = ok and any(other.lower() in name.lower() for name in decision["other_thinkers"])
    return bool(ok)


def run(classify: Callable[[dict], dict], checks=CHECKS, *, require_no_external=False) -> list[dict]:
    results = []
    for message, kind, expected, other in checks:
        decision = classify({"question": message})
        ok = judge(decision, kind, expected, other)
        if require_no_external and kind in ('q', 'read') and other is None:
            ok = ok and not decision.get('other_thinkers')
        results.append({"message": message, "kind": kind, "ok": ok,
                        "returned": {k: decision.get(k) for k in FIELDS}})
        print("ok   " if ok else "CHECK", message)
        if not ok:
            print("     ", {k: decision.get(k) for k in FIELDS if k != "reason"})
    print(f"{sum(r['ok'] for r in results)}/{len(results)} ok")
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    generation = parser.add_mutually_exclusive_group()
    generation.add_argument("--g8", action="store_true", help="only the twelve authorized G8 classifier calls")
    generation.add_argument("--g9", action="store_true", help="only the twelve authorized G9 classifier calls")
    parser.add_argument("--only", help="run just the row with this exact message")
    parser.add_argument("--out", type=Path, help="also write the results to this JSON file")
    args = parser.parse_args(argv)
    selected = G9_CHECKS if args.g9 else G8_CHECKS if args.g8 else CHECKS
    checks = [row for row in selected if args.only is None or row[0] == args.only]
    if not checks:
        parser.error(f"no row has the message {args.only!r}")
    if args.out and args.out.exists():
        parser.error(f"{args.out} exists")
    from philosophy_query import classify  # imported late: builds API clients

    results = run(classify, checks, require_no_external=args.g8 or args.g9)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0 if not (args.g8 or args.g9) or all(row['ok'] for row in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
