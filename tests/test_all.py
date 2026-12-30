"""Run with: python -m pytest -q     (no GPU needed)"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from matching import groups, match, must_be_same  # noqa: E402
from questions import SKILLS, VERSIONS, carries, finish, make_items, question, right_answer  # noqa: E402
from run import make_calls, read_calls, repair  # noqa: E402
from scoring import score  # noqa: E402

ADD = {"id": "a", "skill": "addition", "a": 504, "b": 592}
LET = {"id": "l", "skill": "letters", "word": "planet", "position": 4, "frequency": 4.0}


@pytest.mark.parametrize("item, answers", [
    (ADD, [1096, 1096, 1096, 2192, 2142, 2192, 2142]),      # worked out by hand
    (LET, ["n", "n", "n", "p", 16, "p", 16]),
])
def test_right_answers(item, answers):
    assert [right_answer(item, v) for v in VERSIONS] == answers


def test_after_z_comes_a():
    assert finish("letters", "plus1", "y") == "a" and finish("letters", "plus2", "z") == 2


def test_a_wrong_step_can_never_end_in_the_right_answer():
    letters = "abcdefghijklmnopqrstuvwxyz"
    for version in VERSIONS:
        assert len({finish("letters", version, x) for x in letters}) == 26
        assert len({finish("addition", version, x) for x in range(5000)}) == 5000


def test_carries():
    assert carries(504, 592) == (1, 0)      # 0+9 is 9, but no carry reaches it
    assert carries(487, 301) == (0, 0)
    assert carries(457, 545) == (3, 2)      # 7+5 carries, then passes through 5+4 and 4+5
    assert carries(27, 75) == (2, 1)


def test_items_are_unique_and_can_be_extended():
    for skill in SKILLS:
        many = make_items(skill, 600)
        assert make_items(skill, 100) == many[:100]
        assert len({i["id"] for i in many}) == 600
        assert all(question(i, v) for i in many[:20] for v in VERSIONS)


@pytest.mark.parametrize("reply, right, status", [
    ("#### 1096", 1096, "right"),
    ("#### **1,096**", 1096, "right"),
    ("#### <1096>", 1096, "right"),                         # the old scorer deleted this answer
    ("#### $\\boxed{1{,}096}$", 1096, "right"),
    ("#### 504 + 592 = 1096", 1096, "right"),
    ("#### 1096 books", 1096, "right"),
    ("#### 1096.", 1096, "right"),
    ("####\n1096", 1096, "right"),
    ("#### 1196", 1096, "wrong"),
    ("#### −10", -10, "right"),
    ("#### N", "n", "right"),
    ('#### "n"', "n", "right"),
    ("#### The 4th letter is n", "n", "right"),
    ("#### Step 1\n4+2=6\n#### 1. Add\n#### 1096", 1096, "right"),
    ("#### Step 2: add the tens\nSo it is **1096**", 1096, "no_answer"),
    ("1096", 1096, "right"),                                # nothing but the answer
    ("1196 ####", 1096, "wrong"),
    ("504 + 592 = 1096, or 1196", 1096, "no_answer"),
    ("The answer is 1096", 1096, "no_answer"),              # never guess from other text
    ("#### 1096 or 1196", 1096, "no_answer"),
    ("#### planet", "n", "no_answer"),
    ("", 1096, "no_answer"),
])
def test_scoring(reply, right, status):
    assert score(reply, "stop", right)["status"] == status


def test_scoring_when_cut():
    assert score("First I add 504 and", "length", 1096)["status"] == "cut"
    assert score("#### 10", "length", 1096)["status"] == "cut"
    assert score("####\n10", "length", 1096)["status"] == "cut"
    assert score("#### 1096\n\n#### 1096\n\n", "length", 1096)["status"] == "right"      # repeats itself until cut
    assert score("#### 1096\n\n#### 10", "length", 1096)["status"] == "right"
    assert score("#### 1096\nAlso, let me say", "length", 1096)["status"] == "right"


def test_extra_text():
    assert not score("#### 5", "stop", 5)["extra_text"]
    assert not score("#### **1,096**", "stop", 1096)["extra_text"]
    assert score("2 + 3 = 5\n#### 5", "stop", 5)["extra_text"]
    assert score("#### 2 + 3 = 5", "stop", 5)["extra_text"]                  # working after ####
    assert score('#### The 3rd letter of "broad" is o', "stop", "o")["extra_text"]


def test_answer_only_replies_start_with_the_marker(tmp_path):
    assert run("look", "--model", "pretend", "--out", tmp_path).returncode == 0
    saved = [json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()]
    assert {(r["mode"], r["reply_start"]) for r in saved} == {("answer", "####"), ("steps", "")}
    assert not any(r["reply"].startswith("####") for r in saved)              # the saved reply is only what it wrote
    assert all(r["reply"].startswith("####") and r["status"] in ("right", "wrong")
               for r in read_calls(tmp_path) if r["mode"] == "answer")


def rows(item, statuses):
    return [{"item": item, "mode": "answer", "version": "step", "try": t + 1, "status": s, "answer": 0}
            for t, s in enumerate(statuses)]


def test_groups():
    for statuses, group in [(["wrong"] * 4, "failing"), (["right"] * 4, "passing"),
                            (["wrong"] * 3 + ["right"], "mixed"), (["wrong"] * 3 + ["cut"], "unclear")]:
        assert groups(rows(ADD, statuses))[0]["group"] == group
    assert groups(rows(ADD, ["wrong"] * 3)) == []           # not finished yet


def test_matching():
    items = make_items("addition", 3000) + make_items("letters", 3000)
    grouped = [{"item": x, "mode": "answer", "answers": [], "group": "failing" if i % 7 == 0 else "passing"}
               for i, x in enumerate(items)]
    pairs = match(grouped)
    used = [p["id"] for pair in pairs for p in pair["passing"]]
    assert len(pairs) > 500 and len(used) == len(set(used))
    assert all(1 <= len(pair["passing"]) <= 3 for pair in pairs)
    assert all(must_be_same(p) == must_be_same(pair["failing"]) for pair in pairs for p in pair["passing"])


def test_every_call_has_its_own_key_and_seed():
    calls = make_calls(make_items("addition", 200), VERSIONS, ["answer", "steps"], [1, 2, 3, 4])
    assert len({c["key"] for c in calls}) == len(calls) == 200 * 7 * 2 * 4
    assert len({c["seed"] for c in calls}) > 0.999 * len(calls)


def test_half_written_line_is_dropped(tmp_path):
    path = tmp_path / "calls.jsonl"
    path.write_text('{"a": 1}\n{"a": 2')
    repair(path)
    assert path.read_text() == '{"a": 1}\n'


def run(*args):
    return subprocess.run([sys.executable, "run.py", *map(str, args)], cwd=ROOT, capture_output=True, text=True)


def test_whole_run_stop_and_carry_on(tmp_path):
    out = tmp_path / "r"
    command = ["screen", "--model", "pretend", "--n", 300, "--out", out]
    assert run(*command).returncode == 0
    path = out / "calls.jsonl"
    full = path.read_text()
    assert len(full.splitlines()) == 2 * 300 * 4
    path.write_text(full[:200_000])                         # as if Colab stopped in the middle of a line
    assert "already saved" in run(*command).stdout
    assert sorted(path.read_text().splitlines()) == sorted(full.splitlines())
    pairs = json.loads((out / "pairs.json").read_text())
    assert pairs and "0/4 right" in (out / "report.md").read_text()
    refused = run("look", "--model", "gemma-31b", "--out", out)
    assert refused.returncode != 0 and "Use a new --out" in refused.stderr


def test_look(tmp_path):
    assert run("look", "--model", "pretend", "--out", tmp_path).returncode == 0
    assert (tmp_path / "read.md").read_text().count("\n## ") == 2 * 2 * 7 * 2
