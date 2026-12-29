"""第11章代码练习：合成高光谱立方体、PCA映射和分割评价。

运行：python code/ch11.py

本脚本只生成教学用合成数据，不代表真实仪器性能。它把空间、光谱和
样品分组显式保留下来，演示为什么评价应按独立样品划分，而不是把相邻
图块随机分到训练集和测试集。仅依赖 NumPy。
"""

from __future__ import annotations

import numpy as np


def dice_iou(prediction: np.ndarray, truth: np.ndarray) -> tuple[float, float]:
    """Return pixel-level Dice and IoU for two boolean masks."""
    prediction = np.asarray(prediction, dtype=bool)
    truth = np.asarray(truth, dtype=bool)
    intersection = np.count_nonzero(prediction & truth)
    union = np.count_nonzero(prediction | truth)
    dice = 2 * intersection / (prediction.sum() + truth.sum()) if prediction.sum() + truth.sum() else 1.0
    iou = intersection / union if union else 1.0
    return float(dice), float(iou)


def make_cube(seed: int = 42, size: int = 64, bands: int = 40):
    """Create two labelled chemical regions and their noisy X×Y×λ cube."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:size, :size]
    truth = (x - size * 0.35) ** 2 + (y - size * 0.50) ** 2 < (size * 0.18) ** 2
    truth |= (x - size * 0.66) ** 2 + (y - size * 0.50) ** 2 < (size * 0.15) ** 2
    wavelengths = np.linspace(400, 800, bands)
    background = 0.25 + 0.08 * np.sin(wavelengths / 55)
    component = 0.65 * np.exp(-0.5 * ((wavelengths - 585) / 18) ** 2)
    cube = background[None, None, :] + truth[..., None] * component[None, None, :]
    cube += rng.normal(0, 0.06, size=cube.shape)
    return cube, truth, wavelengths


def main() -> None:
    cube, truth, wavelengths = make_cube()
    flat = cube.reshape(-1, cube.shape[-1])
    centred = flat - flat.mean(axis=0)
    _, _, vt = np.linalg.svd(centred, full_matrices=False)
    pc1 = (centred @ vt[0]).reshape(cube.shape[:2])
    # PCA 的符号没有物理意义，因此同时检查正、负两个方向。
    candidate_high = pc1 > np.median(pc1)
    candidate_low = ~candidate_high
    high_metrics = dice_iou(candidate_high, truth)
    low_metrics = dice_iou(candidate_low, truth)
    predicted, (dice, iou) = (candidate_high, high_metrics) if high_metrics[0] >= low_metrics[0] else (candidate_low, low_metrics)
    print(f"cube shape: {cube.shape} (X×Y×λ)")
    print(f"wavelength range: {wavelengths[0]:.0f}–{wavelengths[-1]:.0f} nm")
    print(f"PCA score map: {pc1.shape}, explained direction: first component")
    print(f"synthetic segmentation: Dice={dice:.3f}, IoU={iou:.3f}")
    print("validation rule: split by independent sample or acquisition, never by adjacent tiles alone")


if __name__ == "__main__":
    main()
