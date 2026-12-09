import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "docs/agent"
AUDIT_LOG = STATE / "audit.log"
NOTIFICATIONS = STATE / "notifications.log"
RETRAIN_COUNTS = STATE / "retrain-count.json"
APPROVAL_FILE = ROOT / "approvals/production.flag"
MAX_RETRAINS_PER_DAY = 3
BIN = Path(sys.executable).parent  # .venv/bin: python, dvc
KUBECTL = [str(ROOT / ".state/bin/kubectl"), "--kubeconfig", str(ROOT / ".state/kubeconfig"), "-n", "propaganda"]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def audit(action, **details):
    """Append one JSON line to docs/agent/audit.log and return it (100 % of tool calls are audited)."""
    STATE.mkdir(parents=True, exist_ok=True)
    entry = {"ts": now(), "action": action, **details}
    with AUDIT_LOG.open("a", encoding="utf-8") as log:
        log.write(json.dumps(entry) + "\n")
    return entry


def run(command):
    """Run a project command; never raise — the agent decides what a failure means."""
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    return result.returncode == 0, (result.stdout + result.stderr).strip().splitlines()[-5:]


def check_drift(current):
    """scripts/drift.py (step 5): Evidently + PSI of text descriptors vs the test set."""
    ok, output = run([sys.executable, "scripts/drift.py", "--current", current])
    if not ok:
        return audit("check_drift", ok=False, output=output)
    summary = json.loads((ROOT / f"docs/drift/drift-{current}.json").read_text())
    return audit("check_drift", ok=True, current=current, drift_detected=summary["drift_detected"],
                 drifted_features=summary["drifted_features"], max_psi=max(summary["psi"].values()))


def retrain(incident):
    """dvc repro up to evaluate (NOT register: promotion waits for a human). Max 3 per day, once per incident."""
    marker = STATE / f"incident-{incident}.json"
    if marker.exists():  # second run of the same incident (e.g. with --approve): reuse, do not retrain again
        return audit("retrain", ok=True, blocked=False, reused=True, metrics=json.loads(marker.read_text()))
    counts = json.loads(RETRAIN_COUNTS.read_text()) if RETRAIN_COUNTS.exists() else {}
    today = now()[:10]
    if counts.get(today, 0) >= MAX_RETRAINS_PER_DAY:
        return audit("retrain", ok=False, blocked=True, reason=f"max {MAX_RETRAINS_PER_DAY} retrains per day")
    ok, output = run([str(BIN / "dvc"), "repro", "--force", "evaluate"])
    counts[today] = counts.get(today, 0) + 1
    STATE.mkdir(parents=True, exist_ok=True)
    RETRAIN_COUNTS.write_text(json.dumps(counts, indent=2))
    metrics = json.loads((ROOT / "metrics.json").read_text()) if ok else {}
    if ok:
        marker.write_text(json.dumps(metrics))
    return audit("retrain", ok=ok, blocked=False, reused=False, retrains_today=counts[today], metrics=metrics,
                 output=output)


def quality_gate():
    """src/quality_gate.py: F1 >= params.yaml gate.min_f1 (the same gate as dvc repro and CD)."""
    ok, output = run([sys.executable, "src/quality_gate.py"])
    return audit("quality_gate", passed=ok, output=output)


def approval(flag):
    """Human in the loop: --approve or approvals/production.flag."""
    approved = bool(flag) or APPROVAL_FILE.exists()
    return audit("approval", approved=approved, via="--approve" if flag else "approvals/production.flag")


def promote_and_deploy():
    """register.py moves @champion (only if F1 >= current champion), then the API pods reload the model."""
    steps = [
        [sys.executable, "src/register.py"],
        [*KUBECTL, "rollout", "restart", "deployment/propaganda-api"],
        [*KUBECTL, "rollout", "status", "deployment/propaganda-api", "--timeout=180s"],
    ]
    output = []
    for command in steps:
        ok, lines = run(command)
        output += lines
        if not ok:
            break
    APPROVAL_FILE.unlink(missing_ok=True)  # an approval is valid for one deployment only
    return audit("deploy", ok=ok, output=output)


def notify(message):
    """docs/agent/notifications.log; also Slack when SLACK_WEBHOOK_URL is set."""
    STATE.mkdir(parents=True, exist_ok=True)
    with NOTIFICATIONS.open("a", encoding="utf-8") as log:
        log.write(f"{now()} {message}\n")
    webhook = os.environ.get("SLACK_WEBHOOK_URL")
    if webhook:
        import httpx

        httpx.post(webhook, json={"text": message}, timeout=10)
    return audit("notify", message=message, slack=bool(webhook))
