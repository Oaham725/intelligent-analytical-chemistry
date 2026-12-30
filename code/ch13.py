"""第13章作业：多模态融合、缺失模态与错误配对压力测试

运行：python code/ch13.py

本脚本使用可复现的合成配对数据，演示：
1. A/B 单模态与早期/晚期融合；
2. 正确配对与随机配对；
3. 随机划分与按对象分组留出；
4. 缺失模态掩码；
5. 引入共享批次背景，供后续按批次留出验证。

合成数据仅用于验证分析流程。替换成真实数据时，应保留 sample_id、group_id、batch_id，
并按真实独立对象划分训练集与测试集。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np


@dataclass
class Dataset:
    modality_a: np.ndarray
    modality_b: np.ndarray
    target: np.ndarray
    group_id: np.ndarray
    batch_id: np.ndarray


def make_dataset(
    n_groups: int = 120,
    samples_per_group: int = 3,
    seed: int = 13,
) -> Dataset:
    """生成对象级配对数据。

    A主要响应目标，B提供互补结构信息，两种模态的末列均含批次背景。
    同一 group 的多条记录模拟技术重复，不能在对象独立测试中跨集合出现。
    """
    rng = np.random.default_rng(seed)
    n = n_groups * samples_per_group
    group_id = np.repeat(np.arange(n_groups), samples_per_group)
    batch_id = group_id % 6
    target = rng.normal(size=n_groups)
    target_obs = target[group_id]

    # A与目标相关，同时带有批次背景和独立噪声。
    a_signal = target_obs + 0.55 * np.sin(target_obs)
    a = np.column_stack(
        [
            a_signal + 0.25 * rng.normal(size=n),
            0.6 * a_signal + 0.20 * rng.normal(size=n),
            np.cos(target_obs) + 0.30 * rng.normal(size=n),
            0.30 * (batch_id / 5.0) + 0.25 * rng.normal(size=n),
        ]
    )

    # B提供与A不同的目标约束。最后一列为批次捷径变量。
    b_signal = 0.8 * target_obs**2 - 0.35 * target_obs
    b = np.column_stack(
        [
            b_signal + 0.30 * rng.normal(size=n),
            np.tanh(target_obs) + 0.25 * rng.normal(size=n),
            0.5 * np.sin(2 * target_obs) + 0.30 * rng.normal(size=n),
            0.85 * (batch_id / 5.0) + 0.10 * rng.normal(size=n),
        ]
    )
    return Dataset(a, b, target_obs, group_id, batch_id)


def split_indices(data: Dataset, mode: str, seed: int = 13) -> tuple[np.ndarray, np.ndarray]:
    """返回训练/测试行索引。group模式保证对象完整留出。"""
    rng = np.random.default_rng(seed)
    n = len(data.target)
    if mode == "random":
        order = rng.permutation(n)
        cut = int(0.7 * n)
        return order[:cut], order[cut:]
    if mode == "group":
        groups = np.unique(data.group_id)
        order = rng.permutation(groups)
        cut = int(0.7 * len(groups))
        train_groups = set(order[:cut].tolist())
        train = np.flatnonzero(np.isin(data.group_id, list(train_groups)))
        test = np.flatnonzero(~np.isin(data.group_id, list(train_groups)))
        return train, test
    raise ValueError(f"未知划分模式: {mode}")


def standardize_fit(x_train: np.ndarray, x_test: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mean = x_train.mean(axis=0)
    scale = x_train.std(axis=0)
    scale = np.where(scale < 1e-8, 1.0, scale)
    return (x_train - mean) / scale, (x_test - mean) / scale


def ridge_fit_predict(
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_test: np.ndarray,
    alpha: float = 1.0,
) -> np.ndarray:
    """带截距的岭回归，避免依赖额外第三方包。"""
    x_train, x_test = standardize_fit(x_train, x_test)
    x_train_aug = np.column_stack([np.ones(len(x_train)), x_train])
    x_test_aug = np.column_stack([np.ones(len(x_test)), x_test])
    penalty = np.eye(x_train_aug.shape[1])
    penalty[0, 0] = 0.0
    coef = np.linalg.solve(x_train_aug.T @ x_train_aug + alpha * penalty, x_train_aug.T @ y_train)
    return x_test_aug @ coef


def rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def evaluate(
    data: Dataset,
    train: np.ndarray,
    test: np.ndarray,
    pairing: str = "correct",
    missing_b: float = 0.0,
    seed: int = 13,
) -> list[tuple[str, float]]:
    rng = np.random.default_rng(seed)
    a_train, a_test = data.modality_a[train], data.modality_a[test]
    b_train, b_test = data.modality_b[train].copy(), data.modality_b[test].copy()
    y_train, y_test = data.target[train], data.target[test]

    if pairing == "shuffled":
        b_train = b_train[rng.permutation(len(b_train))]
        b_test = b_test[rng.permutation(len(b_test))]

    # 缺失模态同时使用零填充和显式掩码，避免混淆“缺测”和合法零值。
    if missing_b > 0:
        mask_train = rng.random(len(b_train)) < missing_b
        mask_test = rng.random(len(b_test)) < missing_b
        b_train[mask_train] = 0.0
        b_test[mask_test] = 0.0
        b_train = np.column_stack([b_train, (~mask_train).astype(float)])
        b_test = np.column_stack([b_test, (~mask_test).astype(float)])

    pred_a = ridge_fit_predict(a_train, y_train, a_test)
    pred_b = ridge_fit_predict(b_train, y_train, b_test)
    pred_early = ridge_fit_predict(
        np.column_stack([a_train, b_train]), y_train, np.column_stack([a_test, b_test])
    )
    # 等权晚期融合是可解释基线。真实任务可用训练集验证误差估计权重。
    pred_late = 0.5 * pred_a + 0.5 * pred_b
    suffix = f"{pairing}, missing_b={missing_b:.1f}"
    return [
        (f"A-only | {suffix}", rmse(y_test, pred_a)),
        (f"B-only | {suffix}", rmse(y_test, pred_b)),
        (f"early concat | {suffix}", rmse(y_test, pred_early)),
        (f"late average | {suffix}", rmse(y_test, pred_late)),
    ]


def format_results(rows: Iterable[tuple[str, str, str, str, float]]) -> str:
    lines = ["model\tsplit\tpairing\tmissing_b\tRMSE"]
    for model, split, pairing, missing, score in rows:
        lines.append(f"{model}\t{split}\t{pairing}\t{missing}\t{score:.4f}")
    return "\n".join(lines)


def main() -> None:
    data = make_dataset()
    rows: list[tuple[str, str, str, str, float]] = []
    for split in ("random", "group"):
        train, test = split_indices(data, split)
        for pairing in ("correct", "shuffled"):
            missing_levels = (0.0, 0.2) if pairing == "correct" else (0.0,)
            for missing in missing_levels:
                for label, score in evaluate(data, train, test, pairing, missing):
                    model, details = label.split(" | ", 1)
                    pairing_name, missing_text = details.split(", missing_b=")
                    rows.append((model, split, pairing_name, missing_text, score))

    output = format_results(rows)
    print(output)
    out_path = Path(__file__).with_name("ch13_results.tsv")
    out_path.write_text(output + "\n", encoding="utf-8")
    print(f"\n结果已写入: {out_path}")
    print("解读提示: group划分用于检验对象独立泛化，shuffled用于检验配对信息是否真正被使用。")


if __name__ == "__main__":
    main()
