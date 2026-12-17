"""Train a minimal nearest-centroid baseline on the standardized teaching table."""
from collections import Counter
from pathlib import Path
import csv
import math

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
INPUT = DATA / "standardized_spectra.csv"
REQUIRED = ["record_id", "sample_id", "group_id", "label", "instrument_id"]


def read_csv(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def feature_columns(rows):
    names = [name for name in rows[0] if name.startswith("I_")]
    return sorted(names, key=lambda name: float(name[2:]))


def vector(row, columns):
    return [float(row[name]) for name in columns]


def centroid(rows, columns):
    return [sum(values) / len(values) for values in zip(*(vector(row, columns) for row in rows))]


def predict(row, columns, centroids):
    values = vector(row, columns)
    best_label = None
    best_distance = math.inf
    for label, center in centroids.items():
        distance = math.sqrt(sum((value - mean) ** 2 for value, mean in zip(values, center)))
        if distance < best_distance:
            best_label, best_distance = label, distance
    return best_label, best_distance


def accuracy(rows, columns, centroids):
    correct = sum(predict(row, columns, centroids)[0] == row["label"] for row in rows)
    return correct, len(rows)


def print_table(headers, rows):
    widths = [len(str(item)) for item in headers]
    for row in rows:
        for index, item in enumerate(row):
            widths[index] = max(widths[index], len(str(item)))
    print(" | ".join(str(item).ljust(widths[index]) for index, item in enumerate(headers)))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(" | ".join(str(item).ljust(widths[index]) for index, item in enumerate(row)))


def main():
    if not INPUT.exists():
        print(f"{INPUT.name} not found. Run 04_standardize_object.py first.")
        raise SystemExit(1)

    rows = read_csv(INPUT)
    missing = [name for name in REQUIRED if name not in rows[0]]
    if missing:
        print("missing required columns: " + ", ".join(missing))
        raise SystemExit(1)

    columns = feature_columns(rows)
    if not columns:
        print("no I_ signal columns found")
        raise SystemExit(1)

    groups = sorted({row["group_id"] for row in rows})
    test_count = max(1, len(groups) // 3)
    test_groups = set(groups[-test_count:])
    train = [row for row in rows if row["group_id"] not in test_groups]
    test = [row for row in rows if row["group_id"] in test_groups]
    train_groups = sorted({row["group_id"] for row in train})
    test_groups_sorted = sorted({row["group_id"] for row in test})
    overlap = sorted(set(train_groups) & set(test_groups_sorted))

    labels = sorted({row["label"] for row in train})
    centroids = {
        label: centroid([row for row in train if row["label"] == label], columns)
        for label in labels
    }

    print(f"input: {INPUT.relative_to(HERE.parent.parent).as_posix()}")
    print("== standardized object ==")
    print(f"records: {len(rows)} | groups: {len(groups)} | instruments: {len({row['instrument_id'] for row in rows})} | features: {len(columns)}")
    print("\n== group split by sample ==")
    print(f"train groups ({len(train_groups)}): {', '.join(train_groups)}")
    print(f"test groups ({len(test_groups_sorted)}): {', '.join(test_groups_sorted)}")
    print(f"train records: {len(train)} | test records: {len(test)}")
    print(f"group overlap: {len(overlap)} ({'PASS' if not overlap else 'FAIL'})")

    train_correct, train_total = accuracy(train, columns, centroids)
    test_correct, test_total = accuracy(test, columns, centroids)
    print("\n== nearest-centroid baseline ==")
    print(f"train accuracy: {train_correct / train_total:.3f} ({train_correct}/{train_total})")
    print(f"test accuracy:  {test_correct / test_total:.3f} ({test_correct}/{test_total})")

    confusion = Counter((row["label"], predict(row, columns, centroids)[0]) for row in test)
    table_rows = []
    for true_label in labels:
        table_rows.append([true_label] + [confusion[(true_label, pred_label)] for pred_label in labels])
    print("\n== test confusion matrix ==")
    print_table(["true \\ pred"] + labels, table_rows)

    prediction_rows = []
    for row in test:
        pred_label, distance = predict(row, columns, centroids)
        prediction_rows.append([row["record_id"], row["sample_id"], row["instrument_id"], row["label"], pred_label, f"{distance:.2f}"])
    print("\n== test predictions ==")
    print_table(["record_id", "sample_id", "instrument_id", "true", "pred", "distance"], prediction_rows)

    print("\nOnly", test_total, "test records were used; this checks that the object can enter a training pipeline, not which algorithm is best.")
    if overlap:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
