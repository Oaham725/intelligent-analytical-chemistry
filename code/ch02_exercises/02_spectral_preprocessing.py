"""比较 SNV、MSC、Savitzky–Golay 与基线校正，并评估峰形和下游校准误差。

本脚本故意保留 `clean` 作为仿真真值，用于计算峰位偏差、峰面积保持率、
半峰宽变化和校准误差；MSC 的参照不再是 `clean`，而是训练集实测谱的均值。
合成数据只用于教学，不代表真实仪器或真实药品样品。
"""
from __future__ import annotations

import numpy as np
from scipy.signal import savgol_filter


def gaussian(x: np.ndarray, center: float, sigma: float, height: float = 1.0) -> np.ndarray:
    return height * np.exp(-0.5 * ((x - center) / sigma) ** 2)


def edge_baseline(y: np.ndarray, x: np.ndarray) -> np.ndarray:
    """用两端无峰区的直线拟合估计并扣除基线。"""
    left = (x >= 400.0) & (x <= 450.0)
    right = (x >= 1750.0) & (x <= 1800.0)
    xl, xr = np.median(x[left]), np.median(x[right])
    yl, yr = np.median(y[left]), np.median(y[right])
    slope = (yr - yl) / (xr - xl)
    return y - (yl + slope * (x - xl))


def local_baseline(y: np.ndarray, x: np.ndarray, lo: float, hi: float, edge: int = 20) -> np.ndarray:
    """在峰窗口两端取中位数估计局部线性基线。"""
    idx = np.flatnonzero((x >= lo) & (x <= hi))
    xs, ys = x[idx], y[idx]
    xl, xr = np.median(xs[:edge]), np.median(xs[-edge:])
    yl, yr = np.median(ys[:edge]), np.median(ys[-edge:])
    slope = (yr - yl) / (xr - xl)
    return yl + slope * (xs - xl)


def peak_metrics(y: np.ndarray, x: np.ndarray, lo: float, hi: float) -> dict:
    """在升序坐标上求峰位、峰高、半峰宽与扣基线后的有符号积分。"""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if x.ndim != 1 or x.size < 2 or x.shape != y.shape:
        raise ValueError("请先审计坐标和强度，两者应为等长的一维数组且至少有两点")
    if not np.isfinite(x).all():
        raise ValueError("请先审计坐标，存在非有限值")
    # 先检查整条轴。只翻转严格降序的成对数据，不自动排序或取积分绝对值。
    delta = np.diff(x)
    if np.all(delta < 0):
        x, y = x[::-1], y[::-1]
    elif not np.all(delta > 0):
        raise ValueError("请先审计坐标，存在重复或乱序，要求严格单调")

    idx = np.flatnonzero((x >= lo) & (x <= hi))
    edge = 20
    if idx.size <= 2 * edge:
        raise ValueError("峰窗需要两端各 20 个基线点及中间的峰区，请核对上下限")
    if not np.isfinite(y[idx]).all():
        raise ValueError("峰窗内有非有限强度，请先审计缺失或异常值")
    xs = x[idx]
    ys = y[idx] - local_baseline(y, x, lo, hi, edge=edge)
    top = int(np.argmax(ys))
    half = ys[top] / 2.0
    # 只沿主峰向外找最近的一对半高交点，避免远处的干扰峰拉宽结果。
    left_idx = right_idx = top
    while left_idx > 0 and ys[left_idx - 1] >= half:
        left_idx -= 1
    while right_idx + 1 < len(ys) and ys[right_idx + 1] >= half:
        right_idx += 1
    if half <= 0 or left_idx == 0 or right_idx == len(ys) - 1:
        raise ValueError("主峰不完整，请核对峰窗和基线")

    def crossing(inside: int, outside: int) -> float:
        y0, y1 = ys[inside], ys[outside]
        if y1 == y0:
            return float(xs[inside])
        return float(xs[inside] + (half - y0) * (xs[outside] - xs[inside]) / (y1 - y0))

    left = crossing(left_idx, left_idx - 1)
    right = crossing(right_idx, right_idx + 1)
    return {
        "position": float(xs[top]),
        "height": float(ys[top]),
        "fwhm": right - left,
        "area": float(np.sum((ys[1:] + ys[:-1]) * np.diff(xs)) / 2.0),
    }


def msc(y: np.ndarray, reference: np.ndarray) -> np.ndarray:
    """乘性散射校正；reference 为训练集实测谱均值，不是 clean。"""
    b, a = np.polyfit(reference, y, 1)
    if not np.isfinite(b) or b <= 1e-12:
        raise ValueError("MSC 斜率不可靠，请复核参照与样品")
    return (y - a) / b


def snv(y: np.ndarray) -> np.ndarray:
    scale = y.std(ddof=1)
    if not np.isfinite(scale) or scale == 0:
        raise ValueError("SNV 需要有变异的有限信号")
    return (y - y.mean()) / scale


def preprocess(name: str, X: np.ndarray, msc_reference: np.ndarray) -> np.ndarray:
    if name == "raw":
        return X
    if name == "baseline":
        return np.vstack([edge_baseline(row, X_AXIS) for row in X])
    if name == "snv":
        return np.vstack([snv(row) for row in X])
    if name == "msc":
        return np.vstack([msc(row, msc_reference) for row in X])
    if name == "sg":
        return savgol_filter(X, 31, 3, axis=1)
    raise ValueError(f"unknown method: {name}")


def ridge_test_rmse(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_test: np.ndarray,
    y_test: np.ndarray,
    lam: float = 0.5,
) -> float:
    """用训练集拟合带截距岭回归，返回测试集 RMSE；特征标准化只用训练集。"""
    feature_mean = X_train.mean(axis=0)
    feature_std = X_train.std(axis=0)
    feature_std[feature_std == 0] = 1.0
    Z_train = (X_train - feature_mean) / feature_std
    Z_test = (X_test - feature_mean) / feature_std
    y_mean = y_train.mean()
    alpha = np.linalg.solve(
        Z_train @ Z_train.T + lam * np.eye(Z_train.shape[0]),
        y_train - y_mean,
    )
    predicted = y_mean + Z_test @ Z_train.T @ alpha
    return float(np.sqrt(np.mean((predicted - y_test) ** 2)))


# 波数网格与两个高斯峰：主峰随浓度变化，第二峰作为常量的基质峰。
X_AXIS = np.linspace(400.0, 1800.0, 1401)
PEAK_MAIN = gaussian(X_AXIS, 1000.0, 18.0)
PEAK_MATRIX = gaussian(X_AXIS, 1250.0, 35.0)

# 用于峰形诊断的单条谱。单独存放，不参与训练集参照或校准拟合。
rng_diag = np.random.default_rng(4)
CLEAN_DIAG = PEAK_MAIN + 0.45 * PEAK_MATRIX
DIAG_BASELINE = 0.05 + 0.00025 * (X_AXIS - 400.0)
RAW_DIAG = CLEAN_DIAG + DIAG_BASELINE + rng_diag.normal(0.0, 0.035, X_AXIS.size)

# 30 条独立合成样品：浓度、乘性散射、线性基线和噪声均不同。
rng = np.random.default_rng(2026)
N_SAMPLES = 30
CONCENTRATION = np.linspace(0.2, 2.0, N_SAMPLES)
scatter = rng.uniform(0.75, 1.25, N_SAMPLES)
baseline_offset = rng.uniform(0.0, 0.12, N_SAMPLES)
baseline_slope = rng.uniform(0.00015, 0.00035, N_SAMPLES)
clean = CONCENTRATION[:, None] * PEAK_MAIN + 0.45 * PEAK_MATRIX
baseline = baseline_offset[:, None] + baseline_slope[:, None] * (X_AXIS - 400.0)
raw = scatter[:, None] * (clean + baseline) + rng.normal(0.0, 0.035, (N_SAMPLES, X_AXIS.size))
raw.setflags(write=False)
RAW_DIAG.setflags(write=False)

permutation = rng.permutation(N_SAMPLES)
TEST_INDEX = permutation[:10]
TRAIN_INDEX = permutation[10:]
msc_reference = raw[TRAIN_INDEX].mean(axis=0)

def main():
    print("=== 说明 ===")
    print("raw read-only:", not raw.flags.writeable)
    print("training samples:", TRAIN_INDEX.size, "test samples:", TEST_INDEX.size)
    print("MSC reference: mean of measured training spectra (not clean)")

    print("\n=== 峰形诊断（单条诊断谱，clean 仅作评估真值）===")
    clean_peak = peak_metrics(CLEAN_DIAG, X_AXIS, 900.0, 1100.0)
    methods_for_peak = {
        "clean": CLEAN_DIAG,
        "raw": RAW_DIAG,
        "baseline": edge_baseline(RAW_DIAG, X_AXIS),
        "snv": snv(RAW_DIAG),
        "msc": msc(RAW_DIAG, msc_reference),
        "sg(31,3)": savgol_filter(RAW_DIAG, 31, 3),
    }
    print(
        f"{'method':10s} {'position':>9s} {'shift':>7s} {'area':>10s} "
        f"{'retention':>10s} {'FWHM':>8s} {'dFWHM':>8s}"
    )
    for name, spectrum in methods_for_peak.items():
        metrics = peak_metrics(spectrum, X_AXIS, 900.0, 1100.0)
        # SNV 改为标准差单位，不能把两个不同量纲的面积相除。
        comparable = name != "snv"
        area = f"{metrics['area']:.3f}" if comparable else "n/a"
        ratio = f"{metrics['area'] / clean_peak['area']:.3f}" if comparable else "n/a"
        print(
            f"{name:10s} {metrics['position']:9.1f} "
            f"{metrics['position'] - clean_peak['position']:7.2f} "
            f"{area:>10s} {ratio:>10s} "
            f"{metrics['fwhm']:8.2f} {metrics['fwhm'] - clean_peak['fwhm']:8.2f}"
        )
    print("注：峰位、偏移与宽度用 cm^-1，面积用 a.u.·cm^-1。SNV 无同尺度面积，MSC 只反映参照尺度。")

    print("\n=== 下游岭回归校准（按独立样品划分）===")
    y_train = CONCENTRATION[TRAIN_INDEX]
    y_test = CONCENTRATION[TEST_INDEX]
    for name in ("raw", "baseline", "snv", "msc", "sg"):
        transformed = preprocess(name, raw, msc_reference)
        rmse = ridge_test_rmse(
            transformed[TRAIN_INDEX], y_train, transformed[TEST_INDEX], y_test
        )
        print(f"{name:10s} test_RMSE={rmse:.4f}")
    print("注：岭回归只是下游模型的占位基线；数据来自教学仿真，不应推断真实样品。")

    print("\n=== SG 窗口扫描（单条 clean 谱，三次拟合，步长 1 cm^-1，仅考察几何偏差）===")
    reference_main = peak_metrics(CLEAN_DIAG, X_AXIS, 900.0, 1100.0)
    reference_matrix = peak_metrics(CLEAN_DIAG, X_AXIS, 1150.0, 1350.0)
    print(
        f"local clean FWHM: main={reference_main['fwhm']:.1f} cm^-1, "
        f"matrix={reference_matrix['fwhm']:.1f} cm^-1"
    )
    print(f"{'window':>6s} {'main_height_ret':>16s} {'matrix_height_ret':>18s}")
    for window in range(11, 102, 2):
        smoothed = savgol_filter(CLEAN_DIAG, window, 3)
        main_metrics = peak_metrics(smoothed, X_AXIS, 900.0, 1100.0)
        matrix_metrics = peak_metrics(smoothed, X_AXIS, 1150.0, 1350.0)
        print(
            f"{window:6d} {main_metrics['height'] / reference_main['height']:16.4f} "
            f"{matrix_metrics['height'] / reference_matrix['height']:18.4f}"
        )
    print("当窗口接近对应峰的 FWHM 时，峰高保持率开始明显下降。")


if __name__ == "__main__":
    main()
