#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""9.5 拉曼散射、荧光背景与弱信号：四个可复现的教学数值实验。

运行（在仓库根目录或本文件所在目录均可）：
    python code/ch09_exercises/01_raman_weak_signal.py

只依赖 numpy、scipy、matplotlib。所有数据均由本脚本合成，不是实测光谱，
不能用来评价任何真实仪器、样品或 SERS 基底。固定随机种子 20261031。

输出目录：outputs/ch09_9.5/
    table1_stokes_ratio.csv           Stokes/anti-Stokes 理想比值
    table2_snr_scaling.csv            泊松、读出噪声与漂白模型的 SNR 标度
    table3_cosmic_ray_pipelines.csv   宇宙射线处理前后弱峰面积的偏差
    table4_sers_hotspots.csv          SERS 热点增强因子分布对定量的影响
    results.json                      全部关键数字（供正文与测试引用）
    fig1_stokes_ratio.png
    fig2_snr_scaling.png
    fig3_fluorescence_cosmic_rays.png
    fig4_sers_hotspot.png

四个实验分别对应 9.5 的四条关系：
1. 9.5.1–9.5.2：Stokes/anti-Stokes 的能级账与温度、频率因子；
2. 9.5 导语与 9.5.3：积分时间/功率何时按 √t 改善，何时受读出噪声、
   漂白与饱和限制；
3. 9.5.3：宽带荧光背景与单次曝光宇宙射线尖峰，弱 Raman 峰被二者怎样
   误读；多次短曝光 + 帧间一致性判据为何能剔除尖峰；
4. 9.5.4：SERS 热点增强因子的分布而非固定倍数。
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from scipy.ndimage import median_filter
from scipy.optimize import least_squares
from scipy.signal import find_peaks, savgol_filter


SEED = 20261031
ROOT = Path(__file__).resolve().parents[2]
OUTDIR = ROOT / "outputs" / "ch09_9.5"

# 物理常数（CODATA 2018）：hc/k_B 用 cm·K，便于波数直接代入。
HC_OVER_KB_CM_K = 1.438776877
LAMBDA0_NM = 532.0


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------


def configure_matplotlib() -> None:
    """使用本机可用的中文字体，并输出稳健的无衬线样式。"""
    plt.rcParams.update(
        {
            "font.sans-serif": [
                "Microsoft YaHei",
                "SimHei",
                "Noto Sans CJK SC",
                "PingFang SC",
                "DejaVu Sans",
            ],
            "axes.unicode_minus": False,
            "figure.dpi": 120,
            "savefig.dpi": 200,
            "savefig.bbox": "tight",
            "axes.titlesize": 12,
            "axes.labelsize": 11,
            "legend.fontsize": 9,
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
        }
    )


def write_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def gaussian(nu_cm: np.ndarray, center_cm: float, sigma_cm: float) -> np.ndarray:
    return np.exp(-0.5 * ((nu_cm - center_cm) / sigma_cm) ** 2)


# ---------------------------------------------------------------------------
# 实验 1：Stokes / anti-Stokes 比值
# ---------------------------------------------------------------------------


def wavenumber_shift_cm(lambda0_nm: float, lambda_s_nm: float) -> float:
    """拉曼位移 ν̃ = 10^7 (1/λ0 − 1/λs)，λ 用 nm，结果 cm^-1。

    Stokes 的 λs > λ0，位移为正；anti-Stokes 的 λs < λ0，位移为负。
    """
    return 1.0e7 * (1.0 / lambda0_nm - 1.0 / lambda_s_nm)


def stokes_ratio(
    nu_tilde_cm: float,
    lambda0_nm: float = LAMBDA0_NM,
    temperature_k: float = 300.0,
    power: int = 4,
) -> float:
    """理想化的 anti-Stokes / Stokes 散射功率比。

    I_AS / I_S = [(ν̃0 + ν̃) / (ν̃0 − ν̃)]^power * exp[−h c ν̃ / (k_B T)]

    默认 power=4 对应散射功率比。若探测器按光子数计数且量子效率平坦，
    频率指数会不同；这里不模拟仪器响应、共振或局部加热。
    """
    nu0_cm = 1.0e7 / lambda0_nm
    if nu_tilde_cm <= 0 or nu_tilde_cm >= nu0_cm:
        raise ValueError("non-resonant Stokes/anti-Stokes要求 0 < 位移 < 激发波数。")
    frequency_factor = ((nu0_cm + nu_tilde_cm) / (nu0_cm - nu_tilde_cm)) ** power
    boltzmann = math.exp(-HC_OVER_KB_CM_K * nu_tilde_cm / temperature_k)
    return frequency_factor * boltzmann


def run_stokes_experiment() -> dict:
    temperatures = np.linspace(250.0, 500.0, 101)
    shifts = np.arange(100.0, 2001.0, 10.0)

    rows_temp = []
    for temperature in temperatures:
        rows_temp.append(
            [
                f"{temperature:.1f}",
                f"{stokes_ratio(1000.0, LAMBDA0_NM, float(temperature)):.8g}",
            ]
        )
    write_csv(
        OUTDIR / "table1_stokes_ratio.csv",
        ["temperature_K", "I_AS_over_I_S_1000cm-1_532nm_power4"],
        rows_temp,
    )

    nu0_cm = 1.0e7 / LAMBDA0_NM
    stokes_nm = 1.0e7 / (nu0_cm - 1000.0)
    anti_nm = 1.0e7 / (nu0_cm + 1000.0)
    ratio_300 = stokes_ratio(1000.0, LAMBDA0_NM, 300.0)
    ratio_300_power3 = stokes_ratio(1000.0, LAMBDA0_NM, 300.0, power=3)
    freq_factor = ((nu0_cm + 1000.0) / (nu0_cm - 1000.0)) ** 4
    boltzmann_300 = math.exp(-HC_OVER_KB_CM_K * 1000.0 / 300.0)

    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.4))
    for shift, color in [(500.0, "#7b8f3a"), (1000.0, "#1f5fa8"), (1500.0, "#b34d2e")]:
        curve = [stokes_ratio(shift, LAMBDA0_NM, float(t)) for t in temperatures]
        axes[0].semilogy(
            temperatures,
            np.asarray(curve) * 100.0,
            color=color,
            lw=2,
            label=f"位移 {shift:.0f} cm$^{{-1}}$",
        )
    axes[0].axvline(300.0, color="#888888", ls=":", lw=1)
    axes[0].scatter([300.0], [ratio_300 * 100.0], color="#1f5fa8", zorder=5)
    axes[0].annotate(
        f"300 K：{ratio_300 * 100:.2f}%",
        xy=(300.0, ratio_300 * 100.0),
        xytext=(325.0, ratio_300 * 160.0),
        arrowprops=dict(arrowstyle="->", lw=1),
        fontsize=10,
        color="#1f5fa8",
    )
    axes[0].set_xlabel("温度 T / K")
    axes[0].set_ylabel("I(anti-Stokes) / I(Stokes) / %")
    axes[0].set_title("(a) 同一振动：降温使 anti-Stokes 变弱")
    axes[0].legend(loc="lower right")
    axes[0].grid(alpha=0.25, which="both")

    for temperature, color in [(300.0, "#1f5fa8"), (500.0, "#b34d2e")]:
        curve = [stokes_ratio(float(s), LAMBDA0_NM, temperature) for s in shifts]
        axes[1].semilogy(
            shifts,
            np.asarray(curve) * 100.0,
            color=color,
            lw=2,
            label=f"T = {temperature:.0f} K",
        )
    axes[1].axvline(1000.0, color="#888888", ls=":", lw=1)
    axes[1].annotate(
        "1000 cm$^{-1}$：约 1.3%",
        xy=(1000.0, ratio_300 * 100.0),
        xytext=(1020.0, ratio_300 * 100.0 * 25.0),
        arrowprops=dict(arrowstyle="->", lw=1),
        fontsize=10,
        color="#1f5fa8",
    )
    axes[1].set_xlabel("拉曼位移 $\\tilde{\\nu}$ / cm$^{-1}$")
    axes[1].set_ylabel("I(anti-Stokes) / I(Stokes) / %")
    axes[1].set_title("(b) 低波数模式在室温下也有可观比值")
    axes[1].legend(loc="lower left")
    axes[1].grid(alpha=0.25, which="both")
    fig.suptitle(
        "Stokes/anti-Stokes：532 nm 激发，理想散射功率比（未含仪器响应；教学模型）",
        fontsize=12.5,
    )
    fig.tight_layout()
    fig.savefig(OUTDIR / "fig1_stokes_ratio.png")
    plt.close(fig)

    return {
        "lambda0_nm": LAMBDA0_NM,
        "shift_cm-1": 1000.0,
        "temperature_K": 300.0,
        "frequency_factor_power4": freq_factor,
        "boltzmann_factor_300K": boltzmann_300,
        "ratio_power4": ratio_300,
        "ratio_power3_photon_counting": ratio_300_power3,
        "ratio_percent": ratio_300 * 100.0,
        "stokes_wavelength_nm": stokes_nm,
        "antis_stokes_wavelength_nm": anti_nm,
        "note": "理想同模、非共振、无仪器响应；不是未经校准的温度计。",
    }


# ---------------------------------------------------------------------------
# 实验 2：SNR 随积分时间的标度
# ---------------------------------------------------------------------------


def snr_shot_limit(signal_counts: np.ndarray | float, background_counts: np.ndarray | float = 0.0):
    """泊松极限下的信噪比 S / sqrt(S + F)（已扣除平均背景，但保留其散粒噪声）。"""
    s = np.asarray(signal_counts, dtype=float)
    f = np.asarray(background_counts, dtype=float)
    return s / np.sqrt(np.maximum(s + f, 1e-12))


def snr_with_read_noise(
    signal_counts: np.ndarray | float,
    background_counts: np.ndarray | float,
    sigma_read: np.ndarray | float,
):
    """每次读出把暗计数并入 F；读出噪声标准差为 sigma_read（电子/次读出）。"""
    s = np.asarray(signal_counts, dtype=float)
    f = np.asarray(background_counts, dtype=float)
    sigma = np.asarray(sigma_read, dtype=float)
    return s / np.sqrt(np.maximum(s + f + sigma**2, 1e-12))


def run_snr_experiment() -> dict:
    r_s = 20.0  # P=1 时拉曼光电子计数率 / s^-1（教学假设）
    r_f = 100.0  # P=1 时荧光光电子计数率 / s^-1
    sigma_read = 40.0  # 每次读出的读出噪声标准差 / 电子
    tau_bleach = 20.0  # 漂白/饱和模型的时间常数 / s
    times = np.logspace(-1.0, 2.3, 220)

    # 1) 无荧光背景、只有信号散粒噪声（理想齐次：S ∝ t）
    s_ideal = r_s * times
    snr_ideal = snr_shot_limit(s_ideal)
    # 2) 荧光背景随功率、时间同比增加，扣除平均背景后仍剩散粒噪声
    f_lin = r_f * times
    snr_bg = snr_shot_limit(s_ideal, f_lin)
    # 3) 再加入单次读出的读出噪声
    snr_read = snr_with_read_noise(s_ideal, f_lin, sigma_read)
    # 4) 漂白/饱和：S、F 随累计曝光趋于上限（指数趋近），不是无限线性增长
    sat = 1.0 - np.exp(-times / tau_bleach)
    s_bleach = r_s * tau_bleach * sat
    f_bleach = r_f * tau_bleach * sat
    snr_bleach = snr_with_read_noise(s_bleach, f_bleach, sigma_read)

    rows = []
    for t, si, sb, sr, sl in zip(times, snr_ideal, snr_bg, snr_read, snr_bleach):
        rows.append(
            [
                f"{t:.6g}",
                f"{r_s * t:.6g}",
                f"{r_f * t:.6g}",
                f"{si:.6g}",
                f"{sb:.6g}",
                f"{sr:.6g}",
                f"{sl:.6g}",
            ]
        )
    write_csv(
        OUTDIR / "table2_snr_scaling.csv",
        [
            "time_s",
            "S_counts_ideal",
            "F_counts_linear_model",
            "SNR_shot_no_bg",
            "SNR_shot_with_bg",
            "SNR_with_read_noise",
            "SNR_bleach_saturation_model",
        ],
        rows,
    )

    check_times = np.array([1.0, 4.0, 16.0, 64.0])
    checkpoint = {}
    for name, t in zip(["1s", "4s", "16s", "64s"], check_times):
        s = r_s * t
        f = r_f * t
        checkpoint[name] = {
            "S": s,
            "F": f,
            "SNR_shot_no_bg": float(snr_shot_limit(s)),
            "SNR_shot_with_bg": float(snr_shot_limit(s, f)),
            "SNR_with_read_noise": float(snr_with_read_noise(s, f, sigma_read)),
        }
    # 无背景/有背景泊松极限下，t→4t 的 SNR 倍数（应精确为 2）
    ratio_4x_ideal = checkpoint["4s"]["SNR_shot_no_bg"] / checkpoint["1s"]["SNR_shot_no_bg"]
    ratio_4x_bg = checkpoint["4s"]["SNR_shot_with_bg"] / checkpoint["1s"]["SNR_shot_with_bg"]
    ratio_16x_read = checkpoint["4s"]["SNR_with_read_noise"] / checkpoint["1s"]["SNR_with_read_noise"]
    bleach_16_to_64 = snr_bleach[np.argmin(abs(times - 64.0))] / snr_bleach[np.argmin(abs(times - 16.0))]

    fig, ax = plt.subplots(figsize=(9.6, 5.6))
    ax.loglog(times, snr_ideal, color="#1f5fa8", lw=2.2, label="泊松极限，无荧光背景：SNR ∝ t$^{1/2}$")
    ax.loglog(times, snr_bg, color="#c47a1b", lw=2.2, label="泊松极限，含荧光散粒噪声：仍 ∝ t$^{1/2}$，系数更低")
    ax.loglog(times, snr_read, color="#2d7a4f", lw=2.2, label="含读出噪声 σ$_r$=40 e$^{-}$：短时 ∝ t，长时转 t$^{1/2}$")
    ax.loglog(
        times,
        snr_bleach,
        color="#b53a2f",
        lw=2.2,
        ls="--",
        label="漂白/饱和模型（τ=20 s）：长时间不再按 √t",
    )
    ax.axvline(1.0, color="#999999", ls=":", lw=0.9)
    ax.axvline(4.0, color="#999999", ls=":", lw=0.9)
    ax.annotate(
        "t×4：SNR×2（无背景）\n含比例荧光：仍×2，但更低",
        xy=(2.0, snr_ideal[np.argmin(abs(times - 2.0))]),
        xytext=(0.12, 40.0),
        fontsize=9.5,
        arrowprops=dict(arrowstyle="->", lw=1, color="#555555"),
        color="#333333",
    )
    ax.set_xlabel("积分时间 t / s")
    ax.set_ylabel("信噪比 SNR = S / √(S + F + σ$_r$²)")
    ax.set_title("弱信号不是“平均越久越好”：先判断限制项，再谈积分时间")
    ax.grid(alpha=0.28, which="both")
    ax.legend(loc="lower right", framealpha=0.95)
    ax.text(
        0.02,
        0.025,
        "教学模型：r$_S$P=20 s$^{-1}$，r$_F$P=100 s$^{-1}$，σ$_r$=40 e$^{-}$；单个读出覆盖总 t。",
        transform=ax.transAxes,
        fontsize=8.8,
        color="#555555",
    )
    fig.tight_layout()
    fig.savefig(OUTDIR / "fig2_snr_scaling.png")
    plt.close(fig)

    return {
        "r_s_counts_per_s": r_s,
        "r_f_counts_per_s": r_f,
        "sigma_read_electrons": sigma_read,
        "tau_bleach_s": tau_bleach,
        "checkpoints": checkpoint,
        "ratio_t4_over_t1_shot_no_bg": float(ratio_4x_ideal),
        "ratio_t4_over_t1_shot_with_bg": float(ratio_4x_bg),
        "ratio_t4_over_t1_with_read_noise": float(ratio_16x_read),
        "ratio_t64_over_t16_bleach_model": float(bleach_16_to_64),
        "note": "单个读出覆盖总 t；若拆成 m 次读出再相加，读出噪声方差按 m 增加。模型与参数均为教学示意。",
    }


# ---------------------------------------------------------------------------
# 实验 3：弱拉曼峰 + 宽带荧光 + 宇宙射线
# ---------------------------------------------------------------------------


def exponential_fluorescence_model(
    nu: np.ndarray, amplitude: float, decay_cm: float, offset: float
) -> np.ndarray:
    """实验 3 使用的荧光基线形状：a*exp[-(ν-400)/τ] + c。"""
    return amplitude * np.exp(-(nu - nu[0]) / decay_cm) + offset


def fit_fluorescence_baseline(
    counts: np.ndarray,
    nu: np.ndarray,
    smooth_window: int = 5,
    smooth_polyorder: int = 2,
    loss: str = "soft_l1",
) -> tuple[np.ndarray, np.ndarray, float, np.ndarray]:
    """用稳健 M 估计拟合“指数衰减 + 常数”的荧光基线，返回扣除后的谱。

    这里假定教学模拟的荧光形状已知（光滑指数衰减），只估计幅度、衰减长度
    与常数项；真实样品通常没有这个先验，需要空白、参数化模型或非参数基线，
    并报告基线与峰面积对模型选择的敏感性。拟合只在平滑谱上进行，扣除时用
    原始总计数的残差，避免平滑对窄峰的积分面积造成偏差。
    """
    ys = savgol_filter(counts, smooth_window, smooth_polyorder)
    first_difference = np.diff(ys)
    noise_sigma = 1.4826 * np.median(np.abs(first_difference - np.median(first_difference))) / math.sqrt(2.0)
    noise_sigma = max(float(noise_sigma), 1e-9)

    # 用两端各 80 点的中位数给基线和衰减长度一个稳健初值，避免稳健损失
    # 在远离真值的平坦“假谷”里停住。
    edge = min(80, len(ys) // 4)
    low_edge = float(np.median(ys[:edge]))
    high_edge = float(np.median(ys[-edge:]))
    offset0 = float(max(min(high_edge, low_edge) * 0.85, 0.0))
    amplitude0 = float(max(low_edge - offset0, 1.0))

    def residual(parameters: np.ndarray) -> np.ndarray:
        return exponential_fluorescence_model(nu, parameters[0], parameters[1], parameters[2]) - ys

    # 多个衰减长度初值：避免稳健损失陷入错误的局部极小值。
    fit = None
    for decay0 in (150.0, 300.0, 600.0, 1000.0, 1500.0):
        candidate = least_squares(
            residual,
            np.array([amplitude0, decay0, offset0]),
            bounds=([0.0, 20.0, 0.0], [np.inf, 5000.0, np.inf]),
            loss=loss,
            f_scale=noise_sigma,
            max_nfev=500,
        )
        if fit is None or candidate.cost < fit.cost:
            fit = candidate
    assert fit is not None
    baseline = exponential_fluorescence_model(nu, *fit.x)
    return counts - baseline, baseline, noise_sigma, fit.x


def run_cosmic_ray_experiment() -> dict:
    nu = np.arange(400.0, 1801.0, 1.0)  # 1401 个 1 cm^-1 间隔点
    n = len(nu)
    count_scale = 50.0  # 把 5 s 的期望计数整体放大，便于看清弱峰与基线

    # 三条拉曼带（峰高/计数·cm，宽度 σ/cm^-1）：620 较强、1000 很弱、1450 中等。
    raman_unit = 150.0 * gaussian(nu, 620.0, 3.5) + 40.0 * gaussian(nu, 1000.0, 2.5) + 90.0 * gaussian(nu, 1450.0, 4.5)
    fluorescence_unit = 1200.0 * np.exp(-(nu - 400.0) / 700.0) + 150.0
    raman_expected = raman_unit * count_scale
    fluorescence_expected = fluorescence_unit * count_scale
    expected = raman_expected + fluorescence_expected

    weak_half_width = 3.5 * 2.5  # 弱峰积分窗口：中心 ±3.5σ = ±8.75 cm^-1
    weak_mask = np.abs(nu - 1000.0) <= weak_half_width
    truth_area = float(raman_expected[weak_mask].sum())

    # 5 次等时长短曝光（每次 1 s，共 5 s）。泊松计数；宇宙射线只落在其中一帧。
    # 该子种子给出一次接近重复统计均值的代表性谱；重复统计见下方 Monte Carlo。
    rng = np.random.default_rng(SEED + 13)
    n_frames = 5
    frames = rng.poisson(expected / n_frames, size=(n_frames, n)).astype(float)
    spike_specs = [
        (0, 1000.0, 1500.0),  # 恰好叠在弱拉曼带上：单次曝光会虚增其峰面积
        (1, 1120.0, 800.0),
        (2, 1412.0, 1600.0),
        (3, 1500.0, 1200.0),
        (4, 1300.0, 600.0),
    ]
    spikes_applied = []
    for frame_index, center_cm, amplitude in spike_specs:
        idx = int(round(center_cm - nu[0]))
        frames[frame_index, idx] += amplitude * count_scale
        spikes_applied.append(
            {"frame": frame_index + 1, "shift_cm-1": center_cm, "added_counts": amplitude * count_scale}
        )

    raw_sum = frames.sum(axis=0)  # 与一次长曝光等价：尖峰全部留在总谱中
    frame_median = np.median(frames, axis=0)
    # 帧间判据：某帧计数既超过该像素 5 帧中值，又超过其泊松起伏的 6σ。
    threshold = frame_median + 6.0 * np.sqrt(np.maximum(frame_median, 1.0))
    flagged = frames > threshold
    cleaned_frames = frames.copy()
    median_broadcast = np.broadcast_to(frame_median, frames.shape)
    cleaned_frames[flagged] = median_broadcast[flagged]
    cleaned_sum = cleaned_frames.sum(axis=0)
    flagged_channels = np.flatnonzero(flagged.any(axis=0))
    recovered_channels = [float(nu[idx]) for idx in flagged_channels]

    # 同一基线流程分别处理“直接相加”和“帧间剔除后再相加”的总谱。
    corrected_raw, baseline_raw, fscale_raw, params_raw = fit_fluorescence_baseline(raw_sum, nu)
    corrected_clean, baseline_clean, fscale_clean, params_clean = fit_fluorescence_baseline(cleaned_sum, nu)

    def area_and_bias(corrected: np.ndarray) -> tuple[float, float]:
        area = float(corrected[weak_mask].sum())
        return area, (area - truth_area) / truth_area * 100.0

    area_raw, bias_raw = area_and_bias(corrected_raw)
    area_clean, bias_clean = area_and_bias(corrected_clean)
    # 附：沿波数轴中值滤波也可压掉这里的单点尖峰，但会削窄真实窄峰。
    # 用 σ=1.0 cm^-1 的窄峰做对照，计算 5 点中值滤波后保留的面积比例。
    narrow_peak = gaussian(nu, 1000.0, 1.0)
    narrow_retained = float(median_filter(narrow_peak, size=5).sum() / narrow_peak.sum())
    median_filtered_sum = median_filter(raw_sum, size=5)
    corrected_med5, _, _, _ = fit_fluorescence_baseline(median_filtered_sum, nu)
    area_med5 = float(corrected_med5[weak_mask].sum())
    bias_med5 = (area_med5 - truth_area) / truth_area * 100.0

    # 重复统计：80 次独立的 5 帧泊松实现 + 同样的 5 个宇宙射线位置。
    # 每次重新按同一流程挑尖峰、拟合基线，量化“清洗后”的残余随机误差。
    n_replicates = 80
    mc_rng = np.random.default_rng(SEED + 1000)
    mc_bias_clean = []
    for _ in range(n_replicates):
        rep_frames = mc_rng.poisson(expected / n_frames, size=(n_frames, n)).astype(float)
        for frame_index, center_cm, amplitude in spike_specs:
            rep_frames[frame_index, int(round(center_cm - nu[0]))] += amplitude * count_scale
        rep_median = np.median(rep_frames, axis=0)
        rep_flagged = rep_frames > rep_median + 6.0 * np.sqrt(np.maximum(rep_median, 1.0))
        rep_clean = rep_frames.copy()
        rep_clean[rep_flagged] = np.broadcast_to(rep_median, rep_frames.shape)[rep_flagged]
        rep_corrected, _, _, _ = fit_fluorescence_baseline(rep_clean.sum(axis=0), nu)
        mc_bias_clean.append(float(rep_corrected[weak_mask].sum() / truth_area * 100.0 - 100.0))
    mc_bias_clean = np.asarray(mc_bias_clean)

    # 峰值位置：对清洗后校正谱（轻平滑）做显著峰检测，仅用于说明假峰/真峰数。
    final_corrected = corrected_clean
    final_smoothed = savgol_filter(final_corrected, 5, 2)
    noise_sigma_final = 1.4826 * np.median(np.abs(final_smoothed[~weak_mask] - np.median(final_smoothed[~weak_mask])))
    peak_indices, peak_props = find_peaks(
        final_smoothed, prominence=max(8.0 * noise_sigma_final, 100.0), distance=12
    )
    cleaned_peak_positions = [float(nu[i]) for i in peak_indices]

    raw_corrected_peaks, raw_peak_props = find_peaks(
        savgol_filter(corrected_raw, 5, 2),
        prominence=max(8.0 * (1.4826 * np.median(np.abs(corrected_raw[~weak_mask] - np.median(corrected_raw[~weak_mask])))), 100.0),
        distance=12,
    )
    raw_peak_positions = [float(nu[i]) for i in raw_corrected_peaks]

    rows = [
        ["理想真值（无噪声）", f"{truth_area:.4f}", "0", "—"],
        ["5帧分段但直接相加（未剔除尖峰）", f"{area_raw:.4f}", f"{bias_raw:.2f}", f"{int(flagged.sum())}"],
        ["沿波数轴5点中值滤波后直接分析", f"{area_med5:.4f}", f"{bias_med5:.2f}", "—"],
        ["5帧 + 帧间阈值剔除 + 稳健基线（图示单次实现）", f"{area_clean:.4f}", f"{bias_clean:.2f}", f"{int(flagged.sum())}"],
        [
            f"同上，{n_replicates}次独立泊松重复的均值±SD",
            "—",
            f"{float(np.mean(mc_bias_clean)):.2f} ± {float(np.std(mc_bias_clean, ddof=1)):.2f}",
            "—",
        ],
    ]
    write_csv(
        OUTDIR / "table3_cosmic_ray_pipelines.csv",
        ["pipeline", "weak_peak_area_counts_cm-1", "bias_pct_vs_truth", "flagged_frame_pixels"],
        rows,
    )

    # ---------- 图 3 ----------
    fig = plt.figure(figsize=(15.2, 4.9))
    gs = fig.add_gridspec(1, 3, width_ratios=[1.15, 1.25, 0.85])
    ax_raw = fig.add_subplot(gs[0, 0])
    ax_clean = fig.add_subplot(gs[0, 1])
    ax_bar = fig.add_subplot(gs[0, 2])

    ax_raw.plot(nu, raw_sum, color="#9aa3ad", lw=0.8, label="5帧直接相加（含尖峰）")
    spike_centers = []
    for spec in spikes_applied:
        spike_centers.append(spec["shift_cm-1"])
    for x in spike_centers:
        idx = int(round(x - nu[0]))
        ax_raw.scatter([x], [raw_sum[idx]], s=22, color="#c0392b", zorder=5)
    ax_raw.set_title("(a) 单次长曝光 / 5帧直接相加", fontsize=11)
    ax_raw.set_xlabel("拉曼位移 / cm$^{-1}$")
    ax_raw.set_ylabel("探测计数（每 cm$^{-1}$）")
    ax_raw.grid(alpha=0.25)
    ax_raw.text(
        0.02,
        0.03,
        "荧光背景约 1.6 万–6.8 万 counts\n弱拉曼峰（真值峰高 2000）被淹没；\n红点是宇宙射线尖峰",
        transform=ax_raw.transAxes,
        ha="left",
        va="bottom",
        fontsize=8.8,
        color="#333333",
        bbox=dict(boxstyle="round,pad=0.3", fc="#fffdf4", ec="#d8c88a", alpha=0.95),
    )

    ax_clean.plot(nu, raman_expected, color="#222222", lw=1.5, ls="--", label="真值拉曼信号 R(ν)")
    ax_clean.plot(nu, final_corrected, color="#1f5fa8", lw=1.0, label="5帧清洗后的估计")
    ax_clean.axvspan(1000.0 - weak_half_width, 1000.0 + weak_half_width, color="#f2c94c", alpha=0.18, label="弱峰积分窗口")
    ax_clean.set_title("(b) 帧间剔除尖峰 + 稳健基线后的弱拉曼谱", fontsize=11)
    ax_clean.set_xlabel("拉曼位移 / cm$^{-1}$")
    ax_clean.set_ylabel("扣除估计背景后的计数（每 cm$^{-1}$）")
    ax_clean.grid(alpha=0.25)
    ax_clean.legend(loc="upper right", fontsize=8.2)
    ax_clean.set_ylim(-2500, 10500)

    bars = ["真值", "直接相加\n（未剔除）", "5帧清洗\n+阈值剔除"]
    heights = [truth_area, area_raw, area_clean]
    colors = ["#333333", "#c0392b", "#2d7a4f"]
    ax_bar.bar(bars, heights, color=colors, width=0.62)
    ax_bar.set_yscale("log")
    ax_bar.set_ylabel("1000 cm$^{-1}$ 弱峰积分面积（counts·cm$^{-1}$，对数轴）")
    ax_bar.set_title("(c) 弱峰面积：未剔除尖峰会虚增", fontsize=11)
    ax_bar.grid(alpha=0.25, axis="y", which="both")
    for rect, h in zip(ax_bar.patches, heights):
        ax_bar.text(
            rect.get_x() + rect.get_width() / 2.0,
            h * 1.12,
            f"{h:.0f}",
            ha="center",
            va="bottom",
            fontsize=9,
        )
    ax_bar.set_ylim(1e3, max(heights) * 4.0)
    ax_bar.tick_params(axis="x", labelsize=8.5)

    fig.suptitle("9.5.3 演示：荧光背景是宽带加性干扰；宇宙射线只在个别曝光/像素出现", fontsize=12.5)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(OUTDIR / "fig3_fluorescence_cosmic_rays.png")
    plt.close(fig)

    # 荧光散粒噪声的代价：在弱峰窗口，若无荧光，泊松极限 SNR 提高的倍数。
    signal_weak_window = float(raman_expected[weak_mask].sum())
    background_weak_window = float(fluorescence_expected[weak_mask].sum())
    snr_penalty = math.sqrt((signal_weak_window + background_weak_window) / signal_weak_window)

    return {
        "nu_min_cm-1": float(nu[0]),
        "nu_max_cm-1": float(nu[-1]),
        "n_points": int(n),
        "count_scale": count_scale,
        "weak_peak_center_cm-1": 1000.0,
        "weak_peak_sigma_cm-1": 2.5,
        "weak_peak_truth_area_counts_cm-1": truth_area,
        "weak_mask_half_width_cm-1": weak_half_width,
        "n_frames": n_frames,
        "spikes": spikes_applied,
        "flagged_frame_pixels": int(flagged.sum()),
        "flagged_channels_cm-1": recovered_channels,
        "all_spikes_detected": bool(flagged.sum() == len(spike_specs)),
        "false_flagged_pixels": int((flagged.any(axis=0) & ~np.isin(np.arange(n), flagged_channels)).sum()),
        "area_direct_sum": area_raw,
        "bias_direct_sum_pct": bias_raw,
        "area_clean": area_clean,
        "bias_clean_pct": bias_clean,
        "monte_carlo_replicates": n_replicates,
        "monte_carlo_bias_clean_mean_pct": float(np.mean(mc_bias_clean)),
        "monte_carlo_bias_clean_sd_pct": float(np.std(mc_bias_clean, ddof=1)),
        "monte_carlo_bias_clean_min_pct": float(np.min(mc_bias_clean)),
        "monte_carlo_bias_clean_max_pct": float(np.max(mc_bias_clean)),
        "baseline_params_raw_amplitude_tau_offset": [float(v) for v in params_raw],
        "baseline_params_clean_amplitude_tau_offset": [float(v) for v in params_clean],
        "true_fluorescence_params_amplitude_tau_offset": [1200.0 * count_scale, 700.0, 150.0 * count_scale],
        "area_median_filter5": area_med5,
        "bias_median_filter5_pct": bias_med5,
        "noise_sigma_smoothed_raw": fscale_raw,
        "noise_sigma_smoothed_clean": fscale_clean,
        "peaks_cleaned_corrected_cm-1": cleaned_peak_positions,
        "peaks_raw_corrected_cm-1": raw_peak_positions,
        "narrow_peak_retained_by_5point_median": narrow_retained,
        "fluorescence_shot_noise_penalty_factor_weak_window": snr_penalty,
        "note": (
            "荧光参数、峰位、峰高与尖峰位置均为合成设定；并非实测光谱。"
            "宇宙射线判据与指数荧光基线模型为教学示例；真实数据的荧光形状、"
            "基线与尖峰判据必须另行验证，不能把这里的数值当作实测性能。"
        ),
    }


# ---------------------------------------------------------------------------
# 实验 4：SERS 热点增强因子的分布
# ---------------------------------------------------------------------------


def run_sers_hotspot_experiment() -> dict:
    rng = np.random.default_rng(SEED + 4)
    median_ef = 1.0e6
    sigmas = np.array([0.3, 0.5, 0.75, 1.0, 1.25, 1.5])
    n_draw = 200_000
    rows = []
    for sigma in sigmas:
        # 对数正态：ln(EF/median) ~ N(0, sigma^2)
        draws = median_ef * np.exp(sigma * rng.standard_normal(n_draw))
        mean_over_median = float(math.exp(sigma**2 / 2.0))
        cv = float(math.sqrt(math.exp(sigma**2) - 1.0))
        top_one_percent_share = float(np.sort(draws)[-int(0.01 * n_draw):].sum() / draws.sum())
        rows.append(
            [
                f"{sigma:.2f}",
                f"{mean_over_median:.4f}",
                f"{cv:.4f}",
                f"{top_one_percent_share * 100:.2f}",
                f"{cv / math.sqrt(30.0) * 100:.2f}",
            ]
        )
    write_csv(
        OUTDIR / "table4_sers_hotspots.csv",
        [
            "sigma_ln_enhancement",
            "mean_over_median",
            "CV_of_edges",
            "top1pct_share_of_total_pct",
            "RSD_of_mean_for_30_hotspots_pct",
        ],
        rows,
    )

    sigma_main = 1.0
    draws = median_ef * np.exp(sigma_main * rng.standard_normal(n_draw))
    log_draws = np.log10(draws)
    mean_over_median = float(math.exp(sigma_main**2 / 2.0))
    mean_over_median_simulated = float(np.mean(draws) / median_ef)

    fig, axes = plt.subplots(1, 2, figsize=(11.4, 4.5))
    axes[0].hist(log_draws, bins=80, color="#5c82b8", edgecolor="white", linewidth=0.2)
    axes[0].axvline(math.log10(median_ef), color="#222222", lw=1.5, ls="--", label="中位数 = $10^6$")
    axes[0].axvline(math.log10(median_ef * mean_over_median), color="#c0392b", lw=1.5, label=f"均值 = {mean_over_median:.2f}×中位数")
    axes[0].set_xlabel("log$_{10}$(热点增强因子 EF)")
    axes[0].set_ylabel("热点数（模拟 200 000 个）")
    axes[0].set_title("(a) 热点 EF 是分布：σ$_{ln}$=1.0 时均值远高于中位数")
    axes[0].legend(loc="upper right", fontsize=8.5)
    axes[0].grid(alpha=0.25)

    n_hotspots = np.array([1, 3, 10, 30, 100, 300, 1000, 3000])
    for sigma, color in [(0.5, "#7b8f3a"), (1.0, "#1f5fa8"), (1.5, "#b34d2e")]:
        cv = math.sqrt(math.exp(sigma**2) - 1.0)
        rsd = cv / np.sqrt(n_hotspots) * 100.0
        axes[1].loglog(n_hotspots, rsd, color=color, lw=2, marker="o", ms=3.5, label=f"σ$_{{ln}}$={sigma:.1f}, CV={cv:.2f}")
    axes[1].axvline(30, color="#888888", ls=":", lw=1)
    axes[1].annotate("30 个热点", xy=(30, 10), xytext=(40, 100), fontsize=9, arrowprops=dict(arrowstyle="->", lw=1))
    axes[1].set_xlabel("一次测量平均的热点数 n")
    axes[1].set_ylabel("均值 EF 的相对标准差 RSD / %")
    axes[1].set_title("(b) 热点数不足时，SERS 定量的重复性受 EF 分布支配")
    axes[1].grid(alpha=0.25, which="both")
    axes[1].legend(fontsize=8.3)
    fig.suptitle("9.5.4 演示：SERS 增强因子是热点分布，不是可固定的常数（教学模型）", fontsize=12.5)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(OUTDIR / "fig4_sers_hotspot.png")
    plt.close(fig)

    cv_main = math.sqrt(math.exp(sigma_main**2) - 1.0)
    return {
        "median_EF": median_ef,
        "sigma_ln_main": sigma_main,
        "mean_over_median_analytic": math.exp(sigma_main**2 / 2.0),
        "mean_over_median_simulated": mean_over_median_simulated,
        "CV": cv_main,
        "RSD_for_30_hotspots_pct": cv_main / math.sqrt(30.0) * 100.0,
        "note": "独立同分布对数正态 EF 仅作教学示意；真实 SERS 基底热点有空间相关、漂移与吸附差异，不能把该曲线当作实测重复性。",
    }


# ---------------------------------------------------------------------------
# 主程序
# ---------------------------------------------------------------------------


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    configure_matplotlib()

    stokes = run_stokes_experiment()
    snr = run_snr_experiment()
    cosmic = run_cosmic_ray_experiment()
    sers = run_sers_hotspot_experiment()

    results = {
        "seed": SEED,
        "generated_by": "code/ch09_exercises/01_raman_weak_signal.py",
        "disclaimer": "全部为合成教学数据；不得当作真实样品或真实仪器性能的实测证据。",
        "stokes": stokes,
        "snr": snr,
        "cosmic_ray": cosmic,
        "sers": sers,
    }
    with (OUTDIR / "results.json").open("w", encoding="utf-8") as handle:
        json.dump(results, handle, ensure_ascii=False, indent=2)

    print("=" * 78)
    print("9.5 拉曼散射、荧光背景与弱信号：教学数值实验（合成数据，非实测）")
    print(f"随机种子：{SEED}；输出目录：{OUTDIR}")
    print("=" * 78)
    print("\n[1] Stokes / anti-Stokes 理想散射功率比（532 nm，1000 cm^-1，300 K）")
    print(f"    频率因子 = {stokes['frequency_factor_power4']:.4f}，玻尔兹曼因子 = {stokes['boltzmann_factor_300K']:.5f}")
    print(f"    I_AS / I_S = {stokes['ratio_percent']:.3f}%  （光子数定义、功率取3次方时为 {stokes['ratio_power3_photon_counting']*100:.3f}%）")
    print(f"    Stokes 峰位 ≈ {stokes['stokes_wavelength_nm']:.1f} nm；anti-Stokes 峰位 ≈ {stokes['antis_stokes_wavelength_nm']:.1f} nm")
    print("\n[2] 信噪比随积分时间的标度（r_S=20 s^-1, r_F=100 s^-1, σ_r=40 e^-）")
    c1, c4 = snr["checkpoints"]["1s"], snr["checkpoints"]["4s"]
    print(f"    泊松极限（无背景） t=1→4 s：SNR {c1['SNR_shot_no_bg']:.2f}→{c4['SNR_shot_no_bg']:.2f}，倍数 {snr['ratio_t4_over_t1_shot_no_bg']:.3f}（理论 2）")
    print(f"    泊松极限（含荧光） t=1→4 s：SNR {c1['SNR_shot_with_bg']:.2f}→{c4['SNR_shot_with_bg']:.2f}，倍数 {snr['ratio_t4_over_t1_shot_with_bg']:.3f}")
    print(f"    同时含读出噪声       t=1→4 s：SNR {c1['SNR_with_read_noise']:.3f}→{c4['SNR_with_read_noise']:.3f}，倍数 {snr['ratio_t4_over_t1_with_read_noise']:.2f}（短时 ∝ t）")
    print(f"    漂白/饱和模型       t=16→64 s：SNR 倍数 {snr['ratio_t64_over_t16_bleach_model']:.2f}（不再是 2）")
    print("\n[3] 荧光背景 + 宇宙射线：1000 cm^-1 弱峰积分面积")
    print(f"    真值面积 = {cosmic['weak_peak_truth_area_counts_cm-1']:.1f} counts·cm^-1")
    print(f"    5帧直接相加、未剔除尖峰：面积 {cosmic['area_direct_sum']:.1f}，偏差 {cosmic['bias_direct_sum_pct']:+.1f}%")
    print(f"    5帧 + 帧间阈值剔除尖峰：面积 {cosmic['area_clean']:.1f}，偏差 {cosmic['bias_clean_pct']:+.1f}%")
    print(
        f"    {cosmic['monte_carlo_replicates']} 次独立泊松重复：清洗后偏差均值 "
        f"{cosmic['monte_carlo_bias_clean_mean_pct']:+.2f}% ± {cosmic['monte_carlo_bias_clean_sd_pct']:.2f}%（SD）"
    )
    print(f"    检出尖峰 {cosmic['flagged_frame_pixels']} 个（全部 {len(cosmic['spikes'])} 个）；位置 {cosmic['flagged_channels_cm-1']}")
    print(f"    荧光散粒噪声代价：弱峰窗口内 SNR 比无荧光时低约 {cosmic['fluorescence_shot_noise_penalty_factor_weak_window']:.2f} 倍（完美扣基线也不消失）")
    print(f"    注意：对 σ=1 cm^-1 窄峰，5点中值滤波只保留 {cosmic['narrow_peak_retained_by_5point_median']*100:.1f}% 峰面积。")
    print("\n[4] SERS 热点增强因子（对数正态教学模型，中位数 1e6）")
    print(f"    σ_ln=1.0：均值/中位数 = {sers['mean_over_median_analytic']:.2f}（20万次模拟 {sers['mean_over_median_simulated']:.2f}），CV = {sers['CV']:.2f}；平均30个热点时 RSD≈{sers['RSD_for_30_hotspots_pct']:.1f}%")
    print("\n已生成：")
    for path in sorted(OUTDIR.iterdir()):
        print(f"    {path.relative_to(ROOT)}")
    print("=" * 78)


if __name__ == "__main__":
    main()
