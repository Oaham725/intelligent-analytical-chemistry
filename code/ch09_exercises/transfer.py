# -*- coding: utf-8 -*-
"""
第9章 智能谱学：跨仪器拉曼光谱的材料识别与浓度定量
=====================================================

核心问题
--------
1. 在同一台仪器上训练好的模型，换一台仪器还能用吗？
2. 预处理只是"按顺序做几步"吗？顺序换了会怎样？
3. 同一个预处理，对分类和定量是不是都友好？

模拟数据用于比较验证策略、处理顺序与成分数。留出结果用于探索，独立确认需另取仪器。
运行 python code/ch09_exercises/transfer.py --demo
输出在 outputs/：
    results.csv  sensitivity.csv  tradeoff.csv  failures.csv
    fig1_raw_spectra.png  fig2_complexity.png  fig3_domain_gap.png
    fig4_sensitivity.png  fig5_tradeoff.png

换成真实数据
------------
调用 load_real_data("你的数据.csv")。CSV 格式：每行一个样品，
列为各波数点 + instrument + label + concentration。
"""

from __future__ import annotations

import csv
import os
import warnings

import numpy as np
from scipy import sparse
from scipy.signal import savgol_filter
from scipy.sparse.linalg import spsolve
from sklearn.cross_decomposition import PLSRegression
from sklearn.metrics import accuracy_score, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
RNG = np.random.default_rng(20261031)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")


# ===========================================================================
# 1. 造数据：三台仪器看同一批样品
# ===========================================================================
# 三个材料各自的特征拉曼峰 (cm^-1)。峰位取自聚合物常见振动归属。
MATERIALS = {
    "PS 聚苯乙烯": [(1001, 1.00), (1031, 0.55), (1155, 0.32), (1450, 0.40), (1602, 0.60)],
    "PC 聚碳酸酯": [(888, 0.45), (1110, 0.55), (1180, 0.40), (1230, 0.50), (1600, 0.55), (1770, 0.30)],
    "TiO2 锐钛矿": [(399, 0.70), (513, 0.55), (639, 0.85)],
}

# 每台仪器 = 一组"仪器响应"参数。
#   linewidth : 仪器自身谱线宽度 FWHM (cm^-1)。越大分辨率越差 —— 峰变宽、
#               相近双峰并峰，但峰面积守恒（关键：不至于把峰彻底抹掉）
#   shift     : 波数轴校准误差 (cm^-1)，整条谱平移
#   tilt      : 光路/探测器增益随波数倾斜
#   fluor     : 荧光背景强度
#   noise     : 读出噪声标准差
INSTRUMENTS = {
    "A": dict(linewidth=9.0, shift=0.0, tilt=0.0, fluor=0.8, noise=0.008),
    "B": dict(linewidth=18.0, shift=6.0, tilt=0.9, fluor=2.2, noise=0.018),
    "C": dict(linewidth=13.0, shift=-3.5, tilt=-0.6, fluor=1.5, noise=0.012),
}

WAVENUMBER = np.linspace(200.0, 1800.0, 1601)   # 步长 1 cm^-1
PEAK_FWHM = 12.0                                # 真实峰宽
N_PER_CLASS = 40                                # 每台仪器每个材料采 40 条


def _gauss(x, center, fwhm):
    return np.exp(-0.5 * ((x - center) / (fwhm / 2.3548)) ** 2)


def _pure_spectrum(material, concentration, seed):
    """理想拉曼谱：特征峰按浓度缩放 + 样品间微小差异。"""
    rng = np.random.default_rng(seed)
    x = WAVENUMBER
    y = np.zeros_like(x)
    for center, amp in MATERIALS[material]:
        y += amp * concentration * _gauss(x, center + rng.normal(0, 0.4), PEAK_FWHM)
    return y + 0.02 * np.sin(x / 130.0 + rng.uniform(0, 6.28))


def _blur(y, fwhm_inst, fwhm_peak=PEAK_FWHM):
    """有限分辨率 = 与仪器线形卷积。

    观测峰宽满足 FWHM_obs^2 = FWHM_peak^2 + FWHM_inst^2，
    所以额外展宽 = sqrt(FWHM_inst^2 - FWHM_peak^2)。峰变宽、面积守恒。
    """
    if fwhm_inst <= fwhm_peak:
        return y
    sigma = np.sqrt(max(fwhm_inst ** 2 - fwhm_peak ** 2, 0.0)) / 2.3548
    half = int(4 * sigma) + 1
    k = np.arange(-half, half + 1, dtype=float)
    g = np.exp(-0.5 * (k / sigma) ** 2)
    return np.convolve(y, g / g.sum(), mode="same")


def instrument_response(y, spec, seed):
    """把理想谱送进一台具体仪器。"""
    rng = np.random.default_rng(seed)
    x = WAVENUMBER
    y = _blur(y, spec["linewidth"])                                       # 分辨率
    y = np.interp(x, x - spec["shift"], y, left=0, right=0)               # 波数偏移
    y = y + spec["fluor"] * (0.30 * np.exp(-(x - 200) / 850.0) + 0.10)    # 荧光
    y = y * (1.0 + spec["tilt"] * 0.25 * (x - x.mean()) / (x.max() - x.min()))  # 增益
    return y + rng.normal(0, spec["noise"], size=y.shape)                 # 噪声


def make_dataset(n_per_class=N_PER_CLASS):
    X, inst, label, conc = [], [], [], []
    names = list(MATERIALS)
    seed = 0
    for k, spec in INSTRUMENTS.items():
        for lab in names:
            for _ in range(n_per_class):
                seed += 1
                c = RNG.uniform(0.05, 1.0)
                X.append(instrument_response(_pure_spectrum(lab, c, seed), spec, seed + 90000))
                inst.append(k); label.append(lab); conc.append(c)
    return (np.asarray(X), np.asarray(inst), np.asarray(label), np.asarray(conc))


# ---------------------------------------------------------------------------
# 1b. 数据入口：文件对话框 / CSV 读取 / 样本文件导出
# ---------------------------------------------------------------------------
META_COLS = ("instrument", "label", "concentration")


def pick_file_windows(title="请选择拉曼光谱数据文件（CSV）"):
    """调用 Windows 自带的选择文件对话框，不依赖 tkinter。

    这里用 ctypes 直接调 comdlg32.GetOpenFileNameW，是系统 API，
    不需要额外安装任何包；取消选择时返回 None。
    """
    try:
        import ctypes
        from ctypes import wintypes
    except Exception:
        return None

    class OPENFILENAMEW(ctypes.Structure):
        _fields_ = [
            ("lStructSize", wintypes.DWORD), ("hwndOwner", wintypes.HWND),
            ("hInstance", wintypes.HINSTANCE), ("lpstrFilter", wintypes.LPCWSTR),
            ("lpstrCustomFilter", wintypes.LPWSTR), ("nMaxCustFilter", wintypes.DWORD),
            ("nFilterIndex", wintypes.DWORD), ("lpstrFile", wintypes.LPWSTR),
            ("nMaxFile", wintypes.DWORD), ("lpstrFileTitle", wintypes.LPWSTR),
            ("nMaxFileTitle", wintypes.DWORD), ("lpstrInitialDir", wintypes.LPCWSTR),
            ("lpstrTitle", wintypes.LPCWSTR), ("Flags", wintypes.DWORD),
            ("nFileOffset", wintypes.WORD), ("nFileExtension", wintypes.WORD),
            ("lpstrDefExt", wintypes.LPCWSTR), ("lCustData", wintypes.LPARAM),
            ("lpfnHook", wintypes.LPVOID), ("lpTemplateName", wintypes.LPCWSTR),
            ("pvReserved", wintypes.LPVOID), ("dwReserved", wintypes.DWORD),
            ("FlagsEx", wintypes.DWORD),
        ]

    buf = ctypes.create_unicode_buffer(2048)
    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    ofn.lpstrFilter = "CSV 光谱数据 (*.csv)\0*.csv\0所有文件 (*.*)\0*.*\0\0"
    ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    ofn.nMaxFile = 2048
    ofn.lpstrTitle = title
    ofn.lpstrDefExt = "csv"
    ofn.Flags = 0x00080000 | 0x00001000      # 文件必须存在 / 路径必须存在
    try:
        ok = ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(ofn))
    except Exception:
        return None
    return (buf.value or None) if ok else None


def read_spectra_csv(path):
    """读一份 CSV 光谱数据，返回 (X, axis, instrument, label, concentration)。

    文件长这样（Excel 直接能打开）：
        instrument,label,concentration,200,201,202,...,1800
        A,PS 聚苯乙烯,0.42,0.81,0.83,...,0.12
        A,PS 聚苯乙烯,0.77,1.02,...      ...
        B,PC 聚碳酸酯,0.31,...           ...

    规则：
      · 必须有 instrument / label / concentration 三列（顺序任意，大小写不限）
      · 其余每一列是一台仪器的一个波数点，表头就是波数数值
      · 每行一条光谱
    """
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        try:
            header = next(reader)
        except StopIteration:
            raise ValueError("文件是空的。")
        rows = [r for r in reader if r and any(c.strip() for c in r)]

    head = [h.strip() for h in header]
    lower = [h.lower() for h in head]
    missing = [c for c in META_COLS if c not in lower]
    if missing:
        raise ValueError(
            f"表头缺少列：{missing}\n"
            f"要求前三列必须是 instrument, label, concentration，其余列是波数。\n"
            f"你这份文件的表头前 6 项是：{head[:6]}")

    meta_idx = {c: lower.index(c) for c in META_COLS}
    spec_idx = [i for i in range(len(head)) if i not in meta_idx.values()]
    if not spec_idx:
        raise ValueError("除了三列标签以外，没有任何波数列。")
    axis = np.array([float(head[i]) for i in spec_idx], dtype=float)
    order = np.argsort(axis)                 # 有的仪器导出是降序，统一成升序
    axis = axis[order]
    spec_idx = [spec_idx[i] for i in order]

    X = np.array([[float(r[i]) for i in spec_idx] for r in rows], dtype=float)
    inst = np.array([r[meta_idx["instrument"]].strip() for r in rows])
    label = np.array([r[meta_idx["label"]].strip() for r in rows])
    conc = np.array([float(r[meta_idx["concentration"]]) for r in rows])

    # 波数轴与本章的标准网格（200–1800 cm^-1，1601 点）不一致时，线性插值对齐
    if X.shape[1] != len(WAVENUMBER) or not np.allclose(axis, WAVENUMBER, atol=1e-6):
        print(f"      波数轴为 {axis.min():.0f}–{axis.max():.0f} cm^-1、{len(axis)} 点，"
              f"已插值到统一网格（{len(WAVENUMBER)} 点）")
        X = np.vstack([np.interp(WAVENUMBER, axis, row) for row in X])
    return X, WAVENUMBER, inst, label, conc


def export_demo_csv(path):
    """把内置模拟数据导出成一份 CSV，供"文件选择"体验与模板参考。"""
    X, inst, label, conc = make_dataset()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(list(META_COLS) + [f"{x:.0f}" for x in WAVENUMBER])
        for i in range(len(X)):
            w.writerow([inst[i], label[i], f"{conc[i]:.4f}"]
                       + [f"{v:.3f}" for v in X[i]])
    return path


def load_real_data(path=None, use_dialog=False):
    """数据总入口。

    优先级：显式传入的 path > 文件对话框 > 内置模拟数据
    返回值统一为 (X, inst, label, conc)，外加一个来源说明字符串。
    """
    if path is None and use_dialog:
        print("      正在打开文件选择窗口……（直接关掉窗口则使用内置模拟数据）")
        path = pick_file_windows()

    if path:
        X, _, inst, label, conc = read_spectra_csv(path)
        print(f"      已加载：{os.path.basename(path)}")
        print(f"      共 {len(X)} 条光谱，{len(np.unique(inst))} 台仪器，"
              f"{len(np.unique(label))} 类样品")
        return X, inst, label, conc, f"文件 {os.path.basename(path)}"

    print("      未选择文件，改用内置模拟数据（三台仪器 × 三个材料 × 40 条）")
    X, inst, label, conc = make_dataset()
    return X, inst, label, conc, "内置模拟数据"



# ===========================================================================
# 2. 预处理
# ===========================================================================
def baseline_als(y, lam=1e5, p=0.005, niter=8):
    """非对称最小二乘基线校正：反复拟合一条贴着谱图下沿走的平滑曲线，再减掉。

    lam 越大基线越硬（越不肯跟着峰走）；p 越小越倾向于把峰当信号保留。
    """
    n = len(y)
    D = sparse.diags([1, -2, 1], [0, -1, -2], shape=(n, n - 2))
    H = lam * D.dot(D.transpose())
    w = np.ones(n)
    z = y.copy()
    for _ in range(niter):
        z = spsolve(sparse.spdiags(w, 0, n, n) + H, w * y)
        w = p * (y > z) + (1 - p) * (y < z)
    return y - z


def preprocess(X, baseline=True, smooth=True, normalize=True,
               window=15, smooth_first=False):
    """对一批光谱做预处理。

    关键参数 smooth_first：
        False（默认，也是多数人的习惯）-> 先减基线，再平滑
        True                          -> 先平滑，再减基线

    两者在单仪器随机划分上几乎没差别，在跨仪器上差别极大。
    原因：基线是建立在含噪谱上的，噪声的不对称会让拟合出的基线逐样品漂移；
    这种误差异是低频的，后面再平滑根本去不掉，反而被完整保留下来。
    """
    Xp = np.asarray(X, dtype=float).copy()
    w = window if window % 2 == 1 else window + 1

    def _smooth(A):
        return savgol_filter(A, w, 3, axis=1)

    def _base(A):
        return np.vstack([baseline_als(r) for r in A])

    if smooth_first:
        if smooth:
            Xp = _smooth(Xp)
        if baseline:
            Xp = _base(Xp)
    else:
        if baseline:
            Xp = _base(Xp)
        if smooth:
            Xp = _smooth(Xp)

    if normalize:
        # 矢量归一化：每条谱除以自身长度，消掉激光功率/聚焦/光程差异。
        # 注意：它同时删掉了"绝对强度"，而浓度信息正藏在绝对强度里。
        Xp = Xp / (np.linalg.norm(Xp, axis=1, keepdims=True) + 1e-12)
    return Xp


# ===========================================================================
# 3. 模型
# ===========================================================================
def fit_pls_da(Xtr, ytr, Xte, n_components=8):
    """PLS-DA：把类别做成 0/1 矩阵，用偏最小二乘回归拟合，取最大值那列当预测。

    PLS = 偏最小二乘。它同时压缩 X 和 Y，找"既变化大、又跟 Y 相关"的方向，
    所以比全谱回归稳，也比 PCA 更贴近预测目标。
    """
    classes = np.unique(ytr)
    Y = np.zeros((len(ytr), len(classes)))
    for i, c in enumerate(classes):
        Y[ytr == c, i] = 1.0
    pls = PLSRegression(n_components=n_components, scale=False).fit(Xtr, Y)
    return classes[np.argmax(pls.predict(Xte), axis=1)]


def fit_mlp(Xtr, ytr, Xte, seed=0):
    """MLP：多层感知机，最朴素的前馈神经网络，作非线性对照。"""
    sc = StandardScaler().fit(Xtr)
    clf = MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=1500,
                        random_state=seed, early_stopping=True)
    clf.fit(sc.transform(Xtr), ytr)
    return clf.predict(sc.transform(Xte))


def fit_pls_reg(Xtr, ytr, Xte, n_components=10):
    """PLS 回归：定量任务，输出浓度。"""
    pls = PLSRegression(n_components=n_components, scale=False).fit(Xtr, ytr)
    return pls.predict(Xte).ravel()


# ===========================================================================
# 4. 评估
# ===========================================================================
def random_split_score(Xc, Xr, label, conc):
    """随机划分：所有仪器混在一起随机抽 30% 做测试。最常见的做法。"""
    idx = np.arange(len(Xc))
    tr, te = train_test_split(idx, test_size=0.3, random_state=42, stratify=label)
    return dict(
        acc=accuracy_score(label[te], fit_pls_da(Xc[tr], label[tr], Xc[te])),
        acc_mlp=accuracy_score(label[te], fit_mlp(Xc[tr], label[tr], Xc[te])),
        rmse=float(np.sqrt(mean_squared_error(conc[te],
                                              fit_pls_reg(Xr[tr], conc[tr], Xr[te])))),
    )


def cross_instrument_score(Xc, Xr, inst, label, conc):
    """跨仪器：留一整台仪器不参与训练，只用它测试。

    这模拟"在新实验室、新机器上部署"，是对未来使用条件更诚实的估计。
    """
    detail = {}
    for held in INSTRUMENTS:
        tr, te = inst != held, inst == held
        pred = fit_pls_da(Xc[tr], label[tr], Xc[te])
        cp = fit_pls_reg(Xr[tr], conc[tr], Xr[te])
        detail[held] = dict(
            acc=accuracy_score(label[te], pred),
            acc_mlp=accuracy_score(label[te], fit_mlp(Xc[tr], label[tr], Xc[te])),
            rmse=float(np.sqrt(mean_squared_error(conc[te], cp))),
            r2=float(r2_score(conc[te], cp)),
            pred=pred, true=label[te], conc_true=conc[te], conc_pred=cp)
    return detail


def sensitivity(X, inst, label):
    """敏感性分析：预处理顺序和参数怎样改变结论。"""
    configs = [
        ("原始谱（什么都不做）", dict(baseline=False, smooth=False, normalize=False)),
        ("只平滑（不归一化）", dict(baseline=False, smooth=True, normalize=False)),
        ("只减基线（不归一化）", dict(baseline=True, smooth=False, normalize=False)),
        ("基线→归一化", dict(baseline=True, smooth=False, normalize=True)),
        ("基线→平滑→归一化（默认顺序）", dict(normalize=True, smooth_first=False)),
        ("平滑→基线→归一化（先平滑）", dict(normalize=True, smooth_first=True)),
    ]
    rows = []
    for name, kw in configs:
        Xc = preprocess(X, **kw)
        reg_kw = dict(kw, normalize=False)   # 定量任务一律保留绝对强度
        Xr = preprocess(X, **reg_kw)
        zeros = np.zeros(len(label))         # 敏感性分析只看分类
        rnd = random_split_score(Xc, Xr, label, zeros)
        det = cross_instrument_score(Xc, Xr, inst, label, zeros)
        per = [det[k]["acc"] for k in "ABC"]
        rows.append(dict(
            config=name,
            random_acc=round(rnd["acc"], 4),
            cross_mean=round(float(np.mean(per)), 4),
            cross_worst=round(float(np.min(per)), 4),
            per_inst=" / ".join(f"{a:.3f}" for a in per)))
        print(f"      {name:26s} 随机划分={rnd['acc']:.3f}   "
              f"跨仪器 平均={np.mean(per):.3f} 最差={np.min(per):.3f}")
    return rows


def complexity_curve(X, inst, label, comps=(2, 3, 4, 5, 6, 8, 10, 12, 15)):
    """模型复杂度扫描：PLS 取几个成分，跨仪器还撑得住？

    这是全篇最关键的一张图。随机划分那条线永远是 100%，
    跨仪器那条线在某个成分数之后突然塌下去 —— 塌下去的地方，
    就是模型开始拟合"仪器差异"而不是"化学差异"的地方。
    """
    rows = []
    for sf, tag in [(False, "基线→平滑→归一化"), (True, "平滑→基线→归一化")]:
        Xp = preprocess(X, normalize=True, smooth_first=sf)
        for nc in comps:
            idx = np.arange(len(Xp))
            tr, te = train_test_split(idx, test_size=0.3, random_state=42, stratify=label)
            rnd = accuracy_score(label[te], fit_pls_da(Xp[tr], label[tr], Xp[te], n_components=nc))
            per = []
            for held in INSTRUMENTS:
                a, b = inst != held, inst == held
                per.append(accuracy_score(label[b], fit_pls_da(Xp[a], label[a], Xp[b],
                                                              n_components=nc)))
            rows.append(dict(pipeline=tag, n_components=nc,
                             random_acc=round(rnd, 4),
                             cross_mean=round(float(np.mean(per)), 4),
                             cross_worst=round(float(np.min(per)), 4),
                             per_inst=" / ".join(f"{v:.3f}" for v in per)))
            print(f"      {tag:16s} 成分数={nc:2d}  随机划分={rnd:.3f}   跨仪器平均={np.mean(per):.3f}"
                  f"  最差={np.min(per):.3f}")
    return rows


def normalization_tradeoff(X, inst, label, conc):
    """归一化的两面性：分类变好，定量变差。"""
    out = []
    for tag, norm in [("不做归一化", False), ("做归一化", True)]:
        Xp = preprocess(X, normalize=norm, smooth_first=True)
        accs, rmses = [], []
        for held in INSTRUMENTS:
            tr, te = inst != held, inst == held
            accs.append(accuracy_score(label[te], fit_pls_da(Xp[tr], label[tr], Xp[te])))
            rmses.append(float(np.sqrt(mean_squared_error(
                conc[te], fit_pls_reg(Xp[tr], conc[tr], Xp[te])))))
        out.append(dict(normalize=tag, mean_acc=round(float(np.mean(accs)), 4),
                        mean_rmse=round(float(np.mean(rmses)), 4)))
        print(f"      {tag:8s} 分类准确率={np.mean(accs):.3f}   定量 RMSE={np.mean(rmses):.3f}")
    return out


# ===========================================================================
# 5. 主程序
# ===========================================================================
def main(data_path=None, use_dialog=True):
    os.makedirs(OUT, exist_ok=True)
    line = "=" * 78
    print(line); print("第9章 智能谱学：跨仪器拉曼识别与定量"); print(line)

    print("\n[1/7] 读取数据")
    X, inst, label, conc, source = load_real_data(data_path, use_dialog=use_dialog)
    print(f"      X.shape = {X.shape}   数据来源：{source}")
    print(f"      仪器 = {sorted(set(inst))}   类别 = {sorted(set(label))}")

    print("\n[2/7] 预处理顺序与参数敏感性（分类准确率）")
    sens = sensitivity(X, inst, label)

    print("\n[3/7] 模型复杂度扫描（PLS 取几个成分，跨仪器还撑得住）")
    comp = complexity_curve(X, inst, label)

    print("\n[4/7] 默认顺序下的两种评估方式")
    Xc = preprocess(X, normalize=True, smooth_first=False)
    Xr = preprocess(X, normalize=False, smooth_first=False)
    rnd = random_split_score(Xc, Xr, label, conc)
    det = cross_instrument_score(Xc, Xr, inst, label, conc)
    results = [
        dict(scheme="随机划分(同仪器混采)", model="PLS-DA", task="分类", metric="accuracy",
             value=round(rnd["acc"], 4), note="测试集含与训练同仪器的样品"),
        dict(scheme="随机划分(同仪器混采)", model="MLP", task="分类", metric="accuracy",
             value=round(rnd["acc_mlp"], 4), note="测试集含与训练同仪器的样品"),
        dict(scheme="随机划分(同仪器混采)", model="PLS", task="定量", metric="RMSE",
             value=round(rnd["rmse"], 4), note="浓度范围 0.05-1.0"),
    ]
    for held in INSTRUMENTS:
        d = det[held]
        results += [
            dict(scheme=f"跨仪器(留{held}做测试)", model="PLS-DA", task="分类",
                 metric="accuracy", value=round(d["acc"], 4), note=f"训练集剔除仪器{held}"),
            dict(scheme=f"跨仪器(留{held}做测试)", model="MLP", task="分类",
                 metric="accuracy", value=round(d["acc_mlp"], 4), note=f"训练集剔除仪器{held}"),
            dict(scheme=f"跨仪器(留{held}做测试)", model="PLS", task="定量",
                 metric="RMSE", value=round(d["rmse"], 4), note=f"R2={d['r2']:.3f}"),
        ]
    for r in results:
        print(f"      {r['scheme']:24s} {r['model']:6s} {r['metric']:8s} = {r['value']}")

    print("\n[5/7] 只改预处理顺序，同一项评估重做")
    Xc2 = preprocess(X, normalize=True, smooth_first=True)
    Xr2 = preprocess(X, normalize=False, smooth_first=True)
    det2 = cross_instrument_score(Xc2, Xr2, inst, label, conc)
    for held in INSTRUMENTS:
        print(f"      跨仪器(留{held})  默认顺序={det[held]['acc']:.3f}  ->  "
              f"先平滑={det2[held]['acc']:.3f}")

    print("\n[6/7] 归一化的两面性（先平滑时）")
    trade = normalization_tradeoff(X, inst, label, conc)

    worst = min(det, key=lambda k: det[k]["acc"])
    d = det[worst]
    wrong = np.where(d["pred"] != d["true"])[0]
    failures = [dict(index=int(i), true_label=str(d["true"][i]), pred_label=str(d["pred"][i]),
                     true_conc=round(float(d["conc_true"][i]), 3),
                     pred_conc=round(float(d["conc_pred"][i]), 3)) for i in wrong]
    print(f"\n      最差跨仪器（留{worst}）失败样本：{len(failures)} / {len(d['true'])} 条")

    _dump("results.csv", results)
    _dump("sensitivity.csv", sens)
    _dump("tradeoff.csv", trade)
    _dump("complexity.csv", comp)
    if failures:
        _dump("failures.csv", failures)

    print("\n[7/7] 画图")
    plot_all(X, inst, label, det, det2, sens, trade, comp)

    print(f"\n完成，结果在 {OUT}")
    print(line)
    print("怎么读这些数字：")
    print("  · 混合仪器随机划分不能估计新仪器误差")
    print("  · 逐台留出显示本次模拟中的仪器差异")
    print("  · 预处理不是清单，顺序和参数都会改变结论；每一步都要单独验证")
    return results, sens, trade, comp


def _dump(name, rows):
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)


# ===========================================================================
# 6. 画图
# ===========================================================================
def plot_all(X, inst, label, det, det2, sens, trade, comp):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    for cand in ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf"]:
        if os.path.exists(cand):
            font_manager.fontManager.addfont(cand)
            plt.rcParams["font.family"] = font_manager.FontProperties(fname=cand).get_name()
            break
    plt.rcParams.update({"axes.unicode_minus": False, "axes.edgecolor": "#CCD3DD",
                         "axes.linewidth": 0.8, "xtick.color": "#4A5568",
                         "ytick.color": "#4A5568", "axes.labelcolor": "#1F2937",
                         "figure.dpi": 220})
    NAVY, RED, GREEN, GREY = "#02367B", "#C0392B", "#2E8B57", "#8A8F98"

    # --- 图1：三台仪器的原始谱 ---
    fig, ax = plt.subplots(figsize=(8.2, 3.7))
    target = list(MATERIALS)[0]
    for k, color in zip("ABC", [NAVY, RED, GREEN]):
        m = (inst == k) & (label == target)
        ax.plot(WAVENUMBER, X[m][0], lw=1.1, color=color, label=f"仪器 {k}")
    ax.set_xlabel("波数 / cm$^{-1}$"); ax.set_ylabel("拉曼强度 / 任意单位")
    ax.set_title(f"同一类材料（{target}）在三台仪器上的原始谱", fontsize=12, color=NAVY)
    ax.legend(frameon=False, fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig1_raw_spectra.png"),
                bbox_inches="tight", facecolor="white"); plt.close(fig)

    # --- 图2：模型复杂度曲线（核心图）---
    fig, ax = plt.subplots(figsize=(8.4, 4.0))
    for tag, color, mk in [("基线→平滑→归一化", RED, "o"), ("平滑→基线→归一化", GREEN, "s")]:
        sub = [c for c in comp if c["pipeline"] == tag]
        ax.plot([c["n_components"] for c in sub], [c["cross_worst"] for c in sub],
                marker=mk, ms=5.5, lw=1.8, color=color, label=f"跨仪器最差（{tag}）")
    sub0 = [c for c in comp if c["pipeline"] == "基线→平滑→归一化"]
    ax.plot([c["n_components"] for c in sub0], [c["random_acc"] for c in sub0],
            ls="--", lw=1.6, color=GREY, label="随机划分（两种顺序都一样）")
    ax.axhline(1 / 3, ls=":", lw=1, color="#B0B7C3")
    ax.text(15, 1 / 3 - 0.05, "瞎猜 33%", fontsize=8.5, color=GREY, ha="right")
    ax.set_xlabel("PLS 成分数（模型复杂度）"); ax.set_ylabel("材料识别准确率")
    ax.set_ylim(0, 1.1); ax.set_xticks(sorted({c["n_components"] for c in comp}))
    ax.set_title("PLS 成分数与不同划分下的准确率",
                 fontsize=12, color=NAVY)
    ax.legend(frameon=False, fontsize=8.8, loc="lower left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig2_complexity.png"),
                bbox_inches="tight", facecolor="white"); plt.close(fig)

    # --- 图3：随机划分 vs 跨仪器 ---
    fig, ax = plt.subplots(figsize=(8.2, 3.7))
    vals = [sens[3]["random_acc"]] + [det[k]["acc"] for k in "ABC"]
    bars = ["随机划分\n(同仪器混采)", "跨仪器\n留 A", "跨仪器\n留 B", "跨仪器\n留 C"]
    b = ax.bar(bars, vals, color=[GREY] + [NAVY] * 3, width=0.55)
    for rect, v in zip(b, vals):
        ax.text(rect.get_x() + rect.get_width() / 2, v + 0.02, f"{v:.1%}",
                ha="center", fontsize=13, color="#1F2937", fontweight="bold")
    ax.axhline(1 / 3, ls="--", lw=1, color="#B0B7C3")
    ax.text(3.45, 1 / 3 + 0.025, "随机猜 = 33%", fontsize=9, color=GREY, ha="right")
    ax.set_ylim(0, 1.14); ax.set_ylabel("材料识别准确率")
    ax.set_title("混合随机划分与逐台留出", fontsize=12, color=NAVY)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig3_domain_gap.png"),
                bbox_inches="tight", facecolor="white"); plt.close(fig)

    # --- 图4：敏感性分析 ---
    fig, ax = plt.subplots(figsize=(10.6, 4.0))
    names = [s["config"] for s in sens]
    xpos = np.arange(len(names)); w = 0.38
    ax.bar(xpos - w / 2, [s["random_acc"] for s in sens], w, color=GREY, label="随机划分")
    ax.bar(xpos + w / 2, [s["cross_worst"] for s in sens], w, color=NAVY,
           label="跨仪器（最差那台）")
    for i, s in enumerate(sens):
        ax.text(i + w / 2, s["cross_worst"] + 0.02, f"{s['cross_worst']:.0%}",
                ha="center", fontsize=9.5, color="#1F2937")
    ax.axhline(1 / 3, ls="--", lw=1, color="#B0B7C3")
    ax.set_xticks(xpos, names, rotation=16, ha="right", fontsize=9)
    ax.set_ylim(0, 1.18); ax.set_ylabel("准确率")
    ax.set_title("不同预处理方案的分类准确率",
                 fontsize=12, color=NAVY)
    ax.legend(frameon=False, fontsize=9.5, loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig4_sensitivity.png"),
                bbox_inches="tight", facecolor="white"); plt.close(fig)

    # --- 图5：归一化的两面性 ---
    fig, ax = plt.subplots(figsize=(6.5, 4.35))
    xpos = np.arange(2); w = 0.33
    accs = [t["mean_acc"] for t in trade]
    rmses = [t["mean_rmse"] for t in trade]
    ax.bar(xpos - w / 2, accs, w, color=NAVY, label="分类准确率（越高越好）")
    ax.bar(xpos + w / 2, rmses, w, color=RED, label="定量 RMSE（越低越好）")
    for i, (a, r) in enumerate(zip(accs, rmses)):
        ax.text(i - w / 2, a + 0.02, f"{a:.0%}", ha="center", fontsize=11)
        ax.text(i + w / 2, r + 0.02, f"{r:.3f}", ha="center", fontsize=11)
    ax.set_xticks(xpos, [t["normalize"] for t in trade])
    ax.set_title("矢量归一化对分类和定量的影响", fontsize=12, color=NAVY)
    ax.legend(frameon=False, fontsize=9.5, loc="upper right")
    ax.set_ylim(0, max(max(accs), max(rmses)) * 1.38)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig5_tradeoff.png"),
                bbox_inches="tight", facecolor="white"); plt.close(fig)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(
        description="第9章：跨仪器拉曼识别与定量",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""常用方式：
  python transfer.py                     打开文件选择窗口挑数据（取消则用模拟数据）
  python transfer.py --demo              不做任何交互，直接用内置模拟数据
  python transfer.py --data 我的数据.csv   直接指定文件
  python transfer.py --export-demo 样本.csv  导出一份示例数据文件
""")
    ap.add_argument("--data", default=None, help="CSV 数据文件路径")
    ap.add_argument("--demo", action="store_true", help="直接用内置模拟数据，不弹窗")
    ap.add_argument("--export-demo", default=None, metavar="PATH",
                    help="导出示例 CSV 后退出")
    args = ap.parse_args()

    if args.export_demo:
        p = export_demo_csv(args.export_demo)
        print(f"已导出示例数据：{os.path.abspath(p)}")
        print(f"大小约 {os.path.getsize(p)/1024/1024:.1f} MB")
    else:
        use_dialog = not args.demo and not args.data
        main(data_path=args.data, use_dialog=use_dialog)
