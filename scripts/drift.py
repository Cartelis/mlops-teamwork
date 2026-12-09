import argparse
import json
import re
import sys
import tarfile
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from common import ROOT, params  # noqa: E402
from prepare import RAW  # noqa: E402

DEV_ARTICLE = re.compile(r"datasets/dev-articles/article\d+\.txt$")
PSI_THRESHOLD = 0.25
FEATURES = ["n_chars", "n_words", "avg_word_len", "upper_ratio", "exclam_count",
            "question_count", "quote_count", "propaganda_probability"]
OUT = ROOT / "docs/drift"


def population_stability_index(expected, actual, buckets=10):
    """PSI with buckets on the reference range (copied from FD evidently_report.py)."""
    breakpoints = np.linspace(expected.min(), expected.max(), buckets + 1)
    breakpoints[0], breakpoints[-1] = -np.inf, np.inf
    expected_counts = pd.cut(expected, breakpoints, duplicates="drop").value_counts(normalize=True).sort_index()
    actual_counts = pd.cut(actual, breakpoints, duplicates="drop").value_counts(normalize=True).sort_index()
    psi = 0.0
    for bucket in expected_counts.index:
        e = max(float(expected_counts.get(bucket, 0.0)), 1e-6)
        a = max(float(actual_counts.get(bucket, 0.0)), 1e-6)
        psi += (a - e) * np.log(a / e)
    return float(psi)


def dev_sentences(min_words):
    """Lines of the 75 unlabelled dev articles, filtered like prepare.py."""
    rows = []
    with tarfile.open(ROOT / RAW) as archive:
        for member in archive.getmembers():
            if DEV_ARTICLE.search(member.name) and member.isfile():
                text = archive.extractfile(member).read().decode("utf-8")
                rows += [line.strip() for line in text.split("\n") if len(line.split()) >= min_words]
    return pd.Series(sorted(set(rows)), name="text")


def shifted_sentences(reference):
    """Synthetic drift: shouting, exclamation-heavy versions of reference sentences."""
    sample = reference.sample(n=min(1000, len(reference)), random_state=0)
    return (sample.str.upper() + " !!!").reset_index(drop=True)


def descriptors(texts, model):
    words = texts.str.split()
    letters = texts.str.count(r"[A-Za-z]").clip(lower=1)
    return pd.DataFrame({
        "n_chars": texts.str.len(),
        "n_words": words.str.len(),
        "avg_word_len": texts.str.replace(r"\s+", "", regex=True).str.len() / words.str.len().clip(lower=1),
        "upper_ratio": texts.str.count(r"[A-Z]") / letters,
        "exclam_count": texts.str.count("!"),
        "question_count": texts.str.count(r"\?"),
        "quote_count": texts.str.count("[\"“”]"),
        "propaganda_probability": model.predict_proba(texts.tolist())[:, 1],
    }).astype(float)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--current", choices=["dev", "shifted"], default="dev")
    parser.add_argument("--model", default=str(ROOT / "models/model.pkl"))
    args = parser.parse_args()

    model = joblib.load(args.model)
    reference_texts = pd.read_csv(ROOT / "data/processed/test.csv")["text"].astype(str)
    current_texts = (dev_sentences(params()["prepare"]["min_words"]) if args.current == "dev"
                     else shifted_sentences(reference_texts))
    reference = descriptors(reference_texts, model)
    current = descriptors(current_texts, model)

    from evidently import Report
    from evidently.presets import DataDriftPreset

    OUT.mkdir(parents=True, exist_ok=True)
    snapshot = Report([DataDriftPreset()]).run(current_data=current[FEATURES], reference_data=reference[FEATURES])
    snapshot.save_html(str(OUT / f"drift-report-{args.current}.html"))
    snapshot.save_json(str(OUT / f"drift-report-{args.current}.json"))

    psi = {f: round(population_stability_index(reference[f], current[f]), 4) for f in FEATURES}
    drifted = [f for f, value in psi.items() if value > PSI_THRESHOLD]
    summary = {
        "current": args.current,
        "drift_detected": bool(drifted),
        "drifted_features": drifted,
        "psi": psi,
        "psi_threshold": PSI_THRESHOLD,
        "reference_rows": len(reference),
        "current_rows": len(current),
        "propaganda_share": {"reference": round(float((reference["propaganda_probability"] >= 0.5).mean()), 4),
                             "current": round(float((current["propaganda_probability"] >= 0.5).mean()), 4)},
        "evidently_html": f"docs/drift/drift-report-{args.current}.html",
    }
    (OUT / f"drift-{args.current}.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()