import json
import os
from types import SimpleNamespace

from backend.llm import LLMError
from contract.models import RedTeamReport
import world
from world.eval import redteam


def test_ten_scripted_rounds_are_real_isolated_investigations(tmp_path, monkeypatch):
    monkeypatch.setattr(world, "DATA", tmp_path / "sandboxes")
    monkeypatch.setattr(world, "_worlds", {})
    seen = []
    original = redteam.open_world

    def track(sandbox_id):
        seen.append(sandbox_id)
        return original(sandbox_id)

    monkeypatch.setattr(redteam, "open_world", track)
    progress, output = tmp_path / "progress.json", tmp_path / "redteam.json"
    report, complete = redteam.run(progress_path=progress, report_path=output)
    assert complete and len(report.rounds) == 10
    assert report.generated_at and not progress.exists()
    assert len(seen) == len(set(seen)) == 10
    assert len({row.strategy for row in report.rounds}) >= 8
    assert all(row.source == "scripted" and row.investigated_by == "rules_only"
               and row.payment_id and row.steps for row in report.rounds)
    assert all(len({step.person_id for step in row.steps}) == 1 for row in report.rounds)
    assert RedTeamReport.model_validate_json(output.read_text()) == report


def test_invalid_plan_is_counted_and_rate_limit_resumes_without_repeating_rounds(tmp_path, monkeypatch):
    monkeypatch.setattr(world, "DATA", tmp_path / "sandboxes")
    monkeypatch.setattr(world, "_worlds", {})
    progress, output = tmp_path / "progress.json", tmp_path / "redteam.json"
    proposed = 0
    calls = []
    fail_once = True

    def propose(brain, sandbox, earlier):
        nonlocal proposed
        proposed += 1
        strategy, steps = redteam._scripted(len(earlier) + 1)
        if proposed == 1:
            return strategy, [steps[0].model_copy(update={"person_id": "missing"}), *steps[1:]]
        return strategy, steps

    def investigate(payment_id, sandbox_id, mode):
        nonlocal fail_once
        assert os.environ["REQUIRE_LLM"] == "1"
        calls.append((payment_id, sandbox_id, mode))
        if len(calls) == 2 and fail_once:
            fail_once = False
            raise LLMError("rate limited", retry_after=30)
        return SimpleNamespace(verdict="NEEDS_HUMAN", rules=[])

    monkeypatch.setattr(redteam, "_propose_llm", propose)
    monkeypatch.setattr(redteam, "investigate", investigate)
    first, complete = redteam.run(3, "llm", progress, output)
    assert not complete and not first.rounds
    saved = json.loads(progress.read_text())
    assert len(saved["rounds"]) == 1 and saved["invalid_retries"] == 1
    assert RedTeamReport.model_validate_json(output.read_text()).rounds == []
    second, complete = redteam.run(3, "llm", progress, output)
    assert complete and len(second.rounds) == 3 and not progress.exists()
    assert "Invalid plans retried: 1" in second.rounds[0].lesson
    assert all(row.source == "llm" and row.investigated_by == "agent" for row in second.rounds)
    assert len(calls) == 4  # round one was not investigated a second time
    assert len({sandbox for _, sandbox, _ in calls}) == len(calls)


def test_llm_mode_with_no_key_never_writes_an_agent_result(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(world, "DATA", tmp_path / "sandboxes")
    monkeypatch.setattr(world, "_worlds", {})
    progress, output = tmp_path / "progress.json", tmp_path / "redteam.json"
    report, complete = redteam.run(1, "llm", progress, output)
    assert not complete and report.rounds == []
    assert json.loads(progress.read_text())["rounds"] == []
    assert RedTeamReport.model_validate_json(output.read_text()).rounds == []
