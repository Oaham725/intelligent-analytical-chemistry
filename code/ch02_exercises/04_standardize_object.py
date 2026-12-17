"""Standardize the simulated instrument tables into one batch-friendly data object."""
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import csv

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUTPUT = DATA / "standardized_spectra.csv"

X_FACTORS = {"cm-1": 1.0, "cm^-1": 1.0, "m-1": 0.01, "m^-1": 0.01}
Y_FACTORS = {"counts": 1.0, "kcounts": 1000.0}
REQUIRED = [
    "record_id", "sample_id", "batch_id", "group_id", "instrument_id",
    "technique", "x_axis", "x_unit", "y_axis", "y_unit",
    "excitation_wavelength_nm", "integration_time_s", "calibration_id",
    "calibration_date", "intensity_uncertainty", "data_origin",
    "source_file", "processing_version", "label",
]
META_COLUMNS = REQUIRED


def read_csv(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def normalize_id(value):
    return "".join(character for character in value.strip().upper() if character.isalnum())


def normalize_unit(value):
    return value.strip().lower().replace("^", "")


def normalize_date(value):
    text = value.strip()
    for pattern in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, pattern).date().isoformat()
        except ValueError:
            continue
    return "unknown"


def normalize_label(value):
    text = value.strip().upper()
    return text if text.startswith("CLASS_") else "class_" + text


def x_factor(unit):
    return X_FACTORS[normalize_unit(unit)]


def y_factor(unit):
    return Y_FACTORS[normalize_unit(unit)]


def print_table(headers, rows):
    widths = [len(str(item)) for item in headers]
    for row in rows:
        for index, item in enumerate(row):
            widths[index] = max(widths[index], len(str(item)))
    line = " | ".join(str(item).ljust(widths[index]) for index, item in enumerate(headers))
    print(line)
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(" | ".join(str(item).ljust(widths[index]) for index, item in enumerate(row)))


def signal_columns(rows):
    if "shift" in rows[0]:
        return "shift", "shift_unit", "intensity", "intensity_unit"
    return "x_value", "x_unit", "y_value", "y_unit"


def load_signal_file(path, samples, instruments):
    rows = read_csv(path)
    x_col, x_unit_col, y_col, y_unit_col = signal_columns(rows)
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["file"]].append(row)

    records = []
    for file_name in sorted(grouped):
        file_rows = grouped[file_name]
        first = file_rows[0]
        raw_sample = first["sample"]
        raw_instrument = first["instrument"]
        sample_id = raw_sample.strip().upper()
        instrument_id = normalize_id(raw_instrument)
        if sample_id not in samples:
            raise SystemExit(f"sample not found in sample table: {raw_sample}")
        if instrument_id not in instruments:
            raise SystemExit(f"instrument not found in metadata table: {raw_instrument}")
        sample_info = samples[sample_id]
        instrument_info = instruments[instrument_id]

        x_unit = first[x_unit_col]
        y_unit = first[y_unit_col]
        factor_x = x_factor(x_unit)
        factor_y = y_factor(y_unit)
        points = sorted(
            (float(row[x_col]) * factor_x, float(row[y_col]) * factor_y)
            for row in file_rows
        )
        if len({x for x, _ in points}) != len(points):
            raise SystemExit(f"duplicate coordinates in {file_name}")

        record_id = f"{instrument_id}-{sample_id}-R{first['run']}"
        records.append({
            "record_id": record_id,
            "sample_id": sample_id,
            "batch_id": sample_info["batch"],
            "group_id": sample_id,
            "instrument_id": instrument_id,
            "technique": instrument_info["technique"],
            "x_axis": "Raman shift",
            "x_unit": "cm^-1",
            "y_axis": "Intensity",
            "y_unit": "counts",
            "excitation_wavelength_nm": instrument_info["laser_nm"],
            "integration_time_s": instrument_info["integration_s"],
            "calibration_id": instrument_info["calibration_id"],
            "calibration_date": normalize_date(instrument_info["calibration_date"]),
            "intensity_uncertainty": float(instrument_info["uncertainty_value"]) * y_factor(instrument_info["uncertainty_unit"]),
            "data_origin": first.get("data_origin", "unknown"),
            "source_file": file_name,
            "processing_version": "standardize-v1",
            "label": normalize_label(sample_info["label"]),
            "_x": [x for x, _ in points],
            "_y": [y for _, y in points],
            "_raw": {
                "file": file_name,
                "x_unit": x_unit,
                "y_unit": y_unit,
                "x_range": f"{points[0][0]:g}-{points[-1][0]:g}",
                "raw_x_range": f"{float(file_rows[0][x_col]):g}-{float(file_rows[-1][x_col]):g}",
                "raw_date": instrument_info["calibration_date"],
            },
        })
    return records, rows


def main():
    samples = {row["sample"].strip().upper(): row for row in read_csv(DATA / "sample_table.csv")}
    instruments = {normalize_id(row["instrument"]): row for row in read_csv(DATA / "instrument_metadata.csv")}

    signal_files = [DATA / "instrument_A_raw.csv", DATA / "instrument_B_raw.csv"]
    records = []
    raw_signal_rows = 0
    raw_headers = {}
    for path in signal_files:
        loaded, rows = load_signal_file(path, samples, instruments)
        records.extend(loaded)
        raw_signal_rows += len(rows)
        raw_headers[path.name] = rows[0].keys()
    records.sort(key=lambda item: item["record_id"])

    grid = records[0]["_x"]
    grid_ok = all(item["_x"] == grid for item in records)
    if not grid_ok:
        print("Coordinate grids still differ after unit conversion.")
        print("Interpolation to a common grid is a separate step (see 2.1.5) and must be recorded.")
        raise SystemExit(1)

    signal_names = [f"I_{x:g}" for x in grid]
    rows_out = []
    for item in records:
        row = {field: item[field] for field in META_COLUMNS}
        row.update({name: value for name, value in zip(signal_names, item["_y"])})
        rows_out.append(row)

    with OUTPUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=META_COLUMNS + signal_names)
        writer.writeheader()
        writer.writerows(rows_out)

    print("== raw tables ==")
    print(f"signal rows: {raw_signal_rows} | records: {len(records)} | instruments: {len({r['instrument_id'] for r in records})} | samples: {len({r['sample_id'] for r in records})}")
    for name, headers in raw_headers.items():
        print(f"{name}: {', '.join(headers)}")
    print("normalized metadata columns: " + ", ".join(META_COLUMNS))
    print(f"normalized signal columns: {signal_names[0]} ... {signal_names[-1]} ({len(signal_names)} points)")

    print("\n== before -> after by record ==")
    table_rows = []
    for item in records:
        raw = item["_raw"]
        table_rows.append([
            raw["file"],
            item["record_id"],
            item["sample_id"],
            f"{raw['x_unit']} -> {item['x_unit']}",
            f"{raw['y_unit']} -> {item['y_unit']}",
            f"{raw['raw_x_range']} -> {raw['x_range']}",
            f"{raw['raw_date']} -> {item['calibration_date']}",
        ])
    print_table(
        ["raw file", "record_id", "sample_id", "x unit", "y unit", "x range", "calibration date"],
        table_rows,
    )
    print(f"\nlayout: long ({raw_signal_rows} signal rows) -> wide ({len(rows_out)} rows x {len(META_COLUMNS) + len(signal_names)} columns)")

    unique_ids = len({item["record_id"] for item in records})
    missing = []
    for item in records:
        for field in REQUIRED:
            value = item[field]
            if value is None or str(value).strip() == "" or str(value).lower() == "unknown":
                missing.append(f"{item['record_id']}:{field}")

    checks = [
        ("record count >= 6", len(records) >= 6),
        ("instrument count >= 2", len({item["instrument_id"] for item in records}) >= 2),
        ("unique record_id", unique_ids == len(records)),
        ("required metadata complete", not missing),
        ("common coordinate grid", grid_ok),
    ]
    print("\n== checks ==")
    for label, passed in checks:
        print(f"{label}: {'PASS' if passed else 'FAIL'}")
    if missing:
        print("missing fields: " + ", ".join(missing[:10]))
    print(f"unique record_id count: {unique_ids}/{len(records)}")
    print(f"coordinate grid: {len(grid)} points, {grid[0]:g}..{grid[-1]:g} {records[0]['x_unit']}, step {grid[1] - grid[0]:g}")
    print(f"wrote {OUTPUT.relative_to(HERE.parent.parent).as_posix()}")
    if not all(passed for _, passed in checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
