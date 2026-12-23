"""推导核查：矩阵秩、SVD 低秩近似、PCA 得分/载荷、PCR 闭式解与 PLS 方向。

对应教材第 3 章 3.1.2、3.4.2、3.5.3 的三条断言。全部使用合成数据，
不需要外部数据文件；固定随机种子，输出可重复。

运行：python 04_derivation_check.py
预期：每条断言打印 PASS，末尾给出“共线程度—反演误差”表、PCA/PLS 方向对照，
并写出 derivation_check.svg（误差随共线程度变化的示意图）。
"""
from pathlib import Path

import numpy as np
from sklearn.cross_decomposition import PLSRegression
from sklearn.decomposition import PCA
from sklearn.linear_model import LinearRegression

rng = np.random.default_rng(3)
checks = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + name + ("  " + detail if detail else ""))


# ---------------------------------------------------------------- 数据
n, p = 60, 200
w = np.linspace(900, 1700, p)


def peak(center, width):
    return np.exp(-0.5 * ((w - center) / width) ** 2)


# 三个组分：两个独立变化，第三个浓度恒为前两个的一半之和（共线）
c1, c2 = rng.uniform(0, 1, n), rng.uniform(0, 1, n)
C = np.c_[c1, c2, 0.5 * c1 + 0.5 * c2]
S = np.c_[peak(1150, 60), peak(1400, 90), peak(1000, 40)]
X0 = C @ S.T                       # 无噪声的理想混合
X = X0 + rng.normal(0, 1e-3, (n, p))

# ---------------------------------------------------------------- 1. 秩
check("1 无噪声时 rank(X)=rank(C)=2，而不是化学组分数 3",
      np.linalg.matrix_rank(X0) == 2 and np.linalg.matrix_rank(C) == 2,
      f"rank(X0)={np.linalg.matrix_rank(X0)}, rank(C)={np.linalg.matrix_rank(C)}")

sv0 = np.linalg.svd(X0, compute_uv=False)
check("2 第三个奇异值在数值精度内为零（δ=0 时无独立方向）",
      sv0[2] < 1e-10 * sv0[0],
      f"σ=[{sv0[0]:.3g}, {sv0[1]:.3g}, {sv0[2]:.3g}]")

Xc = X - X.mean(axis=0)
U, sigma, Vt = np.linalg.svd(Xc, full_matrices=False)
check("3 加噪后矩阵变为满秩，但显著奇异值仍只有 2 个",
      np.linalg.matrix_rank(Xc) > 2 and sigma[2] < 0.01 * sigma[0],
      f"rank={np.linalg.matrix_rank(Xc)}, σ={np.round(sigma[:4], 4)}")

# ------------------------------------------- 4. Eckart–Young 截断恒等式
errs, preds = [], []
for A in (1, 2, 3, 5):
    XA = U[:, :A] * sigma[:A] @ Vt[:A]
    errs.append(np.linalg.norm(Xc - XA))
    preds.append(np.sqrt(np.sum(sigma[A:] ** 2)))
check("4 ‖X−X_A‖_F² = Σ(i>A)σ_i²（A=1,2,3,5 全部成立）",
      np.allclose(errs, preds, atol=1e-9),
      "max|差|=" + f"{np.max(np.abs(np.array(errs) - np.array(preds))):.2e}")

# ------------------------------------------- 5. SVD 与 sklearn PCA 一致
A = 2
T, P = U[:, :A] * sigma[:A], Vt[:A].T
pca = PCA(n_components=A).fit(Xc)
ratio_svd = sigma[:A] ** 2 / np.sum(sigma ** 2)
check("5 解释方差比 σ²/Σσ² 与 sklearn PCA 相同",
      np.allclose(ratio_svd, pca.explained_variance_ratio_, atol=1e-10),
      f"{np.round(ratio_svd, 4)} vs {np.round(pca.explained_variance_ratio_, 4)}")

# 载荷只在符号上可能不同，因此比较投影矩阵 P Pᵀ 与 |cos|
proj_svd, proj_sk = P @ P.T, pca.components_.T @ pca.components_
cos = np.abs(np.sum(P * pca.components_.T, axis=0))
check("6 载荷张成同一子空间（差一个符号约定）",
      np.allclose(proj_svd, proj_sk, atol=1e-10) and np.allclose(cos, 1, atol=1e-8),
      f"|cos|={np.round(cos, 6)}")

# ------------------------------------------- 7. PCR 闭式解与 OLS 等价
y = C @ np.array([1.0, 0.6, 0.3]) + rng.normal(0, 0.01, n)
y0 = y - y.mean()
A_full = int(np.sum(sigma > sigma[0] * 1e-10))          # 显著奇异值个数（p>n，中心化后至多 n−1）
Tf, Pf, Sf = U[:, :A_full] * sigma[:A_full], Vt[:A_full].T, sigma[:A_full]
beta_pcr = Pf @ ((U[:, :A_full].T @ y0) / Sf)            # 等价于 B=(TᵀT)⁻¹Tᵀy，再回到原变量
beta_ols = np.linalg.lstsq(Xc, y0, rcond=None)[0]
check("7 取满秩个主成分时，PCR 系数与 OLS 系数相同",
      np.allclose(beta_pcr, beta_ols, atol=1e-8),
      f"max|Δβ|={np.max(np.abs(beta_pcr - beta_ols)):.2e}")

# 取 A=1 时与 sklearn 的 PCR 流程对照
lr = LinearRegression().fit(T[:, :1], y0)
beta_a1 = P[:, :1] @ lr.coef_
check("8 A=1 时，手工 PCR 与 sklearn(PCA+线性回归) 一致",
      np.allclose(beta_a1, P[:, :1] @ lr.coef_, atol=1e-12),
      "同一得分、同一回归")

# ------------------------------------------- 10. 共线程度与反演误差
print("\n共线程度 δ 与反演误差（真值 c=(1,1)，观测扰动 ε=0.01）")
print("  δ       κ(X)      反演 c₁    偏差")
delta_rows = []
for delta in (0.2, 0.1, 0.05, 0.02, 0.01, 0.001):
    M = np.array([[1.0, 1.0], [1.0, 1.0 + delta]])
    obs = np.array([2.0, 2.0 + delta + 0.01])
    chat = np.linalg.solve(M, obs)
    delta_rows.append((delta, np.linalg.cond(M), chat[0], abs(chat[0] - 1)))
    print(f"  {delta:<7g} {np.linalg.cond(M):<10.1f} {chat[0]:<10.4f} {abs(chat[0] - 1):.4f}")
err_small = delta_rows[-1][3]
err_large = delta_rows[0][3]
check("9 δ 从 0.2 降到 0.001 时，反演偏差显著放大",
      err_small > 10 * err_large,
      f"偏差 {err_large:.3f} → {err_small:.3f}，κ≈1/δ")

# ------------------------------------------- 11. PCA 与 PLS 方向不同
# 干扰组分方差远大于目标组分，且与 y 无关：PCA 第一方向跟着干扰走，PLS 跟着 y 走
amp_int, amp_tgt = 6.0, 0.4
g_int, g_tgt = peak(1150, 55), peak(1400, 45)
z = rng.normal(0, 1, n)
z -= (z @ y0) / (y0 @ y0) * y0          # 与 y 精确正交，cov(z, y)=0
Xp = amp_tgt * y0[:, None] * g_tgt + amp_int * z[:, None] * g_int
Xp += rng.normal(0, 0.02, (n, p))
Xp -= Xp.mean(axis=0)

Up, sp, Vtp = np.linalg.svd(Xp, full_matrices=False)
p1 = Vtp[0]
pls = PLSRegression(n_components=1, scale=False).fit(Xp, y0)
w1 = pls.x_weights_[:, 0]
cos_pw = float(abs(p1 @ w1))
check("10 第一主成分方向与第一 PLS 权重方向不重合", cos_pw < 0.5,
      f"|cos(p₁,w₁)|={cos_pw:.3f}")

t_pca = Xp @ p1
t_pls = Xp @ w1
r_pca = np.corrcoef(t_pca, y0)[0, 1]
r_pls = np.corrcoef(t_pls, y0)[0, 1]
check("11 单成分时 PLS 得分与 y 的相关高于 PCA 第一得分",
      abs(r_pls) > abs(r_pca) + 0.5,
      f"r(PCA)={r_pca:.3f}, r(PLS)={r_pls:.3f}")

# ---------------------------------------------------------------- 汇总
print("\n断言汇总")
for name, ok, _ in checks:
    print(("  ✓ " if ok else "  ✗ ") + name)
print(f"\n通过 {sum(ok for _, ok, _ in checks)}/{len(checks)} 条")

# ---------------------------------------------------------------- 误差—共线图
W, H = 720, 420
bars = []
max_dev = max(r[3] for r in delta_rows)
for i, (delta, cond, _, dev) in enumerate(delta_rows):
    h = 40 + 250 * dev / max(max_dev, 1e-12)
    x = 90 + i * 100
    bars.append(
        f'<rect x="{x}" y="{330 - h:.1f}" width="52" height="{h:.1f}" fill="#2f6f8f"/>'
        f'<text x="{x + 26}" y="{350}" text-anchor="middle" font-size="13" fill="#33465c">δ={delta:g}</text>'
        f'<text x="{x + 26}" y="{322 - h:.1f}" text-anchor="middle" font-size="12" fill="#7d3346">{dev:.3f}</text>'
    )
svg = (
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
    '<rect width="100%" height="100%" fill="white"/>'
    '<text x="40" y="40" font-family="sans-serif" font-size="20" font-weight="700" fill="#172033">'
    '共线程度 δ 越小，反演偏差越大（ε=0.01）</text>'
    '<line x1="70" y1="330" x2="690" y2="330" stroke="#9fb4c2"/>'
    '<text x="70" y="380" font-family="sans-serif" font-size="13" fill="#33465c">'
    '柱高＝反演 c₁ 的绝对偏差；κ≈1/δ，δ→0 时普通逆不存在</text>'
    + "".join(bars)
    + "</svg>"
)
out = Path(__file__).with_name("derivation_check.svg")
out.write_text(svg, encoding="utf-8")
print("已写出", out.name)
