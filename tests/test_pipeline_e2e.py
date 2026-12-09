"""End to end: prepare -> hpo -> train -> evaluate -> gate -> register against a real, throwaway MLflow server.

Runs on a copy of the project in a temp dir (the repo, its models/ and metrics.json stay untouched),
with a 2-trial / 2-fold HPO so it takes well under a minute.
"""
import json
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

import pytest
import yaml
from conftest import ROOT, need

FILES = ["params.yaml", "pyproject.toml", "uv.lock", "dvc.yaml", ".python-version", "data/raw/datasets-v2.tgz.dvc"]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def mlflow_uri(tmp_path_factory):
    store = tmp_path_factory.mktemp("mlflow")
    port = free_port()
    server = subprocess.Popen(
        [sys.executable, "-m", "mlflow", "server", "--host", "127.0.0.1", "--port", str(port),
         "--backend-store-uri", f"sqlite:///{store}/db.sqlite", "--artifacts-destination", str(store / "artifacts")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    uri = f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(f"{uri}/health", timeout=1)
                break
            except OSError:
                time.sleep(0.5)
        else:
            pytest.fail("MLflow server did not start in 60 s")
        yield uri
    finally:
        server.terminate()
        server.wait(timeout=30)


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    work = tmp_path_factory.mktemp("project")
    shutil.copytree(ROOT / "src", work / "src", ignore=shutil.ignore_patterns("__pycache__"))
    for name in FILES:
        (work / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, work / name)
    shutil.copy(need(ROOT / "data/raw/datasets-v2.tgz"), work / "data/raw/datasets-v2.tgz")
    cfg = yaml.safe_load((work / "params.yaml").read_text())
    cfg["hpo"]["n_trials"], cfg["hpo"]["cv_folds"] = 2, 2
    (work / "params.yaml").write_text(yaml.safe_dump(cfg))
    return work


def stage(project, mlflow_uri, script):
    env = {"PATH": "/usr/bin:/bin", "HOME": str(project), "MLFLOW_TRACKING_URI": mlflow_uri, "MLFLOW_EXPERIMENT_NAME": "e2e"}
    return subprocess.run([sys.executable, f"src/{script}"], cwd=project, env=env, capture_output=True, text=True, timeout=300)


def test_pipeline_end_to_end(project, mlflow_uri):
    for script in ["prepare.py", "hpo.py", "train.py", "evaluate.py", "quality_gate.py", "register.py"]:
        result = stage(project, mlflow_uri, script)
        assert result.returncode == 0, f"{script} failed:\n{result.stdout}\n{result.stderr}"

    metrics = json.loads((project / "metrics.json").read_text())
    assert set(metrics) == {"f1", "precision", "recall", "accuracy"}
    assert metrics["f1"] >= yaml.safe_load((project / "params.yaml").read_text())["gate"]["min_f1"]
    assert json.loads((project / "models/run.json").read_text())["experiment"] == "e2e"
    assert "register: propaganda-classifier v1" in result.stdout


def test_gate_blocks_bad_model(project, mlflow_uri):
    # Runs after the green path above: same metrics.json, impossible threshold -> exit 1, nothing registered
    cfg = yaml.safe_load((project / "params.yaml").read_text())
    cfg["gate"]["min_f1"] = 0.99
    (project / "params.yaml").write_text(yaml.safe_dump(cfg))
    result = stage(project, mlflow_uri, "quality_gate.py")
    assert result.returncode == 1
    assert "gate: fail" in result.stdout
