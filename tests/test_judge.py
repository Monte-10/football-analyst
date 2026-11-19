from pathlib import Path

import pytest

from football_analyst import judge
from football_analyst.db import ReadOnlyDB
from football_analyst.evals import Question
from football_analyst.llm import Profile, Reply

DB = Path(__file__).resolve().parents[1] / "data" / "football.duckdb"
needs_db = pytest.mark.skipif(not DB.exists(), reason="data/football.duckdb missing (ingest)")


class FakeLLM:
    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.profile = Profile(name="fake", base_url="", model="fake-model")

    def chat(self, messages, tools=None):
        text = self.replies.pop(0)
        return Reply(content=text, tool_calls=[], raw_message={})


GOOD = '{"answers_question": true, "labels_correct": true, "consistent": true, "reason": "ok"}'
BAD = '{"answers_question": true, "labels_correct": false, "consistent": true, "reason": "xA"}'


def test_parse_verdict_ignores_reasoning_and_prose():
    v = judge.parse_verdict(f"<think>{{nope}}</think>Here you go:\n{BAD}\nDone.")
    assert v.labels_correct is False and v.good is False and v.reason == "xA"


def test_parse_verdict_unreadable_is_not_a_verdict():
    v = judge.parse_verdict('{"answers_question": "yes"}')
    assert v.good is None and v.error


def test_calibration_report_counts_catches_and_false_alarms():
    rows = [
        {"id": "a", "expected": "bad", "judged": "bad", "reason": "", "error": ""},
        {"id": "b", "expected": "bad", "judged": "good", "reason": "", "error": ""},
        {"id": "c", "expected": "good", "judged": "bad", "reason": "", "error": ""},
        {"id": "d", "expected": "good", "judged": None, "reason": "", "error": "timeout"},
    ]
    report = judge.calibration_report(rows, "fake", "fake-model")
    assert "**33%** (1/3)" in report
    assert "| Bad answers caught | 1/2 |" in report
    assert "(false alarms) | 1/1 |" in report


def test_judge_results_skips_refusals_and_questions_without_reference():
    q = Question(id="q", category="player", question="Goals?", truth_sql="SELECT 1 AS x")
    results = [
        {"id": "q", "run": 1, "passed": True, "stopped_reason": "answered", "answer": "1"},
        {"id": "q", "run": 2, "passed": True, "stopped_reason": "out_of_scope", "answer": ""},
        {"id": "other", "run": 1, "passed": True, "stopped_reason": "answered", "answer": ""},
    ]

    class FakeDB:
        def query(self, sql, max_rows=None):
            return type("R", (), {"columns": ["x"], "rows": [[1]]})()

    rows = judge.judge_results(FakeLLM([GOOD]), FakeDB(), results, {"q": q})
    assert [(r["id"], r["run"], r["good"]) for r in rows] == [("q", 1, True)]


def test_judge_cases_are_well_formed():
    cases = judge.load_cases()
    assert len({c.id for c in cases}) == len(cases)
    assert {c.expected for c in cases} == {"good", "bad"}
    assert all(c.id.startswith(c.expected) for c in cases)


@needs_db
def test_judge_case_references_run():
    db = ReadOnlyDB(DB)
    for case in judge.load_cases():
        assert judge.reference(db, case.reference_sql) != "[]", case.id
