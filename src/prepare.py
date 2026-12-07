"""Stage 1: PTC articles + propaganda spans -> sentence-level 0/1 dataset, stratified split.

A line of a PTC article is (almost always) one sentence. A sentence gets label 1 when at
least one annotated propaganda span overlaps it, otherwise 0. Only `train-articles` have
gold spans, so we build both our train and test sets from them.
"""
import re
import tarfile

import pandas as pd
from sklearn.model_selection import train_test_split

from common import ROOT, params

RAW = "data/raw/datasets-v2.tgz"
SPANS = "datasets/train-task1-SI.labels"
ARTICLE = re.compile(r"datasets/train-articles/article(\d+)\.txt$")


def read_corpus(path):
    """Return ({article_id: text}, {article_id: [(start, end), ...]}) straight from the archive."""
    articles, spans = {}, {}
    with tarfile.open(path) as archive:
        for member in archive.getmembers():
            match = ARTICLE.search(member.name)
            if match and member.isfile():
                articles[match.group(1)] = archive.extractfile(member).read().decode("utf-8")
        for line in archive.extractfile(SPANS).read().decode("utf-8").splitlines():
            article, start, end = line.split("\t")
            spans.setdefault(article, []).append((int(start), int(end)))
    return articles, spans


def sentences(text, spans):
    """Yield (sentence, label); offsets in the labels file count characters incl. newlines."""
    offset = 0
    for line in text.split("\n"):
        start, end = offset, offset + len(line)
        offset = end + 1
        yield line.strip(), int(any(s < end and e > start for s, e in spans))


def build(articles, spans, min_words):
    rows = [
        {"text": sentence, "label": label}
        for article, text in sorted(articles.items())
        for sentence, label in sentences(text, spans.get(article, []))
        if len(sentence.split()) >= min_words
    ]
    data = pd.DataFrame(rows)
    # The same sentence can appear in several articles (quotes, boilerplate). Keep it once,
    # labelled 1 if it was propaganda anywhere, so it cannot land in both train and test.
    return data.groupby("text", as_index=False, sort=True)["label"].max()


def main():
    cfg = params()
    articles, spans = read_corpus(ROOT / RAW)
    data = build(articles, spans, cfg["prepare"]["min_words"])
    train, test = train_test_split(data, stratify=data["label"], **cfg["split"])
    output = ROOT / "data/processed"
    output.mkdir(parents=True, exist_ok=True)
    train.to_csv(output / "train.csv", index=False)
    test.to_csv(output / "test.csv", index=False)
    print(
        f"prepare: {len(articles)} articles -> {len(data)} sentences "
        f"({data['label'].mean():.1%} propaganda); {len(train)} train / {len(test)} test; "
        f"seed={cfg['split']['random_state']}"
    )


if __name__ == "__main__":
    main()
