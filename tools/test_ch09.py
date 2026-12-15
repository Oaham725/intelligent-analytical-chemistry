"""第9章代码冒烟测试（无需 pytest）。

运行：
    python -m unittest tools/test_ch09.py -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))
import ch09_core as core  # noqa: E402


class TestCore(unittest.TestCase):
    def test_sg_derivative_of_constant_is_zero(self):
        axis = np.arange(0, 101, 1.0)
        y = np.full_like(axis, 5.0)
        d1 = core.sg_filter(y, 11, 3, 1, step=1.0)
        self.assertLess(np.max(np.abs(d1[8:-8])), 1e-9)

    def test_sg_smoothing_preserves_constant(self):
        y = np.full(101, 3.0)
        out = core.sg_filter(y, 11, 3, 0, step=1.0)
        self.assertAlmostEqual(float(out[50]), 3.0, places=10)

    def test_snv_mean_zero_std_one(self):
        y = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        z = core.snv(y)
        self.assertAlmostEqual(float(np.mean(z)), 0.0, places=10)
        self.assertAlmostEqual(float(np.std(z, ddof=1)), 1.0, places=10)

    def test_pls_recovers_linear_signal(self):
        rng = np.random.default_rng(0)
        n, p = 40, 2
        X = rng.normal(size=(n, p))
        y = 2.0 * X[:, 0] - 1.3 * X[:, 1] + 0.5
        model = core.pls1_fit(X, y, 2)
        pred = core.pls1_predict(model, X)
        self.assertLess(float(np.sqrt(np.mean((pred - y) ** 2))), 1e-8)

    def test_metrics_perfect_prediction(self):
        y = np.array([1.0, 2.0, 3.0])
        m = core.metrics(y, y)
        self.assertEqual(m["rmse"], 0.0)
        self.assertAlmostEqual(m["r2"], 1.0, places=12)

    def test_ad_scores_are_nonnegative(self):
        rng = np.random.default_rng(1)
        X = rng.normal(size=(20, 8))
        y = X[:, 0] + 0.1 * rng.normal(size=20)
        model = core.pls1_fit(X, y, 2)
        t2, q = core.ad_scores(model, X)
        self.assertTrue(np.all(t2 >= 0))
        self.assertTrue(np.all(q >= -1e-9))

    def test_sg_first_derivative_sign(self):
        """线性递增信号的一阶导数应为 +1（回归：G10 评审 P2）。"""
        x = np.arange(21, dtype=float) * 4.0
        d1 = core.sg_filter(x, 5, 2, deriv=1, step=4.0)
        self.assertAlmostEqual(float(np.mean(d1[2:-2])), 1.0, places=9)
        x2 = (np.arange(21, dtype=float) * 4.0) ** 2
        d2 = core.sg_filter(x2, 5, 3, deriv=2, step=4.0)
        self.assertAlmostEqual(float(np.mean(d2[2:-2])), 2.0, places=6)

    def test_ad_scores_batch_invariant_and_single_sample_finite(self):
        """T² 不随输入批次大小改变，且单样本返回有限值（回归：G10 评审 P1）。"""
        rng = np.random.default_rng(0)
        X = rng.normal(size=(54, 6))
        y = X[:, 0] - 0.5 * X[:, 1]
        model = core.pls1_fit(X, y, 3)
        t2_one = core.ad_scores(model, X[0:1])[0][0]
        t2_three = core.ad_scores(model, X[0:3])[0][0]
        t2_all = core.ad_scores(model, X)[0][0]
        self.assertTrue(np.isfinite(t2_one))
        self.assertAlmostEqual(float(t2_one), float(t2_three), places=9)
        self.assertAlmostEqual(float(t2_three), float(t2_all), places=9)


if __name__ == "__main__":
    unittest.main()
