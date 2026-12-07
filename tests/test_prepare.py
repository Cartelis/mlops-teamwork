"""prepare.py on a tiny fake PTC archive in a temp dir, so CI needs no download and the repo is untouched."""
import io
import tarfile

import pandas as pd

import prepare

ARTICLES = {
    "1": "They are traitors and liars!\nThe meeting starts at noon today.\n\nShort one\n",
    "2": "The meeting starts at noon today.\nOur glorious nation will never surrender.\nRain is expected on Monday morning.\n",
}
# article, start, end — character offsets as in train-task1-SI.labels
SPANS = "1\t9\t27\n2\t34\t75\n"


def add(archive, name, text):
    data = text.encode("utf-8")
    info = tarfile.TarInfo(name)
    info.size = len(data)
    archive.addfile(info, io.BytesIO(data))


def fake_archive(path):
    with tarfile.open(path, "w:gz") as archive:
        for article, text in ARTICLES.items():
            add(archive, f"datasets/train-articles/article{article}.txt", text)
        add(archive, "datasets/train-task1-SI.labels", SPANS)


def test_sentence_labels_and_cleaning():
    data = prepare.build(ARTICLES, {"1": [(9, 27)], "2": [(34, 75)]}, min_words=3)
    labels = dict(zip(data["text"], data["label"]))

    assert labels["They are traitors and liars!"] == 1
    assert labels["Our glorious nation will never surrender."] == 1
    assert labels["Rain is expected on Monday morning."] == 0
    assert "Short one" not in labels  # fewer than min_words
    assert "" not in labels  # empty lines dropped
    assert list(data["text"]).count("The meeting starts at noon today.") == 1  # deduplicated


def test_main_writes_disjoint_stratified_split(tmp_path, monkeypatch):
    (tmp_path / "data/raw").mkdir(parents=True)
    fake_archive(tmp_path / prepare.RAW)
    monkeypatch.setattr(prepare, "ROOT", tmp_path)
    monkeypatch.setattr(prepare, "params", lambda: {
        "prepare": {"min_words": 3},
        "split": {"test_size": 0.5, "random_state": 42},
    })
    prepare.main()

    train = pd.read_csv(tmp_path / "data/processed/train.csv")
    test = pd.read_csv(tmp_path / "data/processed/test.csv")

    assert list(train.columns) == ["text", "label"]
    assert len(train) + len(test) == 4
    assert set(train["text"]).isdisjoint(test["text"])
    assert set(train["label"]) == set(test["label"]) == {0, 1}
