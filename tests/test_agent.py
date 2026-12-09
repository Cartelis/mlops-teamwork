"""Agent routing without a cluster: the tools are replaced with fakes, the LangGraph graph is real."""
import pytest

from agents import mlops_agent, tools


@pytest.fixture
def fake_tools(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(tools, "STATE", tmp_path)
    monkeypatch.setattr(tools, "AUDIT_LOG", tmp_path / "audit.log")
    monkeypatch.setattr(tools, "NOTIFICATIONS", tmp_path / "notifications.log")

    def setup(drift=True, retrain_ok=True, blocked=False, gate=True, approved=False, deploy_ok=True):
        def fake(name, result):
            def tool(*args):
                calls.append(name)
                return result
            monkeypatch.setattr(tools, name, tool)
        fake("check_drift", {"ok": True, "drift_detected": drift, "max_psi": 0.9})
        fake("retrain", {"ok": retrain_ok, "blocked": blocked, "metrics": {"f1": 0.55}})
        fake("quality_gate", {"passed": gate})
        fake("approval", {"approved": approved})
        fake("promote_and_deploy", {"ok": deploy_ok})
        return calls
    return setup


def run(**kwargs):
    return mlops_agent.build_graph().invoke({"incident": "T-1", "current": "shifted", **kwargs})["status"]


def test_no_drift_does_nothing(fake_tools):
    calls = fake_tools(drift=False)
    assert run() == "no_drift"
    assert calls == ["check_drift"]


def test_waits_for_human_before_deploy(fake_tools):
    calls = fake_tools(approved=False)
    assert run() == "pending_approval"
    assert "promote_and_deploy" not in calls


def test_approved_deploys(fake_tools):
    calls = fake_tools(approved=True)
    assert run(approve=True) == "deployed"
    assert calls == ["check_drift", "retrain", "quality_gate", "approval", "promote_and_deploy"]


def test_gate_failure_never_deploys(fake_tools):
    calls = fake_tools(gate=False, approved=True)
    assert run(approve=True) == "gate_failed"
    assert "promote_and_deploy" not in calls


def test_guardrail_blocks_retrain(fake_tools):
    calls = fake_tools(blocked=True)
    assert run() == "blocked"
    assert "quality_gate" not in calls


def test_every_run_is_notified_and_audited(fake_tools):
    fake_tools(drift=False)
    run()
    assert "No drift" in tools.NOTIFICATIONS.read_text()
    assert '"action": "notify"' in tools.AUDIT_LOG.read_text()
