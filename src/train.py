"""Stage 2: train, save the model, and log provenance and artifacts to MLflow."""
import json
import os
import tempfile
import time
from pathlib import Path

import joblib
import mlflow
import mlflow.sklearn
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier

from common import (
    ROOT,
    connect_tracking,
    params,
    sha256,
    source_commit,
    source_snapshot,
    write_json,
)


def main():
    uri = connect_tracking()
    cfg = params()
    commit = source_commit()
    source, source_hash, dirty = source_snapshot()
    experiment = os.environ.get("MLFLOW_EXPERIMENT_NAME", "propaganda")
    mlflow.set_experiment(experiment)
    mlflow.enable_system_metrics_logging()
    mlflow.set_system_metrics_sampling_interval(1)
    train = pd.read_csv(ROOT / "data/processed/train.csv")
    x, y = train.drop(columns="target").astype("float64"), train["target"]
    provenance = {
        "git_commit": commit,
        "params": cfg,
        "data_sha256": sha256(ROOT / "data/raw/wine.csv"),
        "sklearn_version": sklearn.__version__,
        "source_sha256": source_hash,
        "git_dirty": dirty,
    }
    best_params = json.loads((ROOT / "models/best_params.json").read_text())
    with mlflow.start_run(run_name=f"rf-n{best_params['n_estimators']}-d{best_params['max_depth']}") as run:
        mlflow.log_params({f"{section}.{key}": value for section, values in cfg.items() for key, value in values.items()})
        mlflow.log_params({f"best_{key}": value for key, value in best_params.items()})
        mlflow.set_tags({"git_commit": commit, "data_sha256": provenance["data_sha256"], "source_sha256": source_hash, "git_dirty": str(dirty).lower(), "model_family": "RandomForestClassifier", "seed.split": str(cfg["split"]["random_state"]), "seed.train": str(cfg["train"]["random_state"])})
        if os.environ.get("REPRODUCES_RUN_ID"):
            mlflow.set_tag("reproduces", os.environ["REPRODUCES_RUN_ID"])
        mlflow.log_input(mlflow.data.from_pandas(train, targets="target", name="propaganda-train"), context="training")
        start = time.perf_counter()
        model = RandomForestClassifier(**best_params, random_state=cfg["train"]["random_state"], n_jobs=1, warm_start=True, oob_score=True)
        model.set_params(n_estimators=best_params["n_estimators"])
        for step in range(cfg["curve"]["steps"], best_params["n_estimators"] + 1, cfg["curve"]["steps"]):
            model.set_params(n_estimators=step)
            model.fit(x, y)
            mlflow.log_metric("oob_score", model.oob_score_, step=step)
        mlflow.log_metric("train_seconds", time.perf_counter() - start)
        (ROOT / "models").mkdir(exist_ok=True)
        joblib.dump(model, ROOT / "models/model.pkl")
        mlflow.sklearn.log_model(
            model, name="model", input_example=x.head(3),
            skops_trusted_types=["sklearn.tree._tree.Tree"],
            pip_requirements=[f"scikit-learn=={sklearn.__version__}", f"pandas=={pd.__version__}", f"joblib=={joblib.__version__}"],
        )
        mlflow.log_dict(provenance, "provenance.json")
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "source.tar.gz"
            archive.write_bytes(source)
            mlflow.log_artifact(str(archive))
        write_json(ROOT / "models/run.json", {"run_id": run.info.run_id, "experiment": experiment, "git_commit": commit, "source_sha256": source_hash})
        print(f"train: run_id={run.info.run_id}; tracking={uri}")


if __name__ == "__main__":
    main()
