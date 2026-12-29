# -*- coding: utf-8 -*-
"""第11章 化学成像：合成高光谱立方体的组分映射、分割评价、
图块泄漏对照与已知 PSF 去卷积教学案例（G11 组）。

为什么用合成数据：
    教材第11章强调“像素数增加不等于分辨率提高”“分割指标高不等于组分定量准”
    “相邻图块随机划分会泄漏”。合成数据在模糊/加噪之前保留了真实组分分布，
    可作为唯一的“真值参照”，让学生定量看到每一步处理改变了什么。
    注意：这里的真值来自人为设定，不能据此宣称真实仪器达到了同样分辨率。

运行方式（干净环境，需要 numpy / matplotlib）：
    python ch11_g11_hyperspectral_case.py
    python ch11_g11_hyperspectral_case.py --outdir ./ch11_outputs --seed 42

预期现象：
    1) 打印 Rayleigh 尺度、Dice-IoU 换算、最佳阈值下的 Dice/IoU；
    2) 随机像素/图块划分的“训练—测试最近邻距离”接近 0，而按对象留出明显更大；
    3) Wiener 去卷积在正则化过小时噪声被放大，适中时剖面更接近模糊前真值；
    4) 输出两张 PNG 图与一个 .npz 数据文件。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from numpy.fft import fft2, ifft2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# 中文字体（Windows 常用微软雅黑/黑体；无中文字体时图中可能显示方框，不影响计算）
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


# ---------------------------------------------------------------------------
# 1. 生成合成高光谱立方体 X × Y × λ
# ---------------------------------------------------------------------------
def gaussian_filter_numpy(array: np.ndarray, sigma: float, axes=(0, 1)) -> np.ndarray:
    """Apply a small separable Gaussian blur using only NumPy."""
    result = np.asarray(array, dtype=float)
    radius = max(1, int(np.ceil(3 * sigma)))
    coords = np.arange(-radius, radius + 1, dtype=float)
    kernel = np.exp(-0.5 * (coords / sigma) ** 2)
    kernel /= kernel.sum()
    for axis in axes:
        pad = [(0, 0)] * result.ndim
        pad[axis] = (radius, radius)
        padded = np.pad(result, pad, mode="edge")
        blurred = np.zeros_like(result)
        length = result.shape[axis]
        for i, weight in enumerate(kernel):
            window = [slice(None)] * result.ndim
            window[axis] = slice(i, i + length)
            blurred += weight * padded[tuple(window)]
        result = blurred
    return result


def gaussian_spectrum(w: np.ndarray, center: float, sigma: float, amp: float) -> np.ndarray:
    return amp * np.exp(-0.5 * ((w - center) / sigma) ** 2)


def make_cube(seed: int = 42, h: int = 64, w: int = 64, n_wave: int = 120):
    """返回模糊前无噪立方体、真值丰度图、波长轴与各纯谱。

    两个相邻圆形区域代表两种组分，各有一个特征拉曼峰；
    另加缓变荧光背景与照明不均，模拟真实成像中的非组分信号。
    """
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]

    # 1.1 空间丰度：硬圆 -> 轻微软化，模拟有限的组分边界过渡
    c1_hard = ((xx - 22) ** 2 + (yy - 32) ** 2) <= 12 ** 2
    c2_hard = ((xx - 44) ** 2 + (yy - 32) ** 2) <= 10 ** 2
    a1 = gaussian_filter_numpy(c1_hard.astype(float), sigma=1.1)
    a2 = gaussian_filter_numpy(c2_hard.astype(float), sigma=1.1)
    a1 = np.clip(a1 / max(a1.max(), 1e-9), 0, 1)
    a2 = np.clip(a2 / max(a2.max(), 1e-9), 0, 1)

    # 1.2 光谱轴：800–1800 cm^-1，两个特征峰 + 宽荧光背景
    wave = np.linspace(800, 1800, n_wave)
    s1 = gaussian_spectrum(wave, 1000, 22, 1.0)
    s2 = gaussian_spectrum(wave, 1450, 28, 0.9)
    fluor = 0.28 * np.exp(-(wave - 800) / 650.0)  # 随波数缓慢下降的荧光背景

    # 1.3 照明不均（低频），避免“亮=组分多”的简单对应
    illum = 0.85 + 0.25 * ((xx / w - 0.5) ** 2 + (yy / h - 0.5) ** 2)

    clean = illum[..., None] * (
        a1[..., None] * s1 + a2[..., None] * s2 + fluor[None, None, :]
    )

    meta = {
        "wave": wave,
        "s1": s1,
        "s2": s2,
        "illum": illum,
        "a1": a1,
        "a2": a2,
        "c1_hard": c1_hard,
        "c2_hard": c2_hard,
    }
    return clean, meta, rng


def acquire(clean: np.ndarray, rng, psf_sigma_px: float = 1.5,
            photon_scale: float = 30.0, read_sigma: float = 2.0):
    """模拟成像链路：空间 PSF 卷积 -> 光子泊松噪声 -> 读出高斯噪声。"""
    # 每个波段用同一个高斯 PSF（空间不变近似；真实 PSF 可能随深度/波长变化）
    blurred = gaussian_filter_numpy(clean, sigma=psf_sigma_px, axes=(0, 1))
    photons = rng.poisson(np.clip(blurred * photon_scale, 0, None))
    noisy = photons / photon_scale + rng.normal(0, read_sigma / photon_scale,
                                                size=blurred.shape)
    return noisy, blurred


# ---------------------------------------------------------------------------
# 2. 峰积分组分图 + PCA
# ---------------------------------------------------------------------------
def peak_map(cube: np.ndarray, wave: np.ndarray, center: float,
             halfwin: float = 45.0, base_lo=(820, 900), base_hi=(1650, 1750)):
    """对目标峰窗口积分，并用两侧窗口做线性基线扣除，得到单波段组分图。"""
    band = (wave >= center - halfwin) & (wave <= center + halfwin)
    lo = (wave >= base_lo[0]) & (wave <= base_lo[1])
    hi = (wave >= base_hi[0]) & (wave <= base_hi[1])

    def win_mean(mask):
        return cube[..., mask].mean(axis=-1)

    y_peak = cube[..., band].sum(axis=-1)
    # 用两侧均值近似一条直线基线（按波段数折算到积分窗口）
    baseline_per_channel = (win_mean(lo) + win_mean(hi)) / 2.0
    y_corr = y_peak - baseline_per_channel * band.sum()
    return y_corr


def pca_score_maps(cube: np.ndarray, n_comp: int = 3):
    """把 X×Y×λ 展开为 (XY)×λ 后做 SVD/PCA，再把得分折回空间图。

    注意：展开时必须保存像素的 (row, col) 索引，否则得分无法放回图像。
    PCA 得分方向是方差最大方向，不保证对应单一纯化学组分。
    """
    h, w, n_wave = cube.shape
    x = cube.reshape(h * w, n_wave)
    xc = x - x.mean(axis=0, keepdims=True)
    # 完整 SVD 较慢；用 economy SVD
    u, s, vt = np.linalg.svd(xc, full_matrices=False)
    scores = u[:, :n_comp] * s[:n_comp]          # (XY, n_comp)
    maps = [scores[:, k].reshape(h, w) for k in range(n_comp)]
    evr = (s ** 2) / np.sum(s ** 2)
    return maps, evr[:n_comp], vt[:n_comp]


# ---------------------------------------------------------------------------
# 3. 分割指标 Dice / IoU
# ---------------------------------------------------------------------------
def dice_iou(pred: np.ndarray, truth: np.ndarray):
    pred = pred.astype(bool)
    truth = truth.astype(bool)
    inter = np.logical_and(pred, truth).sum()
    union = np.logical_or(pred, truth).sum()
    dice = 2 * inter / (pred.sum() + truth.sum() + 1e-12)
    iou = inter / (union + 1e-12)
    return dice, iou


def best_threshold(score: np.ndarray, truth: np.ndarray, n_grid: int = 60):
    """在百分位阈值上扫描，返回使 Dice 最大的阈值与曲线。"""
    percentiles = np.linspace(50, 97, n_grid)
    thrs = np.percentile(score, percentiles)
    rows = []
    best = (-1, None, None, None)
    for p, t in zip(percentiles, thrs):
        mask = score >= t
        d, iou = dice_iou(mask, truth)
        rows.append((p, t, d, iou))
        if d > best[0]:
            best = (d, t, iou, mask)
    return best, np.array([(r[0], r[2], r[3]) for r in rows])


# ---------------------------------------------------------------------------
# 4. 图块/像素划分泄漏的“距离”对照
# ---------------------------------------------------------------------------
def min_train_test_distance(train_idx, test_idx, h: int, w: int):
    """对每个测试像素求到最近训练像素的欧氏距离（像素），返回中位数。

    随机像素划分时大量测试像素紧邻训练像素（距离≈1）；
    按独立对象/区域留出时，测试区与训练区之间有明显空间间隔。
    """
    ty, tx = np.unravel_index(test_idx, (h, w))
    ry, rx = np.unravel_index(train_idx, (h, w))
    # 分块计算，避免构造 N×N 大矩阵
    mins = np.empty(len(test_idx))
    for i in range(0, len(test_idx), 512):
        dy = ty[i:i + 512, None] - ry[None, :]
        dx = tx[i:i + 512, None] - rx[None, :]
        mins[i:i + 512] = np.sqrt(dy ** 2 + dx ** 2).min(axis=1)
    return float(np.median(mins)), float((mins <= 1.5).mean())


def split_comparison(h: int, w: int, rng):
    n = h * w
    all_idx = np.arange(n)

    # 方案 A：随机像素划分（近似相邻图块随机进训练/测试）
    perm = rng.permutation(n)
    train_rand, test_rand = perm[: n // 2], perm[n // 2:]
    d_rand, frac_neighbor_rand = min_train_test_distance(train_rand, test_rand, h, w)

    # 方案 B：按独立空间对象/区域留出（右半幅整体作为测试，左半幅训练）
    yy, xx = np.mgrid[0:h, 0:w]
    left = (xx < w // 2).ravel()
    train_group = all_idx[left]
    test_group = all_idx[~left]
    d_group, frac_neighbor_group = min_train_test_distance(train_group, test_group, h, w)

    return {
        "random_median_nn_dist_px": d_rand,
        "random_frac_test_with_train_within_1_5px": frac_neighbor_rand,
        "group_median_nn_dist_px": d_group,
        "group_frac_test_with_train_within_1_5px": frac_neighbor_group,
    }


# ---------------------------------------------------------------------------
# 5. 已知 PSF 的 Wiener 去卷积
# ---------------------------------------------------------------------------
def gaussian_psf(h: int, w: int, sigma_px: float):
    yy, xx = np.mgrid[0:h, 0:w]
    cy, cx = h // 2, w // 2
    psf = np.exp(-0.5 * (((yy - cy) ** 2 + (xx - cx) ** 2) / sigma_px ** 2))
    return psf / psf.sum()


def wiener_deconv(observed_band: np.ndarray, psf: np.ndarray, reg: float):
    """频域 Wiener 反演：Xhat = H* / (|H|^2 + reg) * Y。

    reg 很小时，H 幅度接近 0 的频率会放大噪声；reg 是在“分辨率恢复”
    与“噪声/振铃抑制”之间的折中。系统完全截止的频率无法靠除法恢复。
    """
    h, w = observed_band.shape
    psf_padded = np.zeros((h, w))
    ph, pw = psf.shape
    psf_padded[:ph, :pw] = psf
    psf_padded = np.roll(psf_padded, (-ph // 2, -pw // 2), axis=(0, 1))

    yf = fft2(observed_band)
    hf = fft2(psf_padded)
    xf = np.conj(hf) / (np.abs(hf) ** 2 + reg) * yf
    return np.real(ifft2(xf))


# ---------------------------------------------------------------------------
# 主流程与绘图
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--outdir", default="ch11_g11_outputs")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    clean, meta, rng = make_cube(seed=args.seed)
    noisy, blurred = acquire(clean, rng)
    h, w, n_wave = noisy.shape
    wave = meta["wave"]

    metrics = {}

    # 5.1 分辨率基本量
    lam_nm, na = 600.0, 1.2
    rayleigh_nm = 0.61 * lam_nm / na
    metrics["rayleigh_nm_600nm_NA1.2"] = round(rayleigh_nm, 1)
    metrics["pixel_size_nm"] = 100.0
    metrics["note_sampling"] = "像素100nm仅为采样间隔；光学Rayleigh尺度约305nm，缩小像素不提高光学分辨率"
    # Dice-IoU 换算自检：IoU=0.5 -> Dice=2/3
    metrics["dice_when_iou_0.5"] = round(2 * 0.5 / (1 + 0.5), 4)

    # 5.2 组分图与 PCA
    map1 = peak_map(noisy, wave, 1000)
    map2 = peak_map(noisy, wave, 1450)
    pca_maps, evr, _ = pca_score_maps(noisy, n_comp=3)
    metrics["pca_explained_variance_ratio"] = [round(float(v), 4) for v in evr]

    # 5.3 分割与阈值扫描（以组分1的软化真值>0.5作为掩膜真值）
    truth1 = meta["a1"] > 0.5
    (best_dice, best_thr, best_iou, best_mask), curve = best_threshold(map1, truth1)
    metrics["best_dice"] = round(float(best_dice), 4)
    metrics["best_iou"] = round(float(best_iou), 4)
    metrics["best_threshold"] = round(float(best_thr), 4)

    # 5.4 划分泄漏对照
    split_stats = split_comparison(h, w, rng)
    metrics["split"] = {k: round(v, 4) for k, v in split_stats.items()}

    # 5.5 Wiener 去卷积（取 1000 cm^-1 波段）
    band_idx = int(np.argmin(np.abs(wave - 1000)))
    obs_band = noisy[..., band_idx]
    true_band = clean[..., band_idx]
    psf = gaussian_psf(h, w, 1.5)
    deconv_small = wiener_deconv(obs_band, psf, reg=1e-4)
    deconv_ok = wiener_deconv(obs_band, psf, reg=2e-2)

    def corr_with_truth(img):
        a = img.ravel() - img.mean()
        b = true_band.ravel() - true_band.mean()
        return float((a * b).sum() / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))

    # 背景平坦区（左上角无组分区域）的标准差，衡量去卷积对噪声的放大
    bg = (slice(2, 12), slice(2, 12))
    metrics["deconv_bg_std"] = {
        "blurred_obs": round(float(obs_band[bg].std()), 4),
        "wiener_reg_1e-4": round(float(deconv_small[bg].std()), 4),
        "wiener_reg_2e-2": round(float(deconv_ok[bg].std()), 4),
    }
    metrics["deconv_corr_with_clean"] = {
        "blurred_obs": round(corr_with_truth(obs_band), 4),
        "wiener_reg_1e-4": round(corr_with_truth(deconv_small), 4),
        "wiener_reg_2e-2": round(corr_with_truth(deconv_ok), 4),
    }
    metrics["deconv_note"] = (
        "去卷积是PSF模型与正则先验下的估计，并非恢复系统未记录的频率；"
        "相关系数不一定升高，但reg过小会显著放大背景噪声，需按任务权衡。")

    # 5.6 保存数据（压缩 npz；可用 np.load 复现）
    np.savez_compressed(
        outdir / "ch11_g11_cube.npz",
        noisy=noisy, clean=clean, blurred=blurred, wave=wave,
        a1=meta["a1"], a2=meta["a2"], psf=psf,
    )
    (outdir / "ch11_g11_metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------------- 图1：立方体—组分图—PCA—分割 ----------------
    fig, ax = plt.subplots(2, 3, figsize=(15, 9))
    im0 = ax[0, 0].imshow(meta["a1"] + 0.8 * meta["a2"], cmap="viridis")
    ax[0, 0].set_title("模糊前真值：组分丰度 A1+0.8A2")
    fig.colorbar(im0, ax=ax[0, 0], fraction=0.046)

    im1 = ax[0, 1].imshow(obs_band, cmap="magma")
    ax[0, 1].set_title("实际观测：1000 cm$^{-1}$ 波段（PSF+噪声）")
    fig.colorbar(im1, ax=ax[0, 1], fraction=0.046)

    im2 = ax[0, 2].imshow(map1, cmap="magma")
    ax[0, 2].set_title("峰积分+基线校正组分图（1000 cm$^{-1}$）")
    fig.colorbar(im2, ax=ax[0, 2], fraction=0.046)

    for k in range(2):
        im = ax[1, k].imshow(pca_maps[k], cmap="coolwarm")
        ax[1, k].set_title(f"PCA 得分图 PC{k+1}（方差 {evr[k]*100:.1f}%）\n方向≠纯组分，需结合载荷/参照谱")
        fig.colorbar(im, ax=ax[1, k], fraction=0.046)

    ax[1, 2].imshow(best_mask, cmap="gray", alpha=0.8)
    ax[1, 2].contour(truth1, colors="lime", linewidths=1.5)
    ax[1, 2].set_title(f"最佳阈值掩膜(白) vs 真值轮廓(绿)\nDice={best_dice:.3f}, IoU={best_iou:.3f}")
    for a in ax.ravel():
        a.set_xticks([]); a.set_yticks([])
    fig.suptitle("第11章 G11：X×Y×λ 高光谱立方体的组分映射与分割评价", fontsize=14)
    fig.tight_layout()
    fig.savefig(outdir / "fig1_cube_components_segmentation.png", dpi=160)
    plt.close(fig)

    # ---------------- 图2：阈值曲线 / 两种划分 / 去卷积 ----------------
    fig2, ax2 = plt.subplots(1, 4, figsize=(21, 5))

    ax2[0].plot(curve[:, 0], curve[:, 1], label="Dice")
    ax2[0].plot(curve[:, 0], curve[:, 2], label="IoU")
    best_pct = float(curve[np.argmax(curve[:, 1]), 0])
    ax2[0].axvline(best_pct, color="gray", linestyle="--", lw=1)
    ax2[0].annotate(f"最佳阈值 {best_pct:.0f}%", (best_pct, 0.1),
                    textcoords="offset points", xytext=(4, 0), fontsize=8)
    ax2[0].set_xlabel("阈值所取百分位")
    ax2[0].set_ylabel("指标")
    ax2[0].set_title("阈值扫描：Dice 与 IoU 数值尺度不同\n(IoU=0.5 时 Dice=2/3)")
    ax2[0].legend()

    # 方案A：随机像素/相邻图块划分
    rng2 = np.random.default_rng(0)
    checker = rng2.integers(0, 2, size=(h, w))
    ax2[1].imshow(checker, cmap="bwr", alpha=0.7, vmin=0, vmax=1)
    ax2[1].set_title(
        "A. 随机像素/图块划分（红=训，蓝=测）\n"
        f"测试像素到训练最近邻中位数 {split_stats['random_median_nn_dist_px']:.1f} px，"
        f"{split_stats['random_frac_test_with_train_within_1_5px']*100:.0f}% 紧邻训练集")
    ax2[1].set_xticks([]); ax2[1].set_yticks([])

    # 方案B：按空间区域/对象整块留出
    group_img = np.zeros((h, w))
    group_img[:, w // 2:] = 1
    ax2[2].imshow(group_img, cmap="bwr", alpha=0.7, vmin=0, vmax=1)
    ax2[2].axvline(w // 2, color="black", lw=2, linestyle="--")
    ax2[2].set_title(
        "B. 按区域/对象整块留出\n"
        f"最近邻中位数 {split_stats['group_median_nn_dist_px']:.1f} px；"
        "边界仍相邻，真正独立需按样品/个体划分")
    ax2[2].set_xticks([]); ax2[2].set_yticks([])

    row = h // 2
    ax2[3].plot(true_band[row], label="模糊前真值", lw=2)
    ax2[3].plot(obs_band[row], label="PSF模糊+噪声", alpha=0.8)
    ax2[3].plot(deconv_small[row], label="Wiener reg=1e-4（噪声放大）", alpha=0.8)
    ax2[3].plot(deconv_ok[row], label="Wiener reg=2e-2（折中）", lw=1.6)
    ax2[3].set_xlabel("像素 x"); ax2[3].set_ylabel("强度")
    ax2[3].set_title(
        "已知PSF去卷积：正则化过小放大噪声\n"
        f"背景标准差 观测{metrics['deconv_bg_std']['blurred_obs']:.3f} / "
        f"小reg {metrics['deconv_bg_std']['wiener_reg_1e-4']:.3f} / "
        f"中reg {metrics['deconv_bg_std']['wiener_reg_2e-2']:.3f}")
    ax2[3].legend(fontsize=8)

    fig2.tight_layout()
    fig2.savefig(outdir / "fig2_threshold_split_deconv.png", dpi=160)
    plt.close(fig2)

    print("=== 第11章 G11 案例运行完成 ===")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f"图像与数据已保存到：{outdir.resolve()}")


if __name__ == "__main__":
    main()
