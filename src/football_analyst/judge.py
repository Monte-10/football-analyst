"""LLM judge: grades wording, labels and conclusions that the exact checks cannot see."""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

from .db import ReadOnlyDB
from .llm import LLM, LLMError

CASES_FILE = Path(__file__).resolve().parents[2] / "evals" / "judge_cases.toml"
CRITERIA = ("answers_question", "labels_correct", "consistent")

JUDGE_PROMPT = """You grade answers from a football data agent (La Liga 2015/16).
You get the QUESTION, REFERENCE rows (correct, straight from the database) and the ANSWER.
Grade only these three things:

1. answers_question: it gives what was asked (the right player, team or figure), not something
   else and not "no data". Asking which of several players with the same name is meant counts
   as answering.
2. labels_correct: every figure is called by its real name and unit. xG is not goals; xA is not
   key passes; a per-90 figure is not a season total; passes in both directions are not passes
   in one direction.
3. consistent: no claim contradicts the reference or the answer's own figures (for example "A
   had more xG" while quoting a lower xG for A), and no invented facts.

Figures may be rounded. Extra context you cannot check is fine unless it contradicts something.
Reply with JSON only:
{"answers_question": true, "labels_correct": true, "consistent": true, "reason": "<one short sentence>"}"""


@dataclass
class Verdict:
    answers_question: bool | None
    labels_correct: bool | None
    consistent: bool | None
    reason: str
    error: str = ""

    @property
    def good(self) -> bool | None:
        values = [getattr(self, c) for c in CRITERIA]
        return None if None in values else all(values)


@dataclass
class Case:
    id: str
    question: str
    reference_sql: str
    answer: str
    expected: str  # "good" | "bad"
    why: str


def reference(db: ReadOnlyDB, sql: str) -> str:
    res = db.query(sql, max_rows=10)
    rows = [dict(zip(res.columns, r, strict=True)) for r in res.rows]
    return json.dumps(rows, ensure_ascii=False, default=str)


def parse_verdict(text: str) -> Verdict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else {}
    except json.JSONDecodeError:
        data = {}
    values = {c: data.get(c) if isinstance(data.get(c), bool) else None for c in CRITERIA}
    error = "" if None not in values.values() else f"unreadable verdict: {text[:200]}"
    return Verdict(**values, reason=str(data.get("reason", "")), error=error)


def judge(llm: LLM, question: str, ref: str, answer: str) -> Verdict:
    messages = [
        {"role": "system", "content": JUDGE_PROMPT},
        {
            "role": "user",
            "content": f"QUESTION: {question}\n\nREFERENCE: {ref}\n\nANSWER:\n{answer}",
        },
    ]
    try:
        reply = llm.chat(messages)
    except LLMError as exc:
        return Verdict(None, None, None, "", error=str(exc))
    return parse_verdict(reply.content)


def load_cases(path: Path = CASES_FILE) -> list[Case]:
    return [Case(**c) for c in tomllib.loads(path.read_text())["case"]]


def calibrate(llm: LLM, db: ReadOnlyDB, cases: list[Case], on_case=None) -> list[dict]:
    out = []
    for case in cases:
        v = judge(llm, case.question, reference(db, case.reference_sql), case.answer)
        row = {"id": case.id, "expected": case.expected, "why": case.why, **asdict(v)}
        row["judged"] = None if v.good is None else ("good" if v.good else "bad")
        out.append(row)
        if on_case:
            on_case(row)
    return out


def calibration_report(rows: list[dict], profile: str, model: str) -> str:
    judged = [r for r in rows if r["judged"]]
    agree = sum(r["judged"] == r["expected"] for r in judged)
    bad = [r for r in judged if r["expected"] == "bad"]
    good = [r for r in judged if r["expected"] == "good"]
    caught = sum(r["judged"] == "bad" for r in bad)
    false_alarms = sum(r["judged"] == "bad" for r in good)
    lines = [
        f"# Judge calibration · {profile} ({model})",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Agreement with the hand labels | **{_pct(agree, len(judged))}** ({agree}/{len(judged)}) |",
        f"| Bad answers caught | {caught}/{len(bad)} |",
        f"| Good answers flagged as bad (false alarms) | {false_alarms}/{len(good)} |",
        f"| Unreadable verdicts or model failures | {len(rows) - len(judged)} |",
        "",
        "| Case | Expected | Judge | Judge's reason |",
        "|---|---|---|---|",
    ]
    for r in rows:
        mark = "" if r["judged"] == r["expected"] else " ✗"
        reason = (r["reason"] or r["error"]).replace("|", "/").replace("\n", " ")
        lines.append(f"| {r['id']} | {r['expected']} | {r['judged']}{mark} | {reason} |")
    return "\n".join(lines) + "\n"


def judge_results(llm: LLM, db: ReadOnlyDB, results: list[dict], questions: dict, on_row=None):
    """Judges saved eval answers. Refusals are left to the exact checks."""
    out = []
    refs: dict[str, str] = {}
    for r in results:
        q = questions.get(r["id"])
        if not q or not q.truth_sql or r["stopped_reason"] != "answered":
            continue
        if q.id not in refs:
            refs[q.id] = reference(db, q.truth_sql)
        v = judge(llm, q.question, refs[q.id], r["answer"])
        row = {"id": r["id"], "run": r["run"], "exact_pass": r["passed"], **asdict(v)}
        row["good"] = v.good
        out.append(row)
        if on_row:
            on_row(row)
    return out


def results_report(rows: list[dict], source: str, profile: str, model: str) -> str:
    judged = [r for r in rows if r["good"] is not None]
    good = sum(r["good"] for r in judged)
    both = sum(r["good"] and r["exact_pass"] for r in judged)
    wording = [r for r in judged if r["exact_pass"] and not r["good"]]
    lines = [
        f"# Judged answers · judge {profile} ({model})",
        "",
        f"Answers from `{source}`. Only answers with a reference are judged (no refusals).",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Exact checks pass | {_pct(sum(r['exact_pass'] for r in judged), len(judged))} |",
        f"| Judge: complete and well labelled | {_pct(good, len(judged))} |",
        f"| Both | **{_pct(both, len(judged))}** ({both}/{len(judged)}) |",
        f"| Unreadable verdicts or model failures | {len(rows) - len(judged)} |",
    ]
    for c in CRITERIA:
        ok = sum(bool(r[c]) for r in judged)
        lines.append(f"| {c} | {_pct(ok, len(judged))} |")
    lines += [
        "",
        "## Right figure, wrong wording (exact checks pass, judge says bad)",
        "",
        "| Question | Run | Judge's reason |",
        "|---|---|---|",
    ]
    for r in wording:
        lines.append(f"| {r['id']} | {r['run']} | {r['reason'].replace('|', '/')} |")
    return "\n".join(lines) + "\n"


def _pct(n: int, d: int) -> str:
    return f"{100 * n / d:.0f}%" if d else "n/a"
