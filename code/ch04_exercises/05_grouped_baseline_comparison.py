"""Compare random-spectrum and sample-grouped validation on repeated spectra.

All data are synthetic. Each physical sample has a random fingerprint unrelated
to its class; repeated scans of that sample share the fingerprint. A random
row split can therefore reward sample recognition, while GroupKFold estimates
performance on unseen physical samples. This is a teaching demonstration, not
a benchmark of real spectroscopic instruments.

Run: python 05_grouped_baseline_comparison.py
Dependencies: numpy, scikit-learn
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


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    X, y, groups = make_repeated_spectra()
    splits = {
        "random rows (leakage risk)": (
            StratifiedKFold(n_splits=5, shuffle=True, random_state=7), None
        ),
        "held-out physical samples": (
            StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=7), groups
        ),
    }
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
    print("Metric: mean fold balanced accuracy ± fold SD (chance ≈ 0.50)\n")
    print(f"{'model':<25} {'random rows':>22} {'held-out samples':>24}")
    print("-" * 73)
    results = {}
    for model_name, model in models.items():
        row = []
        for split_name, (cv, split_groups) in splits.items():
            scores = cross_val_score(
                model, X, y, cv=cv, groups=split_groups,
                scoring="balanced_accuracy"
            )
            row.append((scores.mean(), scores.std(ddof=1)))
        results[model_name] = row
        print(
            f"{model_name:<25} "
            f"{row[0][0]:.3f} ± {row[0][1]:.3f}     "
            f"{row[1][0]:.3f} ± {row[1][1]:.3f}"
        )

    # Guard the central teaching point without asserting exact scores.
    if results["RBF-SVM"][0][0] < results["RBF-SVM"][1][0] + 0.15:
        print("\nNote: this run showed a smaller split gap than expected; inspect")
        print("the fold assignments and repeat the demonstration with the class.")
    else:
        print("\nInterpretation: the random split lets related scans cross folds;")
        print("the grouped split tests new samples and returns toward chance.")
    print("The null data contain no class-related chemical signal by design.")


if __name__ == "__main__":
    main()
