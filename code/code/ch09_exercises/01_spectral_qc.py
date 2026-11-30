"""练习 1：光谱数据审计。

检查坐标轴、缺失/非有限值、饱和、信噪比、宇宙射线候选与批次平衡。
输出 results/qc_report.csv；不修改原始数据。

运行：
    python code/ch09_exercises/01_spectral_qc.py
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ch09_core as core  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RESULTS = Path(__file__).resolve().parents[1] / "results"


def audit_row(axis: np.ndarray, row: np.ndarray) -> dict:
    noise_band = row[(axis >= 950) & (axis <= 1030)]
    signal = float(np.max(row[(axis >= 860) & (axis <= 910)]))
    sd = float(np.std(noise_band, ddof=1))
    d2 = np.abs(np.diff(row, n=2))
    return {
        "min": float(np.min(row)),
        "max": float(np.max(row)),
        "mean": float(np.mean(row)),
        "snr_883": signal / sd if sd > 0 else float("inf"),
        "cosmic_candidates": int(np.sum(d2 > 1.0)),
        "saturated": int(np.any(row > 4.0)),
        "finite": int(np.all(np.isfinite(row))),
    }


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    ids, axis, X = core.load_spectra("spectra_master.csv")
    samples = core.load_samples()
    by_id = {s["sample_id"]: s for s in samples}

    rows = []
    for sid, row in zip(ids, X):
        info = by_id.get(sid, {})
        rows.append({
            "sample_id": sid,
            "role": info.get("role", "unknown"),
            "batch": info.get("batch", "—"),
            "ethanol_pct": info.get("ethanol_pct", ""),
            **audit_row(axis, row),
        })

    out = RESULTS / "qc_report.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    steps = np.diff(axis)
    print("=== 数据审计 ===")
    print(f"谱图数：{len(ids)}；波数点：{len(axis)}")
    print(f"坐标单调：{bool(np.all(steps > 0))}；步长：{steps[0]:.2f} cm^-1；"
          f"范围：{axis[0]:.0f}–{axis[-1]:.0f} cm^-1")
    print(f"非有限值：{sum(1 for r in rows if not r['finite'])} 条")
    print(f"疑似饱和：{sum(r['saturated'] for r in rows)} 条（阈值 > 4.0）")
    print(f"SNR(883) 中位数：{np.median([r['snr_883'] for r in rows]):.1f}")
    print(f"尖峰候选总数：{sum(r['cosmic_candidates'] for r in rows)}（需回查重复采集）")

    balance = Counter((s["batch"], s["role"]) for s in samples)
    print("\n批次 × 角色：")
    for key in sorted(balance):
        print(f"  {key[0]:3s} {key[1]:11s} {balance[key]:2d}")

    print(f"\n已写入：{out.relative_to(Path(__file__).resolve().parents[1])}")


if __name__ == "__main__":
    main()
