import argparse
import json
from typing import TypedDict

from langgraph.graph import END, StateGraph

from agents import tools


class State(TypedDict, total=False):
    incident: str
    current: str
    approve: bool
    status: str
    drift: dict
    retrain: dict
    gate: dict
    approval: dict
    deploy: dict


MESSAGES = {
    "no_drift": "No drift (max PSI {psi}). Nothing to do.",
    "drift_check_failed": "Drift check failed — see docs/agent/audit.log.",
    "blocked": "Drift detected, but retraining is blocked by the guardrail (max 3 per day).",
    "retrain_failed": "Drift detected, retraining failed — manual action, see runbook.",
    "gate_failed": "Retrained model failed the quality gate (F1 {f1}). @champion unchanged.",
    "pending_approval": "Retrained model passed the gate (F1 {f1}). Waiting for approval: "
                        "touch approvals/production.flag or rerun with --approve.",
    "deployed": "Self-healing done: new model registered and API redeployed (F1 {f1}, PSI was {psi}).",
    "deploy_failed": "Promotion/deploy failed — see docs/agent/audit.log, rollback per runbook.",
}


def monitor(state):
    drift = tools.check_drift(state["current"])
    if not drift.get("ok"):
        return {"drift": drift, "status": "drift_check_failed"}
    return {"drift": drift, "status": "drift" if drift["drift_detected"] else "no_drift"}


def retrain(state):
    result = tools.retrain(state["incident"])
    status = "blocked" if result.get("blocked") else "retrained" if result["ok"] else "retrain_failed"
    return {"retrain": result, "status": status}


def gate(state):
    result = tools.quality_gate()
    return {"gate": result, "status": "gate_passed" if result["passed"] else "gate_failed"}


def approval(state):
    result = tools.approval(state.get("approve", False))
    return {"approval": result, "status": "approved" if result["approved"] else "pending_approval"}


def deploy(state):
    result = tools.promote_and_deploy()
    return {"deploy": result, "status": "deployed" if result["ok"] else "deploy_failed"}


def report(state):
    f1 = state.get("retrain", {}).get("metrics", {}).get("f1", "n/a")
    psi = state.get("drift", {}).get("max_psi", "n/a")
    tools.notify(f"[{state['incident']}] " + MESSAGES[state["status"]].format(f1=f1, psi=psi))
    return {}


def next_step(expected, target):
    return lambda state: target if state["status"] == expected else "report"


def build_graph():
    graph = StateGraph(State)
    for name, node in [("monitor", monitor), ("retrain", retrain), ("gate", gate), ("approval", approval),
                       ("deploy", deploy), ("report", report)]:
        graph.add_node(name, node)
    graph.set_entry_point("monitor")
    graph.add_conditional_edges("monitor", next_step("drift", "retrain"), ["retrain", "report"])
    graph.add_conditional_edges("retrain", next_step("retrained", "gate"), ["gate", "report"])
    graph.add_conditional_edges("gate", next_step("gate_passed", "approval"), ["approval", "report"])
    graph.add_conditional_edges("approval", next_step("approved", "deploy"), ["deploy", "report"])
    graph.add_edge("deploy", "report")
    graph.add_edge("report", END)
    return graph.compile()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--incident", required=True, help="e.g. DR-001")
    parser.add_argument("--current", choices=["dev", "shifted"], default="dev", help="data sample for drift.py")
    parser.add_argument("--approve", action="store_true", help="human approval for promotion")
    args = parser.parse_args()
    result = build_graph().invoke({"incident": args.incident, "current": args.current, "approve": args.approve})
    print(json.dumps({"status": result["status"]}, indent=2))


if __name__ == "__main__":
    main()
