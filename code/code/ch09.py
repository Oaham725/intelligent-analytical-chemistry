"""第9章主流程：QC → 预处理比较 → PLS1 → 分组验证 → 适用域 → 不确定度。

运行：
    python code/ch09.py

输出：
    results/pipelines.csv     四条预处理管线的分组 CV 结果
    results/predictions.csv   最佳管线的逐样品预测与残差
    results/ad.csv            适用域指标（T²、Q）与阈值
    results/summary.txt       便于粘贴到报告的文字摘要
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

import ch09_core as core

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RESULTS = Path(__file__).resolve().parent / "results"


def qc_summary(axis: np.ndarray, X: np.ndarray, ids: list[str]) -> dict:
    diffs = np.diff(axis)
    snr = []
    cosmic = []
    for row in X:
        noise_band = row[(axis >= 950) & (axis <= 1030)]
        signal = float(np.max(row[(axis >= 860) & (axis <= 910)]))
        sd = float(np.std(noise_band, ddof=1))
        snr.append(signal / sd if sd > 0 else float("inf"))
        d2 = np.abs(np.diff(row, n=2))
        cosmic.append(int(np.sum(d2 > 1.0)))
    return {
        "n_spectra": len(ids),
        "axis_monotonic": bool(np.all(diffs > 0)),
        "axis_step": float(diffs[0]),
        "finite": bool(np.all(np.isfinite(X))),
        "saturated_points": int(np.sum(X > 4.0)),
        "snr_median": float(np.median(snr)),
        "cosmic_candidates": int(np.sum(cosmic)),
    }


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    ids, axis, X_all = core.load_spectra("spectra_master.csv")
    samples = core.load_samples()
    by_id = {s["sample_id"]: s for s in samples}

    cal_ids = [s["sample_id"] for s in samples if s["role"] == "calibration"]
    trf_ids = [s["sample_id"] for s in samples if s["role"] == "transfer"]
    X_cal = core.subset(ids, X_all, cal_ids)
    y_cal = np.asarray([by_id[s]["ethanol_pct"] for s in cal_ids])
    batches = np.asarray([by_id[s]["batch"] for s in cal_ids])

    qc = qc_summary(axis, X_cal, cal_ids)
    print("=== QC（主仪器校准集）===")
    for key, value in qc.items():
        print(f"  {key:20s}: {value}")

    pipelines = [
        ("P0 基线", dict(baseline=True, sg_window=0, normalise="none")),
        ("P1 基线+SG", dict(baseline=True, sg_window=11, sg_order=3, normalise="none")),
        ("P2 基线+SNV", dict(baseline=True, sg_window=0, normalise="snv")),
        ("P3 基线+SG+SNV", dict(baseline=True, sg_window=11, sg_order=3, normalise="snv")),
    ]

    rows = []
    best = None
    print("\n=== 分组交叉验证（留一批次）===")
    print(f"{'pipeline':18s} {'k per fold':>14s} {'RMSEP':>7s} {'R2':>7s} {'bias':>7s}")
    for name, params in pipelines:
        Xp = core.preprocess(X_cal, axis=axis, **params)
        cv = core.group_cv(Xp, y_cal, batches, k_max=10)
        k_text = "/".join(str(k) for k in cv["k_per_fold"])
        rows.append({
            "pipeline": name, "k_per_fold": k_text,
            "rmse": f"{cv['rmse']:.4f}", "mae": f"{cv['mae']:.4f}",
            "bias": f"{cv['bias']:.4f}", "r2": f"{cv['r2']:.4f}",
        })
        print(f"{name:18s} {k_text:>14s} {cv['rmse']:7.3f} {cv['r2']:7.3f} {cv['bias']:7.3f}")
        if best is None or cv["rmse"] < best["cv"]["rmse"]:
            best = {"name": name, "params": params, "X": Xp, "cv": cv}

    assert best is not None
    with (RESULTS / "pipelines.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"\n最佳管线：{best['name']}（RMSEP = {best['cv']['rmse']:.3f} %(v/v)）")
    lo, hi = core.bootstrap_rmse(y_cal, best["cv"]["pred"])
    print(f"bootstrap 95% CI for RMSEP: [{lo:.3f}, {hi:.3f}]")

    # 最终模型：在全部校准集上拟合，k 由留一批次内层选择
    k_final = core._inner_select_k(best["X"], y_cal, batches, 10)
    final = core.pls1_fit(best["X"], y_cal, k_final)
    pred_cal = core.pls1_predict(final, best["X"])

    # 适用域：训练集 T²/Q 的 95% 分位作为阈值
    T2_cal, Q_cal = core.ad_scores(final, best["X"])
    t2_lim = float(np.percentile(T2_cal, 95))
    q_lim = float(np.percentile(Q_cal, 95))
    slave_ids, slave_axis, X_slave_all = core.load_spectra("spectra_slave.csv")
    test_ids = [s["sample_id"] for s in samples if s["role"] == "test"]
    X_test = core.subset(slave_ids, X_slave_all, test_ids)
    X_test_p = core.preprocess(X_test, axis=slave_axis, **best["params"])
    T2_test, Q_test = core.ad_scores(final, X_test_p)
    print(f"\n适用域阈值：T2(95%) = {t2_lim:.2f}, Q(95%) = {q_lim:.4f}")
    print(f"从仪器独立测试样品越界：T2 {int(np.sum(T2_test > t2_lim))}/{len(T2_test)}，"
          f"Q {int(np.sum(Q_test > q_lim))}/{len(Q_test)}")

    with (RESULTS / "predictions.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["sample_id", "batch", "y_true", "y_cv_pred", "residual", "T2", "Q", "out_of_domain"])
        for i, sid in enumerate(cal_ids):
            writer.writerow([
                sid, batches[i], f"{y_cal[i]:.3f}", f"{best['cv']['pred'][i]:.3f}",
                f"{best['cv']['pred'][i] - y_cal[i]:.3f}",
                f"{T2_cal[i]:.3f}", f"{Q_cal[i]:.5f}",
                int(T2_cal[i] > t2_lim or Q_cal[i] > q_lim),
            ])

    with (RESULTS / "ad.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["set", "sample_id", "T2", "Q", "T2_limit", "Q_limit", "out_of_domain"])
        for i, sid in enumerate(cal_ids):
            writer.writerow(["calibration", sid, f"{T2_cal[i]:.3f}", f"{Q_cal[i]:.5f}",
                             f"{t2_lim:.3f}", f"{q_lim:.5f}", int(T2_cal[i] > t2_lim or Q_cal[i] > q_lim)])
        for i, sid in enumerate(test_ids):
            writer.writerow(["slave_test", sid, f"{T2_test[i]:.3f}", f"{Q_test[i]:.5f}",
                             f"{t2_lim:.3f}", f"{q_lim:.5f}", int(T2_test[i] > t2_lim or Q_test[i] > q_lim)])

    # 按批次误差
    print("\n按批次误差（分组 CV）：")
    for b in np.unique(batches):
        mask = batches == b
        m = core.metrics(y_cal[mask], best["cv"]["pred"][mask])
        print(f"  {b}: n={m['n']:2d}  RMSE={m['rmse']:.3f}  bias={m['bias']:+.3f}")

    summary = [
        "第9章主流程结果",
        "=" * 40,
        f"数据：{len(cal_ids)} 个校准样品，{len(trf_ids)} 个配对转移样品，876 个波数点",
        f"最佳管线：{best['name']}",
        f"潜变量数（最终模型）：{k_final}",
        f"分组 CV RMSEP：{best['cv']['rmse']:.3f} %(v/v)",
        f"分组 CV R²：{best['cv']['r2']:.4f}",
        f"分组 CV 偏差：{best['cv']['bias']:+.3f} %(v/v)",
        f"bootstrap 95% CI：[{lo:.3f}, {hi:.3f}]",
        f"T²(95%)：{t2_lim:.3f}；Q(95%)：{q_lim:.5f}",
        f"从仪器测试样品越界：T² {int(np.sum(T2_test > t2_lim))}/{len(T2_test)}，Q {int(np.sum(Q_test > q_lim))}/{len(Q_test)}",
        "",
        "注：数据为模拟数据；参数见 code/ch09_data/DATA_DICTIONARY.md。",
    ]
    text = "\n".join(summary)
    (RESULTS / "summary.txt").write_text(text + "\n", encoding="utf-8")
    print("\n" + text)


if __name__ == "__main__":
    main()
