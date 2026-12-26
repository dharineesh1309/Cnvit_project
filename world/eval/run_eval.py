"""Run the story-labelled exam. Re-run after a rate limit to resume a partial exam.

Run from the repository root: python -m world.eval.run_eval
No AI key means rules-only progress is saved, but no agent score is reported.
A completed exam starts fresh on the next invocation.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.llm import LLMError
from backend.service import investigate
from contract.models import EvalReport, EvalRow

HERE = Path(__file__).parent
IST = timezone(timedelta(hours=5, minutes=30))
SOURCE_PATHS = [*sorted((HERE.parents[1] / "backend").glob("*.py")),
                HERE.parent / "__init__.py", HERE.parent / "seed.py"]


def _write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def _fingerprint(cases_path: Path) -> str:
    digest = hashlib.sha256()
    for path in [cases_path, *SOURCE_PATHS]:
        digest.update(str(path).encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def run(cases_path: Path = HERE / "cases.json", progress_path: Path = HERE / "progress.json",
        report_path: Path = HERE / "report.json") -> tuple[EvalReport, bool]:
    cases = json.loads(cases_path.read_bytes())
    digest = _fingerprint(cases_path)
    if len({c["payment_id"] for c in cases}) != len(cases):
        raise ValueError("Exam payment IDs must be unique")
    saved = json.loads(progress_path.read_text(encoding="utf-8")) if progress_path.exists() else {}
    progress: dict = saved if saved.get("inputs_sha256") == digest else {"inputs_sha256": digest, "rows": {}}
    if saved.get("inputs_sha256") != digest:
        _write(report_path, EvalReport().model_dump())
    prior = os.environ.get("REQUIRE_LLM")
    os.environ["REQUIRE_LLM"] = "1"
    try:
        for case in cases:
            pid = case["payment_id"]
            values = progress["rows"].setdefault(pid, {})
            if "rules_only" not in values:
                values["rules_only"] = investigate(pid, mode="rules_only").verdict
                _write(progress_path, progress)
        for case in cases:
            pid = case["payment_id"]
            values = progress["rows"][pid]
            if "agent" not in values:
                if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GROQ_API_KEY")):
                    _write(progress_path, progress)
                    return EvalReport(), False
                try:
                    values["agent"] = investigate(pid, mode="agent").verdict
                except LLMError:
                    # The backend deliberately raises when a run fell back to its fixed checklist.
                    # Progress is durable; a later invocation retries this exact case.
                    _write(progress_path, progress)
                    return EvalReport(), False
                _write(progress_path, progress)
    finally:
        if prior is None:
            os.environ.pop("REQUIRE_LLM", None)
        else:
            os.environ["REQUIRE_LLM"] = prior

    rows = [EvalRow(payment_id=c["payment_id"], label=c["label"], expected=c["expected"],
                    rules_only=progress["rows"][c["payment_id"]]["rules_only"],
                    agent=progress["rows"][c["payment_id"]]["agent"]) for c in cases]
    report = EvalReport(generated_at=datetime.now(IST).isoformat(), rows=rows,
                        rules_only_correct=sum(r.rules_only == r.expected for r in rows),
                        agent_correct=sum(r.agent == r.expected for r in rows))
    _write(report_path, report.model_dump())
    progress_path.unlink(missing_ok=True)
    return report, True


def main() -> int:
    report, complete = run()
    if complete:
        print(f"Exam complete: rules-only {report.rules_only_correct}/{len(report.rows)}, "
              f"agent {report.agent_correct}/{len(report.rows)}")
        return 0
    print("Exam paused: agent run needs a working AI key or a later retry; progress saved.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
