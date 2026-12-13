"""Offline checks for ambiguous saved state and provider messages."""

import json

import httpx
import pytest
from test_audit_regression import batch, call, done, make
from test_audit_regression import source as source  # noqa: PLC0414

from nlp_agents.evaluation import EvaluationError, evaluate
from nlp_agents.providers import CallBudget, ProviderError, SchoolProvider
from nlp_agents.team import TeamError, TeamRuntime
from nlp_agents.tools import execute_tool
from nlp_agents.workspace import Workspace


@pytest.mark.parametrize(
    "arguments",
    [
        '{"summary":"not ready","summary":"done"}',
        '{"summary":"done","unexpected":NaN}',
        '{"summary":"done","reviews":[{"verdict":"rejected","verdict":"accepted"}]}',
    ],
)
def test_ambiguous_model_batch_cannot_write_before_a_bad_finish(source, arguments):
    reply = batch(call("write_text", path="first.txt", content="changed"), done())
    reply["tool_calls"][1]["function"]["arguments"] = arguments
    run = make(source, scripts={"lead": [reply]})
    run.start_task("1")
    assert run.step()["status"] == "failed"
    assert not (run.workspaces["lead"].agent_dir / "first.txt").exists()
    restored = TeamRuntime.load(run.session_path)
    assert not restored.state["tasks"]["1"]["delivered"]
    assert restored.state["budget"]["requests_used"] == 1


def test_direct_tool_never_chooses_between_two_destinations(tmp_path):
    workspace = Workspace(tmp_path, "reviewer")
    action = batch(call("write_text"))["tool_calls"][0]
    action["function"]["arguments"] = '{"path":"a.txt","path":"b.txt","content":"private"}'
    result = json.loads(execute_tool(action, workspace)["content"])
    assert result["code"] == "invalid_arguments"
    assert not list(workspace.agent_dir.iterdir())


@pytest.mark.parametrize("status,duplicate", [(200, True), (302, False), (307, False)])
def test_school_rejects_uncertain_gateway_responses(monkeypatch, status, duplicate):
    attempts = []

    def respond(client, url, **kwargs):
        attempts.append(url)
        model = b'"model":"OTHER",' if duplicate else b""
        payload = b'{"model":"approved","choices":[{"message":{"role":"assistant","content":"x"}}]}'
        return httpx.Response(status, content=b"{" + model + payload[1:])

    monkeypatch.setattr(httpx.Client, "post", respond)
    budget = CallBudget(max_calls=1)
    school = SchoolProvider(
        budget,
        settings={
            "SCHOOL_MODEL": "approved",
            "SCHOOL_API_KEY": "fixture",
            "SCHOOL_API_BASE_URL": "https://example.invalid/v1",
        },
        verify_response_model=True,
    )
    with pytest.raises(ProviderError) as caught:
        school.respond([], [])
    assert "OTHER" not in str(caught.value)
    assert budget.usage["unknown_calls"] == budget.request_count == len(attempts) == 1


@pytest.mark.parametrize("reader", ["team", "evaluator", "writer"])
def test_duplicate_budget_fields_cannot_replace_the_approved_limit(source, reader):
    run = make(source)
    path = run.session_path
    text = path.read_text()
    assert '"max_requests":' in text
    path.write_text(text.replace('"max_requests":', '"max_requests":1,"max_requests":', 1))
    before = path.read_bytes()
    with pytest.raises((TeamError, EvaluationError)) as caught:
        if reader == "team":
            TeamRuntime.load(path)
        elif reader == "evaluator":
            evaluate(source, [path])
        else:
            run.start_task("1")
    assert caught.value.code in ("invalid_state", "stale_session")
    assert path.read_bytes() == before
