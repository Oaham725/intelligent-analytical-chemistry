"""第9章配套数据生成器：乙醇–水体系的跨仪器拉曼谱（模拟数据）

本脚本按文档化的前向模型生成一套可复现的教学数据，包含：
  - 主仪器（785 nm，FWHM 8 cm^-1）：54 个校准样品 + 18 个配对转移样品 + 6 个未知样品
  - 从仪器（1064 nm，FWHM 14 cm^-1，+6 cm^-1 波数偏移）：18 个配对转移样品 + 12 个独立测试样品

生成的数据不是实测谱图。峰位取自常见拉曼归属（乙醇 883 cm^-1 C–C–O 伸缩、
水 3200–3600 cm^-1 O–H 伸缩等），强度、线形、荧光和噪声由本脚本的参数决定。
真实实验请用 code/ch09_data/DATA_DICTIONARY.md 中列出的公开数据源替换。

运行：
    python code/ch09_data/make_dataset.py
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
AXIS = np.arange(200.0, 3700.0 + 1e-9, 4.0)
STEP = float(AXIS[1] - AXIS[0])

# 峰位 / FWHM / 相对强度。峰位是常见拉曼归属的近似值，用于构建可解释的教学数据。
ETHANOL_BANDS = [
    (432, 16, 0.10), (883, 13, 1.00), (1050, 22, 0.22), (1095, 18, 0.18),
    (1275, 24, 0.16), (1450, 30, 0.42), (2875, 32, 0.72), (2928, 26, 0.88),
    (2970, 24, 0.46),
]
WATER_BANDS = [(1640, 55, 0.16), (3210, 150, 0.55), (3420, 170, 0.85)]
METHANOL_BANDS = [(1035, 14, 1.00), (1450, 34, 0.35), (2830, 40, 0.65), (2945, 32, 0.85)]
ACETONE_BANDS = [(787, 14, 0.55), (1430, 26, 0.42), (1710, 18, 0.55), (2920, 34, 0.72)]


def pseudo_voigt(x: np.ndarray, mu: float, fwhm: float, amp: float) -> np.ndarray:
    t = (x - mu) / fwhm
    gauss = np.exp(-4.0 * np.log(2.0) * t * t)
    lorentz = 1.0 / (1.0 + 4.0 * t * t)
    return amp * (0.58 * gauss + 0.42 * lorentz)


def add_bands(y: np.ndarray, bands, scale: float) -> None:
    for mu, fwhm, amp in bands:
        y += pseudo_voigt(AXIS, mu, fwhm, amp * scale)


def gaussian_kernel(fwhm: float) -> np.ndarray:
    sigma = fwhm / 2.3548200450309493 / STEP
    half = int(np.ceil(3 * sigma))
    k = np.arange(-half, half + 1, dtype=float)
    kernel = np.exp(-0.5 * (k / sigma) ** 2)
    return kernel / kernel.sum()


def convolve(y: np.ndarray, kernel: np.ndarray) -> np.ndarray:
    if kernel.size <= 1:
        return y.copy()
    return np.convolve(y, kernel, mode="same")


def shift_axis(y: np.ndarray, shift_cm: float) -> np.ndarray:
    """把谱沿波数轴平移（正数表示峰位向高波数移动）。"""
    shift_pts = shift_cm / STEP
    src = np.arange(len(y), dtype=float) - shift_pts
    return np.interp(src, np.arange(len(y), dtype=float), y, left=y[0], right=y[-1])


def make_raman(
    conc: float,
    species: str = "ethanol",
    *,
    fluo: float = 0.0,
    cosmic: int = 0,
    noise: float = 0.006,
    seed: int = 0,
    shift_cm: float = 0.0,
    fwhm: float = 8.0,
    intensity: float = 1.0,
    baseline: float = 0.0,
    pathlength: float = 1.0,
) -> np.ndarray:
    """按前向模型生成一条拉曼谱。

    conc 的单位是 %(v/v)，范围 0–40；species 取 ethanol/methanol/acetone/water。
    """
    rng = np.random.default_rng(seed)
    f = float(np.clip(conc / 40.0, 0.0, 1.0))
    y = np.zeros_like(AXIS)

    if species == "ethanol":
        add_bands(y, ETHANOL_BANDS, f * (0.82 + 0.36 * f))
        water_scale = 1.0 - 0.72 * f
        add_bands(y, ((3320, 210, 0.35 * f),), 1.0)
    elif species == "methanol":
        add_bands(y, METHANOL_BANDS, f)
        water_scale = 1.0 - f
    elif species == "acetone":
        add_bands(y, ACETONE_BANDS, f)
        water_scale = 1.0 - f
    elif species == "water":
        water_scale = 1.0
    else:
        raise ValueError(f"unknown species: {species}")

    add_bands(y, WATER_BANDS, water_scale)

    xn = (AXIS - AXIS[0]) / (AXIS[-1] - AXIS[0])
    y += baseline * (0.7 - 0.9 * xn + 0.45 * xn * xn)

    if fluo:
        y += fluo * (
            0.65 * np.exp(-(AXIS - 200.0) / 1100.0)
            + 0.45 * np.exp(-((AXIS - 2600.0) / 700.0) ** 2)
        )

    if cosmic:
        for _ in range(int(cosmic)):
            pos = int(rng.integers(5, len(AXIS) - 6))
            y[pos] += float(rng.uniform(2.5, 8.0))
            y[pos + 1] += 0.35 * y[pos]

    y = convolve(y, gaussian_kernel(fwhm))
    if shift_cm:
        y = shift_axis(y, shift_cm)

    y = y * intensity * pathlength * (1.0 + 0.012 * np.sin(np.arange(len(y)) / 37.0))
    y += noise * rng.normal(size=len(y)) + 0.0015 * rng.normal(size=len(y))
    return y


def write_spectra(path: Path, rows, prefix: str) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["sample_id"] + [f"{v:.1f}" for v in AXIS])
        for sample_id, y in rows:
            writer.writerow([sample_id] + [f"{v:.6f}" for v in y])


def main() -> None:
    rng = np.random.default_rng(20261009)
    samples = []
    master_rows = []
    slave_rows = []

    # 54 个校准样品：3 个制备批次 × 18 个浓度
    conc_grid = np.linspace(2.0, 40.0, 18)
    for batch in range(3):
        for i, conc in enumerate(conc_grid):
            sid = f"CAL-B{batch + 1}-{i + 1:02d}"
            c = float(conc + rng.uniform(-0.6, 0.6))
            path = float(np.exp(rng.normal(0.0, 0.045)))
            y = make_raman(
                c, "ethanol",
                fluo=float(0.12 + 0.05 * batch),
                cosmic=1 if i % 7 == 0 else 0,
                noise=0.006,
                seed=500 + batch * 100 + i,
                fwhm=8.0,
                intensity=0.90 + 0.06 * batch,
                baseline=float(0.02 * (batch - 1)),
                pathlength=path,
            )
            master_rows.append((sid, y))
            samples.append({
                "sample_id": sid, "batch": f"B{batch + 1}", "instrument": "master_785",
                "ethanol_pct": round(c, 3), "role": "calibration",
                "replicate": 1, "seed": 500 + batch * 100 + i,
            })

    # 18 个配对转移样品：同一物理样品在主/从仪器各测一次
    for i in range(18):
        sid = f"TRF-{i + 1:02d}"
        c = float(np.linspace(2.0, 40.0, 18)[i])
        master_rows.append((sid, make_raman(
            c, "ethanol", fluo=0.16, cosmic=0, noise=0.006, seed=2000 + i,
            fwhm=8.0, intensity=1.0, baseline=0.02,
        )))
        slave_rows.append((sid, make_raman(
            c, "ethanol", fluo=0.05, cosmic=0, noise=0.009, seed=2500 + i,
            fwhm=16.0, intensity=0.70, baseline=0.05, shift_cm=10.0,
        )))
        samples.append({
            "sample_id": sid, "batch": f"B{i % 3 + 1}", "instrument": "both",
            "ethanol_pct": round(c, 3), "role": "transfer", "replicate": 1, "seed": 2000 + i,
        })

    # 12 个从仪器独立测试样品
    test_slave = []
    for i in range(12):
        sid = f"TST-{i + 1:02d}"
        c = float(3.0 + i * 34.0 / 11.0)
        slave_rows.append((sid, make_raman(
            c, "ethanol", fluo=0.05, cosmic=0, noise=0.009, seed=3000 + i,
            fwhm=16.0, intensity=0.70, baseline=0.05, shift_cm=10.0,
        )))
        test_slave.append(sid)
        samples.append({
            "sample_id": sid, "batch": f"B{i % 3 + 1}", "instrument": "slave_1064",
            "ethanol_pct": round(c, 3), "role": "test", "replicate": 1, "seed": 3000 + i,
        })

    write_spectra(HERE / "spectra_master.csv", master_rows, "master")
    write_spectra(HERE / "spectra_slave.csv", slave_rows, "slave")

    with (HERE / "samples.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(samples[0].keys()))
        writer.writeheader()
        writer.writerows(samples)

    # 6 个未知样品（用于 9.8 库检索练习）
    unknowns = [
        ("UNK-01", "ethanol", 18.0, 0.55),
        ("UNK-02", "methanol", 100.0, 0.25),
        ("UNK-03", "acetone", 100.0, 0.30),
        ("UNK-04", "water", 0.0, 0.20),
        ("UNK-05", "ethanol", 38.0, 0.75),
        ("UNK-06", "methanol", 40.0, 0.35),
    ]
    unk_rows = []
    for j, (uid, species, conc, fluo) in enumerate(unknowns):
        y = make_raman(conc, species, fluo=fluo, cosmic=1, noise=0.008,
                       seed=7000 + j, fwhm=8.0, intensity=0.95, baseline=0.01)
        unk_rows.append((uid, y))
    write_spectra(HERE / "unknowns.csv", unk_rows, "unknowns")
    with (HERE / "unknowns_key.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["unknown_id", "true_species", "true_conc_pct", "note"])
        for j, (uid, species, conc, fluo) in enumerate(unknowns):
            writer.writerow([uid, species, f"{conc:g}", "answer key; do not use during identification"])

    # 参考峰位表（ASTM / RRUFF 等公开来源）
    peaks = [
        ("polystyrene", 1001.4, "芳环呼吸振动", "ASTM E1840"),
        ("polystyrene", 1602.3, "芳环 C=C 伸缩", "ASTM E1840"),
        ("silicon", 520.7, "Si–Si 光学声子", "ASTM E1840 / 仪器校准"),
        ("calcite", 1086.0, "CO3^2- 对称伸缩", "RRUFF"),
        ("anatase TiO2", 144.0, "Eg 模式", "RRUFF"),
        ("rutile TiO2", 447.0, "Eg 模式", "RRUFF"),
        ("rutile TiO2", 612.0, "A1g 模式", "RRUFF"),
        ("ethanol", 883.0, "C–C–O 对称伸缩", "常见拉曼归属"),
        ("methanol", 1035.0, "C–O 伸缩", "常见拉曼归属"),
        ("water", 1640.0, "H–O–H 弯曲", "常见拉曼归属"),
    ]
    with (HERE / "reference_peaks.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["material", "shift_cm-1", "assignment", "source"])
        for row in peaks:
            writer.writerow(row)

    meta = {
        "axis_cm-1": {"start": float(AXIS[0]), "stop": float(AXIS[-1]), "step": STEP,
                       "points": int(AXIS.size)},
        "n_calibration": 54,
        "n_transfer": 18,
        "n_slave_test": 12,
        "n_unknown": 6,
        "master": {"laser_nm": 785, "fwhm_cm-1": 8.0, "shift_cm-1": 0.0,
                    "intensity": 1.0, "noise_sd": 0.006},
        "slave": {"laser_nm": 1064, "fwhm_cm-1": 16.0, "shift_cm-1": 10.0,
                   "intensity": 0.70, "noise_sd": 0.009},
        "seed": 20261009,
        "numpy": np.__version__,
    }
    (HERE / "dataset_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Wrote:")
    for name in ("spectra_master.csv", "spectra_slave.csv", "samples.csv",
                 "unknowns.csv", "unknowns_key.csv", "reference_peaks.csv",
                 "dataset_meta.json"):
        p = HERE / name
        print(f"  {name:24s} {p.stat().st_size:8d} bytes")
    print(f"Axis: {AXIS[0]:.0f}..{AXIS[-1]:.0f} cm^-1, step {STEP:.0f}, {AXIS.size} points")


if __name__ == "__main__":
    main()
