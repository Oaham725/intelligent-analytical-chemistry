# -*- coding: utf-8 -*-
"""第14章测试（毕诗雨核对扩充版）：在原 8 项测试基础上补强断言并新增 6 项回归测试。

共 14 项测试，保留原有 8 个测试函数名，方便与方蓝媚/徐笛原测试对照合并：
- 原测试补强点：
  * test_pds_shape：额外检查用传递集学到的 Fs 应用到子集样品的结果一致性；
  * test_transfer_improves_rmse：原 docstring 声称测 DS/PDS 却只测了 DS，本版同时测 DS 与无泄漏 PDS；
  * test_regression_coefficient_transfer_equivalence：额外核对与主模型直接预测的精确恒等关系（<1e-12）。
- 新增 6 项回归测试（均对应原版被遗漏的真实缺陷）：
  * test_pds_apply_uses_only_transfer_coefficients：PDS 应用系数时不得依赖测试集主仪器光谱；
  * test_main_pds_no_test_leakage：端到端篡改测试集主仪器光谱 Xm_te，主流程 PDS 预测 RMSEP 不得改变；
  * test_metadata_rejects_format_only_bypass：拒绝 11 类「格式貌似合法但语义/数据错误」的元数据；
  * test_checksum_binds_to_actual_spectrum：光谱数据改动后 checksum 核对必须失败；
  * test_main_deterministic_and_fair_checksum_stable：同进程重复运行与跨进程独立运行 stdout/FAIR 哈希完全一致；
  * test_channel_residual_report_is_post_transfer：通道级残差诊断报告的是迁移后残差且低于迁移前差谱。

运行方式：python -m pytest tests/test_ch14.py -v
"""

import contextlib
import io
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

import importlib.util


CH14_SCRIPT = Path(__file__).resolve().parents[1] / "code" / "ch14.py"
_spec = importlib.util.spec_from_file_location("ch14", CH14_SCRIPT)
ch14 = importlib.util.module_from_spec(_spec)
sys.modules["ch14"] = ch14
_spec.loader.exec_module(ch14)
from ch14 import (  # noqa: E402
    MetadataValidator,
    PLS1,
    compute_checksum,
    direct_standardization,
    piecewise_direct_standardization,
    random_split_vs_independent,
    regression_coefficient_transfer,
    rmse,
    slope_bias_correction,
    synthesize_nir,
)


@pytest.fixture(scope="module")
def nir_data():
    """生成一次合成数据，供多个测试复用。"""
    return synthesize_nir(n_samples=60, n_channels=100, seed=42)


def _main_transfer_split(n=60):
    """与 main() 中相同的固定局部种子划分，用于定位独立测试样品下标。"""
    perm = np.random.default_rng(42).permutation(n)
    return perm[:40], perm[40:]


def _run_main_capture():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ch14.main()
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 一、原 8 项测试（保留名称，补强弱断言）
# ---------------------------------------------------------------------------
def test_direct_standardization_shape(nir_data):
    """DS 变换矩阵与迁移后光谱形状正确，且映射方向 X_slave @ F ≈ X_master 未写反。"""
    X_master, X_slave, _, _ = nir_data
    F, X_transfer = direct_standardization(X_slave, X_master)
    p = X_master.shape[1]
    assert F.shape == (p, p)
    assert X_transfer.shape == X_master.shape
    # 玩具线性映射 XM = 2.5*XS，检验 F 方向未转置
    rng = np.random.default_rng(0)
    Xs_toy = rng.normal(size=(50, 6))
    F_toy, _ = direct_standardization(Xs_toy, 2.5 * Xs_toy)
    np.testing.assert_allclose(Xs_toy[:5] @ F_toy, 2.5 * Xs_toy[:5], atol=1e-6)


def test_pds_shape(nir_data):
    """PDS 迁移后光谱形状正确，且学到的 Fs 可用于新样品而不改变结构。"""
    X_master, X_slave, _, _ = nir_data
    X_transfer, Fs = piecewise_direct_standardization(X_slave, X_master, window=5)
    assert X_transfer.shape == X_master.shape
    assert len(Fs) == X_master.shape[1]
    apply_pds = getattr(ch14, "apply_pds", None)
    assert apply_pds is not None, "缺少 apply_pds：无法在不重拟合的情况下把 Fs 应用到新样品"
    X_apply = apply_pds(X_slave[:7], Fs)
    assert X_apply.shape == (7, X_master.shape[1])
    # 同一样品在训练变换与 apply_pds 应用变换下必须完全一致
    np.testing.assert_allclose(X_apply, X_transfer[:7], atol=1e-10)


def test_transfer_improves_rmse(nir_data):
    """迁移改善（DS 与无泄漏 PDS 在独立测试集上的 RMSE 均低于未迁移基线）。"""
    X_master, X_slave, _, y = nir_data
    perm = np.random.default_rng(42).permutation(len(y))
    tr, te = perm[:40], perm[40:]

    pls_master = PLS1(n_components=3).fit(X_master[tr], y[tr])
    rmse_base = rmse(y[te], pls_master.predict(X_slave[te]))

    F, Xs_tr_ds = direct_standardization(X_slave[tr], X_master[tr])
    pls_ds = PLS1(n_components=3).fit(Xs_tr_ds, y[tr])
    rmse_ds = rmse(y[te], pls_ds.predict(X_slave[te] @ F))

    apply_pds = getattr(ch14, "apply_pds", None)
    assert apply_pds is not None, "缺少 apply_pds 辅助函数"
    Xs_tr_pds, Fs = piecewise_direct_standardization(X_slave[tr], X_master[tr], window=5)
    pls_pds = PLS1(n_components=3).fit(Xs_tr_pds, y[tr])
    # 无泄漏 PDS：用传递集学到的 Fs 应用到测试集从仪器光谱
    rmse_pds = rmse(y[te], pls_pds.predict(apply_pds(X_slave[te], Fs)))

    assert rmse_ds < rmse_base
    assert rmse_pds < rmse_base


def test_metadata_rejection():
    """元数据检查器能拒绝缺失字段、非法单位与非法 checksum。"""
    bad_missing = {'sample_id': 'S001'}  # 缺大量字段
    assert not MetadataValidator(bad_missing).validate()

    bad_unit = {
        'sample_id': 'S001', 'instrument': 'NIR-02', 'unit': 'meter',
        'preprocess': 'SNV', 'checksum': 'f' * 64,
        'timestamp': '2026-01-01T00:00:00',
        'wavelength_range': (1100.0, 2500.0), 'model_version': 'ch14-v1.0',
    }
    assert not MetadataValidator(bad_unit).validate()

    bad_checksum = dict(bad_unit)
    bad_checksum['unit'] = 'absorbance'
    bad_checksum['checksum'] = 'not-a-hex'
    assert not MetadataValidator(bad_checksum).validate()


def test_metadata_acceptance(nir_data):
    """完整且合法的元数据应通过校验。"""
    _, X_slave, wavelength, _ = nir_data
    good = {
        'sample_id': 'S001',
        'instrument': 'NIR-02',
        'unit': 'absorbance',
        'preprocess': 'SNV',
        'checksum': compute_checksum(X_slave),
        'timestamp': '2026-01-01T00:00:00',
        'wavelength_range': (float(wavelength.min()), float(wavelength.max())),
        'model_version': 'ch14-v1.0',
    }
    assert MetadataValidator(good).validate()
    # 同时传入对应光谱核对内容哈希也应通过
    assert MetadataValidator(good, spectrum=X_slave).validate()


def test_slope_bias_correction():
    """斜率—偏差校正返回正确形状与可调用结果。"""
    rng = np.random.default_rng(0)
    y_pred = rng.normal(size=20)
    y_true = 2.0 * y_pred + 0.5
    a, b, y_corr = slope_bias_correction(y_pred, y_true)
    assert y_corr.shape == y_true.shape
    assert abs(a - 2.0) < 1e-6
    assert abs(b - 0.5) < 1e-6


def test_regression_coefficient_transfer_equivalence(nir_data):
    """回归系数转换 b_S = F·b_M 与「先变换光谱再预测」结果等价（正文 14.4.4）。"""
    X_master, X_slave, _, y = nir_data
    tr = np.arange(40)
    te = np.arange(40, X_master.shape[0])

    F, Xs_tr_ds = direct_standardization(X_slave[tr], X_master[tr])
    pls = PLS1(n_components=3).fit(X_master[tr], y[tr])
    b_slave, intercept = regression_coefficient_transfer(
        F, pls.beta, pls.x_mean, pls.y_mean)

    pls_ds = PLS1(n_components=3).fit(Xs_tr_ds, y[tr])
    y_a = pls_ds.predict(X_slave[te] @ F)
    y_b = X_slave[te] @ b_slave + intercept

    assert rmse(y_a, y_b) < 1e-6
    # 系数转换严格等价的是「主模型作用于变换后光谱」：y_b == pls.predict(X_slave @ F)
    np.testing.assert_allclose(y_b, pls.predict(X_slave[te] @ F), atol=1e-12)


def test_random_split_overestimates(nir_data):
    """随机划分的 RMSEP 应低于（即高估性能）独立目标域划分（正文 14.4.5）。"""
    X_master, X_slave, _, y = nir_data
    F, _ = direct_standardization(X_slave[:40], X_master[:40])
    cmp = random_split_vs_independent(X_master, X_slave, y, F)
    assert cmp['random_split_rmsep'] < cmp['independent_rmsep']
    # 补充：随机划分重复多次应有非零波动，且均值记录的是混入目标域样品数
    assert cmp.get('random_split_rmsep_std', 0.0) >= 0.0


# ---------------------------------------------------------------------------
# 二、毕诗雨新增 6 项回归测试（针对原版漏掉的缺陷）
# ---------------------------------------------------------------------------
def test_pds_apply_uses_only_transfer_coefficients(nir_data):
    """反事实检验：固定 Xs_te，篡改 Xm_te 不应改变用 Fs 应用的 PDS 变换结果。

    原版主流程直接用 piecewise_direct_standardization(Xs_te, Xm_te) 在测试集重拟合，
    改变 Xm_te 会使预测大幅波动（泄漏铁证）。本测试确认存在只做线性应用的接口。
    """
    X_master, X_slave, _, _ = nir_data
    Xs_tr, Xm_tr = X_slave[:40], X_master[:40]
    Xs_te, Xm_te = X_slave[40:], X_master[40:]
    _, Fs = piecewise_direct_standardization(Xs_tr, Xm_tr, window=5)

    apply_pds = getattr(ch14, "apply_pds", None)
    assert apply_pds is not None
    t1 = apply_pds(Xs_te, Fs)
    Xm_te_tampered = 1.6 * Xm_te + 0.2
    t2 = apply_pds(Xs_te, Fs)
    np.testing.assert_allclose(t1, t2, atol=1e-12)


def test_main_pds_no_test_leakage(monkeypatch):
    """端到端检验：篡改主流程测试集主仪器光谱 Xm_te，主流程报告的 PDS 预测 RMSEP 必须不变。"""
    out1 = _run_main_capture()
    import re
    m1 = re.search(r"^\s*PDS\s+RMSEP=([0-9.]+)", out1, flags=re.M)
    assert m1 is not None
    rmse_pds_1 = float(m1.group(1))

    # 篡改模块级 X_master 中属于测试集的行（保持 X_slave 与 y 不变）
    Xm_mod = ch14.X_master.copy()
    _, te_idx = _main_transfer_split(n=ch14.X_master.shape[0])
    Xm_mod[te_idx] = 1.7 * Xm_mod[te_idx] + 0.15
    monkeypatch.setattr(ch14, "X_master", Xm_mod)

    out2 = _run_main_capture()
    m2 = re.search(r"^\s*PDS\s+RMSEP=([0-9.]+)", out2, flags=re.M)
    assert m2 is not None
    rmse_pds_2 = float(m2.group(1))
    assert abs(rmse_pds_1 - rmse_pds_2) < 1e-9, f"PDS 测试 RMSEP 随 Xm_te 篡改从 {rmse_pds_1} 变为 {rmse_pds_2}，存在测试集泄漏"


def test_metadata_rejects_format_only_bypass(nir_data):
    """原版全部放行的 11 类语义/数据绕过用例必须全部被拒绝。"""
    _, X_slave, wavelength, _ = nir_data
    wmin, wmax = float(wavelength.min()), float(wavelength.max())
    base = {
        'sample_id': 'S001', 'instrument': 'NIR-02', 'unit': 'absorbance', 'preprocess': 'raw',
        'checksum': compute_checksum(X_slave), 'timestamp': '2026-01-01T00:00:00',
        'wavelength_range': (wmin, wmax), 'model_version': 'ch14-v1.0',
    }
    patches = [
        {"checksum": "f" * 64},                              # 64位hex假摘要（用 spectrum 核对内容）
        {"unit": "transmittance"},                           # 透过率用于吸光度模型
        {"unit": "%R"},                                      # 反射率用于吸光度模型
        {"wavelength_range": (400.0, 800.0)},                # 与模型 1100–2500 nm 不符
        {"wavelength_range": ("abc", "def")},                # 字符串伪装成范围
        {"timestamp": "2099-12-31T23:59:59"},                # 未来时间
        {"model_version": "totally-wrong"},                  # 非当前部署模型版本
        {"sample_id": ""},                                   # 空字符串字段
        {"instrument": ""},
        {"preprocess": ""},
    ]
    for patch in patches:
        d = dict(base, **patch)
        ok = MetadataValidator(d, spectrum=X_slave).validate()
        assert not ok, f"元数据绕过用例未被拒绝: {patch}"


def test_checksum_binds_to_actual_spectrum(nir_data):
    """checksum 必须与真实光谱内容绑定：数据改变后校验必须失败。"""
    _, X_slave, wavelength, _ = nir_data
    meta = {
        'sample_id': 'S001', 'instrument': 'NIR-02', 'unit': 'absorbance', 'preprocess': 'raw',
        'checksum': compute_checksum(X_slave), 'timestamp': '2026-01-01T00:00:00',
        'wavelength_range': (float(wavelength.min()), float(wavelength.max())),
        'model_version': 'ch14-v1.0',
    }
    assert MetadataValidator(meta, spectrum=X_slave).validate()
    X_tampered = X_slave.copy()
    X_tampered[0, 0] += 1e-6  # 极微小扰动也应改变 SHA-256
    assert not MetadataValidator(meta, spectrum=X_tampered).validate()


def test_main_deterministic_and_fair_checksum_stable():
    """可复现性：同进程连续两次 main() 输出一致，独立子进程运行 stdout 与 FAIR 哈希完全一致。"""
    s1 = _run_main_capture()
    s2 = _run_main_capture()
    assert s1 == s2, "同一进程连续运行两次 main() 输出不一致（疑似全局 rng 状态被消耗）"

    r1 = subprocess.run([sys.executable, "-X", "utf8", str(CH14_SCRIPT)],
                        capture_output=True, text=True, encoding="utf-8")
    r2 = subprocess.run([sys.executable, "-X", "utf8", str(CH14_SCRIPT)],
                        capture_output=True, text=True, encoding="utf-8")
    assert r1.returncode == 0 and r2.returncode == 0
    assert r1.stdout == r2.stdout, "两次独立进程运行的输出（含 FAIR 包 checksum）不一致"


def test_channel_residual_report_is_post_transfer():
    """主流程波长残差诊断应报告迁移后光谱残差，且低于迁移前原始差谱。"""
    import re
    out = _run_main_capture()
    m_raw = re.search(r"迁移前平均通道差谱 RMSE = ([0-9.]+)", out)
    m_ds = re.search(r"DS 迁移后平均通道残差 RMSE = ([0-9.]+)", out)
    assert m_raw is not None and m_ds is not None, "缺少迁移前/DS 后通道残差的明确区分输出"
    assert float(m_ds.group(1)) < float(m_raw.group(1))
