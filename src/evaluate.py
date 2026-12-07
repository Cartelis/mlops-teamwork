"""Stage 3: evaluate on the held-out test sentences and attach metrics to the training run."""
import json

import joblib
import mlflow
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

from common import ROOT, connect_tracking, write_json


def main():
    connect_tracking()
    model = joblib.load(ROOT / "models/model.pkl")
    test = pd.read_csv(ROOT / "data/processed/test.csv")
    y = test["label"]
    prediction = model.predict(test["text"])
    # f1/precision/recall are for the propaganda class (label 1) — the class we must not miss
    metrics = {
        "f1": float(f1_score(y, prediction, zero_division=0)),
        "precision": float(precision_score(y, prediction, zero_division=0)),
        "recall": float(recall_score(y, prediction, zero_division=0)),
        "accuracy": float(accuracy_score(y, prediction)),
    }
    write_json(ROOT / "metrics.json", metrics)
    run_id = json.loads((ROOT / "models/run.json").read_text())["run_id"]
    client = mlflow.MlflowClient()
    for key, value in metrics.items():
        client.log_metric(run_id, key, value)
    client.log_artifact(run_id, str(ROOT / "metrics.json"))
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
