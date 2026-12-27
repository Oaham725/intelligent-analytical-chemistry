"""Compare random-spectrum and sample-grouped validation on repeated spectra.

All data are synthetic. Each physical sample has a random fingerprint unrelated
to its class; repeated scans of that sample share the fingerprint. A random
row split can therefore reward sample recognition, while GroupKFold estimates
performance on unseen physical samples. This is a teaching demonstration, not
a benchmark of real spectroscopic instruments.

Run: python 05_grouped_baseline_comparison.py
Dependencies: Python >=3.10, numpy >=1.21, scikit-learn >=1.0.
StratifiedGroupKFold was introduced in scikit-learn 1.0. Reference run:
Python 3.10.1, numpy 2.2.6, scikit-learn 1.7.2. Install dependencies with:
python -m pip install "numpy>=1.21" "scikit-learn>=1.0"
"""

import numpy as np
import sys
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import (
    StratifiedGroupKFold,
    StratifiedKFold,
    cross_val_score,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn import __version__ as sklearn_version


def make_repeated_spectra(seed: int = 2026):
    rng = np.random.default_rng(seed)
    n_samples, repeats, n_wavelengths = 300, 3, 80
    # Labels are independent of the sample fingerprints: there is deliberately
    # no transferable chemical signal in this null example.
    labels = np.tile([0, 1], n_samples // 2)
    rng.shuffle(labels)
    fingerprints = rng.normal(size=(n_samples, n_wavelengths))
    spectra = np.repeat(fingerprints, repeats, axis=0)
    spectra += rng.normal(scale=0.035, size=spectra.shape)
    y = np.repeat(labels, repeats)
    groups = np.repeat(np.arange(n_samples), repeats)
    return spectra, y, groups


def validate_demo_results(results):
    """Acceptance bounds apply only to this fixed-seed synthetic null example."""
    random_score = results["RBF-SVM"][0][0]
    grouped_score = results["RBF-SVM"][1][0]
    if not (random_score >= 0.90 and 0.35 <= grouped_score <= 0.65
            and random_score - grouped_score >= 0.25):
        raise RuntimeError(
            "Synthetic teaching check failed: expected RBF-SVM random >=0.90, "
            "grouped in [0.35, 0.65], and gap >=0.25. Inspect versions, seeds, "
            "data generation and fold assignments; do not report a PASS."
        )
    if any(abs(mean - 0.50) > 0.02
           for mean, _ in results["majority baseline"]):
        raise RuntimeError("Majority baseline is unexpectedly far from chance.")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    X, y, groups = make_repeated_spectra()
    random_folds = list(StratifiedKFold(
        n_splits=5, shuffle=True, random_state=7
    ).split(X, y))
    grouped_folds = list(StratifiedGroupKFold(
        n_splits=5, shuffle=True, random_state=7
    ).split(X, y, groups))
    for train, test in grouped_folds:
        if np.intersect1d(groups[train], groups[test]).size:
            raise RuntimeError("Physical sample IDs cross a grouped fold.")
    if not all(np.intersect1d(groups[train], groups[test]).size
               for train, test in random_folds):
        raise RuntimeError("Random folds did not reproduce the intended overlap.")
    # Reuse identical precomputed folds across every baseline/model.
    splits = {"random rows": random_folds, "held-out samples": grouped_folds}
    models = {
        "majority baseline": DummyClassifier(strategy="most_frequent"),
        "logistic regression": make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=2000, random_state=7)
        ),
        "RBF-SVM": make_pipeline(
            StandardScaler(), SVC(kernel="rbf", C=10.0, gamma="scale")
        ),
    }

    print("Synthetic null data: 300 independent samples × 3 repeated scans")
    print(f"Versions: numpy {np.__version__}, scikit-learn {sklearn_version}")
    print("Metric: mean fold balanced accuracy ± fold SD (chance ≈ 0.50)\n")
    print(f"{'model':<25} {'random rows':>22} {'held-out samples':>24}")
    print("-" * 73)
    results = {}
    for model_name, model in models.items():
        row = []
        for cv in splits.values():
            scores = cross_val_score(
                model, X, y, cv=cv,
                scoring="balanced_accuracy"
            )
            row.append((scores.mean(), scores.std(ddof=1)))
        results[model_name] = row
        print(
            f"{model_name:<25} "
            f"{row[0][0]:.3f} ± {row[0][1]:.3f}     "
            f"{row[1][0]:.3f} ± {row[1][1]:.3f}"
        )

    validate_demo_results(results)
    print("\nPASS: all grouped folds have disjoint sample IDs; the fixed-seed")
    print("null example meets the documented baseline and split-gap bounds.")
    print("Interpretation: random rows reward sample recognition; grouped")
    print("validation tests new samples and returns toward chance.")
    print("The null data contain no class-related chemical signal by design.")


if __name__ == "__main__":
    main()
