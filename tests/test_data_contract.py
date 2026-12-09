"""Data contract for data/processed/{train,test}.csv — what every later stage and the API rely on.

A broken download, a changed corpus version or a bug in prepare.py must fail here, before training.
"""
import hashlib

import pytest
import yaml
from conftest import ROOT, need

from common import params
from limits import MAX_CHARS

SPLITS = ["train", "test"]


@pytest.fixture(params=SPLITS)
def split(request, train_set, test_set):
    return {"train": train_set, "test": test_set}[request.param]


def test_raw_archive_matches_dvc_md5():
    raw = need(ROOT / "data/raw/datasets-v2.tgz")
    expected = yaml.safe_load((ROOT / "data/raw/datasets-v2.tgz.dvc").read_text())["outs"][0]["md5"]
    assert hashlib.md5(raw.read_bytes()).hexdigest() == expected


def test_columns_exactly_text_and_label(split):
    assert list(split.columns) == ["text", "label"]


def test_no_missing_values(split):
    assert not split.isna().any().any()


def test_no_blank_text(split):
    assert split["text"].str.strip().str.len().gt(0).all()


def test_labels_are_binary_integers(split):
    assert split["label"].dtype.kind == "i"
    assert set(split["label"].unique()) == {0, 1}


def test_min_words_respected(split):
    assert split["text"].str.split().str.len().min() >= params()["prepare"]["min_words"]


def test_texts_fit_api_limit(split):
    # Anything longer would be rejected by /predict with 422, so the model must not depend on it
    assert split["text"].str.len().max() <= MAX_CHARS


def test_no_duplicates_inside_split(split):
    assert not split["text"].duplicated().any()


def test_train_and_test_do_not_overlap(train_set, test_set):
    assert set(train_set["text"]).isdisjoint(test_set["text"])


def test_split_ratio_matches_params(train_set, test_set):
    expected = params()["split"]["test_size"]
    assert abs(len(test_set) / (len(train_set) + len(test_set)) - expected) < 0.001


def test_total_size_plausible(train_set, test_set):
    # PTC v2 train articles give ~14.9k sentences; far fewer means a broken parse, far more a different corpus
    assert 12_000 <= len(train_set) + len(test_set) <= 18_000


def test_class_balance_within_bounds(split):
    assert 0.20 <= split["label"].mean() <= 0.45


def test_split_is_stratified(train_set, test_set):
    assert abs(train_set["label"].mean() - test_set["label"].mean()) < 0.01
