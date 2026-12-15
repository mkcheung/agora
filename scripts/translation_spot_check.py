"""Translation spot check (CORPUS_G7_PLAN.md, Phase 7.3): four short sections through the app's own route.

Each request goes through agora_service.run_request and the compiled graph, as a reader's request does:
the classifier, the title check, the section rules (rows 2 and 4 name a chapter, so the rules settle them
and the model's section choice is only asked for rows 1 and 3), batching, the quantifier check and the
added-note filter. For each one the script records which section the app chose, the source text it sent
and the translation, and checks:
- the reply is a translation, of the expected work (the classifier's title, as the title check reads it)
  and section (each is under the 30,000-character limit, so no cost warning should appear);
- every period word for a people, and every slur, in the source appears in the translation at least as
  often (system_prompts/translate_prose.md says to keep them). Spelling and number are normalised, so
  "coloured" and "colored" count alike. "Niger" (the river) is counted too, on both sides. A row can
  leave a word out of this check (NOT_CHECKED) where the source uses it for something other than a people.

Whether the rest is faithful is for you to judge: read the source and the translation side by side in the
output file. Rousseau's Appendix is an existing work, there to show the prompt change did not disturb it.
Its one "universally" is the word the quantifier check watches: if the translation weakens it, that batch
is sent once more with a correction request, and --plan counts that possible call.

Paid: run --plan first (free), then once without it. Never retried. To rerun one row (one request),
give --only with its number and a new --out file.

    .venv/bin/python scripts/translation_spot_check.py --plan
    .venv/bin/python scripts/translation_spot_check.py --out reports/g7-translation-spot-check.json
    .venv/bin/python scripts/translation_spot_check.py --only 3 --out reports/g7-translation-spot-check-row3.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agora_service import run_request  # noqa: E402

# (row, request, title, label of the section it must choose)
ROWS: list[tuple[int, str, str, str]] = [
    (1, "Translate the Appendix of Rousseau's Discourse on the Origin of Inequality",
     "A Discourse on the Origin of Inequality", "Appendix"),
    (2, "Translate chapter 10, Life in Baltimore, of Frederick Douglass's My Bondage and My Freedom",
     "My Bondage and My Freedom", "Life as a Slave, Chapter 10: Life in Baltimore"),
    (3, "Translate Article III of David Walker's Appeal",
     "Appeal to the Coloured Citizens of the World",
     "Article III: Our Wretchedness in Consequence of the Preachers of the Religion of Jesus Christ"),
    (4, "Translate Part I, Chapter 8 of Clarkson's Essay on the Slavery and Commerce of the Human Species",
     "An Essay on the Slavery and Commerce of the Human Species, Particularly the African",
     "Part I, Chapter 8: Their revival in Africa.-Short history of their revival.-Five classes of involuntary "
     "slaves among the moderns.-Cruel instance of the Dutch colonists at the Cape"),
]

# Period words for peoples, and slurs, each with the key its spellings and plurals count under.
TERMS = re.compile(r"\b(negroe?s?|negress(?:es)?|colou?red|of\s+colou?r|mulattoe?s?|sable|savages?|hottentots?"
                   r"|nigg?ers?|darke?y|darkies)\b", re.IGNORECASE)
KEYS = [("negress", "negress"), ("negro", "negro"), ("colo", "coloured"), ("of", "of colour"), ("mulatto", "mulatto"),
        ("sable", "sable"), ("savage", "savage"), ("hottentot", "hottentot"), ("nig", "slur (n)"),
        ("dark", "slur (d)")]
# Words a row's source uses for something other than a people, so a faithful translation may change them.
NOT_CHECKED: dict[int, set[str]] = {
    4: {"savage"},  # its one "savage" is an adjective: "the merciless Dutch, more savage than the brutes"
}


def term_counts(text: str) -> Counter:
    counts = Counter()
    for match in TERMS.finditer(text):
        word = match.group(1).lower()
        counts[next(key for prefix, key in KEYS if word.startswith(prefix))] += 1
    return counts


def expected_section(title: str, label: str):
    """The section the row must get, found exactly as the translate node lists them. Free: no model call."""
    from reader import list_sections, load_work, place_notes, select_sections

    paragraphs = place_notes(load_work(title))
    sections = list_sections(paragraphs)
    matches = [s for s in sections if s.label == label]
    if len(matches) != 1:
        raise ValueError(f"{title}: {len(matches)} sections are labelled {label!r}")
    return matches[0], select_sections(paragraphs, sections, [matches[0].id])


def plan(rows=ROWS) -> list[dict[str, Any]]:
    from reader import MAX_TRANSLATION_CHARS, batch_paragraphs, estimate_translation, list_sections, load_work, place_notes
    from translation_requests import resolve_section_request

    planned = []
    for num, request, title, label in rows:
        section, docs = expected_section(title, label)
        est = estimate_translation(docs)
        source = "\n\n".join(d.page_content for d in docs)
        terms = {key: n for key, n in term_counts(source).items() if key not in NOT_CHECKED.get(num, set())}
        paragraphs = place_notes(load_work(title))
        # the section rules read the reader's own words first; only a request they defer reaches the model
        settled = resolve_section_request("", paragraphs, list_sections(paragraphs), original_question=request)
        # a batch whose source says "universally" is sent once more if the translation weakens it
        strength = sum(bool(re.search(r"\buniversally\b", "\n\n".join(d.page_content for d in batch), re.IGNORECASE))
                       for batch in batch_paragraphs(docs))
        planned.append({"row": num, "request": request, "section": section.id, "chars": est.chars,
                        "calls": est.calls, "usd": est.usd, "under_limit": est.chars <= MAX_TRANSLATION_CHARS,
                        "terms": terms, "section_choice": settled.status == "defer", "strength_batches": strength,
                        # a row the rules settle must land on the expected section, or the app would translate another
                        "rules_ok": settled.status == "defer" or settled.section_ids == (section.id,),
                        "settled": settled.section_ids or settled.status})
    return planned


class StateKeepingRunner:
    """Runs the graph as api.py does, but keeps the final state (as scripts/app_path_check.py does)."""

    def __init__(self, app: Any):
        self.app = app
        self.state: dict[str, Any] | None = None

    def invoke(self, graph_input: dict[str, str], /) -> object:
        self.state = self.app.invoke(graph_input)
        return self.state


def run_row(row: tuple, app: Any) -> dict[str, Any]:
    import philosophy_query as pq
    from translation_requests import resolve_work_title

    num, request, title, label = row
    chosen: list[dict[str, Any]] = []
    original = pq.select_sections

    def recording(paragraphs, sections, ids):  # what the translate node chose and sent, as it sent it
        picked = original(paragraphs, sections, ids)
        chosen.append({"ids": list(ids), "labels": [s.label for s in sections if s.id in ids],
                       "source": "\n\n".join(d.page_content for d in picked)})
        return picked

    record: dict[str, Any] = {"row": num, "request": request, "expected": {"work": title, "section": label}}
    runner = StateKeepingRunner(app)
    pq.select_sections = recording
    try:
        result = run_request(request, runner)
        record.update(kind=result["kind"], text=result["text"])
    except Exception as exc:  # recorded, never retried
        record["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        pq.select_sections = original
    state = runner.state or {}
    record["classifier"] = {k: state.get(k) for k in ("is_translation_job", "work_to_translate", "sections_to_translate")}
    asked = list(record["classifier"]["work_to_translate"] or [])
    resolved = resolve_work_title(asked[0]).title if len(asked) == 1 else None  # as translate reads it
    record["chosen"] = [{k: c[k] for k in ("ids", "labels")} for c in chosen]
    source = chosen[-1]["source"] if chosen else ""
    translation = record.get("text", "") if record.get("kind") == "translation" else ""
    src, out = term_counts(source), term_counts(translation)
    skipped = NOT_CHECKED.get(num, set())
    record["terms"] = {key: {"source": src[key], "translation": out[key]} for key in sorted(src | out)}
    record["not_checked"] = sorted(skipped)
    record["source"], record["translation"] = source, translation
    record["auto"] = {
        "translated": record.get("kind") == "translation" and not record.get("error"),
        "work": resolved == title,
        "section": len(chosen) == 1 and chosen[0]["labels"] == [label],
        "terms kept": bool(source) and all(out[key] >= src[key] for key in src if key not in skipped),
    }
    return record


def run(rows: list[tuple], app: Any, out: Path) -> list[dict[str, Any]]:
    records = []
    for row in rows:
        rec = run_row(row, app)
        records.append(rec)
        out.write_text(json.dumps(records, indent=2, ensure_ascii=False, default=str), encoding="utf-8")  # partial results survive a crash
        status = "error" if rec.get("error") else ("ok" if all(rec["auto"].values()) else "CHECK")
        dropped = {k: v for k, v in rec["terms"].items()
                   if v["translation"] < v["source"] and k not in rec["not_checked"]}
        print(f"{rec['row']} {status:<5} {rec['request']}  {rec['auto']}" + (f"  fewer: {dropped}" if dropped else ""))
    return records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--plan", action="store_true", help="show the sections, sizes and estimated cost; no calls")
    generation = parser.add_mutually_exclusive_group()
    generation.add_argument('--g8', action='store_true', help='only the two short G8 legal-force/exception samples; no classifier call')
    generation.add_argument('--g9', action='store_true', help='only the two G9 speaker/attribution samples; no classifier call')
    parser.add_argument("--out", type=Path)
    parser.add_argument("--only", type=int, choices=[row[0] for row in ROWS],
                        help="plan or run only this row, e.g. to rerun one row into a new --out file")
    args = parser.parse_args(argv)
    if args.g8:
        return g8_spot_check(args.plan, args.out)
    if args.g9:
        return g9_spot_check(args.plan, args.out)
    rows = [row for row in ROWS if args.only in (None, row[0])]
    if not args.plan:
        if args.out is None:
            parser.error("--out is required unless --plan is given")
        if args.out.exists():
            parser.error(f"{args.out} exists; this check is run once")
    planned = plan(rows)
    for p in planned:
        how = ("model's choice" if p["section_choice"] else "section rules" if p["rules_ok"]
               else f"section rules give {p['settled']}, not {p['section']}")
        print(f"{p['row']} {p['section']:<4} {p['chars']:>6,} chars, {p['calls']} calls, about ${p['usd']:.3f}  "
              f"terms {p['terms']}  ({how})  {p['request']}")
    n, k = len(planned), sum(p["section_choice"] for p in planned)
    m = sum(p["strength_batches"] for p in planned)
    scope = "all rows" if args.only is None else f"row {args.only}"
    extra = (f", and up to {m} more translation call{'s' * (m != 1)} if the quantifier check asks for a correction"
             if m else "")
    print(f"translation estimate, {scope}: about ${sum(p['usd'] for p in planned):.2f} "
          f"(plus {n} classifier call{'s' * (n != 1)}, {k} section choice{'s' * (k != 1)} by the model{extra})")
    if not all(p["under_limit"] and p["terms"] and p["rules_ok"] for p in planned):
        print("stop: a row is over the limit, has no period term to check, or is settled on another section")
        return 1
    if args.plan:
        return 0
    from philosophy_query import app  # imported late: builds API clients

    args.out.parent.mkdir(parents=True, exist_ok=True)
    run(rows, app, args.out)
    print(f"written to {args.out}")
    return 0


def g8_samples():
    """Exact source blocks for the two owner-reviewed G8 samples; no provider calls."""
    from reader import load_work
    from parsers import G8_TITLES
    bill = [d for d in load_work(G8_TITLES['bill_of_rights']) if d.metadata.get('division') == 'Amendment II']
    exceptions = [d for d in load_work(G8_TITLES['proclamation']) if d.page_content.startswith('Arkansas, Texas, Louisiana (except the parishes')]
    if len(bill) != 1 or len(exceptions) != 1:
        raise ValueError('G8 sample boundaries changed')
    return bill + exceptions


def g8_spot_check(plan_only, out):
    """Use the app's translation prompt/model/strength guard on two fixed paragraphs.

    The Proclamation paragraph is narrower than a reader section, so this is a
    controlled model-input check, not a claim of an end-to-end app request.
    """
    from reader import estimate_translation, translation_source
    samples = g8_samples()
    for doc in samples:
        print(doc.metadata['work'], doc.metadata['locator'], vars(estimate_translation([doc])))
    if plan_only:
        return 0
    if out is None or out.exists():
        raise ValueError('Provide a new --out path for this run-once check')
    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_openai import ChatOpenAI
    from philosophy_query import PROSE_TRANSLATION_SYSTEM_PROMPT
    from translation_strength import translate_with_strength_check
    prompt = ChatPromptTemplate.from_messages([
        ('system', PROSE_TRANSLATION_SYSTEM_PROMPT),
        ('human', 'Here is the section to translate to modern prose: \n\n {section_to_translate} \n Perform the translation.\n\n{fidelity_feedback}')])
    ops = prompt | ChatOpenAI(model='gpt-5.4-mini', max_retries=0) | StrOutputParser()
    out.parent.mkdir(parents=True, exist_ok=True)
    records = []
    out.write_text('[]\n')  # reserve the path before the first paid call
    for doc in samples:
        source = translation_source([doc])
        record = {'work': doc.metadata['work'], 'locator': doc.metadata['locator'], 'source': source,
                  'owner_signoff': 'pending'}
        records.append(record)
        try:
            record['translation'] = translate_with_strength_check(ops, source, source_has_notes=False)
        except Exception as exc:
            record['error'] = f'{type(exc).__name__}: {exc}'
            out.write_text(json.dumps(records, indent=2, ensure_ascii=False) + '\n')
            raise
        out.write_text(json.dumps(records, indent=2, ensure_ascii=False) + '\n')
    print(f'Saved two source/translation pairs to {out}; owner sign-off required.')
    return 0


def g9_samples():
    """Two printed units, including their own notes, for source/translation review."""
    from reader import load_work, place_notes

    samples = []
    for title, work_id, division in (
        ('Answers to the Objections of Mr. Mason', 'pg47110:marcus', 'Objection III'),
        ('The Letters of Cato to the Citizens of New York', 'pg31891:cato', 'Cato I'),
    ):
        docs = [d for d in place_notes(load_work(title)) if d.metadata.get('division') == division]
        if not docs or {d.metadata['work_id'] for d in docs} != {work_id}:
            raise ValueError(f'G9 sample boundaries changed: {work_id}, {division}')
        if work_id == 'pg47110:marcus' and not any(d.metadata.get('voice') for d in docs):
            raise ValueError('Iredell sample must retain the quoted objection as another voice')
        if work_id == 'pg31891:cato' and any(d.metadata.get('authorship') != 'disputed' for d in docs):
            raise ValueError('Cato sample must retain its disputed attribution')
        samples.append({'work': title, 'work_id': work_id, 'division': division, 'documents': docs})
    return samples


def _source_label_lines(source):
    return [line for line in source.splitlines()
            if line.startswith(('[Source:', '[Attribution:', '[Source quotation in ', '[Note by '))]


def g9_spot_check(plan_only, out):
    """Run the existing translation chain on two complete labelled source units.

    This checks controlled model inputs; it makes no classifier or app call.
    Source/translation semantic review and owner sign-off remain required.
    """
    from reader import MAX_TRANSLATION_CHARS, batch_paragraphs, estimate_translation, translation_source

    samples = g9_samples()
    planned = []
    for sample in samples:
        batches = list(batch_paragraphs(sample['documents']))
        sources = [translation_source(batch) for batch in batches]
        estimate = estimate_translation(sample['documents'])
        if estimate.chars > MAX_TRANSLATION_CHARS:
            raise ValueError(f"G9 sample exceeds the normal reading limit: {sample['work']}")
        source = '\n\n'.join(sources)
        if not _source_label_lines(source):
            raise ValueError('G9 samples must use labelled translation inputs')
        if sample['work_id'] == 'pg47110:marcus' and '[Source quotation in ' not in source:
            raise ValueError('Iredell sample lost the quotation label')
        if sample['work_id'] == 'pg31891:cato' and '[Attribution:' not in source:
            raise ValueError('Cato sample lost its attribution label')
        planned.append((sample, batches, sources))
        print(sample['work'], sample['division'], vars(estimate))
    if plan_only:
        return 0
    if out is None or out.exists():
        raise ValueError('Provide a new --out path for this run-once check')
    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_openai import ChatOpenAI
    from philosophy_query import PROSE_TRANSLATION_SYSTEM_PROMPT
    from translation_strength import translate_with_strength_check

    prompt = ChatPromptTemplate.from_messages([
        ('system', PROSE_TRANSLATION_SYSTEM_PROMPT),
        ('human', 'Here is the section to translate to modern prose: \n\n {section_to_translate} \n Perform the translation.\n\n{fidelity_feedback}')])
    ops = prompt | ChatOpenAI(model='gpt-5.4-mini', max_retries=0) | StrOutputParser()
    out.parent.mkdir(parents=True, exist_ok=True)
    records = []
    out.write_text('[]\n')
    for sample, batches, sources in planned:
        record = {key: sample[key] for key in ('work', 'work_id', 'division')}
        record.update(source='\n\n'.join(sources), batches=[], owner_signoff='pending')
        records.append(record)
        try:
            for batch, source in zip(batches, sources, strict=True):
                translated = translate_with_strength_check(
                    ops, source, source_has_notes=any(d.metadata.get('content_type') == 'note' for d in batch))
                record['batches'].append({'source': source, 'translation': translated})
                record['translation'] = '\n\n'.join(item['translation'] for item in record['batches'])
                record['labels_preserved'] = all(line in translated for line in _source_label_lines(source))
                out.write_text(json.dumps(records, indent=2, ensure_ascii=False) + '\n')
                if not record['labels_preserved']:
                    raise ValueError('The translation changed or omitted a supplied source/attribution label')
        except BaseException as exc:
            record['error'] = f'{type(exc).__name__}: {exc}'
            out.write_text(json.dumps(records, indent=2, ensure_ascii=False) + '\n')
            raise
    print(f'Saved two G9 source/translation pairs to {out}; owner sign-off required.')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
