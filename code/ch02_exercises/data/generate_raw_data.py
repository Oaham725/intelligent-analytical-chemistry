"""Generate the synthetic teaching tables used by the chapter 2 data-object demo."""
from pathlib import Path
import csv
import math
import random

OUT = Path(__file__).resolve().parent
SEED = 20261217
X_CM = [400 + 35 * index for index in range(41)]

SAMPLES = [
    {"sample": "S01", "batch": "B01", "label": "A"},
    {"sample": "S02", "batch": "B01", "label": "B"},
    {"sample": "S03", "batch": "B01", "label": "A"},
    {"sample": "S04", "batch": "B02", "label": "B"},
    {"sample": "S05", "batch": "B02", "label": "A"},
    {"sample": "S06", "batch": "B02", "label": "B"},
]

INSTRUMENTS = [
    {
        "instrument": "Inst-A",
        "technique": "Raman",
        "laser_nm": 785,
        "integration_s": 1.0,
        "calibration_id": "CAL-A-01",
        "calibration_date": "2026-11-02",
        "uncertainty_unit": "counts",
        "uncertainty_value": 12,
        "x_unit": "cm-1",
        "y_unit": "counts",
        "x_factor": 1.0,
        "y_factor": 1.0,
        "noise_sd": 12.0,
        "sample_transform": str.upper,
        "file_prefix": "A",
        "x_name": "x_value",
        "x_unit_name": "x_unit",
        "y_name": "y_value",
        "y_unit_name": "y_unit",
    },
    {
        "instrument": "Inst-B",
        "technique": "Raman",
        "laser_nm": 785,
        "integration_s": 1.0,
        "calibration_id": "CAL-B-02",
        "calibration_date": "2026/11/03",
        "uncertainty_unit": "kcounts",
        "uncertainty_value": 0.015,
        "x_unit": "m-1",
        "y_unit": "kcounts",
        "x_factor": 100.0,
        "y_factor": 0.001,
        "noise_sd": 15.0,
        "sample_transform": str.lower,
        "file_prefix": "B",
        "x_name": "shift",
        "x_unit_name": "shift_unit",
        "y_name": "intensity",
        "y_unit_name": "intensity_unit",
    },
]

PEAKS = {
    "A": [(800, 1.0, 45), (1200, 0.5, 70)],
    "B": [(900, 1.0, 50), (1300, 0.45, 65)],
}


def spectrum(label, sample_factor, noise_sd, rng):
    """Return a synthetic spectrum in counts at 400..1800 cm-1."""
    values = []
    for x in X_CM:
        baseline = 0.06 + 0.00003 * (x - 400)
        signal = baseline
        for center, height, width in PEAKS[label]:
            signal += height * math.exp(-0.5 * ((x - center) / width) ** 2)
        counts = 3000 * sample_factor * signal + rng.gauss(0, noise_sd)
        values.append(counts)
    return values


def write_csv(name, header, rows):
    path = OUT / name
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {path.name}: {len(rows)} rows, {len(header)} columns")


def main():
    rng = random.Random(SEED)
    sample_factors = {item["sample"]: 0.9 + 0.2 * rng.random() for item in SAMPLES}

    write_csv(
        "sample_table.csv",
        ["sample", "batch", "label"],
        SAMPLES,
    )

    metadata_rows = [
        {key: item[key] for key in (
            "instrument", "technique", "laser_nm", "integration_s",
            "calibration_id", "calibration_date", "uncertainty_unit", "uncertainty_value",
        )}
        for item in INSTRUMENTS
    ]
    write_csv(
        "instrument_metadata.csv",
        list(metadata_rows[0].keys()),
        metadata_rows,
    )

    for instrument in INSTRUMENTS:
        header = [
            "file", "sample", "instrument", "run",
            instrument["x_name"], instrument["x_unit_name"],
            instrument["y_name"], instrument["y_unit_name"],
            "data_origin",
        ]
        rows = []
        for sample in SAMPLES:
            sample_name = sample["sample"]
            file_name = f"{instrument['file_prefix']}_{sample_name}_R1.txt"
            counts = spectrum(sample["label"], sample_factors[sample_name], instrument["noise_sd"], rng)
            for x_cm, value in zip(X_CM, counts):
                row = {
                    "file": file_name,
                    "sample": instrument["sample_transform"](sample_name),
                    "instrument": instrument["instrument"],
                    "run": 1,
                    instrument["x_name"]: int(x_cm * instrument["x_factor"]),
                    instrument["x_unit_name"]: instrument["x_unit"],
                    instrument["y_name"]: round(value * instrument["y_factor"], 5),
                    instrument["y_unit_name"]: instrument["y_unit"],
                    "data_origin": "synthetic_teaching",
                }
                rows.append(row)
        write_csv(
            "instrument_A_raw.csv" if instrument["instrument"] == "Inst-A" else "instrument_B_raw.csv",
            header,
            rows,
        )


if __name__ == "__main__":
    main()
