"""API tests without an MLflow server: load_model is replaced with a tiny model trained here."""
import importlib
import json
import sys
from types import SimpleNamespace

import mlflow.sklearn
import pytest
from fastapi.testclient import TestClient

from common import ROOT
from model import build

TEXTS = [
    "traitors and liars destroy our glorious nation", "the corrupt elite lies to you",
    "the meeting starts at noon", "rain is expected on monday",
]


@pytest.fixture
def client(monkeypatch):
    model = build(C=1.0, ngram_max=1, max_features=100, min_df=1, random_state=0).fit(TEXTS, [1, 1, 0, 0])
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "http://mlflow.test")
    monkeypatch.setattr(mlflow.sklearn, "load_model", lambda uri: model)
    class FakeMlflowClient:
        def get_model_version_by_alias(self, name, alias):
            return SimpleNamespace(version="7", run_id="test-run-id")
    monkeypatch.setattr(mlflow, "MlflowClient", FakeMlflowClient)
    sys.modules.pop("serve", None)
    serve = importlib.import_module("serve")
    return TestClient(serve.app)


@pytest.fixture
def example():
    return json.loads((ROOT / "examples/propaganda.json").read_text())


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["version"] == "7"
    assert response.json()["run_id"] == "test-run-id"


def test_predict_ok(client, example):
    response = client.post("/predict", json=example)
    assert response.status_code == 200
    predictions = response.json()["predictions"]
    assert response.json()["version"] == "7"
    assert response.json()["run_id"] == "test-run-id"
    assert len(predictions) == len(example["texts"])
    for p in predictions:
        assert p["label"] in (0, 1)
        assert 0.0 <= p["propaganda_probability"] <= 1.0
        assert p["label"] == int(p["propaganda_probability"] >= 0.5)


@pytest.mark.parametrize("body", [
    {},                                   # no "texts"
    {"texts": []},                        # empty list
    {"texts": ["   "]},                   # blank text
    {"texts": [123]},                     # not a string
    {"texts": ["x" * 2001]},              # too long
    {"texts": ["ok"] * 65},               # too many texts
])
def test_predict_rejects_bad_input(client, body):
    assert client.post("/predict", json=body).status_code == 422


def test_metrics_endpoint(client, example):
    response = client.post("/predict", json=example)
    assert response.status_code == 200

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert b"propaganda_predictions_total" in metrics.content
