"""练习 2：预处理管线比较与 SG 窗口偏差分析。

A. 四条管线在同一分组 CV 下的 RMSEP。
B. 固定其他步骤，改变 SG 窗口：观察峰高保留率与 RMSEP 的偏差—方差交换。

输出：results/preprocess_bench.csv、results/sg_window.csv

运行：
    python code/ch09_exercises/02_preprocessing_bench.py
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ch09_core as core  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RESULTS = Path(__file__).resolve().parents[1] / "results"


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    ids, axis, X_all = core.load_spectra("spectra_master.csv")
    samples = core.load_samples()
    by_id = {s["sample_id"]: s for s in samples}
    cal_ids = [s["sample_id"] for s in samples if s["role"] == "calibration"]
    X = core.subset(ids, X_all, cal_ids)
    y = np.asarray([by_id[s]["ethanol_pct"] for s in cal_ids])
    batches = np.asarray([by_id[s]["batch"] for s in cal_ids])

    pipelines = [
        ("P0 基线", dict(baseline=True, sg_window=0, normalise="none")),
        ("P1 基线+SG11", dict(baseline=True, sg_window=11, sg_order=3, normalise="none")),
        ("P2 基线+SNV", dict(baseline=True, sg_window=0, normalise="snv")),
        ("P3 基线+SG11+SNV", dict(baseline=True, sg_window=11, sg_order=3, normalise="snv")),
    ]

    rows = []
    print("=== A. 管线比较（留一批次 CV）===")
    print(f"{'pipeline':18s} {'RMSEP':>7s} {'R2':>7s} {'k':>10s}")
    for name, params in pipelines:
        Xp = core.preprocess(X, axis=axis, **params)
        cv = core.group_cv(Xp, y, batches, k_max=10)
        rows.append({
            "pipeline": name,
            "rmse": f"{cv['rmse']:.4f}",
            "r2": f"{cv['r2']:.4f}",
            "bias": f"{cv['bias']:.4f}",
            "k_per_fold": "/".join(str(k) for k in cv["k_per_fold"]),
        })
        print(f"{name:18s} {cv['rmse']:7.3f} {cv['r2']:7.3f} "
              f"{'/'.join(str(k) for k in cv['k_per_fold']):>10s}")

    with (RESULTS / "preprocess_bench.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    # B. SG 窗口：以 CAL-B1-10 为参考，比较峰高/峰宽/面积与 RMSEP
    ref_id = "CAL-B1-10"
    ref_index = ids.index(ref_id)
    ref_raw = core.poly_baseline(X_all[ref_index], axis, order=3)
    ref_peak = core.peak_metrics(axis, ref_raw)

    print("\n=== B. SG 窗口的偏差—方差交换（阶数 3）===")
    print(f"{'window':>6s} {'height%':>8s} {'fwhm%':>7s} {'area%':>7s} {'RMSEP':>7s}")
    win_rows = []
    for window in (5, 9, 15, 21, 31, 41):
        Xp = core.preprocess(X, axis=axis, baseline=True, sg_window=window,
                             sg_order=3, normalise="none")
        cv = core.group_cv(Xp, y, batches, k_max=10)
        proc_ref = core.poly_baseline(X_all[ref_index], axis, order=3)
        proc_ref = core.sg_filter(proc_ref, window, 3, 0, step=float(axis[1] - axis[0]))
        peak = core.peak_metrics(axis, proc_ref)
        height_pct = peak["peak"] / ref_peak["peak"] * 100
        fwhm_pct = peak["fwhm"] / ref_peak["fwhm"] * 100
        area_pct = peak["area"] / ref_peak["area"] * 100
        win_rows.append({
            "window": window,
            "height_pct": f"{height_pct:.2f}",
            "fwhm_pct": f"{fwhm_pct:.2f}",
            "area_pct": f"{area_pct:.2f}",
            "rmse": f"{cv['rmse']:.4f}",
            "k_per_fold": "/".join(str(k) for k in cv["k_per_fold"]),
        })
        print(f"{window:6d} {height_pct:8.1f} {fwhm_pct:7.1f} {area_pct:7.1f} {cv['rmse']:7.3f}")

    with (RESULTS / "sg_window.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(win_rows[0].keys()))
        writer.writeheader()
        writer.writerows(win_rows)

    print("\n结果已写入 results/preprocess_bench.csv 与 results/sg_window.csv")


if __name__ == "__main__":
    main()
