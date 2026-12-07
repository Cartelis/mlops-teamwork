"""Hyperparameter search: one parent MLflow run with one nested child run per Optuna trial.

Objective = mean cross-validated F1 of the propaganda class on the TRAIN set only;
the test set stays untouched until evaluate.py.
"""
import os

import mlflow
import optuna
import pandas as pd
from sklearn.model_selection import StratifiedKFold, cross_val_score

from common import ROOT, connect_tracking, params, source_commit, write_json
from model import build


def main():
    connect_tracking()
    cfg = params()
    hpo = cfg["hpo"]
    mlflow.set_experiment(os.environ.get("MLFLOW_EXPERIMENT_NAME", "propaganda"))
    mlflow.enable_system_metrics_logging()
    mlflow.set_system_metrics_sampling_interval(1)
    train = pd.read_csv(ROOT / "data/processed/train.csv")
    x, y = train["text"], train["label"]
    seed = cfg["train"]["random_state"]
    folds = StratifiedKFold(n_splits=hpo["cv_folds"], shuffle=True, random_state=seed)

    def objective(trial):
        chosen = {
            "C": trial.suggest_float("C", hpo["C"]["min"], hpo["C"]["max"], log=True),
            "ngram_max": trial.suggest_int("ngram_max", hpo["ngram_max"]["min"], hpo["ngram_max"]["max"]),
            "max_features": trial.suggest_int("max_features", hpo["max_features"]["min"], hpo["max_features"]["max"], step=hpo["max_features"]["step"]),
            "min_df": trial.suggest_int("min_df", hpo["min_df"]["min"], hpo["min_df"]["max"]),
        }
        with mlflow.start_run(run_name=f"trial-{trial.number}", nested=True):
            scores = cross_val_score(build(**chosen, random_state=seed), x, y, cv=folds, scoring="f1")
            mlflow.log_params(chosen)
            mlflow.log_metric("cv_f1", scores.mean())
            mlflow.log_metric("cv_f1_std", scores.std())
            return scores.mean()

    with mlflow.start_run(run_name="hpo"):
        mlflow.set_tags({"git_commit": source_commit(), "seed.train": str(seed)})
        sampler = optuna.samplers.TPESampler(seed=seed)
        study = optuna.create_study(direction="maximize", sampler=sampler)
        study.optimize(objective, n_trials=hpo["n_trials"])
        mlflow.log_params(study.best_params)
        mlflow.log_metric("best_cv_f1", study.best_value)
        write_json(ROOT / "models/best_params.json", study.best_params)
        print(f"hpo: best_cv_f1={study.best_value:.4f} params={study.best_params}")


if __name__ == "__main__":
    main()
