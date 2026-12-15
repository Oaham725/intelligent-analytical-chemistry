"""练习 3：跨仪器校准迁移（S/B 与 PDS）。

主仪器 785 nm 的 PLS 模型直接用于从仪器 1064 nm 的独立测试样品；
比较无校正、逐波长斜率/偏差校正（S/B）与分段直接标准化（PDS）。

输出：results/transfer.csv

运行：
    python code/ch09_exercises/03_calibration_transfer.py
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


def sb_fit(Xm: np.ndarray, Xs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mx = Xs.mean(axis=0)
    my = Xm.mean(axis=0)
    cov = np.sum((Xs - mx) * (Xm - my), axis=0)
    var = np.sum((Xs - mx) ** 2, axis=0)
    b = np.where(var > 1e-12, cov / var, 1.0)
    a = my - b * mx
    return a, b


def pds_fit(Xm: np.ndarray, Xs: np.ndarray, window: int = 9,
            lam: float = 0.01) -> np.ndarray:
    n, p = Xs.shape
    F = np.zeros((p, p))
    for j in range(p):
        lo = max(0, j - window)
        hi = min(p - 1, j + window)
        A = Xs[:, lo:hi + 1]
        q = A.shape[1]
        coef = np.linalg.solve(A.T @ A + lam * np.eye(q), A.T @ Xm[:, j])
        F[lo:hi + 1, j] = coef
    return F


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    ids, axis, X_master = core.load_spectra("spectra_master.csv")
    ids_s, axis_s, X_slave = core.load_spectra("spectra_slave.csv")
    samples = core.load_samples()
    by_id = {s["sample_id"]: s for s in samples}

    cal_ids = [s["sample_id"] for s in samples if s["role"] == "calibration"]
    trf_ids = [s["sample_id"] for s in samples if s["role"] == "transfer"]
    test_ids = [s["sample_id"] for s in samples if s["role"] == "test"]

    axis_ok = np.allclose(axis, axis_s, atol=1e-9)
    print(f"两台仪器波数轴一致：{axis_ok}")

    def prep(X, ax):
        return core.preprocess(X, axis=ax, baseline=True, sg_window=0, normalise="none")

    Xc = prep(core.subset(ids, X_master, cal_ids), axis)
    yc = np.asarray([by_id[s]["ethanol_pct"] for s in cal_ids])
    batches = np.asarray([by_id[s]["batch"] for s in cal_ids])

    X_tr_m = prep(core.subset(ids, X_master, trf_ids), axis)
    X_tr_s = prep(core.subset(ids_s, X_slave, trf_ids), axis_s)
    X_te_s = prep(core.subset(ids_s, X_slave, test_ids), axis_s)
    y_te = np.asarray([by_id[s]["ethanol_pct"] for s in test_ids])

    k = core._inner_select_k(Xc, yc, batches, 10)
    model = core.pls1_fit(Xc, yc, k)
    print(f"主仪器模型：k = {k}")

    def score(X, label):
        pred = core.pls1_predict(model, X)
        m = core.metrics(y_te, pred)
        print(f"{label:12s} RMSEP={m['rmse']:6.3f}  bias={m['bias']:+6.3f}  R2={m['r2']:6.3f}")
        return m, pred

    m_raw, p_raw = score(X_te_s, "无校正")

    a, b = sb_fit(X_tr_m, X_tr_s)
    m_sb, p_sb = score(X_te_s * b + a, "S/B")

    F = pds_fit(X_tr_m, X_tr_s, window=9, lam=0.01)
    m_pds, p_pds = score(X_te_s @ F, "PDS")

    print("\n转移样品数对 PDS 的影响：")
    sample_rows = []
    n = len(trf_ids)
    for count in (6, 12, 18):
        if count > n:
            continue
        Fi = pds_fit(X_tr_m[:count], X_tr_s[:count], window=9, lam=0.01)
        mi, _ = score(X_te_s @ Fi, f"PDS n={count}")
        sample_rows.append({"method": f"PDS n={count}", "rmse": f"{mi['rmse']:.4f}",
                            "bias": f"{mi['bias']:.4f}", "r2": f"{mi['r2']:.4f}"})

    rows = [
        {"method": "无校正", "rmse": f"{m_raw['rmse']:.4f}", "bias": f"{m_raw['bias']:.4f}",
         "r2": f"{m_raw['r2']:.4f}"},
        {"method": "S/B", "rmse": f"{m_sb['rmse']:.4f}", "bias": f"{m_sb['bias']:.4f}",
         "r2": f"{m_sb['r2']:.4f}"},
        {"method": "PDS", "rmse": f"{m_pds['rmse']:.4f}", "bias": f"{m_pds['bias']:.4f}",
         "r2": f"{m_pds['r2']:.4f}"},
    ] + sample_rows

    with (RESULTS / "transfer.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["method", "rmse", "bias", "r2"])
        writer.writeheader()
        writer.writerows(rows)

    with (RESULTS / "transfer_predictions.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["sample_id", "y_true", "raw", "sb", "pds"])
        for i, sid in enumerate(test_ids):
            writer.writerow([sid, f"{y_te[i]:.3f}", f"{p_raw[i]:.3f}",
                             f"{p_sb[i]:.3f}", f"{p_pds[i]:.3f}"])

    improve = (1 - m_pds["rmse"] / m_raw["rmse"]) * 100
    print(f"\nPDS 相对无校正改善：{improve:.1f}%")
    print("结果已写入 results/transfer.csv")


if __name__ == "__main__":
    main()
