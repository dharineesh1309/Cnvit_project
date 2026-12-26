import json
from types import SimpleNamespace

from backend.llm import LLMError
from contract.models import EvalReport
from world.eval import run_eval


def test_eval_resumes_without_counting_failed_agent_run(tmp_path, monkeypatch):
    cases = tmp_path / "cases.json"
    progress, report = tmp_path / "progress.json", tmp_path / "report.json"
    cases.write_text(json.dumps([
        {"payment_id": "P-01", "label": "borrowed login", "expected": "VIOLATION"},
        {"payment_id": "P-03", "label": "shared desk", "expected": "CLEARED"},
    ]))
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    calls = []
    fail_once = True

    def fake_investigate(pid, mode):
        nonlocal fail_once
        calls.append((pid, mode))
        if pid == "P-03" and mode == "agent" and fail_once:
            fail_once = False
            raise LLMError("the AI did not complete this run")
        return SimpleNamespace(verdict="VIOLATION" if pid == "P-01" else "CLEARED")

    monkeypatch.setattr(run_eval, "investigate", fake_investigate)
    first, complete = run_eval.run(cases, progress, report)
    assert not complete and first.generated_at is None
    assert EvalReport.model_validate_json(report.read_text()).rows == []
    assert "agent" not in json.loads(progress.read_text())["rows"]["P-03"]
    second, complete = run_eval.run(cases, progress, report)
    assert complete and len(second.rows) == 2
    assert second.rules_only_correct == second.agent_correct == 2
    assert calls.count(("P-01", "rules_only")) == 1
    assert calls.count(("P-01", "agent")) == 1
    assert calls.count(("P-03", "agent")) == 2
    assert EvalReport.model_validate_json(report.read_text()) == second
