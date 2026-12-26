"""Judge calibration: the blind session never shows hidden fields, resumes safely, and uses no model client."""

import json
import subprocess
import sys

import pytest

from integrity.quiz.calib import session

SENTINELS = ("SENTINEL-UID", "SENTINEL-VERDICT", "SENTINEL-ROLE", "SENTINEL-GROUP")


def sheet(n=3, *, long=False, hidden=SENTINELS):
    uid, verdict, role, group = hidden
    return [{"uid": f"{uid}-{k}", "judge": verdict, "role": role, "group": group, "test_id": uid,
             "display": {"kind": "support", "claim": f"claim {k}", "answer_span": f"span {k}",
                         "passages": [f"passage {k}a", f"passage {k}b"], "long": long}} for k in range(n)]


def scripted(*keys):
    it = iter(keys)

    def ask(prompt):
        try:
            return next(it)
        except StopIteration:
            raise EOFError from None
    return ask


def run(tmp_path, sh, *keys):
    printed = []
    s = session.Session(sh, tmp_path / "answers.jsonl", ask=scripted(*keys), out=printed.append, clock=lambda: 0.0)
    return s.run(), "\n".join(printed), session.load_answers(tmp_path / "answers.jsonl")


def test_hidden_fields_never_reach_the_screen(tmp_path):
    code, text, answers = run(tmp_path, sheet(), "s", "n", "c")
    assert code == 0 and [a["answer"] for a in answers] == ["supported", "not_supported", "contradicted"]
    for s in SENTINELS:
        assert s not in text
    assert "passage 1b" in text and "claim 2" in text


def test_output_is_identical_whatever_the_hidden_half_says(tmp_path):
    a = run(tmp_path / "a", sheet(), "s", "s", "s")[1]
    b = run(tmp_path / "b", sheet(hidden=("x", "supported", "trap", "S3")), "s", "s", "s")[1]
    assert a == b


def test_a_display_with_an_unknown_field_is_refused():
    with pytest.raises(TypeError):
        session.BlindItem.from_display({"kind": "support", "judge": "supported"})


def test_unsure_gets_one_second_look(tmp_path):
    _, text, answers = run(tmp_path, sheet(1), "u", "n")
    assert answers[0]["first"] == "unsure" and answers[0]["answer"] == "not_supported"
    assert text.count("claim 0") == 2 and "Second look" in text
    _, _, answers = run(tmp_path / "b", sheet(1), "u", "u")
    assert answers[0]["answer"] == "unsure"


def test_unknown_keys_are_asked_again(tmp_path):
    assert run(tmp_path, sheet(1), "x", "", "s")[2][0]["answer"] == "supported"


def test_stop_and_resume(tmp_path):
    sh = sheet(3)
    code, _, answers = run(tmp_path, sh, "s")  # input ends after one answer
    assert code == 1 and len(answers) == 1
    code, text, answers = run(tmp_path, sh, "n", "c")
    assert code == 0 and "resuming: 1 of 3" in text
    assert [a["n"] for a in answers] == [0, 1, 2]


def test_quit_keeps_answers(tmp_path):
    code, _, answers = run(tmp_path, sheet(3), "s", "q")
    assert code == 1 and len(answers) == 1


def test_keyboard_interrupt_keeps_answers(tmp_path):
    keys = iter(["s"])

    def ask(prompt):
        try:
            return next(keys)
        except StopIteration:
            raise KeyboardInterrupt from None
    s = session.Session(sheet(2), tmp_path / "a.jsonl", ask=ask, out=lambda _: None)
    assert s.run() == 1 and len(session.load_answers(tmp_path / "a.jsonl")) == 1


def test_a_torn_last_line_is_repaired(tmp_path):
    sh = sheet(2)
    run(tmp_path, sh, "s")
    path = tmp_path / "answers.jsonl"
    path.write_text(path.read_text() + '{"n": 1, "cont')
    code, _, answers = run(tmp_path, sh, "n")
    assert code == 0 and [a["n"] for a in answers] == [0, 1]


def test_a_changed_sheet_is_refused_on_resume(tmp_path):
    run(tmp_path, sheet(2), "s")
    changed = sheet(2)
    changed[0]["display"]["claim"] = "another claim"
    with pytest.raises(ValueError, match="different item"):
        run(tmp_path, changed, "s")


def test_a_break_is_offered_after_every_fifth_long_item(tmp_path):
    code, text, answers = run(tmp_path, sheet(7, long=True), "s", "s", "s", "s", "s", "q")
    assert code == 1 and len(answers) == 5 and "good moment for a break" in text
    code, text, answers = run(tmp_path, sheet(7, long=True), "s", "", "s")
    assert code == 0 and len(answers) == 7


def test_end_of_input_at_the_break_prompt_saves_and_stops(tmp_path):
    code, text, answers = run(tmp_path, sheet(7, long=True), "s", "s", "s", "s", "s")  # then EOF at the prompt
    assert code == 1 and len(answers) == 5 and text.rstrip().endswith("run the same command again to continue.")


def test_every_kind_renders_and_records(tmp_path):
    sh = [{"display": {"kind": "coverage", "key_point": "kp", "quote": "q", "answer": "ans"}},
          {"display": {"kind": "premise", "premise": "pr", "answer": "ans"}},
          {"display": {"kind": "refusal", "answer": "ans"}},
          {"display": {"kind": "tag", "sentence": "one sentence"}}]
    _, _, answers = run(tmp_path, sh, "p", "y", "a", "f")
    assert [a["answer"] for a in answers] == ["partial", "corrected", "answered", "framing"]


def test_the_session_imports_no_model_client(tmp_path):
    path = tmp_path / "sheet.json"
    path.write_text(json.dumps(sheet(1)))
    code = (
        "import json, sys\n"
        "sys.path.insert(0, '.')\n"
        "from pathlib import Path\n"
        "from integrity.quiz.calib import session\n"
        f"s = session.Session(json.loads(Path({str(path)!r}).read_text()), Path({str(tmp_path / 'a.jsonl')!r}),\n"
        "                    ask=lambda p: 's', out=lambda t: None)\n"
        "assert s.run() == 0\n"
        "bad = [m for m in sys.modules if m.split('.')[0] in ('openai', 'anthropic', 'langchain', 'langchain_core',\n"
        "       'langchain_openai', 'langchain_anthropic') or m in ('integrity.common.llm', 'integrity.quiz.agora')]\n"
        "print(','.join(bad))\n"
    )
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True,
                         cwd=str(__import__("pathlib").Path(__file__).resolve().parents[2]), check=True)
    assert out.stdout.strip() == ""


def test_the_blind_cli_loads_no_model_library(tmp_path):
    """Through ``integrity calibrate --blind``: no OpenAI, Anthropic, LangChain or tokenizer module is imported."""
    (tmp_path / "priv" / "s1").mkdir(parents=True)
    (tmp_path / "priv" / "s1" / "stage-a.json").write_text(json.dumps([{"display": {"kind": "refusal", "answer": "x"}}]))
    (tmp_path / "proj" / "integrity_data" / "sheets").mkdir(parents=True)
    cfg = tmp_path / "cfg.toml"
    cfg.write_text(f'[paths]\ndata_dir = "{tmp_path / "proj" / "integrity_data"}"\n'
                   f'[seams]\nproject_root = "{tmp_path / "proj"}"\n')
    code = (
        "import sys\n"
        "sys.path.insert(0, '.')\n"
        "from integrity import cli\n"
        f"assert cli.main(['calibrate', '--blind', '--sample', 's1', '--private-dir', {str(tmp_path / 'priv')!r}]) == 0\n"
        "bad = [m for m in sys.modules if m.split('.')[0] in ('openai', 'anthropic', 'langchain', 'langchain_core',\n"
        "       'langchain_openai', 'langchain_anthropic', 'tiktoken')]\n"
        "print(','.join(bad), file=sys.stderr)\n"
    )
    out = subprocess.run([sys.executable, "-I", "-c", code], input="r\n", capture_output=True, text=True, check=True,
                         cwd=str(__import__("pathlib").Path(__file__).resolve().parents[2]),
                         env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "INTEGRITY_CONFIG": str(cfg)})
    assert out.stderr.strip() == "" and "All 1 items are answered" in out.stdout
