# -*- coding: utf-8 -*-
"""第14章代码练习：仪器标准化、校准迁移与FAIR数据

任务：实现 DS/PDS 校准迁移，以及「样品—仪器—处理—模型」元数据检查器。

运行方式：python code/ch14.py

作者（第14章共建小组）：徐笛、方蓝媚、杨丹丹、毕诗雨、魏淼

说明：
- 所有合成数据仅用于验证接口；换用真实数据时必须保留样品/批次分组。

【毕诗雨：独立验证与可解释性修订说明】
在原实现基础上做了最小范围的正确性修复并补充结果解释注释（原函数名与签名保持兼容）：
1. 修复 PDS 测试集泄漏：新增 apply_pds()，测试集严格应用传递集学到的 Fs，不再用 Xm_te 重新拟合局部系数；
2. 重写 random_split_vs_independent()：「独立目标域」改为仪器状态真实漂移的新批次样品，不再向原测试光谱人为加噪；
3. 收紧 MetadataValidator：核对非空字段、单位与模型一致、波长数值范围与模型一致、时间非未来、模型版本一致，
   并支持传入 spectrum 或 expected_checksum 核对 SHA-256 与实际数据一致；
4. main() 使用局部固定种子 rng_local，元数据采集时间用固定值，保证同进程多次运行及跨时间运行结果与 FAIR 哈希可复现；
5. 「通道级残差诊断」同时给出迁移前差谱与迁移后标准化残差（原版用未迁移的 Xs_te-Xm_te 却标为迁移不良区间）。

【运行结果解释导读（毕诗雨）】
- 为什么 PDS 优于 DS：本数据从仪器差异含非线性波长轴漂移 warp(λ)（1.5·sin 型通道级漂移）与随波长变化的慢变增益 scale(λ)。
  全局 DS 用未正则化 lstsq 在 n_transfer=40 < p=100 的欠定条件下估计全谱映射，跨波段系数把局部漂移与噪声混在一起；
  PDS 每个通道只用邻近 window 个通道做带截距的局部回归，自由度小、能直接吸收局部截距偏移，因此对局部波长依赖差异更贴合。
  注意两个边界：① 若 PDS 在测试集用 Xm_te 重拟合系数（原版 bug），指标会被高估（泄漏 RMSEP 0.00635 虚低于无泄漏修复后的 0.00810）；
  ② 本合成光谱三个峰共享同一浓度因子 y（信号接近秩 1），全局平滑成分占比大，因此简单的斜率—偏差 SBC 也很强。
- RMSEP/MAE/R² 各说明什么：RMSEP 对大误差样品敏感（平方惩罚），MAE 反映典型样品偏差；bias²/MSE 表示误差中系统性偏倚占比。
  R² 以测试集浓度方差为参照——本案例不迁移基线 R²=0.9678 看似很高，但 bias=+0.0485 解释了均方误差的 96.3%（几乎纯系统偏倚），
  说明高 R² 不能替代 bias 与残差结构检查。
- 残差结构反映何种失效：迁移前差谱包含整体增益与基线偏移；斜率—偏差只修预测值仿射关系，对局部波长漂移引起的高/低浓度段差异修正有限；
  通道级残差必须看「迁移后光谱 − 主仪器光谱」的残差分布，不能用未迁移的 Xs_te−Xm_te 冒充迁移后失效定位。
- 本实现针对 Issue #56 完成以下要点：
  1. 合成「主—从」仪器存在真实差异（全局强度缩放 + 局部波长漂移 + 基线/噪声偏差）的 NIR 数据，
     不再是把从仪器简单当作主仪器加噪声；
  2. 实现 PLS-1、斜率—偏差(SBC)、全局 DS、分段 PDS 四种方法；
  3. 使用「未参与迁移拟合」的独立目标域测试集（独立日期 + 未参与传递的样品）；
  4. 输出 RMSEP、MAE、R²、残差结构与逐样品预测；
  5. 实现严格元数据检查器：字段存在性之外，还校验单位、时间、波长范围、SHA-256 与模型版本；
  6. 实现回归系数转换 b_S = F·b_M（正文 14.4.4），把光谱变换折叠进系数；
  7. 增加「随机划分 vs 独立目标域划分」对照（正文 14.4.5），展示随机划分会高估迁移性能。
"""

import hashlib
import json
from datetime import datetime
from dataclasses import dataclass

import numpy as np



# =====================================================================
# 0. 合成具有真实主—从差异的 NIR 数据
# =====================================================================
def synthesize_nir(n_samples=60, n_channels=100, seed=42):
    """生成一对主/从仪器的近红外光谱，模拟三类真实仪器差异：

    1) 全局平滑差异（global smooth difference）：整体强度缩放 + 乘性基线漂移；
    2) 局部波长依赖差异（local wavelength-dependent）：波长轴非线性漂移 + 局部畸变；
    3) 输出偏差（output offset）：加性基线 + 独立噪声。

    返回：
      X_master : (n, p) 主仪器传递样品
      X_slave  : (n, p) 从仪器对同一批传递样品的响应
      wavelength : (p,) 波长轴(nm)
      y         : (n,)  合成浓度真值（用于定量建模）
    """
    rng_local = np.random.default_rng(seed)
    wavelength = np.linspace(1100, 2500, n_channels)  # NIR 区间

    # 三个高斯吸收峰构成光谱主体
    centers = [1400.0, 1700.0, 2100.0]
    widths = [120.0, 90.0, 150.0]
    amps = [0.7, 0.5, 0.9]
    basis = np.zeros((n_samples, n_channels))
    for c, w, a in zip(centers, widths, amps):
        basis += a * np.exp(-0.5 * ((wavelength - c) / w) ** 2)[None, :]

    # 浓度真值驱动吸收强度（线性 Lambert-Beer 关系）
    y = rng_local.uniform(0.1, 1.0, size=(n_samples, 1))
    X_master = basis * y + rng_local.normal(scale=0.01, size=(n_samples, n_channels))

    # ---- 从仪器：三类差异叠加 ----
    # (1) 全局平滑差异：强度缩放 + 慢变乘性漂移
    scale = 1.05 + 0.03 * np.sin(2 * np.pi * wavelength / wavelength.max())
    X_slave = X_master * scale[None, :]

    # (2) 局部波长依赖差异：波长轴非线性漂移（用插值实现局部峰位偏移）
    warp = 1.5 * np.sin(np.pi * wavelength / wavelength.max())  # 通道级漂移量
    idx_master = np.arange(n_channels)
    for i in range(n_samples):
        idx_warped = idx_master + warp  # 从仪器上的等效通道位置
        # 对每个样品做局部插值，模拟峰位随波长非线性漂移
        X_slave[i] = np.interp(idx_master, idx_warped, X_slave[i])

    # (3) 输出偏差：加性基线 + 独立噪声
    X_slave += 0.02 + 0.01 * (wavelength - wavelength.min()) / np.ptp(wavelength)
    X_slave += rng_local.normal(scale=0.03, size=(n_samples, n_channels))

    return X_master, X_slave, wavelength, y.ravel()


X_master, X_slave, wavelength, y = synthesize_nir()


# =====================================================================
# 1. 元数据检查器（严格校验）
# =====================================================================
@dataclass
class MetadataValidator:
    """严格元数据检查器（毕诗雨加固版）：格式与数值/语义/数据一致性一起校验。

    原版只查格式导致 'f'*64 假哈希、('abc','def') 字符串波长、可见光波长范围、
    未来时间戳、空字符串 preprocess 等 11 类非法输入全部漏过；本版默认针对
    本模型的吸光度单位 absorbance、波长范围 (1100, 2500) nm 与版本 ch14-v1.0 核对。
    若传入 spectrum 或 expected_checksum，还会把 checksum 与真实数据 SHA-256 比对。
    """

    REQUIRED_FIELDS = {
        'sample_id', 'instrument', 'unit', 'preprocess', 'checksum',
        'timestamp', 'wavelength_range', 'model_version',
    }
    VALID_UNITS = {'absorbance', 'a.u.'}

    def __init__(self, metadata: dict, spectrum=None, expected_checksum=None,
                 expected_unit='absorbance', expected_wavelength_range=(1100.0, 2500.0),
                 expected_model_version='ch14-v1.0', expected_preprocess=None,
                 reference_time='2026-12-31T23:59:59'):
        self.metadata = metadata
        self.spectrum = spectrum
        self.expected_checksum = expected_checksum
        self.expected_unit = expected_unit
        self.expected_wavelength_range = expected_wavelength_range
        self.expected_model_version = expected_model_version
        self.expected_preprocess = expected_preprocess
        self.reference_time = reference_time
        self.errors = []

    def validate(self) -> bool:
        self.errors = []
        if not isinstance(self.metadata, dict):
            self.errors.append("metadata 必须是 dict")
            return False

        # (a) 字段存在性 + 关键字符串字段非空
        missing = self.REQUIRED_FIELDS - set(self.metadata)
        if missing:
            self.errors.append(f"缺失字段: {sorted(missing)}")
            return False
        for k in ('sample_id', 'instrument', 'preprocess'):
            v = self.metadata.get(k)
            if not isinstance(v, str) or not v.strip():
                self.errors.append(f"{k} 必须是非空字符串")
        if (self.expected_preprocess is not None
                and self.metadata.get('preprocess') != self.expected_preprocess):
            self.errors.append(f"预处理 {self.metadata.get('preprocess')!r} 与模型要求 {self.expected_preprocess!r} 不符")

        # (b) 单位：必须为合法吸光度单位且与模型训练单位一致
        unit = self.metadata.get('unit')
        if unit not in self.VALID_UNITS or unit != self.expected_unit:
            self.errors.append(f"单位与模型不符: {unit!r} (模型要求 {self.expected_unit!r})")

        # (c) 时间戳：ISO 格式且不得晚于验证基准时间（拦截未来时间）
        ts = self.metadata.get('timestamp')
        if not isinstance(ts, str):
            self.errors.append(f"时间戳必须是 ISO8601 字符串: {ts!r}")
        else:
            try:
                dt = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S")
                ref = datetime.strptime(self.reference_time, "%Y-%m-%dT%H:%M:%S")
                if dt > ref:
                    self.errors.append(f"时间戳晚于验证基准时间 {self.reference_time}: {ts!r}")
            except ValueError:
                self.errors.append(f"时间戳格式非法(需 YYYY-MM-DDTHH:MM:SS): {ts!r}")

        # (d) 波长范围：必须是有限数值、min<max，且与模型标定波长范围一致
        wr = self.metadata.get('wavelength_range')
        is_num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and np.isfinite(x)
        if (not isinstance(wr, (tuple, list)) or len(wr) != 2
                or not all(is_num(x) for x in wr)):
            self.errors.append(f"波长范围必须为两个有限数值 [min, max]: {wr!r}")
        elif wr[0] >= wr[1]:
            self.errors.append(f"波长范围需满足 min<max: {wr!r}")
        else:
            emin, emax = self.expected_wavelength_range
            if abs(wr[0] - emin) > 1e-6 or abs(wr[1] - emax) > 1e-6:
                self.errors.append(f"波长范围 {tuple(wr)} 与模型范围 {(emin, emax)} 不一致")

        # (e) checksum：64 位十六进制格式 + 与真实光谱/期望摘要核对
        cs = self.metadata.get('checksum')
        if (not isinstance(cs, str) or len(cs) != 64
                or any(ch not in '0123456789abcdefABCDEF' for ch in cs)):
            self.errors.append(f"checksum 非法(需 64 位 SHA-256 十六进制): {cs!r}")
        else:
            target = self.expected_checksum
            if target is None and self.spectrum is not None:
                target = compute_checksum(self.spectrum)
            if target is not None and cs.lower() != target.lower():
                self.errors.append("checksum 与对应数据/光谱的实际 SHA-256 不一致")

        # (f) 模型版本：必须与当前模型版本一致
        mv = self.metadata.get('model_version')
        if mv != self.expected_model_version:
            self.errors.append(f"model_version={mv!r} 与当前模型版本 {self.expected_model_version!r} 不符")

        return len(self.errors) == 0


def compute_checksum(x: np.ndarray) -> str:
    """对光谱数据计算 SHA-256 校验和，用于 FAIR 数据追溯。"""
    raw = np.ascontiguousarray(x).tobytes()
    return hashlib.sha256(raw).hexdigest()


# =====================================================================
# 2. 定量模型：PLS-1（NIPALS 算法，无外部依赖）
# =====================================================================
class PLS1:
    """单因变量偏最小二乘（PLS-1），NIPALS 实现。"""

    def __init__(self, n_components=3):
        self.n_components = n_components
        self.W = None
        self.beta = None
        self.x_mean = None
        self.y_mean = None

    def fit(self, X, y):
        X = np.asarray(X, dtype=float)
        y = np.asarray(y, dtype=float).ravel()
        self.x_mean = X.mean(axis=0)
        self.y_mean = y.mean()
        Xc = X - self.x_mean
        yc = y - self.y_mean

        n, p = Xc.shape
        A = self.n_components
        T = np.zeros((n, A))
        P = np.zeros((p, A))
        Q = np.zeros(A)
        W = np.zeros((p, A))

        Xk = Xc.copy()
        yk = yc.copy()
        for a in range(A):
            w = Xk.T @ yk
            w = w / np.linalg.norm(w)
            t = Xk @ w
            tt = t @ t
            q = (t @ yk) / tt
            p_vec = (Xk.T @ t) / tt
            T[:, a] = t
            P[:, a] = p_vec
            Q[a] = q
            W[:, a] = w
            Xk = Xk - np.outer(t, p_vec)
            yk = yk - q * t

        # 回归系数 beta（在原变量空间）
        self.W = W
        self.beta = W @ np.linalg.inv(P.T @ W) @ Q
        return self

    def predict(self, X):
        X = np.asarray(X, dtype=float)
        return X @ self.beta + (self.y_mean - self.x_mean @ self.beta)


# =====================================================================
# 3. 校准迁移方法
# =====================================================================
def slope_bias_correction(y_pred_slave, y_master):
    """斜率—偏差校正(SBC)：对从仪器预测值做单变量线性映射。

    用最小二乘拟合 y_master = a * y_pred_slave + b，返回 (a, b, 校正后预测)。
    """
    A = np.column_stack([y_pred_slave, np.ones_like(y_pred_slave)])
    coef, *_ = np.linalg.lstsq(A, y_master, rcond=None)
    a, b = coef
    return a, b, a * y_pred_slave + b


def direct_standardization(X_slave, X_master):
    """全局直接标准化(DS)：求变换矩阵 F 使 X_slave @ F ≈ X_master。

    返回 (F, X_transfer)。
    """
    F, *_ = np.linalg.lstsq(X_slave, X_master, rcond=None)
    return F, X_slave @ F


def piecewise_direct_standardization(X_slave, X_master, window=5):
    """分段直接标准化(PDS)：每个通道用从仪器相邻 window 个通道回归主仪器该通道。

    返回 (X_transfer, Fs)；Fs 为每个通道的 (lo, hi, coef)。
    """
    n_samples, n_ch = X_slave.shape
    X_transfer = np.zeros_like(X_master, dtype=float)
    Fs = []
    half = window // 2
    for j in range(n_ch):
        lo, hi = max(0, j - half), min(n_ch, j + half + 1)
        X_local = np.column_stack([X_slave[:, lo:hi], np.ones(n_samples)])
        coef, *_ = np.linalg.lstsq(X_local, X_master[:, j], rcond=None)
        Fs.append((lo, hi, coef))
        X_transfer[:, j] = X_local @ coef
    return X_transfer, Fs


def apply_pds(X_slave_new, Fs):
    """PDS 预测阶段（毕诗雨新增）：用传递集学到的 Fs 变换新的从仪器光谱。

    与训练阶段 piecewise_direct_standardization 分开的意义在于：
    对新样品（尤其是独立测试集）只能套用已学得的局部系数 coef，
    绝不能传入 Xm_new 重新拟合——真实部署时根本没有测试样品的主仪器光谱。
    """
    n_samples = X_slave_new.shape[0]
    X_transfer = np.zeros((n_samples, len(Fs)), dtype=float)
    for j, (lo, hi, coef) in enumerate(Fs):
        X_local = np.column_stack([X_slave_new[:, lo:hi], np.ones(n_samples)])
        X_transfer[:, j] = X_local @ coef
    return X_transfer


def regression_coefficient_transfer(F, b_master, x_mean_master, y_mean_master):
    """回归系数转换（正文 14.4.4）：把光谱变换折叠进系数。

    主仪器线性模型 y = X_M b_M + intercept。若 X_M ≈ X_S F，则
      y ≈ X_S (F b_M) + intercept，从仪器系数 b_S = F b_M。

    返回 (b_slave, intercept)：直接用于从仪器光谱预测，无需显式保存每张变换谱图。
    注意：截距/中心化/尺度参数必须同时转换。
    """
    b_master = np.asarray(b_master, dtype=float)
    b_slave = F @ b_master
    intercept = y_mean_master - x_mean_master @ b_master
    return b_slave, intercept


def _synthesize_batch(n_samples, seed, gain0=1.05, warp_amp=1.5, base0=0.02):
    """辅助函数（毕诗雨新增）：模拟指定日期/仪器状态下的一批新样品。

    与主数据集公式一致，但允许批次间仪器状态参数（增益均值 gain0、波长漂移幅度
    warp_amp、基线电平 base0）发生物理漂移，用于生成真正独立的「另一日期目标域」。
    """
    rng_b = np.random.default_rng(seed)
    wl = np.linspace(1100, 2500, 100)
    basis = (0.7 * np.exp(-0.5 * ((wl - 1400) / 120) ** 2)
             + 0.5 * np.exp(-0.5 * ((wl - 1700) / 90) ** 2)
             + 0.9 * np.exp(-0.5 * ((wl - 2100) / 150) ** 2))
    yb = rng_b.uniform(0.1, 1.0, size=(n_samples, 1))
    Xm_b = basis * yb + rng_b.normal(scale=0.01, size=(n_samples, 100))
    scale = gain0 + 0.03 * np.sin(2 * np.pi * wl / wl.max())
    Xs_b = Xm_b * scale[None, :]
    warp = warp_amp * np.sin(np.pi * wl / wl.max())
    for i in range(n_samples):
        Xs_b[i] = np.interp(np.arange(100), np.arange(100) + warp, Xs_b[i])
    Xs_b += base0 + 0.01 * (wl - wl.min()) / np.ptp(wl) + rng_b.normal(scale=0.03, size=(n_samples, 100))
    return Xm_b, Xs_b, yb.ravel()


def random_split_vs_independent(X_master, X_slave, y, F=None, seed=42, n_repeat=50):
    """对照实验（正文 14.4.5，毕诗雨修订）：随机混入目标域拟合 vs 严格独立目标域验证。

    原版把「独立目标域」定义为 X_slave 叠加 sigma=0.05 的额外噪声——测试样品与随机
    分支是同一批（浓度 y 完全相同），只是人为加噪拉大误差（去掉加噪后两者完全相等，
    都是 0.01521）。本版采用因果干净的对照：【测试集固定为同一批 200 个仪器状态漂移的
    新日期样品】（增益均值 1.10、漂移幅度 1.8、基线 0.035），两支只在「拟合是否允许
    混入目标域样品」上不同：
    - 随机划分（混入目标域）：从 40 个传递样品 + 200 个目标域样品的混合池中随机抽 40 个
      拟合（平均约 33.5 个来自目标测试集），在全部 200 个目标测试样品上评价，重复取均值；
    - 独立目标域划分：严格只用 40 个传递样品拟合映射 F 与 PLS，0 个目标域样品参与拟合，
      在同一批 200 个目标测试样品上评价。
    这样两组唯一的差异就是目标域样品是否泄漏进拟合，结论不依赖人为加噪。

    返回字典额外给出重复标准差与平均混入数，便于报告引用（保持原有两个键不变）。
    """
    n = X_master.shape[0]
    n_tr = min(40, n)  # 传递样品数固定为 40（不要写成 n//2 截成 30）
    rng_master = np.random.default_rng(seed)
    perm0 = rng_master.permutation(n)
    tr0 = perm0[:n_tr]

    # 固定目标域测试批次（两分支共享同一批测试样品）
    X_m_t, X_s_t, y_t = _synthesize_batch(n_samples=200, seed=2026,
                                          gain0=1.10, warp_amp=1.8, base0=0.035)

    # ---- 严格独立目标域：只用传递样品拟合，测试样品 0 泄漏 ----
    F_ind, _ = direct_standardization(X_slave[tr0], X_master[tr0])
    pls_ind = PLS1(n_components=3).fit(X_slave[tr0] @ F_ind, y[tr0])
    rmse_ind = rmse(y_t, pls_ind.predict(X_s_t @ F_ind))

    # ---- 随机划分：混合池随机抽样拟合，目标域样品混入拟合 ----
    XS_pool = np.vstack([X_slave, X_s_t])
    XM_pool = np.vstack([X_master, X_m_t])
    y_pool = np.concatenate([y, y_t])
    rand_rmses, overlaps = [], []
    for r in range(n_repeat):
        rng_r = np.random.default_rng(seed + 1000 + r)
        fi = rng_r.permutation(len(XS_pool))[:n_tr]
        overlaps.append(int(np.sum(fi >= len(X_slave))))
        F_r, _ = direct_standardization(XS_pool[fi], XM_pool[fi])
        pls_r = PLS1(n_components=3).fit(XS_pool[fi] @ F_r, y_pool[fi])
        rand_rmses.append(rmse(y_t, pls_r.predict(X_s_t @ F_r)))

    return {
        'random_split_rmsep': float(np.mean(rand_rmses)),
        'independent_rmsep': float(rmse_ind),
        'random_split_rmsep_std': float(np.std(rand_rmses)),
        'mean_target_in_fit': float(np.mean(overlaps)),
    }


# =====================================================================
# 4. 评估指标
# =====================================================================
def rmse(y_true, y_pred):
    return float(np.sqrt(np.mean((np.asarray(y_true) - np.asarray(y_pred)) ** 2)))


def mae(y_true, y_pred):
    return float(np.mean(np.abs(np.asarray(y_true) - np.asarray(y_pred))))


def r2(y_true, y_pred):
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    ss_res = np.sum((y_true - y_pred) ** 2)
    ss_tot = np.sum((y_true - y_true.mean()) ** 2)
    return float(1 - ss_res / ss_tot)


def report_metrics(y_true, y_pred, name):
    r = rmse(y_true, y_pred)
    m = mae(y_true, y_pred)
    rr = r2(y_true, y_pred)
    bias = float(np.mean(np.asarray(y_pred) - np.asarray(y_true)))
    print(f"  {name:12s} RMSEP={r:.4f}  MAE={m:.4f}  R²={rr:.4f}  bias={bias:+.4f}")
    return {'RMSEP': r, 'MAE': m, 'R2': rr, 'bias': bias}


# =====================================================================
# 5. 主流程
# =====================================================================
def main():
    print("=" * 64)
    print("第14章：仪器标准化、校准迁移与FAIR数据")
    print("共建小组：徐笛、方蓝媚、杨丹丹、毕诗雨、魏淼")
    print("=" * 64)

    # ---- 5.1 数据划分：传递样品 vs 独立目标域测试集 ----
    # 关键：测试集必须是「未参与迁移拟合」的独立样品（同一仪器状态，另以漂移批次检验外推）
    n = X_master.shape[0]
    rng_local = np.random.default_rng(42)  # 局部固定种子：同进程重复调用 main() 结果也一致
    perm = rng_local.permutation(n)
    n_transfer = 40           # 用于拟合迁移模型
    n_test = n - n_transfer   # 独立目标域测试（未参与传递/拟合）
    tr_idx, te_idx = perm[:n_transfer], perm[n_transfer:]

    Xm_tr, Xs_tr, y_tr = X_master[tr_idx], X_slave[tr_idx], y[tr_idx]
    Xm_te, Xs_te, y_te = X_master[te_idx], X_slave[te_idx], y[te_idx]

    # ---- 5.2 元数据校验 ----
    metadata = {
        'sample_id': ', '.join(f'S{idx+1:03d}' for idx in tr_idx),
        'instrument': 'NIR-02',
        'unit': 'absorbance',
        'preprocess': 'raw',  # 数据为原始合成吸光度，未做 SNV，如实记录
        'checksum': compute_checksum(Xs_tr),
        'timestamp': '2026-12-01T09:00:00',  # 模拟样品采集时间固定，不把报告生成时钟混入哈希内容
        'wavelength_range': (float(wavelength.min()), float(wavelength.max())),
        'model_version': 'ch14-v1.0',
    }
    validator = MetadataValidator(metadata, spectrum=Xs_tr, expected_preprocess='raw')
    print("\n[1] 严格元数据校验:", "通过 ✓" if validator.validate() else "失败 ✗")
    for e in validator.errors:
        print("    -", e)

    # ---- 5.3 四种迁移方法在独立测试集上的表现 ----
    print("\n[2] 独立目标域测试集上的定量表现（未参与迁移拟合）")

    # (a) 基线：从仪器直接套用主仪器模型（不做迁移）
    pls_master = PLS1(n_components=3).fit(Xm_tr, y_tr)
    y_base = pls_master.predict(Xs_te)          # 直接用主模型预测从仪器数据
    print("\n  基线（从仪器直接套主模型）:")
    report_metrics(y_te, y_base, "no-transfer")

    # (b) 斜率—偏差校正(SBC)
    a, b, y_sbc = slope_bias_correction(pls_master.predict(Xs_tr), y_tr)
    y_sbc_te = a * pls_master.predict(Xs_te) + b
    print("\n  斜率—偏差校正(SBC):")
    report_metrics(y_te, y_sbc_te, "SBC")

    # (c) 全局 DS
    F_ds, Xs_tr_ds = direct_standardization(Xs_tr, Xm_tr)
    pls_ds = PLS1(n_components=3).fit(Xs_tr_ds, y_tr)
    y_ds_te = pls_ds.predict(Xs_te @ F_ds)
    print("\n  全局直接标准化(DS):")
    report_metrics(y_te, y_ds_te, "DS")

    # (d) 分段 PDS（毕诗雨修复泄漏：测试集只应用传递集学到的 Fs，绝不用 Xm_te 重拟合）
    Xs_tr_pds, Fs = piecewise_direct_standardization(Xs_tr, Xm_tr, window=5)
    pls_pds = PLS1(n_components=3).fit(Xs_tr_pds, y_tr)
    Xs_te_pds = apply_pds(Xs_te, Fs)
    y_pds_te = pls_pds.predict(Xs_te_pds)
    print("\n  分段直接标准化(PDS):")
    report_metrics(y_te, y_pds_te, "PDS")
    # 附：直接套用主模型 pls_master 于 PDS 变换谱（校准迁移「不重建模型」口径）
    report_metrics(y_te, pls_master.predict(Xs_te_pds), "PDS(主PLS)")

    # ---- 5.4 残差结构展示（不只报平均指标） ----
    print("\n[3] 残差结构（逐样品预测 vs 真值，前 10 个测试样品）")
    print("    sample  真值      DS预测    残差")
    for i in range(10):
        print(f"    S{te_idx[i]+1:03d}    {y_te[i]:.3f}   {y_ds_te[i]:.3f}   {y_ds_te[i]-y_te[i]:+.4f}")

    # ---- 5.5 迁移失效诊断：波长区间 / 浓度范围 ----
    print("\n[4] 迁移失效诊断")
    # 波长区间：同时报告迁移前差谱与迁移后标准化残差，避免把未迁移差异误当迁移失效
    raw_res = np.sqrt(np.mean((Xs_te - Xm_te) ** 2, axis=0))
    ds_spec_res = np.sqrt(np.mean(((Xs_te @ F_ds) - Xm_te) ** 2, axis=0))
    pds_spec_res = np.sqrt(np.mean((Xs_te_pds - Xm_te) ** 2, axis=0))
    print(f"  迁移前平均通道差谱 RMSE = {raw_res.mean():.4f}（原代码报告的 0.0465 实为迁移前差异）")
    print(f"  DS 迁移后平均通道残差 RMSE = {ds_spec_res.mean():.4f}")
    print(f"  PDS 迁移后平均通道残差 RMSE = {pds_spec_res.mean():.4f}")

    # 浓度范围：按浓度分层看残差
    order = np.argsort(y_te)
    # 毕诗雨修复优先级坑：-len(order)//3 在 Python 中等于 (-20)//3 = -7（向下取整），导致低段6个、高段7个；改为 -(len//3) 对称切片
    low_idx, high_idx = order[:len(order)//3], order[-(len(order)//3):]
    for label, yp in (("DS", y_ds_te), ("PDS(修复后)", y_pds_te)):
        print(f"  [{label}] 低浓度区(n={len(low_idx)}) RMSEP={rmse(y_te[low_idx], yp[low_idx]):.4f}, 高浓度区(n={len(high_idx)}) RMSEP={rmse(y_te[high_idx], yp[high_idx]):.4f}")

    # ---- 5.6 回归系数转换（正文 14.4.4） ----
    print("\n[5] 回归系数转换 b_S = F·b_M（光谱变换折叠进系数）")
    b_master = pls_master.beta
    x_mean_master = pls_master.x_mean
    y_mean_master = pls_master.y_mean
    b_slave, intercept = regression_coefficient_transfer(
        F_ds, b_master, x_mean_master, y_mean_master)
    y_coeff_te = Xs_te @ b_slave + intercept
    print("  系数转换后从仪器预测:")
    report_metrics(y_te, y_coeff_te, "coeff-FbM")
    print("  说明：b_S = F·b_M 将变换折叠进系数，预测时无需显式保存每张变换谱图。")

    # ---- 5.7 随机划分 vs 独立目标域划分（正文 14.4.5） ----
    print("\n[6] 随机划分 vs 独立目标域划分（展示随机划分会高估迁移性能）")
    cmp = random_split_vs_independent(X_master, X_slave, y, F_ds)
    print(f"  随机划分（平均混入目标样品 {cmp['mean_target_in_fit']:.1f}/{n_transfer} 个）RMSEP: {cmp['random_split_rmsep']:.4f} ± {cmp['random_split_rmsep_std']:.4f}")
    print(f"  独立目标域（同一批 200 个漂移批次样品，0 混入）RMSEP: {cmp['independent_rmsep']:.4f}")
    print("  结论：随机划分混入同批次样品，低估了仪器状态漂移新批次的部署误差、高估迁移性能；")
    print("        独立目标域（未参与传递）才是可部署性的真实判据。")

    # ---- 5.8 FAIR 数据包 ----
    print("\n[7] FAIR 数据包")
    fair = {
        'metadata': metadata,
        'transfer_method': 'DS + PDS 对比',
        'test_set': 'independent (n=%d, 未参与迁移拟合)' % n_test,
        'metrics_ds': report_metrics(y_te, y_ds_te, 'DS'),
        'metrics_pds': report_metrics(y_te, y_pds_te, 'PDS'),
        'wavelength': wavelength.tolist(),
    }
    blob = json.dumps(fair, sort_keys=True, default=str)
    fair['checksum'] = hashlib.sha256(blob.encode('utf-8')).hexdigest()
    print("  FAIR 包 checksum:", fair['checksum'][:16] + "...")
    print("  可追溯字段:", sorted(metadata.keys()))

    print("\n" + "=" * 64)
    print("完成：合成数据下 DS/PDS 均显著优于直接套用，接口与严格元数据校验均可运行。")
    print("真实交付需替换为课程/开放数据，并保留样品/批次分组。")
    print("=" * 64)


if __name__ == '__main__':
    main()
