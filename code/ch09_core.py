"""第9章共享函数：数据读取、预处理、PLS1、分组交叉验证与适用域。

只依赖 NumPy 与标准库；所有随机过程使用固定种子。
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np

DATA_DIR = Path(__file__).resolve().parent / "ch09_data"

try:
    _trapz = np.trapezoid
except AttributeError:  # NumPy < 2.0
    _trapz = np.trapz


def load_spectra(name: str) -> tuple[list[str], np.ndarray, np.ndarray]:
    """读取宽表 CSV，返回 (sample_id, axis, X)。"""
    path = DATA_DIR / name
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        axis = np.asarray([float(v) for v in header[1:]], dtype=float)
        ids, rows = [], []
        for row in reader:
            ids.append(row[0])
            rows.append([float(v) for v in row[1:]])
    return ids, axis, np.asarray(rows, dtype=float)


def load_samples() -> list[dict]:
    path = DATA_DIR / "samples.csv"
    with path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for row in rows:
        row["ethanol_pct"] = float(row["ethanol_pct"])
        row["replicate"] = int(row["replicate"])
    return rows


def subset(ids: list[str], X: np.ndarray, wanted: list[str]) -> np.ndarray:
    index = {sid: i for i, sid in enumerate(ids)}
    missing = [sid for sid in wanted if sid not in index]
    if missing:
        raise KeyError(f"missing sample ids: {missing[:5]}")
    return X[[index[sid] for sid in wanted]]


def snv(y: np.ndarray) -> np.ndarray:
    sd = float(np.std(y, ddof=1))
    return (y - float(np.mean(y))) / (sd if sd > 1e-12 else 1.0)


def vector_normalise(y: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(y))
    return y / (n if n > 1e-12 else 1.0)


def sg_weights(window: int, order: int, deriv: int, step: float) -> np.ndarray:
    """Savitzky–Golay 线性滤波系数（含导数阶数与步长）。"""
    if window % 2 == 0:
        window += 1
    if window <= order:
        raise ValueError("SG window must be larger than polynomial order")
    half = window // 2
    t = np.arange(-half, half + 1, dtype=float)
    A = np.vander(t, order + 1, increasing=True)
    pinv = np.linalg.pinv(A)  # (order+1, window)
    fact = float(math.factorial(deriv))
    return pinv[deriv] * fact / (step ** deriv)


def sg_filter(y: np.ndarray, window: int, order: int, deriv: int = 0, step: float = 4.0) -> np.ndarray:
    """Savitzky–Golay 滤波/求导。

    sg_weights 返回的系数已按坐标 t=-half..+half 的顺序排列，直接对应
    “左侧样本配左系数”。np.convolve 会把第二个参数反转，导致一阶导数符号
    相反（线性递增信号导数为 -1 而非 +1）。这里用 np.correlate：它不反转
    权重，等价于 np.convolve(padded, w[::-1])，符合 SG 系数的定义。
    """
    w = sg_weights(window, order, deriv, step)
    half = len(w) // 2
    padded = np.pad(np.asarray(y, dtype=float), half, mode="reflect")
    return np.correlate(padded, w, mode="valid")


def poly_baseline(y: np.ndarray, axis: np.ndarray, order: int = 3,
                  iterations: int = 8, asymmetric: float = 0.04) -> np.ndarray:
    """迭代加权多项式基线：峰（基线上方）获得很小权重，背景获得大权重。"""
    xn = (axis - axis[0]) / (axis[-1] - axis[0])
    weights = np.ones_like(y)
    baseline = np.zeros_like(y)
    for _ in range(iterations):
        coef = np.polyfit(xn, y, order, w=weights)
        baseline = np.polyval(coef, xn)
        resid = y - baseline
        weights = np.where(resid > 0, asymmetric, 1.0)
    return y - baseline


def preprocess(X: np.ndarray, *, axis: np.ndarray, baseline: bool = True,
                sg_window: int = 11, sg_order: int = 3, deriv: int = 0,
                normalise: str = "snv") -> np.ndarray:
    """对矩阵逐行预处理。参数应只在训练折内选择，本函数不负责划分。"""
    out = []
    for row in X:
        y = poly_baseline(row, axis, order=3) if baseline else row.copy()
        if sg_window:
            y = sg_filter(y, sg_window, sg_order, deriv, step=float(axis[1] - axis[0]))
        if normalise == "snv":
            y = snv(y)
        elif normalise == "vector":
            y = vector_normalise(y)
        out.append(y)
    return np.asarray(out)


def pls1_fit(X: np.ndarray, y: np.ndarray, n_components: int) -> dict:
    """PLS1（NIPALS），返回回归系数与投影矩阵。"""
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    x_mean = X.mean(axis=0)
    y_mean = float(y.mean())
    Xc = X - x_mean
    yc = y - y_mean
    max_k = min(n_components, X.shape[0] - 1, X.shape[1])
    W, P, q = [], [], []
    for _ in range(max_k):
        w = Xc.T @ yc
        norm = float(np.linalg.norm(w))
        if norm < 1e-12:
            break
        w /= norm
        t = Xc @ w
        tt = float(t @ t)
        if tt < 1e-12:
            break
        p = Xc.T @ t / tt
        qa = float(yc @ t) / tt
        Xc = Xc - np.outer(t, p)
        yc = yc - qa * t
        W.append(w)
        P.append(p)
        q.append(qa)
    if not W:
        return {"B": np.zeros(X.shape[1]), "x_mean": x_mean, "y_mean": y_mean,
                "W": np.zeros((X.shape[1], 0)), "P": np.zeros((X.shape[1], 0)),
                "t_mean": np.zeros(0), "t_scale": np.ones(0), "k": 0}
    W_arr = np.column_stack(W)
    P_arr = np.column_stack(P)
    q_arr = np.asarray(q)
    B = W_arr @ np.linalg.solve(P_arr.T @ W_arr, q_arr)
    # 训练潜空间的尺度必须在训练时固定并随模型保存，预测时复用同一把尺子。
    # 否则 ad_scores 用当前批次的 std 归一化，会让同一批样品在不同批次大小下
    # 得到不同的 T²，且单样本 ddof=1 会产生 NaN。
    # 注意 Xc 在 NIPALS 循环中已被逐步 deflate，必须用原始中心化数据重算潜变量得分。
    T_cal = (X - x_mean) @ W_arr
    t_mean = T_cal.mean(axis=0)
    t_scale = T_cal.std(axis=0, ddof=1)
    t_scale[~np.isfinite(t_scale) | (t_scale < 1e-12)] = 1.0
    return {"B": B, "x_mean": x_mean, "y_mean": y_mean,
            "W": W_arr, "P": P_arr,
            "t_mean": t_mean, "t_scale": t_scale, "k": len(W)}


def pls1_predict(model: dict, X: np.ndarray) -> np.ndarray:
    return (np.asarray(X, dtype=float) - model["x_mean"]) @ model["B"] + model["y_mean"]


def metrics(y: np.ndarray, pred: np.ndarray) -> dict:
    y = np.asarray(y, dtype=float)
    pred = np.asarray(pred, dtype=float)
    resid = pred - y
    sse = float(np.sum(resid ** 2))
    sst = float(np.sum((y - y.mean()) ** 2))
    return {
        "n": int(y.size),
        "rmse": float(np.sqrt(sse / y.size)),
        "mae": float(np.mean(np.abs(resid))),
        "bias": float(np.mean(resid)),
        "r2": float(1.0 - sse / sst) if sst > 1e-12 else float("nan"),
    }


def _inner_select_k(X: np.ndarray, y: np.ndarray, batches: np.ndarray,
                    k_max: int) -> int:
    """在训练折内部用留一批次法选择潜变量数。"""
    uniq = np.unique(batches)
    if uniq.size < 2:
        return min(3, k_max, X.shape[0] - 1)
    best_k, best_rmse = 1, float("inf")
    for k in range(1, min(k_max, X.shape[0] - 1) + 1):
        preds = np.zeros_like(y, dtype=float)
        for b in uniq:
            te = batches == b
            tr = ~te
            model = pls1_fit(X[tr], y[tr], k)
            preds[te] = pls1_predict(model, X[te])
        score = float(np.sqrt(np.mean((preds - y) ** 2)))
        if score < best_rmse - 1e-9:
            best_rmse, best_k = score, k
    return best_k


def group_cv(X: np.ndarray, y: np.ndarray, batches: np.ndarray,
             k_max: int = 10) -> dict:
    """留一批次交叉验证；每个外层折内部重新选择 k 与预处理参数。"""
    preds = np.zeros_like(y, dtype=float)
    chosen = []
    for b in np.unique(batches):
        te = batches == b
        tr = ~te
        k = _inner_select_k(X[tr], y[tr], batches[tr], k_max)
        model = pls1_fit(X[tr], y[tr], k)
        preds[te] = pls1_predict(model, X[te])
        chosen.append(int(k))
    result = metrics(y, preds)
    result["pred"] = preds
    result["k_per_fold"] = chosen
    return result


def ad_scores(model: dict, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Hotelling T²（潜空间）与 Q 残差（重建误差）。

    T² 用【训练集固定尺度】归一化：尺度在 pls1_fit 时保存到 model["t_mean"] /
    model["t_scale"]，预测时复用。这样同一批样品的 T² 不随输入批次大小改变，
    单样本也不会因 ddof=1 而产生 NaN，且训练阈值与测试得分共用同一尺度。
    旧模型（无 t_scale 字段）回退到按当前批次计算，保持向后兼容。
    """
    X = np.asarray(X, dtype=float)
    Xc = X - model["x_mean"]
    if model["W"].size == 0:
        return np.zeros(X.shape[0]), np.sum(Xc ** 2, axis=1)
    T = Xc @ model["W"]
    Q = np.sum((Xc - T @ model["P"].T) ** 2, axis=1)
    if "t_scale" in model and "t_mean" in model:
        t_mean = np.asarray(model["t_mean"], dtype=float)
        t_scale = np.asarray(model["t_scale"], dtype=float)
    else:  # 兼容旧模型
        t_mean = T.mean(axis=0)
        t_scale = T.std(axis=0, ddof=1)
        t_scale = np.where(np.isfinite(t_scale) & (t_scale >= 1e-12), t_scale, 1.0)
    T2 = np.sum(((T - t_mean) / t_scale) ** 2, axis=1)
    return T2, Q


def bootstrap_rmse(y: np.ndarray, pred: np.ndarray, n_boot: int = 2000,
                   seed: int = 2026) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    vals = np.empty(n_boot)
    n = len(y)
    for i in range(n_boot):
        idx = rng.integers(0, n, n)
        vals[i] = np.sqrt(np.mean((pred[idx] - y[idx]) ** 2))
    lo, hi = np.percentile(vals, [2.5, 97.5])
    return float(lo), float(hi)


def peak_metrics(axis: np.ndarray, y: np.ndarray, center: float = 883.0,
                 half: float = 40.0) -> dict:
    mask = (axis >= center - half) & (axis <= center + half)
    if not np.any(mask):
        return {"peak": float("nan"), "fwhm": float("nan"), "area": float("nan")}
    x, v = axis[mask], y[mask]
    idx = int(np.argmax(v))
    peak = float(v[idx])
    half_max = peak / 2.0
    left = idx
    while left > 0 and v[left] > half_max:
        left -= 1
    right = idx
    while right < len(v) - 1 and v[right] > half_max:
        right += 1
    return {
        "peak": peak,
        "fwhm": float(x[right] - x[left]),
        "area": float(_trapz(v, x)),
    }
