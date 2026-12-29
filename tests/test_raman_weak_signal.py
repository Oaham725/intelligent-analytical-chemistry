#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""9.5 数值实验的轻量自动测试（unittest，无额外依赖）。

从仓库根目录运行：
    python -m unittest discover -s tests -p "test_raman_weak_signal.py" -v

测试不重新运行全部 Monte Carlo；若 outputs/ch09_9.5/results.json 存在，
会核对其中的关键关系与固定种子结果。
"""

from __future__ import annotations

import importlib.util
import json
import math
import unittest
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "code" / "ch09_exercises" / "01_raman_weak_signal.py"
SPEC = importlib.util.spec_from_file_location("raman_weak_signal", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
SCRIPT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SCRIPT)


class TestStokesRelations(unittest.TestCase):
    def test_wavenumber_shift_definition(self):
        # 532 nm 激发下，1000 cm^-1 的 Stokes 峰约在 561.89 nm
        self.assertAlmostEqual(SCRIPT.wavenumber_shift_cm(532.0, 561.8927), 1000.0, places=2)
        # anti-Stokes 在同式下为负位移
        self.assertLess(SCRIPT.wavenumber_shift_cm(532.0, 505.1272), 0.0)

    def test_stokes_ratio_value_and_temperature_monotonicity(self):
        ratio = SCRIPT.stokes_ratio(1000.0, 532.0, 300.0)
        self.assertAlmostEqual(ratio, 0.01265, delta=0.0001)
        ratios = [SCRIPT.stokes_ratio(1000.0, 532.0, t) for t in (250.0, 300.0, 400.0, 500.0)]
        self.assertTrue(all(a < b for a, b in zip(ratios, ratios[1:])))
        # 频率指数不同会改变表观比值：提醒报告定义
        self.assertLess(SCRIPT.stokes_ratio(1000.0, 532.0, 300.0, power=3), ratio)

    def test_invalid_shift_raises(self):
        with self.assertRaises(ValueError):
            SCRIPT.stokes_ratio(0.0)
        with self.assertRaises(ValueError):
            SCRIPT.stokes_ratio(20000.0, 532.0)


class TestSNRScaling(unittest.TestCase):
    def test_shot_noise_limit_gives_factor_two_for_four_times_time(self):
        s1, f1 = 20.0, 100.0
        self.assertAlmostEqual(
            SCRIPT.snr_shot_limit(4 * s1, 4 * f1) / SCRIPT.snr_shot_limit(s1, f1), 2.0, places=12
        )
        self.assertAlmostEqual(
            SCRIPT.snr_shot_limit(4 * s1) / SCRIPT.snr_shot_limit(s1), 2.0, places=12
        )

    def test_read_noise_makes_short_time_scale_linear(self):
        s1, f1, sigma = 2.0, 10.0, 40.0
        r1 = SCRIPT.snr_with_read_noise(s1, f1, sigma)
        r4 = SCRIPT.snr_with_read_noise(4 * s1, 4 * f1, sigma)
        # 读出噪声主导时信号×4 而噪声底几乎不变，比值应接近 4（至少>3）
        self.assertGreater(r4 / r1, 3.0)
        self.assertLess(r4 / r1, 4.0)

    def test_background_lowers_snr_but_not_exponent(self):
        ratio_bg = SCRIPT.snr_shot_limit(4 * 20.0, 4 * 100.0) / SCRIPT.snr_shot_limit(20.0, 100.0)
        self.assertAlmostEqual(ratio_bg, 2.0, places=12)
        self.assertLess(SCRIPT.snr_shot_limit(20.0, 100.0), SCRIPT.snr_shot_limit(20.0, 0.0))


class TestCosmicAndBaseline(unittest.TestCase):
    def test_frame_consistency_flags_only_injected_spike(self):
        rng = np.random.default_rng(7)
        frames = rng.poisson(100.0, size=(5, 60)).astype(float)
        frames[2, 17] += 800.0
        med = np.median(frames, axis=0)
        flagged = frames > med + 6.0 * np.sqrt(np.maximum(med, 1.0))
        self.assertEqual(int(flagged.sum()), 1)
        self.assertTrue(bool(flagged[2, 17]))
        cleaned = frames.copy()
        cleaned[flagged] = np.broadcast_to(med, frames.shape)[flagged]
        # 替换后该位置恢复到其余帧的正常计数水平
        self.assertLess(cleaned[2, 17], 200.0)

    def test_fluorescence_baseline_fit_recovers_model(self):
        nu = np.arange(400.0, 1801.0, 1.0)
        truth = SCRIPT.exponential_fluorescence_model(nu, 60000.0, 700.0, 7500.0)
        peak = 2000.0 * SCRIPT.gaussian(nu, 1000.0, 2.5)
        corrected, baseline, _, params = SCRIPT.fit_fluorescence_baseline(truth + peak, nu)
        self.assertEqual(len(params), 3)
        self.assertAlmostEqual(float(baseline[0]), float(truth[0]), delta=50.0)
        self.assertAlmostEqual(float(baseline[600]), float(truth[600]), delta=50.0)
        # 无噪声时拟合基线不吞掉已知弱峰，面积接近峰真值
        mask = np.abs(nu - 1000.0) <= 8.75
        self.assertAlmostEqual(float(corrected[mask].sum()), float(peak[mask].sum()), delta=50.0)


class TestGeneratedOutputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results_path = ROOT / "outputs" / "ch09_9.5" / "results.json"
        if not cls.results_path.exists():
            cls.results = None
        else:
            cls.results = json.loads(cls.results_path.read_text(encoding="utf-8"))

    def setUp(self):
        if self.results is None:
            self.skipTest("先运行 01_raman_weak_signal.py 生成 outputs/ch09_9.5/results.json")

    def test_fixed_seed_and_stokes_result(self):
        r = self.results
        self.assertEqual(r["seed"], SCRIPT.SEED)
        self.assertAlmostEqual(r["stokes"]["ratio_power4"], SCRIPT.stokes_ratio(1000.0, 532.0, 300.0), places=8)
        self.assertAlmostEqual(r["stokes"]["ratio_percent"], 1.265, delta=0.01)

    def test_snr_quantitative_relations(self):
        snr = self.results["snr"]
        self.assertAlmostEqual(snr["ratio_t4_over_t1_shot_no_bg"], 2.0, places=6)
        self.assertAlmostEqual(snr["ratio_t4_over_t1_shot_with_bg"], 2.0, places=6)
        self.assertGreater(snr["ratio_t4_over_t1_with_read_noise"], 2.5)
        self.assertLess(snr["ratio_t64_over_t16_bleach_model"], 1.8)

    def test_cosmic_ray_detection_and_area(self):
        c = self.results["cosmic_ray"]
        self.assertEqual(c["flagged_frame_pixels"], len(c["spikes"]))
        self.assertTrue(c["all_spikes_detected"])
        self.assertEqual(sorted(c["flagged_channels_cm-1"]), sorted(s["shift_cm-1"] for s in c["spikes"]))
        self.assertGreater(c["bias_direct_sum_pct"], 100.0)
        self.assertLess(abs(c["bias_clean_pct"]), 1.0)
        self.assertLess(abs(c["monte_carlo_bias_clean_mean_pct"]), 2.0)
        self.assertLess(c["monte_carlo_bias_clean_sd_pct"], 12.0)
        self.assertGreater(c["fluorescence_shot_noise_penalty_factor_weak_window"], 3.0)

    def test_sers_hotspot_analytic_limits(self):
        sers = self.results["sers"]
        sigma = sers["sigma_ln_main"]
        self.assertAlmostEqual(sers["mean_over_median_analytic"], math.exp(sigma**2 / 2.0), places=10)
        self.assertGreater(sers["mean_over_median_simulated"], 1.5)
        self.assertGreater(sers["CV"], 1.0)
        self.assertGreater(sers["RSD_for_30_hotspots_pct"], 20.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
