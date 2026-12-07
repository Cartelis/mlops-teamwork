"""The one model definition shared by hpo.py and train.py: TF-IDF features + logistic regression."""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline


def build(C, ngram_max, max_features, min_df, random_state):
    return Pipeline([
        ("tfidf", TfidfVectorizer(lowercase=True, ngram_range=(1, ngram_max), max_features=max_features, min_df=min_df, sublinear_tf=True)),
        # balanced: propaganda is ~31 % of sentences, so errors on it cost more
        ("clf", LogisticRegression(C=C, class_weight="balanced", max_iter=2000, random_state=random_state)),
    ])
