"""化学数据审计：多文件坐标核对、重复口径与六层数据对象示例。

运行：
    python code/ch02_exercises/01_data_audit.py

脚本读取 spectra/ 下三份固定随机种子生成的教学合成谱，核对坐标范围、间隔、
升降序、重复坐标和单位；随后输出跨文件能否直接按列拼接的结论，并生成
data_dictionary.example.json（raw / axis / sample_table / variable_table /
history / quality_flag 六层）。已有示例 CSV 只读、不覆盖；仅当文件缺失时按固定种子重建。
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SPECTRA_DIR = HERE / "spectra"
DICTIONARY_PATH = HERE / "data_dictionary.example.json"

FILE_SPECS = [
    {
        "label": "A",
        "file": "spectrum_a_cm-1_ascending.csv",
        "unit": "cm^-1",
    },
    {
        "label": "B",
        "file": "spectrum_b_cm-1_descending.csv",
        "unit": "cm^-1",
    },
    {
        "label": "C",
        "file": "spectrum_c_cm-1_duplicate.csv",
        "unit": "cm^-1",
    },
]


def _write_csv(path: Path, axis: np.ndarray, matrix: np.ndarray) -> None:
    if path.exists():
        return
    frame = pd.DataFrame(matrix, columns=[f"{value:.1f}" for value in axis])
    frame.to_csv(path, mode="x", lineterminator="\n", index=False, float_format="%.6f")


def ensure_example_files() -> None:
    """缺少示例 CSV 时按固定种子重建；已有文件保持只读。"""
    paths = [SPECTRA_DIR / spec["file"] for spec in FILE_SPECS]
    if all(path.exists() for path in paths):
        return

    SPECTRA_DIR.mkdir(parents=True, exist_ok=True)
    axis_a = np.linspace(400.0, 1800.0, 701)
    rng_a = np.random.default_rng(7)
    matrix_a = rng_a.normal(size=(24, axis_a.size))
    matrix_a[3, 120] = np.nan
    matrix_a[8, 300:305] = 65535.0
    _write_csv(paths[0], axis_a, matrix_a)

    # B 与 A 是同一批谱，只是文件按降序排列；直接按列拼接会把两端错位。
    _write_csv(paths[1], axis_a[::-1], matrix_a[:, ::-1])

    # C 使用更细的波数网格，并故意把一个坐标重复、另一个坐标缺失。
    axis_c = np.linspace(400.0, 1900.0, 1501)
    axis_c[1000] = axis_c[999]
    rng_c = np.random.default_rng(17)
    matrix_c = rng_c.normal(size=(24, axis_c.size))
    _write_csv(paths[2], axis_c, matrix_c)


def read_file(spec: dict) -> tuple[np.ndarray, np.ndarray]:
    path = SPECTRA_DIR / spec["file"]
    # 不用 pandas 自动生成的列名读取，因为重复坐标会被自动改写成 1399.0.1；
    # 这里直接解析表头，保留原始坐标与重复项。
    with path.open("r", encoding="utf-8", newline="") as handle:
        header = next(csv.reader(handle))
    axis = np.asarray([float(value) for value in header], dtype=float)
    matrix = pd.read_csv(path, skiprows=1, header=None).to_numpy(dtype=float)
    if matrix.shape[1] != axis.size or axis.size < 2 or not np.isfinite(axis).all():
        raise ValueError(f"{path.name} 的坐标无效或表头与强度列数不一致")
    axis.setflags(write=False)
    matrix.setflags(write=False)
    return axis, matrix


def summarise_axis(axis: np.ndarray, unit: str = "") -> dict:
    """严格单调包含两个方向。坐标是否逐列一致另由 grids_compatible 判断。"""
    axis = np.asarray(axis, dtype=float)
    if axis.ndim != 1 or axis.size == 0 or not np.isfinite(axis).all():
        raise ValueError("请先审计坐标，要求非空、有限的一维数组")
    diffs = np.diff(axis)
    ascending = bool(diffs.size and np.all(diffs > 0))
    descending = bool(diffs.size and np.all(diffs < 0))
    absolute = np.abs(diffs)
    duplicate = int(axis.size - np.unique(axis).size)
    return {
        "n_points": int(axis.size),
        "min": float(axis.min()),
        "max": float(axis.max()),
        "unit": unit,
        "ascending": ascending,
        "descending": descending,
        "monotonic": ascending or descending,
        "duplicate_coordinates": duplicate,
        "step_min": float(absolute.min()) if absolute.size else None,
        "step_max": float(absolute.max()) if absolute.size else None,
        "step_sd": float(np.std(diffs)) if diffs.size else 0.0,
    }


def _order_text(summary: dict) -> str:
    if summary["ascending"]:
        return "ascending"
    if summary["descending"]:
        return "descending"
    return "non-monotonic"


def difference_classes(a: np.ndarray, b: np.ndarray, sa: dict, sb: dict) -> list[str]:
    """返回两份坐标之间可核对的差异类别（英文标签便于检索）。"""
    labels: list[str] = []
    if sa["unit"] != sb["unit"]:
        labels.append("unit")
    if sa["n_points"] != sb["n_points"]:
        labels.append("shape")
    if (sa["min"], sa["max"]) != (sb["min"], sb["max"]):
        labels.append("range")
    if sa["duplicate_coordinates"] != sb["duplicate_coordinates"]:
        labels.append("duplicate_coordinates")
    if not np.array_equal(np.sort(a), np.sort(b)):
        labels.append("coordinate_values")
    elif not np.array_equal(a, b):
        labels.append("order")
    if any(sa[k] != sb[k] for k in ("step_min", "step_max")) or not np.isclose(sa["step_sd"], sb["step_sd"]):
        labels.append("interval")
    return labels


def grids_compatible(a, b, unit_a, unit_b):
    """严格同网格判据，坐标通过后仍须单独检查样品身份与标定。"""
    return bool(unit_a and unit_a == unit_b and a.size >= 2
                and np.isfinite(a).all() and np.array_equal(a, b)
                and summarise_axis(a, unit_a)["monotonic"])


def audit_rows(
    meta: pd.DataFrame, matrix: np.ndarray, axis: np.ndarray
) -> dict:
    if matrix.shape != (len(meta), axis.size) or meta[["sample_id", "replicate"]].isna().any().any():
        raise ValueError("检查样品表、重复编号和光谱矩阵的对应关系")
    summary = summarise_axis(axis)
    scans = meta.drop_duplicates(["sample_id", "replicate"])
    counts = scans.groupby("sample_id").size()
    repeated = counts[counts > 1]
    conflicting = int(
        meta.duplicated(subset=["sample_id", "replicate"], keep=False).sum()
    )
    return {
        "rows": int(len(meta)),
        "independent_samples": int(meta["sample_id"].nunique()),
        "replicate_groups": int(repeated.size),
        "duplicate_measurement_rows": int(repeated.sum()),
        "conflicting_replicate_rows": conflicting,
        "missing_points": int(np.isnan(matrix).sum()),
        "saturated_points": int((matrix >= 65535).sum()),
        "axis_points": summary["n_points"],
        "axis_min": summary["min"],
        "axis_max": summary["max"],
        "axis_monotonic": summary["monotonic"],
        "axis_ascending": summary["ascending"],
        "axis_descending": summary["descending"],
        "axis_step_sd": summary["step_sd"],
    }


def make_sample_table() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "sample_id": [f"S{i // 2:02d}" for i in range(24)],
            "replicate": [i % 2 + 1 for i in range(24)],
            "replicate_type": ["instrument_repeat"] * 24,
            "batch": ["A"] * 12 + ["B"] * 12,
            "instrument_id": ["example_A"] * 24,
        }
    )


def build_data_dictionary(
    path: Path,
    axis: np.ndarray,
    matrix: np.ndarray,
    meta: pd.DataFrame,
    base_report: dict,
) -> dict:
    raw_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
    sample_table = []
    quality_flag = []
    for row_index, row in meta.iterrows():
        missing_columns = np.flatnonzero(np.isnan(matrix[row_index])).astype(int)
        saturated_columns = np.flatnonzero(matrix[row_index] >= 65535).astype(int)
        flags = []
        if missing_columns.size:
            flags.append("missing")
        if saturated_columns.size:
            flags.append("saturated")
        sample_table.append(
            {
                "row_index": int(row_index),
                "sample_id": str(row["sample_id"]),
                "replicate": int(row["replicate"]),
                "replicate_type": str(row["replicate_type"]),
                "batch": str(row["batch"]),
                "instrument_id": str(row["instrument_id"]),
            }
        )
        quality_flag.append(
            {
                "row_index": int(row_index),
                "sample_id": str(row["sample_id"]),
                "replicate": int(row["replicate"]),
                "missing_columns": missing_columns.tolist(),
                "saturated_columns": saturated_columns.tolist(),
                "flags": flags,
            }
        )

    variable_table = [
        {
            "column_index": index,
            "column_name": f"{value:.1f}",
            "wavenumber_cm-1": float(value),
            "unit": "cm^-1",
        }
        for index, value in enumerate(axis)
    ]
    return {
        "raw": {
            "file": "spectra/" + path.name,
            "format": "csv",
            "shape": [int(matrix.shape[0]), int(matrix.shape[1])],
            "dtype": "float64",
            "read_only": True,
            "sha256": raw_sha256,
            "missing_value": "empty cell -> NaN",
            "saturated_value": 65535.0,
        },
        "axis": {
            "name": "Raman shift",
            "unit": "cm^-1",
            "values": [float(value) for value in axis],
        },
        "sample_table": sample_table,
        "variable_table": variable_table,
        "history": [
            {
                "step": "read",
                "file": "spectra/" + path.name,
                "rows": int(matrix.shape[0]),
                "columns": int(matrix.shape[1]),
                "software": "Python / numpy / pandas",
            },
            {
                "step": "audit",
                "checks": [
                    "range",
                    "interval",
                    "order",
                    "duplicate_coordinates",
                    "unit",
                ],
                "missing_points": base_report["missing_points"],
                "saturated_points": base_report["saturated_points"],
            },
        ],
        "quality_flag": quality_flag,
    }


def main() -> None:
    ensure_example_files()
    loaded = []
    for spec in FILE_SPECS:
        axis, matrix = read_file(spec)
        summary = summarise_axis(axis, spec["unit"])
        summary["rows"] = int(matrix.shape[0])
        loaded.append({"spec": spec, "axis": axis, "matrix": matrix, "summary": summary})

    print("=== 文件坐标概览 ===")
    for item in loaded:
        spec = item["spec"]
        summary = item["summary"]
        print(
            f"{spec['label']}: {summary['rows']} x {summary['n_points']} | "
            f"range {summary['min']:g}-{summary['max']:g} {spec['unit']} | "
            f"order {_order_text(summary)} | "
            f"duplicate_coordinates {summary['duplicate_coordinates']} | "
            f"step_min {summary['step_min']:g} step_max {summary['step_max']:g} | "
            f"step_sd {summary['step_sd']:g}"
        )

    print("\n=== 跨文件坐标审计 ===")
    observed: set[str] = set()
    compatible = True
    for i in range(len(loaded)):
        for j in range(i + 1, len(loaded)):
            a = loaded[i]
            b = loaded[j]
            labels = difference_classes(a["axis"], b["axis"], a["summary"], b["summary"])
            ok = grids_compatible(a["axis"], b["axis"], a["summary"]["unit"], b["summary"]["unit"])
            compatible &= ok
            observed.update(labels)
            a_label = a["spec"]["label"]
            b_label = b["spec"]["label"]
            print(f"{a_label} vs {b_label}: {', '.join(labels) if labels else 'none'} | same_grid={ok}")
            if "unit" in labels:
                print("  -> 先核实物理量和单位，不能仅凭数值相同匹配列。")
            if "order" in labels and "unit" not in labels:
                print(
                    f"  -> {a_label} 与 {b_label} 坐标集合相同但列顺序不同；"
                    "直接按列拼接会把同一物理位置错配，必须先按坐标排序并重排列。"
                )
            if "shape" in labels or "range" in labels or "duplicate_coordinates" in labels:
                print(
                    f"  -> {a_label} 与 {b_label} 不在同一网格上，"
                    "直接按列拼接不可行；先查重复列的来源，再考虑共同区间内的重采样，保留原始坐标。"
                )
    print(f"observed_difference_classes: {sorted(observed)}")
    print(f"direct_column_concatenation: {compatible} (grid check only)")
    print("按列号对齐后沿样品方向追加，仍需核对身份。A、B 是同一批扫描的两种导出，不能重复计数。")

    base = loaded[0]
    meta = make_sample_table()
    report = audit_rows(meta, base["matrix"], base["axis"])
    print("\n=== 原始文件 A 的逐行审计 ===")
    for key, value in report.items():
        print(f"{key:32s}: {value}")
    print(
        f"重复测量: {report['replicate_groups']} 组（{report['duplicate_measurement_rows']} 行）；"
        f"同一 sample_id+replicate 冲突: {report['conflicting_replicate_rows']} 行"
    )

    dictionary = build_data_dictionary(
        SPECTRA_DIR / base["spec"]["file"],
        base["axis"],
        base["matrix"],
        meta,
        report,
    )
    assert len(dictionary["sample_table"]) == base["matrix"].shape[0] == 24
    assert len(dictionary["variable_table"]) == base["matrix"].shape[1] == 701
    assert len(dictionary["axis"]["values"]) == base["matrix"].shape[1]
    DICTIONARY_PATH.write_text(
        json.dumps(dictionary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"\n已写出六层数据对象示例: {DICTIONARY_PATH.relative_to(HERE)}")
    print(
        "sample_table rows =",
        len(dictionary["sample_table"]),
        "| variable_table rows =",
        len(dictionary["variable_table"]),
    )


if __name__ == "__main__":
    main()
