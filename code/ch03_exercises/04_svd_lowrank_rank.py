"""第3章 G03 练习：SVD、低秩近似、有效秩与失效样品诊断。

核心问题：矩阵、秩、SVD、PCA 如何服务于信号分解与定量？

运行（干净环境）：
    pip install numpy matplotlib
    python 04_svd_lowrank_rank.py

输出：
    1) 控制台：奇异值谱、解释方差、低秩重构误差表、共线反演、失效样品诊断；
    2) 同目录下 ch03_svd_lowrank_diagnosis.png：碎石图 + 重构误差 + 得分图 + 失效样品 T²/Q。

预期现象（对照第3章 3.1.2 / 3.4.2 / 3.4.4）：
    - 前 3 个奇异值形成“信号平台”，其后进入“噪声平台”，两平台间有明显间隔；
    - 保留 A=3 个奇异三元组时相对重构误差骤降，A>3 后收益很小；
    - 第 3 组分与第 2 组分成固定比例（共线）时，矩阵条件数放大，浓度反演对微小噪声敏感；
    - 含新背景峰的失效样品 Q 残差显著升高，说明它落在 PCA 模型子空间之外（适用域外）。
"""

from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")  # 无图形界面也能保存图片
import matplotlib.pyplot as plt
from matplotlib import font_manager

# 让中文标签正常显示：优先选用系统已有的中文字体，缺失时回退，避免方块字
_cjk_candidates = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "PingFang SC", "WenQuanYi Micro Hei"]
_installed = {f.name for f in font_manager.fontManager.ttflist}
for _font in _cjk_candidates:
    if _font in _installed:
        plt.rcParams["font.sans-serif"] = [_font, "DejaVu Sans"]
        break
plt.rcParams["axes.unicode_minus"] = False  # 负号正常显示

rng = np.random.default_rng(7)

# ---------------------------------------------------------------------------
# 1. 合成一个理想线性混合光谱体系：X = C S^T + E
# ---------------------------------------------------------------------------
n, p = 90, 300                      # 90 个样品，300 个波长通道
w = np.linspace(400, 1800, p)       # 波长轴（nm）

# 三个纯组分谱 S：三个高斯峰，模拟重叠的光谱带
S = np.column_stack([
    np.exp(-0.5 * ((w - 850) / 45) ** 2),
    np.exp(-0.5 * ((w - 1200) / 70) ** 2),
    np.exp(-0.5 * ((w - 1450) / 55) ** 2),
])

# 浓度矩阵 C：三个组分相互独立，使 SVD 谱出现清晰的三个“信号平台”，
# 与正文 3.4.2、知识图谱和传承题的“三组分/三信号方向”设定一致。
# 共线导致秩下降与反演病态的现象在第 4 步单独构造演示。
C = rng.uniform(0.2, 1.0, (n, 3))

noise = rng.normal(0, 0.008, (n, p))
X = C @ S.T + noise                 # 观测矩阵 X (n × p)

# 中心化（PCA / SVD 的标准起点）
x_mean = X.mean(axis=0)
Xc = X - x_mean

# ---------------------------------------------------------------------------
# 2. 奇异值分解：X = U Σ V^T，并给出 PCA 对应 P = V, T = U Σ
# ---------------------------------------------------------------------------
U, sing, Vt = np.linalg.svd(Xc, full_matrices=False)
V = Vt.T
explained = sing ** 2 / np.sum(sing ** 2)   # σ_i² 正比于解释方差

print("=" * 68)
print("第3章 G03 练习：SVD / 低秩近似 / 有效秩 / 失效样品诊断")
print("=" * 68)
print("\n[1] 奇异值谱前 8 项（信号平台 vs 噪声平台）")
for i in range(8):
    tag = "信号" if i < 3 else "噪声平台"
    print(f"    σ{i+1} = {sing[i]:8.4f}    解释方差 = {explained[i]*100:6.2f}%    {tag}")
print(f"    前 3 项累计解释方差 = {explained[:3].sum()*100:.2f}%")

# ---------------------------------------------------------------------------
# 3. 低秩近似：X̂_A = U_A Σ_A V_A^T，误差 E_A = X − X̂_A
# ---------------------------------------------------------------------------
print("\n[2] 低秩重构相对误差  ‖E_A‖ / ‖X‖  （A 为保留的奇异值个数）")
recon_err = []
for A in range(1, 7):
    Xhat = (U[:, :A] * sing[:A]) @ Vt[:A, :]
    rel = np.linalg.norm(Xc - Xhat) / np.linalg.norm(Xc)
    recon_err.append(rel)
    print(f"    A = {A}:  相对误差 = {rel:.5f}")

# ---------------------------------------------------------------------------
# 4. 病态直接校正：两个纯谱峰位逐渐接近 → 响应矩阵病态 → 噪声放大
#    对应正文 3.1.2“秩、求逆与病态反演”与 3.5.1“X^T X 病态”
# ---------------------------------------------------------------------------
print("\n[3] 病态直接校正：纯谱接近时 S^T S 条件数与反演误差同步放大")
# 两个单峰纯谱，峰位相差 shift_nm；shift 越小，两列越接近共线
c_true = np.array([1.0, 1.0])                       # 真实浓度（对应正文的 (1,1)）
for shift_nm in [200, 40, 10, 2]:
    s1 = np.exp(-0.5 * ((w - 900) / 45) ** 2)
    s2 = np.exp(-0.5 * ((w - 900 - shift_nm) / 45) ** 2)
    S2 = np.column_stack([s1, s2])                  # 响应矩阵（两列纯谱）
    x_obs = S2 @ c_true + rng.normal(0, 1e-2, p)    # 叠加微小观测扰动 ε
    cond = np.linalg.cond(S2.T @ S2)
    c_hat = np.linalg.solve(S2.T @ S2, S2.T @ x_obs)  # 普通最小二乘（直接求逆）
    err = np.linalg.norm(c_hat - c_true) / np.linalg.norm(c_true)
    print(f"    峰位差 {shift_nm:3d} nm:  cond(SᵀS) = {cond:10.1f}   浓度反演相对误差 = {err:.4f}")
print("    说明：峰位越接近，两列纯谱越近乎共线，cond 越大，微小噪声 ε 被放大，")
print("          反演浓度偏离真实值；峰位完全重合时 SᵀS 奇异，普通逆不存在。")


# ---------------------------------------------------------------------------
# 5. 失效样品诊断：新背景峰 → Q 残差升高（适用域外）
# ---------------------------------------------------------------------------
A = 3
T = U[:, :A] * sing[:A]             # 训练集得分
t_mean = T.mean(axis=0)
t_std = T.std(axis=0)

# 一个正常样品
x_good = Xc[0]
# 一个失效样品：在原样品上叠加一个训练集中不存在的尖锐背景峰
x_bad = Xc[1].copy()
x_bad += 3.0 * np.exp(-0.5 * ((w - 1650) / 12) ** 2)   # 新结构：1650 nm 处尖峰

def diagnose(x):
    t = x @ V[:, :A]                                  # 新样品得分
    t2 = np.sum(((t - t_mean) / t_std) ** 2)          # Hotelling T²（简化标准化形式）
    recon = t @ V[:, :A].T                            # 子空间内重构
    q = np.sum((x - recon) ** 2)                      # Q 残差（正交距离平方）
    return t, t2, q

_, t2_good, q_good = diagnose(x_good)
_, t2_bad, q_bad = diagnose(x_bad)
q_threshold = np.percentile([diagnose(x)[2] for x in Xc], 95)

print("\n[4] 失效样品诊断（A = 3）")
print(f"    正常样品：  T² = {t2_good:7.2f}   Q = {q_good:8.4f}")
print(f"    失效样品：  T² = {t2_bad:7.2f}   Q = {q_bad:8.4f}")
print(f"    训练集 Q 的 95% 分位阈值 ≈ {q_threshold:.4f}")
if q_bad > q_threshold:
    print("    → 失效样品 Q 显著超标：含训练集未表示的新结构（背景峰），")
    print("      位于 PCA 模型子空间之外，应判为适用域外，拒绝预测而非硬给浓度。")

# ---------------------------------------------------------------------------
# 6. 与 scikit-learn 交叉核对（若已安装）；缺失则跳过，不影响主流程
# ---------------------------------------------------------------------------
try:
    from sklearn.decomposition import PCA
    pca = PCA(n_components=A, svd_solver="full").fit(Xc)
    t_sklearn = pca.transform(Xc)
    # 符号方向可能与手写 SVD 相反，用绝对相关核对
    corr = np.abs(np.corrcoef(T[:, 0], t_sklearn[:, 0])[0, 1])
    print(f"\n[5] 与 scikit-learn PCA 核对：得分相关系数 |r| = {corr:.6f}（应接近 1）")
except ImportError:
    print("\n[5] 未安装 scikit-learn，跳过交叉核对（不影响本节结论）。")

# ---------------------------------------------------------------------------
# 7. 绘图：碎石图 + 重构误差 + 得分图 + 失效样品 T²/Q
# ---------------------------------------------------------------------------
fig, ax = plt.subplots(2, 2, figsize=(12, 8))
fig.suptitle("第3章  SVD / 低秩近似 / 有效秩 / 失效样品诊断", fontsize=14)

ax[0, 0].bar(range(1, 9), sing[:8], color=["#275d78"] * 3 + ["#d99a6c"] * 5)
ax[0, 0].axvline(3.5, color="#c2571a", ls="--")
ax[0, 0].set_title("奇异值碎石图（蓝=信号，橙=噪声平台）")
ax[0, 0].set_xlabel("奇异值序号 i")
ax[0, 0].set_ylabel("σᵢ")

ax[0, 1].plot(range(1, 7), recon_err, "o-", color="#275d78")
ax[0, 1].axvline(3, color="#c2571a", ls="--", label="A=3")
ax[0, 1].set_title("低秩重构相对误差随 A 变化")
ax[0, 1].set_xlabel("保留成分数 A")
ax[0, 1].set_ylabel("‖E_A‖ / ‖X‖")
ax[0, 1].legend()

ax[1, 0].scatter(T[:, 0], T[:, 1], s=18, color="#275d78", alpha=0.7, label="校准样品")
ax[1, 0].scatter([diagnose(x_bad)[0][0]], [diagnose(x_bad)[0][1]],
                 s=120, color="#c0392b", marker="X", label="失效样品")
ax[1, 0].set_title("PCA 得分图（PC1–PC2）")
ax[1, 0].set_xlabel("t₁")
ax[1, 0].set_ylabel("t₂")
ax[1, 0].legend()

ax[1, 1].bar(["正常样品", "失效样品"], [q_good, q_bad], color=["#275d78", "#c0392b"])
ax[1, 1].axhline(q_threshold, color="#c2571a", ls="--", label="Q 95% 阈值")
ax[1, 1].set_title("Q 残差：失效样品超出适用域")
ax[1, 1].set_ylabel("Q 残差")
ax[1, 1].legend()

plt.tight_layout(rect=[0, 0, 1, 0.95])
out = Path(__file__).with_name("ch03_svd_lowrank_diagnosis.png")
plt.savefig(out, dpi=130)
print(f"\n[6] 诊断图已保存：{out}")

print("\n" + "=" * 68)
print("结论：奇异值间隔提示有效秩≈3；保留 A=3 即捕获主要化学信息；")
print("      共线使反演病态；新背景峰抬高 Q 残差，触发适用域拒绝。")
print("=" * 68)
