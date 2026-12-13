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


@pytest.mark.parametrize("value", [float("nan"), float("inf"), 10**400], ids=["nan", "inf", "huge"])
@pytest.mark.parametrize("field", ["timeout", "web_timeout"])
def test_invalid_timeout_cannot_create_an_unreadable_session(source, field, value):
    with pytest.raises(TeamError) as caught:
        make(source, **{field: value})
    assert caught.value.code == "invalid_config"
    assert not (source.parent / "run" / "session.json").exists()


@pytest.mark.parametrize("service", ["provider", "sandbox", "web"])
@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_no_service_accepts_nonfinite_limits(tmp_path, service, value):
    from nlp_agents.sandbox import DockerSandbox
    from nlp_agents.web_research import WebResearch

    with pytest.raises(ValueError, match="timeout"):
        if service == "provider":
            CallBudget(timeout=value)
        elif service == "sandbox":
            DockerSandbox(Workspace(tmp_path, "tester"), timeout=value)
        else:
            WebResearch(timeout=value)


def test_unreadable_provider_state_does_not_replace_the_last_good_checkpoint(source):
    run = make(source)
    before = run.session_path.read_bytes()
    node = run.state["agents"]["lead"]["provider_state"]
    for _ in range(65):
        node = node.setdefault("nested", {})
    with pytest.raises(TeamError) as caught:
        run._save()
    assert caught.value.code == "invalid_state"
    assert run.session_path.read_bytes() == before
    assert TeamRuntime.load(run.session_path).state["tasks"]["1"]["status"] == "pending"


@pytest.mark.parametrize(
    "field",
    ["task_status", "human_acceptance", "type", "event_id", "sender", "status", "message_role"],
)
def test_damaged_state_fields_are_rejected_instead_of_crashing_a_report(source, field):
    run = make(source)
    run.start_task("1")
    state = run.state
    if field == "task_status":
        state["tasks"]["1"]["status"] = []
    elif field == "human_acceptance":
        state["tasks"]["1"]["human_acceptance"] = {}
    elif field == "message_role":
        state["agents"]["lead"]["messages"][0]["role"] = []
    else:
        state["event_log"][-1][field] = []
    run.session_path.write_text(json.dumps(state))
    with pytest.raises(EvaluationError) as caught:
        evaluate(source, [run.session_path])
    assert caught.value.code == "invalid_state"
