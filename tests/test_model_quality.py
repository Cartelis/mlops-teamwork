"""Model quality on the held-out test set, with the tuned params from models/best_params.json (Git).

The same F1 threshold as the CD quality gate (params.yaml gate.min_f1) — so a change that would make
the gate fail is already caught in CI, before anything is trained in the cluster.
"""
import json

import numpy as np
import pytest
from sklearn.metrics import f1_score

from common import ROOT, params
from model import build


@pytest.fixture(scope="module")
def model(train_set):
    best = json.loads((ROOT / "models/best_params.json").read_text())
    return build(**best, random_state=params()["train"]["random_state"]).fit(train_set["text"], train_set["label"])


def test_f1_passes_quality_gate(model, test_set):
    f1 = f1_score(test_set["label"], model.predict(test_set["text"]))
    assert f1 >= params()["gate"]["min_f1"]


def test_beats_trivial_baseline(model, test_set):
    # "Everything is propaganda" already gets F1 = 2p / (1 + p); a useful model must do better
    p = test_set["label"].mean()
    baseline = 2 * p / (1 + p)
    assert f1_score(test_set["label"], model.predict(test_set["text"])) > baseline + 0.03


def test_probabilities_are_valid(model, test_set):
    probabilities = model.predict_proba(test_set["text"].head(200))[:, 1]
    assert np.all((probabilities >= 0) & (probabilities <= 1))


def test_training_is_deterministic(train_set, test_set):
    best = json.loads((ROOT / "models/best_params.json").read_text())
    seed = params()["train"]["random_state"]
    a = build(**best, random_state=seed).fit(train_set["text"], train_set["label"])
    b = build(**best, random_state=seed).fit(train_set["text"], train_set["label"])
    sample = test_set["text"].head(500)
    assert np.array_equal(a.predict_proba(sample), b.predict_proba(sample))


def test_loaded_language_scores_higher_than_neutral(model):
    loaded = "These traitors and liars will destroy our glorious nation!"
    neutral = "The council meeting is scheduled for Tuesday at 10 a.m."
    p_loaded, p_neutral = model.predict_proba([loaded, neutral])[:, 1]
    assert p_loaded > p_neutral
