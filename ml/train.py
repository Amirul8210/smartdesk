"""Compare two classifiers with cross-validation: python -m ml.train"""
import csv
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import make_pipeline


def build_model(kind: str):
    classifier = (LogisticRegression(max_iter=1000, C=5, class_weight="balanced")
                  if kind == "logistic" else MultinomialNB())
    return make_pipeline(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True), classifier)


def find_near_duplicates(texts: list[str], threshold: float = 0.75) -> list[tuple[int, int, float]]:
    """Return (i, j, similarity) pairs whose TF-IDF cosine similarity meets `threshold`."""
    matrix = TfidfVectorizer(stop_words="english").fit_transform(texts)
    sims = cosine_similarity(matrix)
    pairs = []
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            if sims[i, j] >= threshold:
                pairs.append((i, j, round(float(sims[i, j]), 3)))
    return pairs


def main():
    with open(Path(__file__).with_name("tickets.csv"), newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    texts = [r["text"] for r in rows]
    exact_dups = len(texts) - len(set(t.strip().lower() for t in texts))
    near_dups = find_near_duplicates(texts)
    print(f"Dataset: {len(rows)} tickets | exact duplicates: {exact_dups} | near-duplicates (>=0.75): {len(near_dups)}")
    for i, j, score in near_dups[:5]:
        print(f"  [{score}] {texts[i]!r} <-> {texts[j]!r}")
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    for label in ("category", "priority"):
        for kind in ("logistic", "naive_bayes"):
            scores = cross_val_score(build_model(kind), texts, [r[label] for r in rows],
                                     cv=folds, scoring="f1_macro")
            print(f"{label:9} {kind:12} macro F1 = {scores.mean():.2f} (+/- {scores.std():.2f})")


if __name__ == "__main__":
    main()
