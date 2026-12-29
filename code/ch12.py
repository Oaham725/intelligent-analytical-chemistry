"""第12章 · 同一组配对数据，两种验证问题。运行 python code/ch12.py（仅需 NumPy）。"""

import numpy as np


def simulate(rng, strength=1.0):
    """100 名供体，每人 40 个细胞，每行对应同一细胞的 RNA 和蛋白测量。"""
    donor = np.repeat(np.arange(100), 40)
    state = rng.normal(size=(len(donor), 1))  # 两种组学共享的细胞状态

    def measure():
        # 各组学独立生成供体背景。同一供体的所有细胞共享该背景。
        background = rng.normal(size=(100, 16))
        noise = rng.normal(scale=0.5, size=(len(donor), 16))
        return state @ rng.normal(scale=0.3, size=(1, 16)) + strength * background[donor] + noise

    return measure(), measure(), donor


def test_correlation(x, y, test):
    """在训练集拟合第一对典型变量，返回它们在测试集上的 Pearson r。"""
    x = x - x[~test].mean(axis=0)
    y = y - y[~test].mean(axis=0)
    # QR 分解消除各组学内部的尺度和相关性，再用 SVD 找最相关的方向。
    qx, rx = np.linalg.qr(x[~test])
    qy, ry = np.linalg.qr(y[~test])
    u, _, vt = np.linalg.svd(qx.T @ qy)
    a = np.linalg.solve(rx, u[:, 0])
    b = np.linalg.solve(ry, vt[0])
    return np.corrcoef(x[test] @ a, y[test] @ b)[0, 1]


def validate(seed, strength=1.0):
    """返回两种划分的五折测试相关系数。"""
    rng = np.random.default_rng(seed)
    x, y, donor = simulate(rng, strength)
    # 每折测试 800 个细胞。随机划分每人抽 8 个，整组留出每折抽 20 人。
    cell_fold = np.concatenate([rng.permutation(40) % 5 for _ in range(100)])
    donor_fold = rng.permutation(100)[donor] % 5

    for k in range(5):
        test = donor_fold == k
        assert test.sum() == (cell_fold == k).sum() == 800
        assert not np.intersect1d(donor[test], donor[~test]).size

    return np.array([
        [test_correlation(x, y, folds == k) for k in range(5)]
        for folds in (cell_fold, donor_fold)
    ])


def repeat(strength):
    # 每种强度复用相同的种子，保持细胞状态、噪声和分折一致。
    means = np.array([validate(seed, strength).mean(axis=1) for seed in range(20)])
    # 同一次模拟中，先对两种划分各自的五折结果取平均，再作差。
    differences = means[:, 0] - means[:, 1]
    results = np.column_stack((means, differences))
    return results.mean(axis=0), results.std(axis=0, ddof=1)


def main():
    print("实验一  随机种子 42，供体背景强度 1")
    print("验证方式        各折测试集相关系数 r             平均 r")
    for label, scores in zip(("按细胞随机划分", "按供体整组留出"), validate(42)):
        print(label, " ".join(f"{r:6.2f}" for r in scores), f"    {scores.mean():.2f}")

    print("实验二  20 次重复的均值 ± 样本标准差")
    print("背景强度    按细胞随机划分    按供体整组留出    配对差值")
    for strength in (0, 0.5, 1):
        avg, sd = repeat(strength)
        print(f"{strength:6.1f}      {avg[0]:.3f} ± {sd[0]:.3f}     "
              f"{avg[1]:.3f} ± {sd[1]:.3f}       {round(float(avg[2]), 3) + 0.0:.3f} ± {sd[2]:.3f}")


if __name__ == "__main__":
    main()
